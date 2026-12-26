"""Deterministic PII detection for emails, Indian phones, Aadhaar, PAN, and cards."""

from enum import Enum
import re

from pydantic import BaseModel, Field


class PIIType(str, Enum):
    """Supported sensitive PII categories."""

    EMAIL = "email"
    PHONE = "phone"
    AADHAAR = "aadhaar"
    PAN = "pan"
    CARD = "card"


class PIIMatch(BaseModel):
    """A single detected PII span with masked preview (never raw sensitive value)."""

    pii_type: PIIType
    start: int
    end: int
    masked_preview: str


class PIIDetectionResult(BaseModel):
    """Structured PII detection summary."""

    has_pii: bool = False
    matches: list[PIIMatch] = Field(default_factory=list)
    detected_types: list[PIIType] = Field(default_factory=list)


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\-\s]?|0)?[6-9]\d{4}[\-\s]?\d{5}(?!\d)")
_AADHAAR_RE = re.compile(r"(?<!\d)[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}(?!\d)")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_CARD_GROUPED_RE = re.compile(r"(?<!\d)(?:\d{4}[\s\-]){3}\d{4}(?!\d)")
_CARD_CONTIGUOUS_RE = re.compile(r"(?<!\d)\d{13,19}(?!\d)")


def _luhn_valid(digits: str) -> bool:
    """Validate card-like digit sequence using the Luhn checksum."""
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        num = ord(ch) - ord("0")
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def _mask_preview(raw_value: str) -> str:
    """Return a safe masked preview showing at most the last 2 characters."""
    if len(raw_value) <= 4:
        return "****"
    return f"***{raw_value[-2:]}"


def detect_pii(text: str) -> PIIDetectionResult:
    """Detect sensitive PII spans in text without logging or fabricating values.

    Ordinary employee IDs such as E101 or E102 are intentionally not flagged.
    """
    if not text:
        return PIIDetectionResult()

    candidates: list[PIIMatch] = []

    for m in _EMAIL_RE.finditer(text):
        candidates.append(
            PIIMatch(
                pii_type=PIIType.EMAIL,
                start=m.start(),
                end=m.end(),
                masked_preview=_mask_preview(m.group(0)),
            )
        )

    for m in _PAN_RE.finditer(text):
        candidates.append(
            PIIMatch(
                pii_type=PIIType.PAN,
                start=m.start(),
                end=m.end(),
                masked_preview=_mask_preview(m.group(0)),
            )
        )

    for m in _CARD_GROUPED_RE.finditer(text):
        candidates.append(
            PIIMatch(
                pii_type=PIIType.CARD,
                start=m.start(),
                end=m.end(),
                masked_preview=_mask_preview(m.group(0)),
            )
        )

    for m in _CARD_CONTIGUOUS_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if _luhn_valid(digits):
            candidates.append(
                PIIMatch(
                    pii_type=PIIType.CARD,
                    start=m.start(),
                    end=m.end(),
                    masked_preview=_mask_preview(m.group(0)),
                )
            )

    for m in _AADHAAR_RE.finditer(text):
        # Skip if overlapped by an already matched 16-digit card span.
        if any(c.start <= m.start() and m.end() <= c.end for c in candidates):
            continue
        candidates.append(
            PIIMatch(
                pii_type=PIIType.AADHAAR,
                start=m.start(),
                end=m.end(),
                masked_preview=_mask_preview(m.group(0)),
            )
        )

    for m in _PHONE_RE.finditer(text):
        if any(c.start <= m.start() and m.end() <= c.end for c in candidates):
            continue
        candidates.append(
            PIIMatch(
                pii_type=PIIType.PHONE,
                start=m.start(),
                end=m.end(),
                masked_preview=_mask_preview(m.group(0)),
            )
        )

    # Deduplicate overlapping spans, preferring earlier/longer matches.
    candidates.sort(key=lambda item: (item.start, -(item.end - item.start)))
    non_overlapping: list[PIIMatch] = []
    last_end = -1
    for item in candidates:
        if item.start >= last_end:
            non_overlapping.append(item)
            last_end = item.end

    detected_types = list(dict.fromkeys(m.pii_type for m in non_overlapping))
    return PIIDetectionResult(
        has_pii=bool(non_overlapping),
        matches=non_overlapping,
        detected_types=detected_types,
    )
