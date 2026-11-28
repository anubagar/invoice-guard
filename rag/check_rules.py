"""
Day 3: check the rule documents before they go into the vector database (Day 5).

Splits every file in data/rules/ into chunks (one chunk per '## Rule' section), checks that each
chunk has the required fields, and checks that every reason code the agent can produce is
covered by at least one rule.

Usage (from inside the rag/ folder):
    python check_rules.py
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "data" / "rules"
REQUIRED_FIELDS = ("Reason codes:", "Policy:", "Action:", "Why:")
VALID_ACTIONS = {"approve", "flag", "reject", "informational"}
# every reason code the agent can produce; each must be covered by at least one rule
REQUIRED_CODES = {
    "clean", "over_limit", "duplicate_invoice", "unknown_vendor", "invalid_iban", "iban_mismatch",
    "tamper_suspected", "future_date", "extraction_mismatch", "suspicious_text", "processing_error",
}


def load_chunks():
    chunks = []
    for path in sorted(RULES_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = text.splitlines()[0].lstrip("# ").strip()
        for part in re.split(r"(?m)^## ", text)[1:]:
            head, _, body = part.partition("\n")
            m = re.match(r"Rule (R-\d+): (.+)", head.strip())
            chunks.append({"file": path.name, "doc": title, "rule_id": m.group(1) if m else None,
                           "title": m.group(2) if m else head.strip(), "body": body.strip(),
                           "head": head.strip()})
    return chunks


def main():
    chunks = load_chunks()
    problems = []
    codes = defaultdict(list)
    ids = set()

    for c in chunks:
        if not c["rule_id"]:
            problems.append(f"{c['file']}: heading not in the form 'Rule R-123: Title' -> {c['head']}")
            continue
        if c["rule_id"] in ids:
            problems.append(f"{c['file']}: duplicate rule id {c['rule_id']}")
        ids.add(c["rule_id"])
        for field in REQUIRED_FIELDS:
            if field not in c["body"]:
                problems.append(f"{c['rule_id']}: missing '{field}'")
        m = re.search(r"Reason codes:\s*(.+)", c["body"])
        if m:
            for code in [x.strip() for x in m.group(1).split(",")]:
                codes[code].append(c["rule_id"])
        m = re.search(r"Action:\s*(\w+)", c["body"])
        if m and m.group(1) not in VALID_ACTIONS:
            problems.append(f"{c['rule_id']}: action '{m.group(1)}' not in {sorted(VALID_ACTIONS)}")
        words = len(c["body"].split())
        if words < 30 or words > 160:
            problems.append(f"{c['rule_id']}: {words} words (aim for 30 to 160)")

    for code in sorted(REQUIRED_CODES - set(codes)):
        problems.append(f"No rule covers reason code '{code}'")
    for code in sorted(set(codes) - REQUIRED_CODES):
        problems.append(f"Rule uses unknown reason code '{code}'")

    print(f"{len(list(RULES_DIR.glob('*.md')))} documents, {len(chunks)} rules (chunks)\n")
    print("Reason code -> rules that cover it")
    for code in sorted(REQUIRED_CODES):
        print(f"  {code:20s} {', '.join(codes.get(code, ['-- NONE --']))}")

    if problems:
        print("\nProblems found:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
