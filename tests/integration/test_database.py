"""Integration tests requiring a running PostgreSQL + pgvector database."""

from collections.abc import AsyncGenerator
from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.core.config import get_settings
from backend.database.models import (
    Employee,
    LeaveBalance,
    LeaveHistory,
    PolicyChunk,
    PolicyDocument,
)
from backend.database.seed import seed_database

pytestmark = pytest.mark.integration


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated async session bound to the current test event loop."""
    settings = get_settings()
    test_engine = create_async_engine(settings.async_database_url, echo=False)
    session_factory = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session
    await test_engine.dispose()


async def test_database_connectivity(db_session: AsyncSession) -> None:
    """PostgreSQL responds to SELECT 1."""
    result = await db_session.execute(text("SELECT 1;"))
    assert result.scalar() == 1


async def test_vector_column_availability(db_session: AsyncSession) -> None:
    """pgvector extension is active and PolicyChunk accepts vector embeddings."""
    ext = await db_session.scalar(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
    )
    assert ext == "vector"

    doc = PolicyDocument(
        document_name="__test_policy_doc__.md",
        category="IT",
        file_path="data/policies/__test_policy_doc__.md",
    )
    db_session.add(doc)
    await db_session.flush()

    settings = get_settings()
    chunk = PolicyChunk(
        document_id=doc.id,
        chunk_text="Test policy chunk for vector verification.",
        embedding=[0.01] * settings.EMBEDDING_DIMENSION,
        chunk_metadata={"source": "__test_policy_doc__.md", "page": 1},
    )
    db_session.add(chunk)
    await db_session.flush()
    assert chunk.id is not None

    await db_session.rollback()


async def test_employee_insertion_and_duplicate_prevention(
    db_session: AsyncSession,
) -> None:
    """Inserting an employee succeeds, and duplicate employee_id raises IntegrityError."""
    emp = Employee(
        employee_id="E999",
        full_name="Test User",
        email="test.user@example.com",
        department="QA",
        designation="Test Engineer",
        joining_date=date(2025, 1, 10),
    )
    db_session.add(emp)
    await db_session.flush()
    assert emp.id is not None

    dup = Employee(
        employee_id="E999",
        full_name="Duplicate User",
        email="dup.user@example.com",
        department="QA",
        designation="Test Engineer",
        joining_date=date(2025, 1, 11),
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        await db_session.flush()

    await db_session.rollback()


async def test_seeded_employee_lookup(db_session: AsyncSession) -> None:
    """Seeded employee E101 can be looked up by employee_id."""
    emp = await db_session.scalar(
        select(Employee).where(Employee.employee_id == "E101")
    )
    assert emp is not None
    assert emp.full_name == "Arun Kumar"
    assert emp.department == "IT"
    assert emp.email.endswith("@example.com")


async def test_seeded_leave_balance_lookup(db_session: AsyncSession) -> None:
    """Seeded leave balance for E101 matches expected values."""
    balance = await db_session.scalar(
        select(LeaveBalance).where(LeaveBalance.employee_id == "E101")
    )
    assert balance is not None
    assert balance.casual_leave == 8
    assert balance.sick_leave == 5
    assert balance.earned_leave == 12


async def test_seeded_leave_history_retrieval(db_session: AsyncSession) -> None:
    """Seeded leave history contains Approved, Pending, and Rejected statuses."""
    rows = (await db_session.scalars(select(LeaveHistory))).all()
    statuses = {row.status for row in rows}
    assert {"Approved", "Pending", "Rejected"}.issubset(statuses)


async def test_seed_is_idempotent(db_session: AsyncSession) -> None:
    """Running seed_database again adds zero duplicate employees or history rows."""
    employees_added, history_added = await seed_database(db_session)
    assert employees_added == 0
    assert history_added == 0
