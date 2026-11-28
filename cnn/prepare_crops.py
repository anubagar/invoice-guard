"""
Day 2 - Step 1: cut the totals block out of every invoice and pack it into arrays for the CNN.

The totals block (stamp zone + subtotal/tax/total) is a FIXED region of the invoice,
defined in generator/drawing.py as TOTALS_BBOX. Each crop is converted to grayscale and
resized to 256 x 128 pixels (width x height).

Usage (from inside the cnn/ folder):
    python prepare_crops.py                          # 256 x 128 (default)
    python prepare_crops.py --width 384 --height 192 # larger crops keep small edits visible

Outputs (in ../data):
    crops/<split>/<invoice_id>.png   small crop images, for looking at
    crops.npz                        arrays used by train_cnn.py
Labels: y2 = 0 clean / 1 tampered;  y4 = 0 clean / 1 altered_amount / 2 pasted_patch / 3 stamp_shift
Note: 'tampered' only means VISUAL tampering. Invoices with compliance problems
(duplicate, unknown vendor, ...) have untouched images and count as clean here.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.append(str(Path(__file__).resolve().parent.parent / "generator"))
from drawing import TOTALS_BBOX  # noqa: E402

CROP_W, CROP_H = 256, 128
CLASS4 = {"none": 0, "altered_amount": 1, "pasted_patch": 2, "stamp_shift": 3}


def crop_totals(img, bbox=TOTALS_BBOX, size=(CROP_W, CROP_H)):  # size = (width, height)
    """Grayscale crop of the totals block, resized. Reused later at prediction time."""
    return img.convert("L").crop(tuple(bbox)).resize(size, Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    ap.add_argument("--width", type=int, default=CROP_W)
    ap.add_argument("--height", type=int, default=CROP_H)
    a = ap.parse_args()
    data = Path(a.data)
    size = (a.width, a.height)

    rows = [json.loads(line) for line in open(data / "labels.jsonl")]
    store = {s: {"X": [], "y2": [], "y4": [], "ids": [], "hard": [], "ttype": []}
             for s in ("train", "val", "test")}

    for i, r in enumerate(rows, 1):
        s = r["split"]
        crop = crop_totals(Image.open(data / r["image_path"]), size=size)
        (data / "crops" / s).mkdir(parents=True, exist_ok=True)
        crop.save(data / "crops" / s / f"{r['invoice_id']}.png")
        d = store[s]
        d["X"].append(np.asarray(crop, dtype=np.uint8))
        d["y2"].append(0 if r["tamper_type"] == "none" else 1)
        d["y4"].append(CLASS4[r["tamper_type"]])
        d["ids"].append(r["invoice_id"])
        d["hard"].append(bool(r["hard_case"]))
        d["ttype"].append(r["tamper_type"])
        if i % 300 == 0:
            print(f"  cropped {i}/{len(rows)}")

    arrays = {}
    for s, d in store.items():
        arrays[f"X_{s}"] = np.stack(d["X"])
        arrays[f"y2_{s}"] = np.array(d["y2"], dtype=np.int64)
        arrays[f"y4_{s}"] = np.array(d["y4"], dtype=np.int64)
        arrays[f"ids_{s}"] = np.array(d["ids"])
        arrays[f"hard_{s}"] = np.array(d["hard"])
        arrays[f"ttype_{s}"] = np.array(d["ttype"])
    np.savez_compressed(data / "crops.npz", **arrays)

    print("\nSaved", data / "crops.npz")
    for s in ("train", "val", "test"):
        y = arrays[f"y2_{s}"]
        print(f"  {s:5s}: {len(y):4d} crops, shape {arrays[f'X_{s}'].shape[1:]}, "
              f"clean={int((y == 0).sum())}, tampered={int((y == 1).sum())}")


if __name__ == "__main__":
    main()
