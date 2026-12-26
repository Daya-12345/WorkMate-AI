"""Monday.com GraphQL API client for IT support ticket creation and retrieval."""

from datetime import datetime, timezone
import json
import logging
from typing import Any
import uuid

import httpx
from pydantic import BaseModel, Field

from backend.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_TICKET_CATEGORIES: frozenset[str] = frozenset(
    {"Hardware", "Software", "Network", "Access", "Security", "Other"}
)
ALLOWED_TICKET_PRIORITIES: frozenset[str] = frozenset({"Low", "Medium", "High"})


class MondayError(RuntimeError):
    """Base error for Monday.com integration failures."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


class MondayConfigError(MondayError):
    """Raised when MONDAY_API_TOKEN or MONDAY_BOARD_ID is missing."""


class MondayValidationError(ValueError):
    """Raised when ticket input fields fail validation."""


class MondayColumnMapping(BaseModel):
    """Discovered or configured Monday.com board column IDs."""

    board_id: str
    board_name: str = "WorkMate AI – IT Support Tickets"
    status_col_id: str = "project_status"
    priority_col_id: str = "priority"
    notes_col_id: str = "text"
    employee_id_col_id: str = "text_mma72nt8"
    category_col_id: str = "text_mma74s3b"
    request_ref_col_id: str = "text_mma7ayep"
    default_status_label: str = "Not Started"


class MondayTicket(BaseModel):
    """Structured representation of a Monday.com IT support ticket."""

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
    request_ref: str | None = None
    duplicate_prevented: bool = False


def validate_ticket_fields(
    title: str,
    description: str,
    category: str,
    priority: str,
) -> tuple[str, str, str, str]:
    """Validate and normalize IT ticket fields."""
    clean_title = (title or "").strip()
    clean_desc = (description or "").strip()
    if len(clean_title) < 3 or len(clean_title) > 200:
        raise MondayValidationError(
            "Ticket title must be between 3 and 200 characters."
        )
    if len(clean_desc) < 5 or len(clean_desc) > 2000:
        raise MondayValidationError(
            "Ticket description must be between 5 and 2000 characters."
        )

    matched_cat = next(
        (c for c in ALLOWED_TICKET_CATEGORIES if c.lower() == (category or "").strip().lower()),
        None,
    )
    if matched_cat is None:
        raise MondayValidationError(
            "Invalid ticket category. Supported: Hardware, Software, Network, Access, Security, Other."
        )

    matched_prio = next(
        (p for p in ALLOWED_TICKET_PRIORITIES if p.lower() == (priority or "").strip().lower()),
        None,
    )
    if matched_prio is None:
        raise MondayValidationError(
            "Invalid ticket priority. Supported: Low, Medium, High."
        )

    return clean_title, clean_desc, matched_cat, matched_prio


class MondayClient:
    """Async GraphQL client for Monday.com (v2 API)."""

    def __init__(
        self,
        api_token: str | None = None,
        board_id: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        column_mapping: MondayColumnMapping | None = None,
    ) -> None:
        settings = get_settings()
        self.api_token = (api_token if api_token is not None else settings.MONDAY_API_TOKEN).strip()
        self.board_id = (board_id if board_id is not None else settings.MONDAY_BOARD_ID).strip()
        self.api_url = settings.MONDAY_API_URL
        self.api_version = settings.MONDAY_API_VERSION
        self.timeout = settings.MONDAY_TIMEOUT_SECONDS
        self._http_client = http_client
        self._column_mapping = column_mapping

    def _ensure_configured(self) -> None:
        if not self.api_token or not self.board_id:
            raise MondayConfigError(
                "Monday.com integration is not configured (MONDAY_API_TOKEN / MONDAY_BOARD_ID).",
                status_code=503,
            )

    async def _execute_graphql(
        self,
        query: str,
        variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a GraphQL query/mutation without ever retrying blindly or logging secrets."""
        self._ensure_configured()
        headers = {
            "Authorization": self.api_token,
            "Content-Type": "application/json",
            "API-Version": self.api_version,
        }
        payload: dict[str, Any] = {"query": query}
        if variables is not None:
            payload["variables"] = variables

        async def _post(client: httpx.AsyncClient) -> httpx.Response:
            return await client.post(self.api_url, headers=headers, json=payload)

        try:
            if self._http_client is not None:
                response = await _post(self._http_client)
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await _post(client)
        except httpx.TimeoutException as exc:
            logger.error("Monday.com GraphQL request timed out.")
            raise MondayError(
                "Monday.com request timed out. Please check your board before retrying.",
                status_code=503,
            ) from exc
        except httpx.RequestError as exc:
            logger.error("Monday.com network error: %s", type(exc).__name__)
            raise MondayError(
                "Unable to reach Monday.com right now.",
                status_code=503,
            ) from exc

        if response.status_code in {401, 403}:
            logger.error("Monday.com authentication/permission failure (%d).", response.status_code)
            raise MondayError(
                "Monday.com authentication or permission failed.",
                status_code=503,
            )

        if response.status_code == 429:
            logger.warning("Monday.com rate limit reached.")
            raise MondayError(
                "Monday.com rate limit exceeded. Please try again shortly.",
                status_code=429,
            )

        if response.status_code >= 400:
            logger.error("Monday.com HTTP error (%d).", response.status_code)
            raise MondayError(
                "Monday.com API returned an unexpected HTTP error.",
                status_code=503,
            )

        data = response.json()
        if "errors" in data and data["errors"]:
            first_msg = str(data["errors"][0].get("message", "GraphQL error"))
            logger.error("Monday.com GraphQL error: %s", first_msg)
            raise MondayError(f"Monday.com GraphQL error: {first_msg}", status_code=503)

        if "error_code" in data:
            logger.error("Monday.com API error_code: %s", data.get("error_code"))
            raise MondayError(
                f"Monday.com error: {data.get('error_message', 'Request failed')}",
                status_code=503,
            )

        return data.get("data", {})

    async def discover_board_metadata(self) -> MondayColumnMapping:
        """Query the configured Monday.com board and resolve column IDs dynamically."""
        if self._column_mapping is not None:
            return self._column_mapping

        query = """
        query ($boardId: [ID!]) {
          boards(ids: $boardId) {
            id
            name
            columns {
              id
              title
              type
              settings_str
            }
          }
        }
        """
        data = await self._execute_graphql(query, {"boardId": [self.board_id]})
        boards = data.get("boards") or []
        if not boards:
            raise MondayError(
                f"Monday.com board '{self.board_id}' was not found or is inaccessible.",
                status_code=503,
            )

        board = boards[0]
        columns = board.get("columns") or []
        by_title = {str(c.get("title", "")).strip().lower(): c for c in columns}

        mapping = MondayColumnMapping(
            board_id=str(board["id"]),
            board_name=str(board.get("name", "")),
            status_col_id=by_title.get("status", {}).get("id", "project_status"),
            priority_col_id=by_title.get("priority", {}).get("id", "priority"),
            notes_col_id=by_title.get("notes", {}).get("id", "text"),
            employee_id_col_id=by_title.get("employee id", {}).get("id", "text_mma72nt8"),
            category_col_id=by_title.get("category", {}).get("id", "text_mma74s3b"),
            request_ref_col_id=by_title.get("request ref", {}).get("id", "text_mma7ayep"),
        )
        self._column_mapping = mapping
        return mapping

    def _parse_item(self, item: dict[str, Any], mapping: MondayColumnMapping) -> MondayTicket:
        """Convert a Monday.com GraphQL item into a MondayTicket."""
        col_vals = {
            str(cv["id"]): (cv.get("text") or "").strip()
            for cv in (item.get("column_values") or [])
        }
        item_id = str(item["id"])
        return MondayTicket(
            ticket_id=item_id,
            title=str(item.get("name", "")),
            description=col_vals.get(mapping.notes_col_id, ""),
            category=col_vals.get(mapping.category_col_id, "Other") or "Other",
            priority=col_vals.get(mapping.priority_col_id, "Medium") or "Medium",
            status=col_vals.get(mapping.status_col_id, "Not Started") or "Not Started",
            employee_id=col_vals.get(mapping.employee_id_col_id, ""),
            board_id=mapping.board_id,
            url=f"https://monday.com/boards/{mapping.board_id}/pulses/{item_id}",
            created_at=str(item.get("created_at", "")),
            request_ref=col_vals.get(mapping.request_ref_col_id) or None,
        )

    async def _find_by_request_ref(
        self, request_ref: str, employee_id: str, mapping: MondayColumnMapping
    ) -> MondayTicket | None:
        """Check if a ticket with the same request_ref already exists for duplicate prevention."""
        query = """
        query ($boardId: ID!, $colId: String!, $colVal: String!) {
          items_page_by_column_values(
            board_id: $boardId
            limit: 5
            columns: [{ column_id: $colId, column_values: [$colVal] }]
          ) {
            items {
              id
              name
              created_at
              column_values {
                id
                text
              }
            }
          }
        }
        """
        data = await self._execute_graphql(
            query,
            {
                "boardId": mapping.board_id,
                "colId": mapping.request_ref_col_id,
                "colVal": request_ref,
            },
        )
        items = (data.get("items_page_by_column_values") or {}).get("items") or []
        for item in items:
            parsed = self._parse_item(item, mapping)
            if parsed.employee_id.upper() == employee_id.upper():
                parsed.duplicate_prevented = True
                return parsed
        return None

    async def create_monday_ticket(
        self,
        title: str,
        description: str,
        category: str,
        priority: str,
        employee_id: str,
        employee_name: str | None = None,
        request_ref: str | None = None,
    ) -> MondayTicket:
        """Create a real IT support ticket item on the configured Monday.com board."""
        if not employee_id or not employee_id.strip():
            raise MondayValidationError("Authenticated employee_id is required.")

        clean_title, clean_desc, clean_cat, clean_prio = validate_ticket_fields(
            title=title,
            description=description,
            category=category,
            priority=priority,
        )
        clean_emp_id = employee_id.strip().upper()
        ref = (request_ref or "").strip() or f"wm-{uuid.uuid4().hex[:12]}"
        created_iso = datetime.now(timezone.utc).isoformat()

        mapping = await self.discover_board_metadata()

        # Duplicate prevention check via Request Ref
        existing = await self._find_by_request_ref(ref, clean_emp_id, mapping)
        if existing is not None:
            return existing

        notes_summary = clean_desc[:500]
        column_values = {
            mapping.status_col_id: {"label": mapping.default_status_label},
            mapping.priority_col_id: {"label": clean_prio},
            mapping.notes_col_id: notes_summary,
            mapping.employee_id_col_id: clean_emp_id,
            mapping.category_col_id: clean_cat,
            mapping.request_ref_col_id: ref,
        }

        mutation = """
        mutation ($boardId: ID!, $itemName: String!, $colValues: JSON!) {
          create_item(
            board_id: $boardId
            item_name: $itemName
            column_values: $colValues
          ) {
            id
            name
            created_at
            column_values {
              id
              text
            }
          }
        }
        """
        data = await self._execute_graphql(
            mutation,
            {
                "boardId": mapping.board_id,
                "itemName": clean_title,
                "colValues": json.dumps(column_values),
            },
        )
        created_item = data.get("create_item")
        if not created_item or not created_item.get("id"):
            raise MondayError("Monday.com did not return a created item ID.")

        ticket = self._parse_item(created_item, mapping)
        if not ticket.created_at:
            ticket.created_at = created_iso

        # Add full details as an item update (non-fatal if update fails after item creation).
        update_body = (
            f"IT Support Ticket Details\n"
            f"- Employee ID: {clean_emp_id}\n"
            f"- Employee Name: {employee_name or 'N/A'}\n"
            f"- Category: {clean_cat}\n"
            f"- Priority: {clean_prio}\n"
            f"- Request Ref: {ref}\n"
            f"- Created At: {ticket.created_at}\n\n"
            f"Description:\n{clean_desc}"
        )
        try:
            await self._execute_graphql(
                """
                mutation ($itemId: ID!, $body: String!) {
                  create_update(item_id: $itemId, body: $body) { id }
                }
                """,
                {"itemId": ticket.ticket_id, "body": update_body},
            )
        except MondayError:
            logger.warning("Created ticket %s but failed to attach update note.", ticket.ticket_id)

        return ticket

    async def get_my_tickets(
        self, employee_id: str, limit: int = 25
    ) -> list[MondayTicket]:
        """Retrieve tickets owned by the authenticated employee_id."""
        if not employee_id or not employee_id.strip():
            raise MondayValidationError("Authenticated employee_id is required.")

        clean_emp_id = employee_id.strip().upper()
        safe_limit = max(1, min(int(limit), 50))
        mapping = await self.discover_board_metadata()

        query = """
        query ($boardId: ID!, $colId: String!, $colVal: String!, $limit: Int!) {
          items_page_by_column_values(
            board_id: $boardId
            limit: $limit
            columns: [{ column_id: $colId, column_values: [$colVal] }]
          ) {
            items {
              id
              name
              created_at
              column_values {
                id
                text
              }
            }
          }
        }
        """
        data = await self._execute_graphql(
            query,
            {
                "boardId": mapping.board_id,
                "colId": mapping.employee_id_col_id,
                "colVal": clean_emp_id,
                "limit": safe_limit,
            },
        )
        items = (data.get("items_page_by_column_values") or {}).get("items") or []
        tickets = [self._parse_item(item, mapping) for item in items]
        return [t for t in tickets if t.employee_id.upper() == clean_emp_id]

    async def get_ticket_details(
        self, ticket_id: str, employee_id: str
    ) -> MondayTicket | None:
        """Retrieve a single ticket only if owned by employee_id."""
        clean_id = (ticket_id or "").strip()
        if not clean_id or not clean_id.isdigit():
            raise MondayValidationError("Invalid ticket_id format.")
        if not employee_id or not employee_id.strip():
            raise MondayValidationError("Authenticated employee_id is required.")

        clean_emp_id = employee_id.strip().upper()
        mapping = await self.discover_board_metadata()

        query = """
        query ($itemId: [ID!]) {
          items(ids: $itemId) {
            id
            name
            created_at
            board { id }
            column_values {
              id
              text
            }
          }
        }
        """
        data = await self._execute_graphql(query, {"itemId": [clean_id]})
        items = data.get("items") or []
        if not items:
            return None

        item = items[0]
        if str((item.get("board") or {}).get("id", "")) != mapping.board_id:
            return None

        ticket = self._parse_item(item, mapping)
        if ticket.employee_id.upper() != clean_emp_id:
            return None
        return ticket
