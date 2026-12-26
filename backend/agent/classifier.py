"""Question classification module using Groq with validated JSON and safe fallback."""

from enum import Enum
import json
import logging
import re

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from backend.rag.generator import create_groq_llm

logger = logging.getLogger(__name__)


class QuestionCategory(str, Enum):
    """Allowed routing categories for incoming user questions."""

    HR_POLICY = "hr_policy"
    IT_POLICY = "it_policy"
    EMPLOYEE_SPECIFIC = "employee_specific"
    TICKET_CREATION = "ticket_creation"
    UNSUPPORTED = "unsupported"


class ClassificationResult(BaseModel):
    """Validated classification output."""

    category: QuestionCategory
    intent: str = Field(default="general_query")


CLASSIFIER_SYSTEM_PROMPT = """You are a strict query router for WorkMate AI, an HR and IT helpdesk assistant.
Classify the user's latest question into EXACTLY ONE of these categories:
- "hr_policy": Questions about general company HR policies (leave rules, WFH, expenses, reimbursement, parental leave, probation).
- "it_policy": Questions about general company IT policies (passwords, MFA, VPN, security, laptops, equipment, lost devices, software).
- "employee_specific": Questions asking for the user's own personal/account records (e.g., "my remaining leave balance", "show my leave history", "my employee details").
- "ticket_creation": Requests to create, raise, open, or submit an IT support ticket (e.g., "My laptop is not starting, please raise an IT ticket", "create a ticket for VPN issue").
- "unsupported": Anything outside HR/IT helpdesk (sports, coding games, movies, weather, general trivia, etc.).

Respond with ONLY a valid JSON object in this exact format:
{"category": "<one of: hr_policy, it_policy, employee_specific, ticket_creation, unsupported>", "intent": "<short_snake_case_intent>"}"""


def _heuristic_classify(question: str) -> ClassificationResult:
    """Deterministic fallback classifier if LLM output is unavailable or invalid."""
    q = question.lower()

    employee_markers = (
        "my leave",
        "my casual leave",
        "my sick leave",
        "my earned leave",
        "do i have remaining",
        "leave balance",
        "leave history",
        "my profile",
        "my employee",
        "my details",
        "department",
        "designation",
        "my role",
        "joining date",
        "who am i",
    )
    if any(m in q for m in employee_markers):
        return ClassificationResult(
            category=QuestionCategory.EMPLOYEE_SPECIFIC,
            intent="employee_record_lookup",
        )

    if any(
        t in q
        for t in (
            "raise an it ticket",
            "raise a ticket",
            "create an it ticket",
            "create a ticket",
            "open a ticket",
            "submit a ticket",
            "log a ticket",
            "raise it ticket",
            "create it ticket",
            "it ticket for",
        )
    ):
        return ClassificationResult(
            category=QuestionCategory.TICKET_CREATION,
            intent="create_it_ticket",
        )

    it_markers = (
        "laptop",
        "password",
        "mfa",
        "vpn",
        "security",
        "phishing",
        "equipment",
        "hardware",
        "software",
        "bitlocker",
        "filevault",
        "it ",
        "device",
    )
    if any(m in q for m in it_markers):
        return ClassificationResult(
            category=QuestionCategory.IT_POLICY,
            intent="it_policy_query",
        )

    hr_markers = (
        "leave",
        "wfh",
        "work from home",
        "remote work",
        "hybrid",
        "reimbursement",
        "expense",
        "allowance",
        "travel",
        "probation",
        "maternity",
        "paternity",
        "bereavement",
        "hr ",
        "policy",
    )
    if any(m in q for m in hr_markers):
        return ClassificationResult(
            category=QuestionCategory.HR_POLICY,
            intent="hr_policy_query",
        )

    return ClassificationResult(
        category=QuestionCategory.UNSUPPORTED,
        intent="out_of_scope",
    )


def _parse_classifier_json(raw_text: str) -> ClassificationResult | None:
    """Parse and validate JSON returned by the classifier LLM."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not fence_match:
        return None
    try:
        payload = json.loads(fence_match.group(0))
        category = QuestionCategory(payload.get("category", "").strip())
        intent = str(payload.get("intent", "general_query")).strip() or "general_query"
        return ClassificationResult(category=category, intent=intent)
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def classify_user_question(
    question: str,
    history: list[AnyMessage] | None = None,
    llm: BaseChatModel | None = None,
) -> ClassificationResult:
    """Classify a user question using Groq, with strict validation and safe fallback."""
    recent_context = ""
    if history:
        # Include up to last 4 prior messages for follow-up disambiguation.
        tail = history[-4:]
        recent_lines = [
            f"{type(m).__name__}: {m.content}" for m in tail if getattr(m, "content", None)
        ]
        if recent_lines:
            recent_context = "Recent conversation:\n" + "\n".join(recent_lines) + "\n\n"

    user_prompt = f"{recent_context}Latest user question:\n{question.strip()}"

    try:
        client = llm or create_groq_llm(temperature=0.0)
        response = client.invoke(
            [
                SystemMessage(content=CLASSIFIER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        raw_content = (
            response.content
            if isinstance(response.content, str)
            else str(response.content)
        )
        parsed = _parse_classifier_json(raw_content)
        if parsed is not None:
            return parsed

        logger.warning("Invalid classifier JSON output; using heuristic fallback.")
        return _heuristic_classify(question)
    except Exception as exc:
        logger.warning(
            "Classifier LLM call failed (%s); using heuristic fallback.",
            type(exc).__name__,
        )
        return _heuristic_classify(question)
