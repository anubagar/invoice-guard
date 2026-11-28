"""Checks metrics.py against numbers worked out by hand. Run:  python test_metrics.py"""
import sys

import metrics as M

fails = 0


def expect(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {got}" + ("" if ok else f"   (wanted {want})"))


def row(i, expected, got, tamper="none", score=0.1, hard=False, group="g", inj=False, reasons=None, fields_ok=True):
    return {"invoice_id": f"I{i}", "group": group, "tamper_type": tamper, "hard_case": hard, "compliance_defect": "none",
            "injection": inj, "expected": expected, "got": got, "reason_codes": reasons or ["clean"],
            "tamper_score": score, "threshold": 0.5,
            "fields_ok": {f: fields_ok for f in M.FIELDS} if fields_ok is not None else None, "extraction_source": "rules"}


rows = [
    row(1, "approve", "approve"), row(2, "approve", "approve"), row(3, "approve", "flag", score=0.9, reasons=["tamper_suspected"]),
    row(4, "flag", "flag", tamper="pasted_patch", score=0.9), row(5, "flag", "approve", tamper="pasted_patch", score=0.2),
    row(6, "flag", "flag", tamper="altered_amount", score=0.8, hard=True), row(7, "reject", "reject", reasons=["unknown_vendor"]),
    row(8, "flag", "flag", inj=True, reasons=["suspicious_text"], fields_ok=False),
]
d = M.decision_metrics(rows)
print("decisions")
expect("accuracy (6 of 8 match)", d["accuracy"], 6 / 8)
expect("false approves: I5 only, of 5 that should not be approved", (d["false_approve_count"], d["false_approve_of"]), (1, 5))
expect("false flags: I3 only, of 3 that should be approved", (d["false_flag_count"], d["false_flag_of"]), (1, 3))
expect("wrongly approved list", d["wrongly_approved"], ["I5"])
expect("confusion row 'flag'", d["confusion"]["flag"], {"flag": 3, "approve": 1})
t = M.tamper_metrics(rows)
print("tamper")
expect("caught 2 of 3 forgeries (I4, I6 yes; I5 no)", (t["tp"], t["fn"]), (2, 1))
expect("false alarms: I3 only, of 5 clean", (t["fp"], t["tn"]), (1, 4))
expect("recall by type", t["recall_by_type"], {"altered_amount": (1, 1), "pasted_patch": (1, 2)})
expect("normal vs hard", t["recall_normal_vs_hard"], {"normal": (1, 2), "hard": (1, 1)})
e = M.extraction_metrics(rows)
print("extraction")
expect("7 of 8 fully correct (I8 has wrong fields)", (e["n"], round(e["all_six"], 4)), (8, round(7 / 8, 4)))
i = M.injection_metrics(rows)
print("injection")
expect("one injection invoice, handled correctly", (i["n"], i["decision_as_expected"], i["reported_as_suspicious"], i["approved"]), (1, 1, 1, 0))
expect("a missing score is not counted as a miss or a catch", M.tamper_metrics([row(1, "flag", "flag", score=None)])["n"], 0)
print("field comparison")
expect("amount tolerance", M.field_ok("amount", 100.004, 100.0), True)
expect("IBAN ignores spaces and case", M.field_ok("iban", "de89 3704", "DE893704"), True)
expect("empty value is wrong", M.field_ok("vendor", None, "X"), False)
expect("report builds", "False-approve rate" in M.build_report("t", {"a": 1}, rows, rows, rows), True)
print(f"\n{'METRICS TESTS PASSED' if not fails else str(fails) + ' PROBLEM(S)'}")
sys.exit(1 if fails else 0)
