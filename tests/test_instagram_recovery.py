"""Instagram Meta-error classification, diagnostics and retry behaviour.

Regression for the 14 Dec 2026 incident: YouTube succeeded, Instagram
failed at 'create container' with Meta code 1, then (earlier run) with
code 200/subcode 5258005 (access blocked). Access check passed before
the container call, so the failure stage was container creation.
"""
from __future__ import annotations

import pytest

from autopost import instagram
from autopost.instagram import InstagramError


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


def test_code1_is_transient_and_keeps_trace():
    err = {"message": "An unknown error has occurred.", "type": "OAuthException",
           "code": 1, "fbtrace_id": "TRACE1"}
    with pytest.raises(InstagramError) as exc:
        instagram._check(FakeResp({"error": err}, 400), "create container")
    text = str(exc.value)
    assert "transient Meta error" in text
    assert "code=1" in text and "TRACE1" in text and "http=400" in text
    assert instagram._error_kind(err) == "transient"


def test_blocked_is_classified_and_not_retried():
    calls = {"n": 0}

    def step():
        calls["n"] += 1
        err = {"message": "API access blocked.", "code": 200,
               "type": "OAuthException", "error_subcode": 5258005,
               "fbtrace_id": "TRACE2"}
        return instagram._check(FakeResp({"error": err}, 400), "create container")

    with pytest.raises(InstagramError) as exc:
        instagram._with_retry(step, "create container", tries=5, delay=0)
    assert calls["n"] == 1  # permanent: no useless retries
    assert "5258005" in str(exc.value) and "TRACE2" in str(exc.value)
    assert instagram._error_kind(
        {"code": 200, "error_subcode": 5258005, "message": "API access blocked."}) == "blocked"


def test_transient_is_retried():
    calls = {"n": 0}

    def step():
        calls["n"] += 1
        if calls["n"] < 3:
            err = {"message": "An unknown error has occurred.", "code": 1,
                   "fbtrace_id": "T"}
            return instagram._check(FakeResp({"error": err}, 400), "create container")
        return {"id": "C1"}

    assert instagram._with_retry(step, "create container", tries=5, delay=0) == {"id": "C1"}
    assert calls["n"] == 3


def test_permanent_error_not_retried():
    calls = {"n": 0}

    def step():
        calls["n"] += 1
        err = {"message": "Media URL is not valid", "code": 9004,
               "error_subcode": 2207001, "fbtrace_id": "T3"}
        return instagram._check(FakeResp({"error": err}, 400), "create container")

    with pytest.raises(InstagramError) as exc:
        instagram._with_retry(step, "create container", tries=5, delay=0)
    assert calls["n"] == 1
    assert "permanent Meta error" in str(exc.value)
    assert "2207001" in str(exc.value)


def test_safe_detail_never_echoes_token_like_text():
    detail = instagram._safe_error_detail(
        {"message": "x" * 500, "code": 1, "fbtrace_id": "T" * 200}, 502)
    assert len(detail) < 400
    assert "code=1" in detail


def test_rupload_processing_failed_detail_keeps_type_and_retriable():
    err = instagram._unwrap_debug_info({
        "debug_info": {"retriable": False, "type": "ProcessingFailedError",
                       "message": "Request processing failed"},
    })
    detail = instagram._safe_error_detail(err, 400)
    assert "type=ProcessingFailedError" in detail
    assert "retriable=False" in detail
    assert "Request processing failed" in detail


def _video(tmp_path):
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"fake-video-bytes")
    return video


def test_rupload_400_processing_failed_then_container_finished_publishes(tmp_path, monkeypatch, capsys):
    video = _video(tmp_path)
    monkeypatch.setattr(instagram, "_version", lambda: "v26.0")
    monkeypatch.setattr(instagram, "_token", lambda: "SECRET_TOKEN")
    monkeypatch.setattr(instagram, "_user_id", lambda: "IGUSER")
    sleeps = []
    monkeypatch.setattr(instagram.time, "sleep", lambda s: sleeps.append(s))

    posts, gets = [], []

    def fake_post(url, **kwargs):
        posts.append((url, kwargs))
        if url.endswith("/media"):
            return FakeResp({"id": "C1", "uri": "https://rupload.facebook.com/ig-api-upload/v26.0/C1"}, 200)
        if "rupload.facebook.com" in url:
            return FakeResp({"debug_info": {
                "retriable": False,
                "type": "ProcessingFailedError",
                "message": "Request processing failed",
            }}, 400)
        if url.endswith("/media_publish"):
            return FakeResp({"id": "MEDIA1"}, 200)
        raise AssertionError(f"unexpected POST {url}")

    def fake_get(url, **kwargs):
        gets.append((url, kwargs))
        return FakeResp({"status_code": "FINISHED", "status": "Finished"}, 200)

    monkeypatch.setattr(instagram.requests, "post", fake_post)
    monkeypatch.setattr(instagram.requests, "get", fake_get)

    media_id = instagram.publish_reel(video, "caption")

    assert media_id == "MEDIA1"
    uploads = [u for u, _ in posts if "rupload.facebook.com" in u]
    assert len(uploads) == 1  # bytes are never re-uploaded after this 400
    assert len(gets) == 1
    assert len([u for u, _ in posts if u.endswith("/media_publish")]) == 1
    out = capsys.readouterr().out
    assert "checking container" in out
    assert "SECRET_TOKEN" not in out


@pytest.mark.parametrize("status_code", ["ERROR", "EXPIRED"])
def test_rupload_400_processing_failed_container_error_raises(tmp_path, monkeypatch, status_code):
    video = _video(tmp_path)
    monkeypatch.setattr(instagram, "_version", lambda: "v26.0")
    monkeypatch.setattr(instagram, "_token", lambda: "TOKEN")
    monkeypatch.setattr(instagram, "_user_id", lambda: "IGUSER")
    monkeypatch.setattr(instagram.time, "sleep", lambda s: None)

    posts = []

    def fake_post(url, **kwargs):
        posts.append(url)
        if url.endswith("/media"):
            return FakeResp({"id": "C1"}, 200)
        if "rupload.facebook.com" in url:
            return FakeResp({"debug_info": {
                "retriable": False,
                "type": "ProcessingFailedError",
                "message": "Request processing failed",
            }}, 400)
        raise AssertionError("media_publish must not be called")

    monkeypatch.setattr(instagram.requests, "post", fake_post)
    monkeypatch.setattr(
        instagram.requests, "get",
        lambda url, **kwargs: FakeResp({"status_code": status_code, "status": "Failed"}, 200),
    )

    with pytest.raises(InstagramError) as exc:
        instagram.publish_reel(video, "caption")
    assert "container failed" in str(exc.value)
    assert len([u for u in posts if "rupload.facebook.com" in u]) == 1
    assert not any(u.endswith("/media_publish") for u in posts)


def test_upload_permanent_error_still_fails_without_polling(tmp_path, monkeypatch):
    video = _video(tmp_path)
    monkeypatch.setattr(instagram, "_version", lambda: "v26.0")
    monkeypatch.setattr(instagram, "_token", lambda: "TOKEN")
    monkeypatch.setattr(instagram, "_user_id", lambda: "IGUSER")
    monkeypatch.setattr(instagram.time, "sleep", lambda s: None)

    posts, gets = [], []

    def fake_post(url, **kwargs):
        posts.append(url)
        if url.endswith("/media"):
            return FakeResp({"id": "C1"}, 200)
        if "rupload.facebook.com" in url:
            return FakeResp({"error": {
                "message": "Invalid OAuth access token",
                "type": "OAuthException",
                "code": 190,
                "fbtrace_id": "TRACE_AUTH",
            }}, 400)
        raise AssertionError("unexpected POST")

    def fake_get(url, **kwargs):
        gets.append(url)
        return FakeResp({"status_code": "FINISHED", "status": "Finished"}, 200)

    monkeypatch.setattr(instagram.requests, "post", fake_post)
    monkeypatch.setattr(instagram.requests, "get", fake_get)

    with pytest.raises(InstagramError) as exc:
        instagram.publish_reel(video, "caption")
    text = str(exc.value)
    assert "permanent Meta error" in text
    assert "type=OAuthException" in text
    assert "code=190" in text
    assert len([u for u in posts if "rupload.facebook.com" in u]) == 1
    assert gets == []
    assert not any(u.endswith("/media_publish") for u in posts)


def _meta(tmp_path):
    vdir = tmp_path / "ready" / "slug1"
    vdir.mkdir(parents=True)
    (vdir / "slug1.mp4").write_bytes(b"fake")
    import json as _json
    meta = {"slug": "slug1", "title": "T #Shorts", "hook": "h", "caption": "c",
            "hashtags": [], "tags": [], "video": str(vdir / "slug1.mp4"),
            "ready_dir": str(vdir), "posted": {"youtube": "YT1"}}
    (vdir / "meta.json").write_text(_json.dumps(meta), encoding="utf-8")
    return meta


def test_blocked_instagram_counts_toward_give_up_but_youtube_stays(tmp_path, monkeypatch):
    from autopost import dm_pipeline as dm
    monkeypatch.setattr(dm, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(dm, "READY", tmp_path / "ready")
    monkeypatch.setenv("YT_PRIVACY", "private")
    meta = _meta(tmp_path)

    def blocked(*a, **k):
        raise InstagramError("create container: API access blocked (code=200; error_subcode=5258005; fbtrace_id=TX)")

    monkeypatch.setattr(instagram, "publish_reel", blocked)
    dm.MAX_PLATFORM_ATTEMPTS = 1
    out = dm.post(meta, "private", to_youtube=False, to_instagram=True)
    # YouTube success is preserved; Instagram failure is independent.
    assert out["posted"]["youtube"] == "YT1"
    assert "instagram" not in out["posted"] or not out["posted"].get("instagram")
    assert out["posted"].get("instagram_gave_up") is True
    assert "5258005" in out["posted"]["instagram_error"]


def test_next_day_retry_runs_once_per_day(buffer, monkeypatch):
    from conftest import make_ready_video
    from autopost import scheduler
    make_ready_video(buffer, "old", posted={"youtube": "YT1"})
    calls = []

    def fake_post(meta, privacy="private", to_youtube=True, to_instagram=True):
        calls.append(meta["slug"])
        out = dict(meta)
        out["posted"] = {**(meta.get("posted") or {}), "instagram": "IG1"}
        return out

    monkeypatch.setattr(scheduler.dm_pipeline, "post", fake_post)
    from datetime import timedelta
    from autopost import schedule_clock
    _today = schedule_clock.today_ist()
    today = _today.isoformat()
    yesterday = (_today - timedelta(days=1)).isoformat()
    state = {"fail_day": yesterday, "fail_platforms": ["instagram"],
             "retry_day": yesterday}
    scheduler._retry_failed_today(state, today)
    assert calls == ["old"]  # yesterday's failure retries today, once
    assert state["retry_day"] == today
    # Second call same day: no blind second attempt.
    scheduler._retry_failed_today(state, today)
    assert calls == ["old"]
