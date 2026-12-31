"""The customer chat. The answer arrives piece by piece as server-sent events.

Events, in this order:
  conversation  {"id"}                    send this id with the next message
  sources       {"sources": [{"number", "document_name", "source_url", "content"}]}
  ticket        {"id", "has_contact"}
  text          {"text"}                  the next piece of the answer. A number like [2] is always
                                          one of the sources above
  citations     {"numbers": [2, 5]}       the sources that the answer really uses, maybe none
  done          {}                        the answer is complete and saved
  error         {"code"}                  instead of done: "busy" (try again in a minute)
                                          or "unavailable"

A refused message gets a normal JSON answer instead: {"detail": {"code", "retry_after_s"}}
  401 "wrong_eval_key"     only for our evaluation, which sends the header X-Eval-Key
  429 "too_many_messages"  this visitor wrote too much
  503 "daily_limit"        the budget of today is used up
  503 "busy"               the rest of the budget is reserved for answers that still run
"""

import json
import uuid
from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import Receive, Scope, Send

from app.agent import Agent
from app.ai import AiBusyError, AiError, Turn
from app.config import Settings
from app.db.models import Conversation, Message
from app.limits import EVALUATION, LimitError, admit, client_address, finish, is_eval_key
from app.logs import logger
from app.memory import earlier_turns

router = APIRouter(prefix="/api", tags=["chat"])


def _no_zero_byte(text: str) -> str:
    if "\x00" in text:  # Postgres cannot store it.
        raise ValueError("The message has a forbidden character.")
    return text


class ChatMessage(BaseModel):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(_no_zero_byte),
    ]
    conversation_id: uuid.UUID | None = None


class ChatStream(StreamingResponse):
    """Always ends the answer properly, also when the customer closes the page.

    Without this, Python leaves the stopped answer open for a while (seen in a real test). Then
    the cost of its last AI call is missing in the budget.
    """

    def __init__(self, events: Generator[str], when_over: Callable[[], None]) -> None:
        # Nobody on the way may collect the pieces and send them all at the end.
        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        super().__init__(events, media_type="text/event-stream", headers=headers)
        self._events = events
        self._when_over = when_over

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await run_in_threadpool(self._end)

    def _end(self) -> None:
        self._events.close()  # The agent logs what its last call cost.
        self._when_over()


@router.post("/chat")
def chat(
    body: ChatMessage, request: Request, x_eval_key: Annotated[str | None, Header()] = None
) -> StreamingResponse:
    state = request.app.state
    request_id = request.state.request_id
    if x_eval_key is None:
        address = client_address(request)
    elif is_eval_key(state.settings, x_eval_key):
        address = EVALUATION
    else:
        # Not treated as a normal visitor: a typing mistake would look like a problem of the limit.
        logger.warning("wrong_eval_key", extra={"fields": {"request_id": request_id}})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"code": "wrong_eval_key"})
    try:
        conversation_id, earlier = _save_question(
            state.session_factory, state.settings, body, address, request_id
        )
    except LimitError as error:
        # Without the address: it does not belong in the logs.
        fields = {"request_id": request_id, "code": error.code}
        logger.warning("chat_refused", extra={"fields": fields})
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS
            if error.code == "too_many_messages"
            else status.HTTP_503_SERVICE_UNAVAILABLE,
            {"code": error.code, "retry_after_s": error.retry_after_s},
            headers={"Retry-After": str(error.retry_after_s)},
        ) from None
    agent = Agent(
        state.session_factory,
        state.ai,
        conversation_id=conversation_id,
        request_id=request_id,
    )
    return ChatStream(
        _events(agent, conversation_id, body.message, earlier, request_id),
        when_over=lambda: finish(state.session_factory, request_id),
    )


def _save_question(
    session_factory: sessionmaker[Session],
    settings: Settings,
    body: ChatMessage,
    address: str,
    request_id: str,
) -> tuple[uuid.UUID, list[Turn]]:
    """Returns the conversation and what was said in it before this message."""
    with session_factory.begin() as session:
        admit(session, settings, address, request_id)
        if body.conversation_id is None:
            conversation = Conversation()
            session.add(conversation)
            session.flush()
        else:
            conversation = session.get(Conversation, body.conversation_id)
            if conversation is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
        earlier = earlier_turns(session, conversation.id)
        session.add(Message(conversation_id=conversation.id, role="user", content=body.message))
        return conversation.id, earlier


def _events(
    agent: Agent,
    conversation_id: uuid.UUID,
    message: str,
    earlier: Sequence[Turn],
    request_id: str,
) -> Generator[str]:
    """The status 200 is already sent, so from here a problem must be an event."""
    yield _sse("conversation", {"id": str(conversation_id)})
    try:
        # closing: when this generator is closed, the agent must end at once too.
        with closing(agent.answer(message, earlier)) as events:
            for name, data in events:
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
