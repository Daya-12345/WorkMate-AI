"""Isolated unit tests for database configuration and ORM model definitions."""

from pgvector.sqlalchemy import Vector
from pydantic import ValidationError
import pytest
from sqlalchemy import JSON

from backend.core.config import Settings
from backend.database.models import (
    Base,
    Employee,
    LeaveBalance,
    LeaveHistory,
    PolicyChunk,
    PolicyDocument,
)


def test_settings_async_database_url_conversion() -> None:
    """Sync PostgreSQL URLs are normalized to asyncpg."""
    s1 = Settings(DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db")
    assert s1.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/db"

    s2 = Settings(DATABASE_URL="postgresql://user:pass@localhost:5432/db")
    assert s2.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/db"


def test_settings_embedding_dimension_validation() -> None:
    """Mismatched embedding model and dimension must fail validation."""
    valid = Settings(
        EMBEDDING_MODEL="sentence-transformers/all-MiniLM-L6-v2",
        EMBEDDING_DIMENSION=384,
    )
    assert valid.EMBEDDING_DIMENSION == 384
    assert valid.GROQ_MODEL == "openai/gpt-oss-120b"

    with pytest.raises(ValidationError):
        Settings(
            EMBEDDING_MODEL="sentence-transformers/all-MiniLM-L6-v2",
            EMBEDDING_DIMENSION=768,
        )


def test_expected_tables_registered_in_metadata() -> None:
    """All five required tables are registered in SQLAlchemy Base metadata."""
    expected = {
        "employees",
        "leave_balances",
        "leave_history",
        "policy_documents",
        "policy_chunks",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_employee_and_leave_foreign_keys() -> None:
    """LeaveBalance and LeaveHistory reference employees.employee_id."""
    lb_fks = list(LeaveBalance.__table__.c.employee_id.foreign_keys)
    lh_fks = list(LeaveHistory.__table__.c.employee_id.foreign_keys)
    assert len(lb_fks) == 1
    assert lb_fks[0].column.table.name == Employee.__tablename__
    assert lb_fks[0].column.name == "employee_id"

    assert len(lh_fks) == 1
    assert lh_fks[0].column.table.name == Employee.__tablename__
    assert lh_fks[0].column.name == "employee_id"


def test_policy_chunk_vector_and_metadata_columns() -> None:
    """PolicyChunk uses pgvector Vector type and JSON metadata column."""
    embedding_col = PolicyChunk.__table__.c.embedding
    assert isinstance(embedding_col.type, Vector)
    assert embedding_col.type.dim == 384

    metadata_col = PolicyChunk.__table__.c.metadata
    assert isinstance(metadata_col.type, JSON)

    doc_fks = list(PolicyChunk.__table__.c.document_id.foreign_keys)
    assert len(doc_fks) == 1
    assert doc_fks[0].column.table.name == PolicyDocument.__tablename__
