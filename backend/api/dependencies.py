"""FastAPI dependencies for development demo session authentication."""

from fastapi import Header, HTTPException, status

from backend.mcp_server.context import DEV_DEMO_SESSIONS


def get_demo_employee_context(
    x_demo_session_token: str | None = Header(
        default=None,
        alias="X-Demo-Session-Token",
        description="Development-only demo session token (e.g., demo-session-e101).",
    ),
) -> dict[str, str] | None:
    """Validate optional X-Demo-Session-Token against the server-side demo registry.

    IMPORTANT:
    This is a development-only demo authentication mechanism.
    Replace with verified OAuth2/OIDC/JWT authentication before production.
    """
    if x_demo_session_token is None or not x_demo_session_token.strip():
        return None

    token = x_demo_session_token.strip()
    employee_id = DEV_DEMO_SESSIONS.get(token)
    if not employee_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-Demo-Session-Token.",
        )

    return {
        "demo_session_token": token,
        "employee_id": employee_id,
    }
