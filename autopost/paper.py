"""Paper-collage short builder (portrait 1080x1920).

The look comes from the four video skills the channel uses (Bang Motion,
Vox Explainer, Huashu Art Motion, Claude Drawing): aged cream paper, torn
paper cards, tape strips, halftone dots, ink-wash shapes, one crimson accent
and big condensed type. Everything is drawn in code with Pillow, so no
network, no paid key and no browser is needed.

Voice stays Kokoro (same as the rest of the channel): ``studio/bin/voice.py``
writes ``voice/NNN.wav`` + ``voice/NNN.json`` and this module fits the picture
and the captions to those word timings.

  python -m autopost.paper docmachine/videos/<slug> [--music epic] [--preview]

Output: ``<slug>.mp4`` (or ``preview.mp4``) next to ``script.json``.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 30
LEAD = 0.32          # silence before the narrator starts in a scene
PAUSE = 0.42         # breath after a scene
MIN_DUR = 2.6
SAFE_BOTTOM = H - 470   # captions live below this line

PAPER = (243, 233, 210)
CARD = (252, 247, 235)
INK = (22, 35, 63)
RED = (184, 50, 42)
GOLD = (201, 162, 39)
GREY = (88, 100, 124)
TAPE = (224, 208, 168)

_FONT_DIR = Path(__file__).resolve().parent.parent / "docmachine" / "studio" / "core" / "fonts"
_FONTS = {
    "heavy": "Anton-Regular.ttf",
    "black": "ArchivoBlack-Regular.ttf",
    "body": "Inter.ttf",
    "serif": "Cormorant.ttf",
    "hand": "Caveat.ttf",
}
_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(str(_FONT_DIR / _FONTS.get(kind, _FONTS["body"])), size)
    return _cache[key]


# --------------------------------------------------------------------- paper
def _noise(w: int, h: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = rng.normal(0, 7.0, (h // 2, w // 2)).astype(np.float32)
    return Image.fromarray(np.clip(base + 128, 0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)


def paper_bg(seed: int = 1) -> Image.Image:
    """Aged cream paper: soft fibres, a few stains, gentle vignette."""
    bg = Image.new("RGB", (W, H), PAPER)
    grain = _noise(W, H, seed).convert("L").point(lambda v: int(128 + (v - 128) * 1.6))
    bg = ImageChops.overlay(bg, Image.merge("RGB", (grain, grain, grain)))
    d = ImageDraw.Draw(bg, "RGBA")
    rng = random.Random(seed)
    for _ in range(24):                                    # stains
        x, y = rng.randint(-100, W), rng.randint(-100, H)
        rx, ry = rng.randint(90, 280), rng.randint(90, 280)
        d.ellipse([x, y, x + rx, y + ry], fill=(198, 176, 138, rng.randint(3, 9)))
    for _ in range(50):                                    # fibres
        x, y = rng.randint(0, W), rng.randint(0, H)
        d.line([x, y, x + rng.randint(-40, 40), y + rng.randint(-6, 6)], fill=(255, 252, 240, 26), width=1)
    vign = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vign).ellipse([-W * 0.4, -H * 0.32, W * 1.4, H * 1.32], fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(150))
    bg = Image.composite(bg, Image.new("RGB", (W, H), (226, 211, 182)), vign)
    return bg


def halftone(size: int, color=INK, gap: int = 16, rmax: float = 4.6) -> Image.Image:
    """Dot field that fades out downward."""
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    for y in range(0, size, gap):
        for x in range(0, size, gap):
            fade = 1.0 - (y / max(size, 1)) * 0.92
            r = rmax * max(0.12, fade)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(*color, 40))
    return tile


def torn_card(img: Image.Image, box, fill=CARD, seed: int = 3, rot: float = 0.0,
              shadow: bool = True, edge: int = 3) -> None:
    """A paper card with hand-torn edges, optionally tilted, cast shadow."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    pad = 40
    layer = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    rng = random.Random(seed)

    def run(a: int, b: int, step: int = 16) -> list[int]:
        return [rng.randint(-edge, edge) for _ in range(max(2, int(abs(b - a) / step) + 1))]

    poly: list[tuple[float, float]] = []
    offsets = run(0, w)
    for i, off in enumerate(offsets):
        poly.append((pad + i * (w / (len(offsets) - 1)), pad + off))
    offsets = run(0, h)
    for i, off in enumerate(offsets):
        poly.append((pad + w + off, pad + i * (h / (len(offsets) - 1))))
    offsets = run(0, w)
    for i, off in enumerate(reversed(offsets)):
        poly.append((pad + i * (w / (len(offsets) - 1)), pad + h + off))
    offsets = run(0, h)
    for i, off in enumerate(offsets):
        poly.append((pad + off, pad + h - i * (h / (len(offsets) - 1))))

    if shadow:
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(px + 4, py + 10) for px, py in poly], fill=(60, 46, 30, 46))
        layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(layer)
    d.polygon(poly, fill=(*fill, 255))
    d.line(poly + [poly[0]], fill=(196, 176, 142, 110), width=2)
    if rot:
        layer = layer.rotate(rot, resample=Image.BICUBIC, expand=False)
    img.alpha_composite(layer, (x0 - pad, y0 - pad))


def tape(img: Image.Image, cx: int, cy: int, w: int = 190, ang: float = -24.0) -> None:
    strip = Image.new("RGBA", (w, 62), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    d.rectangle([0, 6, w, 56], fill=(*TAPE, 165))
    d.line([0, 6, w, 6], fill=(255, 250, 232, 80), width=2)
    d.line([0, 56, w, 56], fill=(178, 160, 124, 80), width=2)
    strip = strip.rotate(ang, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(strip, (int(cx - strip.width / 2), int(cy - strip.height / 2)))


def soft_blob(img: Image.Image, cx, cy, rx, ry, color=(186, 162, 120, 54), seed: int = 5, blur: int = 40) -> None:
    """Organic ink wash: overlapping ellipses, blurred, so the edge stays soft."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = random.Random(seed)
    for _ in range(18):
        ox, oy = rng.randint(-int(rx * 0.35), int(rx * 0.35)), rng.randint(-int(ry * 0.35), int(ry * 0.35))
        s = rng.uniform(0.55, 0.95)
        d.ellipse([cx + ox - rx * s, cy + oy - ry * s, cx + ox + rx * s, cy + oy + ry * s], fill=color)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


# --------------------------------------------------------------------- text
def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit(text: str, kind: str, size: int, max_w: int, max_lines: int = 3) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    while size > 38:
        f = font(kind, size)
        lines = wrap(text, f, max_w)
        if len(lines) <= max_lines and max((f.getlength(x) for x in lines), default=0) <= max_w:
            return f, lines
        size -= 6
    return font(kind, 38), wrap(text, font(kind, 38), max_w)


def block(draw, xy, lines, f, fill, gap: float = 1.06, align="left") -> int:
    x, y = xy
    step = int(f.size * gap)
    tops = []
    for line in lines:
        wpx = f.getlength(line)
        px = x if align == "left" else (x - wpx / 2 if align == "center" else x - wpx)
        draw.text((px, y), line, font=f, fill=fill)
        y += step
    return y


def caps(draw, xy, text: str, size: int, fill, tracking: float = 3.4, kind="body") -> None:
    f = font(kind, size)
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + tracking


# --------------------------------------------------------------------- shapes
def pin(draw, cx, cy, s=1.0, color=RED) -> None:
    r = int(30 * s)
    draw.ellipse([cx - r, cy - r * 2, cx + r, cy], fill=color)
    draw.polygon([(cx - r * 0.86, cy - r * 0.72), (cx + r * 0.86, cy - r * 0.72), (cx, cy + r * 0.42)], fill=color)
    draw.ellipse([cx - r * 0.36, cy - r * 1.36, cx + r * 0.36, cy - r * 0.64], fill=CARD)


def dashed_curve(draw, pts, color=RED, width=9, dash=20, gap=14) -> None:
    curve = []
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        for k in range(23):
            t = k / 22
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            curve.append((x, y))
    on, seg = True, 0.0
    for i in range(1, len(curve)):
        seg += math.dist(curve[i - 1], curve[i])
        if on:
            draw.line([curve[i - 1], curve[i]], fill=color, width=width)
        if on and seg >= dash:
            on, seg = False, 0.0
        elif not on and seg >= gap:
            on, seg = True, 0.0


# --------------------------------------------------------------------- scenes
def _header(d, kicker: str) -> None:
    caps(d, (86, 132), kicker.upper()[:38], 26, INK)
    d.line([86, 182, 86 + 92, 182], fill=RED, width=6)


def scene_title(img, d, sc, idx, total):
    soft_blob(img, W * 0.82, 300, 230, 260, (176, 150, 108, 46), seed=idx)
    img.alpha_composite(halftone(560, INK, 18, 5.0), (0, H - 900))
    _header(d, sc.get("kicker", "A STORY IN PAPER"))
    f, lines = fit(sc.get("title", "").upper(), "heavy", 128, W - 172, 3)
    y = block(d, (86, 300), lines, f, INK, 0.98)
    d.line([86, y + 22, 86 + 150, y + 22], fill=RED, width=10)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "serif", 56, W - 200, 2)
        block(d, (86, y + 68), sub, fs, GREY, 1.14)
    pin(d, W - 210, H - 620, 2.2)
    dashed_curve(d, [(120, H - 640), (330, H - 742), (600, H - 620), (W - 240, H - 660)], RED, 7)


def scene_big(img, d, sc, idx, total):
    torn_card(img, (86, 320, W - 86, 1180), CARD, seed=idx, rot=-1.0)
    tape(img, 240, 320, 210, -18)
    tape(img, W - 240, 1180, 210, 14)
    d.text((150, 400), str(sc.get("n", idx + 1)).zfill(2), font=font("heavy", 200), fill=RED)
    f, lines = fit(sc.get("title", "").upper(), "heavy", 100, W - 320, 3)
    block(d, (152, 670), lines, f, INK, 0.98)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "body", 42, W - 320, 3)
        block(d, (152, 990), sub, fs, GREY, 1.22)
    _header(d, sc.get("kicker", "PART"))


def scene_fact(img, d, sc, idx, total):
    _header(d, sc.get("kicker", "THE NUMBER"))
    soft_blob(img, W * 0.5, 700, 340, 230, (184, 158, 116, 40), seed=idx + 2, blur=46)
    value = str(sc.get("value", ""))
    suffix = str(sc.get("suffix", ""))
    f = font("heavy", 300)
    while f.getlength(value) > (W - 240) and f.size > 90:
        f = font("heavy", f.size - 10)
    fs = font("heavy", 120)
    wv = f.getlength(value)
    ws = fs.getlength(suffix) if suffix else 0
    baseline = 790
    x = (W - (wv + ws + (8 if suffix else 0))) / 2
    d.text((x, baseline), value, font=f, fill=RED, anchor="ls")
    if suffix:
        d.text((x + wv + 8, baseline - 14), suffix, font=fs, fill=RED, anchor="ls")
    f2, lines = fit(sc.get("label", ""), "heavy", 74, W - 240, 3)
    block(d, (W / 2, 880), lines, f2, INK, 1.02, "center")
    d.line([W / 2 - 130, 1100, W / 2 + 130, 1100], fill=INK, width=7)
    if sc.get("note"):
        f3, note = fit(sc["note"], "serif", 48, W - 280, 3)
        block(d, (W / 2, 1150), note, f3, GREY, 1.18, "center")


def scene_timeline(img, d, sc, idx, total):
    _header(d, sc.get("kicker", "THE TIMELINE"))
    top = 300
    if sc.get("title"):
        f, lines = fit(sc["title"].upper(), "heavy", 78, W - 172, 2)
        block(d, (86, 240), lines, f, INK, 1.0)
        top = 300 + len(lines) * 84
    events = sc.get("events") or []
    bottom = SAFE_BOTTOM - 40
    step = min(210, int((bottom - top) / max(len(events), 1)))
    if len(events) > 1:
        d.line([196, top + 14, 196, top + step * (len(events) - 1) + 14], fill=GREY, width=4)
    for i, ev in enumerate(events):
        cy = top + i * step
        hot = i == len(events) - 1
        d.ellipse([196 - 16, cy - 4, 196 + 16, cy + 28], fill=RED if hot else INK)
        d.text((252, cy - 24), str(ev.get("when", "")), font=font("heavy", 60), fill=RED if hot else INK)
        fe, lines = fit(str(ev.get("label", "")), "body", 42, W - 400, 2)
        block(d, (252, cy + 44), lines, fe, INK if hot else GREY, 1.16)


def scene_points(img, d, sc, idx, total):
    _header(d, sc.get("kicker", "WHAT MATTERS"))
    top = 300
    if sc.get("title"):
        f, lines = fit(sc["title"].upper(), "heavy", 78, W - 172, 2)
        block(d, (86, 235), lines, f, INK, 1.0)
        top = 300 + len(lines) * 84
    items = (sc.get("items") or [])[:4]
    height = min(230, int((SAFE_BOTTOM - top) / max(len(items), 1)) - 26)
    for i, item in enumerate(items):
        y0 = top + i * (height + 24)
        torn_card(img, (86, y0, W - 86, y0 + height), CARD if i % 2 == 0 else (247, 240, 222), seed=idx * 10 + i)
        d.text((146, y0 + height / 2 - 46), str(i + 1), font=font("heavy", 78), fill=RED)
        f, lines = fit(str(item.get("text", "")), "body", 44, W - 390, 2)
        block(d, (250, y0 + height / 2 - (len(lines) * 54) / 2), lines, f, INK, 1.14)


def scene_quote(img, d, sc, idx, total):
    torn_card(img, (86, 480, W - 86, 1280), CARD, seed=idx + 5, rot=0.7)
    d.text((120, 470), "“", font=font("serif", 300), fill=RED)
    f, lines = fit(sc.get("text", ""), "serif", 74, W - 320, 6)
    block(d, (170, 700), lines, f, INK, 1.16)
    if sc.get("by"):
        caps(d, (172, 720 + len(lines) * 90), sc["by"].upper()[:36], 26, GREY)
    _header(d, sc.get("kicker", "A LINE TO KEEP"))


def scene_map(img, d, sc, idx, total):
    _header(d, sc.get("kicker", "ON THE MAP"))
    panel = (64, 240, W - 64, SAFE_BOTTOM - 20)
    torn_card(img, panel, (236, 228, 206), seed=idx + 7, rot=-0.5)
    px0, py0, px1, py1 = panel
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
    soft_blob(img, cx, cy, 300, 230, (120, 140, 166, 120), seed=idx, blur=26)
    d.ellipse([cx - 250, cy - 210, cx + 250, cy + 210], outline=(70, 92, 120, 95), width=3)
    places = (sc.get("places") or [])[:4]
    pts = []
    for i, _place in enumerate(places):
        t = i / max(len(places) - 1, 1)
        pts.append((px0 + 140 + t * (px1 - px0 - 280), cy + (120 if i % 2 == 0 else -120)))
    if len(pts) >= 2:
        dashed_curve(d, pts, RED, 9, 22, 15)
    for i, (place, p) in enumerate(zip(places, pts)):
        pin(d, p[0], p[1], 1.0 if i == 0 else 0.85, RED if i == 0 else INK)
        label = str(place.get("name", ""))[:22]
        f = font("black", 34)
        tw = f.getlength(label)
        bx0 = min(max(p[0] - tw / 2 - 16, px0 + 24), px1 - tw - 56)
        by = p[1] + 34 if p[1] < cy else p[1] - 104
        d.rectangle([bx0, by, bx0 + tw + 32, by + 52], fill=CARD, outline=(190, 172, 140), width=2)
        d.text((bx0 + 16, by + 8), label, font=f, fill=INK)
    if sc.get("caption"):
        caps(d, (px0 + 40, py1 - 80), sc["caption"].upper()[:40], 25, GREY)


def scene_end(img, d, sc, idx, total):
    img.alpha_composite(halftone(620, INK, 17, 5.2), (0, H - 940))
    cx = W / 2
    d.ellipse([cx - 140, 430, cx + 140, 710], fill=CARD, outline=INK, width=8)
    pin(d, cx, 600, 1.5)
    f, lines = fit(sc.get("title", "FOLLOW FOR MORE").upper(), "heavy", 112, W - 200, 2)
    block(d, (cx, 810), lines, f, INK, 1.0, "center")
    d.line([cx - 120, 810 + len(lines) * 114 + 30, cx + 120, 810 + len(lines) * 114 + 30], fill=RED, width=10)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "body", 44, W - 260, 3)
        block(d, (cx, 810 + len(lines) * 114 + 86), sub, fs, GREY, 1.2, "center")
    caps(d, (cx - 148, H - 700), "SABSCENE DAILY", 28, INK, 4.6)


SCENES = {
    "title": scene_title, "big": scene_big, "chapter": scene_big, "fact": scene_fact,
    "stat": scene_fact, "timeline": scene_timeline, "points": scene_points,
    "quote": scene_quote, "map": scene_map, "pin": scene_map, "end": scene_end,
}


def still(scene: dict, idx: int, total: int, seed: int) -> Image.Image:
    img = paper_bg(seed).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    show = scene.get("show") or {}
    SCENES.get(show.get("t", "big"), scene_big)(img, d, show, idx, total)
    grain = _noise(W, H, seed + 41).convert("L").point(lambda v: int(128 + (v - 128) * 1.2))
    out = ImageChops.overlay(img.convert("RGB"), Image.merge("RGB", (grain, grain, grain)))
    return out.convert("RGBA")


# --------------------------------------------------------------------- timeline
def timeline(vdir: Path) -> dict:
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    scenes, t, n = [], 0.0, 0
    for ch in script.get("chapters", []):
        for sc in ch.get("scenes", []):
            n += 1
            sid = f"{n:03d}"
            say = (sc.get("say") or "").strip()
            dur_v, words = 0.0, []
            vf = vdir / "voice" / f"{sid}.json"
            if vf.exists():
                data = json.loads(vf.read_text(encoding="utf-8"))
                dur_v = float(data.get("dur") or 0)
                words = [{"w": w["w"], "s": round(w["s"] + LEAD, 3), "e": round(w["e"] + LEAD, 3)}
                         for w in data.get("words", [])]
            elif say:
                dur_v = len(say.split()) / 2.6
            dur = max(MIN_DUR, LEAD + dur_v + PAUSE)
            scenes.append({"id": sid, "say": say, "show": sc.get("show") or {}, "start": round(t, 3),
                           "dur": round(dur, 3), "words": words})
            t += dur
    return {"title": script.get("title", ""), "scenes": scenes, "duration": round(t, 3), "script": script}


# --------------------------------------------------------------------- captions
def caption_png(text: str, out: Path) -> None:
    """Navy plate + cream type, so the words stay readable on the paper."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f, lines = fit(text.upper(), "black", 72, W - 220, 2)
    step = int(f.size * 1.16)
    total_h = len(lines) * step
    width = max(f.getlength(x) for x in lines)
    pad_x, pad_y = 38, 26
    bx0 = (W - width) / 2 - pad_x
    by0 = H - 300 - total_h - pad_y
    d = ImageDraw.Draw(img)
    d.rectangle([bx0 + 5, by0 + 8, bx0 + width + pad_x * 2 + 5, by0 + total_h + pad_y * 2 + 8], fill=(40, 28, 16, 60))
    d.rectangle([bx0, by0, bx0 + width + pad_x * 2, by0 + total_h + pad_y * 2], fill=(*INK, 236))
    d.rectangle([bx0, by0, bx0 + width + pad_x * 2, by0 + 8], fill=(*RED, 255))
    y = by0 + pad_y
    for line in lines:
        d.text(((W - f.getlength(line)) / 2, y), line, font=f, fill=CARD)
        y += step
    img.save(out)


def captions(vdir: Path, tl: dict, work: Path) -> tuple[list, list]:
    pngs, spans = [], []
    for sc in tl["scenes"]:
        cue: list[dict] = []
        count = 0

        def flush() -> None:
            nonlocal cue, count
            if not cue:
                return
            text = " ".join(w["w"] for w in cue).strip()
            if text:
                count += 1
                path = work / f"cap_{sc['id']}_{count:02d}.png"
                caption_png(text, path)
                pngs.append(path)
                spans.append([sc["start"] + cue[0]["s"], sc["start"] + cue[-1]["e"] + 0.18])
            cue = []

        for word in sc["words"]:
            cue.append(word)
            joined = " ".join(w["w"] for w in cue)
            if len(cue) >= 3 or len(joined) > 20 or cue[-1]["w"].endswith((".", "?", "!", ",")):
                flush()
        flush()
    for i in range(len(spans) - 1):
        spans[i][1] = min(spans[i][1], spans[i + 1][0] - 0.02)
    return pngs, spans


# --------------------------------------------------------------------- ffmpeg
def sh(args: list[str]) -> None:
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(" ".join(args)[:400])
        print((r.stderr or "")[-2000:])
        raise SystemExit("ffmpeg failed")


def dur_of(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def build(vdir: Path, music: str | None = None, preview: bool = False, out_name: str | None = None) -> Path:
    vdir = Path(vdir).resolve()
    tl = timeline(vdir)
    work = vdir / ".paper"
    stills, clips = work / "stills", work / "clips"
    for p in (stills, clips):
        p.mkdir(parents=True, exist_ok=True)
    total = len(tl["scenes"])
    print(f"paper: {total} scenes, {tl['duration']:.1f}s")

    # 1. stills
    for i, sc in enumerate(tl["scenes"]):
        still(sc, i, total, seed=11 + i * 7).convert("RGB").save(stills / f"{sc['id']}.png")

    # 2. motion clips (slow push / drift, never a hard cut)
    for i, sc in enumerate(tl["scenes"]):
        frames = max(int(round(sc["dur"] * FPS)), 2)
        zin = i % 2 == 0
        z = (f"min(1+0.10*on/{frames},1.10)" if zin else f"max(1.10-0.10*on/{frames},1.0)")
        drift = f"(on-{frames})*1.4" if i % 4 == 1 else "0"
        sh(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS),
            "-t", f"{sc['dur']:.3f}", "-i", str(stills / f"{sc['id']}.png"),
            "-vf", f"scale={W*2}:{H*2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':"
                   f"y='ih/2-(ih/zoom/2)+{drift}':d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p",
            "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            str(clips / f"{sc['id']}.mp4")])

    # 3. join with dissolves
    ordered = [clips / f"{sc['id']}.mp4" for sc in tl["scenes"]]
    inputs: list[str] = []
    for clip in ordered:
        inputs += ["-i", str(clip)]
    XF = 0.42
    filters, acc, offset = [], "[0:v]", 0.0
    for i in range(1, len(ordered)):
        offset += dur_of(ordered[i - 1]) - XF
        label = f"[x{i}]"
        filters.append(f"{acc}[{i}:v]xfade=transition=fade:duration={XF}:offset={offset:.3f}{label}")
        acc = label
    joined = work / "joined.mp4"
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
        "-map", acc, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        str(joined)])

    # 4. narration track: each scene's voice at its start, padded to the scene length
    parts = []
    for sc in tl["scenes"]:
        src = vdir / "voice" / f"{sc['id']}.wav"
        seg = work / f"vo_{sc['id']}.wav"
        if src.exists():
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                "-af", f"adelay={int(LEAD*1000)}:all=1,apad=whole_dur={sc['dur']:.3f}",
                "-t", f"{sc['dur']:.3f}", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(seg)])
        else:
            sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                "-t", f"{sc['dur']:.3f}", "-c:a", "pcm_s16le", str(seg)])
        parts.append(f"file '{seg.as_posix()}'")
    (work / "vo_list.txt").write_text("\n".join(parts), encoding="utf-8")
    voice = work / "voice.wav"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(work / "vo_list.txt"), "-c", "copy", str(voice)])

    # 5. music bed under the voice, ducked, normalised
    mood = music or (tl["script"].get("music") or "epic")
    bed = vdir / f"{mood}.wav"
    if not bed.exists():
        bed = Path(__file__).resolve().parent.parent / "docmachine" / "studio" / "music" / f"{mood}.wav"
    D = f"{tl['duration']:.3f}"
    mix = work / "mix.m4a"
    if bed.exists() and mood != "none":
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-stream_loop", "-1", "-i", str(bed),
            "-filter_complex",
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.17,"
            f"afade=t=in:d=2.5,afade=t=out:st={max(0, tl['duration']-4):.2f}:d=4[m];"
            f"[0:a]aformat=channel_layouts=stereo,asplit=2[v][sc];"
            f"[m][sc]sidechaincompress=threshold=0.03:ratio=5:attack=60:release=800[md];"
            f"[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]",
            "-map", "[out]", "-t", D, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(mix)])
    else:
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ac", "2", "-ar", "48000",
            "-c:a", "aac", "-b:a", "192k", str(mix)])

    # 6. captions as transparent plates, shown by time
    pngs, spans = captions(vdir, tl, work)
    inputs = ["-i", str(joined), "-i", str(mix)]
    for png in pngs:
        inputs += ["-i", str(png)]
    chain, cur = [], "[0:v]"
    for i, (start, end) in enumerate(spans):
        label = f"[c{i}]"
        chain.append(f"{cur}[{i+2}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{label}")
        cur = label
    out = vdir / (out_name or ("preview.mp4" if preview else f"{vdir.name}.mp4"))
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(chain),
        "-map", cur, "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "copy", "-shortest",
        "-movflags", "+faststart", str(out)])
    print(f"paper: done -> {out}  ({dur_of(out):.1f}s, {len(pngs)} captions)")
    return out


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return
    vdir = Path(argv[0])
    music = argv[argv.index("--music") + 1] if "--music" in argv else None
    build(vdir, music=music, preview="--preview" in argv)


if __name__ == "__main__":
    main()
