"""Pydantic schemas for Monday.com IT support ticket endpoints."""

from pydantic import BaseModel, Field


class TicketSchema(BaseModel):
    """Serialized Monday.com IT support ticket."""

    ticket_id: str
    title: str
    description: str = ""
    category: str = "Other"
    priority: str = "Medium"
    status: str = "Not Started"
    employee_id: str = ""
    board_id: str = ""
    url: str | None = None
    created_at: str = ""


class TicketListResponse(BaseModel):
    """List of tickets owned by the authenticated employee."""

    employee_id: str
    count: int
    tickets: list[TicketSchema] = Field(default_factory=list)
