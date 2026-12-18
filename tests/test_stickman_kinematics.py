"""Smoke tests for the vendored Stickman-Studio kinematics adapter."""
from __future__ import annotations

from PIL import Image, ImageDraw

from autopost.stickman import ink_adapter, kinematics


def test_kinematics_imports_and_renders_a_frame():
    renderer = kinematics.StickmanRenderer()
    assert renderer is not None
    img = Image.new("RGB", (256, 256), (243, 233, 210))
    draw = ImageDraw.Draw(img)
    renderer.draw_stickman(draw, cx=128, cy=180, pose="STAND", scale=1.0, time_sec=0.0)
    # Should have drawn something (non-blank).
    assert img.getextrema() != ((243, 243), (233, 233), (210, 210))


def test_ink_adapter_draws():
    img = Image.new("RGB", (256, 256), (243, 233, 210))
    draw = ImageDraw.Draw(img)
    ink_adapter.draw_ink_stickman(draw, cx=128, cy=180, pose="WALK_RIGHT", scale=0.8, time_sec=0.3)
    assert img.getextrema() != ((243, 243), (233, 233), (210, 210))
