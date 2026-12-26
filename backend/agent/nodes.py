"""LangGraph node functions for WorkMate AI."""

from collections.abc import Awaitable, Callable
import json
import logging
import re
from typing import Any
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from backend.agent.classifier import QuestionCategory, classify_user_question
from backend.agent.state import AgentState
from backend.guardrails.guardrail_service import (
    run_input_guardrails,
    run_output_guardrails,
)
from backend.integrations.monday_client import (
    MondayValidationError,
    validate_ticket_fields,
)
from backend.mcp_server.client import ALLOWED_EMPLOYEE_TOOLS, EmployeeMCPClient
from backend.mcp_server.context import get_dev_session_token_for_employee
from backend.rag.generator import create_groq_llm
from backend.rag.pipeline import RAGResponse, answer_policy_question

logger = logging.getLogger(__name__)

RAGCallable = Callable[..., Awaitable[RAGResponse]]
MCPClientFactory = Callable[[], EmployeeMCPClient]

EMPLOYEE_FORMAT_SYSTEM_PROMPT = """You are WorkMate AI, an HR and IT helpdesk assistant.
Format a concise, accurate, polite response to the employee's question using ONLY the verified MCP database result JSON provided.
Rules:
1. Never invent, estimate, or alter any numbers, dates, names, or statuses.
2. Only state facts present in the MCP result JSON.
3. If the MCP result shows an error or empty records, state that clearly without guessing.
4. Keep the response concise and professional."""


def input_node(state: AgentState) -> dict[str, Any]:
    """Normalize the incoming question and clear per-turn response fields."""
    question = state.get("user_question", "").strip()
    if not question and state.get("messages"):
        last_msg = state["messages"][-1]
        question = str(getattr(last_msg, "content", "")).strip()

    return {
        "user_question": question,
        "guardrail_blocked": False,
        "guardrail_reason": None,
        "pii_redacted_input": False,
        "pii_redacted_output": False,
        "mcp_tool_used": None,
        "mcp_result": None,
        "created_ticket": None,
        "retrieved_chunks": [],
        "sources": [],
        "relevance_scores": [],
        "has_sufficient_context": False,
        "answer": "",
        "error": None,
    }


def make_input_guardrail_node(
    llm: BaseChatModel | None = None,
) -> Callable[[AgentState], dict[str, Any]]:
    """Run input validation, prompt injection detection, PII redaction, and domain validation."""

    def input_guardrails(state: AgentState) -> dict[str, Any]:
        messages = state.get("messages", [])
        prior_history = messages[:-1] if len(messages) > 1 else []
        res = run_input_guardrails(
            message=state["user_question"],
            conversation_id=state.get("conversation_id"),
            history=prior_history,
            llm=llm,
        )
        if not res.allowed:
            return {
                "guardrail_blocked": True,
                "guardrail_reason": res.blocked_by,
                "pii_redacted_input": res.pii_redacted,
                "question_category": QuestionCategory.UNSUPPORTED.value,
                "intent": f"blocked_{res.blocked_by or 'guardrail'}",
                "answer": res.rejection_reason,
                "has_sufficient_context": False,
            }
        return {
            "user_question": res.sanitized_message,
            "guardrail_blocked": False,
            "guardrail_reason": None,
            "pii_redacted_input": res.pii_redacted,
        }

    return input_guardrails


_CONFIRM_PHRASES: frozenset[str] = frozenset(
    {
        "yes",
        "yes please",
        "confirm",
        "confirm ticket",
        "create it",
        "create ticket",
        "proceed",
        "go ahead",
        "submit",
        "ok confirm",
    }
)
_CANCEL_PHRASES: frozenset[str] = frozenset(
    {
        "no",
        "cancel",
        "cancel ticket",
        "discard",
        "nevermind",
        "never mind",
        "stop",
        "don't create",
        "do not create",
    }
)


def route_after_guardrails(state: AgentState) -> str:
    """Short-circuit blocked requests or route pending ticket confirmations."""
    if state.get("guardrail_blocked"):
        return "blocked"

    if state.get("pending_ticket"):
        normalized = re.sub(r"[.!?\s]+$", "", state["user_question"].strip().lower())
        if normalized in _CONFIRM_PHRASES:
            return "ticket_confirm"
        if normalized in _CANCEL_PHRASES:
            return "ticket_cancel"

    return "classify"


def make_classify_node(
    llm: BaseChatModel | None = None,
) -> Callable[[AgentState], dict[str, Any]]:
    """Create a classification node optionally bound to a specific LLM (for testing)."""

    def classify_question(state: AgentState) -> dict[str, Any]:
        messages = state.get("messages", [])
        prior_history = messages[:-1] if len(messages) > 1 else []
        result = classify_user_question(
            question=state["user_question"],
            history=prior_history,
            llm=llm,
        )
        return {
            "question_category": result.category.value,
            "intent": result.intent,
        }

    return classify_question


def route_question(state: AgentState) -> str:
    """Conditional edge router mapping classified category to the target node."""
    category = state.get("question_category", QuestionCategory.UNSUPPORTED.value)
    if category in {QuestionCategory.HR_POLICY.value, QuestionCategory.IT_POLICY.value}:
        return "rag"
    if category == QuestionCategory.EMPLOYEE_SPECIFIC.value:
        return "employee"
    if category == QuestionCategory.TICKET_CREATION.value:
        return "ticket_draft"
    return "unsupported"


def make_rag_node(
    rag_fn: RAGCallable | None = None,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the RAG retrieval + generation node delegating to answer_policy_question()."""
    pipeline_fn = rag_fn or answer_policy_question

    async def retrieve_policy_information(state: AgentState) -> dict[str, Any]:
        category_map = {
            QuestionCategory.HR_POLICY.value: "HR",
            QuestionCategory.IT_POLICY.value: "IT",
        }
        rag_category = category_map.get(state.get("question_category", ""))

        try:
            rag_result = await pipeline_fn(
                question=state["user_question"],
                category=rag_category,
            )
            return {
                "answer": rag_result.answer,
                "sources": [s.model_dump() for s in rag_result.sources],
                "retrieved_chunks": rag_result.retrieved_chunks,
                "relevance_scores": rag_result.relevance_scores,
                "has_sufficient_context": rag_result.has_sufficient_context,
                "error": None,
            }
        except Exception as exc:
            logger.error("RAG node error: %s", type(exc).__name__)
            return {
                "answer": (
                    "I am temporarily unable to access the policy knowledge base. "
                    "Please try again shortly."
                ),
                "sources": [],
                "retrieved_chunks": [],
                "relevance_scores": [],
                "has_sufficient_context": False,
                "error": f"RAG_ERROR:{type(exc).__name__}",
            }

    return retrieve_policy_information


def select_employee_mcp_tool(question: str) -> tuple[str, dict[str, Any]]:
    """Deterministically map employee-specific intent to an allowlisted MCP tool."""
    q = question.lower()

    if "history" in q or "past leave" in q or "leave status" in q or "applied" in q:
        args: dict[str, Any] = {"limit": 10}
        for status_opt in ("Approved", "Pending", "Rejected"):
            if status_opt.lower() in q:
                args["status"] = status_opt
                break
        return "get_leave_history", args

    if "casual" in q:
        return "get_leave_balance_by_type", {"leave_type": "Casual Leave"}
    if "sick" in q:
        return "get_leave_balance_by_type", {"leave_type": "Sick Leave"}
    if "earned" in q:
        return "get_leave_balance_by_type", {"leave_type": "Earned Leave"}

    if any(
        kw in q
        for kw in (
            "department",
            "designation",
            "joining",
            "profile",
            "employee detail",
            "my details",
            "who am i",
            "my role",
        )
    ):
        return "get_employee_details", {}

    return "get_leave_balance", {}


def _format_employee_answer_fallback(tool_name: str, data: dict[str, Any]) -> str:
    """Deterministic fallback formatter if Groq formatting is unavailable."""
    if tool_name == "get_employee_details":
        return (
            f"Employee {data.get('employee_id')}: {data.get('full_name')}, "
            f"{data.get('designation')} in {data.get('department')} "
            f"(joined {data.get('joining_date')})."
        )
    if tool_name == "get_leave_balance":
        return (
            f"Your leave balances ({data.get('employee_id')}): "
            f"Casual Leave: {data.get('casual_leave')} days, "
            f"Sick Leave: {data.get('sick_leave')} days, "
            f"Earned Leave: {data.get('earned_leave')} days."
        )
    if tool_name == "get_leave_balance_by_type":
        return (
            f"You have {data.get('remaining_days')} day(s) of "
            f"{data.get('leave_type')} remaining."
        )
    if tool_name == "get_leave_history":
        records = data.get("records", [])
        if not records:
            return "You have no leave history records matching that request."
        lines = [
            f"- {r['leave_type']}: {r['start_date']} to {r['end_date']} "
            f"({r['number_of_days']} day(s), {r['status']})"
            for r in records
        ]
        return "Your leave history:\n" + "\n".join(lines)
    return json.dumps(data)


def make_employee_mcp_node(
    mcp_client_factory: MCPClientFactory | None = None,
    llm: BaseChatModel | None = None,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the employee-specific node that invokes scoped MCP tools."""
    client_factory = mcp_client_factory or EmployeeMCPClient

    async def handle_employee_query(state: AgentState) -> dict[str, Any]:
        # Resolve trusted session token strictly from application context.
        token = state.get("demo_session_token") or get_dev_session_token_for_employee(
            state.get("employee_id")
        )
        if not token:
            return {
                "answer": (
                    "Employee session context is required to access personal HR records. "
                    "Please sign in or provide a valid session context."
                ),
                "mcp_tool_used": None,
                "mcp_result": None,
                "has_sufficient_context": False,
            }

        tool_name, tool_args = select_employee_mcp_tool(state["user_question"])
        if tool_name not in ALLOWED_EMPLOYEE_TOOLS:
            return {
                "answer": "Requested operation is not permitted.",
                "mcp_tool_used": None,
                "mcp_result": None,
                "has_sufficient_context": False,
            }

        try:
            async with client_factory() as client:
                mcp_res = await client.invoke_tool(
                    tool_name=tool_name,
                    arguments=tool_args,
                    demo_session_token=token,
                )
        except Exception as exc:
            logger.error("MCP client connection error: %s", type(exc).__name__)
            return {
                "answer": (
                    "Employee data service is temporarily unavailable. "
                    "Please ensure the MCP server is running and try again."
                ),
                "mcp_tool_used": tool_name,
                "mcp_result": None,
                "has_sufficient_context": False,
                "error": f"MCP_CONNECTION_ERROR:{type(exc).__name__}",
            }

        if not mcp_res.get("ok"):
            return {
                "answer": mcp_res.get(
                    "error",
                    "I could not retrieve your employee record at this time.",
                ),
                "mcp_tool_used": tool_name,
                "mcp_result": mcp_res,
                "has_sufficient_context": False,
            }

        data = mcp_res.get("data", {})
        try:
            client = llm or create_groq_llm(temperature=0.0)
            prompt = (
                f"Employee Question: {state['user_question']}\n\n"
                f"MCP Tool Used: {tool_name}\n"
                f"Verified MCP Result JSON:\n{json.dumps(data, indent=2)}"
            )
            ai_msg = client.invoke(
                [
                    SystemMessage(content=EMPLOYEE_FORMAT_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]
            )
            answer_text = (
                ai_msg.content
                if isinstance(ai_msg.content, str)
                else str(ai_msg.content)
            ).strip()
        except Exception as exc:
            logger.warning(
                "Groq formatting failed (%s); using deterministic formatter.",
                type(exc).__name__,
            )
            answer_text = _format_employee_answer_fallback(tool_name, data)

        return {
            "answer": answer_text,
            "mcp_tool_used": tool_name,
            "mcp_result": mcp_res,
            "has_sufficient_context": True,
            "error": None,
        }

    return handle_employee_query


def _extract_ticket_draft_fallback(question: str) -> dict[str, str]:
    """Deterministic ticket field extractor when Groq is unavailable."""
    q = question.lower()
    if any(k in q for k in ("laptop", "hardware", "monitor", "keyboard", "mouse", "power", "battery", "screen")):
        category = "Hardware"
    elif any(k in q for k in ("vpn", "wifi", "wi-fi", "network", "internet", "ethernet")):
        category = "Network"
    elif any(k in q for k in ("password", "login", "sso", "mfa", "access", "locked", "account")):
        category = "Access"
    elif any(k in q for k in ("phishing", "virus", "malware", "security", "stolen", "lost")):
        category = "Security"
    elif any(k in q for k in ("software", "install", "app", "license")):
        category = "Software"
    else:
        category = "Other"

    if any(k in q for k in ("not starting", "won't start", "dead", "stolen", "lost", "locked", "urgent", "down", "critical", "broken")):
        priority = "High"
    elif any(k in q for k in ("minor", "low", "whenever", "question")):
        priority = "Low"
    else:
        priority = "Medium"

    cleaned_title = re.sub(
        r"\b(?:please\s+)?(?:raise|create|open|submit|log)\s+(?:an?\s+)?(?:it\s+)?ticket(?:\s+for)?\b",
        "",
        question,
        flags=re.IGNORECASE,
    ).strip(" .,:;-")
    if len(cleaned_title) < 3:
        cleaned_title = "IT Support Request"
    if len(cleaned_title) > 100:
        cleaned_title = cleaned_title[:97] + "..."

    return {
        "title": cleaned_title,
        "category": category,
        "priority": priority,
        "description": question.strip(),
    }


def make_ticket_draft_node(
    llm: BaseChatModel | None = None,
) -> Callable[[AgentState], dict[str, Any]]:
    """Draft a Monday.com IT ticket and request explicit user confirmation."""

    def handle_ticket_draft(state: AgentState) -> dict[str, Any]:
        token = state.get("demo_session_token") or get_dev_session_token_for_employee(
            state.get("employee_id")
        )
        owner_id = state.get("employee_id")
        if not token or not owner_id:
            return {
                "pending_ticket": None,
                "answer": (
                    "Employee session context is required to raise an IT support ticket. "
                    "Please sign in with a valid demo session."
                ),
                "has_sufficient_context": False,
            }

        draft = _extract_ticket_draft_fallback(state["user_question"])
        try:
            client = llm or create_groq_llm(temperature=0.0)
            prompt = (
                "Extract structured IT support ticket fields from the employee's request.\n"
                "Allowed categories: Hardware, Software, Network, Access, Security, Other.\n"
                "Allowed priorities: Low, Medium, High.\n"
                "Respond with ONLY JSON: "
                '{"title": "...", "category": "...", "priority": "...", "description": "..."}\n\n'
                f"Employee Request: {state['user_question']}"
            )
            resp = client.invoke(
                [
                    SystemMessage(content="You extract structured IT support ticket JSON."),
                    HumanMessage(content=prompt),
                ]
            )
            raw = resp.content if isinstance(resp.content, str) else str(resp.content)
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                draft = {
                    "title": str(parsed.get("title", draft["title"])),
                    "category": str(parsed.get("category", draft["category"])),
                    "priority": str(parsed.get("priority", draft["priority"])),
                    "description": str(parsed.get("description", draft["description"])),
                }
        except Exception:
            pass

        try:
            title, desc, cat, prio = validate_ticket_fields(
                title=draft["title"],
                description=draft["description"],
                category=draft["category"],
                priority=draft["priority"],
            )
        except MondayValidationError as exc:
            return {
                "pending_ticket": None,
                "answer": f"Could not prepare ticket: {exc}",
                "has_sufficient_context": False,
            }

        pending = {
            "title": title,
            "category": cat,
            "priority": prio,
            "description": desc,
            "request_ref": f"wm-{uuid.uuid4().hex[:12]}",
            "owner_employee_id": owner_id,
        }
        preview_text = (
            "I can create an IT ticket with the following details:\n"
            f"Title: {title}\n"
            f"Category: {cat}\n"
            f"Priority: {prio}\n"
            f"Description: {desc}\n\n"
            "Would you like me to create this ticket? (Reply 'Confirm' or 'Cancel')"
        )
        return {
            "pending_ticket": pending,
            "created_ticket": None,
            "answer": preview_text,
            "has_sufficient_context": True,
        }

    return handle_ticket_draft


def make_ticket_confirm_node(
    mcp_client_factory: MCPClientFactory | None = None,
) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
    """Create the Monday.com ticket via MCP only after explicit confirmation."""
    client_factory = mcp_client_factory or EmployeeMCPClient

    async def handle_ticket_confirm(state: AgentState) -> dict[str, Any]:
        pending = state.get("pending_ticket")
        token = state.get("demo_session_token") or get_dev_session_token_for_employee(
            state.get("employee_id")
        )
        current_emp = state.get("employee_id")

        if not pending or not token or not current_emp:
            return {
                "pending_ticket": None,
                "question_category": QuestionCategory.TICKET_CREATION.value,
                "intent": "ticket_confirm_denied",
                "answer": "No valid pending ticket or active employee session was found.",
            }

        if pending.get("owner_employee_id") != current_emp:
            return {
                "pending_ticket": None,
                "question_category": QuestionCategory.TICKET_CREATION.value,
                "intent": "ticket_confirm_denied",
                "answer": "Ticket confirmation denied because the employee session changed.",
            }

        try:
            async with client_factory() as client:
                mcp_res = await client.invoke_tool(
                    tool_name="create_ticket",
                    arguments={
                        "title": pending["title"],
                        "description": pending["description"],
                        "category": pending["category"],
                        "priority": pending["priority"],
                        "request_ref": pending.get("request_ref"),
                    },
                    demo_session_token=token,
                )
        except Exception as exc:
            logger.error("MCP ticket creation failed: %s", type(exc).__name__)
            return {
                "pending_ticket": pending,
                "question_category": QuestionCategory.TICKET_CREATION.value,
                "intent": "ticket_create_failed",
                "mcp_tool_used": "create_ticket",
                "answer": (
                    "Unable to reach the ticket service right now. "
                    "Your ticket has not been created yet."
                ),
            }

        if not mcp_res.get("ok"):
            return {
                "pending_ticket": pending,
                "question_category": QuestionCategory.TICKET_CREATION.value,
                "intent": "ticket_create_failed",
                "mcp_tool_used": "create_ticket",
                "mcp_result": mcp_res,
                "answer": mcp_res.get(
                    "error", "Failed to create the IT ticket in Monday.com."
                ),
            }

        ticket_data = mcp_res.get("data", {})
        url_line = f"\nLink: {ticket_data['url']}" if ticket_data.get("url") else ""
        return {
            "pending_ticket": None,
            "created_ticket": ticket_data,
            "question_category": QuestionCategory.TICKET_CREATION.value,
            "intent": "ticket_created",
            "mcp_tool_used": "create_ticket",
            "mcp_result": mcp_res,
            "has_sufficient_context": True,
            "answer": (
                f"Your IT support ticket has been created in Monday.com.\n"
                f"Ticket ID: {ticket_data.get('ticket_id')}\n"
                f"Title: {ticket_data.get('title')}\n"
                f"Category: {ticket_data.get('category')} | Priority: {ticket_data.get('priority')}"
                f"{url_line}"
            ),
        }

    return handle_ticket_confirm


def handle_ticket_cancel(state: AgentState) -> dict[str, Any]:
    """Discard pending ticket details when the user cancels."""
    return {
        "pending_ticket": None,
        "created_ticket": None,
        "question_category": QuestionCategory.TICKET_CREATION.value,
        "intent": "ticket_cancelled",
        "answer": "Ticket creation cancelled. The pending ticket details have been discarded.",
    }


def handle_unsupported_question(state: AgentState) -> dict[str, Any]:
    """Polite refusal for questions outside HR and IT helpdesk scope."""
    return {
        "answer": (
            "I am WorkMate AI, an HR and IT helpdesk assistant. "
            "I can only help with company HR policies, IT policies, and workplace support questions."
        ),
        "sources": [],
        "retrieved_chunks": [],
        "relevance_scores": [],
        "has_sufficient_context": False,
    }


def format_response(state: AgentState) -> dict[str, Any]:
    """Validate/redact output and persist the final assistant reply into conversation memory."""
    raw_answer = state.get("answer") or (
        "I could not generate a response for your request. Please try rephrasing."
    )
    out = run_output_guardrails(
        response_text=raw_answer,
        conversation_id=state.get("conversation_id"),
        trusted_employee_id=state.get("employee_id"),
        is_employee_data=(
            state.get("question_category") == QuestionCategory.EMPLOYEE_SPECIFIC.value
        ),
    )
    return {
        "answer": out.sanitized_answer,
        "pii_redacted_output": out.pii_redacted,
        "messages": [AIMessage(content=out.sanitized_answer)],
    }
