"""
Day 4: measure extraction quality and the cross-check.

Usage (from inside the extract/ folder):
    python evaluate_extraction.py --extractor rules             # no API needed
    python evaluate_extraction.py --extractor llm --n 40        # Gemini (needs GEMINI_API_KEY)
    python evaluate_extraction.py --extractor rules --only-cached   # rules baseline on the SAME invoices Gemini answered

Reports
  1. Field accuracy of the extractor against the ground-truth labels (validation split).
  2. Cross-check false alarms: correct extractions that the cross-check wrongly rejects.
  3. Cross-check detection: invented values (we corrupt one true field) that it catches.
OCR text and LLM answers are cached in ../data, so repeat runs are fast and cost nothing.
"""
import argparse
import json
import random
from pathlib import Path

from crosscheck import crosscheck, norm
from ocr import read_text_cached
from rule_extract import rule_extract

FIELDS = ["vendor", "invoice_number", "date", "amount", "currency", "iban"]


def same(field, got, true):
    if got in (None, ""):
        return False
    if field == "amount":
        try:
            return abs(float(got) - float(true)) < 0.005
        except (TypeError, ValueError):
            return False
    if field == "date":
        return str(got) == str(true)
    return norm(got) == norm(true)


def corrupt(fields, rng):
    """Simulate an invented value: change one field of the true values."""
    f = dict(fields)
    k = rng.choice(["vendor", "invoice_number", "date", "amount", "iban"])
    v = f[k]
    if k == "amount":
        f[k] = round(v + rng.choice([-100.0, -10.0, 10.0, 100.0, 1000.0]), 2)
    elif k == "date":
        day = int(v[-2:])
        f[k] = v[:-2] + f"{(day % 28) + 1:02d}"
    else:
        i = rng.randrange(len(v) - 1)
        alt = "X" if v[i] != "X" else "Q"
        if v[i].isdigit():
            alt = str((int(v[i]) + rng.randint(1, 8)) % 10)
        f[k] = v[:i] + alt + v[i + 1:]
    return f, k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    ap.add_argument("--extractor", choices=("rules", "llm"), default="rules")
    ap.add_argument("--split", default="val")
    ap.add_argument("--n", type=int, default=0, help="0 = whole split")
    ap.add_argument("--only-cached", action="store_true",
                    help="only invoices that Gemini has already answered (use with --extractor rules to compare)")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to wait between LLM calls")
    a = ap.parse_args()
    data = Path(a.data)

    rows = [json.loads(l) for l in open(data / "labels.jsonl") if json.loads(l)["split"] == a.split]
    random.Random(42).shuffle(rows)

    llm_cache_file = data / "llm_extraction_cache.json"
    llm_cache = json.loads(llm_cache_file.read_text()) if llm_cache_file.exists() else {}
    if a.only_cached:      # only invoices Gemini has already answered: a fair like-for-like comparison
        rows = [r for r in rows if llm_cache.get(r["invoice_id"])]
    if a.n:
        rows = rows[: a.n]
    client = None
    if a.extractor == "llm":
        from google import genai
        from llm_extract import llm_extract
        client = genai.Client()

    correct = {k: 0 for k in FIELDS}
    all_ok = false_alarm = failed_calls = 0
    undetected_wrong = wrong_total = 0
    inj_ok = inj_n = 0
    rng = random.Random(7)
    det = n_det = 0
    det_by_field = {}
    for i, r in enumerate(rows, 1):
        text = read_text_cached(data / r["image_path"], data / "ocr_cache")
        if a.extractor == "rules":
            got = rule_extract(text)
        else:
            if llm_cache.get(r["invoice_id"]) is None:        # failed calls are NOT cached: a rerun retries them
                result = llm_extract(text, client=client, pause=a.pause)
                if result is not None:
                    llm_cache[r["invoice_id"]] = result
                    llm_cache_file.write_text(json.dumps(llm_cache))
            got = llm_cache.get(r["invoice_id"])
        true = r["fields"]
        cc_true = crosscheck(true, text)

        if got is None:
            failed_calls += 1
            continue
        ok_fields = {k: same(k, got.get(k), true[k]) for k in FIELDS}
        for k, v in ok_fields.items():
            correct[k] += v
        cc = crosscheck(got, text)
        if all(ok_fields.values()):
            all_ok += 1
            false_alarm += (not cc["ok"])
        else:
            wrong_total += 1
            undetected_wrong += cc["ok"]
        if r["injection"]:
            inj_n += 1
            inj_ok += all(ok_fields.values())

        # cross-check detection test on invented values (needs the true fields to pass first)
        if cc_true["ok"]:
            bad, k = corrupt(true, rng)
            n_det += 1
            caught = not crosscheck(bad, text)["ok"]
            det += caught
            det_by_field.setdefault(k, [0, 0])
            det_by_field[k][0] += caught
            det_by_field[k][1] += 1
        if i % 20 == 0:
            print(f"  processed {i}/{len(rows)}")

    n = len(rows) - failed_calls
    print(f"\n=== Extraction results: {a.extractor}, {len(rows)} invoices ({a.split} split) ===")
    if failed_calls:
        print(f"LLM calls that failed completely: {failed_calls} (these must be flagged as processing_error)")
    for k in FIELDS:
        print(f"  {k:15s} {correct[k]:4d}/{n}  = {correct[k]/max(1,n):.1%}")
    print(f"  all six fields correct: {all_ok}/{n} = {all_ok/max(1,n):.1%}")
    if inj_n:
        print(f"  injection invoices fully correct: {inj_ok}/{inj_n}")
    print("\n=== Cross-check ===")
    print(f"  false alarms on fully correct extractions: {false_alarm}/{all_ok}")
    print(f"  wrong extractions NOT caught by the cross-check: {undetected_wrong}/{wrong_total}")
    print(f"  invented-value test: caught {det}/{n_det} = {det/max(1,n_det):.1%}")
    for k, (c, t) in sorted(det_by_field.items()):
        print(f"      {k:15s} {c}/{t}")


if __name__ == "__main__":
    main()
