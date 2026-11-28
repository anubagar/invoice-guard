"""Draws docs/architecture.png (needs only Pillow).  Run from anywhere:  python docs/make_diagram.py"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "architecture.png"
W, H = 1800, 1290


def font(size, bold=False):
    names = (["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"] if bold else []) + ["DejaVuSans.ttf", "Arial.ttf", "arial.ttf"]
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def wrap(d, text, f, max_w):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if d.textlength(t, font=f) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def box(d, xy, fill, outline, width=3, radius=18):
    d.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def arrow(d, p, q, color=(60, 70, 90), width=4, head=14):
    d.line([p, q], fill=color, width=width)
    (x1, y1), (x2, y2) = p, q
    if x1 == x2:
        s = 1 if y2 > y1 else -1
        d.polygon([(x2, y2), (x2 - head // 1.5, y2 - s * head), (x2 + head // 1.5, y2 - s * head)], fill=color)
    else:
        s = 1 if x2 > x1 else -1
        d.polygon([(x2, y2), (x2 - s * head, y2 - head // 1.5), (x2 - s * head, y2 + head // 1.5)], fill=color)


def step(d, x, y, w, h, n, title, body, tools, accent=(40, 90, 170), fill=(255, 255, 255)):
    box(d, (x, y, x + w, y + h), fill, accent, 4)
    d.ellipse((x + 14, y + 14, x + 56, y + 56), fill=accent)
    d.text((x + 35, y + 35), str(n), font=font(26, True), fill="white", anchor="mm")
    d.text((x + 70, y + 35), title, font=font(30, True), fill=(20, 30, 50), anchor="lm")
    ty = y + 72
    for ln in wrap(d, body, font(21), w - 32):
        d.text((x + 16, ty), ln, font=font(21), fill=(40, 45, 60))
        ty += 28
    ty = y + h - 16
    lines = wrap(d, tools, font(19), w - 32)
    for ln in reversed(lines):
        d.text((x + 16, ty), ln, font=font(19, True), fill=accent, anchor="ls")
        ty -= 25


img = Image.new("RGB", (W, H), (250, 251, 253))
d = ImageDraw.Draw(img)
d.text((W // 2, 38), "Invoice Guard: architecture", font=font(48, True), fill=(20, 30, 50), anchor="mm")
d.text((W // 2, 84), "Image tamper check + invoice reading + policy checks, with a safe decision and a human in control. Synthetic data only.",
       font=font(23), fill=(90, 100, 120), anchor="mm")

box(d, (100, 120, 1700, 205), (236, 238, 243), (120, 130, 150))
d.text((900, 148), "Streamlit interface", font=font(30, True), fill=(20, 30, 50), anchor="mm")
d.text((900, 183), "pick or upload an invoice   |   result and checks   |   human confirm or override   |   audit log   |   metrics",
       font=font(22), fill=(60, 70, 90), anchor="mm")
arrow(d, (900, 205), (900, 250))

box(d, (60, 250, 1740, 835), (232, 240, 252), (110, 150, 205), 3, 26)
d.text((90, 272), "LangGraph agent: 8 steps. Any error becomes a flag for a person, never an approval.", font=font(27, True), fill=(30, 60, 120), anchor="lm")

bw, bh, gap, x0 = 380, 235, 40, 80
xs = [x0 + i * (bw + gap) for i in range(4)]
ya, yb = 315, 575
rowA = [
    (1, "Read", "OCR turns the invoice image into text.", "Tesseract"),
    (2, "Extract", "Six fields are read from the text. Cross-check: every value must appear in the OCR text.", "Rules or Gemini (JSON schema)"),
    (3, "Inspect", "A CNN scores the totals block (256 x 128) for tampering. Flag at or above the threshold (0.14).", "Keras / TensorFlow CNN"),
    (4, "Check", "Vendor known, not a duplicate, IBAN valid and matching, within limit, date OK; hidden instructions detected.", "MCP ledger + IBAN servers"),
]
rowB = [
    (5, "Decide", "Plain Python, no AI: reject > flag > approve. Any missing or bad input means flag.", "decision.py (tested on 184,320 cases)"),
    (6, "Retrieve", "Finds the policy rule to cite for this decision.", "Chroma + MiniLM embeddings (Hugging Face)"),
    (7, "Explain", "Writes a plain explanation. It cannot change the decision.", "Template, or Gemini (optional)"),
    (8, "Record", "Audit entry, and an alert file for flags and rejects. The analyst confirms or overrides.", "MCP ledger + notify servers"),
]
for i, (n, t, b, tl) in enumerate(rowA):
    step(d, xs[i], ya, bw, bh, n, t, b, tl)
for i, (n, t, b, tl) in enumerate(rowB):
    accent = (190, 110, 20) if n == 5 else (40, 90, 170)
    step(d, xs[i], yb, bw, bh, n, t, b, tl, accent=accent, fill=(255, 250, 238) if n == 5 else (255, 255, 255))
for i in range(3):
    arrow(d, (xs[i] + bw + 2, ya + bh // 2), (xs[i + 1] - 2, ya + bh // 2))
    arrow(d, (xs[i] + bw + 2, yb + bh // 2), (xs[i + 1] - 2, yb + bh // 2))
# elbow from step 4 down and back to step 5
cx4, cx5, mid = xs[3] + bw // 2, xs[0] + bw // 2, ya + bh + 12 + (yb - ya - bh) // 2 - 12
d.line([(cx4, ya + bh + 2), (cx4, mid)], fill=(60, 70, 90), width=4)
d.line([(cx4, mid), (cx5, mid)], fill=(60, 70, 90), width=4)
arrow(d, (cx5, mid), (cx5, yb - 2))

arrow(d, (900, 835), (900, 885))
d.text((90, 905), "Tools and data", font=font(27, True), fill=(30, 90, 60), anchor="lm")
tools = [
    ("MCP: ledger", "lookup_vendor, check_duplicate, log_audit, record_human_decision, get_audit_log (SQLite)"),
    ("MCP: iban-validator", "validate_iban: length per country and mod-97 check digits"),
    ("MCP: notify", "send_alert: mock, writes a file in outbox/ and sends nothing"),
    ("Chroma vector DB", "8 policy documents, 25 rules, 11 reason codes; embeddings: all-MiniLM-L6-v2"),
    ("Models and APIs", "Trained CNN (model.keras); Gemini API for optional extraction and explanations (free-tier limits)"),
]
tw, tgap, tx0, ty, th = 316, 30, 50, 940, 235
for i, (t, b) in enumerate(tools):
    x = tx0 + i * (tw + tgap)
    box(d, (x, ty, x + tw, ty + th), (234, 246, 238), (60, 140, 95), 3)
    d.text((x + 16, ty + 18), t, font=font(24, True), fill=(20, 80, 50))
    yy = ty + 62
    for ln in wrap(d, b, font(21), tw - 30):
        d.text((x + 16, yy), ln, font=font(21), fill=(40, 55, 45))
        yy += 28
d.text((W // 2, 1222), "Safety by design: the decision is code, not an AI model. Text inside an invoice is data and is never obeyed.",
       font=font(23, True), fill=(120, 40, 40), anchor="mm")
d.text((W // 2, 1254), "Every failure becomes a flag. All data is synthetic: no real invoices, vendors, accounts or bank data.",
       font=font(21), fill=(90, 100, 120), anchor="mm")
img.save(OUT)
print("wrote", OUT)
