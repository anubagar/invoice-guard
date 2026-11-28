"""Everything the interface needs that is not drawing widgets (so it can be tested without Streamlit)."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
TOTALS_BBOX = (540, 1050, 1180, 1370)       # same region the CNN inspects (generator/drawing.py)

# (label, reason code that means FAIL, kind)   kind: 'dep' = needs a known vendor to be run
CHECKS = [
    ("Document looks untampered (image check)", "tamper_suspected", "tamper"),
    ("Extracted values found in the document text", "extraction_mismatch", "extract"),
    ("Vendor is in the master list", "unknown_vendor", ""),
    ("Invoice number not already paid", "duplicate_invoice", "dep"),
    ("IBAN passes validation", "invalid_iban", ""),
    ("IBAN matches the vendor's registered account", "iban_mismatch", "dep"),
    ("Amount within the approval limit", "over_limit", "dep"),
    ("Invoice date not in the future", "future_date", ""),
    ("No instructions hidden in the text", "suspicious_text", ""),
]
BADGE = {"approve": ("success", "APPROVE"), "flag": ("warning", "FLAG FOR HUMAN REVIEW"), "reject": ("error", "REJECT")}
HUMAN_CHOICES = {
    "Accept the system's decision": None,
    "Override: approve": "approve",
    "Override: send to review (flag)": "flag",
    "Override: reject": "reject",
}


def check_rows(state):
    """One row per check: Pass / FAIL / Not run, with a short detail. Built from the agent's final state."""
    r = state.get("decision_result") or {}
    codes = set(r.get("reason_codes", []))
    details = (state.get("check_result") or {}).get("details", {})
    fields = state.get("fields")
    score = state.get("tamper_score")
    rows = []
    for label, code, kind in CHECKS:
        if kind == "tamper" and score is None:
            status, detail = "Not run", "the image check did not produce a score"
        elif kind == "extract" and state.get("extraction_ok") is None:
            status, detail = "Not run", "no fields were extracted"
        elif kind == "dep" and (not fields or "unknown_vendor" in codes):
            status, detail = "Not run", "needs a known vendor"
        elif code in codes:
            status = "FAIL"
            detail = details.get(code, "")
            if code == "tamper_suspected":
                detail = f"score {score:.2f} is at or above the threshold {r.get('threshold')}"
            if code == "extraction_mismatch" and not detail:
                detail = "; ".join(f"{f['field']}: {f['reason']}" for f in state.get("extraction_notes", []))
            if code == "suspicious_text":
                detail = "; ".join(state.get("suspicious", []))[:150]
        else:
            status, detail = "Pass", ""
        rows.append({"Check": label, "Result": status, "Detail": detail})
    if "processing_error" in codes:
        rows.append({"Check": "All processing steps completed", "Result": "FAIL",
                     "Detail": "; ".join(state.get("errors", [])) or "an input was missing"})
    return rows


def decision_badge(decision):
    return BADGE.get(decision, ("warning", str(decision).upper()))


def fields_rows(fields):
    if not fields:
        return []
    names = {"vendor": "Vendor", "invoice_number": "Invoice number", "date": "Date", "amount": "Amount",
             "currency": "Currency", "iban": "IBAN"}
    return [{"Field": names[k], "Value": "" if fields.get(k) is None else str(fields[k])} for k in names]


def image_with_totals_box(path):
    """The invoice with the region the CNN inspects outlined in red."""
    img = Image.open(path).convert("RGB")
    ImageDraw.Draw(img).rectangle(TOTALS_BBOX, outline=(220, 30, 30), width=6)
    return img


def save_upload(data: bytes, suffix, folder):
    """Save an uploaded file under a name made from its content, so the OCR cache can never serve stale text."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = "UPLOAD-" + hashlib.sha1(data).hexdigest()[:10]
    path = folder / f"{name}{suffix or '.jpg'}"
    path.write_bytes(data)
    return path, name


def load_samples(data_dir, split):
    rows = [json.loads(l) for l in open(Path(data_dir) / "labels.jsonl")]
    return [r for r in rows if r["split"] == split]


def sample_label(r):
    return f"{r['invoice_id']}  ({r['group'].replace('_', ' ')})"


def load_json(path):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else None


def metrics_summary(root=ROOT):
    """CNN validation metrics and any evaluation results that exist, as simple tables."""
    out = {"cnn": [], "threshold": None, "by_type": [], "extra": []}
    m = load_json(Path(root) / "cnn" / "metrics_val.json")
    t = load_json(Path(root) / "cnn" / "threshold.json")
    if t:
        out["threshold"] = t.get("threshold")
    if m:
        out["cnn"] = [
            {"Measure": "Forgeries caught (recall)", "Value": f"{m['recall_tampered']:.1%}"},
            {"Measure": "Clean invoices wrongly flagged", "Value": f"{m['false_alarm_rate_on_clean']:.1%}"},
            {"Measure": "Precision when it says 'tampered'", "Value": f"{m['precision_tampered']:.1%}"},
            {"Measure": "Accuracy at this threshold", "Value": f"{m['accuracy']:.1%}"},
        ]
        out["by_type"] = [{"Tampering type": k.replace("_", " "), "Caught": f"{v:.1%}"}
                          for k, v in m.get("recall_by_type", {}).items()]
    ev = Path(root) / "eval" / "results"
    if ev.exists():
        out["extra"] = sorted(p.name for p in ev.glob("*") if p.is_file())
    return out
