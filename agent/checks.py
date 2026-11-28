"""The six compliance checks. Returns REASON CODES (see data/rules). No AI involved.

    tools = LocalTools(db_path)               # direct Python calls (tests, baseline)
    result = run_checks(fields, tools)        # on Day 7 the agent passes tools backed by MCP
    result['codes']  -> e.g. ['iban_mismatch', 'over_limit']

`tools` needs three methods: lookup_vendor(name), check_duplicate(invoice_number, vendor_id),
validate_iban(iban). The MCP-backed tools on Day 7 offer the same three methods.
"""
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "mcp_servers"))
import db            # noqa: E402
import iban_logic    # noqa: E402

# Fixed processing date so results are reproducible (the generator uses the same date)
TODAY = os.environ.get("INVOICE_GUARD_TODAY", "2026-11-19")
REQUIRED = ("vendor", "invoice_number", "date", "amount", "iban")


class LocalTools:
    def __init__(self, db_path=None):
        self.db_path = db_path

    def lookup_vendor(self, name):
        return db.lookup_vendor(name, self.db_path)

    def check_duplicate(self, invoice_number, vendor_id):
        return db.check_duplicate(invoice_number, vendor_id, self.db_path)

    def validate_iban(self, iban):
        return iban_logic.validate_iban(iban)


def run_checks(fields, tools, today=TODAY):
    codes, details = [], {}

    def add(code, why):
        if code not in codes:
            codes.append(code)
        details[code] = why

    missing = [k for k in REQUIRED if fields.get(k) in (None, "")]
    if missing:
        add("extraction_mismatch", f"missing fields: {missing}")

    # date
    if "date" not in missing:
        try:
            if dt.date.fromisoformat(str(fields["date"])) > dt.date.fromisoformat(today):
                add("future_date", f"invoice date {fields['date']} is after {today}")
        except ValueError:
            add("extraction_mismatch", f"date not in YYYY-MM-DD form: {fields['date']}")

    # IBAN validity
    iban = None
    if "iban" not in missing:
        iban = tools.validate_iban(fields["iban"])
        if not iban["valid"]:
            add("invalid_iban", f"IBAN failed validation: {iban['reason']}")

    # vendor and everything that depends on it
    vendor = None
    if "vendor" not in missing:
        vendor = tools.lookup_vendor(fields["vendor"])
        if not vendor.get("found"):
            add("unknown_vendor", f"vendor '{fields['vendor']}' is not in the master list")
            vendor = None
    if vendor and vendor.get("approximate"):
        add("extraction_mismatch", f"vendor read as '{fields['vendor']}' matches registered vendor "
                                   f"'{vendor['name']}' only after allowing OCR look-alike characters; "
                                   "possible reading error or look-alike name")
    if vendor:
        if iban is not None and iban["iban"] != iban_logic.normalise(vendor["iban"]):
            add("iban_mismatch", "IBAN differs from the vendor's registered account")
        if "amount" not in missing:
            try:
                if float(fields["amount"]) > float(vendor["approval_limit"]):
                    add("over_limit", f"amount {fields['amount']} exceeds limit {vendor['approval_limit']}")
            except (TypeError, ValueError):
                add("extraction_mismatch", f"amount is not a number: {fields['amount']}")
        if "invoice_number" not in missing:
            dup = tools.check_duplicate(fields["invoice_number"], vendor["vendor_id"])
            if dup["duplicate"]:
                add("duplicate_invoice", "invoice number was already paid to this vendor")

    return {"codes": codes, "details": details, "vendor": vendor}
