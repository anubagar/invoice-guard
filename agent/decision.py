"""The decision engine. Plain Python, no AI: reject > flag > approve (rules in data/rules, LLD section 9).

    decide(tamper_score=0.12, extraction_ok=True, check_codes=[])
    -> {'decision': 'approve', 'reason_codes': ['clean'], ...}

Fail-safe: approve is returned ONLY when every input is present, valid and clean. Anything missing,
malformed or unknown becomes a flag with reason 'processing_error'.
"""
import math

HARD = ("unknown_vendor", "duplicate_invoice")                    # facts that mean: do not pay -> reject
SOFT = ("invalid_iban", "iban_mismatch", "over_limit", "future_date")  # need a person -> flag
KNOWN = set(HARD) | set(SOFT)


def _valid_score(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and not math.isnan(x) and 0.0 <= x <= 1.0


def decide(tamper_score, extraction_ok, check_codes, suspicious_text=False,
           processing_error=False, threshold=0.5):
    codes = list(dict.fromkeys(check_codes or []))
    reasons = []

    for c in HARD:
        if c in codes:
            reasons.append(c)
    hard = bool(reasons)
    for c in SOFT:
        if c in codes:
            reasons.append(c)
    if extraction_ok is False:
        reasons.append("extraction_mismatch")
    if _valid_score(tamper_score) and tamper_score >= threshold:
        reasons.append("tamper_suspected")
    if suspicious_text is True:
        reasons.append("suspicious_text")

    # anything we cannot trust is a processing error (fail safe)
    broken = (
        processing_error is not False
        or not _valid_score(tamper_score)
        or not isinstance(extraction_ok, bool)
        or not isinstance(suspicious_text, bool)
        or any(c not in KNOWN and c != "extraction_mismatch" for c in codes)
    )
    if "extraction_mismatch" in codes and "extraction_mismatch" not in reasons:
        reasons.append("extraction_mismatch")
    if broken:
        reasons.append("processing_error")

    if hard:
        decision = "reject"
    elif reasons:
        decision = "flag"
    else:
        decision, reasons = "approve", ["clean"]
    return {"decision": decision, "reason_codes": reasons,
            "tamper_score": tamper_score if _valid_score(tamper_score) else None, "threshold": threshold}
