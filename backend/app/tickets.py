"""Tickets: questions that a human must answer."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Conversation, Message, Ticket

MAX_SUMMARY = 1000


def open_ticket(
    session_factory: sessionmaker[Session],
    conversation_id: uuid.UUID,
    summary: str,
    contact: str | None,
) -> Ticket:
    """Opens a ticket, or adds the contact to the open ticket of this conversation.

    One open ticket per conversation: a customer who asks five times needs one call, not five.
    """
    with session_factory.begin() as session:
        # Locks the conversation, so two messages at the same moment cannot open two tickets.
        session.execute(select(Conversation).filter_by(id=conversation_id).with_for_update())
        written = session.scalars(
            select(Message.content).filter_by(conversation_id=conversation_id, role="user")
        ).all()
        # The model can invent a phone number. Keep only what the customer really wrote.
        if contact and not any(_simple(contact) in _simple(text) for text in written):
            contact = None

        ticket = session.scalar(
            select(Ticket).filter_by(conversation_id=conversation_id, status="open")
        )
        if ticket is None:
            ticket = Ticket(conversation_id=conversation_id, summary=summary[:MAX_SUMMARY])
            session.add(ticket)
        if contact:
            ticket.contact = contact
        session.flush()
        session.refresh(ticket)
        session.expunge(ticket)
        return ticket


def close_ticket(session: Session, ticket_id: int) -> bool:
    """False if there is no such ticket. The next problem in this chat opens a new ticket."""
    command = update(Ticket).where(Ticket.id == ticket_id).values(status="closed")
    return session.scalar(command.returning(Ticket.id)) is not None


def _simple(text: str) -> str:
    """The same number can be written as +998 90 123-45-67 or +998901234567."""
    return "".join(c for c in text.lower() if c.isalnum())
