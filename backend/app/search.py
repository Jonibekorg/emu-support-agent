"""Finds the passages that are closest in meaning to a question."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai import GeminiClient
from app.db.models import Chunk, Document
from app.usage import log_embedding

TOP_K = 5


@dataclass
class Passage:
    chunk_id: int
    document_id: int
    document_name: str
    source_url: str | None
    content: str  # The exact text of the document, so it can be shown as a citation.
    similarity: float  # 1 means the same meaning. Good for comparing, not a percentage.


def search_documents(
    session_factory: sessionmaker[Session],
    ai: GeminiClient,
    question: str,
    *,
    request_id: str,
    limit: int = TOP_K,
) -> list[Passage]:
    """The best passages, best first. The question can be in another language than the documents.

    There is always a "closest" passage, even for a question about the weather. So a result does
    not mean that the answer is in it: the agent must read the passages and decide.
    """
    question = " ".join(question.split())
    if not question:
        return []
    # No database connection is held while we wait for the AI.
    batch = ai.embed_question(question)
    log_embedding(session_factory, request_id, batch)

    distance = Chunk.embedding.cosine_distance(batch.vectors[0])
    command = (
        select(Chunk, Document, distance.label("distance"))
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.status == "ready")
        .order_by(distance, Chunk.id)
        .limit(limit)
    )
    with session_factory() as session:
        return [
            Passage(
                chunk_id=chunk.id,
                document_id=document.id,
                document_name=document.name,
                source_url=document.source_url,
                content=chunk.content,
                similarity=1 - distance,
            )
            for chunk, document, distance in session.execute(command)
        ]
