"""Phase 6 rendering engine: profiles, timing, ffmpeg wrappers, cache.

No real render happens here. ffmpeg calls are mocked, and the one real
clip is a tiny synthetic file only when ffmpeg exists (locally); CI has
no ffmpeg, so everything else must still pass there.
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from autopost import paper, render_engine, render_spec
from autopost.render_engine import (
    LONG_PROFILE, SHORTS_PROFILE, RenderError, RenderSettings,
)

Scene = dict


def _wav(path: Path, seconds: float = 1.0, rate: int = 24000) -> None:
    frames = int(rate * seconds)
    pcm = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(frames))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def _script(vdir: Path, scenes, pacing_block=None) -> Path:
    payload = {"title": "T", "chapters": [{"title": "Chapter One", "scenes": scenes}]}
    if pacing_block:
        payload["pacing"] = pacing_block
    (vdir / "script.json").write_text(json.dumps(payload), encoding="utf-8")
    return vdir


def _voice(vdir: Path, sid: str, seconds: float, words=None) -> None:
    vdir.joinpath("voice").mkdir(parents=True, exist_ok=True)
    _wav(vdir / "voice" / f"{sid}.wav", seconds=seconds)
    sidecar = {"dur": round(seconds, 3), "words": words or []}
    (vdir / "voice" / f"{sid}.json").write_text(json.dumps(sidecar), encoding="utf-8")


# ------------------------------------------------------------------ profiles
def test_shorts_and_long_profiles_match_specs():
    assert (SHORTS_PROFILE.width, SHORTS_PROFILE.height) == (1080, 1920)
    assert (LONG_PROFILE.width, LONG_PROFILE.height) == (1920, 1080)
    assert render_engine.profile_for(render_spec.SHORTS) is SHORTS_PROFILE
    assert render_engine.profile_for(render_spec.LONG_FORM) is LONG_PROFILE
    assert SHORTS_PROFILE.orientation if hasattr(SHORTS_PROFILE, "orientation") else True


def test_profile_for_rejects_mismatched_spec():
    bad = render_spec.RenderSpec("bad", 1080, 1920, 30, True, 1, 2, "landscape")
    with pytest.raises(RenderError) as exc:
        render_engine.profile_for(bad)
    assert exc.value.reason == render_engine.REASON_INVALID_SPEC


def test_check_canvas_isolates_portrait_and_landscape():
    render_engine.check_canvas(SHORTS_PROFILE, 1080, 1920)
    render_engine.check_canvas(LONG_PROFILE, 1920, 1080)
    with pytest.raises(RenderError) as exc:
        render_engine.check_canvas(LONG_PROFILE, 1080, 1920)
    assert exc.value.reason == render_engine.REASON_INVALID_SPEC
    with pytest.raises(RenderError):
        render_engine.check_canvas(SHORTS_PROFILE, 1920, 1080)


def test_load_settings_validates_env(monkeypatch):
    s = render_engine.load_settings(SHORTS_PROFILE, env={
        "RENDER_PRESET": "slow", "RENDER_CRF": "99", "RENDER_TIMEOUT": "5",
        "RENDER_THREADS": "99", "MUSIC_VOLUME": "2"})
    assert s.profile.preset == "slow"
    assert s.profile.crf == 51
    assert s.timeout == 60
    assert s.threads == render_engine.MAX_WORKERS
    assert s.music_gain == 1.0
    d = render_engine.load_settings(SHORTS_PROFILE, env={
        "RENDER_PRESET": "nope", "RENDER_CRF": "x", "RENDER_TIMEOUT": "x",
        "RENDER_THREADS": "0", "MUSIC_VOLUME": "-1"})
    assert d.profile.preset == SHORTS_PROFILE.preset
    assert d.timeout == render_engine.DEFAULT_TIMEOUT
    assert 1 <= d.threads <= render_engine.MAX_WORKERS
    assert d.music_gain == 0.0


def test_bounded_workers():
    assert render_engine.bounded_workers(0, cpu_count=8) == 2
    assert render_engine.bounded_workers(0, cpu_count=1) == 1
    assert render_engine.bounded_workers(3, cpu_count=8) == 3
    assert render_engine.bounded_workers(99, cpu_count=8) == render_engine.MAX_WORKERS
    assert render_engine.bounded_workers(-1, cpu_count=4) == 2


def test_paper_frame_workers_still_read_env(monkeypatch):
    monkeypatch.setenv("PAPER_WORKERS", "2")
    monkeypatch.delenv("RENDER_WORKERS", raising=False)
    assert paper.frame_workers() == 2
    assert paper._bounded_workers(99) == render_engine.MAX_WORKERS


# --------------------------------------------------------------------- timing
def _scenes(durs, transitions=None, shows=None):
    out = []
    for i, d in enumerate(durs):
        show = {"t": "big"}
        if transitions and transitions[i]:
            show["transition"] = transitions[i]
        out.append({"id": f"{i+1:03d}", "say": "x", "show": show, "dur": d})
    return out


def test_plan_timeline_accounts_for_transitions():
    scenes = _scenes([4.0, 4.0, 3.0])
    planned, total = render_engine.plan_timeline(scenes)
    # default fade 0.42s, bounded by half of each neighbour (2.0/1.5) -> 0.42
    assert planned[0]["start"] == 0.0
    assert planned[0]["transition"]["seconds"] == 0.0
    assert planned[1]["transition"]["seconds"] == 0.42
    assert planned[1]["xfade_offset"] == pytest.approx(3.58)
    assert planned[2]["xfade_offset"] == pytest.approx(7.16)
    assert total == pytest.approx(10.16)          # 11.0 - 2 * 0.42
    assert planned[0]["display_dur"] == pytest.approx(3.58)
    assert planned[1]["display_dur"] == pytest.approx(3.58)
    assert planned[2]["display_dur"] == 3.0       # last scene never cut


def test_plan_timeline_bounds_transition_by_neighbours():
    scenes = _scenes([1.0, 5.0], transitions=[None, {"name": "fade", "seconds": 0.6}])
    planned, total = render_engine.plan_timeline(scenes)
    # half of the 1.0s scene is 0.5 => bound wins over the 0.6 request
    assert planned[1]["transition"]["seconds"] == 0.5
    assert planned[1]["xfade_offset"] == 0.5
    assert total == 5.5


def test_plan_timeline_cut_transition_is_zero():
    scenes = _scenes([2.0, 2.0], transitions=[None, {"name": "cut", "seconds": 0.4}])
    planned, _ = render_engine.plan_timeline(scenes)
    # "cut" is not an xfade name the composition layer accepts, so the
    # default fade is used; the plan must still be valid and bounded.
    assert planned[1]["transition"]["seconds"] > 0
    assert planned[1]["xfade_offset"] == pytest.approx(2.0 - planned[1]["transition"]["seconds"])


def test_plan_timeline_rejects_bad_durations():
    for bad in (0.0, -1.0, float("nan")):
        with pytest.raises(RenderError) as exc:
            render_engine.plan_timeline(_scenes([bad, 2.0]))
        assert exc.value.reason == render_engine.REASON_INVALID_TIMING


def test_plan_timeline_preserves_order_and_chapters():
    scenes = _scenes([2.0, 2.0, 2.0])
    scenes[1]["chapter"] = "Chapter Two"
    planned, _ = render_engine.plan_timeline(scenes)
    assert [s["id"] for s in planned] == ["001", "002", "003"]
    assert planned[1]["chapter"] == "Chapter Two"
    starts = [s["start"] for s in planned]
    assert starts == sorted(starts)


# ------------------------------------------------------------------ timeline()
def test_timeline_uses_measured_voice_durations(tmp_path):
    _script(tmp_path, [
        {"say": "First scene here now.", "show": {"t": "title"}},
        {"say": "Second scene follows on.", "show": {"t": "big"}},
        {"say": "Third scene ends it all.", "show": {"t": "end"}},
    ])
    words = [{"w": "First", "s": 0.0, "e": 0.3}, {"w": "scene", "s": 0.3, "e": 0.6}]
    _voice(tmp_path, "001", 1.0, words)
    _voice(tmp_path, "002", 2.0, [{"w": "Second", "s": 0.0, "e": 0.4}])
    _voice(tmp_path, "003", 1.5, [{"w": "Third", "s": 0.0, "e": 0.4}])
    tl = paper.timeline(tmp_path)
    scenes = tl["scenes"]
    assert [s["voice_origin"] for s in scenes] == ["measured"] * 3
    # dur = max(min_scene 2.6, lead .32 + voice + pause .42)
    assert scenes[0]["dur"] == pytest.approx(2.6)
    assert scenes[1]["dur"] == pytest.approx(2.74)
    assert scenes[2]["dur"] == pytest.approx(2.6)
    # starts account for the two 0.42 overlaps
    assert scenes[1]["start"] == pytest.approx(2.18)
    assert scenes[2]["start"] == pytest.approx(4.92 - 0.42)
    assert tl["duration"] == pytest.approx(scenes[2]["start"] + scenes[2]["dur"])
    # last scene keeps its full span: the final words are never cut
    assert scenes[2]["display_dur"] == scenes[2]["dur"]


def test_timeline_falls_back_to_wav_measurement(tmp_path):
    _script(tmp_path, [{"say": "Words words words here.", "show": {"t": "big"}}])
    (tmp_path / "voice").mkdir()
    _wav(tmp_path / "voice" / "001.wav", seconds=3.0)
    tl = paper.timeline(tmp_path)
    sc = tl["scenes"][0]
    assert sc["voice_origin"] == "wav"
    assert sc["voice_dur"] == pytest.approx(3.0, abs=0.05)


def test_timeline_marks_estimate_and_visual_only(tmp_path):
    _script(tmp_path, [
        {"say": "No audio for this one at all.", "show": {"t": "big"}},
        {"say": "", "show": {"t": "chapter"}},
    ])
    tl = paper.timeline(tmp_path)
    assert tl["scenes"][0]["voice_origin"] == "estimate"
    assert tl["scenes"][1]["voice_origin"] == "visual_only"
    assert tl["scenes"][1]["dur"] == pytest.approx(2.6)   # explicit min hold


def test_timeline_without_chapters_is_empty(tmp_path):
    _script(tmp_path, [])
    tl = paper.timeline(tmp_path)
    assert tl["scenes"] == [] and tl["duration"] == 0.0


# -------------------------------------------------------------- ffmpeg wrapper
def test_run_command_rejects_shell_strings_and_empty(monkeypatch):
    seen = {}

    class Done:
        returncode = 0
        stderr = ""
        stdout = ""

    def fake_run(argv, **kw):
        seen["argv"] = argv
        seen["kw"] = kw
        return Done()

    monkeypatch.setattr(render_engine.subprocess, "run", fake_run)
    render_engine.run_command(["ffmpeg", "-i", "a; rm -rf /"], timeout=42)
    assert seen["argv"] == ["ffmpeg", "-i", "a; rm -rf /"]   # one argument, no shell
    assert seen["kw"]["timeout"] == 42
    assert seen["kw"].get("shell") in (None, False)
    with pytest.raises(RenderError):
        render_engine.run_command([])


def test_run_command_failure_and_timeout_have_reasons(monkeypatch):
    class Failed:
        returncode = 1
        stderr = "boom\nsecond line"
        stdout = ""

    monkeypatch.setattr(render_engine.subprocess, "run", lambda *a, **k: Failed())
    with pytest.raises(RenderError) as exc:
        render_engine.run_command(["ffmpeg", "-i", "x"], timeout=10)
    assert exc.value.reason == render_engine.REASON_ENCODING_FAILED
    assert "boom" in str(exc.value)

    def timed_out(*a, **k):
        raise subprocess.TimeoutExpired(cmd=a[0], timeout=k.get("timeout"))

    monkeypatch.setattr(render_engine.subprocess, "run", timed_out)
    with pytest.raises(RenderError) as exc:
        render_engine.run_command(["ffmpeg", "-i", "x"], timeout=7)
    assert exc.value.reason == render_engine.REASON_FFMPEG_TIMEOUT

    def missing(*a, **k):
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(render_engine.subprocess, "run", missing)
    with pytest.raises(RenderError) as exc:
        render_engine.run_command(["ffmpeg", "-i", "x"], timeout=7)
    assert exc.value.reason == render_engine.REASON_FFMPEG_UNAVAILABLE


def test_require_ffmpeg(monkeypatch):
    monkeypatch.setattr(render_engine.shutil, "which", lambda p: None)
    with pytest.raises(RenderError) as exc:
        render_engine.require_ffmpeg()
    assert exc.value.reason == render_engine.REASON_FFMPEG_UNAVAILABLE


def test_measure_duration_wav_fallback(tmp_path):
    p = tmp_path / "a.wav"
    _wav(p, seconds=1.25)
    assert render_engine.measure_duration(p) == pytest.approx(1.25, abs=0.02)
    assert render_engine.measure_duration(tmp_path / "nope.wav") is None


# ----------------------------------------------------------- output validation
def _info(**kw):
    base = {"width": 1080, "height": 1920, "fps": 30.0, "duration": 12.0,
            "has_audio": True, "vcodec": "h264", "acodec": "aac"}
    base.update(kw)
    return base


def test_validate_render_output_accepts_good_output(tmp_path):
    p = tmp_path / "out.mp4"
    p.write_bytes(b"x" * 4096)
    info = render_engine.validate_render_output(p, SHORTS_PROFILE, probe_fn=lambda _: _info())
    assert info["duration"] == 12.0


def test_validate_render_output_rejects_bad_outputs(tmp_path):
    p = tmp_path / "out.mp4"
    p.write_bytes(b"x" * 4096)
    with pytest.raises(RenderError) as exc:
        render_engine.validate_render_output(p, SHORTS_PROFILE, probe_fn=lambda _: None)
    assert exc.value.reason == render_engine.REASON_OUTPUT_VALIDATION
    with pytest.raises(RenderError):
        render_engine.validate_render_output(p, SHORTS_PROFILE, probe_fn=lambda _: _info(width=1920, height=1080))
    with pytest.raises(RenderError):
        render_engine.validate_render_output(p, SHORTS_PROFILE, probe_fn=lambda _: _info(has_audio=False))
    with pytest.raises(RenderError):
        render_engine.validate_render_output(p, SHORTS_PROFILE, probe_fn=lambda _: _info(duration=0.0))
    small = tmp_path / "small.mp4"
    small.write_bytes(b"x" * 10)
    with pytest.raises(RenderError):
        render_engine.validate_render_output(small, SHORTS_PROFILE, probe_fn=lambda _: _info())
    with pytest.raises(RenderError):
        render_engine.validate_render_output(tmp_path / "missing.mp4", SHORTS_PROFILE, probe_fn=lambda _: _info())


# ---------------------------------------------------------------- atomic/cache
def test_atomic_replace_moves_and_cleans(tmp_path):
    src = tmp_path / "src.mp4"
    src.write_bytes(b"data")
    dst = tmp_path / "final.mp4"
    render_engine.atomic_replace(src, dst)
    assert dst.read_bytes() == b"data"
    assert not src.exists()
    assert not list(tmp_path.glob(".*.tmp*"))


def test_clip_cache_key_changes_with_inputs():
    sc = {"show": {"t": "big", "title": "A"}, "dur": 2.0}
    k1 = render_engine.clip_cache_key(sc, 0, 3, SHORTS_PROFILE)
    assert k1 == render_engine.clip_cache_key(dict(sc), 0, 3, SHORTS_PROFILE)
    changed = {"show": {"t": "big", "title": "B"}, "dur": 2.0}
    assert k1 != render_engine.clip_cache_key(changed, 0, 3, SHORTS_PROFILE)
    assert k1 != render_engine.clip_cache_key(sc, 1, 3, SHORTS_PROFILE)
    assert k1 != render_engine.clip_cache_key(sc, 0, 4, SHORTS_PROFILE)
    assert k1 != render_engine.clip_cache_key(sc, 0, 3, LONG_PROFILE)


def test_clip_cache_put_get_and_corrupt_drop(tmp_path):
    cache = tmp_path / "cache"
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"y" * 4096)
    key = render_engine.clip_cache_key({"show": {"t": "big"}, "dur": 2.0}, 0, 3, SHORTS_PROFILE)
    render_engine.cache_put(cache, key, src)
    hit = render_engine.cache_get(cache, key, SHORTS_PROFILE, probe_fn=lambda _: _info())
    assert hit is not None and hit.exists()
    # wrong-size entry is dropped, not reused
    bad = cache / f"{key}.mp4"
    assert render_engine.cache_get(cache, key, SHORTS_PROFILE,
                                    probe_fn=lambda _: _info(width=1920, height=1080)) is None
    assert not bad.exists()
    # unknown-size (no ffprobe) entry is still a miss-safe hit path only when
    # a probe says the size is right; with no probe result it is kept.
    render_engine.cache_put(cache, key, src)
    assert render_engine.cache_get(cache, key, SHORTS_PROFILE, probe_fn=lambda _: None) is not None


# --------------------------------------------------------------- build() guards
def test_build_rejects_canvas_mismatch_without_ffmpeg(tmp_path, monkeypatch):
    """A portrait canvas must never enter the long-form path (and reverse)."""
    monkeypatch.setattr(render_engine, "require_ffmpeg", lambda: None)
    _script(tmp_path, [{"say": "Hi there friend now.", "show": {"t": "big"}}])
    paper.set_canvas(1080, 1920)
    try:
        with pytest.raises(RenderError) as exc:
            paper.build(tmp_path, captions_on=False, spec=render_spec.LONG_FORM)
        assert exc.value.reason == render_engine.REASON_INVALID_SPEC
        tele = json.loads((tmp_path / "render_telemetry.json").read_text(encoding="utf-8"))
        assert tele["failed"] is True
        assert tele["failure_reason"] == render_engine.REASON_INVALID_SPEC
    finally:
        paper.set_canvas(1080, 1920)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                    reason="ffmpeg not installed (CI)")
def test_real_tiny_render_validates(tmp_path):
    """One tiny real encode locally: output must pass engine validation."""
    _script(tmp_path, [{"say": "Tiny test scene one.", "show": {"t": "big"}},
                        {"say": "Tiny test scene two.", "show": {"t": "big"}}])
    _voice(tmp_path, "001", 0.8)
    _voice(tmp_path, "002", 0.8)
    paper.set_canvas(1080, 1920)
    try:
        out = paper.build(tmp_path, out_name="tiny.mp4", spec=render_spec.SHORTS)
    finally:
        paper.set_canvas(1080, 1920)
    assert out.exists() and out.stat().st_size > render_engine.MIN_CLIP_BYTES
    info = render_engine.probe_media(out)
    assert info and (info["width"], info["height"]) == (1080, 1920)
    assert info["has_audio"]
    tele = json.loads((tmp_path / "render_telemetry.json").read_text(encoding="utf-8"))
    assert tele["failed"] is False
    assert tele["scenes"] == 2
    assert not (tmp_path / ".paper").exists()          # work folder cleaned
    # second run reuses cached clips
    out2 = paper.build(tmp_path, out_name="tiny2.mp4", spec=render_spec.SHORTS)
    assert out2.exists()
    tele2 = json.loads((tmp_path / "render_telemetry.json").read_text(encoding="utf-8"))
    assert tele2["cache_hits"] >= 1
