"""Invoice Guard: the interface.

Run from the project folder (the one with requirements.txt), venv active:
    streamlit run app/streamlit_app.py
Screens: Check an invoice (upload/result/confirm) | Audit log | Metrics
"""
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "agent"))
sys.path.append(str(ROOT / "app"))
import _paths  # noqa: E402,F401
import db  # noqa: E402
import ui_logic as U  # noqa: E402

DATA = db.DATA_DIR
EXTRACTORS = {"Rules only (no AI, no Gemini quota)": "rules",
              "Gemini, with rules as backup": "llm+rules", "Gemini only": "llm"}
EXPLAINERS = {"Template (no Gemini quota)": "template", "Gemini": "llm"}
ORACLE = "Label stand-in (TESTING ONLY, not a real CNN)"

st.set_page_config(page_title="Invoice Guard", layout="wide")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("Invoice Guard")
    st.caption("Invoice verification: tamper check, field extraction, policy checks, decision. Synthetic data only.")
    tools_label = st.radio("Tools", ["Local (fast)", "MCP servers"],
                           help="MCP starts the ledger, IBAN and notify servers and calls them over the MCP protocol.")
    extractor_label = st.radio("Reading the invoice", list(EXTRACTORS))
    explainer_label = st.radio("Explanations", list(EXPLAINERS))
    st.caption("Gemini's free tier allows only about 20 requests a day. Use the no-Gemini options for bulk work.")
    predictor_label = "Real CNN model"
    if os.environ.get("INVOICE_GUARD_ALLOW_ORACLE"):
        predictor_label = st.radio("Tamper check (testing)", ["Real CNN model", ORACLE])
    st.divider()
    st.caption(f"Data folder: {DATA}")


@st.cache_resource(show_spinner="Loading the models and tools...")
def build_guard(tools_mode, extractor_kind, explainer_kind, predictor_kind):
    import json
    from explain import GeminiExplainer, template_explanation
    from graph import InvoiceGuard, make_extractor, make_predictor
    from retriever import PolicyRetriever
    from tools import LocalToolbox, McpToolbox

    db.init_db()
    tools = McpToolbox() if tools_mode == "mcp" else LocalToolbox()
    if predictor_kind == "oracle":
        labels = {json.loads(line)["invoice_id"]: json.loads(line) for line in open(DATA / "labels.jsonl")}
        predictor = lambda p: 0.9 if labels[Path(p).stem]["tamper_type"] != "none" else 0.1  # noqa: E731
    else:
        predictor = make_predictor()
    explainer = GeminiExplainer() if explainer_kind == "llm" else template_explanation
    return InvoiceGuard(tools=tools, predictor=predictor, extractor=make_extractor(extractor_kind),
                        retriever=PolicyRetriever("auto"), explainer=explainer, ocr_cache_dir=DATA / "ocr_cache")


try:
    guard = build_guard("mcp" if tools_label.startswith("MCP") else "local", EXTRACTORS[extractor_label],
                        EXPLAINERS[explainer_label], "oracle" if predictor_label == ORACLE else "keras")
except Exception as e:      # show the reason instead of a blank page
    st.error(f"Could not start the system: {type(e).__name__}: {e}")
    st.info("Check that the CNN is trained (cnn/model.keras exists), that GEMINI_API_KEY is set if you chose Gemini, "
            "and that the packages in requirements.txt are installed. Try 'Local' tools and 'Rules only' first.")
    st.stop()

if predictor_label == ORACLE:
    st.warning("Testing mode: the tamper check is simulated from the answer key. Do not use it for results.")

tab_check, tab_log, tab_metrics = st.tabs(["Check an invoice", "Audit log", "Metrics"])

# ------------------------------------------------------------------ check an invoice
with tab_check:
    source = st.radio("Invoice source", ["Pick a sample invoice", "Upload an invoice image"], horizontal=True)
    path, name, truth = None, None, None
    if source == "Pick a sample invoice":
        split = st.selectbox("Sample set", ["val", "test"],
                             help="'test' invoices are kept for the final evaluation; viewing them here is harmless.")
        samples = U.load_samples(DATA, split)
        pick = st.selectbox("Invoice", samples, format_func=U.sample_label)
        if pick:
            path, name, truth = DATA / pick["image_path"], pick["invoice_id"], pick
            with st.expander("Show the answer key (for demos only)"):
                st.write(f"Group: {pick['group']}  |  expected decision: {pick['expected_decision']}")
    else:
        up = st.file_uploader("Invoice image", type=["png", "jpg", "jpeg"])
        if up is not None:
            path, name = U.save_upload(up.getvalue(), Path(up.name).suffix.lower(), DATA / "uploads")
            st.caption("Uploads must look like the generated invoices (same layout) for the image check to be meaningful.")

    if st.button("Check this invoice", disabled=path is None):
        with st.spinner("Reading, inspecting, checking..."):
            st.session_state["result"] = guard.run(path, name)
            st.session_state["result_path"] = str(path)
            st.session_state["truth"] = truth
            st.session_state["confirmed"] = None

    state = st.session_state.get("result")
    if state:
        r = state.get("decision_result", {"decision": "flag", "reason_codes": ["processing_error"], "threshold": None})
        st.divider()
        left, right = st.columns([1, 1])
        with left:
            st.image(U.image_with_totals_box(st.session_state["result_path"]),
                     caption="Red box: the area the image check inspects")
        with right:
            kind, text = U.decision_badge(r["decision"])
            getattr(st, kind)(f"Decision: {text}")
            score = state.get("tamper_score")
            st.metric("Tamper score (flag at or above the threshold)",
                      "not available" if score is None else f"{score:.2f}",
                      delta=f"threshold {r.get('threshold')}", delta_color="off")
            st.write("**Reasons:** " + ", ".join(r["reason_codes"]))
            st.write(state.get("explanation") or "(no explanation was produced)")
            if state.get("rule_cited"):
                st.caption(f"Policy rule cited: {state['rule_cited']}")
            t = st.session_state.get("truth")
            if t:
                st.caption(f"Answer key: expected {t['expected_decision']} "
                           f"({'matches' if t['expected_decision'] == r['decision'] else 'differs'})")

        st.subheader("Checks")
        st.table(pd.DataFrame(U.check_rows(state)))
        c1, c2 = st.columns([1, 1])
        with c1:
            st.subheader("What was read from the invoice")
            st.table(pd.DataFrame(U.fields_rows(state.get("fields"))))
        with c2:
            with st.expander("Technical details"):
                st.write(f"Reading method: {state.get('extraction_source')}")
                st.write(f"Audit entry: {state.get('audit_id')}   Alert file: {state.get('alert_file') or 'none'}")
                if state.get("errors"):
                    st.write("Errors: " + "; ".join(state["errors"]))
                for hit in state.get("rules", []):
                    st.write(f"- {hit['rule_id']} {hit['title']} ({hit['action']})")

        st.subheader("Your decision")
        if state.get("audit_id") is None:
            st.warning("No audit entry was written for this invoice, so a decision cannot be recorded.")
        else:
            choice = st.radio("What do you decide?", list(U.HUMAN_CHOICES))
            note = st.text_input("Reason or note (required for an override)")
            if st.button("Save my decision"):
                override = U.HUMAN_CHOICES[choice]
                final = override or r["decision"]
                if override and not note.strip():
                    st.error("Please write a short reason for an override.")
                else:
                    res = guard.deps.tools.record_human_decision(state["audit_id"], final, note.strip() or "accepted")
                    st.session_state["confirmed"] = (
                        f"Saved: final decision '{final}' (system said '{r['decision']}')." if res.get("updated")
                        else "The decision could not be saved.")
            if U.HUMAN_CHOICES[choice] == "approve" and r["decision"] != "approve":
                st.warning("You are approving an invoice the system did not approve. This will be recorded.")
            if st.session_state.get("confirmed"):
                st.success(st.session_state["confirmed"])

# ------------------------------------------------------------------ audit log
with tab_log:
    st.subheader("Every decision, system and human")
    limit = st.slider("How many recent entries", 10, 500, 100)
    entries = db.get_audit_log(limit)
    if not entries:
        st.info("No decisions recorded yet. Check an invoice first.")
    else:
        df = pd.DataFrame(entries)
        show = st.multiselect("Show decisions", ["approve", "flag", "reject"], default=["approve", "flag", "reject"])
        df = df[df["decision"].isin(show)]
        counts = df["decision"].value_counts().to_dict()
        st.write("Counts: " + ", ".join(f"{k}: {v}" for k, v in counts.items()))
        cols = ["audit_id", "timestamp", "invoice_id", "decision", "tamper_score", "rule_cited",
                "human_decision", "reviewer_note", "explanation"]
        st.dataframe(df[cols], hide_index=True)

# ------------------------------------------------------------------ metrics
with tab_metrics:
    st.subheader("Tamper detection (CNN), validation set")
    m = U.metrics_summary()
    if not m["cnn"]:
        st.info("No metrics file yet. Train the CNN (cnn/train_cnn.py) to create cnn/metrics_val.json.")
    else:
        st.write(f"Flag threshold: {m['threshold']} (chosen so that at least 95% of forgeries are caught)")
        st.table(pd.DataFrame(m["cnn"]))
        st.table(pd.DataFrame(m["by_type"]))
        st.caption("These numbers come from the validation set, which was also used to choose the threshold, "
                   "so they are slightly optimistic. The final evaluation uses the untouched test set.")
    if m["extra"]:
        st.subheader("Evaluation results")
        for fname in m["extra"]:
            st.write(f"- eval/results/{fname}")
    log = ROOT / "results_log.txt"
    if log.exists():
        with st.expander("results_log.txt"):
            st.text(log.read_text())
