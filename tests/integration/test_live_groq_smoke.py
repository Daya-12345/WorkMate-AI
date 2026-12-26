"""Optional manual smoke test calling the live Groq API.

Run explicitly when verifying live Groq connectivity:
    pytest -m live_groq -v
"""

import uuid

import pytest

from backend.agent.service import process_message

pytestmark = [pytest.mark.integration, pytest.mark.live_groq]


async def test_manual_live_groq_smoke() -> None:
    """Verify live Groq classification and RAG answer generation end-to-end."""
    conv_id = f"live-smoke-{uuid.uuid4().hex[:8]}"
    res = await process_message(
        "How many Casual Leave days do full-time employees get per year?",
        conversation_id=conv_id,
    )
    assert res.question_category == "hr_policy"
    assert res.has_sufficient_context is True
    assert any(s["document_name"] == "leave_policy.txt" for s in res.sources)
