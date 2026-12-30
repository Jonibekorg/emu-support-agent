"""The API application. Run: python -m uvicorn app.main:create_app --factory"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.api import health
from app.config import Settings, get_settings
from app.db.session import make_session_factory
from app.logs import RequestLogMiddleware, setup_logging


def create_app(
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Tests pass their own settings and database; production reads both from the environment."""
    settings = settings or get_settings()
    setup_logging()

    app = FastAPI(title="EMU Express support agent")
    app.state.settings = settings
    app.state.session_factory = session_factory or make_session_factory(settings.database_url)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    # Added last, so it runs first and also logs requests that CORS answers itself.
    app.add_middleware(RequestLogMiddleware)
    app.include_router(health.router)
    return app
