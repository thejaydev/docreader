from pydantic import BaseModel, ConfigDict, Field


class FieldError(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    """The one error shape every endpoint returns."""

    code: str
    message: str
    trace_id: str
    field_errors: list[FieldError] | None = None


class StrictRequest(BaseModel):
    """Base for request bodies: unknown fields are an error, so none can be smuggled in."""

    model_config = ConfigDict(extra="forbid")


class Page[Item](BaseModel):
    """The one pagination shape every list endpoint returns."""

    items: list[Item]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class CursorPage[Item](BaseModel):
    """A list read by scrolling: pass `next_cursor` back to get what follows; null means the end."""

    items: list[Item]
    next_cursor: str | None


def request_too_large_error(max_bytes: int, trace_id: str) -> ErrorResponse:
    return ErrorResponse(
        code="request_too_large",
        message=f"Request body exceeds the {max_bytes} byte limit.",
        trace_id=trace_id,
    )
