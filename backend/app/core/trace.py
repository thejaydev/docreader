import re
import uuid
from contextvars import ContextVar

TRACE_ID_HEADER = "x-trace-id"
TRACE_ID_PATTERN = re.compile(r"[0-9a-f]{32}")

trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")


def new_trace_id() -> str:
    return uuid.uuid4().hex


def is_valid_trace_id(value: str) -> bool:
    return TRACE_ID_PATTERN.fullmatch(value) is not None
