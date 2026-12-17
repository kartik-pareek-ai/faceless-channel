"""Loads settings from the .env file next to the project root."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
TOPICS_FILE = ROOT / "topics.txt"
USED_TOPICS_FILE = ROOT / "topics_used.txt"
YT_TOKEN = ROOT / "youtube_token.json"
YT_CLIENT_SECRET = ROOT / "youtube_client_secret.json"


def _load_env() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


_load_env()


def get(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def flag(name: str, default: bool = False) -> bool:
    raw = get(name)
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


# Values the YouTube Data API accepts for status.privacyStatus.
YT_PRIVACY_VALUES = ("private", "unlisted", "public")


def yt_privacy(default: str = "private") -> str:
    """Upload privacy from YT_PRIVACY.

    Default is private on purpose: a test or preview run must never publish by
    accident. Production stays public only when .env or the workflow sets
    YT_PRIVACY=public.
    """
    raw = (get("YT_PRIVACY") or default).strip().lower() or default
    if raw not in YT_PRIVACY_VALUES:
        raise ValueError(
            f"YT_PRIVACY={raw!r} is invalid. Use one of: {', '.join(YT_PRIVACY_VALUES)}."
        )
    return raw


def language() -> str:
    """English-only: the content language can never be switched away.

    The policy lives in autopost.language_policy; this stays as the
    compatibility shim for existing callers.
    """
    return "english"


def hindi_mode() -> bool:
    """Always False. Retained so older imports keep working; no Hindi
    or Hinglish generation path can activate any more."""
    return False


def voice() -> str:
    """The single production voice: Kokoro af_heart (Edge fallback).

    A TTS_VOICE setting may only tune rate/pitch/volume elsewhere; it
    can never select another language or voice.
    """
    from . import language_policy

    return language_policy.voice()


def workdir_for(slug: str) -> Path:
    path = OUTPUT / slug
    path.mkdir(parents=True, exist_ok=True)
    return path
