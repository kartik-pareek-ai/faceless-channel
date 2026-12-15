"""One quality profile per format. Shorts rules never apply to long-form.

Values reuse the existing sources of truth: canvas and duration windows
from ``render_spec``, chapter counts from ``longform.pacing``, layout and
transition vocabularies from ``visual.composition`` and the two layout
tables. No new scene-count rule is invented for Shorts.
"""
from __future__ import annotations

from dataclasses import dataclass

from .. import config, render_spec
from ..longform import layouts as long_layouts
from ..longform import pacing as long_pacing
from ..shorts import layouts as short_layouts

TRUE = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class QualityProfile:
    name: str                 # shorts | longform
    spec: object              # render_spec.RenderSpec
    layouts: frozenset
    default_layout: str
    chapters: int = 0         # long-form only; 0 = not fixed
    min_scenes_per_chapter: int = 0
    max_scenes_per_chapter: int = 0

    def timing(self) -> dict:
        return {"min_seconds": self.spec.min_seconds,
                "max_seconds": self.spec.max_seconds,
                "fps": self.spec.fps,
                "width": self.spec.width, "height": self.spec.height,
                "orientation": self.spec.orientation}


SHORTS_PROFILE = QualityProfile(
    "shorts", render_spec.SHORTS, short_layouts.LAYOUTS, short_layouts.DEFAULT_LAYOUT)
LONG_PROFILE = QualityProfile(
    "longform", render_spec.LONG_FORM, long_layouts.LAYOUTS,
    long_layouts.DEFAULT_LAYOUT, chapters=long_pacing.CHAPTERS,
    min_scenes_per_chapter=long_pacing.MIN_SCENES_PER_CHAPTER,
    max_scenes_per_chapter=long_pacing.MAX_SCENES_PER_CHAPTER)


def for_format(fmt: str) -> QualityProfile:
    name = str(fmt or "").strip().lower()
    if name in {"shorts", "short", "vertical"}:
        return SHORTS_PROFILE
    if name in {"longform", "long-form", "long", "landscape"}:
        return LONG_PROFILE
    raise ValueError(f"unknown quality profile {fmt!r} (want shorts or longform)")


def from_render_spec(spec) -> QualityProfile:
    """Map an existing RenderSpec to its profile; a mismatch is an error."""
    if getattr(spec, "name", "") == render_spec.SHORTS.name and \
            (spec.width, spec.height) == (render_spec.SHORTS.width, render_spec.SHORTS.height):
        return SHORTS_PROFILE
    if getattr(spec, "name", "") == render_spec.LONG_FORM.name and \
            (spec.width, spec.height) == (render_spec.LONG_FORM.width, render_spec.LONG_FORM.height):
        return LONG_PROFILE
    raise ValueError(f"no quality profile for render spec {getattr(spec, 'name', spec)!r}")


def gate_enabled(env=None) -> bool:
    """Publishing gate. Fail-closed: unset means ON; off must be explicit.

    ``0/false/no/off`` turns it off only when written on purpose. Any other
    value raises, so a typo can never silently disable the gate.
    """
    if env is None:
        raw = str(config.get("QUALITY_GATE") or "").strip().lower()
    else:
        raw = str(env.get("QUALITY_GATE", "") or "").strip().lower()
    if raw == "":
        return True
    if raw in TRUE:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    from .gate import QualityGateError
    raise QualityGateError(
        f"QUALITY_GATE={raw!r} is invalid; use 1 (on) or 0 (explicit off)")
