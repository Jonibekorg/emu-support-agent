"""Health check: is the server up, and can it reach the database?"""

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.logs import logger

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    try:
        with request.app.state.session_factory() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        # Only the error type: the full message can contain the database address.
        logger.error("database_down", extra={"fields": {"error_type": type(error).__name__}})
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Database is not available"
        ) from None
    return {"status": "ok", "database": "ok"}
