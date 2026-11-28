"""The Invoice Guard agent: a LangGraph pipeline.

    read -> extract -> inspect -> check -> decide -> retrieve -> explain -> record

Every step is an ordinary Python function (build_nodes). LangGraph wires them into a graph; if LangGraph is
not installed the same functions run in the same order (engine 'sequential'), which is how the tests run.
Every step is wrapped so that an error never stops the run: it becomes processing_error and the invoice
is flagged. The decision itself always comes from decision.py (never from an LLM).

    guard = InvoiceGuard(tools=LocalToolbox(), predictor=..., extractor=make_extractor('rules'),
                         retriever=PolicyRetriever(), explainer=template_explanation)
    result = guard.run('../data/invoices/INV00003.jpg')
"""
import _paths  # noqa: F401
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, TypedDict

from checks import run_checks
from crosscheck import crosscheck
from decision import decide
from explain import template_explanation
from ocr import read_text, read_text_cached
from retriever import format_citation
from suspicious import detect_suspicious_text

MAX_STEPS = 12


class InvoiceState(TypedDict, total=False):
    image_path: str
    invoice_id: str
    ocr_text: str
    fields: Optional[dict]
    extraction_ok: Optional[bool]
    extraction_source: str
    extraction_notes: list
    tamper_score: Optional[float]
    check_result: dict
    suspicious: list
    decision_result: dict
    rules: list
    explanation: str
    rule_cited: Optional[str]
    audit_id: Optional[int]
    alert_file: Optional[str]
    errors: list
    processing_error: bool
    step_count: int


@dataclass
class Deps:
    tools: Any                       # LocalToolbox or McpToolbox
    predictor: Callable              # image path -> tamper probability (0..1)
    extractor: Callable              # OCR text -> (fields dict or None, source name)
    retriever: Any                   # PolicyRetriever
    explainer: Callable              # context dict -> explanation text
    threshold: float = 0.5
    ocr: Callable = None             # image path -> OCR text


def make_extractor(kind="llm+rules"):
    """'rules' = regular expressions only; 'llm' = Gemini only; 'llm+rules' = Gemini, rules if Gemini fails."""
    from rule_extract import rule_extract
    if kind == "rules":
        return lambda text: (rule_extract(text), "rules")
    from google import genai
    from llm_extract import llm_extract
    client = genai.Client()

    def extractor(text):
        out = llm_extract(text, client=client)
        if out is not None:
            return out, "llm"
        return (rule_extract(text), "rules-fallback") if kind == "llm+rules" else (None, "llm-failed")
    return extractor


def make_predictor():
    """The Keras CNN from cnn/ (needs model.keras and threshold.json)."""
    from predict import predict_tamper
    return lambda path: predict_tamper(path)["p_tampered"]


def read_threshold(default=0.5):
    f = Path(__file__).resolve().parent.parent / "cnn" / "threshold.json"
    return json.load(open(f))["threshold"] if f.exists() else default


def build_nodes(d: Deps):
    def guarded(name):
        def deco(fn):
            def wrapper(state):
                steps = state.get("step_count", 0) + 1
                errors = list(state.get("errors", []))
                if steps > MAX_STEPS:
                    return {"step_count": steps, "processing_error": True, "errors": errors + [f"{name}: step limit reached"]}
                try:
                    out = fn(state) or {}
                except Exception as e:        # never crash the run: flag the invoice instead
                    out = {"processing_error": True, "errors": errors + [f"{name}: {type(e).__name__}: {e}"]}
                out["step_count"] = steps
                return out
            wrapper.__name__ = name
            return wrapper
        return deco

    @guarded("read")
    def read(s):
        text = d.ocr(s["image_path"])
        if not text.strip():
            return {"ocr_text": "", "processing_error": True, "errors": s["errors"] + ["read: OCR returned no text"]}
        return {"ocr_text": text}

    @guarded("extract")
    def extract(s):
        if not s.get("ocr_text"):
            return {"fields": None, "extraction_ok": None, "extraction_source": "none"}
        fields, source = d.extractor(s["ocr_text"])
        if fields is None:
            return {"fields": None, "extraction_ok": None, "extraction_source": source,
                    "processing_error": True, "errors": s["errors"] + ["extract: model returned no valid fields"]}
        cc = crosscheck(fields, s["ocr_text"])
        return {"fields": fields, "extraction_ok": cc["ok"], "extraction_source": source,
                "extraction_notes": cc["failures"]}

    @guarded("inspect")
    def inspect(s):
        return {"tamper_score": float(d.predictor(s["image_path"]))}

    @guarded("check")
    def check(s):
        res = run_checks(s["fields"], d.tools) if s.get("fields") else {"codes": [], "details": {}, "vendor": None}
        return {"check_result": {"codes": res["codes"], "details": res["details"]},
                "suspicious": detect_suspicious_text(s.get("ocr_text", ""))}

    @guarded("decide")
    def decide_step(s):
        r = decide(s.get("tamper_score"), s.get("extraction_ok"), s.get("check_result", {}).get("codes", []),
                   suspicious_text=bool(s.get("suspicious")), processing_error=bool(s.get("processing_error")),
                   threshold=d.threshold)
        return {"decision_result": r}

    @guarded("retrieve")
    def retrieve(s):
        r = s["decision_result"]
        return {"rules": d.retriever.for_reason_codes(r["reason_codes"], preferred_action=r["decision"])}

    @guarded("explain")
    def explain(s):
        r = s["decision_result"]
        ctx = {"decision": r["decision"], "reason_codes": r["reason_codes"],
               "details": s.get("check_result", {}).get("details", {}), "tamper_score": r["tamper_score"],
               "threshold": d.threshold, "fields": s.get("fields"), "rules": s.get("rules", []),
               "suspicious": s.get("suspicious", []), "errors": s.get("errors", [])}
        text = d.explainer(ctx)
        rules = s.get("rules") or []
        cited = rules[0]["rule_id"] if rules else None
        if rules:
            text = f"{text} Policy applied: {format_citation(rules[0])}."
        return {"explanation": text, "rule_cited": cited}

    @guarded("record")
    def record(s):
        r = s["decision_result"]
        checks = {"reason_codes": r["reason_codes"], "details": s.get("check_result", {}).get("details", {}),
                  "extraction_ok": s.get("extraction_ok"), "extraction_source": s.get("extraction_source"),
                  "suspicious": s.get("suspicious", []), "errors": s.get("errors", [])}
        audit = d.tools.log_audit(invoice_id=s["invoice_id"], decision=r["decision"], tamper_score=r["tamper_score"],
                                  checks=checks, rule_cited=s.get("rule_cited"), explanation=s.get("explanation"))
        out = {"audit_id": audit.get("audit_id")}
        if r["decision"] in ("flag", "reject"):
            high = r["decision"] == "reject" or {"tamper_suspected", "iban_mismatch"} & set(r["reason_codes"])
            alert = d.tools.send_alert(invoice_id=s["invoice_id"], decision=r["decision"],
                                       reason=", ".join(r["reason_codes"]), severity="high" if high else "medium")
            out["alert_file"] = alert.get("outbox_file")
        return out

    return [("read", read), ("extract", extract), ("inspect", inspect), ("check", check),
            ("decide", decide_step), ("retrieve", retrieve), ("explain", explain), ("record", record)]


class InvoiceGuard:
    def __init__(self, tools, predictor, extractor, retriever, explainer=template_explanation,
                 threshold=None, ocr_cache_dir=None, use_langgraph="auto"):
        cache = ocr_cache_dir
        ocr = (lambda p: read_text_cached(p, cache)) if cache else read_text
        self.deps = Deps(tools, predictor, extractor, retriever, explainer,
                         threshold if threshold is not None else read_threshold(), ocr)
        self.nodes = build_nodes(self.deps)
        self.app, self.engine = None, "sequential"
        if use_langgraph in ("auto", True):
            try:
                self.app, self.engine = self._build_langgraph(), "langgraph"
            except ImportError:
                if use_langgraph is True:
                    raise

    def _build_langgraph(self):
        from langgraph.graph import END, START, StateGraph
        g = StateGraph(InvoiceState)
        for name, fn in self.nodes:
            g.add_node(name, fn)
        g.add_edge(START, self.nodes[0][0])
        for (a, _), (b, _) in zip(self.nodes, self.nodes[1:]):
            g.add_edge(a, b)
        g.add_edge(self.nodes[-1][0], END)
        return g.compile()

    def run(self, image_path, invoice_id=None):
        state = {"image_path": str(image_path), "invoice_id": invoice_id or Path(image_path).stem,
                 "errors": [], "processing_error": False, "step_count": 0}
        if self.app is not None:
            state = self.app.invoke(state)
        else:
            for _, fn in self.nodes:
                state.update(fn(state))
        r = state.get("decision_result")
        if r and r["decision"] == "approve" and state.get("audit_id") is None:
            # rule R-801: every decision must be recorded. No audit entry -> no approval.
            r["decision"], r["reason_codes"] = "flag", ["processing_error"]
            state["errors"] = state.get("errors", []) + ["record: no audit entry was written; approval withheld"]
        return state


def summarise(state):
    r = state.get("decision_result", {})
    return {"invoice_id": state["invoice_id"], "decision": r.get("decision", "flag"),
            "reason_codes": r.get("reason_codes", ["processing_error"]), "tamper_score": state.get("tamper_score"),
            "fields": state.get("fields"), "explanation": state.get("explanation"),
            "rule_cited": state.get("rule_cited"), "audit_id": state.get("audit_id"),
            "alert_file": state.get("alert_file"), "errors": state.get("errors", []),
            "extraction_source": state.get("extraction_source")}
