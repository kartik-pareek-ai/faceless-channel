"""YT_PRIVACY handling and duplicate-upload safety around dm_pipeline.post."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pytest
from conftest import make_ready_video

from autopost import config, dm_pipeline as dm, instagram, scheduler, youtube


def test_no_hardcoded_public_upload_left():
    """No module may pass privacy=\"public\" as a literal."""
    root = Path(__file__).resolve().parent.parent / "autopost"
    bad = [p.name for p in root.glob("*.py")
           if re.search(r"privacy\s*=\s*[\"']public[\"']", p.read_text(encoding="utf-8"))]
    assert bad == []


@pytest.fixture
def post_env(tmp_path, monkeypatch):
    """Isolated video + ready folders, so no test writes into docmachine/."""
    monkeypatch.setattr(dm, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(dm, "READY", tmp_path / "ready")
    (tmp_path / "ready").mkdir()
    monkeypatch.setenv("YT_PRIVACY", "private")
    return tmp_path


def make_meta(root, slug="vid", posted=None):
    meta = make_ready_video(root, slug, posted=posted)
    meta["hook"] = "hook"
    meta["tags"] = []
    meta["hashtags"] = []
    meta["ready_dir"] = str(root / "ready" / slug)
    (root / "ready" / slug / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


def test_yt_privacy_default_is_private(monkeypatch):
    monkeypatch.delenv("YT_PRIVACY", raising=False)
    assert config.yt_privacy() == "private"


@pytest.mark.parametrize("value", ["private", "unlisted", "public", " Public "])
def test_yt_privacy_accepts_known_values(monkeypatch, value):
    monkeypatch.setenv("YT_PRIVACY", value)
    assert config.yt_privacy() == value.strip().lower()


def test_yt_privacy_rejects_unknown_value(monkeypatch):
    monkeypatch.setenv("YT_PRIVACY", "world")
    with pytest.raises(ValueError):
        config.yt_privacy()


def test_post_default_privacy_comes_from_config(post_env, monkeypatch):
    meta = make_meta(post_env)
    monkeypatch.delenv("YT_PRIVACY", raising=False)
    seen = {}

    def fake_upload(video, title, description, tags, privacy):
        seen["privacy"] = privacy
        return "YT1"

    monkeypatch.setattr(youtube, "upload", fake_upload)
    dm.post(meta, None, True, False)
    assert seen["privacy"] == "private"


def test_post_passes_privacy_to_upload(post_env, monkeypatch):
    meta = make_meta(post_env)
    seen = {}

    def fake_upload(video, title, description, tags, privacy):
        seen["privacy"] = privacy
        return "YT1"

    monkeypatch.setattr(youtube, "upload", fake_upload)
    result = dm.post(meta, "unlisted", True, False)
    assert seen["privacy"] == "unlisted"
    assert result["posted"]["youtube"] == "YT1"


class _FakeRequest:
    def next_chunk(self):
        return None, {"id": "VID123"}


class _FakeListRequest:
    def __init__(self, privacy="private"):
        self._privacy = privacy

    def execute(self):
        return {"items": [{
            "status": {"uploadStatus": "processed", "privacyStatus": self._privacy},
            "processingDetails": {"processingStatus": "succeeded"},
        }]}


class _FakeVideos:
    def __init__(self):
        self.body = None

    def insert(self, **kwargs):
        self.body = kwargs["body"]
        return _FakeRequest()

    def list(self, **kwargs):
        privacy = ((self.body or {}).get("status") or {}).get("privacyStatus", "private")
        return _FakeListRequest(privacy)


class _FakeService:
    def __init__(self):
        self.videos_api = _FakeVideos()

    def videos(self):
        return self.videos_api


def test_youtube_upload_rejects_invalid_privacy_before_service(monkeypatch):
    called = []
    monkeypatch.setattr(youtube, "get_service", lambda *a, **k: called.append(1))
    with pytest.raises(ValueError):
        youtube.upload(Path("missing.mp4"), "t", "d", [], "world")
    assert called == []


def test_youtube_upload_default_privacy_is_private(tmp_path, monkeypatch):
    monkeypatch.delenv("YT_PRIVACY", raising=False)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\x00" * 32)
    service = _FakeService()
    monkeypatch.setattr(youtube, "get_service", lambda *a, **k: service)
    assert youtube.upload(video, "t", "d", []) == "VID123"
    assert service.videos_api.body["status"]["privacyStatus"] == "private"


def test_post_rejects_invalid_privacy_before_upload(post_env, monkeypatch):
    meta = make_meta(post_env)
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(ValueError):
        dm.post(meta, "world", True, False)
    assert called == []


def test_post_skips_youtube_when_already_posted(post_env, monkeypatch):
    meta = make_meta(post_env, posted={"youtube": "OLD"})
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "NEW")
    monkeypatch.setattr(instagram, "publish_reel", lambda *a, **k: "IG1")
    result = dm.post(meta, "private", True, True)
    assert called == []
    assert result["posted"]["instagram"] == "IG1"


def test_youtube_id_is_saved_before_instagram_crash(post_env, monkeypatch):
    """Crash between the two platforms must not repeat the YouTube upload."""
    meta = make_meta(post_env)
    meta_file = post_env / "ready" / "vid" / "meta.json"
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: "YT9")

    def crash(*a, **k):
        raise SystemExit("runner died")

    monkeypatch.setattr(instagram, "publish_reel", crash)
    with pytest.raises(SystemExit):
        dm.post(meta, "private", True, True)
    saved = json.loads(meta_file.read_text(encoding="utf-8"))
    assert saved["posted"]["youtube"] == "YT9"


def test_scheduler_uses_configured_privacy(buffer, monkeypatch):
    make_ready_video(buffer, "vid")
    monkeypatch.setenv("YT_PRIVACY", "unlisted")
    seen = {}

    def fake_post(meta, privacy="private", to_youtube=True, to_instagram=True):
        seen["privacy"] = privacy
        out = dict(meta)
        out["posted"] = {"youtube": "Y", "instagram": "I"}
        return out

    monkeypatch.setattr(scheduler.dm_pipeline, "post", fake_post)
    from autopost import schedule_clock
    today = schedule_clock.today_ist().isoformat()
    assert scheduler._upload_day({}, today) == 0
    assert seen["privacy"] == "unlisted"


def test_scheduler_rejects_invalid_privacy_without_upload(buffer, monkeypatch):
    make_ready_video(buffer, "vid")
    monkeypatch.setenv("YT_PRIVACY", "world")
    called = []
    monkeypatch.setattr(scheduler.dm_pipeline, "post", lambda *a, **k: called.append(1) or {})
    today = datetime.now().strftime("%Y-%m-%d")
    assert scheduler._upload_day({}, today) == 2
    assert called == []
