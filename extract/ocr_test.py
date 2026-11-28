"""
Day 2 - Step 3: does OCR read the key fields on our invoices?

Runs Tesseract on N invoices and checks whether the vendor name, invoice number,
total amount and IBAN from the ground-truth labels appear in the OCR text.

Usage (from inside the extract/ folder):
    python ocr_test.py              # 20 invoices from the validation split
    python ocr_test.py --n 40

Needs: Tesseract installed, and  pip install pytesseract
Windows: if Tesseract is not found, set the TESSERACT_CMD environment variable to the full
path of tesseract.exe (usually C:\\Program Files\\Tesseract-OCR\\tesseract.exe).
"""
import argparse
import json
import random
import re
from pathlib import Path

from ocr import read_text


def norm(s):
    """Upper case, keep only letters and digits."""
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--split", default="val")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    data = Path(a.data)

    rows = [json.loads(line) for line in open(data / "labels.jsonl")]
    rows = [r for r in rows if r["split"] == a.split]
    random.Random(a.seed).shuffle(rows)
    rows = rows[: a.n]

    hits = {"vendor": 0, "invoice_number": 0, "amount": 0, "iban": 0}
    misses = []
    for r in rows:
        text = norm(read_text(data / r["image_path"]))
        f = r["fields"]
        checks = {
            "vendor": norm(f["vendor"]),
            "invoice_number": norm(f["invoice_number"]),
            "amount": norm(f"{f['amount']:.2f}"),
            "iban": norm(f["iban"]),
        }
        for k, v in checks.items():
            if v in text:
                hits[k] += 1
            else:
                misses.append((r["invoice_id"], k, v))

    n = len(rows)
    print(f"\nOCR check on {n} invoices ({a.split} split)")
    for k, v in hits.items():
        print(f"  {k:15s} found in {v}/{n}")
    if misses:
        print("\nFirst misses (invoice, field, expected):")
        for m in misses[:10]:
            print("  ", m)

    need = round(n * 0.9)
    verdict = "PASS" if hits["amount"] >= need else "FAIL"
    print(f"\nCheckpoint (total amount found in at least 90%, i.e. {need}/{n}): {verdict}")


if __name__ == "__main__":
    main()
