"""Native 1920x1080 compositions for the long video.

The portrait scene functions in ``paper.py`` are built around a tall page: one
column, big centred type, a caption band at the bottom. Stretching those into
16:9 wastes the sides of the frame. This module composes for a wide screen:
a text column and a visual column, a horizontal timeline, side-by-side
comparison, a bar chart, a wide quote, and map plates.

Everything here uses the paper primitives (fonts, torn cards, map fill, pins,
sketch icons), so the long video keeps the same paper identity as the Shorts
without reusing the Shorts layout. Drawing is CPU only and deterministic.

``draw_scene`` is called from ``paper.still`` when the canvas is landscape. It
draws on the frame it gets; the caller adds grain and the motion preset.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw

from .. import paper
from ..visual import composition
from . import layouts

MARGIN = 120
COLUMN_GAP = 60


# --------------------------------------------------------------------- helpers
def _W() -> int:
    return paper.W


def _H() -> int:
    return paper.H


def _right() -> int:
    return paper.W - MARGIN


def _kicker(d, text: str, x: int = MARGIN, y: int = 70) -> None:
    paper.caps(d, (x, y), (text or "A STORY IN PAPER").upper()[:44], 24, paper.INK)
    d.line([x, y + 54, x + 96, y + 54], fill=paper.RED, width=6)


def _rule(d, x: int, y: int, width: int = 150, color=None, w: int = 9) -> None:
    d.line([x, y, x + width, y], fill=color or paper.RED, width=w)


def _chip(d, x: int, y: int, text: str, ink=None, size: int = 28,
          fill=None) -> int:
    f = paper.font("body", size)
    label = str(text or "").strip()[:26]
    tw = f.getlength(label)
    d.rectangle([x, y, x + tw + 34, y + size + 22],
                fill=fill or (252, 247, 235, 235),
                outline=(176, 158, 126, 180), width=2)
    d.text((x + 17, y + 9), label, font=f, fill=ink or paper.INK)
    return int(tw + 34)


def _fade(progress: float, start: float, dur: float = 0.16) -> float:
    return paper._fade01(progress, start, dur)


def _title_block(d, text: str, x: int, y: int, max_w: int,
                 size: int = 96, max_lines: int = 3, ink=None) -> int:
    f, lines = paper.fit(str(text or "").upper(), "heavy", size, max_w, max_lines)
    return paper.block(d, (x, y), lines, f, ink or paper.INK, 0.98)


def _body_block(d, text: str, x: int, y: int, max_w: int, size: int = 40,
                max_lines: int = 3, ink=None) -> int:
    f, lines = paper.fit(str(text or ""), "body", size, max_w, max_lines)
    return paper.block(d, (x, y), lines, f, ink or paper.GREY, 1.22)


def _halftone_band(img, y: int, height: int = 240) -> None:
    band = paper.halftone(520, paper.INK, 20, 5.0)
    band = band.resize((_W(), min(height, band.height)))
    img.alpha_composite(band, (0, y))


# ----------------------------------------------------------------------- cards
def layout_title(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "A STORY IN PAPER")
    col_w = int(_W() * 0.50)
    y = _title_block(d, sc.get("title"), MARGIN, 230, col_w, 148, 3)
    _rule(d, MARGIN, y + 26, 170)
    if sc.get("sub"):
        _body_block(d, sc.get("sub"), MARGIN, y + 62, col_w, 46, 2, paper.GREY)
    _route_panel(img, d, sc, int(_W() * 0.58), 190, _right(), _H() - 150,
                 idx, progress)
    if sc.get("caption"):
        paper.caps(d, (MARGIN, _H() - 96), str(sc["caption"]).upper()[:44], 22, paper.GREY)


def layout_part(img, d, sc, idx, total, progress) -> None:
    n = sc.get("n") or (idx + 1)
    num = str(n).zfill(2)
    size = 360
    f = paper.font("heavy", size)
    while f.getlength(num) > _W() * 0.30 and size > 140:
        size -= 20
        f = paper.font("heavy", size)
    d.text((MARGIN, _H() * 0.22), num, font=f, fill=paper.RED)
    d.line([int(_W() * 0.36), 210, int(_W() * 0.36), _H() - 200],
           fill=(*paper.INK, 90), width=3)
    _kicker(d, sc.get("kicker") or "PART", int(_W() * 0.41))
    y = _title_block(d, sc.get("title") or "", int(_W() * 0.41), 280,
                     int(_W() * 0.52), 112, 3)
    if sc.get("sub"):
        _body_block(d, sc.get("sub"), int(_W() * 0.41), y + 56,
                    int(_W() * 0.52), 42, 2, paper.GREY)


def layout_cards(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "WHAT MATTERS")
    top = 200
    if sc.get("title"):
        top = _title_block(d, sc["title"], MARGIN, 150, _W() - 2 * MARGIN, 76, 2) + 40
    items = [it for it in (sc.get("items") or [])[:4] if isinstance(it, dict)]
    if not items:
        return _fallback_block(d, sc, top)
    n = len(items)
    gap = 30
    width = int((_W() - 2 * MARGIN - gap * (n - 1)) / n)
    height = min(470, _H() - top - 200)
    for i, item in enumerate(items):
        t = _fade(progress, 0.06 + i * 0.10, 0.18)
        if t <= 0:
            continue
        x0 = MARGIN + i * (width + gap)
        y0 = top + int((1 - t) * 30)
        paper.torn_card(img, (x0, y0, x0 + width, y0 + height),
                        paper.CARD if i % 2 == 0 else (247, 240, 222),
                        seed=idx * 10 + i, rot=(-0.6 if i % 2 == 0 else 0.6))
        d.text((x0 + 40, y0 + 26), str(i + 1), font=paper.font("heavy", 88), fill=paper.RED)
        _body_block(d, item.get("text"), x0 + 40, y0 + 150, width - 80, 40, 4, paper.INK)


def layout_timeline(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "THE TIMELINE")
    if sc.get("title"):
        _title_block(d, sc["title"], MARGIN, 140, _W() - 2 * MARGIN, 70, 1)
    events = [ev for ev in (sc.get("events") or [])[:5] if isinstance(ev, dict)]
    if not events:
        return _fallback_block(d, sc, 260)
    axis_y = int(_H() * 0.56)
    x0, x1 = MARGIN + 40, _right() - 40
    n = len(events)
    line_t = min(1.0, max(0.0, (progress - 0.05) / 0.55))
    d.line([x0, axis_y, x0 + (x1 - x0) * line_t, axis_y], fill=paper.INK, width=5)
    step = (x1 - x0) / max(n - 1, 1)
    for i, ev in enumerate(events):
        t = _fade(progress, 0.10 + i * (0.60 / n), 0.16)
        if t <= 0:
            continue
        cx = int(x0 + step * i)
        hot = i == n - 1
        colour = paper.RED if hot else paper.INK
        r = 15
        d.ellipse([cx - r, axis_y - r, cx + r, axis_y + r],
                  fill=(*colour, int(255 * t)))
        d.line([cx, axis_y - 60, cx, axis_y - 18], fill=(*paper.INK, 80), width=2)
        f = paper.font("heavy", 56)
        when = str(ev.get("when") or "")
        d.text((cx - f.getlength(when) / 2, axis_y - 140),
               when, font=f, fill=(*colour, int(255 * t)))
        fe, lines = paper.fit(str(ev.get("label") or ""), "body", 34, int(step * 0.92), 3)
        # Keep the first and last labels inside the page instead of the frame edge.
        want = cx - int(step * 0.46)
        label_w = max((fe.getlength(line) for line in lines), default=0)
        lx = int(min(max(want, MARGIN), _right() - label_w))
        paper.block(d, (lx, axis_y + 46), lines, fe,
                    (*paper.GREY, int(255 * t)), 1.2)


def layout_stat(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "THE NUMBER")
    raw = str(sc.get("value") or "")
    suffix = str(sc.get("suffix") or "")
    target = composition._finite(raw.replace(",", ""))
    show_t = min(1.0, max(0.0, (progress - 0.04) / 0.55))
    if target is not None:
        eased = 1.0 - (1.0 - show_t) ** 3
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        value = (f"{target * eased:.{decimals}f}" if decimals
                 else f"{int(round(target * eased)):,}")
    else:
        value = raw
    size = 340
    f = paper.font("heavy", size)
    while f.getlength(value) > _W() * 0.48 and size > 120:
        size -= 20
        f = paper.font("heavy", size)
    while f.getlength(value) < _W() * 0.22 and size < 420:
        size += 20
        f = paper.font("heavy", size)
    d.text((MARGIN, _H() * 0.62), value, font=f, fill=paper.RED, anchor="ls")
    if suffix:
        d.text((MARGIN + f.getlength(value) + 12, _H() * 0.62 - 18), suffix,
               font=paper.font("heavy", 84), fill=paper.RED, anchor="ls")
    d.line([int(_W() * 0.56), 210, int(_W() * 0.56), _H() - 210],
           fill=(*paper.INK, 80), width=3)
    x = int(_W() * 0.61)
    y = _title_block(d, sc.get("label") or "", x, 290, int(_W() * 0.33), 76, 3)
    if sc.get("note"):
        _body_block(d, sc["note"], x, y + 40, int(_W() * 0.33), 38, 4, paper.GREY)
    _rule(d, x, y + 14, 120, w=7)


def layout_quote(img, d, sc, idx, total, progress) -> None:
    t = _fade(progress, 0.0, 0.20)
    if t > 0:
        layer = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
        paper.torn_card(layer, (MARGIN, 170, _right(), _H() - 170),
                        paper.CARD, seed=idx + 5, rot=0.5)
        paper._alpha_scale(layer, t)
        img.alpha_composite(layer)
    d.text((MARGIN + 40, 120), "\u201c", font=paper.font("serif", 220), fill=paper.RED)
    f, lines = paper.fit(str(sc.get("text") or ""), "serif", 62, _W() - 2 * MARGIN - 260, 5)
    top = 230
    for i, line in enumerate(lines):
        lt = _fade(progress, 0.10 + i * 0.10, 0.14)
        paper._text_fade(d, (MARGIN + 190, top + i * int(f.size * 1.18)), line, f,
                         paper.INK, lt, rise=18)
    if sc.get("by"):
        by = str(sc["by"])[:44].upper()
        paper.caps(d, (_right() - 240, _H() - 230), by, 26, paper.GREY)
    _kicker(d, sc.get("kicker") or "A LINE TO KEEP")


def layout_year(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "THE YEAR")
    year = str(sc.get("year") or "")
    size = 380
    f = paper.font("heavy", size)
    while f.getlength(year) > _W() * 0.46 and size > 120:
        size -= 20
        f = paper.font("heavy", size)
    d.text((MARGIN, _H() * 0.60), year, font=f, fill=paper.RED, anchor="ls")
    ticks_y = _H() * 0.72
    for i in range(9):
        x = MARGIN + i * 74
        tall = 26 if i % 3 == 0 else 14
        d.line([x, ticks_y, x, ticks_y - tall], fill=(*paper.INK, 150), width=3)
    d.line([int(_W() * 0.56), 220, int(_W() * 0.56), _H() - 220],
           fill=(*paper.INK, 80), width=3)
    x = int(_W() * 0.61)
    y = _title_block(d, sc.get("label") or "", x, 280, int(_W() * 0.33), 80, 3)
    _rule(d, x, y + 24, 130, w=8)
    if sc.get("note"):
        _body_block(d, sc["note"], x, y + 60, int(_W() * 0.33), 38, 3, paper.GREY)


def layout_draw(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "THE PICTURE")
    col_w = int(_W() * 0.38)
    y = _title_block(d, sc.get("title") or "", MARGIN, 220, col_w, 92, 3)
    _rule(d, MARGIN, y + 24, 140)
    labels = [str(lb) for lb in (sc.get("labels") or [])[:3] if str(lb).strip()]
    cy = y + 74
    for label in labels:
        _chip(d, MARGIN, cy, label, size=28)
        cy += 70
    _draw_panel(img, d, sc, int(_W() * 0.47), 170, _right(), _H() - 170, idx, progress)


def layout_map(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "ON THE MAP")
    col_w = int(_W() * 0.33)
    y = _title_block(d, sc.get("title") or sc.get("caption") or "", MARGIN, 240,
                     col_w, 88, 3)
    _rule(d, MARGIN, y + 24, 140)
    places = [str(pl.get("name")) for pl in (sc.get("places") or [])
              if isinstance(pl, dict) and pl.get("name")][:4]
    cy = y + 76
    for name in places:
        _chip(d, MARGIN, cy, name, size=27)
        cy += 66
    if sc.get("caption"):
        paper.caps(d, (MARGIN, _H() - 120), str(sc["caption"]).upper()[:40], 22, paper.GREY)
    _map_panel(img, d, sc, int(_W() * 0.40), 150, _right(), _H() - 150, idx, progress)


def layout_journey(img, d, sc, idx, total, progress) -> None:
    layout_map(img, d, sc, idx, total, progress)
    pts = _panel_points(sc, int(_W() * 0.40), 150, _right(), _H() - 150)
    if len(pts) < 2:
        return
    curve = paper._curve_pts(pts[0], pts[-1], bow=0.10)
    track_t = min(1.0, max(0.0, (progress - 0.10) / 0.50))
    paper._track_line(ImageDraw.Draw(img, "RGBA"), curve, track_t,
                      track_color=(42, 54, 84, 255), sleeper_color=(120, 92, 58, 255),
                      width=7, sleeper_gap=36)
    move_t = min(1.0, max(0.0, (progress - 0.52) / 0.34))
    if move_t > 0:
        pos, _ang = paper._pt_at(curve, min(0.97, max(0.03, move_t)))
        tile = Image.new("RGBA", (150, 110), (0, 0, 0, 0))
        paper.sketch.draw(ImageDraw.Draw(tile, "RGBA"), "plane", (2, 4, 148, 106),
                          1.0, random.Random(9), paper.INK, 5)
        img.alpha_composite(tile, (int(pos[0] - 75), int(pos[1] - 55)))


def layout_compare(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "SIDE BY SIDE")
    if sc.get("title"):
        _title_block(d, sc["title"], MARGIN, 130, _W() - 2 * MARGIN, 68, 1)
    top, bottom = 250, _H() - 120
    gap = 100
    width = int((_W() - 2 * MARGIN - gap) / 2)
    sides = [("left", MARGIN), ("right", MARGIN + width + gap)]
    for side_index, (key, x0) in enumerate(sides):
        side = sc.get(key) if isinstance(sc.get(key), dict) else {}
        t = _fade(progress, 0.05 + side_index * 0.12, 0.20)
        if t <= 0:
            continue
        layer = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
        paper.torn_card(layer, (x0, top, x0 + width, bottom),
                        paper.CARD if side_index == 0 else (247, 240, 222),
                        seed=idx * 10 + side_index, rot=(-0.7 if side_index else 0.7))
        paper._alpha_scale(layer, t)
        img.alpha_composite(layer)
        head = str(side.get("title") or ("Before" if side_index == 0 else "After"))
        d.text((x0 + 44, top + 34), head.upper()[:28], font=paper.font("heavy", 54),
               fill=paper.RED if side_index else paper.INK)
        yy = top + 130
        for item in [it for it in (side.get("items") or [])[:composition.MAX_COMPARE_ITEMS]
                     if isinstance(it, dict)]:
            text = str(item.get("text") or "")
            if not text:
                continue
            d.rectangle([x0 + 46, yy + 10, x0 + 60, yy + 24], fill=paper.RED)
            yy = _body_block(d, text, x0 + 86, yy, width - 140, 36, 2, paper.INK) + 18
    mid_x, mid_y = int(_W() / 2), int((top + bottom) / 2)
    d.ellipse([mid_x - 52, mid_y - 52, mid_x + 52, mid_y + 52], fill=paper.RED)
    d.text((mid_x, mid_y), "VS", font=paper.font("heavy", 40), fill=paper.CARD, anchor="mm")


def layout_bars(img, d, sc, idx, total, progress) -> None:
    _kicker(d, sc.get("kicker") or "BY THE NUMBERS")
    bars = [b for b in (sc.get("bars") or [])[:composition.MAX_BARS]
            if isinstance(b, dict) and composition._finite(b.get("value")) is not None
            and float(b["value"]) >= 0]
    if not bars:
        return _fallback_block(d, sc, 220)
    title_y = 140
    if sc.get("title"):
        title_y = _title_block(d, sc["title"], MARGIN, 130, _W() - 2 * MARGIN, 64, 1) + 30
    top = max(title_y + 40, 260)
    row = min(130, int((_H() - top - 120) / len(bars)))
    label_w = 360
    bar_x0 = MARGIN + label_w + 30
    bar_x1 = _right() - 150
    peak = max(float(b["value"]) for b in bars) or 1.0
    unit = str(sc.get("unit") or "")
    for i, bar in enumerate(bars):
        value = float(bar["value"])
        y = top + i * row
        d.text((MARGIN, y + row * 0.30), str(bar.get("label") or "")[:28],
               font=paper.font("body", 34), fill=paper.INK)
        t = _fade(progress, 0.08 + i * 0.12, 0.22)
        width = int((bar_x1 - bar_x0) * (value / peak) * t)
        d.rectangle([bar_x0, y + 18, bar_x0 + max(width, 2), y + 18 + int(row * 0.40)],
                    fill=paper.RED if i == 0 else (*paper.INK, 210))
        shown = (f"{value * t:,.0f}" if value == int(value) else f"{value * t:,.1f}")
        d.text((bar_x0 + max(width, 2) + 20, y + 14), shown + unit,
               font=paper.font("heavy", 32), fill=paper.RED if i == 0 else paper.INK)


def layout_end(img, d, sc, idx, total, progress) -> None:
    _halftone_band(img, _H() - 320, 300)
    f, lines = paper.fit(str(sc.get("title") or "Follow for more").upper(), "heavy",
                         120, _W() - 2 * MARGIN, 2)
    top = int(_H() * 0.36)
    paper.block(d, (MARGIN, top), lines, f, paper.INK, 0.98)
    _rule(d, MARGIN, top + len(lines) * int(f.size * 0.98) + 30, 180)
    if sc.get("sub"):
        _body_block(d, sc["sub"], MARGIN, top + len(lines) * int(f.size * 0.98) + 70,
                    int(_W() * 0.52), 42, 2, paper.GREY)
    paper.caps(d, (_right() - 260, _H() - 110), "A STORY IN PAPER", 24, paper.GREY)


# ------------------------------------------------------------------ map plates
def _panel_points(sc: dict, x0: int, y0: int, x1: int, y1: int) -> list[tuple[float, float]]:
    """Screen points for this scene's places, inside the panel."""
    places = [pl for pl in (sc.get("places") or [])[:4]
              if isinstance(pl, dict) and pl.get("name")]
    pts = [paper.place_xy(pl) for pl in places]
    pts = [p for p in pts if p]
    if not pts:
        return []
    pad = 80
    pw, ph = (x1 - x0) - pad * 2, (y1 - y0) - pad * 2
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    lon_c = (min(lons) + max(lons)) / 2
    lat_c = (min(lats) + max(lats)) / 2
    span_lon = max(2.0, (max(lons) - min(lons)) * 1.6)
    span_lat = max(1.6, (max(lats) - min(lats)) * 1.6)
    k = min(pw / (span_lon * max(0.2, math.cos(math.radians(lat_c)))), ph / span_lat)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [(cx + (lon - lon_c) * k * math.cos(math.radians(lat_c)),
             cy - (lat - lat_c) * k) for lon, lat in pts]


def _map_panel(img, d, sc, x0: int, y0: int, x1: int, y1: int,
               idx: int, progress: float) -> None:
    """A real map wash inside a torn card, at home on a wide screen."""
    layer = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
    paper.torn_card(layer, (x0, y0, x1, y1), (249, 244, 230), seed=idx + 7, rot=-0.5)
    img.alpha_composite(layer)
    pad = 70
    pts = _panel_points(sc, x0, y0, x1, y1)
    if not pts:
        d.rectangle([x0 + 30, y0 + 30, x1 - 30, y1 - 30],
                    outline=(176, 158, 126, 140), width=2)
        paper.caps(d, (x0 + 60, y1 - 90), "NO PLACES ON THIS MAP", 22, paper.GREY)
        return
    lons = [paper.place_xy(pl)[0] for pl in (sc.get("places") or [])
            if isinstance(pl, dict) and paper.place_xy(pl)]
    lats = [paper.place_xy(pl)[1] for pl in (sc.get("places") or [])
            if isinstance(pl, dict) and paper.place_xy(pl)]
    if not lons:
        return
    lon_c, lat_c = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    span_lon = max(2.0, (max(lons) - min(lons)) * 1.6)
    span_lat = max(1.6, (max(lats) - min(lats)) * 1.6)
    pw, ph = (x1 - x0) - pad * 2, (y1 - y0) - pad * 2
    k = min(pw / (span_lon * max(0.2, math.cos(math.radians(lat_c)))), ph / span_lat)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def project(lon, lat):
        return (cx + (lon - lon_c) * k * math.cos(math.radians(lat_c)),
                cy - (lat - lat_c) * k)

    art = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
    ad = ImageDraw.Draw(art)
    paper._map_fill(ad, project, lon_c, lat_c, span_lon, span_lat,
                    sea=(190, 206, 224, 150), land=(226, 216, 190, 235),
                    coastline=(74, 92, 120, 235), width=3)
    hot = sc.get("highlight") or ["IND"]
    if isinstance(hot, str):
        hot = [hot]
    known = {c["i"] for c in paper.world()}
    hot = [str(h).upper() for h in hot if isinstance(h, str) and str(h).upper() in known]
    if hot:
        for country in paper.world():
            if country["i"] not in hot:
                continue
            for ring in country["p"]:
                poly = [project(x, y) for x, y in ring]
                ad.polygon(poly, fill=(*paper.RED, 70))
                if len(poly) > 1:
                    ad.line(poly, fill=(*paper.INK, 70), width=2)
    places = [pl for pl in (sc.get("places") or [])[:4]
              if isinstance(pl, dict) and pl.get("name") and paper.place_xy(pl)]
    for i, pl in enumerate(places):
        lon, lat = paper.place_xy(pl)
        x, y = project(lon, lat)
        paper.pin(ad, x, y, 1.0 if i == 0 else 0.8, paper.RED if i == 0 else paper.INK)
        name = str(pl.get("name"))[:20]
        f = paper.font("black", 28)
        tw = f.getlength(name)
        bx = min(max(x - tw / 2 - 14, x0 + 18), x1 - tw - 46)
        by = min(max(y + 24, y0 + 18), y1 - 60)
        ad.rectangle([bx, by, bx + tw + 28, by + 42], fill=paper.CARD,
                     outline=(190, 172, 140, 200), width=2)
        ad.text((bx + 14, by + 5), name, font=f, fill=paper.INK)
    mask = Image.new("L", (_W(), _H()), 0)
    ImageDraw.Draw(mask).rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], fill=255)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), mask))
    if progress < 1.0:
        paper._alpha_scale(art, _fade(progress, 0.04, 0.24))
    img.alpha_composite(art)
    d.rectangle([x0 + 10, y0 + 10, x1 - 10, y1 - 10], outline=(140, 126, 100, 120), width=2)


def _route_panel(img, d, sc, x0: int, y0: int, x1: int, y1: int,
                 idx: int, progress: float) -> None:
    """Title-card panel: the two named places with a drawn route between them."""
    layer = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
    paper.torn_card(layer, (x0, y0, x1, y1), paper.CARD, seed=idx + 9, rot=-0.8)
    img.alpha_composite(layer)
    places = [pl for pl in (sc.get("places") or [])[:2]
              if isinstance(pl, dict) and pl.get("name")]
    if not places:
        _halftone_band(img, int(_H() * 0.55), 220)
        paper.caps(d, (x0 + 50, y1 - 90), "A STORY IN PAPER", 24, paper.GREY)
        return
    mid_y = int((y0 + y1) / 2)
    names = [str(pl.get("name"))[:20] for pl in places]
    xs = [x0 + 150, x1 - 150] if len(places) == 2 else [x0 + 150]
    for i, name in enumerate(names[:2]):
        px = xs[i]
        paper.pin(ImageDraw.Draw(img, "RGBA"), px, mid_y, 1.1, paper.RED if i == 0 else paper.INK)
        _chip(d, px - 70, mid_y + 40, name, size=28)
    if len(names) >= 2:
        curve = paper._curve_pts((xs[0], mid_y), (xs[1], mid_y), bow=0.16)
        paper._track_line(ImageDraw.Draw(img, "RGBA"), curve,
                          min(1.0, max(0.0, (progress - 0.12) / 0.55)),
                          width=6, sleeper_gap=32)
        tile = Image.new("RGBA", (140, 100), (0, 0, 0, 0))
        paper.sketch.draw(ImageDraw.Draw(tile, "RGBA"), "loco", (2, 4, 138, 96),
                          1.0, random.Random(7), paper.INK, 5)
        img.alpha_composite(tile, (int((xs[0] + xs[1]) / 2 - 70), mid_y - 90))
    paper.caps(d, (x0 + 50, y1 - 90), "THE JOURNEY", 24, paper.GREY)


def _draw_panel(img, d, sc, x0: int, y0: int, x1: int, y1: int,
                idx: int, progress: float) -> None:
    layer = Image.new("RGBA", (_W(), _H()), (0, 0, 0, 0))
    paper.torn_card(layer, (x0, y0, x1, y1), (249, 244, 230), seed=idx + 3, rot=0.4)
    img.alpha_composite(layer)
    icons = [str(n) for n in (sc.get("icons") or [])[:2] if str(n) in paper.sketch.ICONS]
    if not icons:
        icons = paper.sketch.icons_for(str(sc.get("say") or ""))[:2] or ["book"]
    px, py = x0 + 70, y0 + 70
    pw, ph = (x1 - x0) - 140, (y1 - y0) - 140
    if len(icons) == 2:
        boxes = [(px, py, px + pw // 2 - 20, py + ph // 2),
                 (px + pw // 2 + 20, py + ph // 2, px + pw, py + ph)]
    else:
        boxes = [(px, py, px + pw, py + ph)]
    for i, icon in enumerate(icons):
        paper.sketch.draw(ImageDraw.Draw(img, "RGBA"), icon, boxes[i],
                          min(1.0, max(0.0, (progress - 0.05 - i * 0.08) / 0.55)),
                          random.Random(idx * 7 + i), paper.INK, 7)
    labels = [str(lb) for lb in (sc.get("labels") or [])[:2] if str(lb).strip()]
    for i, label in enumerate(labels):
        _chip(d, x0 + 50, y1 - 90 - i * 58, label, size=26)


# ------------------------------------------------------------------- fallback
def _fallback_block(d, sc: dict, top: int) -> None:
    """Safe text-only composition for a scene with no usable data."""
    _title_block(d, sc.get("title") or sc.get("caption") or "", MARGIN,
                 max(top, 200), _W() - 2 * MARGIN, 84, 3)


LAYOUT_FUNCS = {
    "title": layout_title,
    "part": layout_part,
    "cards": layout_cards,
    "timeline": layout_timeline,
    "stat": layout_stat,
    "quote": layout_quote,
    "map": layout_map,
    "journey": layout_journey,
    "draw": layout_draw,
    "year": layout_year,
    "compare": layout_compare,
    "bars": layout_bars,
    "end": layout_end,
}


def draw_scene(img, d, scene: dict, idx: int, total: int, progress: float = 1.0) -> str:
    """Draw one landscape scene. Returns the layout that was used."""
    show = scene.get("show") if isinstance(scene.get("show"), dict) else {}
    layout = layouts.choose(show)
    func = LAYOUT_FUNCS.get(layout)
    if func is None:
        layout, func = "stat", layout_stat
    try:
        func(img, d, show, idx, total, progress)
    except Exception as exc:  # noqa: BLE001 - a visual must never stop a build
        print(f"[landscape] layout {layout} failed ({type(exc).__name__}: {exc}); "
              "drawing the safe fallback")
        _fallback_block(d, show, 220)
    return layout
