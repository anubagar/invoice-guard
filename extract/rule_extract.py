"""Rules-only extractor: regular expressions over the OCR text, no AI model.

Two jobs: (1) a fallback if the LLM is unavailable, (2) the 'rules-only baseline' that the
final evaluation compares against the LLM version.
"""
import re

MONEY = r"([A-Z]{3})\s*([\d,]+\.\d{2})"


def rule_extract(text):
    out = {"vendor": None, "invoice_number": None, "date": None,
           "amount": None, "currency": None, "iban": None}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        # the vendor name is the first line; the word INVOICE shares that line, so remove it
        out["vendor"] = re.sub(r"\bINVOICE\b", "", lines[0], flags=re.I).strip() or None

    m = re.search(r"Invoice\s*No\s*[:.]?\s*(INV-[A-Z0-9]+-\d+)", text, re.I)
    if m:
        out["invoice_number"] = m.group(1).upper()
    m = re.search(r"Date\s*[:.]?\s*(\d{4})\s*[-/.]\s*(\d{2})\s*[-/.]\s*(\d{2})", text, re.I)
    if m:
        out["date"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"IBAN\s*[:.]?\s*([A-Z]{2}\d{2}[A-Z0-9 ]{10,32})", text, re.I)
    if m:
        out["iban"] = re.sub(r"\s", "", m.group(1)).upper()

    tail = text[text.upper().find("TOTAL DUE"):] if "TOTAL DUE" in text.upper() else text
    m = re.search(MONEY, tail)
    if m:
        out["currency"] = m.group(1)
        out["amount"] = float(m.group(2).replace(",", ""))
    return out
