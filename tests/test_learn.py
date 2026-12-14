"""Weekly style trial: scoring and the failed-trial rule."""
from __future__ import annotations

import json

import pytest

from autopost import dm_pipeline as dm
from autopost import learn


def test_score_scenes_rewards_photos_maps_and_follow():
    good = learn._score_scenes([
        {"say": "Start.", "show": {"t": "map", "image": "a.jpg"}},
        {"say": "The route.", "show": {"t": "journey", "image": "b.jpg"}},
        {"say": "In the year.", "show": {"t": "year"}},
        {"say": "Follow for more.", "show": {"t": "end"}},
    ])
    empty = learn._score_scenes([])
    assert empty == {"score": 0, "photo_scenes": 0, "map_scenes": 0, "reasons": ["empty script"]}
    assert good["score"] > 0
    assert good["has_follow"] is True
    assert good["photo_scenes"] == 2


def test_trial_failure_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(learn, "LEARNINGS_FILE", tmp_path / "learnings.json")
    monkeypatch.setattr(learn, "TRIALS_FILE", tmp_path / "trials.json")

    def boom(*args, **kwargs):
        raise RuntimeError("LLM down")

    monkeypatch.setattr(dm, "build_script", boom)
    with pytest.raises(learn.LearnError):
        learn.run_trial_once()
    assert not (tmp_path / "learnings.json").exists()
    assert not (tmp_path / "trials.json").exists()


def test_trial_success_writes_lessons(tmp_path, monkeypatch):
    monkeypatch.setattr(learn, "LEARNINGS_FILE", tmp_path / "learnings.json")
    monkeypatch.setattr(learn, "TRIALS_FILE", tmp_path / "trials.json")
    script = {"title": "T", "chapters": [{"scenes": [
        {"say": "Start.", "show": {"t": "map", "image": "a.jpg"}},
        {"say": "The route.", "show": {"t": "journey", "image": "b.jpg"}},
        {"say": "Follow for more.", "show": {"t": "end"}},
    ]}]}
    monkeypatch.setattr(dm, "build_script", lambda *a, **k: script)

    lessons = learn.run_trial_once()
    assert lessons["last_trial"]["winner"] in {"atlas9x16", "cartoon9x16"}
    assert lessons["rules_for_next_script"]
    assert (tmp_path / "learnings.json").exists()
    history = json.loads((tmp_path / "trials.json").read_text(encoding="utf-8"))
    assert len(history) == 1
    assert history[0]["winner"] == lessons["last_trial"]["winner"]
