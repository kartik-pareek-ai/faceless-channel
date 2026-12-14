"""Missing or malformed script JSON must fail loudly, and a dead LLM must not stop a video."""
from __future__ import annotations

import json

import pytest

from autopost import dm_pipeline as dm
from autopost import llm


def test_voice_scenes_without_script_json_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        dm.voice_scenes(tmp_path)


def test_resume_build_with_malformed_script_json_raises(tmp_path):
    (tmp_path / "script.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        dm.resume_build(tmp_path)


def test_build_script_falls_back_when_llm_fails(monkeypatch):
    def boom(prompt):
        raise RuntimeError("no LLM key")

    monkeypatch.setattr(dm, "_dm_chat", boom)
    script = dm.build_script("A test topic", style="paper9x16")
    scenes = script["chapters"][0]["scenes"]
    assert scenes
    assert scenes[0]["show"]["t"] == "title"
    assert scenes[-1]["show"]["t"] == "end"
    assert script["title"]


def test_build_script_handles_missing_scenes(monkeypatch):
    monkeypatch.setattr(dm, "_dm_chat", lambda prompt: {"title": "Only a title"})
    script = dm.build_script("topic")
    scenes = script["chapters"][0]["scenes"]
    assert scenes[0]["show"]["t"] == "title"
    assert scenes[-1]["show"]["t"] == "end"


def test_build_script_handles_malformed_json_from_provider(monkeypatch):
    monkeypatch.setattr(dm, "_dm_chat", lambda prompt: {})
    script = dm.build_script("topic")
    assert script["chapters"][0]["scenes"]
    assert script["style"] == "paper9x16"


def test_dm_chat_without_keys_raises(monkeypatch):
    monkeypatch.setattr(llm, "_providers", lambda: [])
    with pytest.raises(RuntimeError):
        dm._dm_chat("hi")


def test_extract_json_rejects_text_without_object():
    with pytest.raises(ValueError):
        llm._extract_json("sorry, no json here")


def test_extract_json_accepts_trailing_text():
    assert llm._extract_json('here {"a": 1} thanks') == {"a": 1}
