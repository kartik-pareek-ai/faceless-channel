"""Long-video script metadata must match the engine that really speaks."""
from __future__ import annotations

import pytest

from autopost import config, dm_pipeline, llm, long_video


@pytest.fixture
def offline_llm(monkeypatch):
    """No LLM calls: every chapter falls back to the built-in scenes."""
    def _down(prompt):
        raise RuntimeError("llm is offline in tests")

    monkeypatch.setattr(llm, "chat_any", _down)


def test_edge_config_metadata_matches_engine(monkeypatch, offline_llm):
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    monkeypatch.setenv("CONTENT_LANGUAGE", "english")
    monkeypatch.delenv("TTS_VOICE", raising=False)
    script = long_video.build_long_script("A test topic")
    assert dm_pipeline.voice_engine() == "edge"
    assert script["voice_engine"] == "edge"
    assert script["voice"] == config.voice()
    assert script["voice"] == "en-IN-PrabhatNeural"


def test_dhvani_settings_still_produce_english_edge(monkeypatch, offline_llm):
    # English-only policy (language_policy): even with the old Dhvani/
    # Hindi settings present, production voice stays Edge English.
    monkeypatch.setenv("VOICE_ENGINE", "dhvani")
    monkeypatch.setenv("CONTENT_LANGUAGE", "hindi")
    script = long_video.build_long_script("A test topic")
    assert dm_pipeline.voice_engine() == "edge"
    assert script["voice_engine"] == "edge"
    assert script["voice"] == "en-IN-PrabhatNeural"


@pytest.mark.parametrize("raw", ["edge", "EDGE", "dhvani", "", "bunty"])
def test_voice_engine_helper_is_always_edge(monkeypatch, raw):
    # Any VOICE_ENGINE value is ignored; Edge English is the only engine.
    monkeypatch.setenv("VOICE_ENGINE", raw)
    assert dm_pipeline.voice_engine() == "edge"


def test_demo_script_metadata_uses_the_real_engine(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    written = {}

    def fake_voice(vdir):
        written["script"] = (vdir / "script.json").read_text(encoding="utf-8")

    monkeypatch.setattr(long_video, "voice_long", fake_voice)
    monkeypatch.setattr(long_video, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(long_video, "build_mp4",
                        lambda vdir, out_name=None: vdir / (out_name or "demo.mp4"))
    result = long_video.build_demo(upload=False)
    import json
    script = json.loads(written["script"])
    assert script["voice_engine"] == dm_pipeline.voice_engine() == "edge"
    assert script["voice"] == config.voice()
    assert result["slug"].startswith("demo-long-")
