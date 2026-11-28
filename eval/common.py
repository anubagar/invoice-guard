"""Shared set-up for the evaluation scripts."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "agent"))
import _paths  # noqa: E402,F401
import db  # noqa: E402
from explain import template_explanation  # noqa: E402
from graph import InvoiceGuard, make_extractor, make_predictor, read_threshold  # noqa: E402
from metrics import FIELDS, field_ok  # noqa: E402
from retriever import PolicyRetriever  # noqa: E402


def load_labels(data):
    return [json.loads(l) for l in open(Path(data) / "labels.jsonl")]


def make_tools(kind, data, tag):
    """Evaluation uses its own database and outbox so the interface's audit log stays clean."""
    eval_db = Path(data) / f"eval_{tag}.db"
    outbox = Path(data).parent / "outbox_eval" / tag
    if eval_db.exists():
        eval_db.unlink()
    db.init_db(eval_db, data)
    if kind == "mcp":
        os.environ["INVOICE_GUARD_DB"] = str(eval_db)        # the MCP servers read this
        os.environ["INVOICE_GUARD_OUTBOX"] = str(outbox)
        from tools import McpToolbox
        return McpToolbox()
    from tools import LocalToolbox
    return LocalToolbox(eval_db, outbox)


def make_guard(data, labels, tools, extractor="rules", explain="template", predictor="keras", retriever=None):
    by_id = {r["invoice_id"]: r for r in labels}
    if predictor == "keras":
        pred = make_predictor()
    elif predictor == "none":
        pred = lambda p: 0.0                                       # baseline: no image inspection  # noqa: E731
    else:                                                          # 'oracle': TESTING ONLY
        pred = lambda p: 0.9 if by_id[Path(p).stem]["tamper_type"] != "none" else 0.1  # noqa: E731
    explainer = template_explanation
    if explain == "llm":
        from explain import GeminiExplainer
        explainer = GeminiExplainer()
    return InvoiceGuard(tools=tools, predictor=pred, extractor=make_extractor(extractor),
                        retriever=retriever or PolicyRetriever("auto"), explainer=explainer,
                        ocr_cache_dir=Path(data) / "ocr_cache")


def result_row(label, state, threshold):
    r = state.get("decision_result") or {}
    fields = state.get("fields")
    return {
        "invoice_id": label["invoice_id"], "split": label["split"], "group": label["group"],
        "tamper_type": label["tamper_type"], "hard_case": label["hard_case"],
        "compliance_defect": label["compliance_defect"], "injection": label["injection"],
        "expected": label["expected_decision"], "got": r.get("decision", "flag"),
        "reason_codes": r.get("reason_codes", ["processing_error"]),
        "tamper_score": state.get("tamper_score"), "threshold": threshold,
        "fields_ok": None if not fields else {f: field_ok(f, fields.get(f), label["fields"][f]) for f in FIELDS},
        "extraction_source": state.get("extraction_source"), "errors": "; ".join(state.get("errors", [])),
    }


def run_all(guard, data, labels_subset, threshold, tag):
    rows = []
    for i, lab in enumerate(labels_subset, 1):
        state = guard.run(Path(data) / lab["image_path"], lab["invoice_id"])
        rows.append(result_row(lab, state, threshold))
        if i % 20 == 0:
            print(f"  [{tag}] {i}/{len(labels_subset)}")
    return rows
