"""Isolated unit tests for Stage 4 LangGraph agent (no live Groq/DB required)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.agent.classifier import QuestionCategory, classify_user_question
from backend.agent.graph import build_agent_graph
from backend.agent.nodes import route_question
from backend.agent.service import AgentResponse, process_message
from backend.rag.pipeline import RAGResponse, SourceCitation


def _make_mock_llm(category: str, intent: str = "test_intent") -> MagicMock:
    mock_llm = MagicMock()
    mock_llm.invoke.return_value = SimpleNamespace(
        content=f'{{"category": "{category}", "intent": "{intent}"}}'
    )
    return mock_llm


# --- Classification Tests ---


@pytest.mark.parametrize(
    ("question", "expected_cat"),
    [
        ("What is the leave policy?", QuestionCategory.HR_POLICY),
        ("How do I report a lost laptop?", QuestionCategory.IT_POLICY),
        ("How many casual leaves do I have remaining?", QuestionCategory.EMPLOYEE_SPECIFIC),
        ("Who won the cricket match?", QuestionCategory.UNSUPPORTED),
    ],
)
def test_classifier_categories(question: str, expected_cat: QuestionCategory) -> None:
    """Classifier returns validated QuestionCategory for each domain."""
    mock_llm = _make_mock_llm(expected_cat.value)
    result = classify_user_question(question, llm=mock_llm)
    assert result.category == expected_cat


def test_classifier_invalid_json_falls_back_safely() -> None:
    """Malformed JSON or unknown category triggers deterministic fallback."""
    bad_llm = MagicMock()
    bad_llm.invoke.return_value = SimpleNamespace(content="not valid json at all")

    res_it = classify_user_question("What is the password security policy?", llm=bad_llm)
    assert res_it.category == QuestionCategory.IT_POLICY

    res_unsup = classify_user_question("Tell me a movie recommendation", llm=bad_llm)
    assert res_unsup.category == QuestionCategory.UNSUPPORTED


def test_classifier_llm_exception_falls_back_safely() -> None:
    """LLM invocation failure falls back safely without raising."""
    failing_llm = MagicMock()
    failing_llm.invoke.side_effect = RuntimeError("Groq unavailable")

    res = classify_user_question("Show my leave history", llm=failing_llm)
    assert res.category == QuestionCategory.EMPLOYEE_SPECIFIC


# --- Routing Tests ---


@pytest.mark.parametrize(
    ("category", "expected_route"),
    [
        (QuestionCategory.HR_POLICY.value, "rag"),
        (QuestionCategory.IT_POLICY.value, "rag"),
        (QuestionCategory.EMPLOYEE_SPECIFIC.value, "employee"),
        (QuestionCategory.UNSUPPORTED.value, "unsupported"),
    ],
)
def test_route_question_mapping(category: str, expected_route: str) -> None:
    """Conditional router maps each category to the expected target node."""
    assert route_question({"question_category": category}) == expected_route


# --- Graph, RAG Integration & Conversation Memory Tests ---


async def test_hr_and_it_routing_calls_rag_and_preserves_citations() -> None:
    """HR and IT questions invoke RAG pipeline and preserve source citations."""
    mock_rag = AsyncMock(
        return_value=RAGResponse(
            answer="Full-time employees receive 12 Casual Leave days per year.",
            sources=[
                SourceCitation(
                    document_name="leave_policy.txt",
                    category="HR",
                    section="Section 2.1",
                    page_number=1,
                    similarity_score=0.85,
                )
            ],
            retrieved_chunks=[{"chunk_id": 1, "chunk_text": "12 Casual Leave days"}],
            relevance_scores=[0.85],
            has_sufficient_context=True,
        )
    )
    graph = build_agent_graph(llm=_make_mock_llm("hr_policy", "leave_policy"), rag_fn=mock_rag)

    res = await process_message(
        message="What is the casual leave policy?",
        conversation_id="conv-hr-1",
        graph=graph,
    )
    assert isinstance(res, AgentResponse)
    assert res.question_category == "hr_policy"
    assert "12 Casual Leave" in res.answer
    assert len(res.sources) == 1
    assert res.sources[0]["document_name"] == "leave_policy.txt"
    assert res.has_sufficient_context is True
    mock_rag.assert_awaited_once_with(
        question="What is the casual leave policy?", category="HR"
    )


async def test_employee_specific_and_unsupported_handling() -> None:
    """Employee-specific and unsupported questions route without calling RAG."""
    mock_rag = AsyncMock()

    emp_graph = build_agent_graph(
        llm=_make_mock_llm("employee_specific", "leave_balance"),
        rag_fn=mock_rag,
    )
    emp_res = await process_message("How many leaves do I have?", "conv-emp-1", graph=emp_graph)
    assert emp_res.question_category == "employee_specific"
    assert "session context is required" in emp_res.answer.lower()
    mock_rag.assert_not_awaited()

    unsup_graph = build_agent_graph(
        llm=_make_mock_llm("unsupported", "out_of_scope"),
        rag_fn=mock_rag,
    )
    unsup_res = await process_message("Write a Python game", "conv-unsup-1", graph=unsup_graph)
    assert unsup_res.question_category == "unsupported"
    assert "company hr policies" in unsup_res.answer.lower()
    mock_rag.assert_not_awaited()


async def test_rag_failure_is_handled_safely() -> None:
    """RAG exceptions return a safe fallback message without leaking internal errors."""
    failing_rag = AsyncMock(side_effect=RuntimeError("DB connection secret=xyz"))
    graph = build_agent_graph(llm=_make_mock_llm("it_policy"), rag_fn=failing_rag)

    res = await process_message("What is the VPN policy?", "conv-err-1", graph=graph)
    assert res.question_category == "it_policy"
    assert "temporarily unable to access" in res.answer.lower()
    assert "secret=xyz" not in res.answer


async def test_conversation_memory_and_isolation() -> None:
    """Messages persist within a conversation_id and never leak across conversation IDs."""
    mock_rag = AsyncMock(
        return_value=RAGResponse(
            answer="Grounded policy answer.",
            sources=[],
            retrieved_chunks=[],
            relevance_scores=[],
            has_sufficient_context=True,
        )
    )
    graph = build_agent_graph(llm=_make_mock_llm("hr_policy"), rag_fn=mock_rag)

    await process_message("First question in A", "conv-A", graph=graph)
    await process_message("Second question in A", "conv-A", graph=graph)
    await process_message("Only question in B", "conv-B", graph=graph)

    state_a = await graph.aget_state({"configurable": {"thread_id": "conv-A"}})
    state_b = await graph.aget_state({"configurable": {"thread_id": "conv-B"}})

    msgs_a = state_a.values["messages"]
    msgs_b = state_b.values["messages"]

    # 2 turns in A = 4 messages (2 Human + 2 AI); 1 turn in B = 2 messages
    assert len(msgs_a) == 4
    assert len(msgs_b) == 2
    assert all("conv-A" not in m.content for m in msgs_b)
    assert "First question in A" not in [m.content for m in msgs_b]


async def test_service_input_validation_and_graph_error_handling() -> None:
    """Empty inputs raise ValueError; unexpected graph failures return safe AgentResponse."""
    with pytest.raises(ValueError, match="Message cannot be empty"):
        await process_message("   ", "conv-1")

    with pytest.raises(ValueError, match="conversation_id cannot be empty"):
        await process_message("Hello", "   ")

    broken_graph = MagicMock()
    broken_graph.ainvoke = AsyncMock(side_effect=RuntimeError("GROQ_API_KEY=secret"))
    res = await process_message("What is WFH policy?", "conv-broken", graph=broken_graph)
    assert "unexpected error occurred" in res.answer.lower()
    assert "GROQ_API_KEY" not in res.answer
