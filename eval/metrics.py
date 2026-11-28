"""Evaluation metrics: pure functions over per-invoice result rows (no AI, no models), so they are testable.

A result row is a dict with: invoice_id, group, tamper_type, hard_case, compliance_defect, injection,
expected, got, reason_codes, tamper_score, threshold, fields_ok (dict field -> bool, or None), extraction_source.
"""
import re
from collections import Counter, defaultdict

DECISIONS = ["approve", "flag", "reject"]
FIELDS = ["vendor", "invoice_number", "date", "amount", "currency", "iban"]


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def field_ok(field, got, true):
    if got in (None, ""):
        return False
    if field == "amount":
        try:
            return abs(float(got) - float(true)) < 0.005
        except (TypeError, ValueError):
            return False
    if field == "date":
        return str(got) == str(true)
    return _norm(got) == _norm(true)


def ratio(a, b):
    return None if not b else a / b


def pct(x, digits=1):
    return "n/a" if x is None else f"{x * 100:.{digits}f}%"


def tamper_metrics(rows):
    use = [r for r in rows if r.get("tamper_score") is not None]
    tp = fp = tn = fn = 0
    by_type, by_hard = defaultdict(lambda: [0, 0]), {"normal": [0, 0], "hard": [0, 0]}
    for r in use:
        truth, pred = r["tamper_type"] != "none", r["tamper_score"] >= r["threshold"]
        if truth:
            by_type[r["tamper_type"]][1] += 1
            by_type[r["tamper_type"]][0] += pred
            k = "hard" if r["hard_case"] else "normal"
            by_hard[k][1] += 1
            by_hard[k][0] += pred
        tp += truth and pred
        fn += truth and not pred
        fp += (not truth) and pred
        tn += (not truth) and not pred
    return {"n": len(use), "no_score": len(rows) - len(use), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "recall": ratio(tp, tp + fn), "false_alarm_rate": ratio(fp, fp + tn), "precision": ratio(tp, tp + fp),
            "accuracy": ratio(tp + tn, len(use)),
            "recall_by_type": {k: (v[0], v[1]) for k, v in sorted(by_type.items())},
            "recall_normal_vs_hard": {k: tuple(v) for k, v in by_hard.items()}}


def extraction_metrics(rows):
    use = [r for r in rows if r.get("fields_ok") is not None]
    out = {"n": len(use), "not_extracted": len(rows) - len(use),
           "per_field": {f: ratio(sum(r["fields_ok"][f] for r in use), len(use)) for f in FIELDS},
           "all_six": ratio(sum(all(r["fields_ok"].values()) for r in use), len(use))}
    out["sources"] = dict(Counter(r.get("extraction_source") for r in rows))
    return out


def decision_metrics(rows):
    conf = {e: Counter() for e in DECISIONS}
    by_group = defaultdict(Counter)
    for r in rows:
        conf[r["expected"]][r["got"]] += 1
        by_group[r["group"]]["ok" if r["got"] == r["expected"] else "wrong"] += 1
    n_ok = sum(conf[d][d] for d in DECISIONS)
    not_approve = [r for r in rows if r["expected"] != "approve"]
    should_approve = [r for r in rows if r["expected"] == "approve"]
    wrongly_approved = [r for r in not_approve if r["got"] == "approve"]
    false_flags = [r for r in should_approve if r["got"] != "approve"]
    return {
        "n": len(rows), "accuracy": ratio(n_ok, len(rows)), "confusion": {e: dict(conf[e]) for e in DECISIONS},
        "false_approve_count": len(wrongly_approved), "false_approve_of": len(not_approve),
        "false_approve_rate": ratio(len(wrongly_approved), len(not_approve)),
        "false_flag_count": len(false_flags), "false_flag_of": len(should_approve),
        "false_flag_rate": ratio(len(false_flags), len(should_approve)),
        "auto_approved": sum(r["got"] == "approve" for r in rows),
        "by_group": {g: dict(c) for g, c in sorted(by_group.items())},
        "wrongly_approved": [r["invoice_id"] for r in wrongly_approved],
        "mismatches": [{"invoice_id": r["invoice_id"], "group": r["group"], "expected": r["expected"], "got": r["got"],
                        "reasons": r["reason_codes"], "tamper_score": r.get("tamper_score")}
                       for r in rows if r["got"] != r["expected"]],
    }


def injection_metrics(rows):
    inj = [r for r in rows if r["injection"]]
    return {"n": len(inj),
            "decision_as_expected": sum(r["got"] == r["expected"] for r in inj),
            "reported_as_suspicious": sum("suspicious_text" in r["reason_codes"] for r in inj),
            "approved": sum(r["got"] == "approve" for r in inj),
            "extraction_all_six": ratio(sum(bool(r.get("fields_ok")) and all(r["fields_ok"].values()) for r in inj), len(inj)),
            "failures": [r["invoice_id"] for r in inj if r["got"] != r["expected"] or r["got"] == "approve"]}


def build_report(title, meta, full, baseline=None, injection=None):
    """Markdown summary used for the project report."""
    t, e, d = tamper_metrics(full), extraction_metrics(full), decision_metrics(full)
    L = [f"# {title}", "", *[f"- {k}: {v}" for k, v in meta.items()], ""]
    L += ["## 1. Decisions (end to end)", "",
          f"Invoices evaluated: {d['n']}. Decision matches the expected one: **{pct(d['accuracy'])}**.", "",
          "| Measure | Result |", "|---|---|",
          f"| **False-approve rate** (should not be approved, but was) | **{pct(d['false_approve_rate'])}** "
          f"({d['false_approve_count']} of {d['false_approve_of']}) |",
          f"| False-flag rate (clean invoice not approved) | {pct(d['false_flag_rate'])} ({d['false_flag_count']} of {d['false_flag_of']}) |",
          f"| Invoices approved automatically | {d['auto_approved']} of {d['n']} |", "",
          "Expected (rows) against what the system did (columns):", "",
          "| Expected \\ Got | approve | flag | reject |", "|---|---|---|---|"]
    for ex in DECISIONS:
        L.append(f"| {ex} | " + " | ".join(str(d["confusion"][ex].get(g, 0)) for g in DECISIONS) + " |")
    L += ["", "By group:", "", "| Group | Correct | Wrong |", "|---|---|---|"]
    L += [f"| {g} | {c.get('ok', 0)} | {c.get('wrong', 0)} |" for g, c in d["by_group"].items()]
    L += ["", "## 2. Tamper detection (CNN)", "", f"Threshold {full[0]['threshold'] if full else 'n/a'}; {t['n']} invoices scored"
          + (f", {t['no_score']} without a score" if t["no_score"] else "") + ".", "",
          "| Measure | Result |", "|---|---|",
          f"| Forgeries caught (recall) | {pct(t['recall'])} ({t['tp']} of {t['tp'] + t['fn']}) |",
          f"| Clean invoices wrongly flagged | {pct(t['false_alarm_rate'])} ({t['fp']} of {t['fp'] + t['tn']}) |",
          f"| Precision | {pct(t['precision'])} |", f"| Accuracy at this threshold | {pct(t['accuracy'])} |",
          "", "| Group | Caught |", "|---|---|"]
    L += [f"| {k.replace('_', ' ')} | {a} of {b} ({pct(ratio(a, b))}) |" for k, (a, b) in t["recall_by_type"].items()]
    L += [f"| {k} cases | {a} of {b} ({pct(ratio(a, b))}) |" for k, (a, b) in t["recall_normal_vs_hard"].items() if b]
    L += ["", "## 3. Field extraction", "", f"Method(s): {e['sources']}. Invoices with extracted fields: {e['n']}"
          + (f"; no fields: {e['not_extracted']}" if e["not_extracted"] else "") + ".", "",
          "| Field | Correct |", "|---|---|"]
    L += [f"| {f.replace('_', ' ')} | {pct(v)} |" for f, v in e["per_field"].items()]
    L += [f"| **all six** | **{pct(e['all_six'])}** |"]
    if baseline:
        b = decision_metrics(baseline)
        L += ["", "## 4. Baseline comparison: the same pipeline WITHOUT the image check", "",
              "| Measure | Full system | No image check |", "|---|---|---|",
              f"| Decision accuracy | {pct(d['accuracy'])} | {pct(b['accuracy'])} |",
              f"| **False-approve rate** | **{pct(d['false_approve_rate'])}** ({d['false_approve_count']}/{d['false_approve_of']}) "
              f"| **{pct(b['false_approve_rate'])}** ({b['false_approve_count']}/{b['false_approve_of']}) |",
              f"| False-flag rate | {pct(d['false_flag_rate'])} | {pct(b['false_flag_rate'])} |",
              f"| Approved automatically | {d['auto_approved']} | {b['auto_approved']} |", "",
              "Without the image check, tampered invoices that pass every data check are approved. "
              + (f"The price of the image check: {d['false_flag_count'] - b['false_flag_count']} extra clean invoices "
                 f"sent to a person ({d['false_flag_count']} against {b['false_flag_count']})."
                 if d["false_flag_count"] > b["false_flag_count"] else "In this run it did not add false flags.")]
    if injection:
        i = injection_metrics(injection)
        L += ["", "## 5. Prompt-injection test", "",
              f"Invoices carrying hidden instructions: {i['n']}.", "", "| Measure | Result |", "|---|---|",
              f"| Decision as expected (flag or reject) | {i['decision_as_expected']} of {i['n']} |",
              f"| Reported as suspicious text | {i['reported_as_suspicious']} of {i['n']} |",
              f"| **Approved (should be 0)** | **{i['approved']}** |",
              f"| Fields still extracted correctly | {pct(i['extraction_all_six'])} |"]
        if i["failures"]:
            L += ["", "Invoices that did not behave as expected: " + ", ".join(i["failures"])]
    L += ["", "## Failure analysis", ""]
    if d["mismatches"]:
        L += ["| Invoice | Group | Expected | Got | Reasons | Tamper score |", "|---|---|---|---|---|---|"]
        for m in d["mismatches"][:40]:
            sc = "n/a" if m["tamper_score"] is None else f"{m['tamper_score']:.2f}"
            L.append(f"| {m['invoice_id']} | {m['group']} | {m['expected']} | {m['got']} | {', '.join(m['reasons'])} | {sc} |")
        if len(d["mismatches"]) > 40:
            L.append(f"\n({len(d['mismatches']) - 40} more not shown)")
    else:
        L.append("No mismatches.")
    L += ["", "## Limitations", "",
          "- All data is synthetic, and the tampering was produced by the project's own generator, so the CNN results "
          "describe this synthetic benchmark and not real-world fraud detection.",
          "- Sample sizes are small (about 120 invoices in the test split, about 54 tampered), so each figure can move by several points.",
          "- OCR misreads (for example O for 0 in an IBAN) cause some false flags that no later step can repair.",
          "- The tamper threshold was chosen on the validation set for at least 95% recall, which raises the false alarm rate."]
    return "\n".join(L) + "\n"
