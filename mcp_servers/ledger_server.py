"""Ledger MCP server: gives the agent safe, narrow tools over the SQLite ledger.

Run by an MCP client (see test_ledger_client.py); you do not start it by hand.
Needs:  pip install mcp
"""
from mcp.server.fastmcp import FastMCP

import db

db.init_db()                       # creates and fills the database on first start
mcp = FastMCP("ledger")


@mcp.tool()
def lookup_vendor(vendor_name: str) -> dict:
    """Find a vendor in the master list by name. Returns found, vendor_id, registered IBAN,
    approval limit and currency. Letter case and spacing are ignored. approximate=true means the name matched
    only after allowing OCR look-alike characters (O/0, I/l/1) and should be reviewed by a person."""
    return db.lookup_vendor(vendor_name)


@mcp.tool()
def check_duplicate(invoice_number: str, vendor_id: str) -> dict:
    """Check whether this invoice number was already paid to this vendor."""
    return db.check_duplicate(invoice_number, vendor_id)


@mcp.tool()
def log_audit(invoice_id: str, decision: str, tamper_score: float | None = None,
              checks: dict | None = None, rule_cited: str | None = None,
              explanation: str | None = None) -> dict:
    """Write one decision (approve, flag or reject) to the audit log. Returns the audit id."""
    return db.log_audit(invoice_id, decision, tamper_score, checks, rule_cited, explanation)


@mcp.tool()
def record_human_decision(audit_id: int, human_decision: str, reviewer_note: str = "") -> dict:
    """Record the analyst's confirmation or override for an audit entry."""
    return db.record_human_decision(audit_id, human_decision, reviewer_note)


@mcp.tool()
def get_audit_log(limit: int = 50) -> list[dict]:
    """Return the most recent audit entries."""
    return db.get_audit_log(limit)


if __name__ == "__main__":
    mcp.run()                      # talks to the client over standard input/output
