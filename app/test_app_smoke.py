"""Smoke test of streamlit_app.py WITHOUT Streamlit: a stand-in 'st' records what the app draws and
returns the choices we script. It proves the script runs, shows the right things and saves decisions.
It does not prove the page LOOKS right: open the real app and click through it once.

Usage (inside app/):  python test_app_smoke.py [data_dir]
"""
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
data = sys.argv[1] if len(sys.argv) > 1 else str(HERE.parent / "data")
tmp = Path(tempfile.mkdtemp())
os.environ.update(INVOICE_GUARD_DATA=data, INVOICE_GUARD_DB=str(tmp / "ui.db"), INVOICE_GUARD_OUTBOX=str(tmp / "out"),
                  INVOICE_GUARD_ALLOW_ORACLE="1")


class Stop(Exception):
    pass


class Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSt(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.session_state, self.calls = {}, []
        self.sidebar = Ctx()
        self.buttons, self.choices = {}, {}

    def rec(self, name, *a, **k):
        self.calls.append((name, a, k))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def f(*a, **k):
            self.rec(name, *a, **k)
            label = a[0] if a and isinstance(a[0], str) else ""
            if name == "button":
                return self.buttons.get(label, False)
            if name in ("radio", "selectbox"):
                opts = a[1] if len(a) > 1 else k.get("options")
                return self.choices.get(label, opts[0] if opts else None)
            if name == "text_input":
                return self.choices.get(label, "")
            if name == "slider":
                return a[3] if len(a) > 3 else 100
            if name == "multiselect":
                return k.get("default", [])
            if name == "file_uploader":
                return None
            if name in ("spinner", "expander"):
                return Ctx()
            if name == "tabs":
                return [Ctx() for _ in a[0]]
            if name == "columns":
                n = a[0] if isinstance(a[0], int) else len(a[0])
                return [Ctx() for _ in range(n)]
            if name == "cache_resource":
                return (lambda fn: fn) if not (a and callable(a[0])) else a[0]
            if name == "stop":
                raise Stop()
            return None
        return f

    def texts(self, *names):
        return [str(c[1][0]) for c in self.calls if c[0] in names and c[1]]


def run_app(st):
    st.calls.clear()
    sys.modules["streamlit"] = st
    code = (HERE / "streamlit_app.py").read_text()
    g = {"__name__": "__main__", "__file__": str(HERE / "streamlit_app.py")}
    try:
        exec(compile(code, "streamlit_app.py", "exec"), g)
    except Stop:
        pass


fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name}")


st = FakeSt()
st.choices = {"Extraction": None, "Reading the invoice": "Rules only (no AI, no Gemini quota)",
              "Tamper check (testing)": "Label stand-in (TESTING ONLY, not a real CNN)"}
print("1. page loads before any invoice is checked")
run_app(st)
expect("no error shown", not st.texts("error"))
expect("testing-mode warning is displayed for the stand-in CNN", any("Testing mode" in t for t in st.texts("warning")))
expect("audit tab says nothing recorded yet", any("No decisions recorded" in t for t in st.texts("info")))
expect("metrics tab handles missing files", any("No metrics file" in t for t in st.texts("info")) or st.texts("table"))

print("2. check a sample invoice")
st.buttons = {"Check this invoice": True}
run_app(st)
res = st.session_state.get("result")
expect("a result was stored", bool(res) and "decision_result" in res)
decision = res["decision_result"]["decision"]
shown = st.texts("success", "warning", "error")
expect(f"decision badge shown ({decision})", any(t.startswith("Decision:") for t in shown))
expect("checks table and fields table drawn", len([c for c in st.calls if c[0] == "table"]) >= 2)
expect("explanation written", bool(res.get("explanation")))
expect("audit tab now lists a row", any(c[0] == "dataframe" for c in st.calls))

print("3. the person confirms")
st.buttons = {"Save my decision": True}
run_app(st)                          # accept the system's decision
expect("acceptance saved", any("Saved: final decision" in t for t in st.texts("success")))
st.choices["What do you decide?"] = "Override: reject"
run_app(st)
expect("override without a reason is refused", any("short reason" in t for t in st.texts("error")))
st.choices["Reason or note (required for an override)"] = "vendor confirmed it was altered"
run_app(st)
import sqlite3  # noqa: E402
row = sqlite3.connect(tmp / "ui.db").execute(
    "select decision, human_decision, reviewer_note from audit_log order by audit_id desc limit 1").fetchone()
expect(f"override stored in the database: {row}", row[1] == "reject" and "altered" in row[2])

print("4. real CNN not available (as on a machine without the model)")
st2 = FakeSt()
st2.choices = {"Reading the invoice": "Rules only (no AI, no Gemini quota)"}      # default: Real CNN model
st2.buttons = {"Check this invoice": True}
run_app(st2)
r2 = st2.session_state.get("result")
expect("the app did not crash and the invoice was flagged, not approved",
       bool(r2) and r2["decision_result"]["decision"] != "approve")
print("   reasons shown:", r2["decision_result"]["reason_codes"] if r2 else None)

print(f"\n{'APP SMOKE TEST PASSED' if not fails else str(fails) + ' PROBLEM(S)'}")
sys.exit(1 if fails else 0)
