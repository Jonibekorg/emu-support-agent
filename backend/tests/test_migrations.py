"""The migrations must build exactly the tables described in models.py."""

import pytest
from alembic import command
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from app.db.models import EMBEDDING_SIZE, Chunk, Document
from tests.conftest import alembic_config


def test_migrations_match_models(database_url):
    command.check(alembic_config(database_url))


def add_document(session, content_hash: str) -> int:
    values = {"name": "Tariffs", "source_type": "text", "content_hash": content_hash}
    return session.scalar(insert(Document).values(values).returning(Document.id))


def test_same_content_cannot_be_stored_twice(session):
    add_document(session, "same")
    with pytest.raises(IntegrityError):
        add_document(session, "same")


def test_deleting_a_document_deletes_its_chunks(session):
    document_id = add_document(session, "a")
    session.add(
        Chunk(document_id=document_id, position=0, content="text", embedding=[0.1] * EMBEDDING_SIZE)
    )
    session.flush()
    session.delete(session.get(Document, document_id))
    session.flush()
    assert session.scalars(select(Chunk)).all() == []
