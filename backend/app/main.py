"""The API application. Run: python -m uvicorn app.main:create_app --factory"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from app.ai import GeminiClient
from app.api import admin, chat, health
from app.config import Settings, get_settings
from app.db.session import make_session_factory
from app.logs import RequestLogMiddleware, setup_logging


def create_app(
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    ai: GeminiClient | None = None,
) -> FastAPI:
    """Tests pass their own settings, database and AI; production reads the environment."""
    settings = settings or get_settings()
    setup_logging()

    app = FastAPI(title="EMU Express support agent")
    app.state.settings = settings
    app.state.session_factory = session_factory or make_session_factory(settings.database_url)
    app.state.ai = ai or GeminiClient(settings.gemini_api_key)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    # Added last, so it runs first and also logs requests that CORS answers itself.
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(RequestValidationError, _bad_input)
    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(admin.public_router)
    app.include_router(admin.router)
    return app


def _bad_input(request: Request, error: RequestValidationError) -> JSONResponse:
    """Says what is wrong, but never repeats the input: it can be a password, and FastAPI's own
    answer crashes if the input has broken characters."""
    problems = [{"field": e["loc"][-1], "message": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": problems}, status_code=422)
