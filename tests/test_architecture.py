"""The Shorts and long-video systems stay separate, and keep their own specs."""
from __future__ import annotations

import inspect

import pytest

from autopost import dm_pipeline, edge_voice, long_video, pacing, render_spec, scene_schema, voice
from autopost.longform import director as long_director
from autopost.longform import pacing as long_pacing
from autopost.longform import render as long_render
from autopost.shorts import director as shorts_director
from autopost.shorts import pacing as shorts_pacing


def test_render_specs_stay_separate():
    assert (render_spec.SHORTS.width, render_spec.SHORTS.height) == (1080, 1920)
    assert (render_spec.LONG_FORM.width, render_spec.LONG_FORM.height) == (1920, 1080)
    assert render_spec.SHORTS.captions is True
    assert render_spec.LONG_FORM.captions is False
    assert render_spec.SHORTS.orientation == "vertical"
    assert render_spec.LONG_FORM.orientation == "landscape"


def test_validate_output_rejects_a_missing_file(tmp_path):
    with pytest.raises(render_spec.OutputError):
        render_spec.validate_output(tmp_path / "nope.mp4", render_spec.SHORTS,
                                    probe_video=False)


def test_validate_output_rejects_an_empty_file(tmp_path):
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(render_spec.OutputError):
        render_spec.validate_output(empty, render_spec.LONG_FORM, probe_video=False)


def test_validate_output_accepts_a_finished_file(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"\x00" * 32)
    assert render_spec.validate_output(video, render_spec.LONG_FORM,
                                       probe_video=False) == video


def test_pacing_defaults_keep_the_old_numbers():
    assert pacing.from_script({}).as_dict() == {"lead": 0.32, "pause": 0.42,
                                                "min_scene": 2.6}


def test_pacing_is_read_from_the_script():
    pace = pacing.from_script({"pacing": {"lead": 0.5, "pause": 0.1, "min_scene": 3}})
    assert (pace.lead, pace.pause, pace.min_scene) == (0.5, 0.1, 3.0)


def test_pacing_bad_values_fall_back_to_the_defaults():
    pace = pacing.from_script({"pacing": {"lead": "x", "pause": -1}})
    assert (pace.lead, pace.pause) == (0.32, 0.42)


def test_each_system_owns_its_pacing():
    assert shorts_pacing.SHORTS_PACING is not long_pacing.LONG_PACING
    assert shorts_pacing.MAX_SCENES == 9
    assert long_pacing.CHAPTERS == 5


def test_scene_schema_caps_shorts_and_keeps_every_chapter_scene():
    raw = [{"say": f"line {i}", "show": {"t": "big"}} for i in range(12)]
    assert len(scene_schema.normalise_scenes(raw, "topic")) == 9
    chapters = scene_schema.normalise_scenes(raw, "topic", limit=None,
                                             force_first_title=False)
    assert len(chapters) == 12
    assert chapters[0]["show"]["t"] == "big"


def test_long_director_does_not_import_the_shorts_system():
    for module in (long_director, long_pacing, long_render):
        source = inspect.getsource(module)
        assert "dm_pipeline" not in source
        assert "from ..shorts" not in source
        assert "autopost.shorts" not in source


def test_each_system_has_its_own_visual_prompt():
    assert shorts_director.VISUAL_PROMPT != long_director.VISUAL_PROMPT
    assert "LANDSCAPE" in long_director.VISUAL_PROMPT
    assert "vertical short" in shorts_director.VISUAL_PROMPT


def test_short_script_carries_shorts_pacing(monkeypatch):
    monkeypatch.setattr(shorts_director.llm, "chat_json", lambda prompt: {
        "title": "A short",
        "hook": "A hook",
        "tags": ["history"],
        "scenes": [{"say": f"line {i}", "show": {"t": "draw", "icons": ["ship"]}}
                   for i in range(7)],
    })
    script = shorts_director.build_script("A topic")
    assert script["style"] == "paper9x16"
    assert script["pacing"] == shorts_pacing.SHORTS_PACING.as_dict()
    assert len(script["chapters"][0]["scenes"]) == 5          # inkreel romantic scenes, 4-5 per part


def test_long_script_carries_long_pacing(monkeypatch):
    monkeypatch.setattr(long_director.llm, "chat_json", lambda prompt: {
        "scenes": [{"say": f"line {i}", "show": {"t": "big"}} for i in range(12)]
    })
    monkeypatch.setattr(long_director.llm, "chat_any", lambda prompt: "{}")
    script = long_director.build_script("A topic")
    assert script["style"] == "paper16x9"
    assert script["pacing"] == long_pacing.LONG_PACING.as_dict()
    assert len(script["chapters"]) == long_pacing.CHAPTERS


def test_old_module_names_still_work():
    assert dm_pipeline.voice_scenes is edge_voice.build
    assert dm_pipeline.voice_engine is voice.engine
    assert dm_pipeline._normalise_paper_scenes is scene_schema.normalise_scenes
    assert long_video.build_long_script is long_director.build_script
    assert long_video._direct_long_visuals is long_director.direct_visuals
    assert callable(long_video.build_mp4)
