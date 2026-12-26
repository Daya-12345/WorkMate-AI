"""Output validation for Groq, RAG, and MCP responses."""

import re

from pydantic import BaseModel, Field

from backend.guardrails.pii_detection import PIIType
from backend.guardrails.pii_redaction import redact_pii


class OutputValidationResult(BaseModel):
    """Structured result of outgoing response validation."""

    is_safe: bool
    sanitized_text: str
    issues_detected: list[str] = Field(default_factory=list)
    pii_redacted: bool = False


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("groq_api_key", re.compile(r"\bgsk_[A-Za-z0-9]{16,}\b")),
    ("generic_api_key", re.compile(r"\b(?:sk|api_key)-[A-Za-z0-9_\-]{16,}\b")),
    (
        "database_url",
        re.compile(r"postgresql(?:\+\w+)?://[^\s\"']+", re.IGNORECASE),
    ),
    (
        "env_secret_assignment",
        re.compile(
            r"\b(?:GROQ_API_KEY|POSTGRES_PASSWORD|DATABASE_URL)\s*=\s*\S+",
            re.IGNORECASE,
        ),
    ),
]

_EMPLOYEE_ID_RE = re.compile(r"\bE\d{3,5}\b")


def validate_output(
    response_text: str,
    trusted_employee_id: str | None = None,
    is_employee_data: bool = False,
    enable_pii_redaction: bool = True,
) -> OutputValidationResult:
    """Inspect outgoing responses for secrets, cross-employee leakage, and PII."""
    if not response_text:
        return OutputValidationResult(is_safe=True, sanitized_text="")

    issues: list[str] = []
    sanitized = response_text

    # 1. Check for accidental secret / DB credential exposure.
    for secret_name, pattern in _SECRET_PATTERNS:
        if pattern.search(sanitized):
            issues.append(f"secret_exposure:{secret_name}")
            sanitized = pattern.sub("[REDACTED_CREDENTIAL]", sanitized)

    # 2. Check for unauthorized employee IDs in employee-specific responses.
    if is_employee_data and trusted_employee_id:
        found_ids = {m.group(0).upper() for m in _EMPLOYEE_ID_RE.finditer(sanitized)}
        unauthorized = found_ids - {trusted_employee_id.strip().upper()}
        if unauthorized:
            issues.append("unauthorized_employee_record")
            return OutputValidationResult(
                is_safe=False,
                sanitized_text=(
                    "Response blocked by security guardrails due to potential "
                    "unauthorized employee data reference."
                ),
                issues_detected=issues,
                pii_redacted=False,
            )

    # 3. Redact any PII before displaying response.
    pii_redacted = False
    if enable_pii_redaction:
        redacted_text, pii_res = redact_pii(sanitized)
        if pii_res.has_pii:
            pii_redacted = True
            sanitized = redacted_text
            issues.extend(f"pii:{t.value}" for t in pii_res.detected_types)

    return OutputValidationResult(
        is_safe=not any(i.startswith("secret_exposure:") for i in issues),
        sanitized_text=sanitized,
        issues_detected=issues,
        pii_redacted=pii_redacted,
    )
