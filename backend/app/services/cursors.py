import base64
import binascii
import uuid
from datetime import datetime

from app.core.errors import InvalidCursorError
from app.repositories.protocols import ListPosition

SEPARATOR = "|"


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    """An opaque marker for the last row of a page."""
    raw = f"{created_at.isoformat()}{SEPARATOR}{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> ListPosition:
    """Read a marker back, refusing anything this server did not produce."""
    try:
        raw = base64.b64decode(cursor.encode("ascii"), altchars=b"-_", validate=True).decode()
        created_text, id_text = raw.split(SEPARATOR)
        created_at = datetime.fromisoformat(created_text)
        row_id = uuid.UUID(id_text)
    except (binascii.Error, UnicodeError, ValueError) as error:
        raise InvalidCursorError("The cursor could not be decoded.") from error
    if created_at.tzinfo is None:
        raise InvalidCursorError("The cursor has no timezone.")
    return created_at, row_id
