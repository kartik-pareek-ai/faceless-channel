"""Weekly style trial: scoring and the failed-trial rule."""
from __future__ import annotations

import json

import pytest

from autopost import learn
from autopost.shorts import director as sd


def test_score_scenes_rewards_scenes_quotes_and_follow():
    good = learn._score_scenes([
        {"scene": "locker", "say": "He opened his locker and a note fell out."},
        {"scene": "note", "say": "She wrote meet me at the library.", "quote": "Meet me at the library."},
        {"scene": "class", "say": "They sat apart in class."},
        {"scene": "street", "say": "He ran to catch up next morning."},
    ])
    empty = learn._score_scenes([])
    assert empty == {"score": 0, "reasons": ["empty script"]}
    assert good["score"] > 0
    assert good["scene_count"] == 4
    assert good["written_scenes"] == 1
    assert good["quoted_scenes"] == 1


def test_trial_failure_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(learn, "LEARNINGS_FILE", tmp_path / "learnings.json")
    monkeypatch.setattr(learn, "TRIALS_FILE", tmp_path / "trials.json")

    def boom(*args, **kwargs):
        raise RuntimeError("LLM down")

    monkeypatch.setattr(sd, "build_script", boom)
    with pytest.raises(learn.LearnError):
        learn.run_trial_once()
    assert not (tmp_path / "learnings.json").exists()
    assert not (tmp_path / "trials.json").exists()


def test_trial_success_writes_lessons(tmp_path, monkeypatch):
    monkeypatch.setattr(learn, "LEARNINGS_FILE", tmp_path / "learnings.json")
    monkeypatch.setattr(learn, "TRIALS_FILE", tmp_path / "trials.json")
    script = {"title": "T", "scenes": [
        {"scene": "locker", "say": "He opened his locker and a note fell out."},
        {"scene": "note", "say": "She wrote meet me at the library.", "quote": "Meet me at the library."},
        {"scene": "class", "say": "They sat apart in class."},
        {"scene": "street", "say": "He ran to catch up next morning."},
    ]}
    monkeypatch.setattr(sd, "build_script", lambda *a, **k: script)

    lessons = learn.run_trial_once()
    assert lessons["last_trial"]["winner"] == "inkreel"
    assert lessons["rules_for_next_script"]
    assert (tmp_path / "learnings.json").exists()
    history = json.loads((tmp_path / "trials.json").read_text(encoding="utf-8"))
    assert len(history) == 1
