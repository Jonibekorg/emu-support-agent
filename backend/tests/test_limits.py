"""The limit for every visitor and the daily budget: a real database, but a fake AI."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from types import SimpleNamespace

import anyio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from starlette.requests import ClientDisconnect, Request

from app.api.chat import ChatStream, _events
from app.config import Settings
from app.db.models import ChatRequest, Conversation, Message, UsageLog
from app.limits import (
    EVALUATION,
    EVALUATION_PER_DAY,
    EVALUATION_PER_MINUTE,
    MAX_ANSWER_TIME,
    MAX_MESSAGE_USD,
    TODAY,
    LimitError,
    admit,
    client_address,
    finish,
)
from app.main import create_app
from tests.test_chat import FakeAi

HOME = {"CF-Connecting-IP": "198.51.100.7"}
PHONE = {"CF-Connecting-IP": "198.51.100.8"}


@pytest.fixture
def db(session_factory):
    yield session_factory
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE usage_log, chat_requests, conversations CASCADE"))


@pytest.fixture
def make_client(db, database_url):
    def make(answers=20, **limits):
        settings = Settings(_env_file=None, database_url=database_url, **limits)
        ai = FakeAi(*[["Hello."] for _ in range(answers)])
        return SimpleNamespace(http=TestClient(create_app(settings, db, ai)), ai=ai)

    return make


def write(client, headers=HOME, **body):
    return client.http.post("/api/chat", json={"message": "Salom"} | body, headers=headers)


def count(db, table):
    with db() as session:
        return session.scalar(select(func.count()).select_from(table))


def spend(db, usd="0", calls=1, when=None, kind="chat"):
    with db.begin() as session:
        for _ in range(calls):
            session.add(
                UsageLog(
                    request_id="earlier",
                    kind=kind,
                    model="fake",
                    input_tokens=1,
                    output_tokens=1,
                    cost_usd=Decimal(usd),
                    latency_ms=1,
                    created_at=func.now() if when is None else when,
                )
            )


def move_back(db, by):
    with db.begin() as session:
        session.execute(update(ChatRequest).values(created_at=ChatRequest.created_at - by))


def test_visitor_limit_per_minute(db, make_client):
    client = make_client(messages_per_minute=2)
    assert [write(client).status_code for _ in range(3)] == [200, 200, 429]
    refused = write(client)
    detail = refused.json()["detail"]
    assert detail["code"] == "too_many_messages"
    assert 50 <= detail["retry_after_s"] <= 61
    assert refused.headers["retry-after"] == str(detail["retry_after_s"])
    # A refused message costs nothing and leaves nothing.
    assert len(client.ai.tool_uses) == 2
    assert [count(db, t) for t in (Conversation, ChatRequest, Message)] == [2, 2, 4]

    assert write(client, PHONE).status_code == 200  # Another visitor is not affected.
    move_back(db, timedelta(seconds=61))
    assert write(client).status_code == 200


def test_visitor_limit_per_day(db, make_client):
    client = make_client(messages_per_day=1)
    assert write(client).status_code == 200
    detail = write(client).json()["detail"]
    assert detail["code"] == "too_many_messages"
    assert 0 < detail["retry_after_s"] <= 25 * 3600
    move_back(db, timedelta(days=1))
    assert write(client).status_code == 200


def test_a_faked_forwarded_address_does_not_help(make_client):
    client = make_client(messages_per_minute=1)
    fake = [
        HOME | {"X-Forwarded-For": f"203.0.113.{i}", "True-Client-IP": "1.1.1.1"} for i in (1, 2)
    ]
    assert [write(client, headers).status_code for headers in fake] == [200, 429]


@pytest.mark.parametrize(
    ("header", "address"),
    [
        ("198.51.100.7", "198.51.100.7"),
        (" 198.51.100.7 ", "198.51.100.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("::ffff:198.51.100.7", "198.51.100.7"),
        ("nonsense", "unknown"),
        (None, "10.0.0.1"),
    ],
)
def test_visitor_address(header, address):
    headers = [(b"cf-connecting-ip", header.encode())] if header else []
    request = Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1)})
    assert client_address(request) == address


def test_budget_in_dollars(db, make_client):
    client = make_client(daily_budget_usd="1")
    room = 1 - MAX_MESSAGE_USD
    spend(db, room)
    assert write(client).status_code == 200  # Exactly enough. The fake answer cost $0.00008.
    refused = write(client, PHONE)
    assert refused.status_code == 503
    assert refused.json()["detail"]["code"] == "daily_limit"
    assert 0 < int(refused.headers["retry-after"]) <= 25 * 3600
    assert len(client.ai.tool_uses) == 1


def test_budget_in_ai_calls(db, make_client):
    client = make_client(daily_ai_calls=10)
    spend(db, calls=6)
    spend(db, calls=5, kind="embedding")  # Google counts these separately.
    assert write(client).status_code == 200
    assert write(client).json()["detail"]["code"] == "daily_limit"


def test_budget_starts_again_at_midnight_in_california(db, make_client):
    client = make_client(daily_budget_usd="1")
    spend(db, "5", when=TODAY - timedelta(seconds=1))
    assert write(client).status_code == 200
    spend(db, "5", when=TODAY)
    assert write(client).status_code == 503


def test_zero_closes_the_chat(make_client):
    for limit in ("messages_per_minute", "messages_per_day", "daily_budget_usd", "daily_ai_calls"):
        assert write(make_client(**{limit: 0})).status_code in (429, 503)


@pytest.mark.parametrize(
    ("limits", "same_visitor", "code"),
    [
        ({"messages_per_minute": 1}, True, "too_many_messages"),
        ({"daily_budget_usd": MAX_MESSAGE_USD}, False, "busy"),
    ],
    ids=["visitor", "budget"],
)
def test_only_one_of_many_at_the_same_moment(db, database_url, limits, same_visitor, code):
    settings = Settings(_env_file=None, database_url=database_url, **limits)
    ready = Barrier(8)

    def one(number):
        with db() as session:
            session.execute(select(1))  # Connected before the start, so all are equally fast.
            session.rollback()
            ready.wait(timeout=10)
            try:
                with session.begin():
                    admit(session, settings, "home" if same_visitor else str(number), str(number))
            except LimitError as error:
                return error.code
            return "ok"

    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(one, range(8))) == sorted(["ok"] + [code] * 7)


def test_reserved_money_comes_back(db, make_client):
    client = make_client(daily_budget_usd=MAX_MESSAGE_USD + Decimal("0.01"))
    # Another answer is still running, or the server crashed while it ran.
    with db.begin() as session:
        session.add(ChatRequest(request_id="running", address="x"))
    refused = write(client)
    assert (refused.status_code, refused.json()["detail"]["code"]) == (503, "busy")
    move_back(db, MAX_ANSWER_TIME)
    # These end normally or with an error, so each one gives its reservation back.
    assert write(client).status_code == 200
    client.ai.steps = [[RuntimeError("bug")], ["Hello."]]
    assert "event: error" in write(client).text
    assert "event: done" in write(client).text


@pytest.mark.parametrize("pieces_before_leaving", [0, 2])
def test_customer_who_leaves_is_counted_at_once(db, pieces_before_leaving):
    with db.begin() as session:
        session.add(ChatRequest(request_id="left", address="x"))
    order = []

    class FakeAgent:
        def answer(self, message, earlier):
            try:
                while True:
                    yield "text", {"text": "Hel"}
            finally:
                order.append("cost logged")

    def when_over():
        order.append("money back")
        finish(db, "left")

    # This variable keeps the generator alive, so Python cannot clean it up by luck.
    events = _events(FakeAgent(), uuid.uuid4(), "Salom", [], "left")
    sent = 0

    async def send(message):
        nonlocal sent
        sent += message["type"] == "http.response.body"
        if sent >= pieces_before_leaving:
            raise OSError("The customer closed the page.")

    async def run():
        with suppress(ClientDisconnect):
            scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
            await ChatStream(events, when_over)(scope, None, send)

    anyio.run(run)
    assert order == ["cost logged", "money back"][0 if pieces_before_leaving else 1 :]
    with db() as session:
        assert session.scalar(select(ChatRequest.finished_at)) is not None


def test_unknown_conversation_reserves_nothing(db, make_client):
    assert write(make_client(), conversation_id=str(uuid.uuid4())).status_code == 404
    assert count(db, ChatRequest) == 0


def test_old_addresses_are_deleted(db, make_client):
    client = make_client()
    write(client)
    move_back(db, timedelta(days=2, minutes=1))
    write(client, PHONE)
    with db() as session:
        assert session.scalars(select(ChatRequest.address)).all() == ["198.51.100.8"]


def test_address_is_never_logged(make_client, capsys):
    client = make_client(messages_per_minute=1)
    write(client), write(client)
    output = capsys.readouterr().out
    assert "chat_refused" in output
    assert "198.51.100.7" not in output


EVAL_KEY = "only-for-these-tests-0123456789-abcdef"
EVAL = HOME | {"X-Eval-Key": EVAL_KEY}


def test_evaluation_has_its_own_limit(db, make_client):
    client = make_client(messages_per_minute=1, eval_key=f" {EVAL_KEY}\n")
    assert write(client).status_code == 200
    assert write(client).status_code == 429
    # The same computer, but with the key.
    codes = [write(client, EVAL).status_code for _ in range(EVALUATION_PER_MINUTE + 1)]
    assert codes == [200] * EVALUATION_PER_MINUTE + [429]
    with db() as session:
        saved = session.scalars(select(ChatRequest.address)).all()
    assert saved == ["198.51.100.7"] + [EVALUATION] * EVALUATION_PER_MINUTE

    # The evaluation does not use up the messages of the visitor, or the other way round.
    move_back(db, timedelta(seconds=61))
    assert write(client).status_code == 200


def test_evaluation_limit_per_day(db, make_client):
    client = make_client(eval_key=EVAL_KEY)
    with db.begin() as session:
        for number in range(EVALUATION_PER_DAY):
            request = ChatRequest(request_id=str(number), address=EVALUATION)
            request.created_at = request.finished_at = func.greatest(
                TODAY, func.now() - timedelta(minutes=2)
            )
            session.add(request)
    assert write(client, EVAL).json()["detail"]["code"] == "too_many_messages"
    assert write(client).status_code == 200


@pytest.mark.parametrize("limit", ["daily_budget_usd", "daily_ai_calls"])
def test_the_budget_also_stops_the_evaluation(make_client, limit):
    client = make_client(eval_key=EVAL_KEY, **{limit: 0})
    assert write(client, EVAL).json()["detail"]["code"] == "daily_limit"
    assert client.ai.tool_uses == []


@pytest.mark.parametrize(
    ("right", "sent"),
    [
        (EVAL_KEY, "wrong"),
        (EVAL_KEY, ""),
        (EVAL_KEY, "ключ".encode()),
        ("", ""),  # Without a key in the settings nobody gets in, also not with an empty one.
        ("", EVAL_KEY),
    ],
)
def test_wrong_eval_key(db, make_client, right, sent):
    client = make_client(eval_key=right)
    refused = write(client, HOME | {"X-Eval-Key": sent})
    assert (refused.status_code, refused.json()) == (401, {"detail": {"code": "wrong_eval_key"}})
    assert [count(db, t) for t in (Conversation, ChatRequest, Message)] == [0, 0, 0]
    assert client.ai.tool_uses == []


def test_eval_key_opens_nothing_else_and_is_never_logged(make_client, capsys):
    client = make_client(eval_key=EVAL_KEY)
    write(client, EVAL)
    write(client, HOME | {"X-Eval-Key": EVAL_KEY + "x"})
    for headers in (EVAL, {"Authorization": f"Bearer {EVAL_KEY}"}):
        assert client.http.get("/api/admin/conversations", headers=headers).status_code == 401
    output = capsys.readouterr().out
    assert "wrong_eval_key" in output
    assert EVAL_KEY not in output


def test_short_eval_key_is_refused_without_showing_it():
    with pytest.raises(ValueError, match="at least 32") as error:
        Settings(_env_file=None, database_url="postgresql://x", eval_key="too-short")
    assert "too-short" not in str(error.value)
