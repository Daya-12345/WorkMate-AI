"""PII redaction utilities preserving sentence readability."""

from backend.guardrails.pii_detection import PIIDetectionResult, PIIType, detect_pii

REDACTION_PLACEHOLDERS: dict[PIIType, str] = {
    PIIType.EMAIL: "[EMAIL_REDACTED]",
    PIIType.PHONE: "[PHONE_REDACTED]",
    PIIType.AADHAAR: "[AADHAAR_REDACTED]",
    PIIType.PAN: "[PAN_REDACTED]",
    PIIType.CARD: "[CARD_REDACTED]",
}


def redact_pii(
    text: str,
    categories: set[PIIType] | None = None,
) -> tuple[str, PIIDetectionResult]:
    """Redact configured PII categories from text while preserving readability.

    Ordinary employee identifiers such as E101 are never redacted.
    """
    if not text:
        return text, PIIDetectionResult()

    detection = detect_pii(text)
    if not detection.has_pii:
        return text, detection

    allowed = categories if categories is not None else set(PIIType)
    filtered_matches = [m for m in detection.matches if m.pii_type in allowed]
    if not filtered_matches:
        return text, PIIDetectionResult()

    redacted = text
    for match in sorted(filtered_matches, key=lambda m: m.start, reverse=True):
        placeholder = REDACTION_PLACEHOLDERS[match.pii_type]
        redacted = redacted[: match.start] + placeholder + redacted[match.end :]

    filtered_types = list(dict.fromkeys(m.pii_type for m in filtered_matches))
    return redacted, PIIDetectionResult(
        has_pii=True,
        matches=filtered_matches,
        detected_types=filtered_types,
    )


def redact_text(text: str, categories: set[PIIType] | None = None) -> str:
    """Convenience helper returning only the redacted string."""
    redacted, _ = redact_pii(text, categories=categories)
    return redacted
