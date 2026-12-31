"""What customers asked and what the assistant answered. Only for admins, see admin.py.

  GET /api/admin/conversations?before=  -> {"conversations": [{"id", "first_question", "questions",
                                           "last_message_at", "answered", "ticket_status"}], "next"}
  GET /api/admin/conversations/{id}     -> {"messages": [{"id", "role", "content", "created_at",
                                           "passages"}],
                                           "tickets": [{"id", "status", "contact"}]}

The list starts with the newest activity. `next` is the value of `before` for the next page, or null
at the end. `answered` is false if the last question has no saved answer: it failed, the customer
left, or the answer is still being written.

`passages` are the texts that the assistant found for an answer: {"number", "document_name",
"source_url", "content", "cited"}. They are a copy, so they stay after the document is deleted.

Errors: 404 {"detail": {"code": "conversation_not_found"}}
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.db.models import Conversation, Message, Ticket

router = APIRouter(prefix="/conversations")

PAGE_SIZE = 30
PREVIEW_LENGTH = 200
PASSAGE_KEYS = ("number", "document_name", "source_url", "content", "cited")

# The last id of the page before. Not a page number: new rows would move everything.
Before = Annotated[int | None, Query(ge=1, le=2**31 - 1)]


@router.get("")
def list_conversations(request: Request, before: Before = None) -> dict[str, Any]:
    last_id = func.max(Message.id)
    groups = (
        select(
            Message.conversation_id,
            func.min(Message.id).label("first_id"),
            last_id.label("last_id"),
            func.count().filter(Message.role == "user").label("questions"),
        )
        .group_by(Message.conversation_id)
        .order_by(last_id.desc())
        .limit(PAGE_SIZE + 1)  # One more shows if there is a next page.
    )
    if before:
        groups = groups.having(last_id < before)
    page = groups.subquery()
    first, last = aliased(Message), aliased(Message)
    newest_ticket = (
        select(Ticket.status)
        .where(Ticket.conversation_id == page.c.conversation_id)
        .order_by(Ticket.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    query = (
        select(
            page.c.last_id,
            page.c.conversation_id.label("id"),
            func.left(first.content, PREVIEW_LENGTH).label("first_question"),
            page.c.questions,
            last.created_at.label("last_message_at"),
            (last.role == "assistant").label("answered"),
            newest_ticket.label("ticket_status"),
        )
        .join(first, first.id == page.c.first_id)
        .join(last, last.id == page.c.last_id)
        .order_by(page.c.last_id.desc())
    )
    with request.app.state.session_factory() as session:
        rows = [dict(row) for row in session.execute(query).mappings()]
    last_ids = [row.pop("last_id") for row in rows[:PAGE_SIZE]]
    return {
        "conversations": rows[:PAGE_SIZE],
        "next": last_ids[-1] if len(rows) > PAGE_SIZE else None,
    }


@router.get("/{conversation_id}")
def read_conversation(conversation_id: uuid.UUID, request: Request) -> dict[str, Any]:
    with request.app.state.session_factory() as session:
        if session.get(Conversation, conversation_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "conversation_not_found"})
        messages = session.scalars(
            select(Message).filter_by(conversation_id=conversation_id).order_by(Message.id)
        ).all()
        tickets = session.execute(
            select(Ticket.id, Ticket.status, Ticket.contact)
            .filter_by(conversation_id=conversation_id)
            .order_by(Ticket.id)
        ).mappings()
        return {
            "messages": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "created_at": message.created_at,
                    "passages": [
                        {key: passage.get(key) for key in PASSAGE_KEYS}
                        for passage in message.retrieved_chunks
                    ],
                }
                for message in messages
            ],
            "tickets": [dict(ticket) for ticket in tickets],
        }
