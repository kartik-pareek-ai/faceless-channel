"""Long-video upload state must not fail silently."""
from __future__ import annotations

import json

import pytest

from autopost import long_video


def test_long_state_write_and_read_back(tmp_path):
    target = tmp_path / "long_state.json"
    long_video._save_long_state(target, {"uploaded_days": ["2026-12-14"]})
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["uploaded_days"] == ["2026-12-14"]
    assert saved["uploads"] == {}


def test_long_state_write_failure_is_visible(tmp_path):
    # A directory path cannot be written as a file, so the write fails.
    with pytest.raises(RuntimeError):
        long_video._save_long_state(tmp_path, {"uploaded_days": []})
