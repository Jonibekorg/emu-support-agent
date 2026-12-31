"""The questions that a human must answer. Only for admins, see admin.py.

  GET  /api/admin/tickets?status=open&before=  -> {"tickets": [{"id", "summary", "contact",
                                                  "status", "created_at",
                                                  "conversation_id"}], "next"}
  POST /api/admin/tickets/{id}/close           -> 204, also if it is already closed

`status` is "open" or "closed"; the newest ticket is first. `next` is the value of `before` for the
next page, or null at the end. A closed ticket stays closed: if the customer needs help again, the
chat opens a new one.

Errors: 404 {"detail": {"code": "ticket_not_found"}}
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import Field
from sqlalchemy import select

from app.api.conversations import PAGE_SIZE, Before
from app.db.models import Ticket
from app.tickets import close_ticket

router = APIRouter(prefix="/tickets")


@router.get("")
def list_tickets(
    request: Request, status: Literal["open", "closed"] = "open", before: Before = None
) -> dict[str, Any]:
    query = (
        select(
            Ticket.id,
            Ticket.summary,
            Ticket.contact,
            Ticket.status,
            Ticket.created_at,
            Ticket.conversation_id,
        )
        .where(Ticket.status == status)
        .order_by(Ticket.id.desc())
        .limit(PAGE_SIZE + 1)  # One more shows if there is a next page.
    )
    if before:
        query = query.where(Ticket.id < before)
    with request.app.state.session_factory() as session:
        rows = [dict(row) for row in session.execute(query).mappings()]
    page = rows[:PAGE_SIZE]
    return {"tickets": page, "next": page[-1]["id"] if len(rows) > PAGE_SIZE else None}


# POST and not PATCH: the browser may only send GET, POST and DELETE, see CORS in main.py.
@router.post("/{ticket_id}/close", status_code=status.HTTP_204_NO_CONTENT)
def close(ticket_id: Annotated[int, Field(le=2**31 - 1)], request: Request) -> Response:
    with request.app.state.session_factory.begin() as session:
        if not close_ticket(session, ticket_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "ticket_not_found"})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
