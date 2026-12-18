"""Stickman-Studio inspired ink backdrop + camera helpers (MIT, Atharv Hatwar).

Focused, self-contained subset of Stickman-Studio's procedural backdrop and
camera ideas, adapted to the ink/paper look. Only the parts that make a frame
feel alive are kept: a sky/ground backdrop, a swaying tree, and a slow camera
pan. No desktop-app or heavy engine dependencies.
"""
from __future__ import annotations

import math
from typing import Tuple


def sway(t: float, amp: float = 6.0, freq: float = 1.6) -> float:
    return math.sin(t * freq) * amp


def draw_ink_backdrop(draw, w: int, h: int, ink, paper, t: float = 0.0) -> None:
    """Draw a light ink sky wash + ground line + one swaying tree."""
    # sky wash
    for i in range(0, h // 3, 6):
        a = max(0, 40 - i // 4)
        draw.line([(0, i), (w, i)], fill=(*ink[:3], a) if len(ink) == 4 else ink, width=1)
    # ground
    gy = int(h * 0.86)
    draw.line([(0, gy), (w, gy)], fill=ink, width=3)
    # tree trunk
    tx = int(w * 0.12)
    draw.line([(tx, gy), (tx, gy - 90)], fill=ink, width=4)
    # swaying canopy
    sx = sway(t, amp=8.0, freq=1.2)
    for ang in (-40, -10, 20, 50):
        x2 = tx + int(math.cos(math.radians(ang)) * 46 + sx)
        y2 = gy - 90 + int(math.sin(math.radians(ang)) * 46)
        draw.line([(tx, gy - 90), (x2, y2)], fill=ink, width=2)


def camera_pan(t: float, duration: float, amp: float = 12.0) -> Tuple[float, float]:
    """Slow horizontal pan that eases in and out across a scene."""
    if duration <= 0:
        return 0.0, 0.0
    u = max(0.0, min(1.0, t / duration))
    # ease in-out
    e = u * u * (3 - 2 * u)
    dx = math.sin(e * math.pi) * amp
    return dx, 0.0
