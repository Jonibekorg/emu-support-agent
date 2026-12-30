"""Connects Alembic to the database. Tests pass their own address in `attributes`."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.db.models import Base

if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported: connect to a database.")

url = context.config.attributes.get("url") or get_settings().database_url
engine = create_engine(url, poolclass=pool.NullPool)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
