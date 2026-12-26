"""Standalone FastMCP server exposing read-only employee PostgreSQL tools."""

import logging
from typing import Any

from fastmcp import Context, FastMCP
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.config import get_settings
from backend.database.connection import AsyncSessionLocal
from backend.database.models import Employee, LeaveBalance, LeaveHistory
from backend.integrations.monday_client import (
    MondayClient,
    MondayError,
    MondayValidationError,
)
from backend.mcp_server.context import resolve_employee_id

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

SUPPORTED_LEAVE_TYPES: dict[str, str] = {
    "casual leave": "casual_leave",
    "casual": "casual_leave",
    "sick leave": "sick_leave",
    "sick": "sick_leave",
    "earned leave": "earned_leave",
    "earned": "earned_leave",
}

CANONICAL_LEAVE_LABELS: dict[str, str] = {
    "casual_leave": "Casual Leave",
    "sick_leave": "Sick Leave",
    "earned_leave": "Earned Leave",
}

ALLOWED_LEAVE_STATUSES: set[str] = {"Approved", "Pending", "Rejected"}

mcp = FastMCP(
    name="WorkMate-Employee-MCP",
    instructions=(
        "Read-only employee HR data server. All tools are strictly scoped to the "
        "authenticated/demo session's employee_id."
    ),
)


@mcp.tool()
async def get_employee_details(ctx: Context) -> dict[str, Any]:
    """Retrieve the current employee's profile details."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    try:
        async with AsyncSessionLocal() as session:
            emp = await session.scalar(
                select(Employee).where(Employee.employee_id == employee_id)
            )
            if emp is None:
                return {"ok": False, "error": "Employee record not found."}
            return {
                "ok": True,
                "data": {
                    "employee_id": emp.employee_id,
                    "full_name": emp.full_name,
                    "department": emp.department,
                    "designation": emp.designation,
                    "joining_date": emp.joining_date.isoformat(),
                },
            }
    except SQLAlchemyError as exc:
        logger.error("Database error in get_employee_details: %s", type(exc).__name__)
        return {"ok": False, "error": "Unable to retrieve employee details right now."}


@mcp.tool()
async def get_leave_balance(ctx: Context) -> dict[str, Any]:
    """Retrieve all leave balances for the current employee."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    try:
        async with AsyncSessionLocal() as session:
            balance = await session.scalar(
                select(LeaveBalance).where(LeaveBalance.employee_id == employee_id)
            )
            if balance is None:
                return {"ok": False, "error": "Leave balance record not found."}
            return {
                "ok": True,
                "data": {
                    "employee_id": balance.employee_id,
                    "casual_leave": balance.casual_leave,
                    "sick_leave": balance.sick_leave,
                    "earned_leave": balance.earned_leave,
                    "updated_at": balance.updated_at.isoformat(),
                },
            }
    except SQLAlchemyError as exc:
        logger.error("Database error in get_leave_balance: %s", type(exc).__name__)
        return {"ok": False, "error": "Unable to retrieve leave balance right now."}


@mcp.tool()
async def get_leave_balance_by_type(leave_type: str, ctx: Context) -> dict[str, Any]:
    """Retrieve a specific leave balance (Casual Leave, Sick Leave, or Earned Leave)."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    normalized = (leave_type or "").strip().lower()
    column_name = SUPPORTED_LEAVE_TYPES.get(normalized)
    if column_name is None:
        return {
            "ok": False,
            "error": (
                "Invalid leave_type. Supported types are: "
                "Casual Leave, Sick Leave, Earned Leave."
            ),
        }

    try:
        async with AsyncSessionLocal() as session:
            balance = await session.scalar(
                select(LeaveBalance).where(LeaveBalance.employee_id == employee_id)
            )
            if balance is None:
                return {"ok": False, "error": "Leave balance record not found."}
            return {
                "ok": True,
                "data": {
                    "employee_id": balance.employee_id,
                    "leave_type": CANONICAL_LEAVE_LABELS[column_name],
                    "remaining_days": getattr(balance, column_name),
                    "updated_at": balance.updated_at.isoformat(),
                },
            }
    except SQLAlchemyError as exc:
        logger.error(
            "Database error in get_leave_balance_by_type: %s", type(exc).__name__
        )
        return {"ok": False, "error": "Unable to retrieve leave balance right now."}


@mcp.tool()
async def get_leave_history(
    ctx: Context,
    leave_type: str | None = None,
    status: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Retrieve leave history for the current employee with optional filters."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    safe_limit = max(1, min(int(limit), 50))

    canonical_type: str | None = None
    if leave_type is not None and leave_type.strip():
        col = SUPPORTED_LEAVE_TYPES.get(leave_type.strip().lower())
        if col is None:
            return {
                "ok": False,
                "error": (
                    "Invalid leave_type filter. Supported types are: "
                    "Casual Leave, Sick Leave, Earned Leave."
                ),
            }
        canonical_type = CANONICAL_LEAVE_LABELS[col]

    canonical_status: str | None = None
    if status is not None and status.strip():
        matched = next(
            (s for s in ALLOWED_LEAVE_STATUSES if s.lower() == status.strip().lower()),
            None,
        )
        if matched is None:
            return {
                "ok": False,
                "error": "Invalid status filter. Supported values: Approved, Pending, Rejected.",
            }
        canonical_status = matched

    try:
        async with AsyncSessionLocal() as session:
            stmt = select(LeaveHistory).where(LeaveHistory.employee_id == employee_id)
            if canonical_type is not None:
                stmt = stmt.where(LeaveHistory.leave_type == canonical_type)
            if canonical_status is not None:
                stmt = stmt.where(LeaveHistory.status == canonical_status)
            stmt = stmt.order_by(LeaveHistory.start_date.desc()).limit(safe_limit)

            rows = (await session.scalars(stmt)).all()
            records = [
                {
                    "leave_type": row.leave_type,
                    "start_date": row.start_date.isoformat(),
                    "end_date": row.end_date.isoformat(),
                    "number_of_days": row.number_of_days,
                    "status": row.status,
                    "applied_at": row.created_at.isoformat(),
                }
                for row in rows
            ]
            return {
                "ok": True,
                "data": {
                    "employee_id": employee_id,
                    "count": len(records),
                    "records": records,
                },
            }
    except SQLAlchemyError as exc:
        logger.error("Database error in get_leave_history: %s", type(exc).__name__)
        return {"ok": False, "error": "Unable to retrieve leave history right now."}


@mcp.tool()
async def create_ticket(
    title: str,
    description: str,
    category: str,
    priority: str,
    ctx: Context,
    request_ref: str | None = None,
) -> dict[str, Any]:
    """Create an IT support ticket on Monday.com scoped to the current employee."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    employee_name: str | None = None
    try:
        async with AsyncSessionLocal() as session:
            emp = await session.scalar(
                select(Employee).where(Employee.employee_id == employee_id)
            )
            if emp is not None:
                employee_name = emp.full_name
    except SQLAlchemyError:
        employee_name = None

    try:
        ticket = await MondayClient().create_monday_ticket(
            title=title,
            description=description,
            category=category,
            priority=priority,
            employee_id=employee_id,
            employee_name=employee_name,
            request_ref=request_ref,
        )
        return {"ok": True, "data": ticket.model_dump()}
    except MondayValidationError as exc:
        return {"ok": False, "error": str(exc)}
    except MondayError as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def get_my_tickets(ctx: Context, limit: int = 25) -> dict[str, Any]:
    """Retrieve Monday.com IT support tickets owned by the current employee."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    try:
        tickets = await MondayClient().get_my_tickets(
            employee_id=employee_id, limit=limit
        )
        return {
            "ok": True,
            "data": {
                "employee_id": employee_id,
                "count": len(tickets),
                "tickets": [t.model_dump() for t in tickets],
            },
        }
    except (MondayValidationError, MondayError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
async def get_ticket_details(ticket_id: str, ctx: Context) -> dict[str, Any]:
    """Retrieve details of a specific Monday.com ticket owned by the current employee."""
    try:
        employee_id = resolve_employee_id(ctx)
    except PermissionError as exc:
        return {"ok": False, "error": str(exc)}

    try:
        ticket = await MondayClient().get_ticket_details(
            ticket_id=ticket_id, employee_id=employee_id
        )
        if ticket is None:
            return {"ok": False, "error": "Ticket not found or access denied."}
        return {"ok": True, "data": ticket.model_dump()}
    except (MondayValidationError, MondayError) as exc:
        return {"ok": False, "error": str(exc)}


def main() -> None:
    """Run the FastMCP server independently."""
    settings = get_settings()
    transport = settings.MCP_TRANSPORT.lower()
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(
            transport=transport,
            host=settings.MCP_SERVER_HOST,
            port=settings.MCP_SERVER_PORT,
        )


if __name__ == "__main__":
    main()
