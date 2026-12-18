"""Paper-collage short builder (portrait 1080x1920).

The look comes from the four video skills the channel uses (Bang Motion,
Vox Explainer, Huashu Art Motion, Claude Drawing): aged cream paper, torn
paper cards, tape strips, halftone dots, ink-wash shapes, one crimson accent
and big condensed type. Everything is drawn in code with Pillow, so no
network, no paid key and no browser is needed.

Voice is shared code (``autopost.voice.speak_scenes``)
writes ``voice/NNN.wav`` + ``voice/NNN.json`` and this module fits the picture
and the captions to those word timings.

  python -m autopost.paper docmachine/videos/<slug> [--music epic] [--preview]

Output: ``<slug>.mp4`` (or ``preview.mp4``) next to ``script.json``.
"""
from __future__ import annotations

import json
import math
import multiprocessing
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import motion_presets, pacing, render_engine, render_spec, sketch
try:
    from .stickman import ink_adapter as _stickman_ink
    from .stickman import backdrops as _stickman_backdrops
    from .stickman import choreography as _stickman_choreo
except Exception:  # pragma: no cover - optional stickman layer
    _stickman_ink = None
    _stickman_backdrops = None
    _stickman_choreo = None
from .shorts import layouts as shorts_layouts
from .visual import composition

W, H = 1080, 1920
FPS = 30
LEAD = 0.32          # silence before the narrator starts in a scene
PAUSE = 0.42         # breath after a scene
MIN_DUR = 2.6
SAFE_BOTTOM = H - 470   # captions live below this line


def set_canvas(w: int, h: int) -> None:
    """Landscape long video ke liye canvas badlo (16:9). Default 1080x1920 hi rehta hai.
    Shorts isko kabhi nahi bulata, isliye Shorts ka output bilkul same rahega."""
    global W, H, SAFE_BOTTOM
    W, H = int(w), int(h)
    if H > W:      # portrait (Shorts)
        SAFE_BOTTOM = H - 470
    else:          # landscape (long video) - caption neeche chhoti jagah
        SAFE_BOTTOM = H - 150
    _BG_CACHE.clear()
    _HALF_CACHE.clear()
    _GRAIN_CACHE.clear()
    _CARD_CACHE.clear()
    _MAP_CACHE.clear()
    _SEA_CACHE.clear()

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


_BG_CACHE: dict[int, Image.Image] = {}


def paper_bg(seed: int = 1) -> Image.Image:
    if seed not in _BG_CACHE:
        _BG_CACHE[seed] = _paper_bg(seed)
    return _BG_CACHE[seed].copy()


def _paper_bg(seed: int = 1) -> Image.Image:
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


_HALF_CACHE: dict[tuple, Image.Image] = {}


def halftone(size: int, color=INK, gap: int = 16, rmax: float = 4.6) -> Image.Image:
    key = (size, color, gap, rmax)
    if key not in _HALF_CACHE:
        _HALF_CACHE[key] = _halftone(size, color, gap, rmax)
    return _HALF_CACHE[key]


def _halftone(size: int, color=INK, gap: int = 16, rmax: float = 4.6) -> Image.Image:
    """Dot field that fades out downward."""
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    for y in range(0, size, gap):
        for x in range(0, size, gap):
            fade = 1.0 - (y / max(size, 1)) * 0.92
            r = rmax * max(0.12, fade)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(*color, 40))
    return tile


_CARD_CACHE: dict[tuple, Image.Image] = {}


def torn_card(img: Image.Image, box, fill=CARD, seed: int = 3, rot: float = 0.0,
              shadow: bool = True, edge: int = 3) -> None:
    """A paper card with hand-torn edges, optionally tilted, cast shadow."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    pad = 40
    cached = _CARD_CACHE.get((w, h, fill, seed, rot))
    if cached is not None:
        img.alpha_composite(cached, (x0 - pad, y0 - pad))
        return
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
    _CARD_CACHE[(w, h, fill, seed, rot)] = layer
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
    """Organic ink wash: overlapping ellipses, blurred, so the edge stays soft.
    Poore frame ka blur slow hai, isliye sirf blob ki jagah ka chhota layer banao."""
    pad = int(max(rx, ry)) + blur * 2 + 24
    x0, y0 = int(cx - pad), int(cy - pad)
    x1, y1 = int(cx + pad), int(cy + pad)
    # clip to canvas
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x1), min(H, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    layer = Image.new("RGBA", (cx1 - cx0, cy1 - cy0), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = random.Random(seed)
    for _ in range(18):
        ox, oy = rng.randint(-int(rx * 0.35), int(rx * 0.35)), rng.randint(-int(ry * 0.35), int(ry * 0.35))
        s = rng.uniform(0.55, 0.95)
        d.ellipse([cx + ox - rx * s - cx0, cy + oy - ry * s - cy0,
                   cx + ox + rx * s - cx0, cy + oy + ry * s - cy0], fill=color)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)), (cx0, cy0))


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


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _fade01(progress: float, start: float, dur: float = 0.14) -> float:
    return _clamp01((progress - start) / max(dur, 0.01))


def _text_fade(d, xy, text, fnt, fill, t: float, rise: int = 16) -> None:
    if t <= 0:
        return
    col = fill[:3]
    d.text((xy[0], xy[1] + int((1 - t) * rise)), text, font=fnt,
           fill=(*col, int(255 * _clamp01(t))))


def _alpha_scale(layer: Image.Image, t: float) -> None:
    if t >= 1.0:
        return
    table = [int(i * _clamp01(t)) for i in range(256)]
    layer.putalpha(layer.getchannel("A").point(table))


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




def _smooth_closed(pts, iters: int = 2):
    """Chaikin corner-cutting: kachche seedhe konon ko gol, natural kinari banao."""
    if len(pts) < 3:
        return list(pts)
    out = list(pts)
    for _ in range(iters):
        new = []
        n = len(out)
        for i in range(n):
            a = out[i]
            b = out[(i + 1) % n]
            new.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
            new.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
        out = new
    return out

def _map_fill(ld, project, lon_c, lat_c, span_lon, span_lat,
              sea=(190, 206, 224, 150), land=(226, 216, 190, 235),
              coastline=(74, 92, 120, 235), width=2):
    """Poora map bharo: neela samander + hara-ret zameen + coast line.

    project() lon/lat -> pixel deta hai. Pehle poora box samander bharo,
    phir har ring ko polygon ke roop me bharo, phir coast ki line kheecho.
    Ye hi ekmap ko 'sirf chaar lines' se asal map banata hai.
    """
    x0, y0 = project(lon_c - span_lon * 0.5, lat_c + span_lat * 0.5)
    x1, y1 = project(lon_c + span_lon * 0.5, lat_c - span_lat * 0.5)
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    ld.rectangle([x0, y0, x1, y1], fill=sea)
    drawn = []
    for country in world():
        for ring in country["p"]:
            xs = [pt[0] for pt in ring]
            ys = [pt[1] for pt in ring]
            if max(xs) < lon_c - span_lon * 0.6 or min(xs) > lon_c + span_lon * 0.6:
                continue
            if max(ys) < lat_c - span_lat * 0.6 or min(ys) > lat_c + span_lat * 0.6:
                continue
            poly = _smooth_closed([project(x, y) for x, y in ring])
            if len(poly) > 2:
                ld.polygon(poly, fill=land)
                drawn.append(poly)
    for poly in drawn:
        if len(poly) > 1:
            ld.line(poly, fill=coastline, width=width, joint="curve")
    return drawn


def _track_line(ld, curve, frac, track_color=(42, 54, 84, 255),
                sleeper_color=(120, 92, 58, 255), width=7, sleeper_gap=46):
    """Track ka tukda kheecho: 2 patariyan + cross sleepers."""
    if frac <= 0:
        return
    cut, total_c = _partial_curve(curve, frac)
    if len(cut) < 2:
        return
    ld.line(cut, fill=track_color, width=width, joint="curve")
    n = max(2, int(total_c * frac / max(sleeper_gap, 8)))
    half = 20
    for i in range(1, n):
        pt, ang = _pt_at(curve, (i / n) * frac)
        nx, ny = -math.sin(ang), math.cos(ang)
        ld.line([(pt[0] - nx * half, pt[1] - ny * half),
                 (pt[0] + nx * half, pt[1] + ny * half)],
                fill=sleeper_color, width=6)


def _header(d, kicker: str) -> None:
    caps(d, (86, 132), kicker.upper()[:38], 26, INK)
    d.line([86, 182, 86 + 92, 182], fill=RED, width=6)


def frame_workers() -> int:
    """Frame worker count for this machine.

    PAPER_WORKERS is the real setting. RENDER_WORKERS is the older name the
    workflow still sets for the studio renderer, so accept it as a fallback
    instead of silently ignoring it. 0 means "pick from CPU count", bounded
    by render_engine (production runner: 2 vCPU / 8 GB).
    """
    for key in ("PAPER_WORKERS", "RENDER_WORKERS"):
        try:
            workers = int(os.environ.get(key) or 0)
        except ValueError:
            workers = 0
        if workers > 0:
            return workers
    return 0


def _bounded_workers(explicit: int) -> int:
    return render_engine.bounded_workers(explicit)


def _panel(scale_w: float = 1.0):
    """(x0,y0,x1,y1) panel jo canvas ke hisaab se banta hai.
    Portrait me bilkul purana panel. Landscape me poori chaudaai me."""
    if H <= W:  # landscape
        return (int(W * 0.06), int(H * 0.22), int(W * 0.94), int(SAFE_BOTTOM - 20))
    return (64, 240, W - 64, SAFE_BOTTOM - 20)



def _title_journey_strip(img, d, sc, idx: int = 0, progress: float = 1.0):
    """Title scene ke neeche chhoti safar strip: do shehar, track, train, naam."""
    places = [pl for pl in (sc.get("places") or [])[:2] if isinstance(pl, dict) and pl.get("name")]
    names = [str(pl.get("name")) for pl in places] if len(places) == 2 else None
    if not names:
        return
    p0xy = place_xy(places[0])
    p1xy = place_xy(places[1])
    if not p0xy or not p1xy:
        return
    span_lon = max(0.16, abs(p1xy[0] - p0xy[0]) * 2.4)
    span_lat = max(0.13, abs(p1xy[1] - p0xy[1]) * 2.4)
    if H <= W:
        bx0, by0, bx1, by1 = int(W * 0.08), int(H * 0.58), int(W * 0.92), int(H * 0.88)
    else:
        bx0, by0, bx1, by1 = 96, H - 800, W - 96, H - 330
    pw, ph = bx1 - bx0, by1 - by0
    lon_c, lat_c = (p0xy[0] + p1xy[0]) / 2, (p0xy[1] + p1xy[1]) / 2
    k = min(pw / (span_lon * math.cos(math.radians(lat_c))), ph / span_lat)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2

    def project(lon, lat):
        return cx + (lon - lon_c) * k * math.cos(math.radians(lat_c)), cy - (lat - lat_c) * k

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    drawn_map = _map_fill(ld, project, lon_c, lat_c, span_lon, span_lat,
                          sea=(190, 206, 224, 150), land=(226, 216, 190, 235),
                          coastline=(74, 92, 120, 235), width=2)
    for line in drawn_map:
        if len(line) > 1:
            ld.line(line, fill=(74, 92, 120, 235), width=2, joint="curve")
    p_start, p_end = project(*p0xy), project(*p1xy)
    curve = _curve_pts(p_start, p_end, bow=0.07)
    # track progress ke saath bichhta hai, phir train usi par chalti hai
    track_t = max(0.0, min(1.0, (progress - 0.12) / 0.40))
    _track_line(ld, curve, track_t, track_color=(42, 54, 84, 255),
                sleeper_color=(120, 92, 58, 255), width=7, sleeper_gap=34)
    train_t = max(0.0, min(1.0, (progress - 0.52) / 0.34))
    if train_t > 0:
        pos, ang = _pt_at(curve, max(0.02, min(0.97, train_t)))
        tile = Image.new("RGBA", (240, 172), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile, "RGBA")
        sketch.draw(td, "loco", (2, 24, 238, 148), 1.0, random.Random(7), INK, 6)
        rot = tile.rotate(-math.degrees(ang), resample=Image.BICUBIC, expand=True)
        layer.alpha_composite(rot, (int(pos[0] - rot.width / 2), int(pos[1] - rot.height / 2)))
    if progress > 0.60:
        pin(ld, p_start[0], p_start[1], 0.62, RED)
        pin(ld, p_end[0], p_end[1], 0.55, INK)
    for (x, y), nm in ((p_start, names[0]), (p_end, names[1])):
        if progress <= 0.74:
            continue
        f = font("black", 24)
        tw = f.getlength(nm)
        bx = min(max(x - tw / 2 - 10, bx0 + 10), bx1 - tw - 30)
        by = y + 20
        ld.rectangle([bx, by, bx + tw + 20, by + 38], fill=CARD, outline=(190, 172, 140), width=2)
        ld.text((bx + 10, by + 5), nm, font=f, fill=INK)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle([bx0, by0, bx1, by1], fill=255)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    img.alpha_composite(layer)
    d.rectangle([bx0, by0, bx1, by1], outline=(140, 126, 100, 140), width=2)


def scene_title(img, d, sc, idx, total, progress: float = 1.0):
    soft_blob(img, W * 0.82, 300, 230, 260, (176, 150, 108, 46), seed=idx)
    if not sc.get("places"):
        img.alpha_composite(halftone(560, INK, 18, 5.0), (0, H - 900))
    _header(d, sc.get("kicker", "A STORY IN PAPER"))
    f, lines = fit(sc.get("title", "").upper(), "heavy", 128, W - 172, 3)
    y = block(d, (86, 300), lines, f, INK, 0.98)
    d.line([86, y + 22, 86 + 150, y + 22], fill=RED, width=10)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "serif", 56, W - 200, 2)
        block(d, (86, y + 68), sub, fs, GREY, 1.14)
    # front page ke neeche MINI-JOURNEY: map, track, train (ab dot nahi)
    _title_journey_strip(img, d, sc, idx, progress)


def scene_big(img, d, sc, idx, total, progress: float = 1.0):
    card_t = _fade01(progress, 0.0, 0.18)
    if card_t > 0:
        drop = int((1 - card_t) * 40)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        torn_card(layer, (86, 320 + drop, W - 86, 1180 + drop), CARD, seed=idx, rot=-1.0)
        _alpha_scale(layer, card_t)
        img.alpha_composite(layer)
        tape(img, 240, 320 + drop, 210, -18)
        tape(img, W - 240, 1180 + drop, 210, 14)
    num_t = _fade01(progress, 0.08, 0.16)
    if num_t > 0:
        d.text((150, 400 + int((1 - num_t) * 24)), str(sc.get("n", idx + 1)).zfill(2),
               font=font("heavy", 200), fill=(*RED, int(255 * num_t)))
    f, lines = fit(sc.get("title", "").upper(), "heavy", 100, W - 320, 3)
    step = int(f.size * 0.98)
    for i, ln in enumerate(lines):
        lt = _fade01(progress, 0.18 + i * 0.13, 0.14)
        _text_fade(d, (152, 670 + i * step), ln, f, INK, lt, rise=20)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "body", 42, W - 320, 3)
        step2 = int(fs.size * 1.22)
        for i, ln in enumerate(sub):
            lt = _fade01(progress, 0.52 + i * 0.10, 0.14)
            _text_fade(d, (152, 990 + i * step2), ln, fs, GREY, lt, rise=14)
    _header(d, sc.get("kicker", "PART"))


def scene_fact(img, d, sc, idx, total, progress: float = 1.0):
    _header(d, sc.get("kicker", "THE NUMBER"))
    soft_blob(img, W * 0.5, int(H * 0.52) if H <= W else 700, 340, 230, (184, 158, 116, 40), seed=idx + 2, blur=46)
    raw = str(sc.get("value", ""))
    suffix = str(sc.get("suffix", ""))
    clean = raw.replace(",", "").strip()
    target = None
    decimals = 0
    try:
        target = float(clean)
        if "." in clean:
            decimals = len(clean.split(".", 1)[1])
    except ValueError:
        target = None
    count_t = _clamp01((progress - 0.05) / 0.55)
    eased = 1.0 - (1.0 - count_t) ** 3
    if target is not None:
        cur = target * eased
        if decimals:
            value = f"{cur:.{decimals}f}"
        else:
            value = f"{int(round(cur)):,}"
    else:
        value = raw
    f = font("heavy", 300)
    while f.getlength(value) > (W - 240) and f.size > 90:
        f = font("heavy", f.size - 10)
    fs = font("heavy", 120)
    wv = f.getlength(value)
    ws = fs.getlength(suffix) if suffix else 0
    baseline = 790
    x = (W - (wv + ws + (8 if suffix else 0))) / 2
    if H <= W:  # landscape: bada number beech me
        baseline = int(H * 0.52)
    v_t = 1.0 if target is not None else _fade01(progress, 0.05, 0.2)
    if v_t > 0:
        d.text((x, baseline), value, font=f, fill=(*RED, int(255 * v_t)), anchor="ls")
    s_t = _fade01(progress, 0.52, 0.16)
    if suffix and s_t > 0:
        d.text((x + wv + 8, baseline - 14), suffix, font=fs,
               fill=(*RED, int(255 * s_t)), anchor="ls")
    f2, lines = fit(sc.get("label", ""), "heavy", 74, W - 240, 3)
    step2 = int(f2.size * 1.02)
    lab_y0 = int(H * 0.70) if H <= W else 880
    for i, ln in enumerate(lines):
        lt = _fade01(progress, 0.42 + i * 0.10, 0.14)
        wln = f2.getlength(ln)
        _text_fade(d, ((W - wln) / 2, lab_y0 + i * step2), ln, f2, INK, lt, rise=16)
    line_t = _fade01(progress, 0.58, 0.20)
    if line_t > 0:
        hw = int(130 * line_t)
        ly = int(H * 0.86) if H <= W else 1100
        d.line([W / 2 - hw, ly, W / 2 + hw, ly], fill=INK, width=7)
    if sc.get("note"):
        f3, note = fit(sc["note"], "serif", 48, W - 280, 3)
        step3 = int(f3.size * 1.18)
        for i, ln in enumerate(note):
            lt = _fade01(progress, 0.66 + i * 0.08, 0.14)
            wln = f3.getlength(ln)
            _text_fade(d, ((W - wln) / 2, 1150 + i * step3), ln, f3, GREY, lt, rise=12)


def scene_timeline(img, d, sc, idx, total, progress: float = 1.0):
    _header(d, sc.get("kicker", "THE TIMELINE"))
    top = 300
    if sc.get("title"):
        f, lines = fit(sc["title"].upper(), "heavy", 78, W - 172, 2)
        step_t = int(f.size * 1.0)
        for i, ln in enumerate(lines):
            lt = _fade01(progress, 0.02 + i * 0.08, 0.12)
            _text_fade(d, (86, 240 + i * step_t), ln, f, INK, lt, rise=14)
        top = 300 + len(lines) * 84
    events = sc.get("events") or []
    bottom = SAFE_BOTTOM - 40
    step = min(210, int((bottom - top) / max(len(events), 1)))
    n_ev = max(len(events), 1)
    line_t = _clamp01((progress - 0.06) / 0.72)
    if len(events) > 1 and line_t > 0:
        y_end = top + 14 + (step * (len(events) - 1)) * line_t
        d.line([196, top + 14, 196, y_end], fill=GREY, width=4)
    for i, ev in enumerate(events):
        slot = 0.78 / n_ev
        ft = _fade01(progress, 0.06 + i * slot, 0.16)
        if ft <= 0:
            continue
        cy = top + i * step
        hot = i == len(events) - 1
        r = 16 * (0.5 + 0.5 * ft)
        base = RED if hot else INK
        d.ellipse([196 - r, cy + 12 - r, 196 + r, cy + 12 + r], fill=(*base, int(255 * ft)))
        _text_fade(d, (252, cy - 24 + int((1 - ft) * 18)), str(ev.get("when", "")),
                   font("heavy", 60), base, ft, rise=0)
        fe, elines = fit(str(ev.get("label", "")), "body", 42, W - 400, 2)
        step_e = int(fe.size * 1.16)
        for j, ln in enumerate(elines):
            lt2 = _fade01(progress, 0.06 + i * slot + 0.05 + j * 0.05, 0.12)
            _text_fade(d, (252, cy + 44 + j * step_e), ln, fe,
                       INK if hot else GREY, lt2, rise=10)


def scene_points(img, d, sc, idx, total, progress: float = 1.0):
    _header(d, sc.get("kicker", "WHAT MATTERS"))
    top = 300
    if sc.get("title"):
        f, lines = fit(sc["title"].upper(), "heavy", 78, W - 172, 2)
        step_t = int(f.size * 1.0)
        for i, ln in enumerate(lines):
            lt = _fade01(progress, 0.02 + i * 0.08, 0.12)
            _text_fade(d, (86, 235 + i * step_t), ln, f, INK, lt, rise=14)
        top = 300 + len(lines) * 84
    items = (sc.get("items") or [])[:4]
    height = min(230, int((SAFE_BOTTOM - top) / max(len(items), 1)) - 26)
    n_it = max(len(items), 1)
    for i, item in enumerate(items):
        slot = 0.74 / n_it
        ft = _fade01(progress, 0.08 + i * slot, 0.18)
        if ft <= 0:
            continue
        y0 = top + i * (height + 24) + int((1 - ft) * 34)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        torn_card(layer, (86, y0, W - 86, y0 + height), CARD if i % 2 == 0 else (247, 240, 222), seed=idx * 10 + i)
        _alpha_scale(layer, ft)
        img.alpha_composite(layer)
        _text_fade(d, (146, y0 + height / 2 - 46 + int((1 - ft) * 20)), str(i + 1),
                   font("heavy", 78), RED, ft, rise=0)
        f, lines = fit(str(item.get("text", "")), "body", 44, W - 390, 2)
        step_p = int(f.size * 1.14)
        base_y = y0 + height / 2 - (len(lines) * 54) / 2
        for j, ln in enumerate(lines):
            lt2 = _fade01(progress, 0.08 + i * slot + 0.06 + j * 0.05, 0.12)
            _text_fade(d, (250, base_y + j * step_p), ln, f, INK, lt2, rise=10)


def scene_quote(img, d, sc, idx, total, progress: float = 1.0):
    card_t = _fade01(progress, 0.0, 0.20)
    if card_t > 0:
        drop = int((1 - card_t) * 36)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        torn_card(layer, (86, 480 + drop, W - 86, 1280 + drop), CARD, seed=idx + 5, rot=0.7)
        _alpha_scale(layer, card_t)
        img.alpha_composite(layer)
    q_t = _fade01(progress, 0.08, 0.16)
    if q_t > 0:
        d.text((120, 470 + int((1 - q_t) * 20)), "\u201c", font=font("serif", 300),
               fill=(*RED, int(255 * q_t)))
    f, lines = fit(sc.get("text", ""), "serif", 74, W - 320, 6)
    text_h = len(lines) * int(f.size * 1.16)
    top = 480 + (800 - text_h) / 2
    step_q = int(f.size * 1.16)
    for i, ln in enumerate(lines):
        lt = _fade01(progress, 0.16 + i * 0.11, 0.14)
        _text_fade(d, (170, top + i * step_q), ln, f, INK, lt, rise=18)
    if sc.get("by"):
        by_t = _fade01(progress, 0.62, 0.16)
        if by_t > 0:
            caps(d, (172, top + text_h + 22 + int((1 - by_t) * 14)),
                 sc["by"].upper()[:36], 26, (*GREY, int(255 * by_t)))
    _header(d, sc.get("kicker", "A LINE TO KEEP"))


_MAP_CACHE: dict[tuple, tuple] = {}
_SEA_CACHE: dict[tuple, Image.Image] = {}


def scene_map(img, d, sc, idx, total, progress: float = 1.0):
    """A real map, sketched by hand inside a paper plate: outlines, wash, route, pins."""
    _header(d, sc.get("kicker", "ON THE MAP"))
    panel = _panel()
    torn_card(img, panel, (249, 244, 230), seed=idx + 7, rot=-0.5)
    px0, py0, px1, py1 = panel
    pad = 84

    places = (sc.get("places") or [])[:4]
    _mpairs = [(pl, place_xy(pl)) for pl in places]
    _mpairs = [(pl, xy) for pl, xy in _mpairs if xy]
    pts = [xy for _, xy in _mpairs]
    if _mpairs:
        places = [pl for pl, _xy in _mpairs]
    if not pts:
        pts = [GAZETTEER["india"]]
        places = [{"name": "India"}]
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    lon_c = (min(lons) + max(lons)) / 2
    lat_c = (min(lats) + max(lats)) / 2
    span_lon = max(5.0, (max(lons) - min(lons)) * 1.7)
    span_lat = max(4.0, (max(lats) - min(lats)) * 1.7)
    pw, ph = px1 - px0 - pad * 2, py1 - py0 - pad * 2
    k = min(pw / (span_lon * math.cos(math.radians(lat_c))), ph / span_lat)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2

    def project(lon, lat):
        return cx + (lon - lon_c) * k * math.cos(math.radians(lat_c)), cy - (lat - lat_c) * k

    key = (round(lon_c, 3), round(lat_c, 3), round(span_lon, 3),
           round(span_lat, 3), int(px0), int(py0), int(px1), int(py1), int(cx), int(cy), round(k, 4))
    cached = _MAP_CACHE.get(key)
    if cached is None:
        strokes: list[list[tuple[float, float]]] = []
        for country in world():
            for ring in country["p"]:
                xs = [pt[0] for pt in ring]
                ys = [pt[1] for pt in ring]
                if max(xs) < lon_c - span_lon or min(xs) > lon_c + span_lon:
                    continue
                if max(ys) < lat_c - span_lat or min(ys) > lat_c + span_lat:
                    continue
                strokes.append(_smooth_closed([project(x, y) for x, y in ring]))
        total_len = sum(math.dist(a, b) for line in strokes for a, b in zip(line, line[1:])) or 1.0
        _MAP_CACHE[key] = (strokes, total_len)
    else:
        strokes, total_len = cached

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    # ASAL MAP: pehle bharo - neela samander, halki zameen. Sirf line nahi.
    _map_fill(ld, project, lon_c, lat_c, span_lon, span_lat,
              sea=(190, 206, 224, 150), land=(226, 216, 190, 235),
              coastline=(74, 92, 120, 235), width=3)
    # sea wash, soft so it reads as colour, not a shape
    sea_key = (idx, int(cx), int(cy))
    sea = _SEA_CACHE.get(sea_key)
    if sea is None:
        sea = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sea)
        rng = random.Random(idx)
        for _ in range(14):
            ox, oy = rng.randint(-120, 120), rng.randint(-120, 120)
            sd.ellipse([cx + ox - 300, cy + oy - 240, cx + ox + 300, cy + oy + 240], fill=(150, 178, 200, 55))
        sea = sea.filter(ImageFilter.GaussianBlur(30))
        _SEA_CACHE[sea_key] = sea
    layer.alpha_composite(sea)

    # pencil outline, revealed from the first stroke onward
    draw_len = total_len * min(1.0, progress / 0.62)
    drawn = 0.0
    for line in strokes:
        if drawn >= draw_len:
            break
        part = [line[0]]
        for a, b in zip(line, line[1:]):
            drawn += math.dist(a, b)
            part.append(b)
            if drawn >= draw_len:
                break
        if len(part) > 1:
            ld.line(part, fill=(30, 40, 62, 240), width=3, joint="curve")
            ld.line([(x + 1.4, y + 1.2) for x, y in part], fill=(30, 40, 62, 60), width=1)

    hot = sc.get("highlight") or ["IND"]
    if isinstance(hot, str):
        hot = [hot]
    known = {c["i"] for c in world()}
    hot = [str(h).upper() for h in hot if isinstance(h, str) and str(h).upper() in known] or ["IND"]
    if progress > 0.5:
        alpha = int(72 * min(1.0, (progress - 0.5) / 0.18))
        for country in world():
            if country["i"] not in hot:
                continue
            for ring in country["p"]:
                poly = [project(x, y) for x, y in ring]
                ld.polygon(poly, fill=(*RED, alpha))
                if len(poly) > 1:
                    ld.line(poly, fill=(*INK, 60), width=1)
    # many countries at once means a border of that time, so the edge is inked
    if len(hot) > 1 and progress > 0.74:
        edge = max(0.0, min(1.0, (progress - 0.74) / 0.16))
        for country in world():
            if country["i"] not in hot:
                continue
            for ring in country["p"]:
                line = [project(x, y) for x, y in ring]
                cut = int(len(line) * edge)
                if cut > 1:
                    dashed_curve(ld, line[:cut] or line[:2], (*RED, 210), 6, 16, 10)

    if len(pts) >= 2 and progress > 0.72:
        dashed_curve(ld, [project(x, y) for x, y in pts], RED, 8, 20, 13)
    if progress > 0.84:
        for i, (lon, lat) in enumerate(pts):
            x, y = project(lon, lat)
            pin(ld, x, y, 1.0 if i == 0 else 0.8, RED if i == 0 else INK)
    if progress > 0.92:
        for i, (place, (lon, lat)) in enumerate(zip(places, pts)):
            x, y = project(lon, lat)
            label = str(place.get("name", ""))[:20]
            f = font("black", 30)
            tw = f.getlength(label)
            bx0 = min(max(x - tw / 2 - 14, px0 + 16), px1 - tw - 46)
            by = y + 24
            ld.rectangle([bx0, by, bx0 + tw + 28, by + 44], fill=CARD, outline=(190, 172, 140), width=2)
            ld.text((bx0 + 14, by + 6), label, font=f, fill=INK)

    # keep the map inside its plate
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle([px0 + 10, py0 + 10, px1 - 10, py1 - 10], fill=255)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    img.alpha_composite(layer)
    d.rectangle([px0 + 12, py0 + 12, px1 - 12, py1 - 12], outline=(140, 126, 100, 90), width=2)
    if sc.get("caption"):
        caps(d, (px0 + 42, py1 - 74), sc["caption"].upper()[:40], 24, GREY)



def _caps_center(d, cx: float, y: float, text: str, size: int, fill) -> None:
    f = font("body", size)
    out = text.upper()
    w = sum(f.getlength(ch) + 3.4 for ch in out)
    x = cx - w / 2
    for ch in out:
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch) + 3.4


def scene_draw(img, d, sc, idx, total, progress: float = 1.0):
    """Paper plate with one or two pencil drawings that arrive stroke by stroke."""
    _header(d, sc.get("kicker", "THE PICTURE"))
    if H <= W:
        panel = (int(W * 0.08), int(H * 0.26), int(W * 0.92), int(SAFE_BOTTOM - 90))
    else:
        panel = (86, 280, W - 86, SAFE_BOTTOM - 130)
    torn_card(img, panel, CARD, seed=idx + 3, rot=-0.6)
    tape(img, panel[0] + 120, panel[1] + 6, 200, -16)
    tape(img, panel[2] - 120, panel[3] - 6, 200, 16)
    x0, y0, x1, y1 = panel
    icons = [n for n in (sc.get("icons") or []) if n in sketch.ICONS][:2] or ["book"]
    labels = sc.get("labels") or []

    top = y0 + 46
    if sc.get("title"):
        f, lines = fit(sc["title"].upper(), "heavy", 66, x1 - x0 - 130, 2)
        block(d, ((x0 + x1) / 2, top), lines, f, INK, 1.0, "center")
        top += len(lines) * int(66 * 1.02) + 26

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    n = len(icons)
    gw = (x1 - x0 - 100) / n
    space = y1 - top - 140
    ih = min(space, gw * 1.15)
    drop = max(0.0, (space - ih) / 2)
    for i, name in enumerate(icons):
        bx = x0 + 50 + i * gw
        box = (bx + 16, top + 14 + drop, bx + gw - 16, top + 14 + drop + ih)
        sketch.draw(ld, name, box, progress, random.Random(idx * 17 + i * 5 + 3), INK, 7)
        label = str(labels[i] if i < len(labels) else name.replace("_", " "))[:22]
        if progress > 0.86:
            a = int(255 * min(1.0, (progress - 0.86) / 0.14))
            _caps_center(ld, bx + gw / 2, box[3] + 22, label, 26, (*GREY, a))
    img.alpha_composite(layer)

    # Stickman-Studio kinematics: backdrop + a small ink character that keeps
    # moving through the scene so the frame never feels frozen. Additive only.
    if _stickman_ink is not None:
        try:
            _d2 = ImageDraw.Draw(img)
            if _stickman_backdrops is not None:
                _stickman_backdrops.draw_ink_backdrop(_d2, W, H, INK, PAPER, progress * 3.0)
            _pose = (_stickman_choreo.pose_at(progress * 4.0)
                     if _stickman_choreo is not None else "STAND")
            cx = int((x0 + x1) / 2)
            cy = int(y1 - 120)
            _stickman_ink.draw_ink_stickman(
                _d2, cx=cx, cy=cy, pose=_pose, scale=0.55,
                ink_color=INK, time_sec=progress * 2.0,
            )
        except Exception:
            pass

    if progress > 0.92:
        y = y1 - 96
        d.line([x0 + 90, y, x0 + 90 + int((x1 - x0 - 180) * 0.34), y], fill=RED, width=9)
    if sc.get("caption"):
        caps(d, (x0 + 60, y1 - 66), sc["caption"].upper()[:40], 24, GREY)


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _curve_pts(p0, p1, n=24, bow=0.18):
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    cx, cy = mx + nx * length * bow, my + ny * length * bow
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) * (1 - t) * p0[0] + 2 * (1 - t) * t * cx + t * t * p1[0]
        y = (1 - t) * (1 - t) * p0[1] + 2 * (1 - t) * t * cy + t * t * p1[1]
        pts.append((x, y))
    return pts


def _pt_at(pts, dist_frac):
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) or 1.0
    want = total * max(0.0, min(1.0, dist_frac))
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        if acc + seg >= want:
            t = (want - acc) / seg if seg else 0.0
            return _lerp(a, b, t), math.atan2(b[1] - a[1], b[0] - a[0])
        acc += seg
    return pts[-1], math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0])


def _partial_curve(curve, dist_frac):
    total = sum(math.dist(a, b) for a, b in zip(curve, curve[1:])) or 1.0
    want = total * max(0.0, min(1.0, dist_frac))
    cut, acc = [curve[0]], 0.0
    for a, b in zip(curve, curve[1:]):
        seg = math.dist(a, b)
        if acc + seg >= want:
            left = want - acc
            t = left / seg if seg else 0.0
            cut.append(_lerp(a, b, t))
            break
        cut.append(b)
        acc += seg
    return cut, total


def scene_journey(img, d, sc, idx, total, progress: float = 1.0):
    """Map zoom + track bichhna + train chalna, ek scene ke andar."""
    _header(d, sc.get("kicker", "THE JOURNEY"))
    panel = _panel()
    torn_card(img, panel, (249, 244, 230), seed=idx + 7, rot=-0.5)
    px0, py0, px1, py1 = panel
    pad = 84
    places = (sc.get("places") or [])[:2]
    _jpairs = [(pl, place_xy(pl)) for pl in places]
    _jpairs = [(pl, xy) for pl, xy in _jpairs if xy]
    pts_lonlat = [xy for _, xy in _jpairs]
    if len(pts_lonlat) >= 2:
        places = [pl for pl, _xy in _jpairs]
    if len(pts_lonlat) < 2:
        pts_lonlat = [GAZETTEER["mumbai"], GAZETTEER["thane"]]
        places = [{"name": "Bombay"}, {"name": "Thane"}]
    lons = [q[0] for q in pts_lonlat]
    lats = [q[1] for q in pts_lonlat]
    lon_c = (min(lons) + max(lons)) / 2
    lat_c = (min(lats) + max(lats)) / 2
    # final (zoomed) span itna rakho ki do places screen par saaf alag dikhein
    span_end_lon = max(0.16, (max(lons) - min(lons)) * 2.4)
    span_end_lat = max(0.13, (max(lats) - min(lats)) * 2.4)
    span_full_lon = span_end_lon / 0.45
    span_full_lat = span_end_lat / 0.45
    zoom_t = max(0.0, min(1.0, progress / 0.30))
    zoom_t = zoom_t * zoom_t * (3 - 2 * zoom_t)
    span_lon = span_full_lon * (1.0 - 0.55 * zoom_t)
    span_lat = span_full_lat * (1.0 - 0.55 * zoom_t)
    pw, ph = px1 - px0 - pad * 2, py1 - py0 - pad * 2
    k = min(pw / (span_lon * math.cos(math.radians(lat_c))), ph / span_lat)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2

    def project(lon, lat):
        return cx + (lon - lon_c) * k * math.cos(math.radians(lat_c)), cy - (lat - lat_c) * k

    key = ("journey", round(lon_c, 3), round(lat_c, 3), round(span_lon, 2), round(span_lat, 2))
    cached = _MAP_CACHE.get(key)
    if cached is None:
        strokes = []
        for country in world():
            for ring in country["p"]:
                xs = [pt[0] for pt in ring]
                ys = [pt[1] for pt in ring]
                if max(xs) < lon_c - span_lon * 2 or min(xs) > lon_c + span_lon * 2:
                    continue
                if max(ys) < lat_c - span_lat * 2 or min(ys) > lat_c + span_lat * 2:
                    continue
                strokes.append(_smooth_closed([project(x, y) for x, y in ring]))
        total_len = sum(math.dist(a, b) for line in strokes for a, b in zip(line, line[1:])) or 1.0
        _MAP_CACHE[key] = (strokes, total_len)
    else:
        strokes, total_len = cached

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    sea_key = (idx, int(cx), int(cy))
    sea = _SEA_CACHE.get(sea_key)
    if sea is None:
        sea = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sea)
        rng = random.Random(idx)
        for _ in range(14):
            ox, oy = rng.randint(-120, 120), rng.randint(-120, 120)
            sd.ellipse([cx + ox - 300, cy + oy - 240, cx + ox + 300, cy + oy + 240], fill=(150, 178, 200, 55))
        sea = sea.filter(ImageFilter.GaussianBlur(30))
        _SEA_CACHE[sea_key] = sea
    layer.alpha_composite(sea)
    _map_fill(ld, project, lon_c, lat_c, span_lon, span_lat,
              sea=(190, 206, 224, 150), land=(226, 216, 190, 235),
              coastline=(74, 92, 120, 235), width=3)
    draw_len = total_len * min(1.0, progress / 0.30)
    drawn = 0.0
    for line in strokes:
        if drawn >= draw_len:
            break
        part = [line[0]]
        for a, b in zip(line, line[1:]):
            seg = math.dist(a, b)
            if drawn + seg >= draw_len:
                left = draw_len - drawn
                if left > 0.5 and seg > 0:
                    tt = left / seg
                    part.append((a[0] + (b[0] - a[0]) * tt, a[1] + (b[1] - a[1]) * tt))
                drawn = draw_len
                break
            drawn += seg
            part.append(b)
        if len(part) > 1:
            ld.line(part, fill=(30, 40, 62, 240), width=3, joint="curve")

    p_start = project(*pts_lonlat[0])
    p_end = project(*pts_lonlat[-1]) if len(pts_lonlat) > 1 else p_start
    curve = _curve_pts(p_start, p_end, bow=0.07)
    track_t = max(0.0, min(1.0, (progress - 0.30) / 0.25))
    if track_t > 0:
        _track_line(ld, curve, track_t, track_color=(42, 54, 84, 255),
                    sleeper_color=(120, 92, 58, 255), width=7, sleeper_gap=46)
    train_t = max(0.0, min(1.0, (progress - 0.55) / 0.40))
    mode = str(sc.get("mode") or "train").lower()
    icon_name = {"train": "loco", "ship": "ship", "plane": "plane", "caravan": "camel"}.get(mode, "train")
    if train_t > 0:
        pos, ang = _pt_at(curve, max(0.0, train_t - 0.08))
        tile = Image.new("RGBA", (260, 184), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile, "RGBA")
        sketch.draw(td, icon_name, (2, 28, 258, 160), 1.0, random.Random(idx * 31 + 7), INK, 6)
        rot = tile.rotate(-math.degrees(ang), resample=Image.BICUBIC, expand=True)
        layer.alpha_composite(rot, (int(pos[0] - rot.width / 2), int(pos[1] - rot.height / 2)))
    if progress > 0.86:
        pin(ld, p_start[0], p_start[1], 1.0, RED)
        pin(ld, p_end[0], p_end[1], 0.85, INK)
    if progress > 0.92:
        for i, (lon, lat) in enumerate(pts_lonlat[:2]):
            x, y = project(lon, lat)
            label = str((places[i] if i < len(places) else {}).get("name", ""))[:20]
            if not label:
                continue
            f = font("black", 30)
            twd = f.getlength(label)
            bx0 = min(max(x - twd / 2 - 14, px0 + 16), px1 - twd - 46)
            by = y + 24
            ld.rectangle([bx0, by, bx0 + twd + 28, by + 44], fill=CARD, outline=(190, 172, 140), width=2)
            ld.text((bx0 + 14, by + 6), label, font=f, fill=INK)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle([px0 + 10, py0 + 10, px1 - 10, py1 - 10], fill=255)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    img.alpha_composite(layer)
    d.rectangle([px0 + 12, py0 + 12, px1 - 12, py1 - 12], outline=(140, 126, 100, 90), width=2)
    if sc.get("caption"):
        caps(d, (px0 + 42, py1 - 74), sc["caption"].upper()[:40], 24, GREY)


def scene_year(img, d, sc, idx, total, progress: float = 1.0):
    """Bada saal screen par. Digits ek-ek karke aate hain, phir label neeche."""
    _header(d, sc.get("kicker", "THE YEAR"))
    year = str(sc.get("year") or sc.get("value") or "")
    label = str(sc.get("label") or "")
    f = font("heavy", 340)
    while year and f.getlength(year) > (W - 220) and f.size > 120:
        f = font("heavy", f.size - 12)
    tw = sum(f.getlength(c) for c in year)
    x = (W - tw) / 2
    baseline = 470  # digits ka top (Pillow text y = top)
    for i, ch in enumerate(year):
        cw = f.getlength(ch)
        show_at = i / max(len(year), 1) * 0.55
        fade = max(0.0, min(1.0, (progress - show_at) / 0.12))
        if fade > 0:
            base = RED if i == len(year) - 1 else INK
            rise = int((1 - fade) * 26)
            d.text((x, baseline + rise), ch, font=f, fill=(*base, int(255 * fade)))
        x += cw
    # "line open" ka animation: do chhoti train-lines, left aur right se beech me milti hui
    t2 = max(0.0, min(1.0, (progress - 0.40) / 0.35))
    L, R = W / 2 - 150, W / 2 + 150
    # baayein aur daaiyein hissa ek saath badhta hai
    d.line([L, baseline + 380, L + 150 * t2, baseline + 380], fill=RED, width=9)
    d.line([R - 150 * t2, baseline + 380, R, baseline + 380], fill=RED, width=9)
    # beech me khamosh train-icon jab line poori bane
    if t2 > 0.97:
        tile = Image.new("RGBA", (360, 240), (0, 0, 0, 0))
        td = ImageDraw.Draw(tile, "RGBA")
        sketch.draw(td, "loco", (4, 34, 356, 206), 1.0, random.Random(5), INK, 7)
        img.alpha_composite(tile, (int(W / 2 - 150), int(baseline + 540)))
    if progress > 0.55 and label:
        f2, lines = fit(label.upper(), "heavy", 74, W - 240, 2)
        block(d, (W / 2, baseline + 420), lines, f2, INK, 1.02, "center")
    if sc.get("note"):
        f3, note = fit(sc["note"], "serif", 48, W - 280, 2)
        block(d, (W / 2, baseline + 600), note, f3, GREY, 1.18, "center")




_SCENES_END = "def scene_end("
def scene_end(img, d, sc, idx, total, progress: float = 1.0):
    img.alpha_composite(halftone(620, INK, 17, 5.2), (0, H - 940))
    cx = W / 2
    circ_t = _fade01(progress, 0.0, 0.35)
    if circ_t > 0:
        d.ellipse([cx - 140, 430, cx + 140, 710], fill=(*CARD, int(255 * circ_t)))
        end_ang = -90 + 360 * circ_t
        d.arc([cx - 140, 430, cx + 140, 710], start=-90, end=end_ang, fill=INK, width=8)
        if circ_t >= 1.0:
            d.ellipse([cx - 140, 430, cx + 140, 710], outline=INK, width=8)
    pin_t = _fade01(progress, 0.22, 0.22)
    if pin_t > 0:
        pin(d, cx, 600 - int((1 - pin_t) * 90), 1.5)
    f, lines = fit(sc.get("title", "FOLLOW FOR MORE").upper(), "heavy", 112, W - 200, 2)
    step_e = int(f.size * 1.0)
    for i, ln in enumerate(lines):
        lt = _fade01(progress, 0.40 + i * 0.12, 0.14)
        wln = f.getlength(ln)
        _text_fade(d, ((W - wln) / 2, 810 + i * step_e), ln, f, INK, lt, rise=20)
    line_t = _fade01(progress, 0.62, 0.18)
    if line_t > 0:
        hw = int(120 * line_t)
        ly = 810 + len(lines) * 114 + 30
        d.line([cx - hw, ly, cx + hw, ly], fill=RED, width=10)
    if sc.get("sub"):
        fs, sub = fit(sc["sub"], "body", 44, W - 260, 3)
        step_s = int(fs.size * 1.2)
        for i, ln in enumerate(sub):
            lt = _fade01(progress, 0.68 + i * 0.08, 0.14)
            wln = fs.getlength(ln)
            _text_fade(d, ((W - wln) / 2, 810 + len(lines) * 114 + 86 + i * step_s), ln, fs, GREY, lt, rise=12)
    brand_t = _fade01(progress, 0.80, 0.14)
    if brand_t > 0:
        caps(d, (cx - 148, H - 700), "SABSCENE DAILY", 28, (*INK, int(255 * brand_t)), 4.6)


# --------------------------------------------------------------------- maps
_WORLD: list | None = None
_DATA = Path(__file__).resolve().parent.parent / "docmachine" / "studio" / "data" / "world.json"

# Enough places for history/geography shorts, so a map works even when the
# script only names a place. lon, lat in degrees.
GAZETTEER = {
    "india": (78.0, 22.0), "delhi": (77.21, 28.61), "new delhi": (77.21, 28.61),
    "mumbai": (72.87, 19.07), "thane": (72.97, 19.22), "bombay": (72.87, 19.07), "kolkata": (88.36, 22.57), "chennai": (80.27, 13.08),
    "bengaluru": (77.59, 12.97), "bangalore": (77.59, 12.97), "hyderabad": (78.48, 17.38),
    "ahmedabad": (72.57, 23.02), "pune": (73.85, 18.52), "jaipur": (75.79, 26.91),
    "lucknow": (80.94, 26.84), "patna": (85.13, 25.59), "bhopal": (77.41, 23.25),
    "varanasi": (82.97, 25.32), "haridwar": (78.16, 29.94), "kanpur": (80.33, 26.45),
    "agra": (78.02, 27.18), "amritsar": (74.87, 31.63), "srinagar": (74.79, 34.08),
    "guwahati": (91.74, 26.14), "bhubaneswar": (85.82, 20.29), "ranchi": (85.31, 23.34),
    "raipur": (81.63, 21.25), "goa": (74.0, 15.4), "kochi": (76.27, 9.93),
    "thiruvananthapuram": (76.94, 8.52), "kanyakumari": (77.54, 8.08),
    "sundarbans": (88.9, 21.9), "tamralipta": (87.92, 22.28), "tamluk": (87.92, 22.28),
    "suvarnabhumi": (105.0, 10.0), "southeast asia": (105.0, 10.0), "java": (110.0, -7.0),
    "sumatra": (101.0, 0.5), "malacca": (102.25, 2.19), "rome": (12.5, 41.9), "bay of bengal": (88.0, 15.0), "arabian sea": (66.0, 15.0),
    "himalayas": (83.0, 29.0), "ganga": (85.0, 25.4), "ganges": (85.0, 25.4),
    "indus": (68.5, 27.0), "brahmaputra": (91.0, 26.3), "thar": (71.0, 26.5),
    "mohenjo-daro": (68.14, 27.33), "harappa": (72.86, 30.63), "taxila": (72.79, 33.74),
    "lothal": (72.25, 22.52), "dholavira": (70.22, 23.89), "nalanda": (85.44, 25.14),
    "pataliputra": (85.13, 25.59), "vijayanagara": (76.46, 15.33), "hampi": (76.46, 15.33),
    "kalinga": (85.0, 20.3), "panipat": (76.97, 29.39), "plassey": (88.25, 23.8),
    "buxar": (83.98, 25.56), "jallianwala": (74.87, 31.62), "dandi": (72.75, 20.9),
    "sabarmati": (72.58, 23.06), "champaran": (84.75, 26.65), "kheda": (72.68, 22.75),
    "new moore": (89.0, 21.6), "south talpatti": (89.0, 21.6), "kutch": (69.5, 23.5),
    "lakshadweep": (72.6, 10.5), "andaman": (92.7, 11.7), "nicobar": (93.7, 8.0),
    "sri lanka": (80.7, 7.8), "nepal": (84.0, 28.3), "bhutan": (90.4, 27.5),
    "bangladesh": (90.3, 23.7), "pakistan": (69.3, 30.4), "afghanistan": (67.7, 33.9),
    "china": (104.0, 35.0), "myanmar": (96.0, 21.0), "tibet": (88.0, 31.0),
    "kathmandu": (85.32, 27.72), "dhaka": (90.41, 23.81), "karachi": (67.01, 24.86),
    "lahore": (74.35, 31.55), "islamabad": (73.05, 33.69), "colombo": (79.86, 6.93),
    "london": (-0.13, 51.51), "paris": (2.35, 48.86), "berlin": (13.4, 52.52),
    "moscow": (37.62, 55.76), "istanbul": (28.98, 41.01), "cairo": (31.24, 30.04),
    "dubai": (55.27, 25.2), "singapore": (103.82, 1.35), "tokyo": (139.69, 35.69),
    "beijing": (116.4, 39.9), "washington": (-77.04, 38.9), "new york": (-74.01, 40.71),
    "suez": (32.55, 29.97), "cape of good hope": (18.47, -34.36), "colombo port": (79.85, 6.95),
}

MOODS = {
    "cosmos": ("space", "planet", "moon", "mars", "sun", "star", "universe", "cosmos",
               "rocket", "orbit", "galaxy", "satellite", "eclipse"),
    "mystery": ("lost", "vanish", "sank", "sink", "disappear", "mystery", "ghost", "secret",
                "wreck", "missing", "abandon", "ruins", "buried", "dead", "died"),
    "epic": ("empire", "war", "battle", "king", "queen", "independence", "revolution",
             "dynasty", "invasion", "ancient", "history", "freedom", "revolt", "siege"),
    "warm": ("mother", "family", "village", "teacher", "farmer", "food", "wedding",
             "festival", "friend", "home", "love", "song", "school", "market"),
}


def world() -> list:
    global _WORLD
    if _WORLD is None:
        _WORLD = json.loads(_DATA.read_text(encoding="utf-8")) if _DATA.exists() else []
    return _WORLD


def place_xy(place: dict) -> tuple[float, float] | None:
    lon, lat = place.get("lon"), place.get("lat")
    if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
        return float(lon), float(lat)
    name = str(place.get("name") or "").strip().lower()
    if name in GAZETTEER:
        return GAZETTEER[name]
    for key, val in GAZETTEER.items():
        if key in name or name in key:
            return val
    return None


def pick_mood(script: dict, text: str = "") -> str:
    """Pick a music bed that suits the story (keyword vote, calm when unsure)."""
    blob = " ".join([text, str(script.get("title") or ""), str(script.get("hook") or "")]).lower()
    best, score = "calm", 0
    for mood, words in MOODS.items():
        hits = sum(blob.count(w) for w in words)
        if hits > score:
            best, score = mood, hits
    return best


SCENES = {
    "title": scene_title, "big": scene_big, "chapter": scene_big, "fact": scene_fact,
    "stat": scene_fact, "timeline": scene_timeline, "points": scene_points,
    "quote": scene_quote, "map": scene_map, "pin": scene_map, "draw": scene_draw,
    "journey": scene_journey, "route": scene_journey, "year": scene_year,
    "end": scene_end,
}


_GRAIN_CACHE: dict[int, Image.Image] = {}


def still(scene: dict, idx: int, total: int, seed: int, progress: float = 1.0) -> Image.Image:
    # Bot preset: har scene kind ka apna motion feel (speed/ease/pop).
    # Endpoints 0/1 par sahi rehte hain, isliye aakhri frame hamesha poora dikhega.
    kind0 = (scene.get("show") or {}).get("t", "")
    progress, _pop = motion_presets.warp(str(kind0), progress)
    img = paper_bg(seed).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    show = scene.get("show") or {}
    if W > H:
        # Landscape long video: native 16:9 compositions, not a stretched page.
        from .longform import landscape
        landscape.draw_scene(img, d, scene, idx, total, progress)
    else:
        # Vertical Short: the layout table picks the composition, so a scene
        # may ask for a different vertical-safe layout and unknown layouts
        # fall back to the plain part card.
        layout = shorts_layouts.choose(show)
        _SHORTS_BY_LAYOUT.get(layout, scene_big)(img, d, show, idx, total, progress)
    key = seed + 41 + W * 100000 + H
    if key not in _GRAIN_CACHE:
        g = _noise(W, H, key).convert("L").point(lambda v: int(128 + (v - 128) * 1.2))
        _GRAIN_CACHE[key] = Image.merge("RGB", (g, g, g))
    out = ImageChops.overlay(img.convert("RGB"), _GRAIN_CACHE[key])
    out = motion_presets.apply_pop(out, _pop)
    return out.convert("RGBA")


# One composition per vertical layout. The table is the Shorts layout table.
_SHORTS_BY_LAYOUT = {
    "title": scene_title,
    "part": scene_big,
    "cards": scene_points,
    "timeline": scene_timeline,
    "stat": scene_fact,
    "quote": scene_quote,
    "map": scene_map,
    "journey": scene_journey,
    "draw": scene_draw,
    "year": scene_year,
    "end": scene_end,
}


def _frame_init(w: int, h: int) -> None:
    # spawn context me har worker apna module import karta hai (canvas 1080x1920)
    set_canvas(w, h)


def _render_frame(job) -> None:
    fdir, name, sc, idx, total, k, count = job
    prog = min(1.0, (k / max(count - 1, 1)) / 0.78)
    still(sc, idx, total, seed=11 + idx * 7, progress=prog).convert("RGB").save(
        str(Path(fdir) / name), quality=94)


# --------------------------------------------------------------------- timeline
def _scene_voice_dur(pace, vdir: Path, sid: str, say: str):
    """(voice_seconds, words, origin) for one scene.

    origin is "measured" (stored Phase 5 sidecar dur), "wav" (measured from
    the wav itself), "estimate" (word count, only when no audio exists) or
    "visual_only" (no narration: the minimum scene length holds the card).
    """
    vf = vdir / "voice" / f"{sid}.json"
    wav = vdir / "voice" / f"{sid}.wav"
    words: list = []
    if vf.exists():
        try:
            data = json.loads(vf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        stored = data.get("dur")
        words = [{"w": str(w.get("w") or w.get("text") or ""),
                    "s": round(float(w.get("s") or w.get("start") or 0) + pace.lead, 3),
                    "e": round(float(w.get("e") or w.get("end") or 0) + pace.lead, 3)}
                 for w in (data.get("words") or []) if isinstance(w, dict)]
        try:
            stored_f = float(stored) if stored else 0.0
        except (TypeError, ValueError):
            stored_f = 0.0
        if stored_f > 0 and wav.exists():
            return stored_f, words, "measured"
        measured = render_engine.measure_duration(wav) if wav.exists() else None
        if measured:
            return measured, words, "wav"
        if stored_f > 0:
            return stored_f, words, "measured"
    measured = render_engine.measure_duration(wav) if wav.exists() else None
    if measured:
        return measured, words, "wav"
    if say:
        return len(say.split()) / 2.6, words, "estimate"
    return 0.0, words, "visual_only"


def timeline(vdir: Path) -> dict:
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    pace = pacing.from_script(script)
    raw, n = [], 0
    for ch in script.get("chapters", []):
        for sc in ch.get("scenes", []):
            n += 1
            sid = f"{n:03d}"
            say = (sc.get("say") or "").strip()
            dur_v, words, origin = _scene_voice_dur(pace, vdir, sid, say)
            dur = max(pace.min_scene, pace.lead + dur_v + pace.pause)
            raw.append({"id": sid, "say": say, "show": sc.get("show") or {},
                        "dur": round(dur, 3), "voice_dur": round(dur_v, 3),
                        "voice_origin": origin,
                        "chapter": ch.get("title", ""), "words": words})
    scenes, total = render_engine.plan_timeline(raw)
    return {"title": script.get("title", ""), "scenes": scenes,
            "duration": total, "script": script}


# --------------------------------------------------------------------- captions
# Screen caption hamesha English/Hinglish (Latin) me. Awaaz Hindi (Devanagari)
# hi rehti hai; sirf dikhne wala text Latin me badal jata hai.
"""Devanagari -> Hinglish (Latin) transliteration. Chhota, bina library ke."""
VOW = {
    'अ':'a','आ':'aa','इ':'i','ई':'ee','उ':'u','ऊ':'oo','ऋ':'ri','ए':'e','ऐ':'ai',
    'ओ':'o','औ':'au','अं':'am','अः':'ah','ॐ':'om',
}
CONS = {
    'क':'k','ख':'kh','ग':'g','घ':'gh','ङ':'n','च':'ch','छ':'chh','ज':'j','झ':'jh',
    'ञ':'ny','ट':'t','ठ':'th','ड':'d','ढ':'dh','ण':'n','त':'t','थ':'th','द':'d',
    'ध':'dh','न':'n','प':'p','फ':'f','ब':'b','भ':'bh','म':'m','य':'y','र':'r',
    'ल':'l','व':'v','श':'sh','ष':'sh','स':'s','ह':'h','क्ष':'ksh','त्र':'tr','ज्ञ':'gy',
    'ड़':'d','ढ़':'dh','फ़':'f','ज़':'z','क़':'q','ख़':'kh','ग़':'g',
}
# matra (dependent vowel) -> uska pehla hissa; consonant ke baad lagta hai
MATRA = {
    'ा':'aa','ि':'i','ी':'ee','ु':'u','ू':'oo','ृ':'ri','े':'e','ै':'ai',
    'ो':'o','ौ':'au','ॉ':'o','ं':'n','ँ':'n','ः':'h','़':'',  # nukta/haldant handled below
}
HALANT = '्'
def _dev_word(w: str) -> str:
    out = []
    i = 0
    # conjuncts pehle match karo
    while i < len(w):
        chunk3 = w[i:i+3]
        chunk2 = w[i:i+2]
        ch = w[i]
        if chunk3 in CONS:
            out.append(CONS[chunk3]); i += 3
            if i < len(w) and w[i] in MATRA:
                out.append(MATRA[w[i]]); i += 1
            continue
        if chunk2 in CONS or chunk2 in VOW:
            tok = chunk2 if chunk2 in CONS else chunk2
            out.append(CONS.get(tok, VOW.get(tok, ''))); i += 2
            if tok in CONS and i < len(w) and w[i] in MATRA:
                m = MATRA[w[i]]
                if m and not (m in ('n','h') and False):
                    out.append(m)
                i += 1
            continue
        if ch in CONS:
            out.append(CONS[ch]); i += 1
            if i < len(w) and w[i] == HALANT:
                i += 1
                continue
            if i < len(w) and w[i] in MATRA:
                out.append(MATRA[w[i]]); i += 1
            else:
                out.append('a')
            continue
        if ch in VOW:
            out.append(VOW[ch]); i += 1; continue
        if ch in MATRA:
            out.append(MATRA[ch]); i += 1; continue
        if ch == HALANT:
            i += 1; continue
        if ord(ch) == 0x200d:  # ZWJ
            i += 1; continue
        out.append(ch); i += 1
    s = ''.join(out)
    # double 'a' fix: 'aa' pehle se sahi hai; 'aaa' ko 'aa' karo
    s = s.replace('aaa', 'aa')
    return s
def _to_hinglish_raw(text: str) -> str:
    if not text:
        return text
    words = text.replace('\u2014',' ').replace('-',' ').split()
    res = []
    for w in words:
        # trailing punctuation alag rakho
        tail = ''
        while w and w[-1] in '.!?,"।॥…':
            tail = w[-1] + tail; w = w[:-1]
        if not w:
            res.append(tail); continue
        res.append(_dev_word(w) + tail)
    return ' '.join(x for x in res if x)

def to_hinglish(text: str) -> str:
    """Devanagari caption ko English aksharo me badlo. Latin pehle se hai to waisa hi rakho."""
    if not text:
        return text
    t = text.replace("।", " . ").replace("॥", " . ").replace("…", " ... ")
    out = []
    for w in t.split():
        if not any("ऀ" <= ch <= "ॿ" for ch in w):
            out.append(w)
        else:
            out.append(_to_hinglish_raw(w))
    return " ".join(x for x in out if x)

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
            text = to_hinglish(" ".join(w["w"] for w in cue).strip())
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
def sh(args: list[str], timeout: int | None = None) -> None:
    """Run one ffmpeg/ffprobe command (Phase 6: engine-wrapped, bounded).

    Kept name for the existing call sites. Failures now raise
    render_engine.RenderError with a reason instead of SystemExit, so a
    failed render can never be recorded as a finished build.
    """
    render_engine.run_command(args, timeout=timeout)


def dur_of(path: Path) -> float:
    """Measured duration in seconds; 0.0 only when nothing can be read."""
    return render_engine.measure_duration(Path(path)) or 0.0


def _clip_cached(sc, idx: int, total: int, profile, cache_dir: Path, clip: Path) -> bool:
    """Reuse a validated cached scene clip; copy it into the work folder.

    Returns False (and renders) on a miss or a corrupt entry. The copy is
    atomic through render_engine, so the work folder never holds a partial
    clip.
    """
    key = render_engine.clip_cache_key(sc, idx, total, profile)
    hit = render_engine.cache_get(cache_dir, key, profile)
    if hit is None:
        return False
    # Copy (not move): the cache entry stays for the next render, and the
    # copy-once check below guards against truncated copies.
    clip.parent.mkdir(parents=True, exist_ok=True)
    tmp = clip.with_name(f".{clip.name}.tmp")
    try:
        shutil.copyfile(hit, tmp)
        shutil.copyfile(tmp, clip)
    finally:
        tmp.unlink(missing_ok=True)
    return clip.exists()


def build(vdir: Path, music: str | None = None, preview: bool = False, out_name: str | None = None,
          captions_on: bool = True, spec=None, telemetry: dict | None = None) -> Path:
    """Render one video folder (Phase 6).

    ``spec`` is the caller's render spec (SHORTS or LONG_FORM): the canvas
    must match it, so a portrait canvas can never enter the long-form path
    or the reverse. ``telemetry`` (a dict from the caller, or created here)
    collects stage seconds and counts; the dict is also stored at
    ``vdir/render_telemetry.json`` on success and on failure. The final
    file is written to a temp name and moved into place only after the
    encode validates, so an old good video is never half-overwritten.
    """
    started = time.perf_counter()
    tele = telemetry if telemetry is not None else render_engine.new_telemetry()
    spec = spec or (render_spec.LONG_FORM if not captions_on else render_spec.SHORTS)
    vdir = Path(vdir).resolve()
    try:
        profile = render_engine.profile_for(spec)
        settings = render_engine.load_settings(profile)
        render_engine.require_ffmpeg()
        render_engine.check_canvas(profile, W, H)
        tl = timeline(vdir)
        if not tl["scenes"]:
            raise render_engine.RenderError(
                "script me koi scene nahi mila (chapters khaali?)",
                reason=render_engine.REASON_INVALID_SPEC)
        return _build_inner(vdir, tl, music=music, preview=preview,
                            out_name=out_name, captions_on=captions_on,
                            profile=profile, settings=settings, tele=tele,
                            started=started)
    except (render_engine.RenderError, RuntimeError, SystemExit) as exc:
        # A failed render must never look like a finished build: record the
        # reason in telemetry (and the failure file), then re-raise as a
        # RenderError whatever form the failure took.
        reason = getattr(exc, "reason", render_engine.REASON_ENCODING_FAILED)
        tele["failed"] = True
        tele["failure_reason"] = reason
        tele["seconds"] = round(time.perf_counter() - started, 3)
        try:
            (vdir / "render_telemetry.json").write_text(
                json.dumps(tele, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        if isinstance(exc, render_engine.RenderError):
            raise
        raise render_engine.RenderError(str(exc) or "render failed", reason=reason) from exc


def _build_inner(vdir: Path, tl: dict, *, music, preview, out_name, captions_on,
                 profile, settings, tele, started) -> Path:
    work = vdir / ".paper"
    stills, clips = work / "stills", work / "clips"
    cache_dir = vdir / ".render-cache"
    for p in (stills, clips, cache_dir):
        p.mkdir(parents=True, exist_ok=True)
    total = len(tl["scenes"])
    trans = float(getattr(settings, "timeout", 3600))
    tele["threads"] = int(getattr(settings, "threads", 2) or 0) or 2
    tele["scenes"] = total
    tele["transitions"] = sum(1 for sc in tl["scenes"][1:] if (sc.get("transition") or {}).get("seconds", 0) > 0)
    tele["missing_audio_scenes"] = [sc["id"] for sc in tl["scenes"] if sc.get("voice_origin") == "estimate"]
    print(f"paper: {total} scenes, {tl['duration']:.1f}s")
    clock = time.time()

    def step(name: str) -> None:
        nonlocal clock
        now = time.time()
        render_engine.stamp_step(tele, name, now - clock)
        print(f"paper: {name} {now - clock:.0f}s")
        clock = now

    # Frames CPU-bound hain (har frame ek full Pillow render). Scenes ke
    # andar ke frames ko worker processes me baanto - long video ke hazaron
    # frames isi se bane the, iske bina render ghanton leta tha.
    workers = _bounded_workers(frame_workers())
    pool = None
    if workers > 1:
        try:
            pool = multiprocessing.get_context("spawn").Pool(
                workers, initializer=_frame_init, initargs=(W, H))
        except Exception:  # noqa: BLE001
            pool = None
    print(f"paper: frame workers = {workers if pool else 1}")

    # 1+2. picture: a still with slow motion, except maps, which are drawn by hand
    try:
        for i, sc in enumerate(tl["scenes"]):
            _sc_t0 = time.perf_counter()
            frames = max(int(round(sc["dur"] * FPS)), 2)
            kind = (sc["show"] or {}).get("t")
            clip = clips / f"{sc['id']}.mp4"
            # Resume first: a validated cached clip (or one already in the
            # clips folder from an interrupted run) is reused BEFORE any
            # frame rendering, so a restart never re-renders finished
            # scenes. cache_get validates size and probe, not just presence.
            if _clip_cached(sc, i, total, profile, cache_dir, clip):
                tele["cache_hits"] += 1
                print(f"paper: [stage=render scene={sc['id']} chapter={sc.get('chapter','')}] "
                      f"resumed from clip cache (elapsed {time.perf_counter() - _sc_t0:.1f}s)", flush=True)
                continue
            if kind in ("map", "pin", "draw", "journey", "route", "year", "title",
                        "big", "chapter", "fact", "stat", "timeline", "points", "quote",
                        "end", "compare", "chart"):
                fdir = work / f"frames_{sc['id']}"
                fdir.mkdir(parents=True, exist_ok=True)
                # 30 fps: har frame par pen thoda aage badhta hai, atak-atak nahi lagta
                count = max(18, int(round(sc["dur"] * FPS)))
                # a drawing finishes at 78% of the scene, then the frame holds
                if pool is not None:
                    jobs = [(str(fdir), f"f{k:04d}.jpg", sc, i, total, k, count)
                            for k in range(count)]
                    for _ in pool.imap_unordered(_render_frame, jobs, chunksize=8):
                        pass
                else:
                    for k in range(count):
                        prog = min(1.0, (k / max(count - 1, 1)) / 0.78)
                        still(sc, i, total, seed=11 + i * 7, progress=prog).convert("RGB").save(
                            fdir / f"f{k:04d}.jpg", quality=94)
                if not _clip_cached(sc, i, total, profile, cache_dir, clip):
                    tele["cache_misses"] += 1
                    sh(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                        "-t", f"{sc['dur']:.3f}",
                        "-i", str(fdir / "f%04d.jpg"),
                        "-vf", f"tpad=stop_mode=clone:stop_duration={sc['dur']:.1f},setsar=1,format=yuv420p",
                        "-t", f"{sc['dur']:.3f}", *profile.join_args(), str(clip)], timeout=trans)
                    render_engine.cache_put(cache_dir, render_engine.clip_cache_key(sc, i, total, profile), clip)
                else:
                    tele["cache_hits"] += 1
                # hazaron JPG frames cache me na jamein - clip ban gayi to kaat do
                shutil.rmtree(fdir, ignore_errors=True)
                print(f"paper: {kind} {sc['id']} drawn in {count} frames "
                      f"(elapsed {time.perf_counter() - _sc_t0:.1f}s)", flush=True)
                continue
            still(sc, i, total, seed=11 + i * 7).convert("RGB").save(stills / f"{sc['id']}.png")
            zin = i % 2 == 0
            motion = composition.motion_of(sc.get("show") or {})
            if motion == "zoom":
                z = (f"min(1+0.08*on/{frames},1.08)" if zin
                     else f"max(1.08-0.08*on/{frames},1.0)")
            elif motion == "still":
                z = "1.0"
            else:
                z = (f"min(1+0.10*on/{frames},1.10)" if zin else f"max(1.10-0.10*on/{frames},1.0)")
            drift = f"(on-{frames})*1.4" if i % 4 == 1 else "0"
            # Focal point from the scene plan, clamped small: the page may drift,
            # it must not swim. Default focus is the centre, so old scripts match.
            fx, fy = composition.focus_of(sc.get("show") or {})
            ax = int((fx - 0.5) * W * 0.10)
            ay = int((fy - 0.5) * H * 0.10)
            print(f"paper: [stage=render scene={sc['id']} chapter={sc.get('chapter','')}] "
                  f"{'resumed/static' if _clip_cached(sc, i, total, profile, cache_dir, clip) else 'rendering'} "
                  f"(elapsed {time.perf_counter() - _sc_t0:.1f}s)", flush=True)
            if not _clip_cached(sc, i, total, profile, cache_dir, clip):
                tele["cache_misses"] += 1
                sh(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS),
                    "-t", f"{sc['dur']:.3f}", "-i", str(stills / f"{sc['id']}.png"),
                    "-vf", f"scale={W*2}:{H*2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)+{ax}':"
                           f"y='ih/2-(ih/zoom/2)+({ay}+{drift})':d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p",
                    "-frames:v", str(frames), *profile.join_args(),
                    str(clip)], timeout=trans)
                render_engine.cache_put(cache_dir, render_engine.clip_cache_key(sc, i, total, profile), clip)
            else:
                tele["cache_hits"] += 1
    finally:
        if pool is not None:
            pool.terminate()
            pool.join()

    step("picture")
    # 3. join with dissolves. Offsets and bounds come from the Phase 6
    # timeline plan, so they can never exceed a neighbour's span, never go
    # negative, and always match the caption/audio clock built above.
    ordered = [clips / f"{sc['id']}.mp4" for sc in tl["scenes"]]
    inputs: list[str] = []
    for clip in ordered:
        inputs += ["-i", str(clip)]
    filters, acc = [], "[0:v]"
    for i in range(1, len(ordered)):
        tr = tl["scenes"][i].get("transition") or {}
        name = tr.get("name") or "fade"
        seconds = float(tr.get("seconds") or 0.0)
        offset = float(tl["scenes"][i].get("xfade_offset") or 0.0)
        label = f"[x{i}]"
        filters.append(f"{acc}[{i}:v]xfade=transition={name}:duration={seconds:.3f}:offset={offset:.3f}{label}")
        acc = label
    joined = work / "joined.mp4"
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
        "-map", acc, *profile.join_args(),
        str(joined)], timeout=trans)

    step("join")
    # 4. narration track: each scene's voice spans its display span on the
    # joined timeline (dur minus the incoming transition), so picture,
    # captions and words share one clock and the last scene is never cut.
    parts = []
    for sc in tl["scenes"]:
        span = float(sc.get("display_dur") or sc["dur"])
        src = vdir / "voice" / f"{sc['id']}.wav"
        seg = work / f"vo_{sc['id']}.wav"
        if src.exists():
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                "-af", f"adelay={int(LEAD*1000)}:all=1,apad=whole_dur={span:.3f}",
                "-t", f"{span:.3f}", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(seg)], timeout=trans)
        else:
            sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                "-t", f"{span:.3f}", "-c:a", "pcm_s16le", str(seg)], timeout=trans)
        parts.append(f"file '{seg.as_posix()}'")
    (work / "vo_list.txt").write_text("\n".join(parts), encoding="utf-8")
    voice = work / "voice.wav"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(work / "vo_list.txt"), "-c", "copy", str(voice)], timeout=trans)

    step("voice track")
    # 5. music bed under the voice, ducked, normalised
    told = " ".join(sc.get("say", "") for sc in tl["scenes"])
    chosen = str(tl["script"].get("music") or "").strip().lower()
    mood = music or (chosen if chosen and chosen != "auto" else pick_mood(tl["script"], told))
    bed = vdir / f"{mood}.wav"
    if not bed.exists():
        bed = Path(__file__).resolve().parent.parent / "docmachine" / "studio" / "music" / f"{mood}.wav"
    D = f"{tl['duration']:.3f}"
    mix = work / "mix.m4a"
    if bed.exists() and mood != "none":
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-stream_loop", "-1", "-i", str(bed),
            "-filter_complex",
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={float(getattr(settings, "music_gain", 0.17)):.3f},"
            f"afade=t=in:d=2.5,afade=t=out:st={max(0, tl['duration']-4):.2f}:d=4[m];"
            f"[0:a]aformat=channel_layouts=stereo,asplit=2[v][sc];"
            f"[m][sc]sidechaincompress=threshold=0.03:ratio=5:attack=60:release=800[md];"
            f"[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]",
            "-map", "[out]", "-t", D, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(mix)], timeout=trans)
    else:
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ac", "2", "-ar", "48000",
            "-c:a", "aac", "-b:a", "192k", str(mix)], timeout=trans)

    step("audio mix")
    if not captions_on:
        # Long video: owner ne caption band karne ko kaha hai. Sirf audio mix
        # ko picture par chadhao, caption track bilkul nahi banta.
        out = vdir / (out_name or ("preview.mp4" if preview else f"{vdir.name}.mp4"))
        tmp_out = work / f".{out.stem}.tmp{out.suffix}"
        try:
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(mix),
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
                "-movflags", "+faststart", str(tmp_out)], timeout=trans)
            info = render_engine.validate_render_output(tmp_out, profile)
            render_engine.atomic_replace(tmp_out, out)
        except BaseException:
            tmp_out.unlink(missing_ok=True)
            raise
        print(f"paper: done (no captions) -> {out}  ({info['duration']:.1f}s)")
        return _finish(vdir, work, tele, started, out)
    # 6. captions as one transparent track, then a single overlay
    pngs, spans = captions(vdir, tl, work)
    blank = work / "cap_blank.png"
    if not blank.exists():
        Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    entries, cursor = [], 0.0
    for png, (start, end) in zip(pngs, spans):
        gap = start - cursor
        if gap > 0.02:
            entries.append((blank, gap))
        entries.append((png, max(end - start, 0.12)))
        cursor = start + max(end - start, 0.12)
    tail = tl["duration"] - cursor
    if tail > 0.02:
        entries.append((blank, tail))
    lines = []
    for path, secs in entries:
        lines.append(f"file '{path.as_posix()}'")
        lines.append(f"duration {secs:.3f}")
    lines.append(f"file '{entries[-1][0].as_posix()}'")
    (work / "cap_list.txt").write_text("\n".join(lines), encoding="utf-8")
    cap_mov = work / "captions.mov"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(work / "cap_list.txt"), "-vf", f"fps={FPS},format=rgba",
        "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
        "-qscale:v", "20", str(cap_mov)], timeout=trans)

    step("caption track")
    out = vdir / (out_name or ("preview.mp4" if preview else f"{vdir.name}.mp4"))
    tmp_out = work / f".{out.stem}.tmp{out.suffix}"
    try:
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(mix), "-i", str(cap_mov),
            "-filter_complex", "[0:v][2:v]overlay=0:0:format=auto[v]",
            "-map", "[v]", "-map", "1:a", *profile.final_args(),
            str(tmp_out)], timeout=trans)
        info = render_engine.validate_render_output(tmp_out, profile)
        render_engine.atomic_replace(tmp_out, out)
    except BaseException:
        tmp_out.unlink(missing_ok=True)
        raise
    print(f"paper: done -> {out}  ({info['duration']:.1f}s, {len(pngs)} captions)")
    return _finish(vdir, work, tele, started, out)


def _finish(vdir: Path, work: Path, tele: dict, started: float, out: Path) -> Path:
    """Success path: clean the work folder, write telemetry, return out."""
    shutil.rmtree(work, ignore_errors=True)
    tele["failed"] = False
    tele["failure_reason"] = ""
    tele["seconds"] = round(time.perf_counter() - started, 3)
    tele["output_bytes"] = out.stat().st_size if out.exists() else 0
    try:
        (vdir / "render_telemetry.json").write_text(
            json.dumps(tele, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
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
