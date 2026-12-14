"""Upload intent and receipt: one upload at most, and no blind retry.

YouTube has no idempotency key, so a crash between "YouTube accepted the
video" and "state was saved" cannot be closed completely. These tests check
that the pipeline never guesses: it needs a receipt or a read-only lookup.
"""
from __future__ import annotations

import json
from datetime import datetime

import pytest
from conftest import make_ready_long

from autopost import long_video, youtube
from autopost.long_video import LongStateError, UploadUnknownError


def fake_upload(monkeypatch, result="VID1"):
    """Fake youtube.upload. ``result`` may be an exception to raise."""
    calls: list[dict] = []

    def _upload(video, title, description, tags, privacy=None):
        calls.append({"video": str(video), "title": title, "privacy": privacy})
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(youtube, "upload", _upload)
    return calls


def read_state(path):
    return json.loads(path.read_text(encoding="utf-8"))


def today() -> str:
    return datetime.now().date().isoformat()


def test_intent_is_written_before_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-a")
    state_file = long_env / "long_state.json"
    seen = {}

    def _upload(video, title, description, tags, privacy=None):
        seen["state"] = read_state(state_file)
        return "VID1"

    monkeypatch.setattr(youtube, "upload", _upload)
    long_video._upload_long_meta(meta, state_file)
    rec = seen["state"]["uploads"]["long-a"]
    assert rec["status"] == "pending"
    assert rec["youtube_id"] is None
    assert rec["slug"] == "long-a"


def test_successful_upload_writes_receipt_and_state(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-b")
    state_file = long_env / "long_state.json"
    calls = fake_upload(monkeypatch)
    result = long_video._upload_long_meta(meta, state_file)
    assert result["youtube_id"] == "VID1"
    assert len(calls) == 1
    assert calls[0]["privacy"] == "private"
    state = read_state(state_file)
    rec = state["uploads"]["long-b"]
    assert rec["status"] == "uploaded"
    assert rec["youtube_id"] == "VID1"
    assert today() in state["uploaded_days"]
    assert state["last"]["youtube_id"] == "VID1"


def test_existing_receipt_is_reconciled_without_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-c")
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-c": {
            "slug": "long-c", "title": meta["title"], "status": "uploaded",
            "youtube_id": "VID9", "day": today(),
            "ready_dir": str(meta["ready_dir"]),
        }},
    })
    calls = fake_upload(monkeypatch)
    result = long_video._upload_long_meta(meta, state_file)
    assert calls == []
    assert result["youtube_id"] == "VID9"
    assert result["reconciled"] is True
    state = read_state(state_file)
    assert today() in state["uploaded_days"]


def test_state_write_failure_after_upload_keeps_receipt(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-d")
    state_file = long_env / "long_state.json"
    fake_upload(monkeypatch, "VID7")
    real_save = long_video._save_long_state
    saves = {"n": 0}

    def flaky(path, state):
        saves["n"] += 1
        if saves["n"] >= 2:  # intent ok, receipt/state write fails
            raise LongStateError("disk full")
        return real_save(path, state)

    monkeypatch.setattr(long_video, "_save_long_state", flaky)
    with pytest.raises(LongStateError):
        long_video._upload_long_meta(meta, state_file)
    folder = long_env / "ready" / "long" / "long-d"
    assert (folder / "upload_receipt.json").is_file()
    assert (folder / "long-d.mp4").is_file()

    # Next run: reconcile the receipt, never upload again.
    monkeypatch.setattr(long_video, "_save_long_state", real_save)
    calls = fake_upload(monkeypatch)
    result = long_video.maybe_long()
    assert calls == []
    assert result["youtube_id"] == "VID7"
    assert read_state(state_file)["uploads"]["long-d"]["status"] == "uploaded"
    assert not folder.exists()


def test_unknown_intent_blocks_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-e")
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-e": {
            "slug": "long-e", "title": meta["title"], "status": "unknown",
            "ready_dir": str(meta["ready_dir"]),
        }},
    })
    calls = fake_upload(monkeypatch)
    with pytest.raises(UploadUnknownError):
        long_video._upload_long_meta(meta, state_file)
    assert calls == []
    assert (long_env / "ready" / "long" / "long-e" / "long-e.mp4").is_file()


def test_repeated_runs_do_not_bypass_unknown_intent(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-f")
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-f": {
            "slug": "long-f", "title": meta["title"], "status": "pending",
            "ready_dir": str(meta["ready_dir"]),
        }},
    })
    monkeypatch.setattr(long_video, "_lookup_recent_upload", lambda title: None)
    calls = fake_upload(monkeypatch)
    for _ in range(3):
        assert long_video.maybe_long() is None
    assert calls == []
    assert read_state(state_file)["uploads"]["long-f"]["status"] == "unknown"


def test_receipt_file_resolves_a_pending_intent(long_env, monkeypatch):
    """A receipt next to the video proves the upload even with no state receipt."""
    meta = make_ready_long(long_env, "long-g")
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-g": {
            "slug": "long-g", "title": meta["title"], "status": "pending",
            "ready_dir": str(meta["ready_dir"]),
        }},
    })
    (long_env / "ready" / "long" / "long-g" / "upload_receipt.json").write_text(
        json.dumps({"slug": "long-g", "youtube_id": "VID4", "title": meta["title"]}),
        encoding="utf-8")
    calls = fake_upload(monkeypatch)
    result = long_video.maybe_long()
    assert calls == []
    assert result["youtube_id"] == "VID4"
    assert read_state(state_file)["last"]["youtube_id"] == "VID4"


def test_failed_upload_marks_unknown_and_keeps_files(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-h")
    state_file = long_env / "long_state.json"
    fake_upload(monkeypatch, RuntimeError("network down"))
    with pytest.raises(RuntimeError):
        long_video._upload_long_meta(meta, state_file)
    rec = read_state(state_file)["uploads"]["long-h"]
    assert rec["status"] == "unknown"
    assert "network down" in rec["error"]
    folder = long_env / "ready" / "long" / "long-h"
    assert (folder / "long-h.mp4").is_file()

    calls = fake_upload(monkeypatch)
    with pytest.raises(UploadUnknownError):
        long_video._upload_long_meta(meta, state_file)
    assert calls == []
