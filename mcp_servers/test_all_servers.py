"""Start each MCP server in turn and call one tool, the way the agent will.
Usage (inside mcp_servers/, venv active):  python test_all_servers.py
Needs:  pip install mcp
"""
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CASES = [
    ("ledger_server.py", "lookup_vendor", {"vendor_name": "Nordic Trading GmbH"}),
    ("iban_server.py", "validate_iban", {"iban": "DE89 3704 0044 0532 0130 00"}),
    ("iban_server.py", "validate_iban", {"iban": "DE89370400440532013001"}),
    ("notify_server.py", "send_alert",
     {"invoice_id": "TEST-2", "decision": "flag", "reason": "MCP test", "severity": "low"}),
]


async def run_case(script, tool, args):
    params = StdioServerParameters(command=sys.executable, args=[script])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = [t.name for t in (await session.list_tools()).tools]
            result = await session.call_tool(tool, args)
            text = result.content[0].text if result.content else "null"
            print(f"{script:18s} tools={names}\n   {tool}({args}) -> {text[:200]}")
            return json.loads(text)


async def main():
    for script, tool, args in CASES:
        await run_case(script, tool, args)
    print("\nAll three MCP servers answered real calls.")


if __name__ == "__main__":
    asyncio.run(main())
