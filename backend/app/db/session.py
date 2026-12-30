"""Database connection."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    # pool_pre_ping: Neon sleeps when idle and closes connections, so test each one before use.
    # prepare_threshold=None: prepared statements can break behind Neon's connection pooler.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )


def make_session_factory(url: str) -> sessionmaker[Session]:
    return sessionmaker(make_engine(url))
