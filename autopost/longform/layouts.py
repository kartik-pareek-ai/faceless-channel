"""Layout table for the landscape 1920x1080 long video.

A long video is watched on a wide screen for minutes. The layout uses the
horizontal space: a text column and a visual column, a horizontal timeline,
side-by-side comparison, or a bar chart. It never squeezes the vertical Shorts
layout into 16:9.

This table is owned by the long-form system. The Shorts table is separate.
"""
from __future__ import annotations

from .. import render_spec
from ..visual import composition

LAYOUTS = frozenset({
    "title", "part", "cards", "timeline", "stat", "quote", "map",
    "journey", "draw", "year", "end", "compare", "bars",
})

DEFAULT_LAYOUT = "stat"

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
    "compare": "compare",
    "chart": "bars",
    "end": "end",
}

MARGINS = composition.safe_margins(render_spec.LONG_FORM)


def choose(show: dict) -> str:
    """Layout for one long-video scene."""
    return composition.layout_for(show, LAYOUT_BY_TEMPLATE, LAYOUTS, DEFAULT_LAYOUT)
