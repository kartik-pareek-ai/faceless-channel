"""Ink/paper-friendly adapter over the vendored Stickman-Studio kinematics.

The faceless channel keeps its aged-paper, ink-on-cream look. This adapter
renders Stickman-Studio characters using a whiteboard-style style pack whose
foreground is dark ink, then overrides the stroke colour with the channel's
ink colour so the character blends into the existing paper aesthetic.
"""
from __future__ import annotations

from typing import Any

from PIL import ImageDraw

from .kinematics import StickmanRenderer

# Stickman-Studio style pack closest to ink on paper: dark foreground on light bg.
INK_STYLE = "s1_rsa_whiteboard"


def make_renderer(ink_color: str = "#16233F") -> StickmanRenderer:
    """Return a renderer whose default stroke colour is the channel ink."""
    r = StickmanRenderer(style=INK_STYLE)
    # Force the foreground to the channel ink so it blends with paper.py's INK.
    try:
        r.params = dict(r.params)
        r.params["fg"] = ink_color
        r.params["accent"] = "#B8322A"
    except Exception:  # pragma: no cover - defensive
        pass
    return r


def draw_ink_stickman(
    draw: ImageDraw.ImageDraw,
    renderer: StickmanRenderer | None = None,
    cx: int = 0,
    cy: int = 0,
    pose: str = "STAND",
    scale: float = 1.0,
    facing: str = "right",
    ink_color: str = "#16233F",
    time_sec: float = 0.0,
    speaking: bool = False,
    **kwargs: Any,
) -> None:
    """Draw one ink-styled stickman frame using Stickman-Studio kinematics."""
    r = renderer or make_renderer(ink_color)
    r.draw_stickman(
        draw,
        cx=cx,
        cy=cy,
        pose=pose,
        scale=scale,
        facing=facing,
        color_override=ink_color,
        time_sec=time_sec,
        speaking=speaking,
        **kwargs,
    )
