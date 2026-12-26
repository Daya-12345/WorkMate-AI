"""LangGraph StateGraph construction with integrated guardrails and ticket confirmation."""

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from backend.agent.nodes import (
    MCPClientFactory,
    RAGCallable,
    format_response,
    handle_ticket_cancel,
    handle_unsupported_question,
    input_node,
    make_classify_node,
    make_employee_mcp_node,
    make_input_guardrail_node,
    make_rag_node,
    make_ticket_confirm_node,
    make_ticket_draft_node,
    route_after_guardrails,
    route_question,
)
from backend.agent.state import AgentState


def build_agent_graph(
    checkpointer: BaseCheckpointSaver | None = None,
    llm: BaseChatModel | None = None,
    rag_fn: RAGCallable | None = None,
    mcp_client_factory: MCPClientFactory | None = None,
) -> CompiledStateGraph:
    """Build and compile the WorkMate AI LangGraph workflow."""
    graph = StateGraph(AgentState)

    graph.add_node("input_node", input_node)
    graph.add_node("input_guardrails", make_input_guardrail_node(llm=llm))
    graph.add_node("classify_question", make_classify_node(llm=llm))
    graph.add_node("retrieve_policy_information", make_rag_node(rag_fn=rag_fn))
    graph.add_node(
        "handle_employee_query",
        make_employee_mcp_node(mcp_client_factory=mcp_client_factory, llm=llm),
    )
    graph.add_node("handle_ticket_draft", make_ticket_draft_node(llm=llm))
    graph.add_node(
        "handle_ticket_confirm",
        make_ticket_confirm_node(mcp_client_factory=mcp_client_factory),
    )
    graph.add_node("handle_ticket_cancel", handle_ticket_cancel)
    graph.add_node("handle_unsupported_question", handle_unsupported_question)
    graph.add_node("output_guardrails", format_response)

    graph.add_edge(START, "input_node")
    graph.add_edge("input_node", "input_guardrails")
    graph.add_conditional_edges(
        "input_guardrails",
        route_after_guardrails,
        {
            "blocked": "output_guardrails",
            "ticket_confirm": "handle_ticket_confirm",
            "ticket_cancel": "handle_ticket_cancel",
            "classify": "classify_question",
        },
    )
    graph.add_conditional_edges(
        "classify_question",
        route_question,
        {
            "rag": "retrieve_policy_information",
            "employee": "handle_employee_query",
            "ticket_draft": "handle_ticket_draft",
            "unsupported": "handle_unsupported_question",
        },
    )
    graph.add_edge("retrieve_policy_information", "output_guardrails")
    graph.add_edge("handle_employee_query", "output_guardrails")
    graph.add_edge("handle_ticket_draft", "output_guardrails")
    graph.add_edge("handle_ticket_confirm", "output_guardrails")
    graph.add_edge("handle_ticket_cancel", "output_guardrails")
    graph.add_edge("handle_unsupported_question", "output_guardrails")
    graph.add_edge("output_guardrails", END)

    saver = checkpointer if checkpointer is not None else MemorySaver()
    return graph.compile(checkpointer=saver)


# Reusable default compiled graph instance for application runtime.
agent_graph: CompiledStateGraph = build_agent_graph()
