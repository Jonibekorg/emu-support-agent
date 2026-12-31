"""Database tables. Any change here also needs a migration in migrations/versions."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    MetaData,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# How many numbers describe one chunk. Changing it needs a migration and new embeddings.
EMBEDDING_SIZE = 768


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        str: Text,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[dict[str, Any]]: JSONB,
    }


class User(Base):
    """An admin. Customers chat without an account."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("source_type IN ('pdf', 'text', 'url')", name="source_type"),
        CheckConstraint("status IN ('processing', 'ready', 'failed')", name="status"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    name: Mapped[str]
    source_type: Mapped[str]
    source_url: Mapped[str | None]
    # The same for all language versions of one web page; empty for uploaded files. Not unique,
    # because a failed version must not block another one: save.py checks the rule.
    page_key: Mapped[str | None] = mapped_column(index=True)
    # SHA-256 of the content. Unique, so the same document cannot be stored twice.
    content_hash: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(server_default="processing")
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Chunk(Base):
    """A piece of a document. Deleting the document deletes its chunks."""

    __tablename__ = "chunks"
    # No vector index: with a few thousand chunks an exact search is fast and misses nothing.
    __table_args__ = (UniqueConstraint("document_id", "position"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int]
    content: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_SIZE))


class Conversation(Base):
    """The id is random, so nobody can guess the address of another customer's chat."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'assistant')", name="role"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str]
    content: Mapped[str]
    # A copy of the chunks the agent found, so staff can still read them after a document
    # is deleted. The agent never reads this copy.
    retrieved_chunks: Mapped[list[dict[str, Any]]] = mapped_column(server_default="[]")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (CheckConstraint("status IN ('open', 'closed')", name="status"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), index=True
    )
    summary: Mapped[str]
    # Empty when the customer asked for a human but has not left a contact yet.
    contact: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="open")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class UsageLog(Base):
    """One row for every call to an AI model. The daily budget is the sum of these rows."""

    __tablename__ = "usage_log"
    __table_args__ = (CheckConstraint("kind IN ('chat', 'embedding', 'judge')", name="kind"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    request_id: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    latency_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class ChatRequest(Base):
    """One row for every message that was let in. See limits.py; old rows are deleted there."""

    __tablename__ = "chat_requests"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    request_id: Mapped[str] = mapped_column(unique=True)
    address: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    # Empty while the answer is being written: its cost is not known yet.
    finished_at: Mapped[datetime | None]


class AdminSession(Base):
    """A login. Only the hash of the token is saved, so a stolen table opens no session."""

    __tablename__ = "admin_sessions"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class LoginAttempt(Base):
    """Counts password guesses. Rows older than 15 minutes are deleted at the next login."""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    address: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
