import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.constants.chats import MAX_MESSAGE_LENGTH, MessageRole, MessageStatus
from app.constants.projects import Strategy
from app.schemas.agent import StepResponse
from app.schemas.common import StrictRequest
from app.schemas.projects import LINE_BREAKS_AND_TABS, reject_unsafe


def _clean_content(value: str) -> str:
    content = reject_unsafe(value, LINE_BREAKS_AND_TABS).strip()
    if not content:
        raise ValueError("must not be empty")
    if len(content) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"must be at most {MAX_MESSAGE_LENGTH} characters")
    return content


class AskRequest(StrictRequest):
    content: Annotated[str, AfterValidator(_clean_content)]


class SourceResponse(BaseModel):
    number: int
    document_id: uuid.UUID
    document_name: str
    page: int
    excerpt: str


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MessageRole
    content: str
    status: MessageStatus
    error_code: str | None
    strategy: Strategy | None
    sources: list[SourceResponse]
    steps: list[StepResponse]
    created_at: datetime
