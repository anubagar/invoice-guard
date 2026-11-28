"""IBAN validator MCP server.  Needs:  pip install mcp"""
from mcp.server.fastmcp import FastMCP

import iban_logic

mcp = FastMCP("iban-validator")


@mcp.tool()
def validate_iban(iban: str) -> dict:
    """Check an IBAN: format, length for its country and the mod-97 check digits.
    Returns valid (true/false), a reason (ok, bad_format, unsupported_country, bad_length, bad_checksum)
    and the normalised IBAN (no spaces, upper case)."""
    return iban_logic.validate_iban(iban)


if __name__ == "__main__":
    mcp.run()
