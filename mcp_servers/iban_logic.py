"""IBAN validation in plain Python (no extra libraries): length per country + mod-97 check digits.
The MCP server (iban_server.py) is a thin wrapper around validate_iban()."""
import re

# IBAN length by country (a practical subset; the check-digit test works for every country)
LENGTHS = {"DE": 22, "GB": 22, "NL": 18, "FR": 27, "ES": 24, "IT": 27, "BE": 16, "AT": 20, "CH": 21,
           "IE": 22, "PT": 25, "SE": 24, "PL": 28, "LU": 20, "DK": 18, "NO": 15, "FI": 18}


def normalise(iban):
    return re.sub(r"\s", "", str(iban or "")).upper()


def validate_iban(iban):
    """Returns {'valid': bool, 'reason': str, 'iban': normalised, 'country': code or None}."""
    s = normalise(iban)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", s):
        return {"valid": False, "reason": "bad_format", "iban": s, "country": None}
    cc = s[:2]
    if cc not in LENGTHS:
        return {"valid": False, "reason": "unsupported_country", "iban": s, "country": cc}
    if len(s) != LENGTHS[cc]:
        return {"valid": False, "reason": "bad_length", "iban": s, "country": cc}
    n = int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4]))
    if n % 97 != 1:
        return {"valid": False, "reason": "bad_checksum", "iban": s, "country": cc}
    return {"valid": True, "reason": "ok", "iban": s, "country": cc}
