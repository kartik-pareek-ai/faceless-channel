"""Smoke test: inkreel motion layer file exists and exposes the layer."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_motionlayer_ts_present():
    p = ROOT / "inkreel-kit" / "src" / "motionlayer.ts"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "export function createMotionLayer" in text
    assert "export interface MotionLayer" in text
    # core living-motion pieces
    for token in ("wobble", "tree", "watch", "stickman", "walk", "chair", "book", "lamp", "plant", "cloud", "pose", "door", "desk", "window", "clock", "shelf", "stylepack", "dolly"):
        assert token.lower() in text.lower()


def test_main_wires_motionlayer():
    p = ROOT / "inkreel-kit" / "src" / "main.ts"
    text = p.read_text(encoding="utf-8")
    assert "motionlayer" in text.lower()
    assert "motionLayer.update" in text
