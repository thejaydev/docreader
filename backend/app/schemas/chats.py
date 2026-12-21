import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.constants.chats import DEFAULT_CHAT_TITLE, MAX_CHAT_TITLE_LENGTH
from app.schemas.common import StrictRequest
from app.schemas.projects import reject_unsafe


def _clean_title(value: str) -> str:
    title = reject_unsafe(value, set()).strip()
    if not title:
        raise ValueError("must not be empty")
    if len(title) > MAX_CHAT_TITLE_LENGTH:
        raise ValueError(f"must be at most {MAX_CHAT_TITLE_LENGTH} characters")
    return title


ChatTitle = Annotated[str, AfterValidator(_clean_title)]


class CreateChatRequest(StrictRequest):
    title: ChatTitle = DEFAULT_CHAT_TITLE


class UpdateChatRequest(StrictRequest):
    title: ChatTitle


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
