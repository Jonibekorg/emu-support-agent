"""Records what every AI call cost. The daily budget is the sum of these rows."""

from sqlalchemy.orm import Session, sessionmaker

from app.ai import EmbeddingBatch
from app.db.models import UsageLog


def log_embedding(
    session_factory: sessionmaker[Session], request_id: str, batch: EmbeddingBatch
) -> None:
    """Saved at once: if the next step fails, this call has still cost money."""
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
