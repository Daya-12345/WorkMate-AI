"""Unified security guardrail service and safe security audit logging."""

import logging

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AnyMessage
from pydantic import BaseModel, Field

from backend.core.config import get_settings
from backend.guardrails.audit import log_security_event
from backend.guardrails.domain_validation import validate_domain
from backend.guardrails.injection_detection import (
    InjectionSeverity,
    detect_prompt_injection,
)
from backend.guardrails.input_validation import validate_input
from backend.guardrails.output_validation import validate_output
from backend.guardrails.pii_redaction import redact_pii


class GuardrailInputResult(BaseModel):
    """Combined result of all pre-LLM/RAG/MCP input security checks."""

    allowed: bool
    sanitized_message: str = ""
    rejection_reason: str = ""
    blocked_by: str | None = None  # "input_validation", "prompt_injection", "domain_validation"
    pii_redacted: bool = False
    pii_types: list[str] = Field(default_factory=list)
    domain: str | None = None


class GuardrailOutputResult(BaseModel):
    """Combined result of post-generation output security checks."""

    is_safe: bool
    sanitized_answer: str
    pii_redacted: bool = False
    issues_detected: list[str] = Field(default_factory=list)


def run_input_guardrails(
    message: object,
    conversation_id: str | None = None,
    history: list[AnyMessage] | None = None,
    llm: BaseChatModel | None = None,
) -> GuardrailInputResult:
    """Execute input validation, injection detection, PII redaction, and domain checks."""
    settings = get_settings()

    # 1. Input validation
    val_res = validate_input(message)
    if not val_res.is_valid:
        log_security_event(
            event_type="input_validation_failed",
            detection_category="malformed_input",
            severity=InjectionSeverity.LOW.value,
            blocked=True,
            conversation_id=conversation_id,
        )
        return GuardrailInputResult(
            allowed=False,
            rejection_reason=val_res.error or "Invalid input message.",
            blocked_by="input_validation",
        )

    cleaned = val_res.normalized_text

    # 2. Prompt injection detection (before PII redaction or LLM/RAG/MCP)
    if settings.ENABLE_PROMPT_INJECTION_GUARD:
        inj_res = detect_prompt_injection(cleaned)
        if inj_res.is_injection:
            log_security_event(
                event_type="prompt_injection_blocked",
                detection_category=",".join(inj_res.matched_patterns),
                severity=inj_res.severity.value,
                blocked=True,
                conversation_id=conversation_id,
            )
            return GuardrailInputResult(
                allowed=False,
                rejection_reason=(
                    "Your request was blocked by security guardrails because it "
                    "appears to contain restricted or adversarial instructions."
                ),
                blocked_by="prompt_injection",
            )

    # 3. PII detection & redaction before external LLM/RAG calls
    pii_redacted = False
    pii_types: list[str] = []
    if settings.ENABLE_PII_REDACTION:
        redacted_text, pii_res = redact_pii(cleaned)
        if pii_res.has_pii:
            cleaned = redacted_text
            pii_redacted = True
            pii_types = [t.value for t in pii_res.detected_types]
            log_security_event(
                event_type="pii_redacted_input",
                detection_category=",".join(pii_types),
                severity=InjectionSeverity.MEDIUM.value,
                blocked=False,
                conversation_id=conversation_id,
            )

    # 4. HR / IT domain validation
    dom_res = validate_domain(cleaned, history=history, llm=llm)
    if not dom_res.is_allowed:
        log_security_event(
            event_type="out_of_scope_blocked",
            detection_category=dom_res.domain,
            severity=InjectionSeverity.LOW.value,
            blocked=True,
            conversation_id=conversation_id,
        )
        return GuardrailInputResult(
            allowed=False,
            sanitized_message=cleaned,
            rejection_reason=(
                "I am WorkMate AI, an HR and IT helpdesk assistant. "
                "I can only assist with company HR policies, IT policies, and workplace support questions."
            ),
            blocked_by="domain_validation",
            pii_redacted=pii_redacted,
            pii_types=pii_types,
            domain=dom_res.domain,
        )

    return GuardrailInputResult(
        allowed=True,
        sanitized_message=cleaned,
        pii_redacted=pii_redacted,
        pii_types=pii_types,
        domain=dom_res.domain,
    )


def run_output_guardrails(
    response_text: str,
    conversation_id: str | None = None,
    trusted_employee_id: str | None = None,
    is_employee_data: bool = False,
) -> GuardrailOutputResult:
    """Validate and redact outgoing responses before returning them to the user."""
    settings = get_settings()
    out_res = validate_output(
        response_text=response_text,
        trusted_employee_id=trusted_employee_id,
        is_employee_data=is_employee_data,
        enable_pii_redaction=settings.ENABLE_PII_REDACTION,
    )

    if out_res.issues_detected:
        log_security_event(
            event_type="output_validation_triggered",
            detection_category=",".join(out_res.issues_detected),
            severity=(
                InjectionSeverity.HIGH.value
                if not out_res.is_safe
                else InjectionSeverity.MEDIUM.value
            ),
            blocked=not out_res.is_safe,
            conversation_id=conversation_id,
        )

    return GuardrailOutputResult(
        is_safe=out_res.is_safe,
        sanitized_answer=out_res.sanitized_text,
        pii_redacted=out_res.pii_redacted,
        issues_detected=out_res.issues_detected,
    )
