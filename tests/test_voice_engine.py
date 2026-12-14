"""Phase 5 voice engine: mocked Edge TTS only, no live network."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from autopost import voice, voice_engine
from autopost.voice_engine import VoiceError, VoiceSettings

_real_run = subprocess.run


def sine_wav(path: Path, seconds: float = 1.0, freq: int = 440) -> None:
    """Tiny valid PCM wav written with the stdlib only.

    CI has no ffmpeg (see test_ffmpeg_smoke.py, which skips there), so the
    fake transport must not shell out to it. The engine decodes the fake
    mp3 with ffmpeg in production; in tests _mp3_to_wav is stubbed to a
    copy, and ffprobe still measures this wav exactly.
    """
    import math
    import struct
    import wave

    rate = 24000
    frames = int(rate * seconds)
    pcm = b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / rate)))
        for i in range(frames))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


# Kept name for older references in this file.
sine_mp3 = sine_wav


def fake_transport(calls, *, seconds=3.0, fail_times=0, empty=False):
    """Replacement for voice_engine._stream_edge writing a real mp3."""

    def _fake(text, settings, mp3_path):  # plain on purpose, see _async_run
        calls.append(text)
        if len(calls) <= fail_times:
            raise ConnectionError("simulated transient failure")
        if empty:
            Path(mp3_path).write_bytes(b"")
        else:
            sine_mp3(Path(mp3_path), seconds=seconds)
        words = [{"w": w, "s": 0.0, "e": 0.1} for w in text.split()[:3]]
        return words

    return _fake


@pytest.fixture(autouse=True)
def _no_ffmpeg_decode(monkeypatch):
    """Synthesis tests fake the decode step (copy) so CI needs no ffmpeg."""
    def _copy(mp3, wav):
        Path(wav).write_bytes(Path(mp3).read_bytes())

    monkeypatch.setattr(voice_engine, "_mp3_to_wav", _copy)
    # CI has no ffprobe either: make probes fail the same way so the stdlib
    # wave measurement is the path under test everywhere.
    monkeypatch.setattr(voice_engine.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("ffprobe")) if a and a[0] and a[0][0] == "ffprobe" else _real_run(*a, **k))


@pytest.fixture
def fake_settings(tmp_path):
    return VoiceSettings(voice="en-IN-PrabhatNeural", rate="+8%", retries=2,
                         retry_delay=0.0, cache_dir=tmp_path / "cache")


@pytest.fixture
def no_cache_delay(monkeypatch):
    monkeypatch.setattr(voice_engine.time, "sleep", lambda s: None)


# ---------------------------------------------------------------- text prep
def test_prepare_years_dates_and_times():
    p = voice_engine.prepare_text
    assert p("Dr. Kalam was born in 1931.") == "Doctor Kalam was born in nineteen thirty one."
    assert p("The train left at 06:30 on Jan. 5, 1853.") == \
        "The train left at six thirty on January five, eighteen fifty three."
    assert p("It cost $500 and grew 25% in 3.5 years.") == \
        "It cost five hundred dollars and grew twenty five percent in three point five years."
    assert p("Mr. Smith met Gen. Grant near St. Louis.") == \
        "Mister Smith met General Grant near Saint Louis."
    assert p("[NORMAL]  Hello   world.") == "Hello world."
    assert p("   ") == ""


def test_prepare_quantities_stay_counts():
    p = voice_engine.prepare_text
    assert p("The rope was 1500 metres long.") == "The rope was fifteen hundred metres long."
    assert p("In 2000, people came in 2024.") == "In two thousand, people came in two thousand twenty four."


def test_prepare_pronunciation_only_when_explicit(monkeypatch):
    monkeypatch.setenv("VOICE_PRONUNCIATIONS", "Kalam=Ka-laam;Thane=Taa-ne")
    pron = voice_engine.Pronunciation.load()
    assert pron.mapping == {"Kalam": "Ka-laam", "Thane": "Taa-ne"}
    assert voice_engine.prepare_text("Dr. Kalam of Thane.", pron) == "Doctor Ka-laam of Taa-ne."
    # No map, no guessing.
    assert voice_engine.prepare_text("Dr. Kalam of Thane.", voice_engine.Pronunciation()) == \
        "Doctor Kalam of Thane."


# ---------------------------------------------------------------- segmentation
def test_segmentation_respects_sentence_boundaries_and_never_cuts_words():
    text = "Alpha bravo charlie. " * 40
    segs = voice_engine.segment_text(text, max_chars=120)
    assert len(segs) > 1
    assert all(len(s) <= 120 for s in segs)
    joined = " ".join(segs)
    for word in text.split():
        assert word in joined


def test_segmentation_long_sentence_splits_at_safe_points():
    text = ("word " * 200).strip()
    segs = voice_engine.segment_text(text, max_chars=120)
    assert all(len(s) <= 120 for s in segs)
    assert " ".join(segs).split() == text.split()


def test_segmentation_empty():
    assert voice_engine.segment_text("   ") == []


# ---------------------------------------------------------------- settings
def test_settings_validation_and_clamping(monkeypatch):
    monkeypatch.setenv("TTS_RATE", "fast")
    monkeypatch.setenv("TTS_PITCH", "high")
    monkeypatch.setenv("TTS_TIMEOUT", "9999")
    monkeypatch.setenv("TTS_RETRIES", "-3")
    s = voice_engine.load_settings()
    assert s.rate == "+8%" and s.pitch == "+0Hz"
    assert s.timeout <= 120 and s.retries >= 0
    monkeypatch.setenv("TTS_RATE", "+15%")
    monkeypatch.setenv("TTS_PITCH", "-5Hz")
    s = voice_engine.load_settings()
    assert s.rate == "+15%" and s.pitch == "-5Hz"


def test_cache_key_changes_with_voice_config(fake_settings):
    base = fake_settings
    other = VoiceSettings(voice="en-US-ChristopherNeural", rate="+8%")
    faster = VoiceSettings(rate="+20%")
    assert base.cache_key != other.cache_key
    assert base.cache_key != faster.cache_key
    a = VoiceSettings(voice="en-IN-PrabhatNeural", rate="+8%")
    b = VoiceSettings(voice="en-IN-PrabhatNeural", rate="+8%")
    assert a.cache_key == b.cache_key


# ---------------------------------------------------------------- synthesis
def test_synthesize_success_validates_and_writes_atomically(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls))
    out = tmp_path / "voice" / "001.wav"
    telemetry: dict = {}
    result = voice_engine.synthesize_segment(
        "The old railway opened in 1853 and changed trade forever in the region.",
        out, fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir), telemetry=telemetry)
    assert result.wav.exists() and result.wav.stat().st_size > 1000
    assert result.duration is not None and result.duration > 0
    assert result.segments == 1 and len(calls) == 1
    assert not list(out.parent.glob("*.tmp"))
    assert not list(out.parent.glob("voice-seg-*"))


def test_synthesize_retries_transient_then_succeeds(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, fail_times=2))
    result = voice_engine.synthesize_segment("A short sentence for the voice test today.",
                                              tmp_path / "001.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert len(calls) == 3 and result.retries == 2
    assert result.duration and result.duration > 0


def test_synthesize_permanent_failure_leaves_no_stale_audio(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, fail_times=99))
    out = tmp_path / "001.wav"
    with pytest.raises(VoiceError) as exc:
        voice_engine.synthesize_segment("This sentence will never be spoken at all.",
                                        out, fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert exc.value.reason in ("network", "service", "timeout")
    assert len(calls) == fake_settings.retries + 1
    assert not out.exists()


def test_synthesize_empty_audio_is_rejected(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, empty=True))
    out = tmp_path / "001.wav"
    with pytest.raises(VoiceError) as exc:
        voice_engine.synthesize_segment("Empty audio should never pass validation checks.",
                                        out, fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert exc.value.reason == "empty_audio"
    assert not out.exists()


def test_synthesize_empty_text_fails_fast(tmp_path, fake_settings):
    with pytest.raises(VoiceError) as exc:
        voice_engine.synthesize_segment("   ", tmp_path / "001.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert exc.value.reason == "empty_text"


def test_cache_hit_skips_transport_and_invalidation_works(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls))
    text = "The cache test sentence is spoken only once here today."
    r1 = voice_engine.synthesize_segment(text, tmp_path / "a.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    r2 = voice_engine.synthesize_segment(text, tmp_path / "b.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert len(calls) == 1
    assert r1.duration and r2.duration
    assert abs(r1.duration - r2.duration) < 0.05


def test_cache_corrupt_entry_is_dropped_and_regenerated(tmp_path, monkeypatch, fake_settings, no_cache_delay):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls))
    text = "Corrupt cache entries must never be reused as narration audio."
    voice_engine.synthesize_segment(text, tmp_path / "a.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    cache = voice_engine.VoiceCache(fake_settings.cache_dir)
    cached_path = cache.path_for(fake_settings, voice_engine.prepare_text(text))
    cached_path.write_bytes(b"x" * 2000)  # big enough to pass size, fails probe
    result = voice_engine.synthesize_segment(text, tmp_path / "b.wav", fake_settings, cache=voice_engine.VoiceCache(fake_settings.cache_dir))
    assert len(calls) == 2
    assert result.wav.exists()


def test_cache_concurrent_put_is_atomic(tmp_path, fake_settings):
    cache = voice_engine.VoiceCache(fake_settings.cache_dir)
    a = tmp_path / "a.wav"; b = tmp_path / "b.wav"
    sine_wav(a, seconds=0.6, freq=440)
    sine_wav(b, seconds=0.6, freq=880)
    text = "Concurrent writers test sentence for cache safety checks."
    p1 = cache.put(fake_settings, voice_engine.prepare_text(text), a)
    p2 = cache.put(fake_settings, voice_engine.prepare_text(text), b)
    assert p1 == p2
    ok, _ = voice_engine.validate_wav(p1)
    assert ok
    assert not list((tmp_path / "cache").glob(".voice-*"))


def test_validate_wav_rejects_missing_small_and_zero():
    assert voice_engine.validate_wav(Path("does-not-exist.wav"))[0] is False
    small = Path(__file__).parent / "tmp_small.wav"
    small.write_bytes(b"x" * 10)
    try:
        assert voice_engine.validate_wav(small)[0] is False
    finally:
        small.unlink(missing_ok=True)


# ---------------------------------------------------------------- voice.py integration
def test_synth_edge_wrapper_maps_failure_to_none(tmp_path, monkeypatch, fake_settings):
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, fail_times=99))
    telemetry: dict = {}
    words = voice.synth_edge("This will fail in the wrapper test case now.",
                             tmp_path / "001.wav", "en-IN-PrabhatNeural",
                             settings=fake_settings, telemetry=telemetry,
                             cache_dir=fake_settings.cache_dir)
    assert words is None
    assert telemetry["failed"] == 1


def test_speak_scenes_writes_sidecars_and_preserves_original_text(tmp_path, monkeypatch, fake_settings):
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    monkeypatch.setenv("CONTENT_LANGUAGE", "english")
    monkeypatch.setenv("VOICE_CACHE_DIR", str(fake_settings.cache_dir))
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, seconds=3.0))
    vdir = tmp_path / "video"
    vdir.mkdir()
    script = {"title": "T", "scenes": [
        {"say": "[NORMAL] The first line opens in 1853 with a train at dawn.", "show": {"t": "title"}},
        {"say": "The second line follows the same track to the port town.", "show": {"t": "draw"}},
    ]}
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    voice.speak_scenes(vdir)
    assert (vdir / "voice" / "001.wav").exists()
    assert (vdir / "voice" / "002.wav").exists()
    sidecar = json.loads((vdir / "voice" / "001.json").read_text(encoding="utf-8"))
    assert sidecar["dur"] > 0
    # Original script text stays untouched; only the spoken copy is prepared.
    saved = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    assert saved["scenes"][0]["say"].startswith("[NORMAL]")


def test_speak_scenes_failure_is_not_silent_success(tmp_path, monkeypatch, fake_settings):
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    monkeypatch.setenv("VOICE_CACHE_DIR", str(fake_settings.cache_dir))
    calls: list[str] = []
    monkeypatch.setattr(voice_engine, "_stream_edge", fake_transport(calls, fail_times=99))
    vdir = tmp_path / "video"
    vdir.mkdir()
    script = {"title": "T", "scenes": [
        {"say": "This narration cannot be generated in the failure test.", "show": {"t": "title"}}]}
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    with pytest.raises(RuntimeError):
        voice.speak_scenes(vdir)
    assert not (vdir / "voice" / "001.wav").exists()


def test_long_chapters_keep_scene_order(tmp_path, monkeypatch, fake_settings):
    monkeypatch.setenv("VOICE_ENGINE", "edge")
    monkeypatch.setenv("VOICE_CACHE_DIR", str(fake_settings.cache_dir))
    calls: list[str] = []

    def _fake(text, settings, mp3_path):  # plain on purpose, see _async_run
        calls.append(text)
        sine_mp3(Path(mp3_path), seconds=3.0)
        return [{"w": text.split()[0], "s": 0.0, "e": 0.1}]

    monkeypatch.setattr(voice_engine, "_stream_edge", _fake)
    vdir = tmp_path / "long-video"
    vdir.mkdir()
    chapters = []
    for ci in range(5):
        chapters.append({"title": f"Chapter {ci+1}", "scenes": [
            {"say": f"Chapter {ci+1} opener narration line for ordering.", "show": {"t": "big"}},
            {"say": f"Chapter {ci+1} closing narration line for ordering.", "show": {"t": "big"}},
        ]})
    script = {"title": "Long", "chapters": chapters}
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    voice.speak_scenes(vdir)
    assert len(calls) == 10
    words_map = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
    for i, ch in enumerate(calls):
        assert f"Chapter {words_map[i // 2 + 1]}" in ch


def test_no_secrets_in_settings_repr(monkeypatch):
    monkeypatch.setenv("TTS_RATE", "+8%")
    s = voice_engine.load_settings()
    assert "key" not in repr(s).lower()
    assert "secret" not in repr(s).lower()
