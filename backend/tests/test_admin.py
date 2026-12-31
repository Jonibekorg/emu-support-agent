"""The admin login, with a real database."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import func, make_url, select, text, update

from app import create_admin
from app.api.admin import require_admin, router
from app.auth import (
    ATTEMPT_WINDOW,
    MAX_ATTEMPTS,
    SESSION_LENGTH,
    TooManyAttemptsError,
    log_in,
    set_admin,
)
from app.db.models import AdminSession, ChatRequest, LoginAttempt, User
from app.logs import JsonFormatter, logger

EMAIL = "admin@example.com"
PASSWORD = "only for these tests"
HOME = {"CF-Connecting-IP": "198.51.100.7"}
PHONE = {"CF-Connecting-IP": "198.51.100.8"}


@pytest.fixture
def db(session_factory):
    with session_factory.begin() as session:
        set_admin(session, EMAIL, PASSWORD)
    yield session_factory
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE users, admin_sessions, login_attempts CASCADE"))


def login(client, password=PASSWORD, email=EMAIL, headers=HOME):
    body = {"email": email, "password": password}
    return client.post("/api/admin/login", json=body, headers=headers)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_and_logout(client, db):
    answer = login(client, email=" Admin@Example.com ")
    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-store"
    token = answer.json()["token"]
    assert client.get("/api/admin/me", headers=bearer(token)).json() == {"email": EMAIL}

    other = login(client).json()["token"]
    assert client.post("/api/admin/logout", headers=bearer(token)).status_code == 204
    assert client.get("/api/admin/me", headers=bearer(token)).status_code == 401
    assert client.get("/api/admin/me", headers=bearer(other)).status_code == 200


def test_password_and_token_are_not_saved(client, db):
    token = login(client).json()["token"]
    with db() as session:
        stored = session.scalar(select(User.password_hash))
        assert stored.startswith("$argon2id$")
        assert PASSWORD not in stored
        assert session.scalar(select(AdminSession.token_hash)) != token


def test_same_answer_for_unknown_email_and_wrong_password(client, db):
    wrong_password = login(client, password="something else")
    unknown_email = login(client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == {"detail": {"code": "wrong_login"}}


@pytest.mark.parametrize("headers", [{}, bearer("wrong"), bearer(""), {"Authorization": "Basic x"}])
def test_without_a_session_nothing_opens(client, db, headers):
    for method, path in (("GET", "/api/admin/me"), ("POST", "/api/admin/logout")):
        answer = client.request(method, path, headers=headers)
        assert answer.status_code == 401
        assert answer.json() == {"detail": {"code": "not_logged_in"}}


def test_every_route_of_the_admin_router_is_protected():
    routes = [route for route in router.routes if isinstance(route, APIRoute)]
    assert routes
    for route in routes:
        assert require_admin in [d.call for d in route.dependant.dependencies]


def test_a_session_ends_by_itself(client, db):
    token = login(client).json()["token"]
    with db.begin() as session:
        session.execute(update(AdminSession).values(expires_at=func.now()))
    assert client.get("/api/admin/me", headers=bearer(token)).status_code == 401
    login(client)
    with db() as session:  # The old one was deleted.
        ends = session.scalars(select(AdminSession.expires_at - func.now())).all()
    assert len(ends) == 1
    assert SESSION_LENGTH - timedelta(minutes=1) < ends[0] <= SESSION_LENGTH


def test_guessing_is_stopped(client, db):
    for _ in range(MAX_ATTEMPTS):
        assert login(client, password="wrong guess").status_code == 401
    # Now even the right password does not help.
    blocked = login(client)
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "too_many_attempts"
    assert 800 < blocked.json()["detail"]["retry_after_s"] <= 901
    # Another address is not blocked, and the chat does not count these attempts.
    assert login(client, headers=PHONE).status_code == 200
    with db() as session:
        assert session.scalar(select(func.count()).select_from(ChatRequest)) == 0

    with db.begin() as session:
        session.execute(
            update(LoginAttempt).values(created_at=LoginAttempt.created_at - ATTEMPT_WINDOW)
        )
    assert login(client).status_code == 200
    with db() as session:  # No addresses stay behind.
        assert session.scalar(select(func.count()).select_from(LoginAttempt)) == 0


def test_a_right_password_starts_the_count_again(client, db):
    for _ in range(2):
        for _ in range(MAX_ATTEMPTS - 1):
            assert login(client, password="wrong guess").status_code == 401
        assert login(client).status_code == 200


def test_guesses_in_the_same_moment_all_count(db):
    def guess(_):
        try:
            return log_in(db, "198.51.100.7", EMAIL, "wrong guess")
        except TooManyAttemptsError:
            return "blocked"

    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(guess, range(10)))
    assert results.count(None) == MAX_ATTEMPTS
    assert results.count("blocked") == 10 - MAX_ATTEMPTS


def test_a_new_password_closes_old_sessions(client, db):
    token = login(client).json()["token"]
    with db.begin() as session:
        assert set_admin(session, EMAIL.upper(), "another long password") is False
    assert client.get("/api/admin/me", headers=bearer(token)).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password="another long password").status_code == 200


def test_a_short_password_is_refused(session):
    with pytest.raises(ValueError, match="12 to 200"):
        set_admin(session, EMAIL, "short")


@pytest.mark.parametrize(
    "body",
    [
        {"email": EMAIL, "password": ""},
        {"email": EMAIL, "password": "x" * 201},
        {"email": EMAIL},
    ],
)
def test_bad_input_is_refused(client, db, body):
    answer = client.post("/api/admin/login", json=body)
    assert answer.status_code == 422
    assert "x" * 201 not in answer.text  # The input is never repeated.


def test_odd_characters_do_not_crash(client, db):
    assert login(client, password="a\x00b", email="a\x00b").status_code == 401
    json_type = {"Content-Type": "application/json"}
    for broken, status in (
        (b'{"email": "admin@example.com", "password": "\\ud800"}', 401),
        (b'{"email": "\\ud800", "password": "x"}', 422),
    ):
        answer = client.post("/api/admin/login", content=broken, headers=json_type)
        assert answer.status_code == status


def test_nothing_secret_in_the_logs(client, db):
    lines = []

    class Keep(logging.Handler):
        def emit(self, record):
            lines.append(JsonFormatter().format(record))

    handler = Keep()
    logger.addHandler(handler)
    try:
        token = login(client).json()["token"]
        client.get("/api/admin/me", headers=bearer(token))
        for _ in range(MAX_ATTEMPTS + 1):
            login(client, password="wrong guess")
    finally:
        logger.removeHandler(handler)
    text_of_logs = "\n".join(lines)
    assert "login_failed" in text_of_logs
    assert "login_blocked" in text_of_logs
    for secret in (PASSWORD, "wrong guess", EMAIL, token, HOME["CF-Connecting-IP"]):
        assert secret not in text_of_logs


def test_the_command_creates_an_admin(db, database_url, monkeypatch, capsys):
    hidden = iter([database_url, "a new long password", "a new long password"])
    monkeypatch.setattr("sys.argv", ["create_admin", "--online"])
    monkeypatch.setattr(create_admin, "getpass", lambda _: next(hidden))
    monkeypatch.setattr("builtins.input", lambda _: "Second@Example.com")
    create_admin.main()
    printed = capsys.readouterr().out
    assert "The admin is ready." in printed
    assert "a new long password" not in printed
    assert log_in(db, "198.51.100.7", "second@example.com", "a new long password")


def test_the_command_explains_a_failed_connection(database_url, monkeypatch):
    wrong = make_url(database_url).set(password="secret-of-the-database")
    address = wrong.set(database="does_not_exist").render_as_string(hide_password=False)
    hidden = iter([address, "a new long password", "a new long password"])
    monkeypatch.setattr("sys.argv", ["create_admin", "--online"])
    monkeypatch.setattr(create_admin, "getpass", lambda _: next(hidden))
    monkeypatch.setattr("builtins.input", lambda _: EMAIL)
    with pytest.raises(SystemExit) as stopped:
        create_admin.main()
    message = str(stopped.value)
    assert "No connection to the database" in message
    assert "connection failed" in message
    assert "secret-of-the-database" not in message


def test_neon_is_reached_with_direct_encryption():
    neon = "postgresql://u:p%40ss@ep-x.eu-central-1.aws.neon.tech/neondb"
    for address in (neon, f"{neon}?sslmode=verify-full&channel_binding=require"):
        url = make_url(create_admin._online_url(address))
        assert url.password == "p@ss"
        assert url.query["sslnegotiation"] == "direct"
        assert url.query["sslmode"] == ("verify-full" if "verify" in address else "require")
    # Our own test database has no encryption.
    assert not make_url(create_admin._online_url("postgresql://u:p@localhost/db")).query
