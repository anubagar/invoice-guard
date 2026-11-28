"""Cross-check: every extracted value must be traceable to the OCR text.

This is the safety net against an LLM inventing plausible values. Any failure leads to the
reason code 'extraction_mismatch' and the invoice is flagged (never approved).
"""
import re


def norm(s):
    """Upper case, keep only letters and digits."""
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def _numbers(text):
    """All money-like numbers in the text, e.g. '1,632.00' -> 1632.0"""
    return {round(float(m.replace(",", "")), 2) for m in re.findall(r"\d[\d,]*\.\d{2}", text)}


def _dates(text):
    return {f"{y}-{m}-{d}" for y, m, d in re.findall(r"(\d{4})\s*[-/.]\s*(\d{2})\s*[-/.]\s*(\d{2})", text)}


def crosscheck(fields, ocr_text):
    """Return {'ok': bool, 'failures': [{'field', 'reason', 'value'}]}"""
    failures = []
    flat = norm(ocr_text)

    def fail(field, reason):
        failures.append({"field": field, "reason": reason, "value": fields.get(field)})

    for key in ("vendor", "invoice_number", "iban", "currency"):
        v = fields.get(key)
        if v in (None, ""):
            fail(key, "missing")
        elif norm(v) not in flat:
            fail(key, "not found in document text")

    v = fields.get("amount")
    if v is None:
        fail("amount", "missing")
    else:
        try:
            if round(float(v), 2) not in _numbers(ocr_text):
                fail("amount", "not found in document text")
        except (TypeError, ValueError):
            fail("amount", "not a number")

    v = fields.get("date")
    if not v:
        fail("date", "missing")
    elif str(v) not in _dates(ocr_text):
        fail("date", "not found in document text")

    return {"ok": not failures, "failures": failures}
