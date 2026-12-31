"""The admin API for documents: a real database, but a fake AI and no internet."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from app.ai import AiError
from app.api import documents
from app.auth import log_in, set_admin
from app.config import Settings
from app.db.models import ChatRequest, Chunk, Document
from app.ingest.extract import DocumentError
from app.ingest.fetch import WebDocument
from app.ingest.save import STUCK_AFTER
from app.main import create_app
from tests.test_save import LONG_TEXT, FakeAi

PATH = "/api/admin/documents"


@pytest.fixture
def db(session_factory):
    yield session_factory
    with session_factory.begin() as session:
        tables = (
            "users, admin_sessions, login_attempts, documents, chunks, usage_log, chat_requests"
        )
        session.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
def make_client(db, database_url):
    def make(ai=None, **limits):
        settings = Settings(_env_file=None, database_url=database_url, **limits)
        client = TestClient(create_app(settings, db, ai or FakeAi()))
        with db.begin() as session:
            set_admin(session, "admin@example.com", "only for these tests")
        token = log_in(db, "198.51.100.7", "admin@example.com", "only for these tests")
        client.headers["Authorization"] = f"Bearer {token}"
        return client

    return make


def add_text(client, content="Yetkazib berish 1 kg: 22 000 so'm", name="Prices"):
    return client.post(f"{PATH}/file", params={"name": name}, content=content.encode())


def documents_of(client):
    return client.get(PATH).json()["documents"]


def unfinished(db):
    with db() as session:
        query = select(func.count()).where(ChatRequest.finished_at.is_(None))
        return session.scalar(query)


def test_add_list_and_delete(db, make_client):
    client = make_client()
    added = add_text(client, LONG_TEXT, name="  My\n prices ")
    assert added.status_code == 202
    assert added.json()["is_new"] is True
    [document] = documents_of(client)
    assert (document["name"], document["status"], document["error"]) == ("My prices", "ready", None)
    assert document["source_type"] == "text"
    assert document["passages"] > 50
    assert unfinished(db) == 0

    assert client.delete(f"{PATH}/{document['id']}").status_code == 204
    assert documents_of(client) == []
    with db() as session:
        assert session.scalar(select(func.count()).select_from(Chunk)) == 0
    missing = client.delete(f"{PATH}/{document['id']}")
    assert (missing.status_code, missing.json()["detail"]["code"]) == (404, "document_not_found")


@pytest.mark.parametrize("number", ["99999999999999999999", "x"])
def test_impossible_id(make_client, number):
    assert make_client().delete(f"{PATH}/{number}").status_code == 422


def test_same_text_again_costs_nothing(db, make_client):
    ai = FakeAi()
    client = make_client(ai)
    first = add_text(client).json()
    again = add_text(client, name="Other name").json()
    assert again == first | {"is_new": False}
    assert ai.calls == 1
    assert unfinished(db) == 0


def test_web_page(make_client, monkeypatch):
    page = WebDocument("Savollar", "Yetkazish 24 soat.", "https://emu.uz/uz/faq")
    monkeypatch.setattr(documents, "url_to_text", lambda url: page)
    client = make_client()
    assert client.post(f"{PATH}/url", json={"url": " https://emu.uz/uz/faq "}).status_code == 202
    [document] = documents_of(client)
    assert document["name"] == "Savollar"
    assert document["source_url"] == "https://emu.uz/uz/faq"

    # The same page with a new text: refused, and the reserved money is free again.
    new = WebDocument("Savollar", "Yetkazish 48 soat.", "https://emu.uz/uz/faq")
    monkeypatch.setattr(documents, "url_to_text", lambda url: new)
    refused = client.post(f"{PATH}/url", json={"url": "https://emu.uz/uz/faq"})
    assert refused.status_code == 422
    assert "Delete it first" in refused.json()["detail"]["message"]


def test_refused_page_gives_the_money_back(db, make_client, monkeypatch):
    def fail(url):
        raise DocumentError("This website does not exist.")

    monkeypatch.setattr(documents, "url_to_text", fail)
    answer = make_client().post(f"{PATH}/url", json={"url": "https://nope.invalid"})
    assert answer.json()["detail"] == {
        "code": "bad_document",
        "message": "This website does not exist.",
    }
    assert unfinished(db) == 0


@pytest.mark.parametrize(
    ("content", "message"),
    [(b"", "no text"), (b"%PDF-1.7 broken", "damaged"), (b"PK\x00\x01", "not a PDF or a text")],
)
def test_unusable_files(make_client, content, message):
    answer = make_client().post(f"{PATH}/file", params={"name": "x"}, content=content)
    assert answer.status_code == 422
    assert message in answer.json()["detail"]["message"]


def test_a_huge_file_is_stopped(make_client, monkeypatch):
    monkeypatch.setattr(documents, "MAX_BYTES", 1000)
    answer = add_text(make_client(), "a" * 1001)
    assert answer.status_code == 422
    assert "larger than" in answer.json()["detail"]["message"]


def test_failed_ai_is_shown_and_can_be_tried_again(db, make_client):
    ai = FakeAi(AiError("The AI service is busy."))
    client = make_client(ai)
    assert add_text(client).status_code == 202
    [document] = documents_of(client)
    assert (document["status"], document["error"]) == ("failed", "The AI service is busy.")
    assert unfinished(db) == 0
    ai.error = None
    assert add_text(client).json()["is_new"] is True
    assert [d["status"] for d in documents_of(client)] == ["ready"]


def test_stopped_server_is_shown_as_failed(db, make_client):
    client = make_client()
    add_text(client)
    with db.begin() as session:
        old = Document.created_at - STUCK_AFTER
        session.execute(update(Document).values(status="processing", created_at=old))
    [document] = documents_of(client)
    assert document["status"] == "failed"
    assert "Add it again" in document["error"]


def test_no_money_left_means_no_ai_call(db, make_client):
    ai = FakeAi()
    client = make_client(ai, daily_budget_usd="0")
    answer = add_text(client)
    assert answer.status_code == 503
    assert answer.json()["detail"]["code"] == "daily_limit"
    assert ai.calls == 0
    assert documents_of(client) == []


def test_only_for_admins(db, make_client):
    client = make_client()
    del client.headers["Authorization"]
    for method, path in (
        ("GET", PATH),
        ("POST", f"{PATH}/file?name=x"),
        ("POST", f"{PATH}/url"),
        ("DELETE", f"{PATH}/1"),
    ):
        body = {"json": {"url": "https://emu.uz"}} if method == "POST" else {}
        assert client.request(method, path, **body).status_code == 401
