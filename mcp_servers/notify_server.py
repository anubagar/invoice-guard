"""Notification MCP server (MOCK: writes a file in outbox/, sends nothing).  Needs:  pip install mcp"""
from mcp.server.fastmcp import FastMCP

import notify_logic

mcp = FastMCP("notify")


@mcp.tool()
def send_alert(invoice_id: str, decision: str, reason: str, severity: str = "medium") -> dict:
    """Alert the compliance team about a flagged or rejected invoice (mock: writes to the outbox folder).
    decision is approve, flag or reject; severity is low, medium or high."""
    return notify_logic.send_alert(invoice_id, decision, reason, severity)


if __name__ == "__main__":
    mcp.run()
