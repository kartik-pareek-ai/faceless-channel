"""Stickman-Studio inspired procedural ink objects (MIT, Atharv Hatwar).

Compact ink-friendly procedural objects: a swaying tree and a ticking watch.
Kept small and self-contained (no desktop app deps).
"""
from __future__ import annotations

import math


def draw_swaying_tree(draw, x: int, y: int, ink, t: float, scale: float = 1.0) -> None:
    s = scale
    draw.line([(x, y), (x, y - int(60 * s))], fill=ink, width=max(2, int(3 * s)))
    sway = math.sin(t * 1.3) * 6
    for ang in (-50, -20, 10, 40):
        x2 = x + int(math.cos(math.radians(ang)) * 30 * s + sway)
        y2 = y - 60 * s + int(math.sin(math.radians(ang)) * 30 * s)
        draw.line([(x, y - int(60 * s)), (x2, y2)], fill=ink, width=max(1, int(2 * s)))


def draw_ticking_watch(draw, cx: int, cy: int, ink, t: float, scale: float = 1.0) -> None:
    r = int(18 * scale)
    draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=ink, width=2)
    # hour hand (slow)
    ha = (t * 0.5) % (math.pi * 2)
    draw.line([(cx, cy), (cx + int(math.cos(ha) * r * 0.5), cy + int(math.sin(ha) * r * 0.5))],
             fill=ink, width=2)
    # minute hand (faster)
    ma = (t * 2.0) % (math.pi * 2)
    draw.line([(cx, cy), (cx + int(math.cos(ma) * r * 0.85), cy + int(math.sin(ma) * r * 0.85))],
             fill=ink, width=1)
