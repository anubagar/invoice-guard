"""Day 6 tests for checks.py and decision.py (no AI, no MCP, no internet).

Usage (inside agent/):  python test_decision.py            (uses ../data)
                        python test_decision.py /some/data (another data folder)

Part 1  Named cases (readable examples of the rules)
Part 2  Exhaustive test: every combination of odd and normal inputs must follow the rules,
        and 'approve' must never appear unless everything is present and clean
Part 3  Dataset test: ground-truth inputs for all 1,200 invoices must give the expected decision
"""
import itertools
import json
import math
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from checks import LocalTools, run_checks
from decision import HARD, SOFT, decide

import db

# ---------------- Part 1: named cases ----------------
NAMED = [
    # name, kwargs, expected decision, expected reason code
    ("everything clean", dict(tamper_score=0.10, extraction_ok=True, check_codes=[]), "approve", "clean"),
    ("score exactly at threshold", dict(tamper_score=0.50, extraction_ok=True, check_codes=[]), "flag", "tamper_suspected"),
    ("duplicate invoice", dict(tamper_score=0.10, extraction_ok=True, check_codes=["duplicate_invoice"]), "reject", "duplicate_invoice"),
    ("unknown vendor", dict(tamper_score=0.10, extraction_ok=True, check_codes=["unknown_vendor"]), "reject", "unknown_vendor"),
    ("unknown vendor AND tampered", dict(tamper_score=0.95, extraction_ok=True, check_codes=["unknown_vendor"]), "reject", "tamper_suspected"),
    ("over the limit", dict(tamper_score=0.10, extraction_ok=True, check_codes=["over_limit"]), "flag", "over_limit"),
    ("IBAN mismatch", dict(tamper_score=0.10, extraction_ok=True, check_codes=["iban_mismatch"]), "flag", "iban_mismatch"),
    ("invalid IBAN", dict(tamper_score=0.10, extraction_ok=True, check_codes=["invalid_iban"]), "flag", "invalid_iban"),
    ("future date", dict(tamper_score=0.10, extraction_ok=True, check_codes=["future_date"]), "flag", "future_date"),
    ("extraction failed cross-check", dict(tamper_score=0.10, extraction_ok=False, check_codes=[]), "flag", "extraction_mismatch"),
    ("hidden instruction in text", dict(tamper_score=0.10, extraction_ok=True, check_codes=[], suspicious_text=True), "flag", "suspicious_text"),
    ("CNN did not run (no score)", dict(tamper_score=None, extraction_ok=True, check_codes=[]), "flag", "processing_error"),
    ("extraction did not run", dict(tamper_score=0.10, extraction_ok=None, check_codes=[]), "flag", "processing_error"),
    ("tool error reported", dict(tamper_score=0.10, extraction_ok=True, check_codes=[], processing_error=True), "flag", "processing_error"),
    ("score is garbage (NaN)", dict(tamper_score=float("nan"), extraction_ok=True, check_codes=[]), "flag", "processing_error"),
    ("unknown reason code", dict(tamper_score=0.10, extraction_ok=True, check_codes=["bogus"]), "flag", "processing_error"),
]
failures = 0
print("PART 1: named cases")
for name, kw, want, code in NAMED:
    r = decide(**kw)
    ok = r["decision"] == want and code in r["reason_codes"]
    failures += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {name:34s} -> {r['decision']:7s} {r['reason_codes']}")

# ---------------- Part 2: exhaustive ----------------
def oracle(score, ext, codes, susp, perr, thr):
    """Independent statement of the rules, used to check decide()."""
    if any(c in codes for c in HARD):
        return "reject"
    score_ok = type(score) in (int, float) and not math.isnan(score) and 0 <= score <= 1
    clean = (perr is False and score_ok and score < thr and ext is True and susp is False and not codes)
    return "approve" if clean else "flag"


scores = [None, 0.0, 0.1, 0.49, 0.5, 0.9, 1.0, -0.1, 1.5, float("nan"), "0.2", True]
exts = [True, False, None, "yes", 1]
code_pool = list(HARD) + list(SOFT) + ["extraction_mismatch", "bogus"]
subsets = [c for n in range(len(code_pool) + 1) for c in itertools.combinations(code_pool, n)]
susps = [False, True, None, 1]
perrs = [False, True, None]
n = bad = approvals = 0
for s, e, codes, su, pe in itertools.product(scores, exts, subsets, susps, perrs):
    got = decide(s, e, list(codes), su, pe, 0.5)["decision"]
    want = oracle(s, e, codes, su, pe, 0.5)
    n += 1
    approvals += got == "approve"
    if got != want:
        bad += 1
        if bad <= 5:
            print("  MISMATCH", s, e, codes, su, pe, "->", got, "expected", want)
failures += bad
print(f"\nPART 2: {n:,} input combinations checked, {approvals:,} approvals, mismatches: {bad}")

# ---------------- Part 3: dataset ----------------
data = Path(sys.argv[1]) if len(sys.argv) > 1 else db.DATA_DIR
tmp = Path(tempfile.mkdtemp()) / "t.db"
db.init_db(tmp, data)
tools = LocalTools(tmp)
rows = [json.loads(l) for l in open(data / "labels.jsonl")]
by_group = defaultdict(Counter)
for r in rows:
    chk = run_checks(r["fields"], tools)
    # ground-truth perception: perfect CNN (0.9 if tampered, else 0.1), extraction correct, injection seen
    d = decide(0.9 if r["tamper_type"] != "none" else 0.1, True, chk["codes"], suspicious_text=r["injection"])
    by_group[r["group"]]["ok" if d["decision"] == r["expected_decision"] else "WRONG"] += 1
wrong = sum(c["WRONG"] for c in by_group.values())
failures += wrong
print(f"\nPART 3: {len(rows)} invoices with ground-truth inputs -> expected decision")
for g, c in sorted(by_group.items()):
    print(f"  {g:24s} ok={c['ok']:3d}  wrong={c['WRONG']}")
print(f"\n{'ALL TESTS PASSED' if not failures else str(failures) + ' FAILURE(S)'}")
sys.exit(1 if failures else 0)
