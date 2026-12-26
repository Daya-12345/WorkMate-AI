"""Authenticated FastAPI routes for Monday.com IT support ticket retrieval."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from backend.api.dependencies import get_demo_employee_context
from backend.api.schemas.ticket import TicketListResponse, TicketSchema
from backend.integrations.monday_client import (
    MondayClient,
    MondayError,
    MondayValidationError,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/tickets", tags=["Tickets"])


def _require_employee_context(
    employee_context: dict[str, str] | None = Depends(get_demo_employee_context),
) -> dict[str, str]:
    """Require a valid X-Demo-Session-Token for all ticket endpoints."""
    if employee_context is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: provide a valid X-Demo-Session-Token header.",
        )
    return employee_context


@router.get("", response_model=TicketListResponse)
async def list_my_tickets(
    limit: int = 25,
    employee_context: dict[str, str] = Depends(_require_employee_context),
) -> TicketListResponse:
    """Retrieve Monday.com IT support tickets owned by the authenticated employee."""
    emp_id = employee_context["employee_id"]
    try:
        tickets = await MondayClient().get_my_tickets(employee_id=emp_id, limit=limit)
        return TicketListResponse(
            employee_id=emp_id,
            count=len(tickets),
            tickets=[TicketSchema(**t.model_dump()) for t in tickets],
        )
    except MondayValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except MondayError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected error in list_my_tickets: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve tickets right now.",
        ) from exc


@router.get("/{ticket_id}", response_model=TicketSchema)
async def get_ticket_by_id(
    ticket_id: str,
    employee_context: dict[str, str] = Depends(_require_employee_context),
) -> TicketSchema:
    """Retrieve a single Monday.com ticket owned by the authenticated employee."""
    emp_id = employee_context["employee_id"]
    try:
        ticket = await MondayClient().get_ticket_details(
            ticket_id=ticket_id, employee_id=emp_id
        )
        if ticket is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found or access denied.",
            )
        return TicketSchema(**ticket.model_dump())
    except HTTPException:
        raise
    except MondayValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except MondayError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected error in get_ticket_by_id: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve ticket details right now.",
        ) from exc
