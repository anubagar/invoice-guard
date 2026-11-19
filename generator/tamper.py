"""Three tampering functions. Each takes the image and the invoice meta dict,
edits the image in place and returns an info dict describing what was done.
hard=True makes the edit subtle (small change, same font size, tiny offsets)."""
from PIL import ImageDraw

from drawing import TOTALS_BBOX, get_font, draw_stamp, money

WHITE = (255, 255, 255)


def _change_amount(amount, limit, rng, hard):
    """Return a different amount, kept under the vendor limit so the tampering is the only problem."""
    for _ in range(50):
        if hard:   # small change: last integer digit or cents
            new = amount + rng.choice([-9, -7, -3, 3, 7, 9, -0.5, 0.5, 1.0])
        else:      # visible change: alter a leading digit
            s = str(int(amount))
            i = 1 if len(s) > 2 else 0
            d = rng.choice([c for c in "0123456789" if c != s[i] and not (i == 0 and c == "0")])
            new = float(s[:i] + d + s[i + 1:]) + (amount - int(amount))
        new = round(new, 2)
        if new != amount and 0 < new <= limit:
            return new
    return round(amount - 1, 2)


def alter_amount(img, meta, rng, hard=False):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = meta["total_bbox"]
    d.rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], fill=WHITE)          # white-out
    old = meta["amount"]
    new = _change_amount(old, meta["limit"], rng, hard)
    size = meta["total_font"] + (0 if hard else rng.choice([-3, -2, 2, 3]))
    dy = rng.choice([-1, 1]) if hard else rng.choice([-4, -3, 3, 4])
    text = money(meta["currency"], new)
    d.text((x1, y1 + dy), text, font=get_font(size), fill=(0, 0, 0), anchor="rd")
    meta["amount"] = new
    return {"tamper_type": "altered_amount", "original_amount": old, "new_amount": new}


def paste_patch(img, meta, rng, hard=False):
    if hard:   # small, low-contrast patch taken from a nearly blank area, placed next to the total
        pw, ph = 90, 30
        sx, sy = rng.randint(80, 400), rng.randint(300, 330)
        dx, dy = rng.randint(960, 1060), meta["total_bbox"][1] - ph - 6
    else:      # clear patch copied from the item table into the totals block
        pw, ph = 170, 50
        sx, sy = rng.randint(80, 300), rng.randint(560, 700)
        dx, dy = rng.randint(560, 960), rng.randint(1305, 1318)
    patch = img.crop((sx, sy, sx + pw, sy + ph))
    img.paste(patch, (dx, dy))
    return {"tamper_type": "pasted_patch", "src": [sx, sy], "dst": [dx, dy], "size": [pw, ph]}


def shift_stamp(img, meta, rng, hard=False):
    cx, cy, r = meta["stamp"]
    d = ImageDraw.Draw(img)
    off = rng.randint(8, 14) if hard else rng.randint(35, 70)
    ox, oy = rng.choice([-off, off]), rng.choice([-off, off])
    duplicate = (not hard) and rng.random() < 0.4
    if not duplicate:
        d.rectangle([cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8], fill=WHITE)   # erase original
    draw_stamp(d, cx + ox, cy + oy, r, meta["stamp_date"])
    return {"tamper_type": "stamp_shift", "offset": [ox, oy], "duplicate": duplicate}


TAMPERS = {"altered_amount": alter_amount, "pasted_patch": paste_patch, "stamp_shift": shift_stamp}
