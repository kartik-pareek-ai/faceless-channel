"""Stickman-Studio inspired camera moves (MIT, Atharv Hatwar).

Compact ink-friendly camera helpers: slow pan and gentle zoom that keep a
frame feeling alive without touching the render engine.
"""
from __future__ import annotations

import math


def pan_zoom(t: float, duration: float, pan_amp: float = 10.0, zoom_amp: float = 0.03):
    """Return (dx, dy, scale) for a subtle camera move across a scene."""
    if duration <= 0:
        return 0.0, 0.0, 1.0
    u = max(0.0, min(1.0, t / duration))
    e = u * u * (3 - 2 * u)
    dx = math.sin(e * math.pi) * pan_amp
    dy = math.cos(e * math.pi * 0.7) * (pan_amp * 0.3)
    scale = 1.0 + math.sin(e * math.pi) * zoom_amp
    return dx, dy, scale
