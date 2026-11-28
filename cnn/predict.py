"""Tamper prediction for one invoice image (used by the agent from Day 7).

    from predict import predict_tamper
    result = predict_tamper('../data/invoices/INV00003.jpg')
    # {'p_tampered': 0.97, 'tampered': True, 'threshold': 0.62}

Needs model.keras and threshold.json (created by train_cnn.py) in this folder.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from prepare_crops import crop_totals

HERE = Path(__file__).resolve().parent
_model = None
_meta = None


def _load():
    global _model, _meta
    if _model is None:
        import keras
        _model = keras.models.load_model(HERE / "model.keras")
        _meta = json.load(open(HERE / "threshold.json"))
    return _model, _meta


def predict_tamper(image):
    """image: a file path or a PIL image. Returns the tamper probability and the yes/no verdict."""
    model, meta = _load()
    img = Image.open(image) if not isinstance(image, Image.Image) else image
    h, w = model.input_shape[1], model.input_shape[2]
    x = np.asarray(crop_totals(img, size=(w, h)), dtype="float32")[None, :, :, None] / 255.0
    p = float(1.0 - model.predict(x, verbose=0)[0][0])      # class 0 = clean
    return {"p_tampered": round(p, 4), "tampered": p >= meta["threshold"], "threshold": meta["threshold"]}


if __name__ == "__main__":
    import sys
    print(predict_tamper(sys.argv[1]))
