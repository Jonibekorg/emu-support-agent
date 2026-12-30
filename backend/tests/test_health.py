import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app

ORIGIN = "https://emu-support.example"
# Nothing listens on port 1, so every connection fails at once.
DEAD_DATABASE = "postgresql://nobody:secret-password@127.0.0.1:1/none"


def make_settings(**values) -> Settings:
    return Settings(_env_file=None, **{"database_url": DEAD_DATABASE, **values})


def test_health_is_ok_when_database_answers(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_fails_without_leaking_when_database_is_down(capsys):
    client = TestClient(create_app(make_settings()))
    response = client.get("/health")
    assert response.status_code == 503
    assert "secret-password" not in response.text + capsys.readouterr().out


def test_cors_allows_only_our_frontend():
    client = TestClient(create_app(make_settings(frontend_origin=ORIGIN + "/")))
    ours = client.get("/health", headers={"Origin": ORIGIN})
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert ours.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in other.headers


def test_wildcard_origin_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(frontend_origin="*")


def test_every_request_is_logged_with_its_id(capsys):
    client = TestClient(create_app(make_settings()))
    response = client.get("/missing")
    entry = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert entry["request_id"] == response.headers["x-request-id"]
    assert (entry["path"], entry["status"]) == ("/missing", 404)
    assert entry["latency_ms"] >= 0
