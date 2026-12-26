"""Optional manual smoke test creating ONE real ticket on Monday.com.

Explicitly opt in by running:
    ENABLE_REAL_MONDAY_SMOKE=1 pytest -m live_monday -v
"""

import os
import uuid

import pytest

from backend.integrations.monday_client import MondayClient

pytestmark = [pytest.mark.integration, pytest.mark.live_monday]


async def test_manual_real_monday_ticket_smoke() -> None:
    """Create and retrieve one real test ticket on Monday.com when explicitly enabled."""
    if os.getenv("ENABLE_REAL_MONDAY_SMOKE") != "1":
        pytest.skip("Set ENABLE_REAL_MONDAY_SMOKE=1 to run the real Monday.com smoke test.")

    client = MondayClient()
    ref = f"smoke-{uuid.uuid4().hex[:8]}"
    created = await client.create_monday_ticket(
        title="WorkMate AI Smoke Test Ticket",
        description="Automated manual smoke test verifying Monday.com GraphQL integration.",
        category="Software",
        priority="Low",
        employee_id="E101",
        employee_name="Arun Kumar",
        request_ref=ref,
    )
    assert created.ticket_id
    fetched = await client.get_ticket_details(created.ticket_id, employee_id="E101")
    assert fetched is not None
    assert fetched.ticket_id == created.ticket_id
