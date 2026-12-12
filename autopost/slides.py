"""Draws one 1080x1920 slide per beat, in the reference video style.

Look: cream background, thin grid, small mono label top-left, one heavy
headline with a single accent word, and white "chip" cards.
The cartoon avatar is added later by the renderer.
"""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
PAD = 76
CARD_BOTTOM = 1060

BG = (243, 237, 228)
INK = (20, 20, 20)
ACCENT = (224, 83, 58)
MUTED = (146, 140, 131)
WHITE = (255, 255, 255)

FONT_DIR = Path("C:/Windows/Fonts")
_HEAVY = "ariblk.ttf"  # Arial Black
_MONO = "consola.ttf"  # Consolas


def _heavy(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / _HEAVY), size)


def _mono(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / _MONO), size)


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9%]+", "", word.lower())


# ---------------------------------------------------------------- avatar

def ensure_avatar(raw: Path, out: Path) -> Path:
    """Cut the green background out of the cartoon avatar once."""
    if out.exists():
        return out
    if not raw.exists():
        raise FileNotFoundError(f"avatar source not found: {raw}")

    img = Image.open(raw).convert("RGBA")
    pixels = img.load()
    width, height = img.size
    for y in range(height):
        for x in range(width):
            r, g, b, _ = pixels[x, y]
            if g > 80 and g - max(r, b) > 30:
                pixels[x, y] = (r, g, b, 0)
            elif g > 80 and g - max(r, b) > 10:
                # green spill on the outline: pull the green back down
                pixels[x, y] = (r, max(r, b), b, 255)

    box = img.getbbox()
    if box:
        img = img.crop(box)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


# ---------------------------------------------------------------- text

def _wrap(words: list[tuple[str, tuple]], font: ImageFont.FreeTypeFont, max_w: float, draw: ImageDraw.ImageDraw):
    space = draw.textlength(" ", font=font)
    lines: list[list[tuple[str, tuple]]] = []
    current: list[tuple[str, tuple]] = []
    width = 0.0
    for text, colour in words:
        part = draw.textlength(text, font=font)
        add = part if not current else space + part
        if current and width + add > max_w:
            lines.append(current)
            current = [(text, colour)]
            width = part
        else:
            current.append((text, colour))
            width += add
    if current:
        lines.append(current)
    return lines


def _accent_words(headline: str, accent: str) -> list[tuple[str, tuple]]:
    tokens = headline.split()
    wanted = {_norm(part) for part in str(accent or "").split() if part.strip()}
    marked = {_norm(tok) for tok in tokens if _norm(tok) in wanted and _norm(tok)}

    if not marked:
        with_digit = [tok for tok in tokens if any(ch.isdigit() for ch in tok)]
        if with_digit:
            marked = {_norm(with_digit[0])}

    return [(tok, ACCENT if _norm(tok) in marked else INK) for tok in tokens]


def _draw_headline(canvas: Image.Image, headline: str, accent: str, top: int) -> int:
    draw = ImageDraw.Draw(canvas)
    max_w = W - 2 * PAD
    words = _accent_words(headline, accent)

    for size in (104, 96, 88, 78, 70, 62):
        font = _heavy(size)
        lines = _wrap(words, font, max_w, draw)
        line_h = int(size * 1.14)
        if len(lines) <= 3 and top + len(lines) * line_h <= CARD_BOTTOM - 260:
            break

    y = top
    for line in lines:
        x = float(PAD)
        for text, colour in line:
            draw.text((x, y), text, font=font, fill=colour)
            x += draw.textlength(text, font=font) + draw.textlength(" ", font=font)
        y += line_h

    # accent rule under the headline
    bar_w = 240
    draw.rounded_rectangle([PAD, y + 14, PAD + bar_w, y + 22], radius=4, fill=ACCENT)
    return y + 22


def _draw_label(canvas: Image.Image, label: str) -> None:
    draw = ImageDraw.Draw(canvas)
    text = (label or "").strip()
    if not text:
        return
    if not text.startswith("//"):
        text = "// " + text
    draw.text((PAD, 92), text.lower(), font=_mono(36), fill=MUTED)


# ---------------------------------------------------------------- cards

def _chips(canvas: Image.Image, bullets: list[str], top: int) -> None:
    items = [str(b).strip() for b in bullets if str(b).strip()][:3]
    if not items:
        return
    avail = CARD_BOTTOM - top
    gap = 24
    height = min(158, int((avail - gap * (len(items) - 1)) / len(items)))
    if height < 96:
        return

    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)

    for index, item in enumerate(items):
        y0 = top + index * (height + gap)
        box = [PAD, y0, W - PAD, y0 + height]
        sd.rounded_rectangle(box, radius=34, fill=(0, 0, 0, 26))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    canvas.alpha_composite(shadow)

    draw = ImageDraw.Draw(canvas)
    for index, item in enumerate(items):
        y0 = top + index * (height + gap)
        box = [PAD, y0, W - PAD, y0 + height]
        draw.rounded_rectangle(box, radius=34, fill=WHITE)
        draw.rounded_rectangle(
            [PAD + 34, y0 + height / 2 - 22, PAD + 42, y0 + height / 2 + 22],
            radius=4,
            fill=ACCENT,
        )
        size = 54
        font = _heavy(size)
        while draw.textlength(item, font=font) > W - 2 * PAD - 130 and size > 30:
            size -= 4
            font = _heavy(size)
        draw.text((PAD + 74, y0 + (height - size * 1.2) / 2), item, font=font, fill=INK)


def _stat(canvas: Image.Image, stat: dict, top: int) -> None:
    value = str(stat.get("value", "")).strip()
    label = str(stat.get("label", "")).strip()
    if not value:
        return
    draw = ImageDraw.Draw(canvas)
    size = 300
    font = _heavy(size)
    while draw.textlength(value, font=font) > W - 2 * PAD and size > 80:
        size -= 10
        font = _heavy(size)
    vy = top + max(0, (CARD_BOTTOM - top - size) // 2 - 70)
    vx = (W - draw.textlength(value, font=font)) / 2
    draw.text((vx, vy), value, font=font, fill=ACCENT)

    if label:
        lfont = _mono(40)
        lw = draw.textlength(label, font=lfont)
        bottom = draw.textbbox((vx, vy), value, font=font)[3]
        draw.text(((W - lw) / 2, bottom + 10), label.upper(), font=lfont, fill=MUTED)


# ---------------------------------------------------------------- slide

def build_slide(scene: dict, index: int, out_path: Path) -> Path:
    canvas = Image.new("RGBA", (W, H), BG + (255,))

    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 60):
        gd.line([(x, 0), (x, H)], fill=(0, 0, 0, 8), width=1)
    for y in range(0, H, 60):
        gd.line([(0, y), (W, y)], fill=(0, 0, 0, 8), width=1)
    canvas = Image.alpha_composite(canvas, grid)

    _draw_label(canvas, str(scene.get("label", "")))
    headline = str(scene.get("headline", "")).strip() or f"Part {index + 1}"
    bottom = _draw_headline(canvas, headline, str(scene.get("accent", "")), 190)

    stat = scene.get("stat") or {}
    bullets = scene.get("bullets") or []
    top = bottom + 80
    if isinstance(stat, dict) and stat.get("value"):
        _stat(canvas, stat, top)
    elif bullets:
        _chips(canvas, list(bullets), top)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path)
    return out_path


def from_line(line: str, index: int) -> dict:
    return {"label": f"part {index + 1}", "headline": line.strip(), "accent": "", "bullets": []}
