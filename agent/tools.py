"""Tool boxes for the agent. Both offer the same methods, so the agent does not care which it gets:

    lookup_vendor(name)  check_duplicate(invoice_number, vendor_id)  validate_iban(iban)
    log_audit(...)       send_alert(...)                             record_human_decision(...)

LocalToolbox : calls the Python functions directly (fast; used for tests and the baseline).
McpToolbox   : calls the three MCP servers over MCP (what the project demonstrates).
"""
import _paths  # noqa: F401
import asyncio
import json
import os
import sys
import threading
from pathlib import Path

import db
import notify_logic
from checks import LocalTools


class LocalToolbox(LocalTools):
    def __init__(self, db_path=None, outbox_dir=None):
        super().__init__(db_path)
        self.outbox_dir = outbox_dir

    def log_audit(self, invoice_id, decision, tamper_score=None, checks=None, rule_cited=None, explanation=None):
        return db.log_audit(invoice_id, decision, tamper_score, checks, rule_cited, explanation, self.db_path)

    def send_alert(self, invoice_id, decision, reason, severity="medium"):
        return notify_logic.send_alert(invoice_id, decision, reason, severity, self.outbox_dir)

    def record_human_decision(self, audit_id, human_decision, reviewer_note=""):
        return db.record_human_decision(audit_id, human_decision, reviewer_note, self.db_path)

    def get_audit_log(self, limit=50):
        return db.get_audit_log(limit, self.db_path)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class McpToolbox:
    """Starts the three MCP servers once and keeps them running; calls them from ordinary (sync) code.

    The MCP client library is asynchronous, so a background thread runs one event loop. One long-lived
    task opens and closes all connections (MCP's connections must be closed by the task that opened them).
    """
    SERVERS = {"ledger": "ledger_server.py", "iban": "iban_server.py", "notify": "notify_server.py"}

    def __init__(self, server_dir=None, startup_timeout=60):
        self.server_dir = Path(server_dir or Path(__file__).resolve().parent.parent / "mcp_servers")
        self.sessions = {}
        self._error = None
        self._ready = threading.Event()
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self._main_future = asyncio.run_coroutine_threadsafe(self._main(), self.loop)
        if not self._ready.wait(startup_timeout) or self._error:
            raise RuntimeError(f"MCP servers did not start: {self._error or 'timeout'}")

    async def _main(self):
        from contextlib import AsyncExitStack
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self._stop = asyncio.Event()
        try:
            async with AsyncExitStack() as stack:
                for name, script in self.SERVERS.items():
                    params = StdioServerParameters(command=sys.executable,
                                                   args=[str(self.server_dir / script)], env=dict(os.environ))
                    read, write = await stack.enter_async_context(stdio_client(params))
                    session = await stack.enter_async_context(ClientSession(read, write))
                    await session.initialize()
                    self.sessions[name] = session
                self._ready.set()
                await self._stop.wait()
        except Exception as e:            # report start-up problems to the constructor
            self._error = f"{type(e).__name__}: {e}"
            self._ready.set()

    def _call(self, server, tool, args, timeout=60):
        fut = asyncio.run_coroutine_threadsafe(self.sessions[server].call_tool(tool, args), self.loop)
        result = fut.result(timeout=timeout)
        text = result.content[0].text if result.content else "null"
        if getattr(result, "isError", False):
            raise RuntimeError(f"{server}.{tool} failed: {text}")
        return json.loads(text)

    def lookup_vendor(self, name):
        return self._call("ledger", "lookup_vendor", {"vendor_name": name})

    def check_duplicate(self, invoice_number, vendor_id):
        return self._call("ledger", "check_duplicate", {"invoice_number": invoice_number, "vendor_id": vendor_id})

    def validate_iban(self, iban):
        return self._call("iban", "validate_iban", {"iban": iban})

    def log_audit(self, invoice_id, decision, tamper_score=None, checks=None, rule_cited=None, explanation=None):
        args = {"invoice_id": invoice_id, "decision": decision, "tamper_score": tamper_score,
                "checks": checks, "rule_cited": rule_cited, "explanation": explanation}
        return self._call("ledger", "log_audit", {k: v for k, v in args.items() if v is not None})

    def send_alert(self, invoice_id, decision, reason, severity="medium"):
        return self._call("notify", "send_alert", {"invoice_id": invoice_id, "decision": decision,
                                                   "reason": reason, "severity": severity})

    def record_human_decision(self, audit_id, human_decision, reviewer_note=""):
        return self._call("ledger", "record_human_decision",
                          {"audit_id": audit_id, "human_decision": human_decision, "reviewer_note": reviewer_note})

    def close(self):
        if self.loop.is_running():
            self.loop.call_soon_threadsafe(self._stop.set)
            try:
                self._main_future.result(timeout=10)
            except Exception:
                pass
            self.loop.call_soon_threadsafe(self.loop.stop)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
