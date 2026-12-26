"""Idempotent policy document loader, chunker, and pgvector ingestion pipeline."""

import asyncio
from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path
import re
import sys
from typing import Any

from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.database.connection import AsyncSessionLocal, close_db
from backend.database.models import PolicyChunk, PolicyDocument
from backend.rag.embeddings import EmbeddingService, get_embedding_service

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

SECTION_PATTERN = re.compile(r"^(?:\d+\.\s+.+|Section\s+\d+(?:\.\d+)*[:\s].*)", re.IGNORECASE)
CATEGORY_PATTERN = re.compile(r"^Category:\s*(HR|IT)\b", re.IGNORECASE | re.MULTILINE)


@dataclass
class LoadedPage:
    """Extracted text for a single page (or whole TXT document)."""

    text: str
    page_number: int


@dataclass
class DocumentChunkData:
    """Chunk text paired with required source metadata."""

    text: str
    metadata: dict[str, Any]


@dataclass
class IngestionSummary:
    """Summary of an ingestion run."""

    documents_processed: int = 0
    documents_skipped: int = 0
    documents_updated: int = 0
    chunks_created: int = 0


def compute_file_hash(file_path: Path) -> str:
    """Compute SHA-256 hex digest for change detection."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            hasher.update(block)
    return hasher.hexdigest()


def infer_category(text: str, file_path: Path) -> str:
    """Infer HR or IT category from document header or filename."""
    match = CATEGORY_PATTERN.search(text)
    if match:
        return match.group(1).upper()
    name_lower = file_path.name.lower()
    if any(k in name_lower for k in ("it_", "security", "laptop", "equipment")):
        return "IT"
    return "HR"


def load_document_pages(file_path: Path) -> list[LoadedPage]:
    """Load text pages from a .txt or .pdf file."""
    suffix = file_path.suffix.lower()
    if suffix == ".txt":
        content = file_path.read_text(encoding="utf-8").strip()
        if not content:
            return []
        return [LoadedPage(text=content, page_number=1)]

    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        pages: list[LoadedPage] = []
        for idx, page in enumerate(reader.pages, start=1):
            extracted = (page.extract_text() or "").strip()
            if extracted:
                pages.append(LoadedPage(text=extracted, page_number=idx))
        return pages

    raise ValueError(f"Unsupported policy file format: {file_path.suffix}")


def _split_long_paragraph(paragraph: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split an oversized paragraph on sentence boundaries without breaking sentences."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        if not sentence:
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)
                overlap_text = current[-chunk_overlap:].strip() if chunk_overlap > 0 else ""
                current = f"{overlap_text} {sentence}".strip() if overlap_text else sentence
            else:
                chunks.append(sentence)
                current = ""
    if current:
        chunks.append(current)
    return chunks


def chunk_document_pages(
    pages: list[LoadedPage],
    document_name: str,
    category: str,
    source_file: str,
    file_hash: str,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> list[DocumentChunkData]:
    """Split document pages into sentence-aware chunks with full source metadata."""
    chunks: list[DocumentChunkData] = []
    current_section = "General"

    for page in pages:
        lines = [line.strip() for line in page.text.splitlines() if line.strip()]
        buffer = ""

        for line in lines:
            if SECTION_PATTERN.match(line):
                if buffer:
                    for piece in _split_long_paragraph(buffer, chunk_size, chunk_overlap):
                        chunks.append(
                            DocumentChunkData(
                                text=piece,
                                metadata={
                                    "document_name": document_name,
                                    "category": category,
                                    "section": current_section,
                                    "page_number": page.page_number,
                                    "source_file": source_file,
                                    "file_hash": file_hash,
                                },
                            )
                        )
                    buffer = ""
                # Keep short header as section label; include line in buffer so content isn't lost.
                current_section = line.split(":", 1)[0].strip() if line.lower().startswith("section") else line
                buffer = line
                continue

            candidate = f"{buffer}\n{line}".strip() if buffer else line
            if len(candidate) <= chunk_size:
                buffer = candidate
            else:
                if buffer:
                    for piece in _split_long_paragraph(buffer, chunk_size, chunk_overlap):
                        chunks.append(
                            DocumentChunkData(
                                text=piece,
                                metadata={
                                    "document_name": document_name,
                                    "category": category,
                                    "section": current_section,
                                    "page_number": page.page_number,
                                    "source_file": source_file,
                                    "file_hash": file_hash,
                                },
                            )
                        )
                buffer = line

        if buffer:
            for piece in _split_long_paragraph(buffer, chunk_size, chunk_overlap):
                chunks.append(
                    DocumentChunkData(
                        text=piece,
                        metadata={
                            "document_name": document_name,
                            "category": category,
                            "section": current_section,
                            "page_number": page.page_number,
                            "source_file": source_file,
                            "file_hash": file_hash,
                        },
                    )
                )

    return chunks


async def ingest_file(
    session: AsyncSession,
    file_path: Path,
    embedding_service: EmbeddingService,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> tuple[str, int]:
    """Ingest or update a single policy document idempotently.

    Returns:
        Tuple of status ("skipped", "inserted", "updated", "empty") and chunks created.
    """
    settings = get_settings()
    c_size = chunk_size or settings.RAG_CHUNK_SIZE
    c_overlap = chunk_overlap if chunk_overlap is not None else settings.RAG_CHUNK_OVERLAP

    pages = load_document_pages(file_path)
    if not pages:
        logger.warning("Skipping empty policy document: %s", file_path.name)
        return "empty", 0

    full_text = "\n".join(p.text for p in pages)
    document_name = file_path.name
    category = infer_category(full_text, file_path)
    file_hash = compute_file_hash(file_path)
    source_file = str(file_path.as_posix())

    existing_doc = await session.scalar(
        select(PolicyDocument).where(PolicyDocument.document_name == document_name)
    )

    if existing_doc is not None:
        existing_chunk = await session.scalar(
            select(PolicyChunk)
            .where(PolicyChunk.document_id == existing_doc.id)
            .limit(1)
        )
        existing_hash = (
            existing_chunk.chunk_metadata.get("file_hash")
            if existing_chunk is not None
            else None
        )
        if existing_hash == file_hash:
            logger.info("Unchanged document skipped: %s", document_name)
            return "skipped", 0

        # Modified document: replace outdated chunks.
        await session.execute(
            delete(PolicyChunk).where(PolicyChunk.document_id == existing_doc.id)
        )
        existing_doc.category = category
        existing_doc.file_path = source_file
        doc_record = existing_doc
        status = "updated"
    else:
        doc_record = PolicyDocument(
            document_name=document_name,
            category=category,
            file_path=source_file,
        )
        session.add(doc_record)
        await session.flush()
        status = "inserted"

    chunk_items = chunk_document_pages(
        pages=pages,
        document_name=document_name,
        category=category,
        source_file=source_file,
        file_hash=file_hash,
        chunk_size=c_size,
        chunk_overlap=c_overlap,
    )
    if not chunk_items:
        return "empty", 0

    embeddings = embedding_service.embed_documents([c.text for c in chunk_items])
    for item, emb in zip(chunk_items, embeddings, strict=True):
        session.add(
            PolicyChunk(
                document_id=doc_record.id,
                chunk_text=item.text,
                embedding=emb,
                chunk_metadata=item.metadata,
            )
        )

    await session.flush()
    logger.info(
        "%s '%s' (%s): %d chunk(s).",
        status.capitalize(),
        document_name,
        category,
        len(chunk_items),
    )
    return status, len(chunk_items)


async def ingest_directory(
    session: AsyncSession,
    policies_dir: Path | None = None,
    embedding_service: EmbeddingService | None = None,
) -> IngestionSummary:
    """Ingest all .txt and .pdf policy files in the configured directory."""
    settings = get_settings()
    target_dir = policies_dir or Path(settings.POLICIES_DIR)
    embedder = embedding_service or get_embedding_service()
    summary = IngestionSummary()

    if not target_dir.exists():
        raise FileNotFoundError(f"Policies directory not found: {target_dir}")

    files = sorted(
        p for p in target_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".txt", ".pdf"}
    )

    for file_path in files:
        status, chunk_count = await ingest_file(session, file_path, embedder)
        if status == "skipped":
            summary.documents_skipped += 1
        elif status in {"inserted", "updated"}:
            summary.documents_processed += 1
            if status == "updated":
                summary.documents_updated += 1
            summary.chunks_created += chunk_count

    await session.commit()
    return summary


async def run_ingestion() -> None:
    """Run policy ingestion against the configured PostgreSQL database."""
    try:
        async with AsyncSessionLocal() as session:
            summary = await ingest_directory(session)
            logger.info(
                "Ingestion complete -> processed: %d (updated: %d), skipped: %d, chunks created: %d",
                summary.documents_processed,
                summary.documents_updated,
                summary.documents_skipped,
                summary.chunks_created,
            )
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint for policy document ingestion."""
    try:
        asyncio.run(run_ingestion())
    except Exception as exc:
        logger.error("Policy ingestion failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
