"""Tests for db.py using the generated dataset. No MCP needed.

Usage (from inside mcp_servers/):  python test_db.py            (uses ../data)
                                   python test_db.py /some/data  (another data folder)
"""
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

import db

data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else db.DATA_DIR
tmp = Path(tempfile.mkdtemp()) / "test.db"
db.init_db(tmp, data_dir)
rows = [json.loads(line) for line in open(data_dir / "labels.jsonl")]

bad = Counter()
for r in rows:
    f, defect = r["fields"], r["compliance_defect"]
    v = db.lookup_vendor(f["vendor"], tmp)
    if (defect == "unknown_vendor") == v["found"]:
        bad["vendor lookup"] += 1
    if v["found"]:
        dup = db.check_duplicate(f["invoice_number"], v["vendor_id"], tmp)["duplicate"]
        if dup != (defect == "duplicate"):
            bad["duplicate check"] += 1
        if (f["iban"] != v["iban"]) != (defect == "iban_mismatch"):
            bad["iban match"] += 1
        if (f["amount"] > v["approval_limit"]) != (defect == "over_limit"):
            bad["limit"] += 1

assert db.lookup_vendor("  NORDIC   trading gmbh ", tmp)["found"], "case/spacing should not matter"
near = db.lookup_vendor("lron Bridge Tools SL", tmp)
assert near["found"] and near["approximate"] and near["name"] == "Iron Bridge Tools SL", near
assert not db.lookup_vendor("Shadow Imports Ltd", tmp)["found"]
assert db.lookup_vendor("Iron Bridge Tools SL", tmp)["approximate"] is False
a = db.log_audit("T1", "flag", 0.9, {"x": 1}, "R-101", "test", tmp)
assert db.record_human_decision(a["audit_id"], "reject", "note", tmp)["updated"]
assert db.get_audit_log(5, tmp)[0]["human_decision"] == "reject"
try:
    db.log_audit("T2", "maybe", db_path=tmp)
    bad["bad decision accepted"] += 1
except ValueError:
    pass

print(f"{len(rows)} invoices checked against the database; problems: {dict(bad) or 'none'}")
sys.exit(1 if bad else 0)
