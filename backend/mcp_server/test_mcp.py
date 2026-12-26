"""Standalone test script for verifying the WorkMate Employee MCP server."""

import asyncio
import json

from backend.mcp_server.client import EmployeeMCPClient


async def run_mcp_checks() -> None:
    """Connect to the running MCP server, discover tools, and test isolation."""
    print("=" * 64)
    print("WorkMate AI - Standalone MCP Server Verification")
    print("=" * 64)

    try:
        async with EmployeeMCPClient() as client:
            tools = await client.discover_tools()
            print("\n1. Discovered MCP Tools:")
            for tool in tools:
                print(f"   - {tool['name']}: {tool['description']}")

            print("\n2. E101 (demo-session-e101) -> get_employee_details:")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_employee_details",
                        demo_session_token="demo-session-e101",
                    ),
                    indent=2,
                )
            )

            print("\n3. E101 -> get_leave_balance:")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_leave_balance",
                        demo_session_token="demo-session-e101",
                    ),
                    indent=2,
                )
            )

            print("\n4. E101 -> get_leave_balance_by_type ('Casual Leave'):")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_leave_balance_by_type",
                        arguments={"leave_type": "Casual Leave"},
                        demo_session_token="demo-session-e101",
                    ),
                    indent=2,
                )
            )

            print("\n5. E102 (demo-session-e102) -> get_leave_history:")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_leave_history",
                        arguments={"limit": 5},
                        demo_session_token="demo-session-e102",
                    ),
                    indent=2,
                )
            )

            print("\n6. Missing employee context -> safe refusal:")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_leave_balance",
                        demo_session_token=None,
                    ),
                    indent=2,
                )
            )

            print("\n7. Invalid session token -> safe refusal:")
            print(
                json.dumps(
                    await client.invoke_tool(
                        "get_employee_details",
                        demo_session_token="forged-token",
                    ),
                    indent=2,
                )
            )
    except Exception as exc:
        print(f"\n[ERROR] Could not connect to MCP server: {exc}")
        print("Start the MCP server first with: python -m backend.mcp_server.server")


def main() -> None:
    """CLI entrypoint."""
    asyncio.run(run_mcp_checks())


if __name__ == "__main__":
    main()
