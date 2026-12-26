"""End-to-end RAG pipeline combining retrieval, relevance filtering, and Groq generation."""

from dataclasses import asdict
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.connection import AsyncSessionLocal
from backend.rag.embeddings import EmbeddingService
from backend.rag.generator import generate_policy_answer
from backend.rag.retriever import RetrievedChunk, retrieve_relevant_chunks


class SourceCitation(BaseModel):
    """Formatted source citation for a retrieved policy chunk."""

    document_name: str
    category: str
    section: str
    page_number: int
    similarity_score: float


class RAGResponse(BaseModel):
    """Structured output returned by the RAG pipeline."""

    answer: str
    sources: list[SourceCitation] = Field(default_factory=list)
    retrieved_chunks: list[dict[str, Any]] = Field(default_factory=list)
    relevance_scores: list[float] = Field(default_factory=list)
    has_sufficient_context: bool


def format_citations(chunks: list[RetrievedChunk]) -> list[SourceCitation]:
    """Deduplicate and format source citations from retrieved chunks."""
    seen: set[tuple[str, str, int]] = set()
    citations: list[SourceCitation] = []
    for chunk in chunks:
        key = (chunk.document_name, chunk.section, chunk.page_number)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            SourceCitation(
                document_name=chunk.document_name,
                category=chunk.category,
                section=chunk.section,
                page_number=chunk.page_number,
                similarity_score=chunk.similarity_score,
            )
        )
    return citations


async def answer_policy_question(
    question: str,
    category: str | None = None,
    top_k: int | None = None,
    relevance_threshold: float | None = None,
    session: AsyncSession | None = None,
    embedding_service: EmbeddingService | None = None,
    llm: BaseChatModel | None = None,
) -> RAGResponse:
    """Run the full RAG pipeline for an employee HR or IT policy question."""
    if not question or not question.strip():
        return RAGResponse(
            answer="Please provide a valid HR or IT policy question.",
            has_sufficient_context=False,
        )

    async def _run_with_session(active_session: AsyncSession) -> RAGResponse:
        chunks = await retrieve_relevant_chunks(
            session=active_session,
            query=question,
            top_k=top_k,
            relevance_threshold=relevance_threshold,
            category=category,
            embedding_service=embedding_service,
        )

        if not chunks:
            return RAGResponse(
                answer=(
                    "The available policy documents do not contain sufficient "
                    "information to answer your question."
                ),
                sources=[],
                retrieved_chunks=[],
                relevance_scores=[],
                has_sufficient_context=False,
            )

        answer = generate_policy_answer(question=question, chunks=chunks, llm=llm)
        return RAGResponse(
            answer=answer,
            sources=format_citations(chunks),
            retrieved_chunks=[asdict(c) for c in chunks],
            relevance_scores=[c.similarity_score for c in chunks],
            has_sufficient_context=True,
        )

    if session is not None:
        return await _run_with_session(session)

    async with AsyncSessionLocal() as new_session:
        return await _run_with_session(new_session)
