"""Protects the chat: a limit for every visitor, and a hard daily budget for all of them.

Everything is counted in Postgres, so a restart of the server does not reset it.
"""

import ipaddress
import secrets
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from fastapi import Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.agent import MAX_CALLS
from app.ai import (
    CHAT_INPUT_USD_PER_MILLION_TOKENS,
    CHAT_MAX_OUTPUT_TOKENS,
    CHAT_OUTPUT_USD_PER_MILLION_TOKENS,
)
from app.config import Settings
from app.db.models import ChatRequest, UsageLog
from app.logs import logger

# Google starts a new day for the free limits at midnight in California (12:00 or 13:00 in
# Tashkent). Our day is the same, so two of our budgets never fall into one day of Google.
BUDGET_TIME_ZONE = "America/Los_Angeles"
TODAY = func.date_trunc("day", func.now(), BUDGET_TIME_ZONE)
# The most that one message can cost. A real call reads far less than 40,000 tokens.
MAX_INPUT_TOKENS = 40_000
MAX_MESSAGE_USD = (
    MAX_CALLS
    * (
        MAX_INPUT_TOKENS * CHAT_INPUT_USD_PER_MILLION_TOKENS
        + CHAT_MAX_OUTPUT_TOKENS * CHAT_OUTPUT_USD_PER_MILLION_TOKENS
    )
    / Decimal(1_000_000)
)
# An answer takes at most about 3 minutes. After 5 the server must have crashed in the middle.
MAX_ANSWER_TIME = timedelta(minutes=5)
# Addresses are personal data, so we keep them only as long as the limits need them.
KEEP_ADDRESSES = timedelta(days=2)
# Our evaluation asks many questions from one computer. With the secret key it has its own limit
# instead of the visitor's. The budget for all still counts, so a stolen key cannot cost more.
# One round has 28 messages.
EVALUATION = "evaluation"  # Saved instead of an address.
EVALUATION_PER_MINUTE = 10
EVALUATION_PER_DAY = 100
# Any number above 2^31: save.py locks pages with smaller ones, so the two never meet.
LOCK = 10_000_000_000


@dataclass
class LimitError(Exception):
    """The message is refused before it is saved and before any AI call."""

    code: Literal["too_many_messages", "daily_limit", "busy"]
    retry_after_s: int


@dataclass
class Used:
    cost_usd: Decimal
    ai_calls: int

    def has_room(self, settings: Settings, messages: int = 1) -> bool:
        """Can so many messages start, even if each one costs the most that is possible?"""
        return (
            self.cost_usd + messages * MAX_MESSAGE_USD <= settings.daily_budget_usd
            and self.ai_calls + messages * MAX_CALLS <= settings.daily_ai_calls
        )


def used_today(session: Session) -> Used:
    """The usage page of the admin shows the same numbers. Embeddings cost money, but Google counts
    them separately, so they are not in the calls."""
    is_today = UsageLog.created_at >= TODAY
    cost = select(func.coalesce(func.sum(UsageLog.cost_usd), 0)).where(is_today)
    calls = select(func.count()).where(is_today, UsageLog.kind != "embedding")
    return Used(session.scalar(cost), session.scalar(calls))


def client_address(request: Request) -> str:
    """Who is asking. Behind Render the connection itself always comes from a proxy.

    Cloudflare stands in front of Render and sets this header. It answers 403 if a visitor sends
    the header himself (we tried it). X-Forwarded-For is not safe: a visitor can start the list.
    """
    header = request.headers.get("cf-connecting-ip")
    if header is None:
        # Normal on our own computer. Online, all visitors would share one limit.
        logger.warning("visitor_address_missing")
    raw = header or (request.client.host if request.client else "")
    try:
        address = ipaddress.ip_address(raw.strip())
    except ValueError:
        return "unknown"
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One home gets a whole /64 network, so single IPv6 addresses would be free to change.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def is_eval_key(settings: Settings, key: str) -> bool:
    right = settings.eval_key.get_secret_value()
    # compare_digest takes equally long for every wrong key, so the time gives no hint. As bytes,
    # because it refuses text with special characters.
    return bool(right) and secrets.compare_digest(right.encode(), key.encode())


def admit(session: Session, settings: Settings, address: str, request_id: str) -> None:
    """Lets one message in, or raises LimitError.

    It runs in the transaction that saves the message, so both are saved or none.
    """
    _wait_for_turn(session)
    session.execute(delete(ChatRequest).where(ChatRequest.created_at < func.now() - KEEP_ADDRESSES))
    _check_visitor(session, settings, address)
    _check_budget(session, settings)
    session.add(ChatRequest(request_id=request_id, address=address))
    session.flush()


def reserve_upload(session: Session, settings: Settings, request_id: str) -> None:
    """Lets one document of an admin in, or raises LimitError. Call finish() when it is over.

    It reserves the same as a message. That is enough: 300 passages cost about $0.06 at most.
    """
    _wait_for_turn(session)
    _check_budget(session, settings)
    session.add(ChatRequest(request_id=request_id, address="admin upload"))


def _wait_for_turn(session: Session) -> None:
    """One at a time. Otherwise ten messages in the same moment would all see the last place."""
    session.execute(select(func.pg_advisory_xact_lock(LOCK)))


def finish(session_factory: sessionmaker[Session], request_id: str) -> None:
    """The answer is over, and usage_log knows its real cost. Gives back the reserved money."""
    try:
        with session_factory.begin() as session:
            session.execute(
                update(ChatRequest)
                .where(ChatRequest.request_id == request_id)
                .values(finished_at=func.now())
            )
    except SQLAlchemyError as error:
        # Not a disaster: the reservation ends by itself after MAX_ANSWER_TIME.
        fields = {"request_id": request_id, "error_type": type(error).__name__}
        logger.error("finish_failed", extra={"fields": fields})


def _check_visitor(session: Session, settings: Settings, address: str) -> None:
    minute = timedelta(minutes=1)
    per_minute, per_day = settings.messages_per_minute, settings.messages_per_day
    if address == EVALUATION:
        per_minute, per_day = EVALUATION_PER_MINUTE, EVALUATION_PER_DAY
    for limit, start, length in (
        (per_minute, func.now() - minute, minute),
        (per_day, TODAY, None),
    ):
        mine = select(ChatRequest.created_at).where(
            ChatRequest.address == address, ChatRequest.created_at >= start
        )
        if session.scalar(select(func.count()).select_from(mine.subquery())) < limit:
            continue
        if length is None:
            raise LimitError("too_many_messages", seconds_until_tomorrow(session))
        # A place is free again when the oldest message that counts is a minute old.
        newest_first = mine.order_by(ChatRequest.created_at.desc()).offset(max(limit - 1, 0))
        oldest = newest_first.limit(1).scalar_subquery()
        wait = session.scalar(select(func.extract("epoch", oldest + length - func.now())))
        raise LimitError("too_many_messages", max(1, int(wait or 60) + 1))


def _check_budget(session: Session, settings: Settings) -> None:
    """Counts the money of today, plus the most that the unfinished answers can still cost.

    So the budget is a real limit: it holds even if many customers write in the same moment.
    """
    used = used_today(session)
    unfinished = session.scalar(
        select(func.count()).where(
            ChatRequest.finished_at.is_(None),
            ChatRequest.created_at > func.now() - MAX_ANSWER_TIME,
        )
    )
    if not used.has_room(settings, messages=unfinished + 1):
        fields = {
            "spent_usd": float(used.cost_usd),
            "calls": used.ai_calls,
            "unfinished": unfinished,
        }
        logger.warning("daily_limit_reached", extra={"fields": fields})
        # Is the rest only reserved for answers that still run? Then it is free again soon.
        if used.has_room(settings):
            raise LimitError("busy", 60)
        raise LimitError("daily_limit", seconds_until_tomorrow(session))


def seconds_until_tomorrow(session: Session) -> int:
    left = select(func.extract("epoch", TODAY + timedelta(days=1) - func.now()))
    return max(1, int(session.scalar(left)) + 1)
