"""Day 5 proof that MCP works: start the ledger server and call its tools like an agent would.

Usage (from inside the mcp_servers/ folder, with the venv active):
    python test_ledger_client.py
Needs:  pip install mcp
"""
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def call(session, tool, args):
    result = await session.call_tool(tool, args)
    text = result.content[0].text if result.content else "null"
    print(f"  {tool}({args}) ->\n    {text[:300]}")
    return json.loads(text)


async def main():
    params = StdioServerParameters(command=sys.executable, args=["ledger_server.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Tools offered by the server:", [t.name for t in tools.tools])

            vendor = await call(session, "lookup_vendor", {"vendor_name": "nordic  trading gmbh"})
            await call(session, "lookup_vendor", {"vendor_name": "Shadow Imports Ltd"})
            if vendor.get("found"):
                await call(session, "check_duplicate",
                           {"invoice_number": "INV-NT-00000", "vendor_id": vendor["vendor_id"]})
            entry = await call(session, "log_audit",
                               {"invoice_id": "TEST-1", "decision": "flag", "tamper_score": 0.91,
                                "checks": {"over_limit": True}, "rule_cited": "R-101",
                                "explanation": "Test entry from the MCP client."})
            await call(session, "record_human_decision",
                       {"audit_id": entry["audit_id"], "human_decision": "reject",
                        "reviewer_note": "test"})
            print("\nMCP round trip worked.")


if __name__ == "__main__":
    asyncio.run(main())
