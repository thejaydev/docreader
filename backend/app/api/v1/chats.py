import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import ChatServiceDep, CurrentUser, limit_api_calls
from app.constants import projects as limits
from app.schemas.chats import ChatResponse, CreateChatRequest, UpdateChatRequest
from app.schemas.common import CursorPage

router = APIRouter(tags=["chats"], dependencies=[Depends(limit_api_calls)])


@router.post("/projects/{project_id}/chat-sessions", response_model=ChatResponse, status_code=201)
def create_chat(
    project_id: uuid.UUID,
    user: CurrentUser,
    chats: ChatServiceDep,
    body: CreateChatRequest | None = None,
) -> ChatResponse:
    """Start a chat in a project; the title is optional."""
    title = (body or CreateChatRequest()).title
    chat = chats.create_chat(owner_id=user.id, project_id=project_id, title=title)
    return ChatResponse.model_validate(chat)


@router.get("/projects/{project_id}/chat-sessions", response_model=CursorPage[ChatResponse])
def list_chats(
    project_id: uuid.UUID,
    user: CurrentUser,
    chats: ChatServiceDep,
    limit: Annotated[int, Query(ge=1, le=limits.MAX_PAGE_SIZE)] = limits.DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=limits.MAX_CURSOR_LENGTH)] = None,
) -> CursorPage[ChatResponse]:
    """A project's chats, newest first. Pass `next_cursor` back as `cursor` to load more."""
    items, next_cursor = chats.list_chats(
        owner_id=user.id, project_id=project_id, limit=limit, cursor=cursor
    )
    return CursorPage[ChatResponse](
        items=[ChatResponse.model_validate(item) for item in items], next_cursor=next_cursor
    )


@router.get("/chat-sessions/{chat_id}", response_model=ChatResponse)
def get_chat(chat_id: uuid.UUID, user: CurrentUser, chats: ChatServiceDep) -> ChatResponse:
    """One of my chats."""
    return ChatResponse.model_validate(chats.get_chat(owner_id=user.id, chat_id=chat_id))


@router.patch("/chat-sessions/{chat_id}", response_model=ChatResponse)
def update_chat(
    chat_id: uuid.UUID, body: UpdateChatRequest, user: CurrentUser, chats: ChatServiceDep
) -> ChatResponse:
    """Rename a chat or change its retrieval strategy."""
    chat = chats.update_chat(
        owner_id=user.id, chat_id=chat_id, title=body.title, strategy=body.strategy
    )
    return ChatResponse.model_validate(chat)


@router.delete("/chat-sessions/{chat_id}", status_code=204, response_class=Response)
def delete_chat(chat_id: uuid.UUID, user: CurrentUser, chats: ChatServiceDep) -> None:
    """Delete a chat."""
    chats.delete_chat(owner_id=user.id, chat_id=chat_id)
