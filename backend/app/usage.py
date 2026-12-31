"""Records what every AI call cost. The daily budget is the sum of these rows."""

from sqlalchemy.orm import Session, sessionmaker

from app.ai import ChatUsage, EmbeddingBatch
from app.db.models import UsageLog


def log_embedding(
    session_factory: sessionmaker[Session], request_id: str, batch: EmbeddingBatch
) -> None:
    _log(session_factory, request_id, "embedding", batch, output_tokens=0)


def log_chat(session_factory: sessionmaker[Session], request_id: str, usage: ChatUsage) -> None:
    _log(session_factory, request_id, "chat", usage, output_tokens=usage.output_tokens)


def _log(
    session_factory: sessionmaker[Session],
    request_id: str,
    kind: str,
    call: EmbeddingBatch | ChatUsage,
    output_tokens: int,
) -> None:
    """Saved at once: if the next step fails, this call has still cost money."""
    with session_factory.begin() as session:
        session.add(
            UsageLog(
                request_id=request_id,
                kind=kind,
                model=call.model,
                input_tokens=call.input_tokens,
                output_tokens=output_tokens,
                cost_usd=call.cost_usd,
                latency_ms=call.latency_ms,
            )
        )
