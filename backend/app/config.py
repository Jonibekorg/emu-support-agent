"""Settings, read from environment variables or the local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # hide_input_in_errors: a bad value must not print a password into the logs.
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: str
    test_database_url: str | None = None
    frontend_origin: str = "http://localhost:3000"

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _use_psycopg(cls, value: str | None) -> str | None:
        """Neon gives a `postgresql://` address; SQLAlchemy needs the driver name in it."""
        if value is None:
            return None
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("frontend_origin")
    @classmethod
    def _one_exact_origin(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if "*" in value or not value.startswith(("http://", "https://")):
            raise ValueError("FRONTEND_ORIGIN must be one exact address, not *")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
