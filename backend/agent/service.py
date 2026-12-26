"""High-level async service wrapping the compiled LangGraph agent."""

import logging
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, Field

from backend.agent.classifier import QuestionCategory
from backend.agent.graph import agent_graph
from backend.mcp_server.context import (
    DEV_DEMO_SESSIONS,
    sanitize_employee_context,
)

logger = logging.getLogger(__name__)


class AgentResponse(BaseModel):
    """Structured response returned by the WorkMate AI agent service."""

    conversation_id: str
    answer: str
    question_category: str
    intent: str
    guardrail_blocked: bool = False
    guardrail_reason: str | None = None
    pii_redacted: bool = False
    mcp_tool_used: str | None = None
    pending_ticket: dict[str, Any] | None = None
    created_ticket: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    retrieved_chunks: list[dict[str, Any]] = Field(default_factory=list)
    relevance_scores: list[float] = Field(default_factory=list)
    has_sufficient_context: bool = False


async def process_message(
    message: str,
    conversation_id: str,
    employee_context: dict[str, Any] | None = None,
    graph: CompiledStateGraph | None = None,
) -> AgentResponse:
    """Validate input, invoke the LangGraph agent for a conversation, and return structured output."""
    cleaned_message = (message or "").strip()
    cleaned_conv_id = (conversation_id or "").strip()

    if not cleaned_message:
        raise ValueError("Message cannot be empty.")
    if not cleaned_conv_id:
        raise ValueError("conversation_id cannot be empty.")

    # Trusted application-level employee identity only (never parsed from user message).
    demo_session_token = sanitize_employee_context(employee_context)
    trusted_employee_id = (
        DEV_DEMO_SESSIONS.get(demo_session_token) if demo_session_token else None
    )

    compiled = graph or agent_graph
    config = {"configurable": {"thread_id": cleaned_conv_id}}
    initial_input = {
        "messages": [HumanMessage(content=cleaned_message)],
        "user_question": cleaned_message,
        "employee_id": trusted_employee_id,
        "demo_session_token": demo_session_token,
        "conversation_id": cleaned_conv_id,
    }

    try:
        final_state = await compiled.ainvoke(initial_input, config=config)
        return AgentResponse(
            conversation_id=cleaned_conv_id,
            answer=final_state.get("answer", ""),
            question_category=final_state.get(
                "question_category", QuestionCategory.UNSUPPORTED.value
            ),
            intent=final_state.get("intent", "unknown"),
            guardrail_blocked=bool(final_state.get("guardrail_blocked", False)),
            guardrail_reason=final_state.get("guardrail_reason"),
            pii_redacted=bool(
                final_state.get("pii_redacted_input", False)
                or final_state.get("pii_redacted_output", False)
            ),
            mcp_tool_used=final_state.get("mcp_tool_used"),
            pending_ticket=final_state.get("pending_ticket"),
            created_ticket=final_state.get("created_ticket"),
            sources=final_state.get("sources", []),
            retrieved_chunks=final_state.get("retrieved_chunks", []),
            relevance_scores=final_state.get("relevance_scores", []),
            has_sufficient_context=bool(
                final_state.get("has_sufficient_context", False)
            ),
        )
    except Exception as exc:
        logger.error(
            "Agent execution failed for conversation '%s': %s",
            cleaned_conv_id,
            type(exc).__name__,
        )
        return AgentResponse(
            conversation_id=cleaned_conv_id,
            answer=(
                "An unexpected error occurred while processing your request. "
                "Please try again."
            ),
            question_category=QuestionCategory.UNSUPPORTED.value,
            intent="error",
            has_sufficient_context=False,
        )
