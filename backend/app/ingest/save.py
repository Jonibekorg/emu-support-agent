"""Saves a document: splits the text, embeds the chunks and stores everything."""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.ai import AiError, GeminiClient
from app.db.models import Chunk, Document
from app.ingest.chunk import split_text
from app.ingest.extract import DocumentError
from app.logs import logger
from app.usage import log_embedding

# About 210,000 characters. The free AI limit is 1,000 chunks per day, for all documents and
# questions together, so one document must not use it all. Our real pages have 22 to 43 chunks.
MAX_CHUNKS = 300
# If the server stops in the middle of a save, the document can be tried again after this time.
STUCK_AFTER = timedelta(minutes=10)


@dataclass
class SaveJob:
    """The slow part of a save. Only the owner of the job may write the result."""

    document_id: int
    started_at: datetime
    name: str
    chunks: list[str]


def is_stuck() -> ColumnElement[bool]:
    return (Document.status == "processing") & (Document.created_at < func.now() - STUCK_AFTER)


def save_document(
    session_factory: sessionmaker[Session], ai: GeminiClient, *, request_id: str, **values
) -> Document:
    """Both parts together. Look at the status: "failed" comes with a message in `error`."""
    document, job = start_save(session_factory, **values)
    if job:
        run_save(session_factory, ai, job, request_id=request_id)
    return _find(session_factory, document.content_hash)


def start_save(
    session_factory: sessionmaker[Session],
    *,
    text: str,
    name: str,
    source_type: str,
    source_url: str | None = None,
    page_key: str | None = None,
) -> tuple[Document, SaveJob | None]:
    """The fast part. Without a job there is nothing left to do.

    The same text again returns the document we already have, and costs nothing.
    Another version of a page we already have (a translation or an update) is refused.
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
        page_key=page_key,
    )
    return _find(session_factory, content_hash), SaveJob(*claim, name, chunks) if claim else None


def run_save(
    session_factory: sessionmaker[Session], ai: GeminiClient, job: SaveJob, *, request_id: str
) -> None:
    """The slow part: the AI can take minutes to answer, so no database transaction is open."""
    try:
        vectors = []
        for batch in ai.embed_document(job.name, job.chunks):
            log_embedding(session_factory, request_id, batch)
            vectors += batch.vectors
        _finish(session_factory, job, vectors)
    except Exception as error:
        known = isinstance(error, AiError)
        message = str(error) if known else "The document could not be saved. Try again."
        _fail(session_factory, job, message)
        fields = {"request_id": request_id, "document_id": job.document_id, "reason": message}
        logger.error("document_failed", extra={"fields": fields})
        if not known:
            raise  # A bug or a database problem: do not hide it.


def _find(session_factory: sessionmaker[Session], content_hash: str) -> Document:
    with session_factory() as session:
        document = session.scalar(select(Document).filter_by(content_hash=content_hash))
    if document is None:
        raise DocumentError("The document was deleted while it was being saved.")
    return document


def _claim(session_factory: sessionmaker[Session], **values) -> tuple[int, datetime] | None:
    """Decides who does the work. Returns None if the text is already saved or being saved.

    The insert is one database command, so of two identical saves at the same moment only one wins.
    Raises DocumentError if another version of the same page is saved or being saved.
    """
    values |= {"status": "processing", "error": None, "created_at": func.now()}
    may_try_again = or_(Document.status == "failed", is_stuck())
    command = (
        insert(Document)
        .values(values)
        .on_conflict_do_update(
            index_elements=[Document.content_hash], set_=values, where=may_try_again
        )
        .returning(Document.id, Document.created_at)
    )
    with session_factory.begin() as session:
        page_key = values["page_key"]
        if page_key:
            # Two versions of one page at the same moment: the second waits here for the first.
            session.execute(select(func.pg_advisory_xact_lock(func.hashtext(page_key))))
        row = session.execute(command).first()
        if row and page_key:
            other = session.scalar(
                select(Document)
                .where(Document.page_key == page_key, Document.id != row.id, ~may_try_again)
                .limit(1)
            )
            if other:  # The error also undoes the insert above.
                raise DocumentError(
                    f'Another version of this page is already saved: "{other.name}" '
                    f"({other.source_url}). Delete it first if you want this one."
                )
            # Only stuck saves are left. Stop them, or one could still finish later.
            session.execute(
                update(Document)
                .where(
                    Document.page_key == page_key,
                    Document.id != row.id,
                    Document.status == "processing",
                )
                .values(status="failed", error="Another version of this page was saved instead.")
            )
        return (row.id, row.created_at) if row else None


def _finish(
    session_factory: sessionmaker[Session], job: SaveJob, vectors: list[list[float]]
) -> None:
    """All chunks and the status "ready" are saved together, or nothing is."""
    with session_factory.begin() as session:
        if not _set_status(session, job, status="ready"):
            return  # Deleted, or a newer attempt took over: its result counts, not ours.
        session.add_all(
            Chunk(document_id=job.document_id, position=position, content=content, embedding=vector)
            for position, (content, vector) in enumerate(zip(job.chunks, vectors, strict=True))
        )


def _fail(session_factory: sessionmaker[Session], job: SaveJob, message: str) -> None:
    with session_factory.begin() as session:
        _set_status(session, job, status="failed", error=message)


def _set_status(session: Session, job: SaveJob, **values) -> bool:
    """Changes the document only if it still belongs to the attempt of this job."""
    command = (
        update(Document)
        .where(
            Document.id == job.document_id,
            Document.status == "processing",
            Document.created_at == job.started_at,
        )
        .values(values)
        .returning(Document.id)
    )
    return session.scalar(command) is not None
