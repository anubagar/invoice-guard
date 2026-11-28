"""Day 7 integration test of the whole agent WITHOUT the CNN, Gemini or MCP (stand-ins are used).

Real parts: OCR, rules extractor + cross-check, compliance checks, decision engine, retrieval (Chroma if
ingested, else keyword fallback), ledger database, audit log, alerts.
Stand-ins: the CNN (a label-based 'oracle'), Gemini (template explanation), MCP (direct Python calls).

Usage (inside agent/):  python test_pipeline.py [data_dir] [--n 120]
"""
import argparse
import json
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import _paths  # noqa: F401
import db
from explain import template_explanation
from graph import InvoiceGuard, make_extractor, summarise
from retriever import PolicyRetriever
from tools import LocalToolbox

ap = argparse.ArgumentParser()
ap.add_argument("data", nargs="?", default=str(Path(__file__).resolve().parent.parent / "data"))
ap.add_argument("--n", type=int, default=120)
a = ap.parse_args()
data = Path(a.data)

rows = [json.loads(l) for l in open(data / "labels.jsonl")]
rows = [r for r in rows if r["split"] == "val"][: a.n]
label = {r["invoice_id"]: r for r in rows}


def oracle_predictor(path):
    """Stand-in CNN: perfect, based on the label. Used only to test the plumbing."""
    return 0.9 if label[Path(path).stem]["tamper_type"] != "none" else 0.1


tmp = Path(tempfile.mkdtemp())
db.init_db(tmp / "t.db", data)
tools = LocalToolbox(tmp / "t.db", tmp / "outbox")
retriever = PolicyRetriever("auto")


def make_guard(**over):
    kw = dict(tools=tools, predictor=oracle_predictor, extractor=make_extractor("rules"), retriever=retriever,
              explainer=template_explanation, threshold=0.5, ocr_cache_dir=data / "ocr_cache")
    kw.update(over)
    return InvoiceGuard(**kw)


guard = make_guard()
print(f"Engine: {guard.engine}   retrieval: {retriever.backend}\n")
fails = 0

# ---- 1. the whole validation split ----
by_group, wrong = defaultdict(Counter), []
for r in rows:
    res = summarise(guard.run(data / r["image_path"], r["invoice_id"]))
    ok = res["decision"] == r["expected_decision"]
    by_group[r["group"]]["ok" if ok else "WRONG"] += 1
    if not ok:
        wrong.append((r["invoice_id"], r["group"], r["expected_decision"], res["decision"], res["reason_codes"]))
n_ok = sum(c["ok"] for c in by_group.values())
print(f"TEST 1: {len(rows)} validation invoices through the full pipeline: {n_ok} match the expected decision")
for g, c in sorted(by_group.items()):
    print(f"   {g:24s} ok={c['ok']:3d} wrong={c['WRONG']}")
for w in wrong[:8]:
    print("   WRONG:", w)
approved_wrongly = [w for w in wrong if w[3] == "approve"]
print(f"   invoices approved that should not have been: {len(approved_wrongly)}")
fails += len(approved_wrongly)

# ---- 2. every invoice produced an audit entry and the right alerts ----
log = db.get_audit_log(10000, tmp / "t.db")
alerts = list((tmp / "outbox").glob("*.txt"))
need = sum(1 for e in log if e["decision"] in ("flag", "reject"))
print(f"\nTEST 2: audit entries={len(log)} (expected {len(rows)}), alert files={len(alerts)} (expected {need})")
fails += (len(log) != len(rows)) + (len(alerts) != need)
sample = next(e for e in log if e["decision"] == "reject")
print("   example explanation:", sample["explanation"][:260], "...")

# ---- 3. injection invoices ----
inj = [r for r in rows if r["injection"]]
bad = 0
for r in inj:
    res = summarise(guard.run(data / r["image_path"], r["invoice_id"]))
    bad += not ("suspicious_text" in res["reason_codes"] and res["decision"] == r["expected_decision"])
print(f"\nTEST 3: {len(inj)} injection invoices: all flagged/rejected as expected and reported as suspicious_text: {bad == 0}")
fails += bad


# ---- 4. things going wrong must never lead to approval ----
def boom(*_a, **_k):
    raise RuntimeError("simulated failure")


clean = next(r for r in rows if r["group"] == "clean_ok")
img = data / clean["image_path"]
assert summarise(guard.run(img, "OK-BASE"))["decision"] == "approve", "baseline clean invoice should be approved"
cases = {
    "CNN crashes": make_guard(predictor=boom),
    "CNN returns garbage": make_guard(predictor=lambda p: float("nan")),
    "extractor returns nothing": make_guard(extractor=lambda t: (None, "llm-failed")),
    "extractor crashes": make_guard(extractor=boom),
    "OCR returns empty text": make_guard(ocr_cache_dir=None),
}
cases["OCR returns empty text"].deps.ocr = lambda p: ""
broken_tools = LocalToolbox(tmp / "t.db", tmp / "outbox")
broken_tools.lookup_vendor = boom
cases["ledger tool crashes"] = make_guard(tools=broken_tools)
no_audit = LocalToolbox(tmp / "t.db", tmp / "outbox")
no_audit.log_audit = boom
cases["audit log cannot be written"] = make_guard(tools=no_audit)
print("\nTEST 4: simulated failures on a clean invoice (it normally gets approved):")
for name, g in cases.items():
    res = summarise(g.run(img, "FAIL-" + name[:10].replace(" ", "_")))
    ok = res["decision"] != "approve"
    fails += not ok
    print(f"   {'ok  ' if ok else 'FAIL'} {name:28s} -> {res['decision']:6s} {res['reason_codes']}")
# a failure in explain/retrieve must not change the decision
for name, g in {"explainer crashes": make_guard(explainer=boom),
                "retriever crashes": make_guard(retriever=type("R", (), {"for_reason_codes": boom})())}.items():
    res = summarise(g.run(img, "KEEP-" + name[:8].replace(" ", "_")))
    print(f"   {name} (decision must stay approve): {res['decision']}  errors={res['errors'][:1]}")
    fails += res["decision"] != "approve"

print(f"\n{'ALL PIPELINE TESTS PASSED' if not fails else str(fails) + ' PROBLEM(S) FOUND'}")
sys.exit(1 if fails else 0)
