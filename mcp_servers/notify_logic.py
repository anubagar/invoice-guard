"""Mock notification: writes an alert to a text file in the outbox folder. Nothing is ever sent.
The MCP server (notify_server.py) is a thin wrapper around send_alert()."""
import os
import re
from datetime import datetime, timezone
from pathlib import Path

OUTBOX = Path(os.environ.get("INVOICE_GUARD_OUTBOX", Path(__file__).resolve().parent.parent / "outbox"))
SEVERITIES = {"low", "medium", "high"}


def send_alert(invoice_id, decision, reason, severity="medium", outbox_dir=None):
    if severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {sorted(SEVERITIES)}")
    if decision not in {"approve", "flag", "reject"}:
        raise ValueError("decision must be approve, flag or reject")
    out = Path(outbox_dir or OUTBOX)
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(invoice_id))[:60]
    path = out / f"{now.strftime('%Y%m%dT%H%M%S%f')}_{safe}_{decision}.txt"
    path.write_text(
        f"To: Compliance team (MOCK - not sent)\nTime: {now.isoformat(timespec='seconds')}\n"
        f"Invoice: {invoice_id}\nDecision: {decision}\nSeverity: {severity}\nReason: {reason}\n",
        encoding="utf-8")
    return {"sent": False, "mock": True, "outbox_file": str(path)}
