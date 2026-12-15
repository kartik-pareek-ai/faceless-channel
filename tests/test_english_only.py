"""Strict English-only enforcement across Shorts and Long-form."""
from __future__ import annotations

import hashlib
import pytest

from autopost import config, dm_pipeline, language_policy as lp, llm, long_video, voice, voice_engine
from autopost.longform import director as long_director
from autopost.quality_engine.gate import QualityGateError, assert_publishable


def _valid_meta():
    return {
        "video_id": "vid", "profile": "shorts", "evaluated_at": "2026-12-14T00:00:00Z",
        "evaluator_version": "1", "overall_status": "PASS",
        "checks": [{"check_id": "x", "status": "pass", "severity": "informational"}],
        "critical_failures": [],
        "metadata": {"artifact_fingerprint": "fp",
                     "build_generation_sha256": hashlib.sha256(b"gen").hexdigest()},
    }


FULL = dict(expected_profile="shorts", expected_video_id="vid",
            expected_fingerprint="fp", expected_generation="gen")


def test_policy_voice_and_engine_are_fixed(monkeypatch):
    monkeypatch.setenv("CONTENT_LANGUAGE", "hindi")
    monkeypatch.setenv("VOICE_ENGINE", "dhvani")
    monkeypatch.setenv("TTS_VOICE", "hi-IN-MadhurNeural")
    assert config.language() == "english"
    assert config.hindi_mode() is False
    assert config.voice() == "en-IN-PrabhatNeural"
    assert voice.engine() == "edge"
    assert voice_engine.load_settings().voice == "en-IN-PrabhatNeural"
    assert lp.voice() == "en-IN-PrabhatNeural" and lp.engine() == "edge"


def test_proper_nouns_urls_and_tech_terms_stay_valid():
    text = "Chandrayaan-3 by ISRO landed in India. See https://isro.gov.in/path?q=1 API v2"
    assert lp.find_non_english(text) == []
    assert lp.is_valid_english_text(text)


@pytest.mark.parametrize("text", [
    "यह हिंदी वाक्य है।",
    "Follow for more stories — कल फिर मिलेंगे।",
    "Title in Devanagari: भारत की कहानी",
])
def test_non_english_sentences_flagged(text):
    assert lp.find_non_english(text)
    assert not lp.is_valid_english_text(text)


def test_violations_found_inside_nested_script():
    script = {"title": "Ok title", "chapters": [
        {"title": "PART 1", "scenes": [{"say": "All good."},
                                       {"say": "यह गलत है।"}]}]}
    bad = lp.violations_in(script)
    assert bad and "chapters[0].scenes[1].say" in bad[0][0]
    with pytest.raises(ValueError, match="not English-only"):
        lp.assert_english_only(script)


def test_research_evidence_block_is_not_generated_content():
    # Regression (run 49427198288): raw Wikipedia source dumps inside the
    # research block carry language menus in native scripts and flagged
    # every Long build, while narration, titles and on-screen text were
    # clean English. The research block is internal evidence: never
    # spoken, shown or published, so it is outside this check.
    script = {"title": "Ok title",
              "chapters": [{"title": "PART 1", "scenes": [{"say": "All good."}]}],
              "research": {"sources": [{"text": "311 languages\nАԥсшәа\nالعربية\nঅসমীয়া"}]}}
    assert lp.violations_in(script) == []
    # The same text in generated content still fails.
    script["chapters"][0]["scenes"][0]["say"] = "अंगिका"
    assert lp.violations_in(script)
    # And a research block nested anywhere is skipped too.
    script["chapters"][0]["scenes"][0]["say"] = "All good."
    script["chapters"][0]["research"] = {"text": "العربية"}
    assert lp.violations_in(script) == []


def test_llm_system_prompt_is_english_only():
    assert "English only" in llm.SYSTEM
    assert "Devanagari" not in llm.SYSTEM
    assert "Hinglish text-on-screen" not in llm.PROMPT_TEMPLATE


def test_longform_generation_prompt_is_english_only():
    prompt = long_director.en_prompt(long_director.CHAPTER_PROMPT)
    assert "IN ENGLISH" in prompt
    assert "HINDI" not in prompt.upper()
    assert "Devanagari" not in prompt
    assert not lp.find_non_english(prompt)
    assert "Do not add emotion tags" in prompt


def test_gate_rejects_non_english_metadata_when_on():
    report = _valid_meta()
    report["metadata"]["caption"] = "यह कैप्शन है।"
    with pytest.raises(QualityGateError, match="not English-only"):
        assert_publishable(report, env={"QUALITY_GATE": "1"}, **FULL)
    # Gate off: unchanged behaviour (returns, validates nothing).
    assert assert_publishable(report, env={"QUALITY_GATE": "0"}, **FULL) is None


def test_long_fallback_script_is_english_only(offline_long=None, monkeypatch=None):
    # Uses the real builder with LLM down (fixture-free monkeypatch here).
    import autopost.longform.director as ld

    def _down(prompt):
        raise RuntimeError("offline")

    old = llm.chat_any
    llm.chat_any = _down
    try:
        script = long_video.build_long_script("How the internet reached India")
    finally:
        llm.chat_any = old
    assert lp.violations_in(script) == []
    assert script["voice_engine"] == "edge"
    assert script["voice"] == "en-IN-PrabhatNeural"
    for ch in script["chapters"]:
        for sc in ch["scenes"]:
            assert lp.is_valid_english_text(sc.get("say") or "")


def test_demo_script_is_english(  ):
    demo = long_video.DEMO_SCRIPT
    assert lp.violations_in(demo) == []
    assert demo["voice_engine"] == "edge"
    assert demo["voice"] == "en-IN-PrabhatNeural"


def test_no_hindi_voice_string_in_production_modules():
    """No module may select a Hindi voice in production code.

    The legacy clone helpers in voice.py (never called by speak_scenes)
    are the only allowed remnant; everything else must be clean.
    """
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "autopost"
    bad = []
    for p in root.rglob("*.py"):
        if "dhvani" in p.parts or p.name in ("language_policy.py", "voice.py"):
            continue
        text = p.read_text(encoding="utf-8")
        if "hi-IN-" in text or '"dhvani"' in text:
            bad.append(p.name)
    assert bad == []
    # speak_scenes itself must not reference the clone path.
    src = (root / "voice.py").read_text(encoding="utf-8")
    body = src.split("def speak_scenes", 1)[1]
    assert "synth_dhvani" not in body and "synth_kitten" not in body


def test_dm_voice_engine_helper_is_always_edge(monkeypatch):
    monkeypatch.setenv("VOICE_ENGINE", "dhvani")
    monkeypatch.setenv("CONTENT_LANGUAGE", "hindi")
    assert dm_pipeline.voice_engine() == "edge"
