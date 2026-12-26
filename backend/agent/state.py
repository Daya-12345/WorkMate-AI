"""LangGraph state definition for the WorkMate AI agent."""

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """Typed state passed across LangGraph nodes and persisted per thread_id."""

    messages: Annotated[list[AnyMessage], add_messages]
    user_question: str
    # Trusted application-level employee identity only (never parsed from user text).
    employee_id: str | None
    demo_session_token: str | None
    conversation_id: str
    question_category: str
    intent: str
    guardrail_blocked: bool
    guardrail_reason: str | None
    pii_redacted_input: bool
    pii_redacted_output: bool
    mcp_tool_used: str | None
    mcp_result: dict[str, Any] | None
    pending_ticket: dict[str, Any] | None
    created_ticket: dict[str, Any] | None
    retrieved_chunks: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    answer: str
    relevance_scores: list[float]
    has_sufficient_context: bool
    error: str | None
