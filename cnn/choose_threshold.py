"""Show the trade-off between catching forgeries and false alarms, and (optionally) pick a new threshold.

Usage (inside cnn/, after train_cnn.py):
    python choose_threshold.py                          # print the table only
    python choose_threshold.py --target-recall 0.90 --save   # choose the highest threshold with recall >= 0.90 and save it

Uses the VALIDATION split only. The test split stays untouched for the final evaluation.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from train_cnn import confusion, load_split, p_tampered, pick_threshold


def table(y, p, thresholds):
    rows = []
    for t in thresholds:
        tn, fp, fn, tp = confusion(y, (p >= t).astype(int))
        rows.append({"threshold": round(float(t), 2), "forgeries_caught": tp / max(1, tp + fn),
                     "clean_flagged": fp / max(1, fp + tn), "missed": fn, "false_alarms": fp})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    ap.add_argument("--target-recall", type=float, default=None)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    import keras
    model = keras.models.load_model("model.keras")
    meta = json.load(open("threshold.json"))
    npz = np.load(Path(a.data) / "crops.npz")
    X, _, y2, _, _ = load_split(npz, "val", meta.get("classes", 2))
    p = p_tampered(model, X)

    print(f"{'threshold':>9} {'forgeries caught':>17} {'clean flagged':>14} {'missed':>7} {'false alarms':>13}")
    for r in table(y2, p, [0.05, 0.1, 0.14, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]):
        print(f"{r['threshold']:>9.2f} {r['forgeries_caught']:>16.1%} {r['clean_flagged']:>14.1%} "
              f"{r['missed']:>7d} {r['false_alarms']:>13d}")
    print(f"\n(validation set: {int((y2 == 1).sum())} tampered, {int((y2 == 0).sum())} clean; "
          "with so few examples each number can move by several points)")

    if a.target_recall is not None:
        t = pick_threshold(y2, p, a.target_recall)
        print(f"\nHighest threshold with at least {a.target_recall:.0%} of forgeries caught: {t}")
        if a.save:
            meta.update({"threshold": t, "target_recall": a.target_recall})
            json.dump(meta, open("threshold.json", "w"), indent=2)
            print("Saved to threshold.json. Re-run train_cnn.py's metrics or the pipeline to use it.")


if __name__ == "__main__":
    main()
