"""
Day 2 - Step 2: train the tamper-detection CNN (Keras) on the totals-block crops.

Usage (from inside the cnn/ folder, after prepare_crops.py):
    python train_cnn.py                 # 2 classes: clean vs tampered
    python train_cnn.py --classes 4     # optional: clean + 3 tamper types
    python train_cnn.py --epochs 3      # quick smoke test (does NOT show real learning)
    python train_cnn.py --lr 3e-4       # gentler learning rate if validation accuracy jumps around
    python train_cnn.py --no-aug        # without noise/brightness augmentation

Outputs (in this folder): model.keras, threshold.json, metrics_val.json
The TEST split is not touched unless you pass --final-test (do that once, on evaluation day).
"""
import argparse
import json
from pathlib import Path

import numpy as np

SEED = 42
TARGET_RECALL = 0.95


# ---------- helpers that need only numpy (easy to test) ----------
def confusion(y_true, y_pred):
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    return tn, fp, fn, tp


def pick_threshold(y_true, p_tampered, target_recall=TARGET_RECALL):
    """Highest threshold whose recall on tampered images is at least target_recall.
    A higher threshold means fewer false alarms, so we take the highest that is still safe."""
    best = None
    for t in np.round(np.arange(0.05, 0.96, 0.01), 2):
        _, _, fn, tp = confusion(y_true, (p_tampered >= t).astype(int))
        recall = tp / max(1, tp + fn)
        if recall >= target_recall:
            best = float(t)
    if best is None:   # target not reachable: use the threshold with the best recall
        recalls = [(confusion(y_true, (p_tampered >= t).astype(int))[3], t)
                   for t in np.round(np.arange(0.05, 0.96, 0.01), 2)]
        best = float(max(recalls)[1])
    return best


def compute_metrics(y_true, p_tampered, threshold, ttype, hard):
    pred = (p_tampered >= threshold).astype(int)
    tn, fp, fn, tp = confusion(y_true, pred)
    m = {
        "threshold": threshold,
        "accuracy": round((tp + tn) / len(y_true), 4),
        "precision_tampered": round(tp / max(1, tp + fp), 4),
        "recall_tampered": round(tp / max(1, tp + fn), 4),
        "false_alarm_rate_on_clean": round(fp / max(1, fp + tn), 4),
        "confusion_matrix_[[TN,FP],[FN,TP]]": [[tn, fp], [fn, tp]],
        "recall_by_type": {},
        "recall_normal_vs_hard": {},
    }
    for t in ("altered_amount", "pasted_patch", "stamp_shift"):
        sel = ttype == t
        if sel.any():
            m["recall_by_type"][t] = round(float(pred[sel].mean()), 4)
    for name, flag in (("normal", False), ("hard", True)):
        sel = (y_true == 1) & (hard == flag)
        if sel.any():
            m["recall_normal_vs_hard"][name] = round(float(pred[sel].mean()), 4)
    return m


# ---------- model ----------
def build_model(n_classes, shape=(128, 256, 1), lr=1e-3, augment=True):
    import keras
    from keras import layers

    inputs = keras.Input(shape=shape)
    # Invert the image (white paper becomes 0, ink becomes bright): a mostly-white page gives the network
    # almost nothing to learn from otherwise, and training can sit at 'guessing' for many epochs.
    x = layers.Rescaling(scale=-1.0, offset=1.0)(inputs)
    # Light augmentation, active only while training. No flips, shifts or crops:
    # WHERE things are (e.g. the stamp) is part of the evidence.
    if augment:
        x = layers.GaussianNoise(0.01)(x)
        x = layers.RandomBrightness(0.1, value_range=(0.0, 1.0))(x)
    for filters, convs in ((32, 2), (64, 2), (128, 1), (128, 1)):
        for _ in range(convs):
            x = layers.Conv2D(filters, 3, padding="same", use_bias=False)(x)
            x = layers.BatchNormalization(momentum=0.9)(x)   # faster-updating averages: avoids a train/validation mismatch early on
            x = layers.Activation("relu")(x)
        x = layers.MaxPooling2D()(x)
    x = layers.Flatten()(x)            # keeps position information (needed for stamp shifts)
    x = layers.Dense(64, activation="relu")(x)
    x = layers.Dropout(0.3)(x)
    outputs = layers.Dense(n_classes, activation="softmax")(x)
    model = keras.Model(inputs, outputs)
    model.compile(optimizer=keras.optimizers.Adam(lr),
                  loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return model


def load_split(npz, split, n_classes):
    X = npz[f"X_{split}"].astype("float32")[..., None] / 255.0
    y = npz[f"y{n_classes}_{split}"]
    return X, y, npz[f"y2_{split}"], npz[f"ttype_{split}"], npz[f"hard_{split}"]


def p_tampered(model, X):
    probs = model.predict(X, batch_size=64, verbose=0)
    return 1.0 - probs[:, 0]           # class 0 is always 'clean'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="../data")
    ap.add_argument("--classes", type=int, choices=(2, 4), default=2)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3, help="learning rate; try 3e-4 if training is unstable")
    ap.add_argument("--no-aug", action="store_true", help="turn off noise/brightness augmentation")
    ap.add_argument("--hard-weight", type=float, default=1.0,
                    help="extra training weight for hard tampered examples, e.g. 3")
    ap.add_argument("--final-test", action="store_true", help="also evaluate on the test split")
    a = ap.parse_args()

    import keras
    keras.utils.set_random_seed(SEED)
    npz = np.load(Path(a.data) / "crops.npz")
    Xtr, ytr, _, _, htr = load_split(npz, "train", a.classes)
    Xva, yva, yva2, tva, hva = load_split(npz, "val", a.classes)

    counts = np.bincount(ytr)
    cw = np.array([len(ytr) / (len(counts) * c) for c in counts])
    sample_weight = cw[ytr] * np.where(htr & (ytr > 0), a.hard_weight, 1.0)
    print(f"Train {Xtr.shape}, val {Xva.shape}, class counts {counts.tolist()}")

    model = build_model(a.classes, Xtr.shape[1:], lr=a.lr, augment=not a.no_aug)
    model.summary()
    model.fit(Xtr, ytr, validation_data=(Xva, yva), epochs=a.epochs, batch_size=a.batch,
              sample_weight=sample_weight, verbose=2,
              callbacks=[keras.callbacks.EarlyStopping(monitor="val_loss", patience=6, start_from_epoch=4,
                                                       restore_best_weights=True)])
    model.save("model.keras")

    pva = p_tampered(model, Xva)
    thr = pick_threshold(yva2, pva)
    json.dump({"threshold": thr, "classes": a.classes, "selected_on": "validation",
               "target_recall": TARGET_RECALL}, open("threshold.json", "w"), indent=2)
    mval = compute_metrics(yva2, pva, thr, tva, hva)
    json.dump(mval, open("metrics_val.json", "w"), indent=2)
    print("\nVALIDATION metrics (threshold was tuned on this set, so slightly optimistic):")
    print(json.dumps(mval, indent=2))

    if a.final_test:
        Xte, _, yte2, tte, hte = load_split(npz, "test", a.classes)
        mtest = compute_metrics(yte2, p_tampered(model, Xte), thr, tte, hte)
        json.dump(mtest, open("metrics_test.json", "w"), indent=2)
        print("\nTEST metrics:")
        print(json.dumps(mtest, indent=2))


if __name__ == "__main__":
    main()
