"""The customer chat. The answer arrives piece by piece as server-sent events.

Events, in this order:
  conversation  {"id"}                    send this id with the next message
  sources       {"sources": [{"number", "document_name", "source_url", "content"}]}
  ticket        {"id", "has_contact"}
  text          {"text"}                  the next piece of the answer
  done          {}                        the answer is complete and saved
  error         {"code"}                  instead of done: "busy" (try again in a minute)
                                          or "unavailable"
"""

import json
import uuid
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy.orm import Session, sessionmaker

from app.agent import Agent
from app.ai import AiBusyError, AiError
from app.db.models import Conversation, Message
from app.logs import logger

router = APIRouter(prefix="/api", tags=["chat"])


def _no_zero_byte(text: str) -> str:
    if "\x00" in text:  # Postgres cannot store it.
        raise ValueError("The message has a forbidden character.")
    return text


class ChatRequest(BaseModel):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(_no_zero_byte),
    ]
    conversation_id: uuid.UUID | None = None


@router.post("/chat")
def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    state = request.app.state
    conversation_id = _save_question(state.session_factory, body)
    agent = Agent(
        state.session_factory,
        state.ai,
        conversation_id=conversation_id,
        request_id=request.state.request_id,
    )
    return StreamingResponse(
        _events(agent, conversation_id, body.message, request.state.request_id),
        media_type="text/event-stream",
        # Nobody on the way may collect the pieces and send them all at the end.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _save_question(session_factory: sessionmaker[Session], body: ChatRequest) -> uuid.UUID:
    with session_factory.begin() as session:
        if body.conversation_id is None:
            conversation = Conversation()
            session.add(conversation)
            session.flush()
        else:
            conversation = session.get(Conversation, body.conversation_id)
            if conversation is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
        session.add(Message(conversation_id=conversation.id, role="user", content=body.message))
        return conversation.id


def _events(
    agent: Agent, conversation_id: uuid.UUID, message: str, request_id: str
) -> Iterator[str]:
    """The status 200 is already sent, so from here a problem must be an event."""
    yield _sse("conversation", {"id": str(conversation_id)})
    try:
        for name, data in agent.answer(message):
            yield _sse(name, data)
        yield _sse("done", {})
    except Exception as error:
        # The details are for our log. The customer only learns if trying again can help.
        code = "busy" if isinstance(error, AiBusyError) else "unavailable"
        known = isinstance(error, AiError)
        fields = {
            "request_id": request_id,
            "reason": str(error) if known else type(error).__name__,
        }
        logger.error("chat_failed", extra={"fields": fields}, exc_info=not known)
        yield _sse("error", {"code": code})


def _sse(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
