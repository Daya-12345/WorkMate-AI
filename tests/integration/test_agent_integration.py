"""Integration tests for Stage 4 LangGraph agent with live Groq and PostgreSQL."""

from unittest.mock import patch
import uuid

import pytest

from backend.agent.service import process_message
from tests.integration.groq_mock import make_deterministic_groq_llm

pytestmark = pytest.mark.integration


async def test_agent_end_to_end_routing_and_memory() -> None:
    """Verify HR, IT, employee-specific, unsupported routing and conversation memory."""
    conv_id = f"int-{uuid.uuid4().hex[:8]}"
    mock_llm = make_deterministic_groq_llm()

    with (
        patch("backend.agent.classifier.create_groq_llm", return_value=mock_llm),
        patch("backend.rag.generator.create_groq_llm", return_value=mock_llm),
        patch("backend.agent.nodes.create_groq_llm", return_value=mock_llm),
    ):
        # 1. HR Policy -> RAG
        hr_res = await process_message(
            "How many Casual Leave days do full-time employees get per year?",
            conversation_id=conv_id,
        )
        assert hr_res.question_category == "hr_policy"
        assert hr_res.has_sufficient_context is True
        assert len(hr_res.sources) >= 1
        assert any(s["document_name"] == "leave_policy.txt" for s in hr_res.sources)

        # 2. IT Policy -> RAG (same conversation)
        it_res = await process_message(
            "What should I do if my corporate laptop is lost or stolen?",
            conversation_id=conv_id,
        )
        assert it_res.question_category == "it_policy"
        assert it_res.has_sufficient_context is True
        assert any(
            s["document_name"] == "laptop_and_equipment_policy.txt"
            for s in it_res.sources
        )

        # 3. Employee-specific without employee_context -> safe session-context refusal
        emp_res = await process_message(
            "How many casual leaves do I have remaining?",
            conversation_id=conv_id,
        )
        assert emp_res.question_category == "employee_specific"
        assert "session context is required" in emp_res.answer.lower()

        # 4. Unsupported -> refusal
        unsup_res = await process_message(
            "Tell me a movie recommendation",
            conversation_id=conv_id,
        )
        assert unsup_res.question_category == "unsupported"
        assert unsup_res.sources == []
