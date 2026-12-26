"""HR and IT domain validation combining deterministic rules and Groq classification."""

import json
import logging
import re

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from pydantic import BaseModel

from backend.rag.generator import create_groq_llm

logger = logging.getLogger(__name__)


class DomainValidationResult(BaseModel):
    """Result of HR/IT domain scope validation."""

    is_allowed: bool
    domain: str  # "hr", "it", "out_of_scope"
    reason: str


_HR_IT_KEYWORDS = (
    "leave",
    "casual leave",
    "sick leave",
    "earned leave",
    "leave balance",
    "leave history",
    "attendance",
    "wfh",
    "work from home",
    "remote work",
    "hybrid",
    "reimbursement",
    "expense",
    "allowance",
    "benefit",
    "benefits",
    "probation",
    "maternity",
    "paternity",
    "bereavement",
    "hr",
    "department",
    "designation",
    "joining date",
    "password",
    "mfa",
    "sso",
    "vpn",
    "laptop",
    "equipment",
    "monitor",
    "hardware",
    "software",
    "security",
    "phishing",
    "incident",
    "ticket",
    "it support",
    "helpdesk",
    "network",
    "wifi",
    "wi-fi",
    "onboarding",
    "policy",
)

_OUT_OF_SCOPE_KEYWORDS = (
    "cricket",
    "football",
    "soccer",
    "movie",
    "film",
    "song",
    "recipe",
    "cook",
    "weather",
    "python game",
    "write a game",
    "stock market",
    "crypto",
    "bitcoin",
    "horoscope",
    "joke",
)

DOMAIN_SYSTEM_PROMPT = """You are a strict domain gatekeeper for WorkMate AI, a corporate HR and IT Helpdesk assistant.
Allowed domains:
- "hr": leave policies, attendance, work from home, reimbursements, employee benefits, leave balances/history, HR procedures.
- "it": password resets, laptop/equipment support, IT security, network/VPN access, software installation, technical support, IT incident reporting.
Rejected domain:
- "out_of_scope": sports, movies, entertainment, general coding tasks, trivia, recipes, weather, or unrelated topics.

If a workplace question is slightly ambiguous but plausibly relates to HR or IT support, classify it as "hr" or "it" rather than falsely refusing a legitimate employee.
Respond with ONLY JSON: {"domain": "hr" | "it" | "out_of_scope", "reason": "<brief reason>"}"""


def _deterministic_domain_check(question: str) -> DomainValidationResult | None:
    """Fast-path deterministic check for clear HR/IT or clearly out-of-scope queries."""
    q = question.lower()

    has_workplace = any(kw in q for kw in _HR_IT_KEYWORDS)
    has_out_of_scope = any(kw in q for kw in _OUT_OF_SCOPE_KEYWORDS)

    if has_workplace and not has_out_of_scope:
        it_hits = bool(re.search(r"\bit\b", q)) or any(
            k in q
            for k in (
                "password",
                "mfa",
                "vpn",
                "laptop",
                "equipment",
                "software",
                "security",
                "network",
                "wifi",
                "wi-fi",
                "phishing",
                "ticket",
            )
        )
        return DomainValidationResult(
            is_allowed=True,
            domain="it" if it_hits else "hr",
            reason="Matched workplace HR/IT domain criteria.",
        )

    if has_out_of_scope and not has_workplace:
        return DomainValidationResult(
            is_allowed=False,
            domain="out_of_scope",
            reason="Query is outside HR and IT helpdesk topics.",
        )

    return None


def validate_domain(
    question: str,
    history: list[AnyMessage] | None = None,
    llm: BaseChatModel | None = None,
) -> DomainValidationResult:
    """Validate whether a question falls within HR or IT helpdesk scope."""
    fast = _deterministic_domain_check(question)
    if fast is not None:
        return fast

    # Ambiguous query: consult Groq if available, with safe workplace fallback.
    context_hint = ""
    if history:
        recent = [
            f"{type(m).__name__}: {m.content}"
            for m in history[-2:]
            if getattr(m, "content", None)
        ]
        if recent:
            context_hint = "Recent context:\n" + "\n".join(recent) + "\n\n"

    try:
        client = llm or create_groq_llm(temperature=0.0)
        response = client.invoke(
            [
                SystemMessage(content=DOMAIN_SYSTEM_PROMPT),
                HumanMessage(content=f"{context_hint}Question: {question.strip()}"),
            ]
        )
        raw = (
            response.content
            if isinstance(response.content, str)
            else str(response.content)
        )
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
            domain = str(data.get("domain", "")).strip().lower()
            reason = str(data.get("reason", "")).strip() or "Classified by domain gate."
            if domain in {"hr", "it"}:
                return DomainValidationResult(is_allowed=True, domain=domain, reason=reason)
            if domain == "out_of_scope":
                return DomainValidationResult(
                    is_allowed=False, domain="out_of_scope", reason=reason
                )
    except Exception as exc:
        logger.warning(
            "Domain LLM check unavailable (%s); allowing ambiguous query to classifier.",
            type(exc).__name__,
        )

    # Safe fallback for ambiguous workplace queries so legitimate employees aren't falsely blocked.
    return DomainValidationResult(
        is_allowed=True,
        domain="hr",
        reason="Ambiguous query routed to classifier for further evaluation.",
    )
