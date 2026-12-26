"""FastMCP client wrapper for connecting to the WorkMate Employee MCP server."""

import json
import logging
from typing import Any

from fastmcp import Client, FastMCP

from backend.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_EMPLOYEE_TOOLS: frozenset[str] = frozenset(
    {
        "get_employee_details",
        "get_leave_balance",
        "get_leave_balance_by_type",
        "get_leave_history",
        "create_ticket",
        "get_my_tickets",
        "get_ticket_details",
    }
)


def _extract_tool_payload(result: Any) -> dict[str, Any]:
    """Normalize FastMCP CallToolResult into a dictionary payload."""
    data = getattr(result, "data", None)
    if isinstance(data, dict):
        return data

    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        return structured

    content = getattr(result, "content", None) or []
    for item in content:
        text = getattr(item, "text", None)
        if isinstance(text, str):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return {"ok": True, "data": text}

    return {"ok": False, "error": "Empty or unrecognized MCP tool response."}


class EmployeeMCPClient:
    """Async client for discovering and invoking WorkMate Employee MCP tools."""

    def __init__(
        self,
        transport: str | FastMCP | None = None,
        timeout: float = 10.0,
    ) -> None:
        settings = get_settings()
        self.transport: str | FastMCP = transport or settings.mcp_server_url
        self.timeout = timeout
        self._client: Client | None = None

    async def connect(self) -> None:
        """Open connection to the MCP server."""
        if self._client is None:
            self._client = Client(self.transport, timeout=self.timeout)
            await self._client.__aenter__()

    async def close(self) -> None:
        """Cleanly close the MCP client connection."""
        if self._client is not None:
            try:
                await self._client.__aexit__(None, None, None)
            finally:
                self._client = None

    async def __aenter__(self) -> "EmployeeMCPClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def discover_tools(self) -> list[dict[str, str]]:
        """List available tools exposed by the MCP server."""
        if self._client is None:
            await self.connect()
        assert self._client is not None
        try:
            tools = await self._client.list_tools()
            return [
                {
                    "name": t.name,
                    "description": (t.description or "").strip(),
                }
                for t in tools
            ]
        except Exception as exc:
            logger.error("MCP tool discovery failed: %s", type(exc).__name__)
            raise ConnectionError("Unable to discover tools from MCP server.") from exc

    async def invoke_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        demo_session_token: str | None = None,
    ) -> dict[str, Any]:
        """Validate tool name and invoke it on the MCP server with scoped session meta."""
        if tool_name not in ALLOWED_EMPLOYEE_TOOLS:
            return {
                "ok": False,
                "error": f"Tool '{tool_name}' is not permitted.",
            }

        if arguments is not None and not isinstance(arguments, dict):
            return {"ok": False, "error": "Tool arguments must be a dictionary."}

        if self._client is None:
            await self.connect()
        assert self._client is not None

        meta = (
            {"demo_session_token": demo_session_token}
            if demo_session_token
            else None
        )

        try:
            result = await self._client.call_tool(
                name=tool_name,
                arguments=arguments or {},
                meta=meta,
                raise_on_error=False,
            )
            return _extract_tool_payload(result)
        except Exception as exc:
            logger.error(
                "MCP tool '%s' invocation failed: %s", tool_name, type(exc).__name__
            )
            return {
                "ok": False,
                "error": "MCP server is unreachable or failed to execute the tool.",
            }
