import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

from app.constants.chats import DEFAULT_CHAT_TITLE, MAX_CHAT_TITLE_LENGTH
from app.constants.projects import Strategy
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
    title: ChatTitle | None = None
    strategy: Strategy | None = None

    @model_validator(mode="after")
    def something_changes(self) -> Self:
        if self.title is None and self.strategy is None:
            raise ValueError("give a title or a strategy")
        return self


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    strategy: Strategy
    created_at: datetime
    updated_at: datetime
