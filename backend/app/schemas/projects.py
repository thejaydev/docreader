import unicodedata
import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.constants import projects as limits
from app.constants.projects import Strategy
from app.schemas.common import StrictRequest

# Control characters and lone surrogates cannot be stored or shown safely.
UNSAFE_CATEGORIES = {"Cc", "Cs"}
LINE_BREAKS_AND_TABS = {"\n", "\r", "\t"}


def reject_unsafe(value: str, allowed: set[str]) -> str:
    if any(unicodedata.category(c) in UNSAFE_CATEGORIES and c not in allowed for c in value):
        raise ValueError("must not contain control characters")
    return value


def _clean_name(value: str) -> str:
    name = reject_unsafe(value, set()).strip()
    if not name:
        raise ValueError("must not be empty")
    if len(name) > limits.MAX_PROJECT_NAME_LENGTH:
        raise ValueError(f"must be at most {limits.MAX_PROJECT_NAME_LENGTH} characters")
    return name


def _clean_description(value: str) -> str:
    description = reject_unsafe(value, LINE_BREAKS_AND_TABS).strip()
    if len(description) > limits.MAX_PROJECT_DESCRIPTION_LENGTH:
        raise ValueError(f"must be at most {limits.MAX_PROJECT_DESCRIPTION_LENGTH} characters")
    return description


ProjectName = Annotated[str, AfterValidator(_clean_name)]
ProjectDescription = Annotated[str, AfterValidator(_clean_description)]


ChunkSize = Annotated[int, Field(strict=True, ge=limits.MIN_CHUNK_SIZE, le=limits.MAX_CHUNK_SIZE)]
ChunkOverlap = Annotated[int, Field(strict=True, ge=0)]
TopK = Annotated[int, Field(strict=True, ge=limits.MIN_TOP_K, le=limits.MAX_TOP_K)]
Temperature = Annotated[
    float,
    Field(
        strict=True,
        allow_inf_nan=False,
        ge=limits.MIN_TEMPERATURE,
        le=limits.MAX_TEMPERATURE,
    ),
]


class PartialUpdate(StrictRequest):
    """Send only the fields to change, send at least one, and never null."""

    @model_validator(mode="after")
    def require_a_real_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        nulled = sorted(name for name in self.model_fields_set if getattr(self, name) is None)
        if nulled:
            raise ValueError(f"{', '.join(nulled)} cannot be null")
        return self


class CreateProjectRequest(StrictRequest):
    name: ProjectName
    description: ProjectDescription = ""
    default_strategy: Strategy = Strategy.SIMPLE
    chunk_size: ChunkSize
    chunk_overlap: ChunkOverlap
    top_k: TopK
    temperature: Temperature


class UpdateProjectRequest(PartialUpdate):
    name: ProjectName | None = None
    description: ProjectDescription | None = None
    default_strategy: Strategy | None = None


class UpdateSettingsRequest(PartialUpdate):
    chunk_size: ChunkSize | None = None
    chunk_overlap: ChunkOverlap | None = None
    top_k: TopK | None = None
    temperature: Temperature | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    default_strategy: Strategy
    created_at: datetime
    updated_at: datetime


class ProjectSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_size: int
    chunk_overlap: int
    top_k: int
    temperature: float
    settings_version: int
    updated_at: datetime


class SettingValues(BaseModel):
    chunk_size: int
    chunk_overlap: int
    top_k: int
    temperature: float


class IntegerRange(BaseModel):
    min: int
    max: int


class NumberRange(BaseModel):
    min: float
    max: float


class OverlapRange(BaseModel):
    min: int
    max_share_of_chunk_size: float


class SettingLimits(BaseModel):
    chunk_size: IntegerRange
    chunk_overlap: OverlapRange
    top_k: IntegerRange
    temperature: NumberRange


class SettingDefaultsResponse(BaseModel):
    defaults: SettingValues
    limits: SettingLimits
    strategies: list[Strategy]
