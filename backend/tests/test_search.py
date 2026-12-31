"""Search: a real database, but a fake AI that gives each question a chosen vector."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.ai import AiError, EmbeddingBatch
from app.db.models import EMBEDDING_SIZE, Chunk, Document, UsageLog
from app.search import search_documents


def vector(x: float, y: float) -> list[float]:
    return [x, y] + [0.0] * (EMBEDDING_SIZE - 2)


class FakeAi:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.questions = []

    def embed_question(self, question):
        self.questions.append(question)
        if self.error:
            raise self.error
        return EmbeddingBatch([vector(1, 0)], "fake-model", 10, Decimal("0.000002"), 5)


@pytest.fixture
def db(session_factory):
    yield session_factory
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE documents, chunks, usage_log"))


def add_document(db, name, chunks, status="ready"):
    """`chunks` is a list of (content, vector)."""
    with db.begin() as session:
        document = Document(
            name=name,
            source_type="url",
            source_url=f"https://emu.uz/{name}",
            content_hash=name,
            status=status,
        )
        session.add(document)
        session.flush()
        for position, (content, embedding) in enumerate(chunks):
            session.add(
                Chunk(
                    document_id=document.id,
                    position=position,
                    content=content,
                    embedding=embedding,
                )
            )
        return document.id


def search(db, ai=None, question="Narxi qancha?", **options):
    return search_documents(db, ai or FakeAi(), question, request_id="test", **options)


def test_best_passages_come_first_with_their_source(db):
    add_document(db, "contact", [("far", vector(0, 1))])
    # Longer vectors with the same direction mean the same: only the direction counts.
    faq = add_document(db, "faq", [("near", vector(1, 1)), ("exact", vector(3, 0))])
    passages = search(db)
    assert [passage.content for passage in passages] == ["exact", "near", "far"]
    assert [round(passage.similarity, 2) for passage in passages] == [1, 0.71, 0]
    best = passages[0]
    assert (best.document_id, best.document_name) == (faq, "faq")
    assert best.source_url == "https://emu.uz/faq"


def test_gives_only_the_top_five(db):
    add_document(db, "faq", [(str(i), vector(1, i)) for i in range(8)])
    assert [passage.content for passage in search(db)] == ["0", "1", "2", "3", "4"]
    assert len(search(db, limit=2)) == 2


def test_only_ready_documents_are_searched(db):
    add_document(db, "failed", [("old", vector(1, 0))], status="failed")
    add_document(db, "processing", [("half", vector(1, 0))], status="processing")
    assert search(db) == []


def test_deleted_document_is_not_found(db):
    document_id = add_document(db, "faq", [("text", vector(1, 0))])
    assert len(search(db)) == 1
    with db.begin() as session:
        session.delete(session.get(Document, document_id))
    assert search(db) == []


def test_cost_is_saved(db):
    search(db)
    with db() as session:
        usage = session.scalars(select(UsageLog)).one()
    assert (usage.kind, usage.request_id) == ("embedding", "test")
    assert usage.cost_usd == Decimal("0.000002")


def test_spaces_are_cleaned_and_an_empty_question_costs_nothing(db):
    ai = FakeAi()
    assert search(db, ai, " \n ") == []
    assert ai.questions == []
    search(db, ai, "  Narxi \n qancha? ")
    assert ai.questions == ["Narxi qancha?"]


def test_ai_error_is_passed_on(db):
    with pytest.raises(AiError, match="busy"):
        search(db, FakeAi(AiError("busy")))
