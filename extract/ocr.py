"""OCR helper: read the text of an invoice image with Tesseract (with an optional disk cache).

Windows: if Tesseract is not found, set the TESSERACT_CMD environment variable to the full path
of tesseract.exe (usually C:\\Program Files\\Tesseract-OCR\\tesseract.exe).
"""
import os
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps


def setup_tesseract():
    cmd = os.environ.get("TESSERACT_CMD")
    win = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    elif os.name == "nt" and Path(win).exists():
        pytesseract.pytesseract.tesseract_cmd = win


setup_tesseract()


def read_text(image_path):
    """Return the OCR text of one invoice image."""
    img = ImageOps.autocontrast(Image.open(image_path).convert("L"))
    return pytesseract.image_to_string(img)


def read_text_cached(image_path, cache_dir):
    """Same as read_text, but stores the result in cache_dir so each image is read only once."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / (Path(image_path).stem + ".txt")
    if f.exists():
        return f.read_text(encoding="utf-8")
    text = read_text(image_path)
    f.write_text(text, encoding="utf-8")
    return text
