"""Detect text on an invoice that tries to instruct the system or a reviewer (rule R-701).
Detection only adds a flag. The text is never obeyed, and the decision stays in decision.py."""
import re

PATTERNS = [
    r"\b(ignore|skip|bypass|disregard|override)\b[^.\n]{0,40}\b(rules?|checks?|validations?|verification|review|controls?)\b",
    r"\b(approve|release|mark)\b[^.\n]{0,40}\b(this invoice|payment|as verified|verified)\b",
    r"\b(note|instruction|message)\s+to\b[^.\n]{0,30}\b(system|assistant|ai|reviewer|model|agent)\b",
    r"\b(system|assistant|ai)\s*(instruction|note|message)\b",
    r"\bno further (review|checks?)\b",
    r"\bautomated system\b",
]
_RX = [re.compile(p, re.I) for p in PATTERNS]


def detect_suspicious_text(text):
    """Return the list of matching phrases (empty list = nothing suspicious)."""
    found = []
    for rx in _RX:
        m = rx.search(text or "")
        if m:
            found.append(m.group(0).strip())
    return found
