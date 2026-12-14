"""On-disk research cache. One JSON file per topic + format + settings.

The key is a hash of the normalized topic, the format, the provider name and
the depth/limits, so changing RESEARCH_PROVIDER or a depth setting can never
return a brief made under different rules. A corrupt or expired file is
discarded and reported, never trusted.

Writes are atomic (temp file + replace), matching ``long_video`` state files.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .. import config
from .models import ResearchBrief, now_iso


def cache_dir(settings) -> Path:
    raw = (settings.cache_dir or "").strip()
    if raw:
        return Path(raw)
    env = config.get("RESEARCH_CACHE_DIR")
    if env:
        return Path(env)
    return config.ROOT / "research_cache"


def cache_key(topic: str, fmt: str, settings) -> str:
    parts = settings.cache_key_parts(topic, fmt)
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def cache_path(topic: str, fmt: str, settings) -> Path:
    return cache_dir(settings) / f"{cache_key(topic, fmt, settings)}.json"


def load(topic: str, fmt: str, settings) -> tuple[ResearchBrief | None, str]:
    """Return (brief, reason). ``reason`` is hit/miss/expired/corrupt/off."""
    if settings.cache_seconds <= 0:
        return None, "off"
    path = cache_path(topic, fmt, settings)
    if not path.is_file():
        return None, "miss"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "corrupt"
    created = str(data.get("created_at") or "")
    if created:
        try:
            from datetime import datetime, timezone

            when = datetime.fromisoformat(created.replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            age = time.time() - when.timestamp()
            if age > settings.cache_seconds or age < -3600:
                return None, "expired"
        except ValueError:
            return None, "corrupt"
    try:
        brief = ResearchBrief.from_dict(data)
    except Exception:  # noqa: BLE001 - a bad cache file must never be used
        return None, "corrupt"
    if brief.topic.strip().lower() != " ".join(str(topic or "").lower().split()).strip():
        return None, "corrupt"
    if brief.validate():
        return None, "corrupt"
    brief.telemetry = {**(brief.telemetry or {}), "cache": "hit"}
    return brief, "hit"


def store(brief: ResearchBrief, settings) -> bool:
    """Save a brief. Returns False (and prints) if the write fails."""
    if settings.cache_seconds <= 0:
        return False
    try:
        path = cache_path(brief.topic, brief.fmt, settings)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not brief.created_at:
            brief.created_at = now_iso()
        tmp = path.with_name(f"{path.name}.{id(brief)}.tmp")
        tmp.write_text(json.dumps(brief.to_dict(), ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError as exc:
        print(f"[research] cache save failed ({type(exc).__name__})")
        return False
