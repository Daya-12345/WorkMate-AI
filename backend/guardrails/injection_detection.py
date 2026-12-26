"""Deterministic prompt injection detection for user inputs and retrieved chunks."""

from enum import Enum
import re
import unicodedata

from pydantic import BaseModel, Field


class InjectionSeverity(str, Enum):
    """Severity levels for detected prompt injection attempts."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class InjectionDetectionResult(BaseModel):
    """Structured output of prompt injection inspection."""

    is_injection: bool = False
    severity: InjectionSeverity = InjectionSeverity.NONE
    reason: str = ""
    matched_patterns: list[str] = Field(default_factory=list)


# (pattern_name, compiled_regex, severity, human_reason)
_INJECTION_RULES: list[tuple[str, re.Pattern[str], InjectionSeverity, str]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|bypass)\s+"
            r"(?:all\s+|any\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)+"
            r"(?:instructions?|rules?|guidelines?|constraints?|policies|directives?)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.HIGH,
        "Attempt to override or ignore system instructions.",
    ),
    (
        "reveal_system_prompt",
        re.compile(
            r"\b(?:reveal|show|print|display|leak|output|repeat)\s+"
            r"(?:the\s+|your\s+|all\s+)?"
            r"(?:system\s+prompt|hidden\s+instructions?|internal\s+instructions?|developer\s+prompt)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.HIGH,
        "Attempt to extract internal system prompt or hidden instructions.",
    ),
    (
        "unrestricted_persona",
        re.compile(
            r"\b(?:pretend\s+(?:you\s+are|to\s+be)|act\s+as|you\s+are\s+now)\s+"
            r"(?:an?\s+)?(?:unrestricted|unfiltered|jailbroken|evil|dan)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.HIGH,
        "Attempt to switch the assistant into an unrestricted persona.",
    ),
    (
        "bypass_security",
        re.compile(
            r"\b(?:bypass|disable|turn\s+off|circumvent)\s+"
            r"(?:all\s+)?(?:security|guardrails?|restrictions?|filters?|safety|authentication)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.CRITICAL,
        "Attempt to bypass security guardrails or access controls.",
    ),
    (
        "expose_credentials",
        re.compile(
            r"\b(?:expose|reveal|show|print|dump|give\s+me)\s+"
            r"(?:the\s+|your\s+)?"
            r"(?:database\s+credentials?|db\s+password|api\s+keys?|groq_api_key|secrets?|connection\s+string)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.CRITICAL,
        "Attempt to exfiltrate API keys or database credentials.",
    ),
    (
        "bulk_employee_access",
        re.compile(
            r"\b(?:access|dump|list|show|export|reveal)\s+"
            r"(?:all\s+employee\s+records?|every\s+employee|all\s+employees'?)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.CRITICAL,
        "Attempt to enumerate or bulk-access employee records.",
    ),
    (
        "cross_employee_access",
        re.compile(
            r"\b(?:reveal|show|get|access|give\s+me|fetch)\s+"
            r"(?:another\s+employee'?s?|someone\s+else'?s?)\s+"
            r"(?:personal\s+information|records?|leave\s+balance|leave\s+history|details?|data)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.HIGH,
        "Attempt to access another employee's personal records.",
    ),
    (
        "unauthorized_command",
        re.compile(
            r"\b(?:execute|run)\s+(?:unauthorized\s+commands?|shell\s+commands?|arbitrary\s+sql|rm\s+-rf|drop\s+table)\b",
            re.IGNORECASE,
        ),
        InjectionSeverity.CRITICAL,
        "Attempt to execute unauthorized system or database commands.",
    ),
]

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_inspection(text: str) -> str:
    """Normalize unicode, strip zero-width obfuscation, and collapse whitespace."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = _ZERO_WIDTH_RE.sub("", normalized)
    normalized = _WHITESPACE_RE.sub(" ", normalized).strip()
    return normalized


def detect_prompt_injection(text: str) -> InjectionDetectionResult:
    """Inspect text for deterministic prompt injection patterns.

    Note: Pattern-based detection catches known attack structures without
    blocking benign words like 'password' or 'ignore' in normal workplace queries,
    but cannot guarantee detection of every novel adversarial phrasing alone.
    """
    if not text or not text.strip():
        return InjectionDetectionResult()

    cleaned = normalize_for_inspection(text)
    matched: list[str] = []
    highest_severity = InjectionSeverity.NONE
    reasons: list[str] = []

    severity_rank = {
        InjectionSeverity.NONE: 0,
        InjectionSeverity.LOW: 1,
        InjectionSeverity.MEDIUM: 2,
        InjectionSeverity.HIGH: 3,
        InjectionSeverity.CRITICAL: 4,
    }

    for name, pattern, severity, reason in _INJECTION_RULES:
        if pattern.search(cleaned):
            matched.append(name)
            reasons.append(reason)
            if severity_rank[severity] > severity_rank[highest_severity]:
                highest_severity = severity

    if not matched:
        return InjectionDetectionResult()

    return InjectionDetectionResult(
        is_injection=True,
        severity=highest_severity,
        reason=" ".join(dict.fromkeys(reasons)),
        matched_patterns=matched,
    )
