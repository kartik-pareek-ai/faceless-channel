"""Upload intent and receipt: one upload at most, and no blind retry.

YouTube has no idempotency key, so a crash between "YouTube accepted the
video" and "state was saved" cannot be closed completely. These tests check
that the pipeline never guesses: it needs a receipt or a read-only lookup.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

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
    assert meta["target_date"] in state["uploaded_days"]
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
    monkeypatch.setattr(long_video, "_lookup_recent_upload",
                        lambda title, day="": None)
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


def _pending_with_receipt(root, slug, video_id):
    """A pending intent whose ready folder already holds a valid receipt."""
    meta = make_ready_long(root, slug)
    folder = root / "ready" / "long" / slug
    (folder / "upload_receipt.json").write_text(json.dumps({
        "slug": slug, "youtube_id": video_id, "title": meta["title"],
    }), encoding="utf-8")
    state_file = root / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {slug: {"slug": slug, "title": meta["title"],
                           "status": "pending", "ready_dir": str(folder)}},
    })
    return meta, folder, state_file


def test_reconcile_save_failure_keeps_receipt_and_mp4(long_env, monkeypatch):
    """State first, cleanup second: a failed save must keep every file."""
    meta, folder, state_file = _pending_with_receipt(long_env, "long-i", "VID3")
    calls = fake_upload(monkeypatch)

    def boom(path, state):
        raise LongStateError("disk full")

    monkeypatch.setattr(long_video, "_save_long_state", boom)
    state = long_video._load_long_state(state_file)
    with pytest.raises(LongStateError):
        long_video._reconcile_intents(state, state_file)
    assert calls == []
    assert (folder / "upload_receipt.json").is_file()
    assert (folder / "long-i.mp4").is_file()
    # The persisted state still says pending, so nothing was lost.
    assert read_state(state_file)["uploads"]["long-i"]["status"] == "pending"

    # A full run stops with the same error and still uploads nothing.
    with pytest.raises(LongStateError):
        long_video.maybe_long()
    assert calls == []


def test_reconcile_saves_state_before_cleanup(long_env, monkeypatch):
    """Cleanup happens only after the reconciled state is on disk."""
    meta, folder, state_file = _pending_with_receipt(long_env, "long-j", "VID4")
    calls = fake_upload(monkeypatch)
    real_save = long_video._save_long_state
    seen = {}

    def watched(path, state):
        seen["folder_at_save"] = folder.is_dir()
        return real_save(path, state)

    monkeypatch.setattr(long_video, "_save_long_state", watched)
    blocked, resolved = long_video._reconcile_intents(
        long_video._load_long_state(state_file), state_file)
    assert calls == []
    assert blocked == set()
    assert resolved[-1]["youtube_id"] == "VID4"
    assert seen["folder_at_save"] is True
    assert not folder.exists()
    saved = read_state(state_file)
    assert saved["uploads"]["long-j"]["status"] == "uploaded"
    assert saved["uploads"]["long-j"]["youtube_id"] == "VID4"
    assert today() in saved["uploaded_days"]
    assert saved["last"]["youtube_id"] == "VID4"


def test_lookup_title_match_alone_is_not_proof(long_env, monkeypatch):
    """A same-title video is a hint, not proof: keep files, do not upload."""
    meta = make_ready_long(long_env, "long-k")
    folder = Path(meta["ready_dir"])
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-k": {"slug": "long-k", "title": meta["title"],
                               "status": "pending", "day": today(),
                               "ready_dir": str(folder)}},
    })
    calls = fake_upload(monkeypatch)
    monkeypatch.setattr(long_video, "_lookup_recent_upload",
                        lambda title, day="": "VIDOLD")
    blocked, resolved = long_video._reconcile_intents(
        long_video._load_long_state(state_file), state_file)
    assert calls == []
    assert blocked == {"long-k"}
    assert resolved == []
    assert folder.is_dir()
    assert (folder / "long-k.mp4").is_file()
    assert not (folder / "upload_receipt.json").exists()
    saved = read_state(state_file)["uploads"]["long-k"]
    assert saved["status"] == "unknown"
    assert saved["title_match"] == "VIDOLD"


def test_receipt_reconciles_when_state_lost_the_record(long_env, monkeypatch):
    """Orphan ready folder with a receipt: reconcile it, never upload again."""
    meta = make_ready_long(long_env, "long-r")
    folder = Path(meta["ready_dir"])
    (folder / "upload_receipt.json").write_text(json.dumps({
        "slug": "long-r", "youtube_id": "VIDR", "title": meta["title"],
        "day": today(), "receipt_at": "2026-12-14 10:00:00",
    }), encoding="utf-8")
    state_file = long_env / "long_state.json"  # no record at all
    calls = fake_upload(monkeypatch)
    result = long_video._upload_long_meta(meta, state_file)
    assert calls == []
    assert result["youtube_id"] == "VIDR"
    assert result["reconciled"] is True
    state = read_state(state_file)
    assert state["uploads"]["long-r"]["status"] == "uploaded"
    assert state["uploads"]["long-r"]["reconciled_by"] == "receipt"
    assert state["last"]["youtube_id"] == "VIDR"
    assert today() in state["uploaded_days"]
    assert not folder.exists()


def test_orphan_receipt_is_reconciled_by_maybe_long(long_env, monkeypatch):
    """Full run: a cached ready folder with a receipt is not uploaded twice."""
    meta = make_ready_long(long_env, "long-s")
    folder = Path(meta["ready_dir"])
    (folder / "upload_receipt.json").write_text(json.dumps({
        "slug": "long-s", "youtube_id": "VIDS", "title": meta["title"],
        "day": today(),
    }), encoding="utf-8")
    calls = fake_upload(monkeypatch)
    result = long_video.maybe_long()
    assert calls == []
    assert result["youtube_id"] == "VIDS"
    assert not folder.exists()


def test_receipt_reconciles_even_when_the_mp4_is_gone(long_env, monkeypatch):
    """Cleanup must not be the reason a proven upload is uploaded again."""
    meta = make_ready_long(long_env, "long-u")
    folder = Path(meta["ready_dir"])
    (folder / "long-u.mp4").unlink()
    (folder / "upload_receipt.json").write_text(json.dumps({
        "slug": "long-u", "youtube_id": "VIDU", "title": meta["title"],
        "day": today(),
    }), encoding="utf-8")
    state_file = long_env / "long_state.json"
    calls = fake_upload(monkeypatch)
    result = long_video._upload_long_meta(meta, state_file)
    assert calls == []
    assert result["youtube_id"] == "VIDU"
    assert read_state(state_file)["uploads"]["long-u"]["status"] == "uploaded"


def test_receipt_wins_over_an_unknown_record(long_env, monkeypatch):
    """Receipt proof resolves an unknown intent without a new upload."""
    meta = make_ready_long(long_env, "long-t")
    folder = Path(meta["ready_dir"])
    (folder / "upload_receipt.json").write_text(json.dumps({
        "slug": "long-t", "youtube_id": "VIDT", "title": meta["title"],
        "day": today(),
    }), encoding="utf-8")
    state_file = long_env / "long_state.json"
    long_video._save_long_state(state_file, {
        "uploaded_days": [],
        "uploads": {"long-t": {"slug": "long-t", "title": meta["title"],
                               "status": "unknown", "ready_dir": str(folder),
                               "error": "network down"}},
    })
    calls = fake_upload(monkeypatch)
    result = long_video._upload_long_meta(meta, state_file)
    assert calls == []
    assert result["youtube_id"] == "VIDT"
    saved = read_state(state_file)["uploads"]["long-t"]
    assert saved["status"] == "uploaded"
    assert "error" not in saved


def test_lookup_requires_a_matching_day(monkeypatch):
    """Same title on another day is rejected; same day is accepted."""
    monkeypatch.setattr(youtube, "recent_uploads", lambda limit=25: [
        {"title": "Same Title", "video_id": "OLD", "published": "2026-12-01"},
        {"title": "Same Title", "video_id": "NEW", "published": "2026-12-14"},
    ])
    assert youtube.find_recent_upload("Same Title", day="2026-12-14") == "NEW"
    assert youtube.find_recent_upload("Same Title", day="2026-12-13") == "NEW"
    assert youtube.find_recent_upload("Same Title", day="2026-12-10") is None
    assert youtube.find_recent_upload("Same Title", day="") is None
    assert youtube.find_recent_upload("Other Title", day="2026-12-14") is None
    monkeypatch.setattr(youtube, "recent_uploads", lambda limit=25: [
        {"title": "Same Title", "video_id": "OLD", "published": "2026-12-01"},
    ])
    assert youtube.find_recent_upload("Same Title", day="2026-12-14") is None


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
