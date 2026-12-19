"""Retry must not rebuild/upload for expired partial entries."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from conftest import make_ready_video

from autopost import job_identity, schedule_clock, scheduler


def test_retry_expired_partial_does_not_build_or_post(buffer, monkeypatch):
    from autopost import schedule_clock as sc

    today = sc.today_ist()
    yesterday = (today - timedelta(days=1)).isoformat()
    today_key = today.isoformat()

    slug = "expired-partial"
    meta = make_ready_video(buffer, slug, posted={"youtube": "YT1"})
    video = Path(meta["video"])
    vdir = buffer / "ready" / slug
    job_identity.apply_identity(
        meta, pipeline="shorts", target_date=yesterday,
        destinations=["youtube", "instagram"], video=video, vdir=vdir)
    (vdir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

    (buffer / "posted_log.json").write_text(json.dumps([{
        "slug": slug,
        "title": meta["title"],
        "posted": {"youtube": "YT1"},
        "target_date": yesterday,
        "scheduled_job_id": meta["scheduled_job_id"],
        "generation_id": meta["generation_id"],
    }]), encoding="utf-8")

    scheduler._save_state({})
    build_calls = []
    post_calls = []
    monkeypatch.setattr(scheduler.dm_pipeline, "build", lambda: build_calls.append(1) or {})
    monkeypatch.setattr(scheduler.dm_pipeline, "post", lambda *a, **k: post_calls.append((a, k)) or {})

    state = scheduler._load_state()
    scheduler._retry_failed_today(state, today_key)

    assert build_calls == []
    assert post_calls == []
    assert state.get("fail_day") not in (today_key, yesterday)


def test_retry_today_partial_retries_youtube_only(buffer, monkeypatch):
    from autopost import schedule_clock as sc

    today = sc.today_ist()
    today_key = today.isoformat()

    slug = "today-partial"
    meta = make_ready_video(buffer, slug, posted={"instagram": "IG1"})
    (buffer / "posted_log.json").write_text(json.dumps([{
        "slug": slug,
        "title": meta["title"],
        "posted": {"instagram": "IG1"},
        "target_date": meta["target_date"],
        "scheduled_job_id": meta["scheduled_job_id"],
        "generation_id": meta["generation_id"],
    }]), encoding="utf-8")

    calls = []

    def fake_post(meta, privacy="private", to_youtube=True, to_instagram=True):
        calls.append({"slug": meta["slug"], "youtube": to_youtube, "instagram": to_instagram})
        out = dict(meta)
        out["posted"] = {**(meta.get("posted") or {}), "youtube": "YT1"}
        return out

    monkeypatch.setattr(scheduler.dm_pipeline, "post", fake_post)

    state = scheduler._load_state()
    scheduler._retry_failed_today(state, today_key)

    assert calls == [{"slug": slug, "youtube": True, "instagram": False}]
