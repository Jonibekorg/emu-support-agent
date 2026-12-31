"""Saving documents: a real database, but a fake AI."""

import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text, update

from app.ai import BATCH_SIZE, AiError, EmbeddingBatch
from app.db.models import EMBEDDING_SIZE, Chunk, Document, UsageLog
from app.ingest import save
from app.ingest.chunk import split_text
from app.ingest.extract import DocumentError

SHORT_TEXT = "Yetkazib berish 1 kg: 22 000 so'm"
LONG_TEXT = "Доставка по городу стоит 22 000 сум. " * 1500  # More than 50 chunks: two calls.


class FakeAi:
    """Counts its calls, and can fail at a chosen call."""

    def __init__(self, error: Exception | None = None, fail_at_call: int = 1):
        self.error = error
        self.fail_at_call = fail_at_call
        self.calls = 0

    def embed_document(self, title, chunks):
        for start in range(0, len(chunks), BATCH_SIZE):
            self.calls += 1
            if self.error and self.calls == self.fail_at_call:
                raise self.error
            vectors = [[0.5] * EMBEDDING_SIZE for _ in chunks[start : start + BATCH_SIZE]]
            yield EmbeddingBatch(vectors, "fake-model", 10, Decimal("0.000002"), 5)


@pytest.fixture
def db(session_factory):
    """save_document really saves, so these tests clean up after themselves."""
    yield session_factory
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE documents, chunks, usage_log"))


def save_text(db, ai, content=SHORT_TEXT, **changes):
    values = {"name": "FAQ", "source_type": "url", "source_url": "https://emu.uz/uz/faq"}
    return save.save_document(db, ai, text=content, request_id="test", **values | changes)


def count(db, table) -> int:
    with db() as session:
        return session.scalar(select(func.count()).select_from(table))


def test_saves_the_document_its_chunks_and_the_cost(db):
    document = save_text(db, FakeAi(), LONG_TEXT)
    assert (document.status, document.error) == ("ready", None)
    with db() as session:
        chunks = session.scalars(select(Chunk).order_by(Chunk.position)).all()
        usage = session.scalars(select(UsageLog)).all()
    # The saved text has no "title: ..." in front, so a citation shows the real passage.
    assert [chunk.content for chunk in chunks] == split_text(LONG_TEXT)
    assert len(usage) == 2
    assert usage[0].kind == "embedding" and usage[0].cost_usd == Decimal("0.000002")


def test_same_text_twice_adds_nothing(db):
    ai = FakeAi()
    first = save_text(db, ai)
    second = save_text(db, ai, name="Another name", source_url="https://emu.uz/other")
    assert (second.id, second.name) == (first.id, "FAQ")
    assert (ai.calls, count(db, Document), count(db, Chunk), count(db, UsageLog)) == (1, 1, 1, 1)


def test_two_saves_at_the_same_moment_do_the_work_once(db):
    ai_started, may_finish = threading.Event(), threading.Event()

    class SlowAi(FakeAi):
        def embed_document(self, title, chunks):
            ai_started.set()
            assert may_finish.wait(10)
            yield from super().embed_document(title, chunks)

    slow_ai, other_ai = SlowAi(), FakeAi()
    with ThreadPoolExecutor() as pool:
        first = pool.submit(save_text, db, slow_ai)
        assert ai_started.wait(10)
        try:
            second = save_text(db, other_ai)  # The first save is still waiting for the AI.
        finally:
            may_finish.set()
        assert second.status == "processing"
        assert first.result().status == "ready"
    assert first.result().id == second.id
    assert (slow_ai.calls, other_ai.calls, count(db, Chunk)) == (1, 0, 1)


def test_many_saves_at_once_make_one_document(db):
    ai = FakeAi()
    with ThreadPoolExecutor(8) as pool:
        ids = {d.id for d in pool.map(lambda _: save_text(db, ai), range(8))}
    assert len(ids) == 1
    assert (ai.calls, count(db, Document), count(db, Chunk)) == (1, 1, 1)


def test_error_halfway_saves_no_chunks_and_can_be_tried_again(db):
    broken = save_text(db, FakeAi(AiError("The AI is busy."), fail_at_call=2), LONG_TEXT)
    assert (broken.status, broken.error) == ("failed", "The AI is busy.")
    assert count(db, Chunk) == 0
    assert count(db, UsageLog) == 1  # The first call worked, so its cost stays.

    fixed = save_text(db, FakeAi(), LONG_TEXT)
    assert (fixed.id, fixed.status, fixed.error) == (broken.id, "ready", None)
    assert count(db, Chunk) == len(split_text(LONG_TEXT))


def test_unknown_error_is_raised_but_its_text_is_not_saved(db):
    with pytest.raises(RuntimeError):
        save_text(db, FakeAi(RuntimeError("secret detail")))
    with db() as session:
        document = session.scalars(select(Document)).one()
    assert document.status == "failed"
    assert "secret" not in document.error


def test_stuck_document_can_be_taken_over_and_the_old_save_changes_nothing(db):
    class StuckAi(FakeAi):
        """While it works, 11 minutes pass and somebody saves the same text again."""

        def embed_document(self, title, chunks):
            with db.begin() as session:
                long_ago = func.now() - save.STUCK_AFTER - save.timedelta(minutes=1)
                session.execute(update(Document).values(created_at=long_ago))
            assert save_text(db, FakeAi()).status == "ready"
            yield from super().embed_document(title, chunks)

    assert save_text(db, StuckAi()).status == "ready"
    assert (count(db, Document), count(db, Chunk)) == (1, 1)


def test_empty_and_huge_texts_are_refused_before_any_work(db, monkeypatch):
    ai = FakeAi()
    with pytest.raises(DocumentError, match="no text"):
        save_text(db, ai, "  ")
    monkeypatch.setattr(save, "MAX_CHUNKS", 5)
    with pytest.raises(DocumentError, match="too long"):
        save_text(db, ai, LONG_TEXT)
    assert (ai.calls, count(db, Document)) == (0, 0)


PAGE = "https://emu.uz/uz/faq"


def test_second_language_of_a_page_is_refused_before_any_ai_call(db):
    ai = FakeAi()
    first = save_text(db, ai, "Narxi 22 000 so'm", page_key=PAGE)
    with pytest.raises(DocumentError, match='already saved: "FAQ"'):
        save_text(db, ai, "Цена 22 000 сум", page_key=PAGE)
    assert (ai.calls, count(db, Document)) == (1, 1)
    # The saved text itself is still fine to send again.
    assert save_text(db, ai, "Narxi 22 000 so'm", page_key=PAGE).id == first.id


def test_failed_version_does_not_block_another_language(db):
    assert save_text(db, FakeAi(AiError("Busy.")), "Narxi", page_key=PAGE).status == "failed"
    assert save_text(db, FakeAi(), "Цена", page_key=PAGE).status == "ready"
    # Now the failed one may not come back: it would be a second version.
    with pytest.raises(DocumentError, match="already saved"):
        save_text(db, FakeAi(), "Narxi", page_key=PAGE)


def test_other_pages_and_files_without_a_page_do_not_block_each_other(db):
    save_text(db, FakeAi(), "one", page_key=PAGE)
    save_text(db, FakeAi(), "two", page_key="https://emu.uz/uz/contact")
    save_text(db, FakeAi(), "three")
    save_text(db, FakeAi(), "four")
    assert count(db, Document) == 4


def test_all_languages_at_the_same_moment_keep_only_one(db):
    ai = FakeAi()

    def save_version(number):
        try:
            return save_text(db, ai, f"version {number}", page_key=PAGE).status
        except DocumentError:
            return "refused"

    with ThreadPoolExecutor(8) as pool:
        results = sorted(pool.map(save_version, range(8)))
    assert results == ["ready"] + ["refused"] * 7
    assert (ai.calls, count(db, Document)) == (1, 1)


def test_stuck_version_cannot_finish_after_another_language_was_saved(db):
    class StuckAi(FakeAi):
        """While it works, 11 minutes pass and somebody saves another language."""

        def embed_document(self, title, chunks):
            with db.begin() as session:
                long_ago = func.now() - save.STUCK_AFTER - save.timedelta(minutes=1)
                session.execute(update(Document).values(created_at=long_ago))
            assert save_text(db, FakeAi(), "Цена", page_key=PAGE).status == "ready"
            yield from super().embed_document(title, chunks)

    assert save_text(db, StuckAi(), "Narxi", page_key=PAGE).status == "failed"
    assert count(db, Chunk) == 1
