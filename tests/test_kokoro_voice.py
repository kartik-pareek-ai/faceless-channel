"""Free Kokoro TTS (af_heart) voice tests: mocked pipeline, no network/model."""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np
import pytest

from autopost import edge_voice, kokoro_voice, scheduler, voice


def _sine(seconds: float = 0.4, freq: int = 440, sr: int = 24000) -> np.ndarray:
    t = np.arange(int(sr * seconds), dtype=np.float32) / sr
    return (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def fake_pipeline(calls: list[dict], seconds: float = 0.4):
    def _pipe(text, voice=None, speed=None):  # plain generator, like KPipeline
        calls.append({"text": text, "voice": voice, "speed": speed})
        yield ("", "", _sine(seconds))

    return _pipe


@pytest.fixture(autouse=True)
def _kokoro_env(monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_ENGINE", "kokoro")
    monkeypatch.setenv("VOICE_CACHE_DIR", str(tmp_path / "voice_cache"))


def test_kokoro_defaults_are_free_english_af_heart():
    assert kokoro_voice.VOICE == "af_heart"
    assert kokoro_voice.LANG_CODE == "a"
    assert kokoro_voice.SAMPLE_RATE == 24000


def test_speed_varies_by_mood_and_stays_in_band():
    normal = kokoro_voice.speed_for("normal", 0.95)
    excited = kokoro_voice.speed_for("excited", 0.95)
    sad = kokoro_voice.speed_for("sad", 0.95)
    whisper = kokoro_voice.speed_for("whisper", 0.95)
    assert excited > normal > sad
    assert whisper <= sad
    for mood in ("normal", "excited", "sad", "whisper", "shout", "unknown"):
        for base in (0.5, 0.95, 1.4):
            speed = kokoro_voice.speed_for(mood, base)
            assert 0.90 <= speed <= 1.05


def test_contractions_are_natural_and_numbers_stay_words():
    text = kokoro_voice.prepare_kokoro_text(
        "I am sure you do not know. It is fine, we will go.")
    assert "I'm sure you don't know." in text
    assert "It's fine, we'll go." in text
    numbered = kokoro_voice.prepare_kokoro_text("At 06:30 he had $5, do not wait.")
    assert "six thirty" in numbered and "don't" in numbered


def test_chunks_pause_on_commas_and_ellipsis_in_order():
    chunks = kokoro_voice.split_with_pauses("I'm sure, you don't know... It's fine.")
    texts = [c[0] for c in chunks]
    assert texts == ["I'm sure,", "you don't know...", "It's fine."]
    pauses = [c[1] for c in chunks]
    assert pauses[0] == pytest.approx(kokoro_voice.PAUSE_COMMA)
    assert pauses[1] == pytest.approx(kokoro_voice.PAUSE_ELLIPSIS)
    assert pauses[2] == 0.0


def test_synthesize_writes_24k_mono_wav_with_pauses(tmp_path):
    calls: list[dict] = []
    out = tmp_path / "001.wav"
    dur = kokoro_voice.synthesize(
        "I am sure, you do not know... It is fine.", out,
        emotion="normal", base_speed=0.95, pipeline=fake_pipeline(calls))
    assert out.exists() and out.stat().st_size > 1000
    assert [c["text"] for c in calls] == ["I'm sure,", "you don't know...", "It's fine."]
    assert all(c["voice"] == "af_heart" for c in calls)
    assert all(0.9 <= c["speed"] <= 1.05 for c in calls)
    with wave.open(str(out), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        assert wf.getsampwidth() == 2
        frames = wf.getnframes()
        wf.rewind()
        pcm = np.frombuffer(wf.readframes(frames), dtype="<i2")
    assert dur == pytest.approx(frames / 24000, abs=0.01)
    # 3 chunks * 0.4s audio + comma pause 0.10 + ellipsis pause 0.32
    assert dur == pytest.approx(1.62, abs=0.06)
    # There is a real silent gap between chunks.
    assert np.any(pcm == 0)


def test_synthesize_rejects_empty_text(tmp_path):
    with pytest.raises(RuntimeError):
        kokoro_voice.synthesize("   ", tmp_path / "x.wav", pipeline=fake_pipeline([]))


def test_edge_voice_build_uses_kokoro_and_resumes(tmp_path, monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(kokoro_voice, "get_pipeline", lambda: fake_pipeline(calls))
    vdir = tmp_path / "video"
    vdir.mkdir()
    script = {"title": "T", "speed": 0.95, "scenes": [
        {"say": "[SAD] I am sure she does not know.", "show": {"t": "big"}},
        {"say": "He waited near the library door.", "show": {"t": "big"}},
    ]}
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    edge_voice.build(vdir)
    wav = vdir / "voice" / "001.wav"
    js = json.loads((vdir / "voice" / "001.json").read_text(encoding="utf-8"))
    stamp = (vdir / "voice" / "001.txt").read_text(encoding="utf-8")
    assert wav.exists() and js["dur"] > 0 and js["words"]
    assert stamp.startswith("kokoro:af_heart|")
    assert calls and all(c["voice"] == "af_heart" for c in calls)
    assert any(c["text"] == "I'm sure she doesn't know." for c in calls)
    sad_speed = next(c["speed"] for c in calls if "doesn't" in c["text"])
    normal_speed = next(c["speed"] for c in calls if "library" in c["text"])
    assert sad_speed < normal_speed
    before = len(calls)
    edge_voice.build(vdir)  # resume: same Kokoro voice is not regenerated
    assert len(calls) == before
    # An old edge-voice stamp is replaced with the new Kokoro voice.
    (vdir / "voice" / "001.txt").write_text("en-IN-PrabhatNeural|old", encoding="utf-8")
    edge_voice.build(vdir)
    assert (vdir / "voice" / "001.txt").read_text(encoding="utf-8").startswith("kokoro:af_heart|")


def test_edge_voice_falls_back_to_edge_only_on_kokoro_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(kokoro_voice, "synthesize_cached",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("model down")))
    dur = 1.0

    def _fake_edge(sid, clean_text, emotion, out_dir, tmp, speed):
        out_dir.mkdir(parents=True, exist_ok=True)
        kokoro_voice._write_wav(out_dir / f"{sid}.wav", _sine(0.5), 24000)
        return [{"w": "Hi", "s": 0.0, "e": 0.5}], dur

    monkeypatch.setattr(edge_voice, "_edge_scene", _fake_edge)
    vdir = tmp_path / "video"
    vdir.mkdir()
    (vdir / "script.json").write_text(json.dumps({
        "title": "T", "scenes": [{"say": "Hello there.", "show": {"t": "big"}}],
    }), encoding="utf-8")
    edge_voice.build(vdir)
    assert (vdir / "voice" / "001.wav").exists()
    assert (vdir / "voice" / "001.txt").read_text(encoding="utf-8").startswith("en-IN-PrabhatNeural|")


def test_longform_speak_scenes_uses_kokoro(tmp_path, monkeypatch):
    written: list[str] = []

    def _fake_synth(text, out_wav, emotion="normal", base_speed=0.95, **kwargs):
        kokoro_voice._write_wav(Path(out_wav), _sine(0.6), 24000)
        written.append(text)
        return 0.6

    monkeypatch.setattr(kokoro_voice, "synthesize_cached", _fake_synth)
    vdir = tmp_path / "long"
    vdir.mkdir()
    script = {"title": "L", "scenes": [
        {"say": "The first line is short.", "show": {"t": "big"}}]}
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    voice.speak_scenes(vdir)
    assert (vdir / "voice" / "001.wav").exists()
    sidecar = json.loads((vdir / "voice" / "001.json").read_text(encoding="utf-8"))
    assert sidecar["dur"] == pytest.approx(0.6, abs=0.05)
    assert sidecar["words"]
    assert (vdir / "voice" / "001.txt").read_text(encoding="utf-8").startswith("kokoro:af_heart|")


def test_scheduler_rebuilds_old_edge_parts_and_purges_failed(tmp_path, monkeypatch):
    ready = tmp_path / "ready"
    videos = tmp_path / "videos"
    ready.mkdir()
    videos.mkdir()
    monkeypatch.setattr(scheduler, "ROOT", tmp_path)
    monkeypatch.setattr(scheduler, "READY", ready)
    monkeypatch.setattr(scheduler, "VIDEOS_DIR", videos)
    monkeypatch.setattr(scheduler, "POSTED_LOG", tmp_path / "posted_log.json")
    metas = []
    for slug in ("good-part", "bad-part"):
        d = ready / slug
        d.mkdir()
        (d / "script.json").write_text("{}", encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({"slug": slug, "voice_engine": "edge"}), encoding="utf-8")
        metas.append({"slug": slug, "voice_engine": "edge", "_ready_dir": str(d)})
    monkeypatch.setattr(scheduler, "pending_videos", lambda: metas)
    rebuilt: list[str] = []

    def _fake_rebuild(folder):
        if Path(folder).name == "bad-part":
            raise RuntimeError("render fail")
        rebuilt.append(Path(folder).name)
        return {"slug": "good-part", "voice_engine": "kokoro"}

    monkeypatch.setattr(scheduler.dm_pipeline, "rebuild_ready_part", _fake_rebuild)
    assert scheduler._rebuild_legacy_voice_parts() == 1
    assert rebuilt == ["good-part"]
    assert not (ready / "bad-part").exists()  # old unused edge part removed
    assert (ready / "good-part").exists()
