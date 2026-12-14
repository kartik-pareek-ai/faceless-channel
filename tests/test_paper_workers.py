"""Worker setting precedence for the active paper renderer."""
from __future__ import annotations

from autopost import paper


def test_paper_workers_wins(monkeypatch):
    monkeypatch.setenv("PAPER_WORKERS", "2")
    monkeypatch.setenv("RENDER_WORKERS", "4")
    assert paper.frame_workers() == 2


def test_render_workers_is_the_fallback(monkeypatch):
    monkeypatch.delenv("PAPER_WORKERS", raising=False)
    monkeypatch.setenv("RENDER_WORKERS", "3")
    assert paper.frame_workers() == 3


def test_invalid_value_falls_back_to_cpu_default(monkeypatch):
    monkeypatch.setenv("PAPER_WORKERS", "many")
    monkeypatch.delenv("RENDER_WORKERS", raising=False)
    assert paper.frame_workers() == 0
