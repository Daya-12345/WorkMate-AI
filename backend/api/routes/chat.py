"""Chat endpoint integrating the LangGraph agent, guardrails, RAG, and MCP."""

import logging
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from backend.agent.classifier import QuestionCategory
from backend.agent.service import process_message
from backend.api.dependencies import get_demo_employee_context
from backend.api.schemas.chat import ChatRequest, ChatResponse, CitationSchema

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["Chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    payload: ChatRequest,
    employee_context: dict[str, str] | None = Depends(get_demo_employee_context),
) -> ChatResponse:
    """Process an employee message through guardrails, LangGraph, RAG, and MCP."""
    conv_id = (payload.conversation_id or "").strip() or f"conv-{uuid.uuid4().hex[:12]}"

    try:
        agent_res = await process_message(
            message=payload.message,
            conversation_id=conv_id,
            employee_context=employee_context,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.error("Unhandled chat error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected internal error occurred.",
        ) from exc

    # Reject missing session context for employee-specific or ticket requests with HTTP 401.
    if (
        agent_res.question_category
        in {
            QuestionCategory.EMPLOYEE_SPECIFIC.value,
            QuestionCategory.TICKET_CREATION.value,
        }
        and employee_context is None
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Authentication required: provide a valid X-Demo-Session-Token "
                "header to access personal employee records or IT tickets."
            ),
        )

    citations = [
        CitationSchema(
            document_name=src["document_name"],
            category=src["category"],
            section=src["section"],
            page_number=int(src["page_number"]),
            similarity_score=float(src["similarity_score"]),
        )
        for src in agent_res.sources
        if isinstance(src, dict) and "document_name" in src
    ]

    return ChatResponse(
        answer=agent_res.answer,
        conversation_id=agent_res.conversation_id,
        question_category=agent_res.question_category,
        intent=agent_res.intent,
        citations=citations,
        guardrail_blocked=agent_res.guardrail_blocked,
        guardrail_reason=agent_res.guardrail_reason,
        pii_redacted=agent_res.pii_redacted,
        mcp_tool_used=agent_res.mcp_tool_used,
        pending_ticket=agent_res.pending_ticket,
        created_ticket=agent_res.created_ticket,
        has_sufficient_context=agent_res.has_sufficient_context,
    )
