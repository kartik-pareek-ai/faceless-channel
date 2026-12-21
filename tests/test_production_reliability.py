"""Focused tests for the production reliability fixes (Stages A-G)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from conftest import make_ready_long, make_ready_video

from autopost import (config, dm_pipeline as dm, instagram, job_identity, long_video,
                      preflight, quality_migration, schedule_clock, scheduler, state_io,
                      youtube)
from autopost.quality_engine import gate as quality_gate


@pytest.fixture
def post_env(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(dm, "READY", tmp_path / "ready")
    (tmp_path / "ready").mkdir()
    monkeypatch.setenv("YT_PRIVACY", "private")
    return tmp_path


# ---------------------------------------------------------------- Stage G: IO
def test_state_io_atomic_write_keeps_backup_and_valid_json(tmp_path):
    path = tmp_path / "state.json"
    state_io.atomic_write_json(path, {"v": 1}, backup=True)
    state_io.atomic_write_json(path, {"v": 2}, backup=True)
    assert json.loads(path.read_text(encoding="utf-8")) == {"v": 2}
    assert json.loads((tmp_path / "state.json.bak").read_text(encoding="utf-8")) == {"v": 1}


def test_state_io_lock_is_exclusive(tmp_path):
    lock = tmp_path / ".publish.lock"
    with state_io.exclusive_lock(lock):
        assert lock.exists()
    assert not lock.exists()


# --------------------------------------------------------- Stage A: schedule
def test_schedule_clock_uses_ist_dates_and_job_ids():
    # 2026-12-15 19:00 UTC is already 2026-12-16 00:30 IST (Wednesday).
    now = datetime(2026, 12, 15, 19, 0, tzinfo=schedule_clock.UTC)
    assert schedule_clock.today_ist(now) == date(2026, 12, 16)
    assert schedule_clock.job_id_for("shorts", date(2026, 12, 16)) == "shorts-2026-12-16"
    assert schedule_clock.job_id_for("longform", date(2026, 12, 16)) == "long-2026-12-16"
    # Tuesday 17:00 IST -> next Wednesday target.
    tue = datetime(2026, 12, 15, 17, 0, tzinfo=schedule_clock.IST)
    assert schedule_clock.next_long_target_date(tue) == date(2026, 12, 16)


def test_next_upload_date_skips_claimed_dates():
    tue = datetime(2026, 12, 15, 12, 0, tzinfo=schedule_clock.IST)
    first = schedule_clock.next_upload_date(tue, [1, 2, 3, 4, 5, 6, 0])
    assert first == date(2026, 12, 15)
    second = schedule_clock.next_upload_date(tue, [1, 2, 3, 4, 5, 6, 0],
                                             claimed={first.isoformat()})
    assert second == date(2026, 12, 16)


def test_schedule_check_rejects_manual_dispatch_as_proof():
    now = datetime(2026, 12, 15, 19, 30, tzinfo=schedule_clock.IST)
    runs = [{"event": "workflow_dispatch", "created_at": "2026-12-15T12:00:00Z"}]
    res = schedule_clock.check_schedule_runs(runs, now=now)
    assert res["ok"] is False
    runs.append({"event": "schedule", "created_at": "2026-12-15T11:40:00Z"})
    assert schedule_clock.check_schedule_runs(runs, now=now)["ok"] is True


def test_run_context_records_schedule_cron():
    env = {"GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "7",
           "GITHUB_JOB": "video", "GITHUB_EVENT_PATH": ""}
    ctx = schedule_clock.run_context(env, now=datetime(2026, 12, 15, 19, 0,
                                                       tzinfo=schedule_clock.UTC))
    assert ctx["event"] == "schedule"
    assert ctx["timezone"] == "Asia/Kolkata"
    assert ctx["started_at_ist"].startswith("2026-12-16T00:30")


# ------------------------------------------------------ Stage B: quality gate
def test_quality_gate_is_fail_closed_on_for_empty_env():
    from autopost.quality_engine.profiles import gate_enabled
    assert gate_enabled({}) is True
    assert gate_enabled({"QUALITY_GATE": "0"}) is False
    with pytest.raises(quality_gate.QualityGateError):
        gate_enabled({"QUALITY_GATE": "typo"})


def test_legacy_quarantine_never_deletes_and_marks_folder(tmp_path):
    make_ready_video(tmp_path, "old")  # has identity but no report/manifest
    found = quality_migration.quarantine(tmp_path, apply=True)
    assert len(found) == 1
    folder = tmp_path / "ready" / "old"
    assert (folder / "QUARANTINE.json").is_file()
    assert (folder / "old.mp4").is_file()


# --------------------------------------------- Stage C/F: preflight + English
def _write_preflight_creds(root: Path):
    token = {"token": "abc", "refresh_token": "ref", "scopes": [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
    ]}
    (root / "youtube_token.json").write_text(json.dumps(token), encoding="utf-8")
    (root / "youtube_client_secret.json").write_text(
        json.dumps({"installed": {"client_id": "x", "client_secret": "y"}}),
        encoding="utf-8")


def test_preflight_blocks_missing_llm_and_allows_configured_long(tmp_path, monkeypatch):
    _write_preflight_creds(tmp_path)
    (tmp_path / "docmachine" / "videos").mkdir(parents=True)
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    env = {"NVIDIA_API_KEY": "", "GROQ_API_KEY": "", "OPENROUTER_API_KEY": "",
           "GEMINI_API_KEY": "", "VOICE_ENGINE": "edge"}
    res = preflight.run_preflight("longform", env=env, root=tmp_path)
    assert res.ok is False
    assert any(i.name == "llm.provider" and i.status == "missing" for i in res.items)
    env["NVIDIA_API_KEY"] = "test-key"
    res = preflight.run_preflight("longform", env=env, root=tmp_path)
    assert res.destinations == ["youtube"]
    assert res.ok is True


def test_preflight_long_destinations_are_youtube_only():
    with pytest.raises(preflight.PreflightError):
        preflight.run_preflight("longform", destinations=["youtube", "instagram"],
                                env={"NVIDIA_API_KEY": "k"}, root=Path("."))


def test_preflight_instagram_retry_skips_generation_and_tts_checks(tmp_path, monkeypatch):
    _write_preflight_creds(tmp_path)
    (tmp_path / "docmachine" / "videos").mkdir(parents=True, exist_ok=True)
    (tmp_path / "ready").mkdir(exist_ok=True)
    monkeypatch.setenv("VOICE_ENGINE", "kokoro")
    monkeypatch.setattr(preflight.importlib.util, "find_spec",
                        lambda name, *a, **k: None if name == "kokoro" else None)
    env = {"NVIDIA_API_KEY": "", "GROQ_API_KEY": "", "OPENROUTER_API_KEY": "",
           "GEMINI_API_KEY": "", "IG_ACCESS_TOKEN": "ig-token-1234567890abcdef",
           "IG_USER_ID": "12345"}
    # Without the opt-out the missing Kokoro package blocks the run.
    res = preflight.run_preflight("shorts", destinations=["instagram"],
                                  env=env, root=tmp_path)
    assert res.ok is False
    assert any(i.name == "tts.kokoro_package" and i.status == "missing"
               for i in res.items)
    # With the opt-out the retry is not blocked by generation/TTS checks.
    res = preflight.run_preflight("shorts", destinations=["instagram"],
                                  env=env, root=tmp_path,
                                  skip_generation_checks=True)
    assert res.ok is True
    assert not any(i.name.startswith("tts.") for i in res.items)
    assert not any(i.name == "llm.provider" for i in res.items)
    # Normal production preflight (daily) still runs generation/TTS checks.
    res = preflight.run_preflight("shorts", destinations=["youtube", "instagram"],
                                  env=env, root=tmp_path)
    assert res.ok is False
    assert any(i.name == "tts.kokoro_package" and i.status == "missing"
               for i in res.items)


# ------------------------------------------------ Stage D: publish verification
def test_job_identity_rejects_wrong_date_pipeline_and_destinations():
    meta = {"slug": "v", "video_id": "v", "generation_id": "g",
            "pipeline_type": "shorts", "target_date": "2026-12-16",
            "scheduled_job_id": "shorts-2026-12-16",
            "destinations": ["youtube", "instagram"]}
    assert job_identity.validate_identity(meta, pipeline="shorts") == []
    bad = dict(meta, target_date="2026-12-15")
    errors = job_identity.validate_identity(bad, pipeline="shorts")
    assert errors
    ok, errors = job_identity.is_eligible(meta, pipeline="shorts",
                                          now=datetime(2026, 12, 16, 17, 0,
                                                       tzinfo=schedule_clock.IST))
    assert ok, errors


def test_youtube_verify_processing_failed_and_privacy(tmp_path, monkeypatch):
    class Req:
        def __init__(self, resp):
            self.resp = resp

        def execute(self):
            return self.resp

    class Vids:
        def __init__(self, resp):
            self.resp = resp

        def list(self, **kwargs):
            return Req(self.resp)

    class Svc:
        def __init__(self, resp):
            self.vids = Vids(resp)

        def videos(self):
            return self.vids

    pending = {"items": [{"status": {"uploadStatus": "uploaded", "privacyStatus": "private"},
                          "processingDetails": {"processingStatus": "processing"}}]}
    receipt = youtube.verify_publication("V1", expected_privacy="private",
                                         timeout=0, sleep=lambda s: None,
                                         service=Svc(pending))
    assert receipt.status == "processing"
    failed = {"items": [{"status": {"uploadStatus": "failed", "privacyStatus": "private"},
                         "processingDetails": {"processingStatus": "failed"}}]}
    with pytest.raises(youtube.YouTubePublicationError) as exc:
        youtube.verify_publication("V1", timeout=0, sleep=lambda s: None,
                                   service=Svc(failed))
    assert exc.value.status == "rejected"
    wrong = {"items": [{"status": {"uploadStatus": "processed", "privacyStatus": "public"},
                        "processingDetails": {"processingStatus": "succeeded"}}]}
    with pytest.raises(youtube.YouTubePublicationError):
        youtube.verify_publication("V1", expected_privacy="private", timeout=0,
                                   sleep=lambda s: None, service=Svc(wrong))


def test_instagram_reconcile_requires_caption_time_and_reel(monkeypatch):
    class Resp:
        status_code = 200
        def __init__(self, items):
            self._items = items
        def json(self):
            return {"data": self._items}

    started = "2026-12-16T17:00:00+05:30"
    good = {"id": "M1", "caption": "cap", "media_type": "VIDEO",
            "timestamp": "2026-12-16T11:35:00+00:00"}
    monkeypatch.setattr(instagram, "_token", lambda: "t" * 30)
    monkeypatch.setattr(instagram, "_user_id", lambda: "u")
    monkeypatch.setattr(instagram, "_version", lambda: "v")
    monkeypatch.setattr(instagram.requests, "get", lambda *a, **k: Resp([good]))
    assert instagram.reconcile_published("cap", started) == "M1"
    assert instagram.reconcile_published("other caption", started) is None
    assert instagram.reconcile_published("", started) is None
    old = dict(good, timestamp="2026-12-10T00:00:00+00:00")
    monkeypatch.setattr(instagram.requests, "get", lambda *a, **k: Resp([old]))
    assert instagram.reconcile_published("cap", started) is None


def test_dm_post_unknown_upload_is_not_retried_and_keeps_files(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta.update({"hook": "h", "tags": [], "hashtags": [],
                 "ready_dir": str(post_env / "ready" / "vid")})
    (post_env / "ready" / "vid" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    calls = []

    def fail_upload(*a, **k):
        calls.append(1)
        raise RuntimeError("network broke after send")

    monkeypatch.setattr(youtube, "upload", fail_upload)
    monkeypatch.setattr(youtube, "find_uploaded_match", lambda *a, **k: None)
    out = dm.post(meta, "private", True, False)
    assert len(calls) == 1
    assert out["posted"]["youtube_status"] == "unknown"
    assert (post_env / "ready" / "vid" / "vid.mp4").is_file()
    out2 = dm.post(meta, "private", True, False)
    assert len(calls) == 1  # unknown outcome: no blind second upload
    assert out2["posted"]["youtube_status"] == "unknown"


# ------------------------------------------------ Stage E: queue / catchup
def test_scheduler_queue_report_marks_stale_and_missing_identity(buffer):
    make_ready_video(buffer, "today")
    make_ready_video(buffer, "old")
    folder = buffer / "ready" / "old"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    meta["target_date"] = "2026-12-14"
    meta["scheduled_job_id"] = "shorts-2026-12-14"
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    report = scheduler.queue_report()
    raw = json.loads((buffer / "ready" / "_QUARANTINE.json").read_text(encoding="utf-8"))
    assert report and raw
    slugs = {i.get("slug") for bucket in ("expired", "legacy", "wrong_pipeline")
             for i in raw.get(bucket, [])}
    assert "old" in slugs
    assert report["quarantined_count"] >= 1
    assert (folder / "old.mp4").is_file()


# ------------------------------------------- Stage C/F: Long-form separation
def test_long_publish_skips_non_wednesday_and_builds_nothing(long_env, monkeypatch):
    make_ready_long(long_env, "long-x")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    monkeypatch.setattr(long_video, "build_weekly_long", lambda: calls.append("build"))
    thursday = datetime(2026, 12, 17, 17, 0, tzinfo=schedule_clock.IST)
    monkeypatch.setattr(long_video, "_now_ist", lambda: thursday)
    assert long_video.publish_ready_long() is None
    assert calls == []
    assert (long_env / "ready" / "long" / "long-x" / "long-x.mp4").is_file()


def test_long_publish_requires_identity_for_today(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-old")
    folder = Path(meta["ready_dir"])
    meta["target_date"] = "2026-12-09"
    meta["scheduled_job_id"] = "long-2026-12-09"
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    assert long_video.publish_ready_long() is None
    assert calls == []
    assert (folder / "long-old.mp4").is_file()


def test_long_build_runs_only_on_tuesday(long_env, monkeypatch):
    calls = []
    monkeypatch.setattr(long_video, "build_weekly_long", lambda: calls.append(1))
    monday = datetime(2026, 12, 14, 17, 0, tzinfo=schedule_clock.IST)
    monkeypatch.setattr(long_video, "_now_ist", lambda: monday)
    assert long_video.build_ready_long() is None
    assert calls == []
    tuesday = datetime(2026, 12, 15, 17, 0, tzinfo=schedule_clock.IST)
    monkeypatch.setattr(long_video, "_now_ist", lambda: tuesday)
    long_video.build_ready_long()
    assert calls == [1]


def test_long_publish_marks_processing_and_keeps_files(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-proc")
    folder = Path(meta["ready_dir"])

    class Receipt(str):
        status = "processing"
        video_id = "VIDP"

    monkeypatch.setattr(youtube, "upload", lambda *a, **k: Receipt("VIDP"))
    res = long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert res["status"] == "processing"
    state = json.loads((long_env / "long_state.json").read_text(encoding="utf-8"))
    rec = state["uploads"]["long-proc"]
    assert rec["status"] == "processing"
    assert rec["youtube_id"] == "VIDP"
    assert (folder / "long-proc.mp4").is_file()
    assert (folder / "upload_receipt.json").is_file()


def test_youtube_auth_error_before_send_is_failed_not_unknown(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta.update({"hook": "h", "tags": [], "hashtags": [],
                 "ready_dir": str(post_env / "ready" / "vid")})
    (post_env / "ready" / "vid" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    calls = []

    def auth_fail(*a, **k):
        calls.append("fail")
        raise youtube.YouTubeError("token scope kam hai (readonly nahi mila)")

    monkeypatch.setattr(youtube, "upload", auth_fail)
    out = dm.post(meta, "private", True, False)
    assert out["posted"]["youtube_status"] == "failed"
    assert out["posted"]["youtube_intent"]["status"] == "failed"

    # Nothing was sent, so the same video is retried once the token is fixed.
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append("ok") or "YT1")
    out2 = dm.post(out, "private", True, False)
    assert out2["posted"]["youtube"] == "YT1"
    assert calls == ["fail", "ok"]


def test_instagram_intent_timestamp_is_utc_aware(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta.update({"hook": "h", "caption": "cap", "tags": [], "hashtags": [],
                 "ready_dir": str(post_env / "ready" / "vid")})
    (post_env / "ready" / "vid" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("network broke")

    monkeypatch.setattr(instagram, "publish_reel", boom)
    out = dm.post(meta, "private", False, True)
    intent = out["posted"]["instagram_intent"]
    assert intent["started_at"].endswith("+00:00")
