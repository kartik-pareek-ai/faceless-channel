"""Scheduler state, posted-log, retry and buffer behaviour."""
from __future__ import annotations

import json
from datetime import datetime

import pytest
from conftest import make_ready_video

from autopost import scheduler


def test_platform_done_and_all_done():
    meta = {"posted": {"youtube": "Y"}}
    assert scheduler._platform_done(meta, "youtube")
    assert not scheduler._platform_done(meta, "instagram")
    assert not scheduler._all_done(meta)
    meta["posted"]["instagram"] = "I"
    assert scheduler._all_done(meta)


def test_gave_up_platform_is_not_done():
    meta = {"posted": {"youtube": "Y", "instagram_gave_up": True}}
    assert not scheduler._all_done(meta)


def test_ready_videos_merges_posted_log(buffer):
    make_ready_video(buffer, "a-video")
    (buffer / "posted_log.json").write_text(
        json.dumps([{"slug": "a-video", "posted": {"youtube": "YT"}}]), encoding="utf-8")
    metas = scheduler.ready_videos()
    assert metas[0]["posted"]["youtube"] == "YT"
    # instagram is still open, so the video stays in the buffer
    assert [m["slug"] for m in scheduler.pending_videos()] == ["a-video"]


def test_finished_video_is_not_pending(buffer):
    make_ready_video(buffer, "done", posted={"youtube": "Y", "instagram": "I"})
    assert scheduler.pending_videos() == []


def test_state_round_trip(buffer):
    scheduler._save_state({"last_upload_day": "2026-12-14"})
    assert scheduler._load_state()["last_upload_day"] == "2026-12-14"


def test_corrupt_state_file_fails_the_run(buffer):
    """A broken state file must not become empty state (that repeats an upload day)."""
    scheduler.STATE_FILE.write_text("{oops", encoding="utf-8")
    with pytest.raises(scheduler.StateError):
        scheduler._load_state()
    assert scheduler.STATE_FILE.read_text(encoding="utf-8") == "{oops"


def test_corrupt_state_file_uses_valid_cache_backup(buffer):
    scheduler.STATE_FILE.write_text("{oops", encoding="utf-8")
    (buffer / ".buffer_state.cache.json").write_text(
        json.dumps({"last_upload_day": "2026-12-13"}), encoding="utf-8")
    assert scheduler._load_state()["last_upload_day"] == "2026-12-13"


def test_state_write_failure_is_loud(buffer, monkeypatch):
    def boom(path, text):
        raise OSError("disk full")

    monkeypatch.setattr(scheduler, "_atomic_write", boom)
    with pytest.raises(scheduler.StateError):
        scheduler._save_state({"last_upload_day": "2026-12-14"})


def test_record_posted_updates_existing_entry(buffer):
    (buffer / "posted_log.json").write_text(
        json.dumps([{"slug": "a", "title": "A", "posted": {"youtube": "Y"}}]), encoding="utf-8")
    scheduler._record_posted({"slug": "a", "title": "A",
                              "posted": {"youtube": "Y", "instagram": "I"}})
    log = json.loads((buffer / "posted_log.json").read_text(encoding="utf-8"))
    assert len(log) == 1
    assert log[0]["posted"]["instagram"] == "I"


def test_corrupt_posted_log_is_not_overwritten(buffer):
    (buffer / "posted_log.json").write_text("[oops", encoding="utf-8")
    with pytest.raises(scheduler.PostedLogError):
        scheduler._posted_log()
    with pytest.raises(scheduler.PostedLogError):
        scheduler.ready_videos()
    assert (buffer / "posted_log.json").read_text(encoding="utf-8") == "[oops"


def test_record_posted_failure_is_loud(buffer, monkeypatch):
    def boom(path, text):
        raise OSError("read only")

    monkeypatch.setattr(scheduler, "_atomic_write", boom)
    with pytest.raises(scheduler.PostedLogError):
        scheduler._record_posted({"slug": "a", "posted": {"youtube": "Y"}})


def test_retry_touches_only_the_failed_platform(buffer, monkeypatch):
    make_ready_video(buffer, "old", posted={"youtube": "YT1"})
    calls = []

    def fake_post(meta, privacy="private", to_youtube=True, to_instagram=True):
        calls.append({"slug": meta["slug"], "privacy": privacy,
                      "youtube": to_youtube, "instagram": to_instagram})
        out = dict(meta)
        out["posted"] = {**(meta.get("posted") or {}), "instagram": "IG1"}
        return out

    monkeypatch.setattr(scheduler.dm_pipeline, "post", fake_post)
    from autopost import schedule_clock
    today = schedule_clock.today_ist().isoformat()
    state = {"fail_day": today, "fail_platforms": ["instagram"]}
    code = scheduler._upload_day(state, today, only=("instagram",))
    assert code == 0
    assert calls == [{"slug": "old", "privacy": "private",
                      "youtube": False, "instagram": True}]


def test_old_style_buffer_entries_are_purged(buffer):
    make_ready_video(buffer, "old-style", title="Old Style")
    # Simulate a pre-inkreel entry: no inkreel marker.
    meta_path = buffer / "ready" / "old-style" / "meta.json"
    meta = json.loads(meta_path.read_text())
    meta.pop("renderer", None)
    meta_path.write_text(json.dumps(meta))
    (buffer / "ready" / "old-style" / "inkreel_timeline.json").unlink(missing_ok=True)
    removed = scheduler._purge_old_style()
    assert removed == 1
    assert not (buffer / "ready" / "old-style").exists()


def test_inkreel_entries_are_kept(buffer):
    make_ready_video(buffer, "new-inkreel")
    assert scheduler._purge_old_style() == 0
    assert (buffer / "ready" / "new-inkreel").exists()


def test_top_up_raises_when_every_build_fails(buffer, monkeypatch):
    monkeypatch.setattr(scheduler, "_resume_pending_shorts", lambda: 0)
    monkeypatch.setattr(scheduler, "buffer_target", lambda: 1)

    def boom():
        raise RuntimeError("render died")

    monkeypatch.setattr(scheduler.dm_pipeline, "build", boom)
    with pytest.raises(scheduler.BuildFailure):
        scheduler.top_up()


def test_top_up_voice_pending_is_not_a_build_failure(buffer, monkeypatch):
    monkeypatch.setattr(scheduler, "_resume_pending_shorts", lambda: 0)
    monkeypatch.setattr(scheduler, "buffer_target", lambda: 1)
    monkeypatch.setattr(scheduler.dm_pipeline, "build",
                        lambda: {"pending": True, "slug": "voice-failed"})
    assert scheduler.top_up() == 0


def test_weekly_learn_failure_keeps_the_date(buffer, monkeypatch):
    def boom():
        raise RuntimeError("LLM down")

    monkeypatch.setattr(scheduler.learn, "run_trial_once", boom)
    state = {"last_learn_day": "2020-01-01"}
    scheduler._maybe_weekly_learn(state)
    assert state["last_learn_day"] == "2020-01-01"
    assert not scheduler.STATE_FILE.exists()


def test_weekly_learn_success_advances_the_date(buffer, monkeypatch):
    monkeypatch.setattr(scheduler.learn, "run_trial_once",
                        lambda: {"last_trial": {"winner": "atlas9x16"}})
    state = {"last_learn_day": "2020-01-01"}
    scheduler._maybe_weekly_learn(state)
    today = datetime.now().strftime("%Y-%m-%d")
    assert state["last_learn_day"] == today
    assert scheduler._load_state()["last_learn_day"] == today


def test_catchup_reports_buffer_failure(buffer, monkeypatch):
    monkeypatch.setattr(scheduler, "_maybe_weekly_learn", lambda state: None)
    monkeypatch.setattr(scheduler, "_weekly_analytics", lambda: None)
    monkeypatch.setattr(scheduler, "_maybe_weekly_long", lambda: True)
    monkeypatch.setattr(scheduler, "_retry_failed_today", lambda state, key: None)

    def boom():
        raise scheduler.BuildFailure("all builds failed")

    monkeypatch.setattr(scheduler, "top_up", boom)
    monkeypatch.setattr(scheduler, "_owed_upload_days", lambda state, now=None: [])
    from autopost import schedule_clock
    scheduler._save_state({"last_upload_day": schedule_clock.today_ist().isoformat()})
    assert scheduler.catchup() == 1


def test_weekly_long_state_failure_is_visible(buffer, monkeypatch):
    from autopost import long_video

    def boom():
        raise long_video.LongStateError("long state is invalid")

    monkeypatch.setattr(long_video, "maybe_long", boom)
    assert scheduler._maybe_weekly_long() is False


def test_weekly_long_other_failure_is_visible(buffer, monkeypatch):
    from autopost import long_video

    def boom():
        raise RuntimeError("upload exploded")

    monkeypatch.setattr(long_video, "maybe_long", boom)
    assert scheduler._maybe_weekly_long() is False


def test_weekly_long_success_returns_true(buffer, monkeypatch):
    from autopost import long_video

    monkeypatch.setattr(long_video, "maybe_long", lambda: None)
    assert scheduler._maybe_weekly_long() is True


def test_catchup_does_not_run_longform(buffer, monkeypatch):
    """Long-form is a separate workflow; catchup never builds or publishes it."""
    calls: list[str] = []
    monkeypatch.setattr(scheduler, "_maybe_weekly_learn", lambda state: None)
    monkeypatch.setattr(scheduler, "_weekly_analytics", lambda: None)
    monkeypatch.setattr(scheduler, "_retry_failed_today", lambda state, key: None)
    monkeypatch.setattr(scheduler, "_owed_upload_days", lambda state, now=None: [])
    monkeypatch.setattr(scheduler, "top_up", lambda: calls.append("top_up") or 0)
    monkeypatch.setattr(scheduler, "_maybe_weekly_long",
                        lambda: calls.append("long") or False)
    scheduler._save_state({"last_upload_day": scheduler.schedule_clock.today_ist().isoformat()})
    assert scheduler.catchup() == 0
    assert calls == ["top_up"]


def test_catchup_is_green_when_long_succeeds(buffer, monkeypatch):
    monkeypatch.setattr(scheduler, "_maybe_weekly_learn", lambda state: None)
    monkeypatch.setattr(scheduler, "_weekly_analytics", lambda: None)
    monkeypatch.setattr(scheduler, "_retry_failed_today", lambda state, key: None)
    monkeypatch.setattr(scheduler, "_owed_upload_days", lambda state, now=None: [])
    monkeypatch.setattr(scheduler, "top_up", lambda: 0)
    monkeypatch.setattr(scheduler, "_maybe_weekly_long", lambda: True)
    from autopost import schedule_clock
    scheduler._save_state({"last_upload_day": schedule_clock.today_ist().isoformat()})
    assert scheduler.catchup() == 0
