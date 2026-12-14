"""long_state.json must never go backwards when the cache is older than git."""
from __future__ import annotations

import json

from autopost import long_state_guard


def write(path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def test_committed_only_is_kept(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": ["2026-12-10"], "uploads": {}})
    long_state_guard.keep_newest(committed, current)
    assert json.loads(current.read_text(encoding="utf-8"))["uploaded_days"] == ["2026-12-10"]


def test_missing_committed_copy_keeps_the_cache_copy(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(current, {"uploaded_days": ["2026-12-11"], "uploads": {}})
    long_state_guard.keep_newest(committed, current)
    assert json.loads(current.read_text(encoding="utf-8"))["uploaded_days"] == ["2026-12-11"]


def test_stale_cache_cannot_downgrade_an_upload(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": ["2026-12-14"],
                      "uploads": {"long-a": {"slug": "long-a", "status": "uploaded",
                                             "youtube_id": "VID1", "day": "2026-12-14"}}})
    write(current, {"uploaded_days": [],
                    "uploads": {"long-a": {"slug": "long-a", "status": "pending",
                                           "day": "2026-12-14"}}})
    long_state_guard.keep_newest(committed, current)
    state = json.loads(current.read_text(encoding="utf-8"))
    assert state["uploads"]["long-a"]["status"] == "uploaded"
    assert state["uploads"]["long-a"]["youtube_id"] == "VID1"
    assert state["uploaded_days"] == ["2026-12-14"]


def test_cache_record_with_an_id_is_kept(tmp_path):
    """Both sides say pending; the cache copy is the one that knows the id."""
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": [], "uploads": {
        "long-b": {"slug": "long-b", "status": "pending"}}})
    write(current, {"uploaded_days": [], "uploads": {
        "long-b": {"slug": "long-b", "status": "pending", "youtube_id": "VID2"}}})
    long_state_guard.keep_newest(committed, current)
    state = json.loads(current.read_text(encoding="utf-8"))
    assert state["uploads"]["long-b"]["youtube_id"] == "VID2"


def test_days_are_merged_and_last_stays_newest(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": ["2026-12-10"], "uploads": {},
                      "last": {"day": "2026-12-10", "youtube_id": "OLD"}})
    write(current, {"uploaded_days": ["2026-12-14"], "uploads": {},
                    "last": {"day": "2026-12-14", "youtube_id": "NEW"}})
    long_state_guard.keep_newest(committed, current)
    state = json.loads(current.read_text(encoding="utf-8"))
    assert state["uploaded_days"] == ["2026-12-10", "2026-12-14"]
    assert state["last"]["youtube_id"] == "NEW"


def test_broken_cache_copy_is_ignored(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": ["2026-12-12"], "uploads": {}})
    current.write_text("{oops", encoding="utf-8")
    long_state_guard.keep_newest(committed, current)
    assert json.loads(current.read_text(encoding="utf-8"))["uploaded_days"] == ["2026-12-12"]


def test_both_files_missing_changes_nothing(tmp_path):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    result = long_state_guard.keep_newest(committed, current)
    assert "nothing to do" in result
    assert not current.exists()


def test_cli_returns_two_without_arguments():
    assert long_state_guard.main([]) == 2


# An unknown upload may already be on YouTube. Pending is the earlier, less
# certain state, so it must never replace unknown: that could allow a duplicate.
def guard(tmp_path, committed_rec, cached_rec):
    committed = tmp_path / "committed.json"
    current = tmp_path / "long_state.json"
    write(committed, {"uploaded_days": [], "uploads": {"long-x": committed_rec}})
    write(current, {"uploaded_days": [], "uploads": {"long-x": cached_rec}})
    long_state_guard.keep_newest(committed, current)
    return json.loads(current.read_text(encoding="utf-8"))["uploads"]["long-x"]


def test_committed_unknown_beats_cached_pending(tmp_path):
    rec = guard(tmp_path,
                {"slug": "long-x", "status": "unknown", "day": "2026-12-14"},
                {"slug": "long-x", "status": "pending", "day": "2026-12-14"})
    assert rec["status"] == "unknown"


def test_cached_unknown_beats_committed_pending(tmp_path):
    rec = guard(tmp_path,
                {"slug": "long-x", "status": "pending", "day": "2026-12-14"},
                {"slug": "long-x", "status": "unknown", "day": "2026-12-14"})
    assert rec["status"] == "unknown"


def test_uploaded_beats_unknown_and_pending(tmp_path):
    up = {"slug": "long-x", "status": "uploaded", "youtube_id": "VIDU",
          "day": "2026-12-14"}
    for other in ({"status": "unknown"}, {"status": "pending"}):
        rec = guard(tmp_path, up, {"slug": "long-x", **other})
        assert rec["status"] == "uploaded"
        assert rec["youtube_id"] == "VIDU"
        rec = guard(tmp_path, {"slug": "long-x", **other}, up)
        assert rec["status"] == "uploaded"
        assert rec["youtube_id"] == "VIDU"


def test_unknown_win_keeps_a_known_youtube_id(tmp_path):
    rec = guard(tmp_path,
                {"slug": "long-x", "status": "unknown", "youtube_id": None,
                 "day": "2026-12-14"},
                {"slug": "long-x", "status": "pending", "youtube_id": "VIDZ",
                 "day": "2026-12-14"})
    assert rec["status"] == "unknown"
    assert rec["youtube_id"] == "VIDZ"


def test_unrecognised_status_is_not_a_downgrade(tmp_path):
    rec = guard(tmp_path,
                {"slug": "long-x", "status": "queued", "day": "2026-12-14"},
                {"slug": "long-x", "status": "pending", "day": "2026-12-14"})
    assert rec["status"] == "queued"
