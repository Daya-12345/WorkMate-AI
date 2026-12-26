"""PostgreSQL pgvector cosine similarity retriever for policy chunks."""

from dataclasses import dataclass
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.database.models import PolicyChunk, PolicyDocument
from backend.rag.embeddings import EmbeddingService, get_embedding_service

logger = logging.getLogger(__name__)


@dataclass
class RetrievedChunk:
    """Retrieved policy chunk with similarity score and source metadata."""

    chunk_id: int
    chunk_text: str
    similarity_score: float
    document_name: str
    category: str
    section: str
    page_number: int
    source_file: str


async def retrieve_relevant_chunks(
    session: AsyncSession,
    query: str,
    top_k: int | None = None,
    relevance_threshold: float | None = None,
    category: str | None = None,
    embedding_service: EmbeddingService | None = None,
) -> list[RetrievedChunk]:
    """Retrieve top-k semantically similar policy chunks above the relevance threshold."""
    settings = get_settings()
    k = top_k if top_k is not None else settings.RAG_TOP_K
    threshold = (
        relevance_threshold
        if relevance_threshold is not None
        else settings.RAG_RELEVANCE_THRESHOLD
    )
    embedder = embedding_service or get_embedding_service()

    query_embedding = embedder.embed_query(query)
    distance_expr = PolicyChunk.embedding.cosine_distance(query_embedding).label(
        "distance"
    )

    stmt = (
        select(PolicyChunk, PolicyDocument, distance_expr)
        .join(PolicyDocument, PolicyChunk.document_id == PolicyDocument.id)
        .where(PolicyChunk.embedding.is_not(None))
    )

    if category:
        stmt = stmt.where(PolicyDocument.category.ilike(category.strip()))

    stmt = stmt.order_by(distance_expr).limit(k)

    rows = (await session.execute(stmt)).all()
    results: list[RetrievedChunk] = []

    for chunk, doc, distance in rows:
        similarity = round(max(0.0, min(1.0, 1.0 - float(distance))), 4)
        if similarity < threshold:
            continue
        meta = chunk.chunk_metadata or {}
        results.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                chunk_text=chunk.chunk_text,
                similarity_score=similarity,
                document_name=meta.get("document_name", doc.document_name),
                category=meta.get("category", doc.category),
                section=meta.get("section", "General"),
                page_number=int(meta.get("page_number", 1)),
                source_file=meta.get("source_file", doc.file_path),
            )
        )

    return results
