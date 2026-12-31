"""Settings, read from environment variables or the local .env file."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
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
    # Empty is allowed: the app and the tests start without a key, only AI calls need it.
    # SecretStr prints as "**********", so the key cannot appear in a log by accident.
    gemini_api_key: SecretStr = SecretStr("")

    # Lets our evaluation send more messages than a visitor, see limits.py. Empty: nobody can.
    eval_key: SecretStr = SecretStr("")

    # The limits of the chat, see limits.py. 0 closes the chat.
    # Per visitor. Not too strict: people in one office or mobile network can share an address.
    messages_per_minute: int = Field(5, ge=0)
    messages_per_day: int = Field(50, ge=0)
    # For all visitors together. The chat closes a little earlier, because the highest possible
    # cost of a message is reserved before it starts.
    daily_budget_usd: Decimal = Field(Decimal("1.00"), ge=0)
    # The free tier of Google allows 500. The rest is for tries that failed and are not logged.
    daily_ai_calls: int = Field(450, ge=0)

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

    @field_validator("eval_key")
    @classmethod
    def _long_eval_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value().strip()  # A pasted key often ends with a new line.
        if key and len(key) < 32:
            raise ValueError("EVAL_KEY needs at least 32 characters")
        return SecretStr(key)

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
