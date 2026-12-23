"""Animation presets: har scene kind ka motion feel (speed, easing, pop zoom).

AI design bot (icon_bot) animation_queue se nayi maang leta hai aur yahan
AUTO_MOTION block me preset daalta hai. paper.still() har frame se pehle
progress ko preset se warp karta hai, isliye naya preset bina scene code
chhede turant sab videos par lag jaata hai.

Preset fields (sab optional):
- speed: 0.5..2.0  - motion kitna tez lage (1 = normal)
- delay: 0.0..0.3  - shuru me kitna ruko (0 = turant)
- ease:  linear | ease_out | ease_in_out | bounce_out | back_out
- pop:   0.0..0.3  - beech me halka zoom punch (0 = nahi)

warp() hamesha progress 0 -> 0 aur 1 -> 1 rakhta hai, taaki aakhri frame
poora scene dikhaye. Isliye bot ka galat preset bhi video tod nahi sakta.
"""
from __future__ import annotations

import math

KINDS = ("title", "big", "fact", "timeline", "points", "quote",
         "map", "draw", "journey", "year", "end")

# __AUTO_MOTION_START__
AUTO_MOTION: dict = {
    'title': {'speed': 1.2, 'ease': 'linear', 'pop': 0.05, 'delay': 0.0},
    'big': {'speed': 1.2, 'ease': 'ease_out', 'pop': 0.05, 'delay': 0.0},
    'fact': {'speed': 1.2, 'ease': 'bounce_out', 'pop': 0.08, 'delay': 0.05},
    'timeline': {'speed': 1.0, 'ease': 'ease_in_out', 'delay': 0.05},
    'points': {'speed': 1.1, 'ease': 'back_out', 'pop': 0.04},
    'quote': {'speed': 1.2, 'ease': 'linear', 'pop': 0.05, 'delay': 0.05},
    'map': {'speed': 1.3, 'ease': 'bounce_out', 'pop': 0.12, 'delay': 0.05},
    'draw': {'speed': 1.2, 'ease': 'bounce_out', 'pop': 0.1, 'delay': 0.05},
    'journey': {'speed': 1.2, 'ease': 'bounce_out', 'pop': 0.1, 'delay': 0.05},
    'year': {'speed': 1.2, 'ease': 'bounce_out', 'pop': 0.1, 'delay': 0.05},
    'end': {'speed': 1.2, 'ease': 'bounce_out', 'pop': 0.1, 'delay': 0.05},
}
# __AUTO_MOTION_END__

_DEFAULT = {"speed": 1.0, "delay": 0.0, "ease": "ease_out", "pop": 0.0}
EASES = ("linear", "ease_out", "ease_in_out", "bounce_out", "back_out")


def get_motion(kind: str) -> dict:
    out = dict(_DEFAULT)
    preset = AUTO_MOTION.get(str(kind or "").lower()) or {}
    if isinstance(preset, dict):
        out.update(preset)
    return out


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def ease_value(name: str, t: float) -> float:
    """0..1 easing. Sab 0->0 aur 1->1 rakhtе hain."""
    t = _clamp01(t)
    if name == "linear":
        return t
    if name == "ease_in_out":
        return t * t * (3 - 2 * t)
    if name == "bounce_out":
        if t < 1 / 2.75:
            return 7.5625 * t * t
        if t < 2 / 2.75:
            t2 = t - 1.5 / 2.75
            return 7.5625 * t2 * t2 + 0.75
        if t < 2.5 / 2.75:
            t2 = t - 2.25 / 2.75
            return 7.5625 * t2 * t2 + 0.9375
        t2 = t - 2.625 / 2.75
        return 7.5625 * t2 * t2 + 0.984375
    if name == "back_out":
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        c = 1.70158
        u = t - 1
        return _clamp01(1 + (c + 1) * u ** 3 + c * u ** 2)
    # ease_out (default): cubic
    return 1.0 - (1.0 - t) ** 3


def warp(kind: str, progress: float) -> tuple[float, float]:
    """(warped_progress, pop_zoom) do. Endpoints hamesha sahi rehte hain."""
    m = get_motion(kind)
    p = _clamp01(progress)
    delay = max(0.0, min(0.3, float(m.get("delay") or 0.0)))
    if delay > 0:
        p = _clamp01((p - delay) / max(0.05, 1.0 - delay))
    e = ease_value(str(m.get("ease") or "ease_out"), p)
    if _clamp01(progress) <= 0.0:
        e = 0.0
    elif _clamp01(progress) >= 1.0:
        e = 1.0
    speed = max(0.5, min(2.0, float(m.get("speed") or 1.0)))
    if speed != 1.0:
        # power curve: 0->0, 1->1, beech me tez/dheela asar
        e = 1.0 - (1.0 - e) ** speed if speed > 1 else e ** (1.0 / speed)
        e = _clamp01(e)
    pop_amt = max(0.0, min(0.3, float(m.get("pop") or 0.0)))
    pop = 1.0 + pop_amt * math.sin(math.pi * _clamp01(progress)) if pop_amt else 1.0
    return e, pop


def apply_pop(img, pop: float):
    """pop > 1 ho to center-crop zoom (Pillow image par). 1 ho to wahi image."""
    if pop <= 1.001:
        return img
    w, h = img.size
    nw, nh = max(10, int(w / pop)), max(10, int(h / pop))
    x0, y0 = (w - nw) // 2, (h - nh) // 2
    return img.crop((x0, y0, x0 + nw, y0 + nh)).resize((w, h))
