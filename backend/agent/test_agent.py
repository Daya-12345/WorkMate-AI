"""Interactive CLI for testing the WorkMate AI LangGraph agent with MCP."""

import asyncio
import uuid

from backend.agent.service import process_message
from backend.database.connection import close_db


async def interactive_agent_loop() -> None:
    """Run an interactive multi-turn conversation loop with the LangGraph agent."""
    conversation_id = f"cli-{uuid.uuid4().hex[:8]}"
    employee_id = "E101"

    print("=" * 64)
    print("WorkMate AI - LangGraph Agent CLI (with MCP)")
    print(f"Active conversation_id: {conversation_id} | Demo Employee: {employee_id}")
    print("Commands: 'new', 'employee E102' (or 'employee none'), 'exit' / 'quit'")
    print("=" * 64)

    try:
        while True:
            user_input = input("\nYou: ").strip()
            if not user_input:
                continue
            if user_input.lower() in {"exit", "quit", "q"}:
                print("Goodbye!")
                break
            if user_input.lower() == "new":
                conversation_id = f"cli-{uuid.uuid4().hex[:8]}"
                print(f"Started new conversation: {conversation_id}")
                continue
            if user_input.lower().startswith("employee "):
                val = user_input.split(" ", 1)[1].strip()
                employee_id = None if val.lower() == "none" else val.upper()
                print(f"Switched demo employee context to: {employee_id}")
                continue

            ctx = {"employee_id": employee_id} if employee_id else None
            result = await process_message(
                message=user_input,
                conversation_id=conversation_id,
                employee_context=ctx,
            )

            print(
                f"\n[Category: {result.question_category} | Intent: {result.intent}"
                + (f" | MCP Tool: {result.mcp_tool_used}" if result.mcp_tool_used else "")
                + "]"
            )
            print(f"WorkMate AI: {result.answer}")

            if result.sources:
                print("\nSources:")
                for src in result.sources:
                    print(
                        f"  - {src['document_name']} ({src['category']}) | "
                        f"{src['section']} (p.{src['page_number']}) | "
                        f"similarity={src['similarity_score']:.4f}"
                    )
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint."""
    asyncio.run(interactive_agent_loop())


if __name__ == "__main__":
    main()
