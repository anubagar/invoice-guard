"""Small drawing helpers shared by the invoice renderer and the tampering functions."""
from PIL import ImageFont

W, H = 1240, 1754                       # A4 at about 150 dpi
TOTALS_BBOX = (540, 1050, 1180, 1370)   # totals block: stamp zone + totals text (CNN input region)
STAMP_COLOR = (200, 40, 40)

_font_cache = {}


def get_font(size):
    """Scalable font that works on Windows, Mac and Linux without extra installs."""
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for name in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):
        try:
            font = ImageFont.truetype(name, size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default(size=size)   # needs Pillow >= 10.1
    _font_cache[size] = font
    return font


def money(currency, amount):
    return f"{currency} {amount:,.2f}"


def draw_stamp(draw, cx, cy, r, date_text):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=STAMP_COLOR, width=5)
    draw.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], outline=STAMP_COLOR, width=2)
    f1, f2 = get_font(26), get_font(18)
    draw.text((cx, cy - 12), "RECEIVED", font=f1, fill=STAMP_COLOR, anchor="mm")
    draw.text((cx, cy + 22), date_text, font=f2, fill=STAMP_COLOR, anchor="mm")
