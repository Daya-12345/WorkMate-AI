"""Interactive CLI for testing the WorkMate AI RAG pipeline."""

import asyncio

from backend.database.connection import close_db
from backend.rag.pipeline import answer_policy_question


async def interactive_loop() -> None:
    """Prompt the user for HR/IT policy questions and display grounded answers."""
    print("=" * 60)
    print("WorkMate AI - Standalone RAG Policy Assistant CLI")
    print("Type 'exit' or 'quit' to stop.")
    print("=" * 60)

    try:
        while True:
            question = input("\nQuestion: ").strip()
            if not question:
                continue
            if question.lower() in {"exit", "quit", "q"}:
                print("Goodbye!")
                break

            cat_input = input("Category filter (HR / IT / Enter for all): ").strip().upper()
            category = cat_input if cat_input in {"HR", "IT"} else None

            try:
                result = await answer_policy_question(question=question, category=category)
            except Exception as exc:
                print(f"\n[Error] {exc}")
                continue

            print("\n--- Answer ---")
            print(result.answer)

            print("\n--- Sources & Similarity Scores ---")
            if not result.sources:
                print("No relevant policy sources found above threshold.")
            else:
                for src in result.sources:
                    print(
                        f"- {src.document_name} ({src.category}) | "
                        f"{src.section} (p.{src.page_number}) | "
                        f"similarity={src.similarity_score:.4f}"
                    )
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint."""
    asyncio.run(interactive_loop())


if __name__ == "__main__":
    main()
