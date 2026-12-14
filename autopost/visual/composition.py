"""Format-aware visual composition rules.

A scene carries its narration plus a ``show`` dict. This module turns the
optional visual metadata in ``show`` into safe values, and each format maps a
scene template to its own layout. It draws nothing, so it stays cheap to import
and easy to test.

Vocabulary shared by both formats:
    title, part, cards, timeline, stat, quote, map, journey, draw, year, end
Long-form adds: compare, bars.

Anything unknown falls back to the format default. A bad visual hint must
never stop a build.
"""
from __future__ import annotations

# Motion intents a scene may ask for. "auto" means the renderer decides.
MOTION_KINDS = ("auto", "pan", "zoom", "still")
EMPHASIS_KINDS = ("auto", "number", "title", "quote", "map", "diagram")
TRANSITIONS = ("fade", "dissolve", "wipeleft", "wiperight", "slideleft", "circleopen")
DEFAULT_TRANSITION = "fade"
DEFAULT_TRANSITION_SECONDS = 0.42
MIN_TRANSITION_SECONDS = 0.20
MAX_TRANSITION_SECONDS = 0.60

# Bounds for a zoom/pan camera. Small on purpose: paper pages should not swim.
MAX_ZOOM = 1.10
MAX_PAN = 0.06          # share of the frame width the camera may drift

MAX_BARS = 5
MAX_COMPARE_ITEMS = 4


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _finite(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def clean_visual(show: dict) -> dict:
    """Keep only valid optional visual keys from a scene, never raise."""
    out: dict = {}
    if not isinstance(show, dict):
        return out

    layout = show.get("layout")
    if isinstance(layout, str) and layout.strip():
        out["layout"] = layout.strip().lower().replace(" ", "_")[:24]

    focus = show.get("focus")
    if isinstance(focus, (list, tuple)) and len(focus) == 2:
        fx, fy = _finite(focus[0]), _finite(focus[1])
        if fx is not None and fy is not None:
            out["focus"] = [round(_clamp(fx), 3), round(_clamp(fy), 3)]

    emphasis = str(show.get("emphasis") or "").strip().lower()
    if emphasis in EMPHASIS_KINDS and emphasis != "auto":
        out["emphasis"] = emphasis

    motion = str(show.get("motion") or "").strip().lower()
    if motion in MOTION_KINDS and motion != "auto":
        out["motion"] = motion

    transition = show.get("transition")
    if isinstance(transition, str):
        transition = {"name": transition}
    if isinstance(transition, dict):
        name = str(transition.get("name") or "").strip().lower()
        if name in TRANSITIONS:
            out["transition"] = {"name": name}
            seconds = _finite(transition.get("seconds"))
            if seconds is not None:
                out["transition"]["seconds"] = round(
                    _clamp(seconds, MIN_TRANSITION_SECONDS, MAX_TRANSITION_SECONDS), 2)
    return out


def focus_of(show: dict) -> tuple[float, float]:
    """Camera focal point in 0..1 frame coordinates. Default is the centre."""
    focus = (show or {}).get("focus")
    if not isinstance(focus, (list, tuple)) or len(focus) != 2:
        return 0.5, 0.5
    fx, fy = _finite(focus[0]), _finite(focus[1])
    if fx is None or fy is None:
        return 0.5, 0.5
    # Keep the camera inside the page: a focus at the edge would show paper.
    return (_clamp(fx, MAX_PAN, 1.0 - MAX_PAN),
            _clamp(fy, MAX_PAN, 1.0 - MAX_PAN))


def motion_of(show: dict) -> str:
    motion = str((show or {}).get("motion") or "").strip().lower()
    return motion if motion in MOTION_KINDS else "auto"


def transition_of(show: dict) -> tuple[str, float]:
    """Transition into this scene, as (name, seconds)."""
    raw = (show or {}).get("transition")
    if not isinstance(raw, dict):
        return DEFAULT_TRANSITION, DEFAULT_TRANSITION_SECONDS
    name = str(raw.get("name") or "").strip().lower()
    if name not in TRANSITIONS:
        return DEFAULT_TRANSITION, DEFAULT_TRANSITION_SECONDS
    seconds = _finite(raw.get("seconds"))
    if seconds is None:
        seconds = DEFAULT_TRANSITION_SECONDS
    return name, round(_clamp(seconds, MIN_TRANSITION_SECONDS, MAX_TRANSITION_SECONDS), 2)


def layout_for(show: dict, by_template: dict, supported, default: str) -> str:
    """Layout for one scene. An explicit layout is used only if supported."""
    want = str((show or {}).get("layout") or "").strip().lower().replace(" ", "_")
    if want and want in supported:
        return want
    template = str((show or {}).get("t") or "").strip().lower()
    layout = by_template.get(template)
    if layout in supported:
        return layout
    return default


def safe_margins(spec) -> dict:
    """Text-safe margins for one output spec."""
    if getattr(spec, "orientation", "") == "landscape":
        return {"left": 120, "right": 120, "top": 96, "bottom": 80}
    return {"left": 86, "right": 86, "top": 140, "bottom": 470}
