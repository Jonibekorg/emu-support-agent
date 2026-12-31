"""What was said before in the same conversation, so that "and for 10 kg?" makes sense."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import Turn
from app.citations import without_citations
from app.db.models import Message

# The model reads the history in every call, so it must stay short.
MAX_MESSAGES = 8
MAX_CHARACTERS = 6000


def earlier_turns(session: Session, conversation_id: uuid.UUID) -> list[Turn]:
    """The newest messages, oldest first. Call it before the new message is saved.

    Only the text: the old passages stay out, because facts must come from a new search.
    """
    newest_first = session.scalars(
        select(Message)
        .filter_by(conversation_id=conversation_id)
        .order_by(Message.id.desc())
        .limit(MAX_MESSAGES)
    )
    turns: list[Turn] = []
    left = MAX_CHARACTERS
    for message in newest_first:
        from_customer = message.role == "user"
        text = message.content if from_customer else without_citations(message.content)
        left -= len(text)
        if left < 0:
            break
        turns.append(Turn(from_customer, text))
    # An answer without its question would only confuse the model.
    while turns and not turns[-1].from_customer:
        turns.pop()
    return turns[::-1]
