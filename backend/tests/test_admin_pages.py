"""The admin pages for conversations, tickets and usage, with a real database."""

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api.conversations import PAGE_SIZE
from app.auth import log_in, set_admin
from app.config import Settings
from app.db.models import Conversation, Message, Ticket, UsageLog
from app.limits import TODAY
from app.main import create_app
from app.tickets import open_ticket
from tests.test_save import FakeAi

CONVERSATIONS = "/api/admin/conversations"
TICKETS = "/api/admin/tickets"
USAGE = "/api/admin/usage"
PASSAGE = {
    "number": 1,
    "chunk_id": 7,
    "document_id": 3,
    "document_name": "Prices",
    "source_url": None,
    "content": "1 kg: 22 000 so'm",
    "similarity": 0.7,
    "cited": True,
}


@pytest.fixture
def db(session_factory):
    yield session_factory
    with session_factory.begin() as session:
        tables = "users, admin_sessions, login_attempts, conversations, tickets, usage_log"
        session.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
def make_client(db, database_url):
    def make(**limits):
        settings = Settings(_env_file=None, database_url=database_url, **limits)
        client = TestClient(create_app(settings, db, FakeAi()))
        with db.begin() as session:
            set_admin(session, "admin@example.com", "only for these tests")
        token = log_in(db, "198.51.100.7", "admin@example.com", "only for these tests")
        client.headers["Authorization"] = f"Bearer {token}"
        return client

    return make


def talk(db, *texts, passages=()):
    """Saves a conversation: question, answer, question... Returns its id."""
    with db.begin() as session:
        conversation = Conversation()
        session.add(conversation)
        session.flush()
        for number, content in enumerate(texts):
            is_answer = number % 2 == 1
            session.add(
                Message(
                    conversation_id=conversation.id,
                    role="assistant" if is_answer else "user",
                    content=content,
                    retrieved_chunks=list(passages) if is_answer else [],
                )
            )
            session.flush()
        return conversation.id


def log_call(db, created_at=None, kind="chat", cost="0.002", latency_ms=1000):
    with db.begin() as session:
        row = UsageLog(
            request_id="r",
            kind=kind,
            model="m",
            input_tokens=100,
            output_tokens=10,
            cost_usd=Decimal(cost),
            latency_ms=latency_ms,
        )
        if created_at is not None:
            row.created_at = created_at
        session.add(row)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", CONVERSATIONS),
        ("GET", f"{CONVERSATIONS}/{uuid.uuid4()}"),
        ("GET", TICKETS),
        ("POST", f"{TICKETS}/1/close"),
        ("GET", USAGE),
    ],
)
def test_only_for_admins(client, method, path):
    answer = client.request(method, path)
    assert (answer.status_code, answer.json()["detail"]["code"]) == (401, "not_logged_in")


def test_list_of_conversations(db, make_client):
    client = make_client()
    assert client.get(CONVERSATIONS).json() == {"conversations": [], "next": None}
    old = talk(db, "Narxi qancha? " + "x" * 300, "22 000 so'm [1].", "10 kg?", "Javob")
    failed = talk(db, "Сколько?")
    open_ticket(db, old, "Needs a human", None)

    first, second = client.get(CONVERSATIONS).json()["conversations"]
    assert (first["id"], first["answered"], first["ticket_status"]) == (str(failed), False, None)
    assert (second["id"], second["answered"], second["ticket_status"]) == (str(old), True, "open")
    assert (first["questions"], second["questions"]) == (1, 2)
    assert first["first_question"] == "Сколько?"
    assert len(second["first_question"]) == 200

    # A new message brings the old conversation back to the top.
    with db.begin() as session:
        session.add(Message(conversation_id=old, role="user", content="Rahmat"))
    assert client.get(CONVERSATIONS).json()["conversations"][0]["id"] == str(old)


def test_pages_of_conversations(db, make_client):
    client = make_client()
    expected = [str(talk(db, f"Question {n}", "Answer")) for n in range(PAGE_SIZE + 1)][::-1]
    page = client.get(CONVERSATIONS).json()
    rest = client.get(CONVERSATIONS, params={"before": page["next"]}).json()
    assert [len(page["conversations"]), len(rest["conversations"])] == [PAGE_SIZE, 1]
    assert [c["id"] for c in page["conversations"] + rest["conversations"]] == expected
    assert rest["next"] is None


def test_one_conversation(db, make_client):
    # There is no document 3 any more: the copy of its text must be enough.
    uncited = PASSAGE | {"number": 2, "cited": False}
    conversation = talk(db, "Narxi?", "22 000 so'm [1].", "10 kg?", passages=[PASSAGE, uncited])
    ticket = open_ticket(db, conversation, "Needs a human", None)
    answer = make_client().get(f"{CONVERSATIONS}/{conversation}").json()
    assert [(m["role"], m["content"]) for m in answer["messages"]] == [
        ("user", "Narxi?"),
        ("assistant", "22 000 so'm [1]."),
        ("user", "10 kg?"),
    ]
    assert [m["passages"] for m in answer["messages"][::2]] == [[], []]
    cited, other = answer["messages"][1]["passages"]
    assert cited == {
        "number": 1,
        "document_name": "Prices",
        "source_url": None,
        "content": "1 kg: 22 000 so'm",
        "cited": True,
    }
    assert other["cited"] is False
    assert answer["tickets"] == [{"id": ticket.id, "status": "open", "contact": None}]


def test_unknown_conversation(make_client):
    client = make_client()
    missing = client.get(f"{CONVERSATIONS}/{uuid.uuid4()}")
    assert (missing.status_code, missing.json()["detail"]["code"]) == (
        404,
        "conversation_not_found",
    )
    assert client.get(f"{CONVERSATIONS}/x").status_code == 422
    assert client.get(CONVERSATIONS, params={"before": 0}).status_code == 422


def test_close_a_ticket(db, make_client):
    client = make_client()
    conversation = talk(db, "Call me: +998 90 123-45-67")
    ticket = open_ticket(db, conversation, "Wants a call", "+998901234567")
    [listed] = client.get(TICKETS).json()["tickets"]
    assert listed.pop("created_at")
    assert listed == {
        "id": ticket.id,
        "summary": "Wants a call",
        "contact": "+998901234567",
        "status": "open",
        "conversation_id": str(conversation),
    }

    for _ in range(2):  # Two admins can press it at the same time.
        assert client.post(f"{TICKETS}/{ticket.id}/close").status_code == 204
    assert client.get(TICKETS).json() == {"tickets": [], "next": None}
    closed = client.get(TICKETS, params={"status": "closed"}).json()["tickets"]
    assert [t["id"] for t in closed] == [ticket.id]
    # The next problem in the same chat must not disappear in the closed ticket.
    assert open_ticket(db, conversation, "Again", None).id != ticket.id


def test_impossible_tickets(make_client):
    client = make_client()
    missing = client.post(f"{TICKETS}/123456/close")
    assert (missing.status_code, missing.json()["detail"]["code"]) == (404, "ticket_not_found")
    assert client.post(f"{TICKETS}/{10**20}/close").status_code == 422
    assert client.get(TICKETS, params={"status": "other"}).status_code == 422


def test_pages_of_tickets(db, make_client):
    with db.begin() as session:
        # Without a conversation: the ticket stays when its conversation is deleted.
        session.add_all(Ticket(summary=f"Ticket {n}") for n in range(PAGE_SIZE + 1))
    client = make_client()
    page = client.get(TICKETS).json()
    rest = client.get(TICKETS, params={"before": page["next"]}).json()
    assert (len(page["tickets"]), len(rest["tickets"]), rest["next"]) == (PAGE_SIZE, 1, None)
    assert rest["tickets"][0]["conversation_id"] is None
    with db() as session:
        assert rest["tickets"][0]["id"] == session.scalar(select(Ticket.id).order_by(Ticket.id))


def test_usage_without_data(make_client):
    answer = make_client().get(USAGE).json()
    assert len(answer["days"]) == 14
    assert answer["days"][0] | {"day": ""} == {
        "day": "",
        "questions": 0,
        "ai_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "average_call_ms": None,
    }


def test_usage_counts_like_the_budget(db, make_client):
    log_call(db, latency_ms=1000)
    log_call(db, latency_ms=2000)
    log_call(db, kind="embedding", cost="0.001", latency_ms=9)
    log_call(db, created_at=TODAY - timedelta(minutes=1), kind="embedding", cost="0.5")
    talk(db, "One", "Answer", "Two")

    answer = make_client(daily_ai_calls=6).get(USAGE).json()
    # Floats, not texts: the page calculates with them.
    assert answer["today"].pop("cost_usd") == pytest.approx(0.005)
    assert 0 < answer["today"].pop("resets_in_s") <= 25 * 3600
    assert answer["today"] == {
        "max_cost_usd": 1.0,
        "ai_calls": 2,
        "max_ai_calls": 6,
        "has_room": True,
    }
    today, yesterday = answer["days"][:2]
    assert today["day"] > yesterday["day"]
    assert (today["questions"], today["ai_calls"], today["average_call_ms"]) == (2, 2, 1500)
    assert (today["input_tokens"], today["output_tokens"]) == (300, 30)
    assert today["cost_usd"] == pytest.approx(0.005)
    assert (yesterday["ai_calls"], yesterday["average_call_ms"]) == (0, None)
    assert yesterday["cost_usd"] == pytest.approx(0.5)

    # One question reserves 4 calls, so with 2 of 5 used the chat is closed.
    assert make_client(daily_ai_calls=5).get(USAGE).json()["today"]["has_room"] is False
