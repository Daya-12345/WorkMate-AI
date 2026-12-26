"""Isolated unit tests for RAG document processing, embeddings, and Groq generation."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.rag.embeddings import EmbeddingService
from backend.rag.generator import (
    POLICY_SYSTEM_PROMPT,
    create_groq_llm,
    generate_policy_answer,
)
from backend.rag.ingestion import (
    LoadedPage,
    chunk_document_pages,
    infer_category,
    load_document_pages,
)
from backend.rag.pipeline import format_citations
from backend.rag.retriever import RetrievedChunk


# --- Document Processing ---


def test_load_txt_document(tmp_path: Path) -> None:
    """TXT files load as a single page with page_number=1."""
    file_path = tmp_path / "leave_policy.txt"
    file_path.write_text("Title: Leave Policy\n1. Scope\nEmployees get 12 CL.", encoding="utf-8")

    pages = load_document_pages(file_path)
    assert len(pages) == 1
    assert pages[0].page_number == 1
    assert "Employees get 12 CL." in pages[0].text


def test_load_empty_document(tmp_path: Path) -> None:
    """Empty TXT files return an empty page list."""
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   \n\t  ", encoding="utf-8")

    pages = load_document_pages(empty_file)
    assert pages == []


def test_load_pdf_document_preserves_page_numbers(tmp_path: Path) -> None:
    """PDF loading preserves 1-indexed page numbers and skips blank pages."""
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    fake_pages = [
        SimpleNamespace(extract_text=lambda: "Page one policy content."),
        SimpleNamespace(extract_text=lambda: "   "),
        SimpleNamespace(extract_text=lambda: "Page three policy content."),
    ]
    with patch("backend.rag.ingestion.PdfReader", return_value=SimpleNamespace(pages=fake_pages)):
        pages = load_document_pages(pdf_path)

    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert pages[1].page_number == 3


def test_chunk_splitting_and_metadata_preservation() -> None:
    """Chunking preserves document_name, category, section, page_number, and source_file."""
    pages = [
        LoadedPage(
            text=(
                "1. Purpose\n"
                "Section 1.1: Full-time employees receive 12 Casual Leave days per year. "
                "Unused days up to 3 may be carried forward.\n"
                "2. Approval\n"
                "Section 2.1: Managers must approve requests within 2 business days."
            ),
            page_number=2,
        )
    ]
    chunks = chunk_document_pages(
        pages=pages,
        document_name="leave_policy.txt",
        category="HR",
        source_file="data/policies/leave_policy.txt",
        file_hash="abc123",
        chunk_size=140,
        chunk_overlap=20,
    )

    assert len(chunks) >= 2
    for chunk in chunks:
        assert chunk.metadata["document_name"] == "leave_policy.txt"
        assert chunk.metadata["category"] == "HR"
        assert chunk.metadata["page_number"] == 2
        assert chunk.metadata["source_file"] == "data/policies/leave_policy.txt"
        assert chunk.metadata["file_hash"] == "abc123"
        assert chunk.metadata["section"] != ""


def test_infer_category_from_header_and_filename(tmp_path: Path) -> None:
    """Category inference detects HR and IT from content or filename."""
    assert infer_category("Category: IT\nSecurity rules", tmp_path / "doc.txt") == "IT"
    assert infer_category("No header", tmp_path / "it_security_policy.txt") == "IT"
    assert infer_category("No header", tmp_path / "leave_policy.txt") == "HR"


# --- Embeddings ---


def test_embedding_service_validates_384_dimensions_and_reuses_model() -> None:
    """EmbeddingService validates 384-dim vectors and reuses the loaded model."""
    fake_model = MagicMock()
    fake_model.encode.return_value = [[0.1] * 384]

    with patch("backend.rag.embeddings.SentenceTransformer", return_value=fake_model) as loader:
        svc = EmbeddingService(
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            expected_dimension=384,
        )
        v1 = svc.embed_query("What is the leave policy?")
        v2 = svc.embed_documents(["Chunk text"])

        assert len(v1) == 384
        assert len(v2) == 1 and len(v2[0]) == 384
        loader.assert_called_once_with("sentence-transformers/all-MiniLM-L6-v2")


def test_embedding_service_rejects_invalid_dimension() -> None:
    """Vectors not matching expected dimension (384) raise ValueError."""
    fake_model = MagicMock()
    fake_model.encode.return_value = [[0.1] * 768]

    svc = EmbeddingService(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        expected_dimension=384,
        model=fake_model,
    )
    with pytest.raises(ValueError, match="Invalid embedding dimension"):
        svc.embed_query("Test query")


def test_embedding_service_rejects_empty_query() -> None:
    """Empty query raises ValueError."""
    svc = EmbeddingService(model=MagicMock())
    with pytest.raises(ValueError, match="cannot be empty"):
        svc.embed_query("   ")


# --- Answer Generation (Mocked Groq) ---


def test_generate_policy_answer_with_mocked_groq() -> None:
    """Answer generator sends grounded context to Groq and returns its answer."""
    mock_llm = MagicMock()
    mock_llm.invoke.return_value = SimpleNamespace(
        content="Employees receive 12 Casual Leave days per year (leave_policy.txt, Section 2.1)."
    )

    chunks = [
        RetrievedChunk(
            chunk_id=1,
            chunk_text="Section 2.1: Full-time employees receive 12 days of Casual Leave per year.",
            similarity_score=0.88,
            document_name="leave_policy.txt",
            category="HR",
            section="Section 2.1",
            page_number=1,
            source_file="data/policies/leave_policy.txt",
        )
    ]

    answer = generate_policy_answer("How many casual leaves do I get?", chunks, llm=mock_llm)
    assert "12 Casual Leave" in answer
    assert "leave_policy.txt" in answer
    mock_llm.invoke.assert_called_once()
    messages = mock_llm.invoke.call_args[0][0]
    assert messages[0].content == POLICY_SYSTEM_PROMPT
    assert "leave_policy.txt" in messages[1].content


def test_generate_policy_answer_refuses_when_chunks_empty() -> None:
    """Empty retrieval results return a refusal without calling Groq."""
    mock_llm = MagicMock()
    answer = generate_policy_answer("What is the Mars relocation stipend?", [], llm=mock_llm)
    assert "do not contain sufficient information" in answer
    mock_llm.invoke.assert_not_called()


def test_generate_policy_answer_handles_groq_failure() -> None:
    """Groq API exceptions are wrapped in RuntimeError without leaking credentials."""
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = ConnectionError("Groq timeout")

    chunks = [
        RetrievedChunk(
            chunk_id=1,
            chunk_text="Policy text.",
            similarity_score=0.8,
            document_name="leave_policy.txt",
            category="HR",
            section="Section 1.1",
            page_number=1,
            source_file="data/policies/leave_policy.txt",
        )
    ]

    with pytest.raises(RuntimeError, match="Failed to generate answer from Groq LLM"):
        generate_policy_answer("Question?", chunks, llm=mock_llm)


def test_create_groq_llm_requires_api_key() -> None:
    """create_groq_llm raises ValueError when GROQ_API_KEY is blank."""
    with pytest.raises(ValueError, match="GROQ_API_KEY is not configured"):
        create_groq_llm(api_key="")


def test_format_citations_deduplicates_sources() -> None:
    """format_citations deduplicates identical (document_name, section, page_number)."""
    chunk = RetrievedChunk(
        chunk_id=1,
        chunk_text="Text",
        similarity_score=0.9,
        document_name="it_security_policy.txt",
        category="IT",
        section="Section 2.1",
        page_number=1,
        source_file="data/policies/it_security_policy.txt",
    )
    citations = format_citations([chunk, chunk])
    assert len(citations) == 1
    assert citations[0].document_name == "it_security_policy.txt"
    assert citations[0].section == "Section 2.1"
