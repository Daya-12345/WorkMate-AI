"""Integration tests for RAG ingestion and PostgreSQL pgvector retrieval."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.core.config import get_settings
from backend.database.models import PolicyChunk, PolicyDocument
from backend.rag.embeddings import get_embedding_service
from backend.rag.ingestion import ingest_directory
from backend.rag.retriever import retrieve_relevant_chunks

pytestmark = pytest.mark.integration


@pytest.fixture
async def rag_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide an async session bound to the current test loop."""
    settings = get_settings()
    test_engine = create_async_engine(settings.async_database_url, echo=False)
    factory = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with factory() as session:
        yield session
    await test_engine.dispose()


async def _cleanup_test_docs(session: AsyncSession, names: list[str]) -> None:
    """Remove temporary test policy documents after a test."""
    await session.execute(
        delete(PolicyDocument).where(PolicyDocument.document_name.in_(names))
    )
    await session.commit()


async def test_idempotent_ingestion_update_and_preservation(
    rag_session: AsyncSession, tmp_path: Path
) -> None:
    """Verify initial ingestion, duplicate prevention, update on change, and unrelated doc preservation."""
    doc_a = tmp_path / "__test_hr_policy__.txt"
    doc_b = tmp_path / "__test_it_policy__.txt"

    doc_a.write_text(
        "Title: Test HR Policy\nCategory: HR\n1. Leave\nSection 1.1: Employees get 10 test leave days.",
        encoding="utf-8",
    )
    doc_b.write_text(
        "Title: Test IT Policy\nCategory: IT\n1. VPN\nSection 1.1: Corporate VPN is required remotely.",
        encoding="utf-8",
    )

    test_names = [doc_a.name, doc_b.name]
    await _cleanup_test_docs(rag_session, test_names)

    try:
        embedder = get_embedding_service()

        # 1. Initial ingestion
        summary1 = await ingest_directory(rag_session, policies_dir=tmp_path, embedding_service=embedder)
        assert summary1.documents_processed == 2
        assert summary1.chunks_created >= 2

        # 2. Duplicate ingestion prevention
        summary2 = await ingest_directory(rag_session, policies_dir=tmp_path, embedding_service=embedder)
        assert summary2.documents_processed == 0
        assert summary2.documents_skipped == 2
        assert summary2.chunks_created == 0

        # Record doc_b's chunk IDs to verify it remains untouched when doc_a changes
        doc_b_row = await rag_session.scalar(
            select(PolicyDocument).where(PolicyDocument.document_name == doc_b.name)
        )
        assert doc_b_row is not None
        doc_b_chunk_ids_before = list(
            await rag_session.scalars(
                select(PolicyChunk.id).where(PolicyChunk.document_id == doc_b_row.id)
            )
        )

        # 3. Modify doc_a only
        doc_a.write_text(
            "Title: Test HR Policy\nCategory: HR\n1. Leave\nSection 1.1: Employees get 15 updated leave days.",
            encoding="utf-8",
        )
        summary3 = await ingest_directory(rag_session, policies_dir=tmp_path, embedding_service=embedder)
        assert summary3.documents_processed == 1
        assert summary3.documents_updated == 1
        assert summary3.documents_skipped == 1

        # 4. Verify doc_b remained untouched
        doc_b_chunk_ids_after = list(
            await rag_session.scalars(
                select(PolicyChunk.id).where(PolicyChunk.document_id == doc_b_row.id)
            )
        )
        assert doc_b_chunk_ids_before == doc_b_chunk_ids_after

        # 5. Semantic retrieval & category filtering
        hr_results = await retrieve_relevant_chunks(
            rag_session,
            query="How many updated leave days do employees get?",
            top_k=2,
            relevance_threshold=0.2,
            category="HR",
            embedding_service=embedder,
        )
        assert len(hr_results) >= 1
        assert all(r.category == "HR" for r in hr_results)
        assert any("15 updated leave days" in r.chunk_text for r in hr_results)

        # 6. Top-k configuration
        top1 = await retrieve_relevant_chunks(
            rag_session,
            query="Corporate VPN remote access",
            top_k=1,
            relevance_threshold=0.1,
            category="IT",
            embedding_service=embedder,
        )
        assert len(top1) == 1
        assert top1[0].category == "IT"

        # 7. High relevance threshold yields empty results
        empty_results = await retrieve_relevant_chunks(
            rag_session,
            query="Quantum teleportation policy on Mars",
            top_k=3,
            relevance_threshold=0.99,
            embedding_service=embedder,
        )
        assert empty_results == []
    finally:
        await _cleanup_test_docs(rag_session, test_names)
