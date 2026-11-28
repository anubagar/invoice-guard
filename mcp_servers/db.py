"""SQLite ledger for Invoice Guard (plain Python, no extra libraries).

Tables: vendors (master list), ledger (already-paid invoice numbers), audit_log (every decision).
The ledger MCP server is a thin wrapper around these functions, so they can be tested without MCP.
IMPORTANT: this module must never print to the screen (MCP servers talk over stdout).
"""
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("INVOICE_GUARD_DATA", HERE.parent / "data"))
DB_PATH = Path(os.environ.get("INVOICE_GUARD_DB", DATA_DIR / "invoice_guard.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL,
    iban TEXT NOT NULL, currency TEXT NOT NULL, approval_limit REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_vendor_key ON vendors(name_key);
CREATE TABLE IF NOT EXISTS ledger (
    invoice_number TEXT NOT NULL, vendor_id TEXT NOT NULL, amount REAL, paid_date TEXT,
    PRIMARY KEY (invoice_number, vendor_id));
CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, invoice_id TEXT NOT NULL,
    decision TEXT NOT NULL, tamper_score REAL, checks TEXT, rule_cited TEXT, explanation TEXT,
    human_decision TEXT, reviewer_note TEXT);
"""
DECISIONS = {"approve", "flag", "reject"}


def name_key(name):
    """Letter case and spacing do not matter (rule R-303); the name itself must match."""
    return " ".join(str(name).upper().split())


def _connect(db_path=None):
    con = sqlite3.connect(str(db_path or DB_PATH))
    con.row_factory = sqlite3.Row
    return con


def init_db(db_path=None, data_dir=None, reset=False):
    """Create the tables and load vendors.json and ledger.json (only if the vendors table is empty)."""
    db_path, data_dir = Path(db_path or DB_PATH), Path(data_dir or DATA_DIR)
    if reset and db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as con:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM vendors").fetchone()[0] == 0:
            vendors = json.loads((data_dir / "vendors.json").read_text())
            ledger = json.loads((data_dir / "ledger.json").read_text())
            con.executemany("INSERT INTO vendors VALUES (?,?,?,?,?,?)",
                            [(v["vendor_id"], v["name"], name_key(v["name"]), v["iban"],
                              v["currency"], v["approval_limit"]) for v in vendors])
            con.executemany("INSERT INTO ledger (invoice_number, vendor_id) VALUES (?,?)",
                            [(n.upper(), vid) for vid, nums in ledger.items() for n in nums])
    return db_path


_LOOKALIKE = str.maketrans({"0": "O", "1": "I", "L": "I", "|": "I"})


def _lookalike_key(name):
    """OCR often confuses O/0 and I/l/1. Used only when the exact name is not found."""
    return name_key(name).translate(_LOOKALIKE)


def _vendor_result(row, approximate):
    return {"found": True, "approximate": approximate, "vendor_id": row["vendor_id"], "name": row["name"],
            "iban": row["iban"], "approval_limit": row["approval_limit"], "currency": row["currency"]}


def lookup_vendor(vendor_name, db_path=None):
    """Exact match (ignoring case and spacing). If there is none, a match that differs only in look-alike
    characters is returned with approximate=True, so the caller can send it to a person instead of
    treating it as an unknown vendor."""
    with _connect(db_path) as con:
        row = con.execute("SELECT * FROM vendors WHERE name_key = ?", (name_key(vendor_name),)).fetchone()
        if row:
            return _vendor_result(row, False)
        key = _lookalike_key(vendor_name)
        for row in con.execute("SELECT * FROM vendors").fetchall():
            if _lookalike_key(row["name"]) == key:
                return _vendor_result(row, True)
    return {"found": False, "vendor_id": None}


def check_duplicate(invoice_number, vendor_id, db_path=None):
    with _connect(db_path) as con:
        row = con.execute("SELECT * FROM ledger WHERE invoice_number = ? AND vendor_id = ?",
                          (str(invoice_number).strip().upper(), vendor_id)).fetchone()
    return {"duplicate": row is not None,
            "previous": dict(row) if row else None}


def log_audit(invoice_id, decision, tamper_score=None, checks=None, rule_cited=None,
              explanation=None, db_path=None):
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {sorted(DECISIONS)}")
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect(db_path) as con:
        cur = con.execute(
            "INSERT INTO audit_log (timestamp, invoice_id, decision, tamper_score, checks, rule_cited, explanation) "
            "VALUES (?,?,?,?,?,?,?)",
            (ts, invoice_id, decision, tamper_score,
             json.dumps(checks) if checks is not None else None, rule_cited, explanation))
        return {"audit_id": cur.lastrowid, "timestamp": ts}


def record_human_decision(audit_id, human_decision, reviewer_note="", db_path=None):
    if human_decision not in DECISIONS:
        raise ValueError(f"human_decision must be one of {sorted(DECISIONS)}")
    with _connect(db_path) as con:
        cur = con.execute("UPDATE audit_log SET human_decision = ?, reviewer_note = ? WHERE audit_id = ?",
                          (human_decision, reviewer_note, audit_id))
    return {"updated": cur.rowcount == 1, "audit_id": audit_id}


def get_audit_log(limit=50, db_path=None):
    with _connect(db_path) as con:
        rows = con.execute("SELECT * FROM audit_log ORDER BY audit_id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]
