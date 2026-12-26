"""Deterministic mock Groq LLM for reliable PostgreSQL/pgvector/MCP integration tests."""

import json
import re
from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.agent.classifier import _heuristic_classify


def _fake_groq_invoke(messages: list) -> SimpleNamespace:
    """Return deterministic, context-grounded responses based on prompt type."""
    system_text = str(getattr(messages[0], "content", ""))
    user_text = str(getattr(messages[-1], "content", ""))

    # 1. Classifier prompt
    if "strict query router" in system_text.lower():
        q_match = re.search(r"Latest user question:\s*(.+)$", user_text, re.DOTALL)
        question = q_match.group(1).strip() if q_match else user_text
        res = _heuristic_classify(question)
        return SimpleNamespace(
            content=json.dumps({"category": res.category.value, "intent": res.intent})
        )

    # 2. Employee MCP formatting prompt
    if "Verified MCP Result JSON:" in user_text:
        json_match = re.search(
            r"Verified MCP Result JSON:\s*(\{.*\})", user_text, re.DOTALL
        )
        if json_match:
            data = json.loads(json_match.group(1))
            if "remaining_days" in data:
                return SimpleNamespace(
                    content=(
                        f"You have {data['remaining_days']} day(s) of "
                        f"{data.get('leave_type', 'leave')} remaining."
                    )
                )
            if "department" in data:
                return SimpleNamespace(
                    content=f"You work in the {data['department']} department."
                )
            if "records" in data:
                recs = data["records"]
                summary = ", ".join(
                    f"{r['leave_type']} ({r['status']})" for r in recs
                )
                return SimpleNamespace(content=f"Your leave history: {summary}")
        return SimpleNamespace(content="Employee record retrieved.")

    # 3. RAG policy answer generation prompt
    sources = re.findall(r"Source:\s*([^\s|]+)", user_text)
    cited = ", ".join(dict.fromkeys(sources)) if sources else "policy documents"
    return SimpleNamespace(
        content=f"Based on {cited}, please refer to the cited policy section."
    )


def make_deterministic_groq_llm() -> MagicMock:
    """Create a MagicMock ChatGroq replacement for deterministic integration tests."""
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = _fake_groq_invoke
    return mock_llm
