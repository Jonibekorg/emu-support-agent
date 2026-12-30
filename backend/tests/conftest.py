"""Shared test setup. Tests use a real Postgres, but never a real AI model."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app.config import Settings
from app.db.session import make_session_factory
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_URL = "postgresql://postgres:postgres@127.0.0.1:5433/emu_support_test"


def alembic_config(url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    """An empty test database with all migrations applied."""
    raw = os.environ.get("TEST_DATABASE_URL", DEFAULT_URL)
    url = make_url(Settings(_env_file=None, database_url=raw).database_url)
    if not (url.database or "").endswith("_test"):
        pytest.exit("The test database name must end with _test: tests erase it.", 1)

    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    full_url = url.render_as_string(hide_password=False)
    command.upgrade(alembic_config(full_url), "head")
    return full_url


@pytest.fixture(scope="session")
def session_factory(database_url):
    return make_session_factory(database_url)


@pytest.fixture
def client(database_url, session_factory):
    settings = Settings(_env_file=None, database_url=database_url)
    return TestClient(create_app(settings, session_factory))


@pytest.fixture
def session(session_factory):
    """A database session whose changes are undone after the test."""
    with session_factory() as session:
        yield session
        session.rollback()
