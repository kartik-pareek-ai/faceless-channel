"""Non-repeating story/script generation and old repeated-buffer guards."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from conftest import make_ready_video

from autopost import dm_pipeline, llm, scheduler, story_engine, story_state
from autopost.shorts import director


OLD_STORY = {
    "story_id": "Whispers Between the Lockers",
    "title": "Whispers Between the Lockers",
    "concept": ("A shy boy and an artistic girl discover each other through secret notes, "
                "shared textbooks, and quiet moments in class, the library, and on the street."),
    "topic": ("A shy boy and an artistic girl discover each other through secret notes, "
              "shared textbooks, and quiet moments in class, the library, and on the street."),
    "topics": ["First secret note in the locker", "Sharing a textbook in class"],
    "theme": "romance",
    "characters": ["boy", "girl"],
    "used_at": "2026-12-17T08:44:16.521920+00:00",
}


def _fake_script(title: str, seq: list[str]) -> dict:
    return {
        "title": title,
        "concept": title,
        "chapters": [{"title": "Main", "scenes": [
            {"scene": sid, "say": f"Topic line number {i + 1}.", "show": {"t": "big", "title": title[:30]}}
            for i, sid in enumerate(seq)
        ]}],
    }


def test_story_engine_fallback_gives_fresh_concept_when_llm_fails():
    def boom(prompt):
        raise RuntimeError("rate limit")

    story = story_engine.generate_story(parts=4, used=[OLD_STORY], chat_json=boom, attempt=0)
    assert story["title"] != OLD_STORY["title"]
    assert story["concept"] != OLD_STORY["concept"]
    assert story_state._norm(story["theme"]) != "romance"
    assert story_state._norm(story["title"]) not in story_state._norm(OLD_STORY["title"])
    assert story["mode"] == "topic"
    assert len(story["parts"]) == 4
    assert len({p["topic"] for p in story["parts"]}) >= 3


def test_ensure_story_llm_failure_saves_fresh_concept(tmp_path, monkeypatch):
    path = tmp_path / "story_state.json"
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    st = story_state.load_state(path)
    st["used_concepts"].append(story_state._used_entry({
        "story_id": OLD_STORY["title"], "title": OLD_STORY["title"],
        "concept": OLD_STORY["concept"], "theme": "romance",
        "characters": ["boy", "girl"], "parts": [{"topic": "First secret note in the locker"}],
    }, datetime(2026, 12, 17, tzinfo=timezone.utc)))
    story_state.save_state(st, path)
    seeded = story_state.load_state(path)
    monkeypatch.setattr(llm, "chat_json", lambda prompt: (_ for _ in ()).throw(RuntimeError("429")))

    st, story, created = story_state.ensure_story(parts=4, path=path, now=now)
    assert created is True
    assert story["title"] != OLD_STORY["title"]
    assert story["concept"] != OLD_STORY["concept"]
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["current_story"]["title"] == story["title"]
    assert any(e.get("title") == story["title"] for e in saved["used_concepts"])
    assert not story_state.is_repeat(title=story["title"], concept=story["concept"],
                                     state=seeded, now=now, days=60)


def test_topic_fallback_script_is_not_note_template_and_dialogue_varies(monkeypatch):
    monkeypatch.setattr(director.llm, "chat_json", lambda prompt: (_ for _ in ()).throw(RuntimeError("down")))
    topic = "Canada's $250b FDI to India: investment flow map"

    first = director.build_script(topic, topic_mode=True, variation_seed=0)
    seq1 = director.scene_sequence(first)
    assert seq1 and set(seq1) <= set(director.TOPIC_SCENE_IDS)
    assert not (set(seq1) & {"locker", "note", "class", "textbook", "library", "book"})
    assert "canada" in first["title"].lower()
    says1 = " ".join(sc["say"] for sc in first["chapters"][0]["scenes"])
    assert "Canada" in says1 or "FDI" in says1
    assert "locker" not in says1.lower() and "note" not in says1.lower()

    second = director.build_script(
        topic, topic_mode=True, variation_seed=1,
        avoid_titles=[first["title"]], avoid_scene_sequences=[seq1],
    )
    seq2 = director.scene_sequence(second)
    assert second["title"] != first["title"]
    assert seq2 != seq1
    says2 = " ".join(sc["say"] for sc in second["chapters"][0]["scenes"])
    assert says2 != says1


def test_build_falls_back_to_topic_script_without_note_template(tmp_path, monkeypatch):
    videos = tmp_path / "videos"
    ready = tmp_path / "ready"
    videos.mkdir()
    ready.mkdir()
    monkeypatch.setattr(dm_pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(dm_pipeline, "VIDEOS", videos)
    monkeypatch.setattr(dm_pipeline, "READY", ready)
    monkeypatch.setattr(story_state, "ensure_story",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("story failed")))
    monkeypatch.setattr("autopost.research.pick_topic",
                        lambda: "Canada's $250b FDI to India: investment flow map")
    monkeypatch.setattr("autopost.research_engine.gather_research",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(llm, "chat_json", lambda prompt: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(dm_pipeline, "_direct_visuals", lambda script, topic: script)
    monkeypatch.setattr(dm_pipeline, "_record_day_lessons", lambda *a, **k: None)
    monkeypatch.setattr(dm_pipeline, "_record_design_ideas", lambda *a, **k: None)
    monkeypatch.setattr(dm_pipeline, "voice_scenes",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop before render")))

    result = dm_pipeline.build()
    assert result.get("pending") is True
    scripts = list(videos.glob("*/script.json"))
    assert len(scripts) == 1
    script = json.loads(scripts[0].read_text(encoding="utf-8"))
    assert "canada" in script["title"].lower()
    sids = director.scene_sequence(script)
    assert sids and set(sids) <= set(director.TOPIC_SCENE_IDS)
    assert not (set(sids) & {"locker", "note", "class", "textbook", "library"})
    narration = " ".join(sc.get("say", "") for sc in script["chapters"][0]["scenes"]).lower()
    assert "canada" in narration or "fdi" in narration
    assert "locker" not in narration


def test_duplicate_title_or_scene_sequence_is_regenerated(monkeypatch):
    history = {"titles": {"Duplicate Title"}, "slugs": set(), "concepts": set(),
               "sequences": {("hana_city", "tally", "hana_phone")}}
    monkeypatch.setattr(dm_pipeline, "_script_history", lambda: history)
    calls = []

    def fake_build(topic, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return _fake_script("Duplicate Title", ["hana_clouds", "hana_crowd", "hana_face"])
        if len(calls) == 2:
            return _fake_script("Fresh Title", ["hana_city", "tally", "hana_phone"])
        return _fake_script("Another Fresh Title", ["hana_phone", "twist", "hana_end"])

    monkeypatch.setattr(dm_pipeline, "build_script", fake_build)
    script = dm_pipeline._generate_script("A new topic", "paper9x16", "", topic_mode=True)
    assert script["title"] == "Another Fresh Title"
    assert len(calls) == 3
    assert calls[1]["avoid_titles"] and "Duplicate Title" in calls[1]["avoid_titles"]


def test_duplicate_guard_raises_when_every_candidate_repeats(monkeypatch):
    history = {"titles": {"Same Title"}, "slugs": set(), "concepts": set(), "sequences": set()}
    monkeypatch.setattr(dm_pipeline, "_script_history", lambda: history)
    monkeypatch.setattr(dm_pipeline, "build_script",
                        lambda topic, **kwargs: _fake_script("Same Title", ["hana_city", "tally"]))
    with pytest.raises(RuntimeError, match="non-duplicate"):
        dm_pipeline._generate_script("A topic", "paper9x16", "", topic_mode=True)


def test_old_repeated_note_videos_are_purged_but_pending_retry_is_kept(buffer):
    poster = "secret-notes-and-library-meetings-20261219-115153"
    make_ready_video(buffer, poster, title="Secret Notes and Library Meetings",
                     posted={"youtube": "YT123"})
    make_ready_video(buffer, "notes-between-classes-20261218-100000", title="Notes Between Classes")
    make_ready_video(buffer, "a-note-between-classes-20261218-143433", title="A Note Between Classes")
    make_ready_video(buffer, "canada-fdi-map-20261220-120000", title="Canada FDI Map")
    for i, folder in enumerate(sorted((buffer / "ready").iterdir())):
        stamp = time.time() + i
        os.utime(folder, (stamp, stamp))

    state_before = buffer / "buffer_state.json"
    state_before.write_text(json.dumps({"last_upload_day": "2026-12-20",
                                        "last_upload_slug": poster,
                                        "fail_day": "2026-12-20",
                                        "fail_platforms": ["instagram"]}), encoding="utf-8")
    before = state_before.read_text(encoding="utf-8")

    removed = scheduler._purge_repeated_buffer()
    assert removed == 2
    assert (buffer / "ready" / poster).exists()
    assert (buffer / "ready" / "canada-fdi-map-20261220-120000").exists()
    assert not (buffer / "ready" / "notes-between-classes-20261218-100000").exists()
    assert not (buffer / "ready" / "a-note-between-classes-20261218-143433").exists()

    slugs = [m["slug"] for m in scheduler.ready_videos()]
    assert poster in slugs                                  # pending Instagram retry stays
    assert "canada-fdi-map-20261220-120000" in slugs
    assert "notes-between-classes-20261218-100000" not in slugs
    assert state_before.read_text(encoding="utf-8") == before


def test_ready_videos_skips_duplicate_title_and_scene_sequence(buffer):
    post = {}
    make_ready_video(buffer, "first-video", title="Same Title", posted=post)
    make_ready_video(buffer, "second-video", title="Same Title", posted=post)
    for i, folder in enumerate(sorted((buffer / "ready").iterdir())):
        stamp = time.time() + i
        os.utime(folder, (stamp, stamp))
    slugs = [m["slug"] for m in scheduler.ready_videos()]
    assert slugs == ["first-video"]

    # Same scene sequence, different title -> also rejected.
    make_ready_video(buffer, "third-video", title="Different Title", posted=post)
    meta_path = buffer / "ready" / "third-video" / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["scene_sequence"] = ["hana_city", "tally"]
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    meta1_path = buffer / "ready" / "first-video" / "meta.json"
    meta1 = json.loads(meta1_path.read_text(encoding="utf-8"))
    meta1["scene_sequence"] = ["hana_city", "tally"]
    meta1_path.write_text(json.dumps(meta1), encoding="utf-8")
    slugs = [m["slug"] for m in scheduler.ready_videos()]
    assert "third-video" not in slugs
