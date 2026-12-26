"""Request and response schemas for chat and health endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Incoming chat payload (never accepts employee_id as identity)."""

    message: str = Field(..., min_length=1, description="Employee question or request")
    conversation_id: str | None = Field(
        default=None,
        description="Optional conversation thread ID for multi-turn memory",
    )


class CitationSchema(BaseModel):
    """Policy source citation metadata."""

    document_name: str
    category: str
    section: str
    page_number: int
    similarity_score: float


class ChatResponse(BaseModel):
    """Structured response returned by POST /api/v1/chat."""

    answer: str
    conversation_id: str
    question_category: str
    intent: str
    citations: list[CitationSchema] = Field(default_factory=list)
    guardrail_blocked: bool = False
    guardrail_reason: str | None = None
    pii_redacted: bool = False
    mcp_tool_used: str | None = None
    pending_ticket: dict[str, Any] | None = None
    created_ticket: dict[str, Any] | None = None
    has_sufficient_context: bool = False


class HealthResponse(BaseModel):
    """Simple application liveness response."""

    status: str
    app_name: str
    environment: str


class ReadinessResponse(BaseModel):
    """Dependency readiness response."""

    status: str
    database: str
    pgvector: str
