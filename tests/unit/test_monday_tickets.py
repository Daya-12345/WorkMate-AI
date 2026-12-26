"""Unit tests for Stage 10 Monday.com GraphQL integration, confirmation, and ownership."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import httpx
import pytest

from backend.agent.graph import build_agent_graph
from backend.agent.service import process_message
from backend.integrations.monday_client import (
    MondayClient,
    MondayConfigError,
    MondayError,
    MondayTicket,
    MondayValidationError,
    validate_ticket_fields,
)
from backend.main import create_app


def _board_metadata_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "data": {
                "boards": [
                    {
                        "id": "5033036330",
                        "name": "WorkMate AI – IT Support Tickets",
                        "columns": [
                            {"id": "name", "title": "Name", "type": "name", "settings_str": "{}"},
                            {"id": "project_status", "title": "Status", "type": "status", "settings_str": "{}"},
                            {"id": "priority", "title": "Priority", "type": "status", "settings_str": "{}"},
                            {"id": "text", "title": "Notes", "type": "text", "settings_str": "{}"},
                            {"id": "text_mma72nt8", "title": "Employee ID", "type": "text", "settings_str": "{}"},
                            {"id": "text_mma74s3b", "title": "Category", "type": "text", "settings_str": "{}"},
                            {"id": "text_mma7ayep", "title": "Request Ref", "type": "text", "settings_str": "{}"},
                        ],
                    }
                ]
            }
        },
    )


# --- 1, 2, 3. Board Discovery, Item Creation & Column Mapping ---


async def test_board_discovery_and_ticket_creation_mapping() -> None:
    """discover_board_metadata resolves column IDs and create_monday_ticket maps values."""
    captured_mutations: list[dict] = []

    async def fake_post(url: str, headers: dict, json: dict):
        q = json["query"]
        if "boards(ids:" in q:
            return _board_metadata_response()
        if "items_page_by_column_values" in q:
            return httpx.Response(200, json={"data": {"items_page_by_column_values": {"items": []}}})
        if "create_item" in q:
            captured_mutations.append(json["variables"])
            return httpx.Response(
                200,
                json={
                    "data": {
                        "create_item": {
                            "id": "99001122",
                            "name": "Laptop not starting",
                            "created_at": "2026-12-21T00:00:00Z",
                            "column_values": [
                                {"id": "project_status", "text": "Not Started"},
                                {"id": "priority", "text": "High"},
                                {"id": "text", "text": "Laptop fails to power on."},
                                {"id": "text_mma72nt8", "text": "E101"},
                                {"id": "text_mma74s3b", "text": "Hardware"},
                                {"id": "text_mma7ayep", "text": "wm-test-ref"},
                            ],
                        }
                    }
                },
            )
        return httpx.Response(200, json={"data": {"create_update": {"id": "1"}}})

    mock_http = MagicMock(spec=httpx.AsyncClient)
    mock_http.post = AsyncMock(side_effect=fake_post)

    client = MondayClient(api_token="test_token", board_id="5033036330", http_client=mock_http)
    ticket = await client.create_monday_ticket(
        title="Laptop not starting",
        description="Laptop fails to power on.",
        category="Hardware",
        priority="High",
        employee_id="E101",
        employee_name="Arun Kumar",
        request_ref="wm-test-ref",
    )

    assert ticket.ticket_id == "99001122"
    assert ticket.employee_id == "E101"
    assert ticket.category == "Hardware"
    assert ticket.priority == "High"
    assert "5033036330/pulses/99001122" in (ticket.url or "")

    col_vals = json.loads(captured_mutations[0]["colValues"])
    assert col_vals["project_status"] == {"label": "Not Started"}
    assert col_vals["priority"] == {"label": "High"}
    assert col_vals["text_mma72nt8"] == "E101"
    assert col_vals["text_mma74s3b"] == "Hardware"
    assert col_vals["text_mma7ayep"] == "wm-test-ref"


# --- 4, 5, 6, 7, 8, 9. Error, Timeout & Duplicate Prevention ---


async def test_monday_missing_invalid_board_graphql_rate_limit_and_timeout() -> None:
    """Missing token, 401, missing board, GraphQL errors, 429, and timeout are handled safely."""
    unconfigured = MondayClient(api_token="", board_id="")
    with pytest.raises(MondayConfigError):
        await unconfigured.discover_board_metadata()

    # 401 Invalid token (never leaks token)
    http_401 = MagicMock(spec=httpx.AsyncClient)
    http_401.post = AsyncMock(return_value=httpx.Response(401, text="Unauthorized"))
    with pytest.raises(MondayError, match="authentication"):
        await MondayClient("secret_tok_123", "5033036330", http_client=http_401).discover_board_metadata()

    # Invalid board ID
    http_no_board = MagicMock(spec=httpx.AsyncClient)
    http_no_board.post = AsyncMock(return_value=httpx.Response(200, json={"data": {"boards": []}}))
    with pytest.raises(MondayError, match="not found"):
        await MondayClient("tok", "999", http_client=http_no_board).discover_board_metadata()

    # GraphQL error
    http_gql = MagicMock(spec=httpx.AsyncClient)
    http_gql.post = AsyncMock(
        return_value=httpx.Response(200, json={"errors": [{"message": "Invalid column"}]})
    )
    with pytest.raises(MondayError, match="Invalid column"):
        await MondayClient("tok", "5033036330", http_client=http_gql).discover_board_metadata()

    # 429 Rate limit
    http_429 = MagicMock(spec=httpx.AsyncClient)
    http_429.post = AsyncMock(return_value=httpx.Response(429, text="Rate limit"))
    with pytest.raises(MondayError) as exc_429:
        await MondayClient("tok", "5033036330", http_client=http_429).discover_board_metadata()
    assert exc_429.value.status_code == 429

    # Network timeout -> NO blind retry!
    http_timeout = MagicMock(spec=httpx.AsyncClient)
    http_timeout.post = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))
    with pytest.raises(MondayError, match="timed out"):
        await MondayClient("tok", "5033036330", http_client=http_timeout).discover_board_metadata()
    assert http_timeout.post.await_count == 1


async def test_duplicate_prevention_returns_existing_ticket() -> None:
    """Matching Request Ref returns existing ticket without calling create_item."""
    async def fake_post(url: str, headers: dict, json: dict):
        q = json["query"]
        if "boards(ids:" in q:
            return _board_metadata_response()
        if "items_page_by_column_values" in q:
            return httpx.Response(
                200,
                json={
                    "data": {
                        "items_page_by_column_values": {
                            "items": [
                                {
                                    "id": "887766",
                                    "name": "Existing Laptop Ticket",
                                    "created_at": "2026-12-21T00:00:00Z",
                                    "column_values": [
                                        {"id": "text_mma72nt8", "text": "E101"},
                                        {"id": "text_mma7ayep", "text": "wm-dup-1"},
                                    ],
                                }
                            ]
                        }
                    }
                },
            )
        raise AssertionError("create_item must not be called on duplicate Request Ref")

    mock_http = MagicMock(spec=httpx.AsyncClient)
    mock_http.post = AsyncMock(side_effect=fake_post)
    client = MondayClient("tok", "5033036330", http_client=mock_http)

    ticket = await client.create_monday_ticket(
        title="Existing Laptop Ticket",
        description="Laptop fails to power on.",
        category="Hardware",
        priority="High",
        employee_id="E101",
        request_ref="wm-dup-1",
    )
    assert ticket.ticket_id == "887766"
    assert ticket.duplicate_prevented is True


# --- 11, 12. LangGraph Confirmation & Cancellation Workflow ---


async def test_langgraph_ticket_confirmation_and_cancellation() -> None:
    """Ticket is never created without explicit confirmation; Cancel discards pending ticket."""
    mock_mcp = MagicMock()
    mock_mcp.__aenter__ = AsyncMock(return_value=mock_mcp)
    mock_mcp.__aexit__ = AsyncMock(return_value=None)
    mock_mcp.invoke_tool = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "ticket_id": "554433",
                "title": "Laptop not starting",
                "category": "Hardware",
                "priority": "High",
                "status": "Not Started",
                "url": "https://monday.com/boards/5033036330/pulses/554433",
            },
        }
    )

    llm = MagicMock()
    llm.invoke.side_effect = [
        SimpleNamespace(content='{"category": "ticket_creation", "intent": "create_it_ticket"}'),
        SimpleNamespace(
            content='{"title": "Laptop not starting", "category": "Hardware", "priority": "High", "description": "Laptop fails to power on."}'
        ),
        SimpleNamespace(content='{"category": "ticket_creation", "intent": "create_it_ticket"}'),
        SimpleNamespace(
            content='{"title": "VPN broken", "category": "Network", "priority": "Medium", "description": "Cannot connect to VPN."}'
        ),
    ]

    graph = build_agent_graph(llm=llm, mcp_client_factory=lambda: mock_mcp)

    # Draft 1 -> does NOT call MCP create_ticket yet
    draft1 = await process_message(
        "My laptop is not starting. Please raise an IT ticket.",
        conversation_id="tkt-conv-1",
        employee_context={"employee_id": "E101"},
        graph=graph,
    )
    assert draft1.pending_ticket is not None
    assert draft1.created_ticket is None
    mock_mcp.invoke_tool.assert_not_awaited()

    # Confirm 1 -> invokes create_ticket
    conf1 = await process_message(
        "Confirm",
        conversation_id="tkt-conv-1",
        employee_context={"employee_id": "E101"},
        graph=graph,
    )
    assert conf1.pending_ticket is None
    assert conf1.created_ticket is not None
    assert conf1.created_ticket["ticket_id"] == "554433"
    mock_mcp.invoke_tool.assert_awaited_once()

    # Draft 2 -> Cancel discards without calling MCP
    await process_message(
        "Raise an IT ticket for VPN broken",
        conversation_id="tkt-conv-2",
        employee_context={"employee_id": "E101"},
        graph=graph,
    )
    cancel2 = await process_message(
        "Cancel",
        conversation_id="tkt-conv-2",
        employee_context={"employee_id": "E101"},
        graph=graph,
    )
    assert cancel2.pending_ticket is None
    assert "cancelled" in cancel2.answer.lower()
    assert mock_mcp.invoke_tool.await_count == 1


# --- 13, 14. Ownership Isolation & Field Validation ---


def test_validate_ticket_fields_rejects_invalid_inputs() -> None:
    """Invalid title, category, or priority raise MondayValidationError."""
    with pytest.raises(MondayValidationError):
        validate_ticket_fields("Hi", "Valid description", "Hardware", "High")
    with pytest.raises(MondayValidationError):
        validate_ticket_fields("Valid title", "Valid description", "InvalidCat", "High")
    with pytest.raises(MondayValidationError):
        validate_ticket_fields("Valid title", "Valid description", "Hardware", "Urgent")


async def test_ticket_ownership_isolation_client_and_api() -> None:
    """E101 cannot read E102's ticket via client or GET /api/v1/tickets/{id}."""
    http_other_owner = MagicMock(spec=httpx.AsyncClient)
    http_other_owner.post = AsyncMock(
        side_effect=[
            _board_metadata_response(),
            httpx.Response(
                200,
                json={
                    "data": {
                        "items": [
                            {
                                "id": "777888",
                                "name": "E102 Secret Ticket",
                                "created_at": "2026-12-21T00:00:00Z",
                                "board": {"id": "5033036330"},
                                "column_values": [{"id": "text_mma72nt8", "text": "E102"}],
                            }
                        ]
                    }
                },
            ),
        ]
    )
    client = MondayClient("tok", "5033036330", http_client=http_other_owner)
    assert await client.get_ticket_details("777888", employee_id="E101") is None

    # FastAPI endpoints require X-Demo-Session-Token and enforce ownership
    app = create_app()
    with TestClient(app) as api:
        assert api.get("/api/v1/tickets").status_code == 401
        assert api.get("/api/v1/tickets/777888").status_code == 401

        with patch(
            "backend.api.routes.tickets.MondayClient.get_my_tickets",
            AsyncMock(
                return_value=[
                    MondayTicket(
                        ticket_id="1001",
                        title="E101 Laptop",
                        category="Hardware",
                        priority="High",
                        status="Not Started",
                        employee_id="E101",
                        board_id="5033036330",
                    )
                ]
            ),
        ):
            res_list = api.get(
                "/api/v1/tickets",
                headers={"X-Demo-Session-Token": "demo-session-e101"},
            )
            assert res_list.status_code == 200
            assert res_list.json()["count"] == 1

        with patch(
            "backend.api.routes.tickets.MondayClient.get_ticket_details",
            AsyncMock(return_value=None),
        ):
            res_404 = api.get(
                "/api/v1/tickets/777888",
                headers={"X-Demo-Session-Token": "demo-session-e101"},
            )
            assert res_404.status_code == 404
