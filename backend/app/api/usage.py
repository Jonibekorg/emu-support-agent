"""What the AI costs. Only for admins, see admin.py.

  GET /api/admin/usage  -> {"today": {"cost_usd", "max_cost_usd", "ai_calls", "max_ai_calls",
                                      "has_room", "resets_in_s"},
                            "days": [{"day", "questions", "ai_calls", "input_tokens",
                                      "output_tokens", "cost_usd", "average_call_ms"}]}

`today` is counted by the same code that enforces the budget (limits.py). `has_room` is false when
the budget of today is too small for one more question; it does not count the answers that are still
running, so the chat can be "busy" for a moment anyway.

`days` are the last 14 days, today first, and a day starts at
midnight in California, like the budget. `ai_calls` and `average_call_ms` leave out the embeddings,
because the limit does too; the tokens and the cost contain everything.
"""

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.db.models import Message, UsageLog
from app.limits import BUDGET_TIME_ZONE, seconds_until_tomorrow, used_today

router = APIRouter(prefix="/usage")

DAYS = 14


def _day(moment):
    """The date in the time zone of the budget."""
    return func.date(func.timezone(BUDGET_TIME_ZONE, moment))


@router.get("")
def usage(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    is_chat = UsageLog.kind != "embedding"
    with request.app.state.session_factory() as session:
        used = used_today(session)
        today = session.scalar(select(_day(func.now())))
        start = today - timedelta(days=DAYS - 1)
        # group_by("day") is the name of the column. The expression itself would be sent twice with
        # different parameters, and Postgres would not see that both are the same.
        calls = {
            row.day: row
            for row in session.execute(
                select(
                    _day(UsageLog.created_at).label("day"),
                    func.count().filter(is_chat).label("ai_calls"),
                    func.sum(UsageLog.input_tokens).label("input_tokens"),
                    func.sum(UsageLog.output_tokens).label("output_tokens"),
                    func.sum(UsageLog.cost_usd).label("cost_usd"),
                    func.avg(UsageLog.latency_ms).filter(is_chat).label("average_call_ms"),
                )
                .where(_day(UsageLog.created_at) >= start)
                .group_by("day")
            )
        }
        # Not from chat_requests: those rows are deleted after 2 days.
        questions = dict(
            session.execute(
                select(_day(Message.created_at).label("day"), func.count())
                .where(Message.role == "user", _day(Message.created_at) >= start)
                .group_by("day")
            ).all()
        )
        resets_in_s = seconds_until_tomorrow(session)

    days = []
    for back in range(DAYS):
        day = today - timedelta(days=back)
        row = calls.get(day)
        average = row.average_call_ms if row else None  # Also empty with only embeddings.
        days.append(
            {
                "day": day,
                "questions": questions.get(day, 0),
                "ai_calls": row.ai_calls if row else 0,
                "input_tokens": row.input_tokens if row else 0,
                "output_tokens": row.output_tokens if row else 0,
                "cost_usd": float(row.cost_usd) if row else 0.0,
                "average_call_ms": None if average is None else round(average),
            }
        )
    return {
        "today": {
            "cost_usd": float(used.cost_usd),
            "max_cost_usd": float(settings.daily_budget_usd),
            "ai_calls": used.ai_calls,
            "max_ai_calls": settings.daily_ai_calls,
            "has_room": used.has_room(settings),
            "resets_in_s": resets_in_s,
        },
        "days": days,
    }
