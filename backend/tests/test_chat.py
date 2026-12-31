"""The chat endpoint: a real database, but a fake AI that follows a script."""

import json
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import agent
from app.ai import AiBusyError, AiError, ChatUsage, EmbeddingBatch, ToolCall
from app.config import Settings
from app.db.models import EMBEDDING_SIZE, Chunk, Conversation, Document, Message, Ticket, UsageLog
from app.language import ENGLISH, RUSSIAN, UZBEK_CYRILLIC, UZBEK_LATIN, answer_language
from app.main import create_app


def search(query="narx"):
    return ToolCall("search_documents", {"query": query}, "id-1")


def ticket(**args):
    return ToolCall("create_ticket", {"summary": "Wants a human"} | args, "id-2")


class FakeAi:
    """Every step is one model call: a list of text pieces, tool calls or one error."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.tool_uses = []
        self.results = []
        self.system = ""

    def start_chat(self, system, tools, message):
        self.system = system
        return FakeChat(self)

    def embed_question(self, question):
        return EmbeddingBatch([[1.0] * EMBEDDING_SIZE], "fake-embed", 10, Decimal("0.000002"), 5)


class FakeChat:
    def __init__(self, ai):
        self.ai = ai
        self.tool_calls = []
        self.usage = None

    def stream(self, tool_use):
        self.ai.tool_uses.append(tool_use)
        self.tool_calls = []
        try:
            for item in self.ai.steps.pop(0):
                if isinstance(item, Exception):
                    raise item
                if isinstance(item, ToolCall):
                    self.tool_calls.append(item)
                else:
                    yield item
        finally:
            self.usage = ChatUsage("fake-chat", 100, 20, Decimal("0.00008"), 5)

    def add_tool_results(self, results):
        self.ai.results += results


@pytest.fixture
def db(session_factory):
    with session_factory.begin() as session:
        document = Document(
            name="FAQ",
            source_type="url",
            source_url="https://emu.uz/uz/faq",
            content_hash="faq",
            status="ready",
        )
        session.add(document)
        session.flush()
        for position in range(7):
            vector = [1.0] * (EMBEDDING_SIZE - position) + [0.0] * position
            session.add(
                Chunk(
                    document_id=document.id,
                    position=position,
                    content=f"passage {position}",
                    embedding=vector,
                )
            )
    yield session_factory
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE documents, usage_log, chat_requests, conversations CASCADE"))


def send(db, database_url, ai, message="Narxi qancha?", **body):
    """Returns the events as (name, data)."""
    settings = Settings(_env_file=None, database_url=database_url)
    client = TestClient(create_app(settings, db, ai))
    response = client.post("/api/chat", json={"message": message} | body)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def rows(db, table):
    with db() as session:
        return session.scalars(select(table).order_by(table.id)).all()


def test_searches_then_answers_in_pieces_and_saves_everything(db, database_url):
    ai = FakeAi([search()], ["22 000 ", "so'm [1]"])
    events = send(db, database_url, ai)
    assert [name for name, _ in events] == [
        "conversation",
        "sources",
        "text",
        "text",
        "citations",
        "done",
    ]
    sources = events[1][1]["sources"]
    assert [source["number"] for source in sources] == [1, 2, 3, 4, 5]
    assert sources[0] == {
        "number": 1,
        "document_name": "FAQ",
        "source_url": "https://emu.uz/uz/faq",
        "content": "passage 0",
    }
    question, answer = rows(db, Message)
    assert (question.role, question.content) == ("user", "Narxi qancha?")
    assert (answer.role, answer.content) == ("assistant", "22 000 so'm [1]")
    assert str(answer.conversation_id) == events[0][1]["id"]
    assert [chunk["content"] for chunk in answer.retrieved_chunks][0] == "passage 0"
    assert ai.tool_uses == ["must", "may"]
    usage = rows(db, UsageLog)
    assert [row.kind for row in usage] == ["chat", "embedding", "chat"]
    assert usage[0].output_tokens == 20
    assert len({row.request_id for row in usage}) == 1


def test_only_real_citations_reach_the_customer(db, database_url):
    ai = FakeAi(["Wait [1]. ", search()], ["22 000 so'm [", "2, 9]", " va [7", "7].", " [3"])
    events = send(db, database_url, ai)
    shown = "".join(data["text"] for name, data in events if name == "text")
    # Before the search there was no passage 1, and there never was a 9 or a 77.
    assert shown == "Wait. 22 000 so'm [2] va. "
    assert events[-2] == ("citations", {"numbers": [2]})
    _, answer = rows(db, Message)
    assert answer.content == shown.strip()
    assert [c["number"] for c in answer.retrieved_chunks if c["cited"]] == [2]
    # The customer can open exactly the text that is in the document.
    sources = dict(events)["sources"]["sources"]
    [source] = [s for s in sources if s["number"] == 2]
    assert source["content"] == "passage 1"


def test_answer_without_facts_has_no_citations(db, database_url):
    events = send(db, database_url, FakeAi([ticket()], ["Ticket opened [1]."]))
    assert events[-2] == ("citations", {"numbers": []})


def test_loop_always_ends_and_searches_only_twice(db, database_url):
    ai = FakeAi([search()], [search()], [search()], ["I do not know."])
    events = send(db, database_url, ai)
    assert ai.tool_uses == ["must", "may", "may", "never"]
    # The second search found the same passages, so no number is used twice.
    assert [len(data["sources"]) for name, data in events if name == "sources"] == [5, 0]
    assert ai.results[1]["note"] == "Nothing new was found."
    assert "No more searches" in ai.results[2]["error"]
    assert "Write the answer" in ai.results[2]["note"]
    assert events[-1] == ("done", {})


def test_no_new_call_when_the_customer_has_waited_long_enough(db, database_url, monkeypatch):
    monkeypatch.setattr(agent, "MAX_SECONDS", -1)
    ai = FakeAi([search()], ["22 000"])
    assert send(db, database_url, ai)[-1] == ("error", {"code": "busy"})
    assert ai.tool_uses == []


def test_ticket_keeps_only_a_contact_the_customer_wrote(db, database_url):
    ai = FakeAi([ticket(contact="+998 90 000 00 00")], ["Ticket opened."])
    events = send(db, database_url, ai, "Odam bilan gaplashmoqchiman")
    [saved] = rows(db, Ticket)
    assert (saved.contact, saved.status) == (None, "open")
    assert events[1] == ("ticket", {"id": saved.id, "has_contact": False})

    # The next message brings the real number: the same ticket gets it.
    conversation_id = events[0][1]["id"]
    ai = FakeAi([ticket(contact="+998901234567")], ["Thanks."])
    message = "Raqamim +998 90 123-45-67"
    events = send(db, database_url, ai, message, conversation_id=conversation_id)
    [saved] = rows(db, Ticket)
    assert saved.contact == "+998901234567"
    assert events[1] == ("ticket", {"id": saved.id, "has_contact": True})
    assert str(saved.conversation_id) == conversation_id


def test_wrong_tool_calls_get_an_explanation(db, database_url):
    wrong = [
        ToolCall("search_documents", {}, None),
        ToolCall("create_ticket", {"summary": 5}, None),
        ToolCall("delete_documents", {}, None),
    ]
    ai = FakeAi(wrong, ["Sorry."])
    assert send(db, database_url, ai)[-1] == ("done", {})
    assert [list(result) for result in ai.results] == [["error"]] * 3
    assert rows(db, Ticket) == []


@pytest.mark.parametrize(
    ("steps", "code"),
    [
        ([[AiBusyError("Limit PerMinute")]], "busy"),
        ([[AiError("Check GEMINI_API_KEY.")]], "unavailable"),
        ([[search()], ["22 000 ", AiBusyError("The connection broke.")]], "busy"),
        ([[search()], [RuntimeError("secret detail")]], "unavailable"),
        ([[search()], [" "]], "unavailable"),
    ],
    ids=["busy", "wrong key", "breaks halfway", "bug", "empty answer"],
)
def test_customer_sees_only_a_code_when_something_fails(db, database_url, steps, code):
    events = send(db, database_url, FakeAi(*steps))
    assert events[-1] == ("error", {"code": code})
    assert "GEMINI" not in str(events) and "secret" not in str(events)
    assert [message.role for message in rows(db, Message)] == ["user"]
    # A failed call can cost money too.
    assert len([row for row in rows(db, UsageLog) if row.kind == "chat"]) == len(steps)


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"message": "  "}, 422),
        ({"message": "x" * 2001}, 422),
        ({"message": "a\x00b"}, 422),
        ({}, 422),
        ({"message": "Hi", "conversation_id": "1"}, 422),
        ({"message": "Hi", "conversation_id": str(uuid.uuid4())}, 404),
    ],
)
def test_wrong_requests_are_refused_before_any_ai_call(db, database_url, body, status):
    ai = FakeAi()
    settings = Settings(_env_file=None, database_url=database_url)
    response = TestClient(create_app(settings, db, ai)).post("/api/chat", json=body)
    assert response.status_code == status
    assert ai.tool_uses == []
    with db() as session:
        assert session.scalar(select(func.count()).select_from(Conversation)) == 0


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("Сколько стоит доставка 5 кг?", RUSSIAN),
        ("Есть доставка в Samarqand?", RUSSIAN),
        ("Уйгача 5 кг қанча туради?", UZBEK_CYRILLIC),
        ("Посилкам качон келади", UZBEK_CYRILLIC),  # Typed on a Russian keyboard.
        ("Uygacha 5 kg qancha turadi?", UZBEK_LATIN),
        ("To'lov usullari qanaqa?", UZBEK_LATIN),
        ("How long does delivery take?", ENGLISH),
        ("I want to talk to a human", ENGLISH),
    ],
)
def test_language_of_the_answer(message, language):
    assert answer_language(message) == language


def test_model_is_told_the_language_before_and_after_the_passages(db, database_url):
    ai = FakeAi([search()], ["22 000 сум [1]"])
    send(db, database_url, ai, "Сколько стоит?")
    assert ai.system.endswith("Write the whole answer in Russian.")
    assert ai.results[0]["reminder"] == "Write the answer in Russian."
