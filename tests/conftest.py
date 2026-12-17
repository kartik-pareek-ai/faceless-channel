"""Shared test setup: isolated files, no network, no credentials, no uploads.

The whole suite must run on a machine with no API keys and no .env file.
"""
from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Defaults that the daily pipeline would normally get from .env.
os.environ.setdefault("CONTENT_LANGUAGE", "english")
os.environ.setdefault("VOICE_ENGINE", "edge")
# Legacy tests run with the gate explicitly off unless they set it themselves.
os.environ.setdefault("QUALITY_GATE", "0")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any real socket call fails, so a test can never reach an API or upload."""

    def _blocked(*args, **kwargs):
        raise RuntimeError("network is blocked in tests")

    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)


def make_ready_video(root: Path, slug: str, posted: dict | None = None,
                     title: str | None = None, folder: str = "ready") -> dict:
    """Create ready/<slug>/ with meta.json and a small fake mp4."""
    from autopost import job_identity, schedule_clock
    ready = root / folder / slug
    ready.mkdir(parents=True, exist_ok=True)
    video = ready / f"{slug}.mp4"
    video.write_bytes(bytes(128))
    meta = {
        "slug": slug,
        "title": title or slug.replace("-", " "),
        "video": str(video),
        "renderer": "inkreel",
        "posted": posted or {},
        "created": "2026-12-14 00:00:00",
    }
    job_identity.apply_identity(
        meta, pipeline="shorts", target_date=schedule_clock.today_ist(),
        destinations=["youtube", "instagram"], video=video, vdir=ready)
    (ready / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


LONG_TEST_NOW_ISO = "2026-12-16T17:00:00+05:30"  # Wednesday IST publish slot


def make_ready_long(root: Path, slug: str = "long-one", title: str = "A Long Story") -> dict:
    """Create ready/long/<slug>/ with meta.json and a small fake mp4."""
    from datetime import date
    from autopost import job_identity
    folder = root / "ready" / "long" / slug
    folder.mkdir(parents=True, exist_ok=True)
    video = folder / f"{slug}.mp4"
    video.write_bytes(bytes(128))
    meta = {
        "slug": slug,
        "title": title,
        "hook": "hook line",
        "tags": [],
        "video": str(video),
        "ready_dir": str(folder),
        "posted": {},
    }
    job_identity.apply_identity(
        meta, pipeline="longform", target_date=date(2026, 12, 16),
        destinations=["youtube"], video=video, vdir=folder)
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


@pytest.fixture
def long_env(tmp_path, monkeypatch):
    """Isolated long-video folders. Uploads must always be faked in a test."""
    from autopost import long_video

    videos = tmp_path / "videos"
    ready = tmp_path / "ready"
    videos.mkdir()
    ready.mkdir()
    monkeypatch.setattr(long_video, "ROOT", tmp_path)
    monkeypatch.setattr(long_video, "VIDEOS", videos)
    monkeypatch.setattr(long_video, "READY", ready)
    monkeypatch.setenv("YT_PRIVACY", "private")
    from datetime import datetime
    from autopost import schedule_clock
    fixed = datetime.fromisoformat(LONG_TEST_NOW_ISO)
    monkeypatch.setattr(long_video, "_now_ist", lambda: fixed)
    return tmp_path


@pytest.fixture
def buffer(tmp_path, monkeypatch):
    """Isolated ready folder, videos folder, state file and posted log."""
    from autopost import scheduler

    ready = tmp_path / "ready"
    videos = tmp_path / "videos"
    ready.mkdir()
    videos.mkdir()
    monkeypatch.setattr(scheduler, "ROOT", tmp_path)
    monkeypatch.setattr(scheduler, "READY", ready)
    monkeypatch.setattr(scheduler, "VIDEOS_DIR", videos)
    monkeypatch.setattr(scheduler, "STATE_FILE", tmp_path / "buffer_state.json")
    monkeypatch.setattr(scheduler, "POSTED_LOG", tmp_path / "posted_log.json")
    monkeypatch.setattr(scheduler, "SKIP_SLUGS", set())
    monkeypatch.setenv("YT_PRIVACY", "private")
    return tmp_path
