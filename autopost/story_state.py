"""Persistent state for the multi-part story system.

The state file (``story_state.json``) records the current story, its part
number, total parts, and a history of used story concepts/titles/topics so
that nothing repeats within ``REPEAT_DAYS`` days.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config

ROOT = config.ROOT
STATE_FILE = ROOT / "story_state.json"
REPEAT_DAYS = 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _norm(value: Any) -> str:
    return " ".join(str(value or "").split()).strip().lower()


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _state_path(path: Path | None = None) -> Path:
    return Path(path) if path is not None else STATE_FILE


def load_state(path: Path | None = None) -> dict:
    p = _state_path(path)
    if not p.exists():
        return {"current_story": None, "used_concepts": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"current_story": None, "used_concepts": []}
    if not isinstance(data, dict):
        return {"current_story": None, "used_concepts": []}
    data.setdefault("current_story", None)
    data.setdefault("used_concepts", [])
    if not isinstance(data["used_concepts"], list):
        data["used_concepts"] = []
    return data


def save_state(state: dict, path: Path | None = None) -> None:
    p = _state_path(path)
    from . import state_io
    state_io.atomic_write_text(p, json.dumps(state, indent=2, ensure_ascii=False))


def _characters(entry: dict) -> set[str]:
    chars = entry.get("characters") or entry.get("chars") or []
    if isinstance(chars, str):
        chars = [chars]
    return {_norm(c) for c in chars if _norm(c)}


def is_repeat(
    concept: Any = None,
    *,
    title: Any = None,
    topic: Any = None,
    theme: Any = None,
    characters: Any = None,
    state: dict | None = None,
    days: int = REPEAT_DAYS,
    now: datetime | None = None,
    path: Path | None = None,
) -> bool:
    """True if any of concept/title/topic/theme/characters was used within ``days``."""
    st = state if state is not None else load_state(path)
    now = now or _now()
    cutoff = now - timedelta(days=days)
    cand_concepts = {_norm(concept), _norm(title), _norm(topic)}
    cand_concepts.discard("")
    cand_theme = _norm(theme)
    cand_chars = _characters({"characters": characters}) if characters is not None else set()

    for entry in st.get("used_concepts", []):
        if not isinstance(entry, dict):
            continue
        used_at = _parse_dt(entry.get("used_at") or entry.get("created_at") or entry.get("date"))
        if used_at is None or used_at < cutoff:
            continue
        entry_concepts = {
            _norm(entry.get("concept")),
            _norm(entry.get("title")),
            _norm(entry.get("topic")),
            _norm(entry.get("story_id")),
        }
        entry_concepts.discard("")
        entry_concepts |= {_norm(t) for t in (entry.get("topics") or [])}
        entry_concepts.discard("")
        if cand_concepts & entry_concepts:
            return True
        if cand_theme and cand_theme == _norm(entry.get("theme")):
            return True
        if cand_chars and cand_chars & _characters(entry):
            return True
    return False


def _used_entry(story: dict, now: datetime) -> dict:
    return {
        "story_id": story.get("story_id") or story.get("id"),
        "concept": story.get("concept"),
        "title": story.get("title"),
        "topic": story.get("topic") or story.get("concept"),
        "topics": [str(p.get("topic")) for p in (story.get("parts") or [])
                   if isinstance(p, dict) and p.get("topic")],
        "theme": story.get("theme"),
        "characters": story.get("characters") or [],
        "used_at": now.isoformat(),
    }


def current_story(state: dict | None = None, path: Path | None = None) -> dict | None:
    st = state if state is not None else load_state(path)
    cs = st.get("current_story")
    return cs if isinstance(cs, dict) else None


def part_info(story: dict | None) -> dict:
    story = story or {}
    total = int(story.get("parts_total") or len(story.get("parts") or []) or 1)
    number = int(story.get("part_number") or 1)
    if number < 1:
        number = 1
    if number > total:
        number = total
    parts = story.get("parts") or []
    part = parts[number - 1] if 0 <= number - 1 < len(parts) and isinstance(parts[number - 1], dict) else {}
    return {
        "story_id": story.get("story_id") or story.get("id"),
        "title": story.get("title"),
        "concept": story.get("concept"),
        "theme": story.get("theme"),
        "characters": story.get("characters") or [],
        "part_number": number,
        "total_parts": total,
        "part_title": part.get("title") or story.get("title"),
        "topic": part.get("topic") or part.get("summary") or story.get("title"),
        "summary": part.get("summary"),
        "part": part,
    }


def ensure_story(
    parts: int = 5,
    generator=None,
    max_attempts: int = 5,
    now: datetime | None = None,
    path: Path | None = None,
    state: dict | None = None,
) -> tuple[dict, dict, bool]:
    """Return (state, story, created). Creates a new story if needed."""
    now = now or _now()
    st = state if state is not None else load_state(path)
    cs = st.get("current_story")
    if isinstance(cs, dict):
        number = int(cs.get("part_number") or 1)
        total = int(cs.get("parts_total") or len(cs.get("parts") or []) or 1)
        if 1 <= number <= total:
            return st, cs, False

    if generator is None:
        from . import story_engine

        generator = story_engine.generate_story

    def _normalise(candidate: dict) -> dict:
        candidate = dict(candidate)
        candidate.setdefault("story_id", candidate.get("id") or candidate.get("title"))
        candidate.setdefault("part_number", 1)
        candidate.setdefault("parts_total", parts)
        candidate.setdefault("created_at", now.isoformat())
        candidate.setdefault("parts", [])
        if not candidate.get("parts"):
            candidate["parts"] = [
                {"part": i + 1, "title": f"{candidate.get('title', 'Story')} - Part {i + 1}",
                 "summary": candidate.get("concept", ""), "topic": candidate.get("title", "Story")}
                for i in range(int(candidate.get("parts_total") or parts))
            ]
        total = int(candidate.get("parts_total") or len(candidate["parts"]) or parts)
        candidate["parts_total"] = total
        candidate["part_number"] = 1
        return candidate

    def _repeat(candidate: dict) -> bool:
        return is_repeat(
            concept=candidate.get("concept"),
            title=candidate.get("title"),
            topic=candidate.get("topic") or candidate.get("concept"),
            theme=candidate.get("theme"),
            characters=candidate.get("characters"),
            state=st,
            days=REPEAT_DAYS,
            now=now,
        )

    def _accept(candidate: dict) -> tuple[dict, dict, bool]:
        st["current_story"] = candidate
        st.setdefault("used_concepts", []).append(_used_entry(candidate, now))
        save_state(st, path)
        return st, candidate, True

    for attempt in range(max_attempts):
        try:
            candidate = generator(parts=parts, used=st.get("used_concepts", []), attempt=attempt)
        except Exception as exc:  # noqa: BLE001 - LLM/rate-limit failure must not stop the build
            print(f"[story] generator failed attempt {attempt + 1} ({type(exc).__name__}: {exc})")
            continue
        if not isinstance(candidate, dict):
            continue
        candidate = _normalise(candidate)
        if not _repeat(candidate):
            return _accept(candidate)

    # Generator failed or repeated every attempt: use a fresh local fallback
    # concept so a non-repeating story is still created and saved.
    from . import story_engine

    for attempt in range(max(max_attempts, 8)):
        candidate = story_engine._fallback_story(parts, attempt, st.get("used_concepts", []))
        candidate = _normalise(candidate)
        if not _repeat(candidate):
            print(f"[story] using fresh fallback concept: {candidate.get('title')}")
            return _accept(candidate)

    # Only possible when even the fallback pool cannot produce a new concept.
    raise RuntimeError("could not generate a non-repeating story concept")


def advance_part(state: dict | None = None, path: Path | None = None, now: datetime | None = None) -> dict:
    now = now or _now()
    st = state if state is not None else load_state(path)
    cs = st.get("current_story")
    if not isinstance(cs, dict):
        save_state(st, path)
        return st
    number = int(cs.get("part_number") or 1)
    total = int(cs.get("parts_total") or len(cs.get("parts") or []) or 1)
    cs["part_number"] = number + 1
    if cs["part_number"] > total:
        # Story complete: clear current story so the next build creates a new one.
        cs["completed_at"] = now.isoformat()
        st["current_story"] = None
    st["current_story"] = st.get("current_story")
    # Keep completed story info in history already; do not duplicate used entry here.
    save_state(st, path)
    return st