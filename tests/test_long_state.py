"""long_state.json must be written atomically and never silently reset."""
from __future__ import annotations

import json

import pytest

from autopost import long_video
from autopost.long_video import LongStateError


def test_missing_state_file_gives_empty_state(tmp_path):
    state = long_video._load_long_state(tmp_path / "long_state.json")
    assert state["uploaded_days"] == []
    assert state["uploads"] == {}


def test_valid_state_loads(tmp_path):
    path = tmp_path / "long_state.json"
    path.write_text(json.dumps({
        "uploaded_days": ["2026-12-14"],
        "last": {"day": "2026-12-14", "youtube_id": "V1", "title": "t"},
        "uploads": {},
    }), encoding="utf-8")
    state = long_video._load_long_state(path)
    assert state["uploaded_days"] == ["2026-12-14"]
    assert state["last"]["youtube_id"] == "V1"


@pytest.mark.parametrize("text", [
    "",
    "not json",
    "[]",
    '{"uploaded_days": "x"}',
    '{"uploads": {"a": {}}}',
    '{"uploaded_days": ["14-12-2026"]}',
    '{"uploads": {"a": {"status": "uploaded"}}}',
])
def test_corrupt_state_raises_and_keeps_file(tmp_path, text):
    path = tmp_path / "long_state.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(LongStateError):
        long_video._load_long_state(path)
    assert path.read_text(encoding="utf-8") == text


def test_corrupt_state_error_points_at_backup(tmp_path):
    path = tmp_path / "long_state.json"
    path.write_text("{broken", encoding="utf-8")
    backup = tmp_path / "long_state.json.bak"
    backup.write_text(json.dumps({"uploaded_days": []}), encoding="utf-8")
    with pytest.raises(LongStateError) as err:
        long_video._load_long_state(path)
    assert "long_state.json.bak" in str(err.value)


def test_atomic_write_leaves_no_temp_file(tmp_path):
    path = tmp_path / "long_state.json"
    long_video._save_long_state(path, {"uploaded_days": ["2026-12-14"], "uploads": {}})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["uploaded_days"] == ["2026-12-14"]
    assert list(tmp_path.glob("*.tmp")) == []


def test_second_write_keeps_a_backup(tmp_path):
    path = tmp_path / "long_state.json"
    long_video._save_long_state(path, {"uploaded_days": ["2026-12-13"], "uploads": {}})
    long_video._save_long_state(path, {"uploaded_days": ["2026-12-14"], "uploads": {}})
    backup = json.loads((tmp_path / "long_state.json.bak").read_text(encoding="utf-8"))
    assert backup["uploaded_days"] == ["2026-12-13"]
    assert json.loads(path.read_text(encoding="utf-8"))["uploaded_days"] == ["2026-12-14"]


def test_write_failure_preserves_original_and_removes_temp(tmp_path, monkeypatch):
    path = tmp_path / "long_state.json"
    long_video._save_long_state(path, {"uploaded_days": ["2026-12-13"], "uploads": {}})

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(long_video.os, "replace", boom)
    with pytest.raises(LongStateError):
        long_video._save_long_state(path, {"uploaded_days": ["2026-12-14"], "uploads": {}})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["uploaded_days"] == ["2026-12-13"]
    assert list(tmp_path.glob("*.tmp")) == []


def test_write_to_a_directory_fails_loudly(tmp_path):
    with pytest.raises(LongStateError):
        long_video._save_long_state(tmp_path, {"uploaded_days": [], "uploads": {}})
