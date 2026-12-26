"""Input validation and safe normalization for user messages."""

import re
import unicodedata

from pydantic import BaseModel

from backend.core.config import get_settings


class InputValidationResult(BaseModel):
    """Structured result of incoming message validation."""

    is_valid: bool
    normalized_text: str = ""
    error: str | None = None


_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")


def validate_input(
    message: object,
    max_length: int | None = None,
) -> InputValidationResult:
    """Validate message type, non-emptiness, control characters, and max length."""
    if not isinstance(message, str):
        return InputValidationResult(
            is_valid=False,
            error="Invalid request format: message must be a text string.",
        )

    if "\x00" in message:
        return InputValidationResult(
            is_valid=False,
            error="Malformed request: null bytes are not permitted.",
        )

    cleaned = unicodedata.normalize("NFKC", message)
    cleaned = _CONTROL_CHAR_RE.sub("", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()

    if not cleaned:
        return InputValidationResult(
            is_valid=False,
            error="Message cannot be empty.",
        )

    settings = get_settings()
    limit = max_length if max_length is not None else settings.MAX_INPUT_LENGTH
    if len(cleaned) > limit:
        return InputValidationResult(
            is_valid=False,
            error=f"Message exceeds maximum allowed length of {limit} characters.",
        )

    return InputValidationResult(is_valid=True, normalized_text=cleaned)
