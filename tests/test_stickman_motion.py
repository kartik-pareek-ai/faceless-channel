"""Smoke tests for Stickman-Studio motion helpers (backdrops, choreo, camera, procedural)."""
from __future__ import annotations

from PIL import Image, ImageDraw

from autopost.stickman import backdrops, camera, choreography, procedural


def test_backdrops_render():
    img = Image.new("RGB", (128, 128), (243, 233, 210))
    draw = ImageDraw.Draw(img)
    backdrops.draw_ink_backdrop(draw, 128, 128, (22, 35, 63), (243, 233, 210), 1.0)
    assert img.getextrema() != ((243, 243), (233, 233), (210, 210))


def test_choreography_pose_and_camera():
    assert choreography.pose_at(0.0, mode="walk") in choreography.WALK_CYCLE
    dx, dy, sc = camera.pan_zoom(0.5, 1.0)
    assert isinstance(dx, float) and isinstance(sc, float)


def test_procedural_render():
    img = Image.new("RGB", (128, 128), (243, 233, 210))
    draw = ImageDraw.Draw(img)
    procedural.draw_swaying_tree(draw, 20, 100, (22, 35, 63), 0.5, 1.0)
    procedural.draw_ticking_watch(draw, 90, 30, (22, 35, 63), 0.5, 1.0)
    assert img.getextrema() != ((243, 243), (233, 233), (210, 210))
