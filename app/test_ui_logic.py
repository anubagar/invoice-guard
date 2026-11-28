"""Tests for ui_logic.py using the real agent on validation invoices (stand-in CNN, no Gemini/MCP/Streamlit).
Usage (inside app/):  python test_ui_logic.py [data_dir]"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "agent"))
import _paths  # noqa: E402,F401
import db  # noqa: E402
from explain import template_explanation  # noqa: E402
from graph import InvoiceGuard, make_extractor  # noqa: E402
from retriever import PolicyRetriever  # noqa: E402
from tools import LocalToolbox  # noqa: E402

import ui_logic as U  # noqa: E402

data = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
rows = U.load_samples(data, "val")
label = {r["invoice_id"]: r for r in rows}
tmp = Path(tempfile.mkdtemp())
db.init_db(tmp / "t.db", data)
guard = InvoiceGuard(LocalToolbox(tmp / "t.db", tmp / "out"),
                     lambda p: 0.9 if label[Path(p).stem]["tamper_type"] != "none" else 0.1,
                     make_extractor("rules"), PolicyRetriever("keyword"), template_explanation,
                     threshold=0.5, ocr_cache_dir=data / "ocr_cache")
fails = 0


def run(group):
    r = next(x for x in rows if x["group"] == group)
    return r, guard.run(data / r["image_path"], r["invoice_id"])


def expect(name, cond):
    global fails
    fails += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name}")


print("check_rows")
_, s = run("clean_ok")
t = {x["Check"][:12]: x["Result"] for x in U.check_rows(s)}
expect("clean invoice: every row is Pass", all(x["Result"] == "Pass" for x in U.check_rows(s)))
_, s = run("duplicate")
rr = {x["Check"]: x["Result"] for x in U.check_rows(s)}
expect("duplicate: 'not already paid' FAILS", rr["Invoice number not already paid"] == "FAIL")
_, s = run("unknown_vendor")
rr = {x["Check"]: x["Result"] for x in U.check_rows(s)}
expect("unknown vendor: vendor FAILS, dependent checks 'Not run'",
       rr["Vendor is in the master list"] == "FAIL" and rr["Invoice number not already paid"] == "Not run"
       and rr["Amount within the approval limit"] == "Not run")
_, s = run("tamper_pasted_patch")
rr = U.check_rows(s)
expect("tampered: image check FAILS with the score in the detail",
       rr[0]["Result"] == "FAIL" and "0.90" in rr[0]["Detail"])
_, s = run("injection")
expect("injection: hidden-instruction row FAILS",
       any(x["Check"].startswith("No instructions") and x["Result"] == "FAIL" for x in U.check_rows(s)))
broken = {"decision_result": {"decision": "flag", "reason_codes": ["processing_error"]}, "errors": ["inspect: boom"],
          "tamper_score": None, "extraction_ok": None, "fields": None}
rr = U.check_rows(broken)
expect("broken run: image check 'Not run' and a processing row appears",
       rr[0]["Result"] == "Not run" and rr[-1]["Check"].startswith("All processing") and "boom" in rr[-1]["Detail"])

print("\nother helpers")
expect("badges", U.decision_badge("approve")[0] == "success" and U.decision_badge("reject")[1] == "REJECT"
       and U.decision_badge("flag")[0] == "warning")
_, s = run("clean_ok")
expect("fields table has 6 rows", len(U.fields_rows(s["fields"])) == 6 and U.fields_rows(None) == [])
r0 = rows[0]
img = U.image_with_totals_box(data / r0["image_path"])
expect("highlighted image keeps its size", img.size == __import__("PIL.Image", fromlist=["x"]).open(data / r0["image_path"]).size)
p1, n1 = U.save_upload(b"abc", ".png", tmp / "up")
p2, n2 = U.save_upload(b"abcd", ".png", tmp / "up")
p3, n3 = U.save_upload(b"abc", ".png", tmp / "up")
expect("uploads: same content = same name, different content = different name", n1 == n3 and n1 != n2)
expect("sample labels", U.sample_label(r0).startswith(r0["invoice_id"]))
ms = U.metrics_summary(tmp)          # an empty folder must not crash
expect("metrics with no files returns empty tables", ms["cnn"] == [] and ms["threshold"] is None)
fake = tmp / "cnn"
fake.mkdir()
(fake / "metrics_val.json").write_text(json.dumps({"recall_tampered": 0.963, "false_alarm_rate_on_clean": 0.3485,
    "precision_tampered": 0.6933, "accuracy": 0.7917, "recall_by_type": {"pasted_patch": 0.8889}}))
(fake / "threshold.json").write_text(json.dumps({"threshold": 0.14}))
ms = U.metrics_summary(tmp)
expect("metrics read from your real file format", ms["threshold"] == 0.14 and ms["cnn"][0]["Value"] == "96.3%"
       and ms["by_type"][0]["Caught"] == "88.9%")

print("\nhuman confirmation is recorded")
s = guard.run(data / rows[0]["image_path"], rows[0]["invoice_id"])
res = guard.deps.tools.record_human_decision(s["audit_id"], "reject", "checked with vendor")
log = db.get_audit_log(5, tmp / "t.db")
expect("override saved in the audit log", res["updated"] and log[0]["human_decision"] == "reject")
print(f"\n{'UI LOGIC TESTS PASSED' if not fails else str(fails) + ' PROBLEM(S)'}")
sys.exit(1 if fails else 0)
