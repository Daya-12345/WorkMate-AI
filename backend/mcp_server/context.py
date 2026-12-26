"""Development-only synthetic employee session context for MCP data isolation.

IMPORTANT:
This module provides a development-only synthetic session-to-employee mapping.
It is NOT production authentication (such as OAuth2/OIDC/JWT validation).
In production, replace `resolve_employee_id` with verified identity claims
from an authenticated gateway or OAuth token.
"""

from typing import Any

from fastmcp import Context
from fastmcp.server.dependencies import get_http_headers

# Development-only mapping of trusted demo session tokens to synthetic employee IDs.
DEV_DEMO_SESSIONS: dict[str, str] = {
    "demo-session-e101": "E101",
    "demo-session-e102": "E102",
    "demo-session-e103": "E103",
    "demo-session-e104": "E104",
    "demo-session-e105": "E105",
}

EMPLOYEE_TO_DEV_SESSION: dict[str, str] = {
    emp_id: token for token, emp_id in DEV_DEMO_SESSIONS.items()
}


def get_dev_session_token_for_employee(employee_id: str | None) -> str | None:
    """Resolve a development demo session token from a trusted application employee_id."""
    if not employee_id or not isinstance(employee_id, str):
        return None
    return EMPLOYEE_TO_DEV_SESSION.get(employee_id.strip().upper())


def _extract_token_from_context(ctx: Context | None) -> str | None:
    """Extract the session token from FastMCP request metadata or HTTP headers."""
    if ctx is not None:
        try:
            req_ctx = ctx.request_context
            meta = getattr(req_ctx, "meta", None)
            if meta is not None:
                # MCP RequestParams.Meta stores extra fields in model_extra or attributes.
                token = getattr(meta, "demo_session_token", None)
                if not token and hasattr(meta, "model_extra") and meta.model_extra:
                    token = meta.model_extra.get("demo_session_token")
                if not token and isinstance(meta, dict):
                    token = meta.get("demo_session_token")
                if isinstance(token, str) and token.strip():
                    return token.strip()
        except Exception:
            pass

    try:
        headers = get_http_headers()
        if headers:
            header_token = headers.get("x-demo-session-token")
            if isinstance(header_token, str) and header_token.strip():
                return header_token.strip()
    except Exception:
        pass

    return None


def resolve_employee_id(ctx: Context | None) -> str:
    """Resolve the authenticated/scoped employee_id from trusted MCP context.

    Raises PermissionError if no valid session token is present.
    """
    token = _extract_token_from_context(ctx)
    if not token:
        raise PermissionError(
            "Employee session context is missing. Access to personal records is denied."
        )

    employee_id = DEV_DEMO_SESSIONS.get(token)
    if not employee_id:
        raise PermissionError(
            "Invalid or unauthorized employee session context. Access denied."
        )

    return employee_id


def sanitize_employee_context(employee_context: dict[str, Any] | None) -> str | None:
    """Extract a valid dev session token from trusted application employee_context."""
    if not employee_context or not isinstance(employee_context, dict):
        return None
    token = employee_context.get("demo_session_token")
    if isinstance(token, str) and token.strip() in DEV_DEMO_SESSIONS:
        return token.strip()
    emp_id = employee_context.get("employee_id")
    if isinstance(emp_id, str):
        return get_dev_session_token_for_employee(emp_id)
    return None
