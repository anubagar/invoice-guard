"""Day 9: the main evaluation. Runs the full system and the 'no image check' baseline on the test split.

Usage (inside eval/, venv active):
    python run_eval.py                       # real CNN, rules extraction, template explanations (no Gemini quota)
    python run_eval.py --limit 20            # quick trial
    python run_eval.py --tools mcp           # tools over MCP
    python run_eval.py --extractor llm+rules --limit 15     # a small Gemini sample (quota!)
    python run_eval.py --predictor oracle --split val       # TESTING ONLY: simulated CNN, output goes to results_testing/

Writes results/results.md (for the report), results/results.json and results/per_invoice.csv.
The first run OCRs the test invoices (a few seconds each); later runs use the cache.
"""
import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from common import ROOT, load_labels, make_guard, make_tools, run_all
from metrics import build_report, decision_metrics, extraction_metrics, tamper_metrics
from graph import read_threshold

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(ROOT / "data"))
ap.add_argument("--split", default="test")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--tools", choices=("local", "mcp"), default="local")
ap.add_argument("--extractor", choices=("rules", "llm+rules", "llm"), default="rules")
ap.add_argument("--explain", choices=("template", "llm"), default="template")
ap.add_argument("--predictor", choices=("keras", "oracle"), default="keras")
ap.add_argument("--out", default=None)
a = ap.parse_args()

testing = a.predictor == "oracle"
out = Path(a.out or (ROOT / "eval" / ("results_testing" if testing else "results")))
out.mkdir(parents=True, exist_ok=True)
labels = load_labels(a.data)
subset = [r for r in labels if r["split"] == a.split]
if a.limit:
    subset = subset[: a.limit]
threshold = read_threshold()
if testing:
    print("!! predictor=oracle: the CNN is SIMULATED from the labels. These results are for testing the scripts only.\n")
print(f"Evaluating {len(subset)} {a.split} invoices | threshold {threshold} | extractor {a.extractor} | tools {a.tools}\n")

tools = make_tools(a.tools, a.data, "full")
full = run_all(make_guard(a.data, labels, tools, a.extractor, a.explain, a.predictor), a.data, subset, threshold, "full")
tools.close()

base_tools = make_tools("local", a.data, "baseline")
base = run_all(make_guard(a.data, labels, base_tools, a.extractor, "template", "none"), a.data, subset, threshold, "baseline")

meta = {"Date": datetime.now().strftime("%Y-%m-%d %H:%M"), "Split": f"{a.split} ({len(subset)} invoices)",
        "Tamper threshold": threshold, "Extraction": a.extractor, "Explanations": a.explain, "Tools": a.tools,
        "CNN": "SIMULATED (testing only)" if testing else "trained Keras model (cnn/model.keras)"}
title = "Invoice Guard evaluation" + (" (TESTING RUN, NOT REAL RESULTS)" if testing else "")

inj_file = out / "injection.json"
inj_rows = json.loads(inj_file.read_text()) if inj_file.exists() else None
(out / "results.md").write_text(build_report(title, meta, full, base, inj_rows))
(out / "results.json").write_text(json.dumps({"meta": meta, "full": decision_metrics(full), "tamper": tamper_metrics(full),
                                              "extraction": extraction_metrics(full), "baseline": decision_metrics(base)},
                                             indent=2, default=str))
with open(out / "per_invoice.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["invoice_id", "group", "expected", "got", "reason_codes", "tamper_score", "extraction_source", "errors"])
    for r in full:
        w.writerow([r["invoice_id"], r["group"], r["expected"], r["got"], ";".join(r["reason_codes"]),
                    r["tamper_score"], r["extraction_source"], r["errors"]])

d, b = decision_metrics(full), decision_metrics(base)
print(f"\nDecision accuracy: {d['accuracy']:.1%}   false-approve: {d['false_approve_count']}/{d['false_approve_of']}"
      f"   false-flag: {d['false_flag_count']}/{d['false_flag_of']}")
print(f"Baseline (no image check): accuracy {b['accuracy']:.1%}   false-approve: {b['false_approve_count']}/{b['false_approve_of']}")
print(f"\nReport written to {out / 'results.md'}")
