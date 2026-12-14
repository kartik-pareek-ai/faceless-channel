"""Layout table for the vertical 1080x1920 Short.

A Short is read on a phone, one thumb away: one focal point, big type and a
clear bottom safe area for the caption band. The table says which composition
a scene template gets. An explicit layout from the director is honoured only
when it is a vertical-safe layout.
"""
from __future__ import annotations

from .. import render_spec
from ..visual import composition

# Vertical-safe layouts. compare and bars are landscape-only on purpose: a
# two-column comparison and a bar chart do not read at 9:16.
LAYOUTS = frozenset({
    "title", "part", "cards", "timeline", "stat", "quote",
    "map", "journey", "draw", "year", "end",
})

DEFAULT_LAYOUT = "part"

LAYOUT_BY_TEMPLATE = {
    "title": "title",
    "chapter": "part",
    "big": "part",
    "points": "cards",
    "timeline": "timeline",
    "fact": "stat",
    "stat": "stat",
    "quote": "quote",
    "map": "map",
    "pin": "map",
    "journey": "journey",
    "route": "journey",
    "draw": "draw",
    "year": "year",
    "end": "end",
}

MARGINS = composition.safe_margins(render_spec.SHORTS)


def choose(show: dict) -> str:
    """Layout for one Shorts scene."""
    return composition.layout_for(show, LAYOUT_BY_TEMPLATE, LAYOUTS, DEFAULT_LAYOUT)
