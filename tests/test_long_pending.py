"""Pending long videos: bad input stops the upload, good files are kept."""
from __future__ import annotations

import json

import pytest
from conftest import make_ready_long

from autopost import long_video, youtube
from autopost.long_video import LongStateError, LongVideoError


def fake_upload(monkeypatch, result="VID1"):
    calls: list[str] = []

    def _upload(video, title, description, tags, privacy=None):
        calls.append(str(video))
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(youtube, "upload", _upload)
    return calls


def test_missing_mp4_blocks_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-m")
    folder = long_env / "ready" / "long" / "long-m"
    (folder / "long-m.mp4").unlink()
    calls = fake_upload(monkeypatch)
    with pytest.raises(LongVideoError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []
    assert (folder / "meta.json").is_file()


@pytest.mark.parametrize("field,value", [("title", "  "), ("slug", "   ")])
def test_bad_metadata_blocks_upload(long_env, monkeypatch, field, value):
    meta = make_ready_long(long_env, "long-n")
    meta[field] = value
    calls = fake_upload(monkeypatch)
    with pytest.raises(LongVideoError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []


def test_upload_failure_preserves_ready_files(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-p")
    fake_upload(monkeypatch, RuntimeError("upload broke"))
    with pytest.raises(RuntimeError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    folder = long_env / "ready" / "long" / "long-p"
    assert (folder / "long-p.mp4").is_file()
    assert (folder / "meta.json").is_file()


def test_state_persistence_failure_stops_before_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-q")
    calls = fake_upload(monkeypatch)

    def boom(path, state):
        raise LongStateError("disk full")

    monkeypatch.setattr(long_video, "_save_long_state", boom)
    with pytest.raises(LongStateError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []
    assert (long_env / "ready" / "long" / "long-q" / "long-q.mp4").is_file()


def test_successful_upload_cleans_ready_and_source(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-r")
    source = long_env / "videos" / "long-r"
    source.mkdir()
    fake_upload(monkeypatch)
    long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert not (long_env / "ready" / "long" / "long-r").exists()
    assert not source.exists()


def test_corrupt_state_stops_run_before_build(long_env, monkeypatch):
    state_file = long_env / "long_state.json"
    state_file.write_text("{broken", encoding="utf-8")
    make_ready_long(long_env, "long-s")
    calls = fake_upload(monkeypatch)
    built: list[int] = []
    monkeypatch.setattr(long_video, "build_weekly_long", lambda: built.append(1))
    with pytest.raises(LongStateError):
        long_video.maybe_long()
    assert calls == []
    assert built == []
    assert state_file.read_text(encoding="utf-8") == "{broken"


def test_pending_meta_is_uploaded_by_maybe_long(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-t")
    calls = fake_upload(monkeypatch)
    result = long_video.maybe_long()
    assert len(calls) == 1
    assert result["youtube_id"] == "VID1"
    assert not (long_env / "ready" / "long" / "long-t").exists()
    state = json.loads((long_env / "long_state.json").read_text(encoding="utf-8"))
    assert state["last"]["youtube_id"] == "VID1"
    assert meta["slug"] == "long-t"
