"""Fill the 'Results' block of README.md from your REAL evaluation results (eval/results/).

Usage (inside eval/, after injection_test.py and run_eval.py):   python update_readme.py
Refuses to run on testing output (simulated CNN). Options: --readme PATH  --results DIR
"""
import argparse
import json
import sys
from pathlib import Path

from metrics import injection_metrics, pct

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--readme", default=str(ROOT / "README.md"))
ap.add_argument("--results", default=str(ROOT / "eval" / "results"))
a = ap.parse_args()

res = Path(a.results)
if not (res / "results.json").exists():
    sys.exit(f"No {res / 'results.json'}. Run run_eval.py first.")
r = json.loads((res / "results.json").read_text())
if "SIMULATED" in str(r["meta"].get("CNN", "")):
    sys.exit("These results came from a simulated CNN (testing run). Run run_eval.py with the real model.")

d, b, t, e = r["full"], r["baseline"], r["tamper"], r["extraction"]
tp, fn, fp, tn = t["tp"], t["fn"], t["fp"], t["tn"]
L = [f"**Test set** ({r['meta']['Split']}), CNN threshold {r['meta']['Tamper threshold']}, extraction: {r['meta']['Extraction']}, "
     f"run on {r['meta']['Date']}.", "",
     "| Measure | Result |", "|---|---|",
     f"| Decision matches the expected one | {pct(d['accuracy'])} |",
     f"| **False-approve rate** (should not be approved, but was) | **{pct(d['false_approve_rate'])}** ({d['false_approve_count']} of {d['false_approve_of']}) |",
     f"| False-flag rate (clean invoice not approved) | {pct(d['false_flag_rate'])} ({d['false_flag_count']} of {d['false_flag_of']}) |",
     f"| Forgeries caught by the CNN | {pct(t['recall'])} ({tp} of {tp + fn}) |",
     f"| Clean invoices wrongly flagged by the CNN | {pct(t['false_alarm_rate'])} ({fp} of {fp + tn}) |",
     f"| All six fields extracted correctly | {pct(e['all_six'])} |",
     f"| Same pipeline **without** the image check: false-approve rate | {pct(b['false_approve_rate'])} ({b['false_approve_count']} of {b['false_approve_of']}) |"]
inj = res / "injection.json"
if inj.exists():
    i = injection_metrics(json.loads(inj.read_text()))
    L.append(f"| Prompt-injection invoices approved | {i['approved']} of {i['n']} (all {i['decision_as_expected']} handled as expected) |")
L += ["", "Full tables, the failure list and the limitations are in [`eval/results/results.md`](eval/results/results.md)."]

readme = Path(a.readme)
text = readme.read_text()
s, en = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"
if s not in text or en not in text:
    sys.exit("README.md has no RESULTS markers.")
readme.write_text(text[:text.index(s) + len(s)] + "\n" + "\n".join(L) + "\n" + text[text.index(en):])
print("README.md results updated from", res)
