"""Tests for iban_logic.py and notify_logic.py (no MCP needed).  Run:  python test_logic.py"""
import json
import sys
import tempfile
from pathlib import Path

import iban_logic as I
import notify_logic as N

# --- IBAN: every IBAN in the generated data must validate, as must well-known examples ---
for good in ["DE89 3704 0044 0532 0130 00", "GB82WEST12345698765432", "NL91ABNA0417164300",
             "FR1420041010050500013M02606", "ES9121000418450200051332"]:
    assert I.validate_iban(good)["valid"], good
assert I.validate_iban("DE89370400440532013001")["reason"] == "bad_checksum"
assert I.validate_iban("DE8937040044053201300")["reason"] == "bad_length"
assert I.validate_iban("XX00123456789012345678")["reason"] == "unsupported_country"
assert I.validate_iban("hello")["reason"] == "bad_format"
assert I.validate_iban(None)["reason"] == "bad_format"
assert I.validate_iban("de89 3704 0044 0532 0130 00")["iban"] == "DE89370400440532013000"

data = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data"
if (data / "vendors.json").exists():
    vendors = json.loads((data / "vendors.json").read_text())
    assert all(I.validate_iban(v["iban"])["valid"] for v in vendors), "a vendor IBAN failed"
    rows = [json.loads(l) for l in open(data / "labels.jsonl")]
    assert all(I.validate_iban(r["fields"]["iban"])["valid"] for r in rows), "an invoice IBAN failed"
    print(f"All {len(vendors)} vendor IBANs and {len(rows)} invoice IBANs are valid, as designed.")

# --- notify ---
tmp = tempfile.mkdtemp()
res = N.send_alert("INV/00001 ../x", "flag", "tamper score 0.93", "high", tmp)
f = Path(res["outbox_file"])
assert f.exists() and f.parent == Path(tmp) and res["sent"] is False
assert "Decision: flag" in f.read_text()
for bad in [("A", "maybe", "r", "high"), ("A", "flag", "r", "urgent")]:
    try:
        N.send_alert(*bad, outbox_dir=tmp)
        raise SystemExit("bad input accepted")
    except ValueError:
        pass
print("IBAN and notify logic tests passed.")
