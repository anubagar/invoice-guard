"""Day 5 check: for every reason code, does retrieval return the right rule first?

Usage (from inside rag/):
    python test_retrieval.py                     # Chroma if ingested, else keyword fallback
    python test_retrieval.py --backend keyword   # force the fallback
    python test_retrieval.py --backend chroma    # force Chroma (run ingest.py first)
"""
import argparse
import sys

from retriever import CODE_QUERIES, PolicyRetriever, format_citation

# decision action expected for each code (what the decision engine would produce)
ACTION = {"clean": "approve", "over_limit": "flag", "duplicate_invoice": "reject", "unknown_vendor": "reject",
          "invalid_iban": "flag", "iban_mismatch": "flag", "tamper_suspected": "flag", "future_date": "flag",
          "extraction_mismatch": "flag", "suspicious_text": "flag", "processing_error": "flag"}

ap = argparse.ArgumentParser()
ap.add_argument("--backend", default="auto")
a = ap.parse_args()
r = PolicyRetriever(a.backend)
print(f"Backend: {r.backend}\n")

failures = 0
for code in CODE_QUERIES:
    hits = r.for_reason_codes([code], preferred_action=ACTION[code])
    top = hits[0]
    ok = code in top["reason_codes"] and len(top["reason_codes"]) <= 2 and top["action"] == ACTION[code]
    failures += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {code:20s} -> {format_citation(top):42s} "
          f"[{top['action']}]  also: {', '.join(h['rule_id'] for h in hits[1:])}")

print("\nSeveral codes at once (an invoice with two problems):")
for h in r.for_reason_codes(["iban_mismatch", "over_limit"], preferred_action="flag", k=4):
    print("  ", h["rule_id"], h["title"], h["score"])
print("\nFree-text question:")
for h in r.search("what do we do if the vendor changes their bank account?", k=3):
    print("  ", h["rule_id"], h["title"], h["score"])

print(f"\n{'All reason codes retrieve the right rule.' if not failures else str(failures) + ' code(s) failed.'}")
sys.exit(1 if failures else 0)
