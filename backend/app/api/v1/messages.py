import uuid
from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import CurrentUser, MessageServiceDep, limit_api_calls, limit_messages
from app.api.sse import EventStreamResponse, encode_event
from app.constants import projects as limits
from app.schemas.common import CursorPage
from app.schemas.messages import AskRequest, MessageResponse
from app.services.messages import ERROR_MESSAGES, Exchange, MessageService, StreamEvent

router = APIRouter(
    prefix="/chat-sessions/{chat_id}/messages",
    tags=["messages"],
    dependencies=[Depends(limit_api_calls)],
)


@router.get("", response_model=CursorPage[MessageResponse])
def list_messages(
    chat_id: uuid.UUID,
    user: CurrentUser,
    messages: MessageServiceDep,
    limit: Annotated[int, Query(ge=1, le=limits.MAX_PAGE_SIZE)] = limits.DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=limits.MAX_CURSOR_LENGTH)] = None,
) -> CursorPage[MessageResponse]:
    """A chat's messages, newest first. Pass `next_cursor` back to load older ones."""
    items, next_cursor = messages.list_messages(
        owner_id=user.id, chat_id=chat_id, limit=limit, cursor=cursor
    )
    return CursorPage[MessageResponse](
        items=[MessageResponse.model_validate(item) for item in items], next_cursor=next_cursor
    )


@router.post(
    "",
    response_class=StreamingResponse,
    dependencies=[Depends(limit_messages)],
    responses={
        200: {"content": {"text/event-stream": {}}, "description": "question, sources, token, done"}
    },
)
def ask(
    chat_id: uuid.UUID, body: AskRequest, user: CurrentUser, messages: MessageServiceDep
) -> EventStreamResponse:
    """Ask a question; the answer streams back as server-sent events."""
    exchange = messages.ask(owner_id=user.id, chat_id=chat_id, content=body.content)
    return EventStreamResponse(
        _encoded(messages, exchange), on_close=lambda: messages.abandon(exchange.answer.id)
    )


def _encoded(messages: MessageService, exchange: Exchange) -> Generator[str]:
    events = messages.answer(exchange)
    try:
        for event in events:
            yield _encode(event)
    finally:
        events.close()


def _encode(event: StreamEvent) -> str:
    if event.name == "sources":
        return encode_event(event.name, {"sources": event.sources})
    if event.name == "step":
        return encode_event(event.name, event.step or {})
    if event.name == "token":
        return encode_event(event.name, {"text": event.text})
    message = (
        MessageResponse.model_validate(event.message).model_dump(mode="json")
        if event.message
        else None
    )
    if event.name == "error":
        return encode_event(
            event.name,
            {
                "code": event.error_code,
                "message": ERROR_MESSAGES[event.error_code],
                "answer": message,
            },
        )
    return encode_event(event.name, message or {})
