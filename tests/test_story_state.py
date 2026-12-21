"""Repeat-prevention tests for the multi-part story system."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from autopost import story_engine, story_state


def _story(title="Story A", concept="concept a", theme="friendship", chars=None, parts=4):
    return {
        "story_id": title,
        "title": title,
        "concept": concept,
        "theme": theme,
        "characters": chars or ["boy", "girl"],
        "parts_total": parts,
        "part_number": 1,
        "parts": [
            {"part": i + 1, "title": f"{title} Part {i + 1}",
             "summary": concept, "topic": f"{title} part {i + 1}"}
            for i in range(parts)
        ],
    }


def test_is_repeat_detects_concept_title_topic_theme_characters(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    state = {"current_story": None, "used_concepts": []}
    story = _story()
    state["used_concepts"].append(story_state._used_entry(story, now))

    # concept/title/topic/theme/characters each count as a repeat.
    assert story_state.is_repeat(concept="concept a", state=state, now=now, days=60) is True
    assert story_state.is_repeat(title="Story A", state=state, now=now, days=60) is True
    assert story_state.is_repeat(topic="Story A part 1", state=state, now=now, days=60) is True

    # A genuinely new concept is not a repeat.
    assert story_state.is_repeat(concept="brand new", title="New Story", theme="courage",
                                 state=state, now=now, days=60) is False


def test_is_repeat_ignores_entries_older_than_60_days(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    old = now - timedelta(days=61)
    state = {"current_story": None, "used_concepts": []}
    story = _story()
    state["used_concepts"].append(story_state._used_entry(story, old))

    assert story_state.is_repeat(concept="concept a", state=state, now=now, days=60) is False


def test_ensure_story_creates_and_reuses_current_story(tmp_path, monkeypatch):
    monkeypatch.setattr(story_state, "STATE_FILE", tmp_path / "story_state.json")
    calls = {"n": 0}

    def gen(parts=5, used=None, attempt=0):
        calls["n"] += 1
        return _story(title=f"Story {calls['n']}", concept=f"concept {calls['n']}")

    st, story, created = story_state.ensure_story(parts=4, generator=gen, path=tmp_path / "story_state.json")
    assert created is True
    assert story["title"] == "Story 1"
    assert story["part_number"] == 1

    # Reusing the current story does not call the generator again.
    st2, story2, created2 = story_state.ensure_story(parts=4, generator=gen, path=tmp_path / "story_state.json")
    assert created2 is False
    assert story2["title"] == "Story 1"
    assert calls["n"] == 1


def test_ensure_story_retries_on_repeat_then_accepts_new(tmp_path):
    path = tmp_path / "story_state.json"
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    # Pre-seed a used concept.
    st = story_state.load_state(path)
    st["used_concepts"].append(story_state._used_entry(_story(title="Old", concept="old concept"), now))
    story_state.save_state(st, path)

    calls = {"n": 0}

    def gen(parts=5, used=None, attempt=0):
        calls["n"] += 1
        if calls["n"] == 1:
            return _story(title="Old", concept="old concept")  # repeat
        return _story(title="New", concept="new concept", theme="courage", chars=["lion", "tiger"])

    st, story, created = story_state.ensure_story(parts=4, generator=gen, path=path, now=now)
    assert created is True
    assert story["title"] == "New"
    assert calls["n"] == 2


def test_ensure_story_uses_fresh_fallback_when_all_candidates_repeat(tmp_path):
    path = tmp_path / "story_state.json"
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    st = story_state.load_state(path)
    st["used_concepts"].append(story_state._used_entry(_story(title="Old", concept="old concept"), now))
    story_state.save_state(st, path)
    seeded = story_state.load_state(path)

    def gen(parts=5, used=None, attempt=0):
        return _story(title="Old", concept="old concept")

    st, story, created = story_state.ensure_story(parts=4, generator=gen, path=path, now=now, max_attempts=3)
    assert created is True
    assert story["title"] != "Old"
    assert story["concept"] != "old concept"
    saved = story_state.load_state(path)
    assert saved["current_story"]["title"] == story["title"]
    assert any(e.get("title") == story["title"] for e in saved["used_concepts"])
    assert not story_state.is_repeat(concept=story["concept"], title=story["title"],
                                     state=seeded, now=now, days=60)


def test_advance_part_moves_and_completes_story(tmp_path):
    path = tmp_path / "story_state.json"
    story = _story(parts=2)
    st = {"current_story": story, "used_concepts": []}
    story_state.save_state(st, path)

    st = story_state.advance_part(path=path)
    assert st["current_story"]["part_number"] == 2

    st = story_state.advance_part(path=path)
    assert st["current_story"] is None


def test_part_info_returns_current_part_topic(tmp_path):
    story = _story(parts=3)
    story["part_number"] = 2
    info = story_state.part_info(story)
    assert info["part_number"] == 2
    assert info["total_parts"] == 3
    assert info["topic"] == "Story A part 2"


def test_story_engine_generate_story_normalizes_llm_output():
    def fake_chat(prompt):
        return {
            "title": "Secret Notes",
            "concept": "Two students pass notes.",
            "theme": "courage",
            "characters": ["boy", "girl"],
            "parts_total": 2,
            "parts": [
                {"part": 1, "title": "The First Note", "summary": "He writes a note.", "topic": "first note"},
                {"part": 2, "title": "The Reply", "summary": "She replies.", "topic": "reply"},
            ],
        }

    story = story_engine.generate_story(parts=2, chat_json=fake_chat)
    assert story["title"] == "Secret Notes"
    assert story["parts_total"] == 2
    assert [p["part"] for p in story["parts"]] == [1, 2]


def test_story_engine_fallback_without_llm():
    story = story_engine.generate_story(parts=4, chat_json=lambda p: (_ for _ in ()).throw(RuntimeError("no")))
    assert story["parts_total"] >= 4
    assert len(story["parts"]) == story["parts_total"]


def test_record_story_progress_only_advances_matching_story(tmp_path, monkeypatch):
    from autopost import dm_pipeline

    path = tmp_path / "story_state.json"
    monkeypatch.setattr(story_state, "STATE_FILE", path)
    story = _story(title="Story A", parts=2)
    story_state.save_state({"current_story": story, "used_concepts": []}, path)

    # Explicit-topic build or unmatched story id must not move the story.
    dm_pipeline._record_story_progress(None, ["locker", "note"])
    dm_pipeline._record_story_progress("Other Story", ["locker", "note"])
    assert story_state.load_state(path)["current_story"]["part_number"] == 1

    dm_pipeline._record_story_progress("Story A", ["locker", "note"])
    saved = story_state.load_state(path)["current_story"]
    assert saved["part_number"] == 2
    assert ["locker", "note"] in saved["used_scene_sequences"]