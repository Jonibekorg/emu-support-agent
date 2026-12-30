"""Saves a document: splits the text, embeds the chunks and stores everything."""

import hashlib
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.ai import AiError, EmbeddingBatch, GeminiClient
from app.db.models import Chunk, Document, UsageLog
from app.ingest.chunk import split_text
from app.ingest.extract import DocumentError
from app.logs import logger

# About 210,000 characters. The free AI limit is 1,000 chunks per day, for all documents and
# questions together, so one document must not use it all. Our real pages have 22 to 43 chunks.
MAX_CHUNKS = 300
# If the server stops in the middle of a save, the document can be tried again after this time.
STUCK_AFTER = timedelta(minutes=10)


def save_document(
    session_factory: sessionmaker[Session],
    ai: GeminiClient,
    *,
    text: str,
    name: str,
    source_type: str,
    source_url: str | None = None,
    request_id: str,
) -> Document:
    """Returns the document. Look at its status: "failed" comes with a message in `error`.

    The same text again returns the document we already have, and costs nothing.
    """
    chunks = split_text(text)
    if not chunks:
        raise DocumentError("The document has no text.")
    if len(chunks) > MAX_CHUNKS:
        raise DocumentError(f"The document is too long (more than {MAX_CHUNKS} chunks).")

    # We hash the clean text, not the file: the HTML of a page can change on every visit while
    # its text stays the same. The name and address do not count, only the content does.
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    claim = _claim(
        session_factory,
        content_hash=content_hash,
        name=name,
        source_type=source_type,
        source_url=source_url,
    )
    if claim:
        document_id, started_at = claim
        try:
            # No database transaction is open here, because the AI can take minutes to answer.
            vectors = []
            for batch in ai.embed_document(name, chunks):
                _log_usage(session_factory, request_id, batch)
                vectors += batch.vectors
            _finish(session_factory, document_id, started_at, chunks, vectors)
        except Exception as error:
            known = isinstance(error, AiError)
            message = str(error) if known else "The document could not be saved. Try again."
            _fail(session_factory, document_id, started_at, message)
            fields = {"request_id": request_id, "document_id": document_id, "reason": message}
            logger.error("document_failed", extra={"fields": fields})
            if not known:
                raise  # A bug or a database problem: do not hide it.

    with session_factory() as session:
        document = session.scalar(select(Document).filter_by(content_hash=content_hash))
    if document is None:
        raise DocumentError("The document was deleted while it was being saved.")
    return document


def _claim(session_factory: sessionmaker[Session], **values) -> tuple[int, datetime] | None:
    """Decides who does the work. Returns None if the text is already saved or being saved.

    It is one database command, so of two identical saves at the same moment only one wins.
    """
    values |= {"status": "processing", "error": None, "created_at": func.now()}
    may_try_again = or_(
        Document.status == "failed",
        (Document.status == "processing") & (Document.created_at < func.now() - STUCK_AFTER),
    )
    command = (
        insert(Document)
        .values(values)
        .on_conflict_do_update(
            index_elements=[Document.content_hash], set_=values, where=may_try_again
        )
        .returning(Document.id, Document.created_at)
    )
    with session_factory.begin() as session:
        row = session.execute(command).first()
        return (row.id, row.created_at) if row else None


def _finish(
    session_factory: sessionmaker[Session],
    document_id: int,
    started_at: datetime,
    chunks: list[str],
    vectors: list[list[float]],
) -> None:
    """All chunks and the status "ready" are saved together, or nothing is."""
    with session_factory.begin() as session:
        if not _set_status(session, document_id, started_at, status="ready"):
            return  # Deleted, or a newer attempt took over: its result counts, not ours.
        session.add_all(
            Chunk(document_id=document_id, position=position, content=content, embedding=vector)
            for position, (content, vector) in enumerate(zip(chunks, vectors, strict=True))
        )


def _fail(
    session_factory: sessionmaker[Session], document_id: int, started_at: datetime, message: str
) -> None:
    with session_factory.begin() as session:
        _set_status(session, document_id, started_at, status="failed", error=message)


def _set_status(session: Session, document_id: int, started_at: datetime, **values) -> bool:
    """Changes the document only if it still belongs to the attempt that began at started_at."""
    command = (
        update(Document)
        .where(
            Document.id == document_id,
            Document.status == "processing",
            Document.created_at == started_at,
        )
        .values(values)
        .returning(Document.id)
    )
    return session.scalar(command) is not None


def _log_usage(
    session_factory: sessionmaker[Session], request_id: str, batch: EmbeddingBatch
) -> None:
    """Saved at once: if the next call fails, this one has still cost money."""
    with session_factory.begin() as session:
        session.add(
            UsageLog(
                request_id=request_id,
                kind="embedding",
                model=batch.model,
                input_tokens=batch.input_tokens,
                output_tokens=0,
                cost_usd=batch.cost_usd,
                latency_ms=batch.latency_ms,
            )
        )
