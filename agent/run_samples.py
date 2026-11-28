"""Day 7 milestone: run ten invoices end to end through the agent.

Usage (inside agent/, venv active, GEMINI_API_KEY set for the llm options):

  python run_samples.py                                  # real CNN + Gemini + MCP servers  (the full system)
  python run_samples.py --tools local                    # same, but tools called directly (no MCP)
  python run_samples.py --extractor rules --explain template --tools local     # no Gemini needed
  python run_samples.py --n 40                           # a random 40 validation invoices instead of the ten
  python run_samples.py --predictor oracle               # TESTING ONLY: pretend the CNN is perfect

Writes the audit log to data/invoice_guard.db and mock alerts to outbox/.
"""
import argparse
import json
import random
from pathlib import Path

import _paths  # noqa: F401
from explain import template_explanation
from graph import InvoiceGuard, make_extractor, make_predictor, summarise
from retriever import PolicyRetriever

TEN = ["clean_ok", "clean_ok", "tamper_altered_amount", "tamper_pasted_patch", "tamper_stamp_shift",
       "duplicate", "unknown_vendor", "iban_mismatch", "over_limit", "injection"]

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(Path(__file__).resolve().parent.parent / "data"))
ap.add_argument("--tools", choices=("mcp", "local"), default="mcp")
ap.add_argument("--extractor", choices=("llm+rules", "llm", "rules"), default="llm+rules")
ap.add_argument("--explain", choices=("llm", "template"), default="llm")
ap.add_argument("--predictor", choices=("keras", "oracle"), default="keras")
ap.add_argument("--n", type=int, default=0, help="run N random validation invoices instead of the ten")
ap.add_argument("--split", default="val")
a = ap.parse_args()
data = Path(a.data)

rows = [json.loads(l) for l in open(data / "labels.jsonl")]
pool = [r for r in rows if r["split"] == a.split]
if a.n:
    random.Random(1).shuffle(pool)
    chosen = pool[: a.n]
else:
    chosen, used = [], set()
    for g in TEN:
        chosen.append(next(r for r in pool if r["group"] == g and r["invoice_id"] not in used))
        used.add(chosen[-1]["invoice_id"])
label = {r["invoice_id"]: r for r in rows}

import db  # noqa: E402
db.init_db(None, data)
if a.tools == "mcp":
    from tools import McpToolbox
    tools = McpToolbox()
else:
    from tools import LocalToolbox
    tools = LocalToolbox()

if a.predictor == "keras":
    predictor = make_predictor()
else:
    print("!! predictor=oracle: the CNN is simulated from the labels. Use only to test the plumbing.\n")
    predictor = lambda p: 0.9 if label[Path(p).stem]["tamper_type"] != "none" else 0.1  # noqa: E731

if a.explain == "llm":
    from explain import GeminiExplainer
    explainer = GeminiExplainer()
else:
    explainer = template_explanation

guard = InvoiceGuard(tools=tools, predictor=predictor, extractor=make_extractor(a.extractor),
                     retriever=PolicyRetriever("auto"), explainer=explainer, ocr_cache_dir=data / "ocr_cache")
print(f"Engine: {guard.engine} | tools: {a.tools} | extractor: {a.extractor} | explanations: {a.explain} "
      f"| tamper threshold: {guard.deps.threshold}\n")

ok = approved_wrongly = 0
for r in chosen:
    res = summarise(guard.run(data / r["image_path"], r["invoice_id"]))
    match = res["decision"] == r["expected_decision"]
    ok += match
    approved_wrongly += res["decision"] == "approve" and r["expected_decision"] != "approve"
    score = "n/a" if res["tamper_score"] is None else f"{res['tamper_score']:.2f}"
    print(f"{'ok  ' if match else 'DIFF'} {r['invoice_id']}  {r['group']:22s} expected={r['expected_decision']:7s} "
          f"got={res['decision']:7s} tamper={score}  {res['reason_codes']}")
    print(f"      {res['explanation']}")
    if res["errors"]:
        print(f"      errors: {res['errors']}")
print(f"\n{ok}/{len(chosen)} match the expected decision; wrongly approved: {approved_wrongly}; "
      f"audit entries are in data/invoice_guard.db, alerts in outbox/")
tools.close()
