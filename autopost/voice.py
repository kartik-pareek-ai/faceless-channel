"""Voiceover for one scene list. Shared by Shorts and long videos.

Default engine: free Kokoro TTS (English, af_heart). Edge TTS stays as the
emergency fallback (VOICE_ENGINE=edge). The legacy clone helpers below are
kept for import compatibility only; they are never called by production.

Every scene becomes ``voice/<id>.wav`` plus a sidecar ``<id>.json`` with the
real duration and word timings, because the renderer reads those.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from . import config
from .scene_fields import all_scenes

def synth_dhvani(text: str, out_wav: Path, speed: float | None = None) -> bool:
    """Dhvani 0.5 clone (Bunty ref). Fail ho to False."""
    try:
        from tts_engine.tts_generator import synth_scene
        return synth_scene(text, out_wav, engine="dhvani", speed=speed)
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] dhvani unavailable ({exc}), backup try hoga")
        return False

def synth_kitten(text: str, out_wav: Path) -> bool:
    """Kitten TTS (backup). Fail ho to False."""
    try:
        from tts_engine.tts_generator import synth_scene
        return synth_scene(text, out_wav, engine="kitten")
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] kitten unavailable ({exc})")
        return False

def emotion_and_text(say: str) -> tuple[str, str]:
    """(emotion, clean text). Pehle tag se emotion, saare emotion tags text se hatao."""
    tag_re = r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]"
    m = re.search(tag_re, say or "")
    emotion = m.group(1).lower() if m else "normal"
    clean = re.sub(r"\s+", " ", re.sub(tag_re, "", say or "")).strip()
    return emotion, clean

def jobs_for_scenes(scenes: list[dict]) -> list[dict]:
    jobs = []
    for i, sc in enumerate(scenes, 1):
        emotion, clean = emotion_and_text(sc.get("say") or "")
        jobs.append({"id": f"{i:03d}", "emotion": emotion, "text": clean})
    return jobs

def make_sidecar(vout: Path, sid: str, say_clean: str, engine: str) -> bool:
    """voice/<sid>.json + <sid>.txt banao. Renderer yahi padhta hai."""
    wav = vout / f"{sid}.wav"
    if not wav.exists():
        return False
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
        capture_output=True, text=True)
    try:
        dur = float((probe.stdout or "").strip())
    except (ValueError, AttributeError):
        dur = max(1.0, len(say_clean.split()) / 2.2)
    if not dur or dur <= 0:
        dur = max(1.0, len(say_clean.split()) / 2.2)
    try:
        from .tts import _estimate_words
        words = _estimate_words(say_clean, dur)
    except Exception:
        words = []
    data = {"dur": round(dur, 3), "words": words}
    (vout / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")
    (vout / f"{sid}.txt").write_text(f"{engine}|{say_clean}", encoding="utf-8")
    return True

def synth_edge(text: str, out_wav: Path, voice: str, rate: str = "+8%",
               settings=None, telemetry: dict | None = None,
               cache_dir=None) -> list | None:
    """One scene through the Phase 5 engine. Words list, or None on failure.

    Kept as the compatibility entry point: ``voice.py`` and older callers use
    this signature. The engine handles text preparation, segmentation,
    retries, validation, caching and atomic writes; this wrapper only maps
    the result back to the old contract (words, or None when it failed).
    ``settings``/``cache_dir`` let tests inject a fake transport and cache.
    """
    from . import voice_engine

    if settings is None:
        settings = voice_engine.load_settings()
        settings.voice = voice
        settings.rate = rate
    cache = None
    if cache_dir is not None:
        cache = voice_engine.VoiceCache(Path(cache_dir))
    try:
        result = voice_engine.synthesize_segment(text, Path(out_wav), settings,
                                                 cache=cache, telemetry=telemetry)
    except voice_engine.VoiceError as exc:
        print(f"[voice] edge-tts fail ({exc.reason}): {exc}")
        if telemetry is not None:
            telemetry["failed"] = telemetry.get("failed", 0) + 1
            telemetry.setdefault("failures", []).append(
                {"stage": "voice_synthesis", "error": exc.reason})
        return None
    return result.words

def engine() -> str:
    """Default "kokoro"; "edge" only as explicit emergency fallback."""
    from . import language_policy

    return language_policy.engine()

def speak_scenes(vdir: Path) -> None:
    """Voice: Kokoro af_heart by default; Edge TTS emergency fallback."""
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    scenes = all_scenes(script)
    voice_speed = script.get("speed")
    try:
        voice_speed = float(voice_speed) if voice_speed else None
    except (TypeError, ValueError):
        voice_speed = None
    vout = vdir / "voice"
    vout.mkdir(parents=True, exist_ok=True)
    from .tts import _estimate_words
    def _sidecar(sid: str, say_clean: str, wav: Path, engine: str,
                 words: list | None = None) -> bool:
        # Phase 5: use the measured duration from the engine when available;
        # the words/-estimate fallback stays only for the Dhvani path.
        dur = None
        if words is not None:
            from .voice_engine import probe_duration

            dur = probe_duration(wav)
        if dur is None:
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
                capture_output=True, text=True,
            )
            try:
                dur = float(probe.stdout.strip())
            except ValueError:
                dur = max(1.0, len(say_clean.split()) / 2.2)
        data = {"dur": round(dur, 3),
                "words": words if words is not None else _estimate_words(say_clean, dur)}
        (vout / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")
        (vout / f"{sid}.txt").write_text(f"{engine}|{say_clean}", encoding="utf-8")
        return True
    def _job_for(i: int, sc: dict) -> dict:
        say = sc.get("say") or ""
        m = re.search(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]", say)
        emotion = m.group(1).lower() if m else "normal"
        clean = re.sub(r"\s+", " ", re.sub(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]", "", say)).strip()
        return {"id": f"{i:03d}", "emotion": emotion, "text": clean}
    jobs = []
    resumed_n = 0
    for i, sc in enumerate(scenes, 1):
        sid = f"{i:03d}"
        if (vout / f"{sid}.wav").exists() and (vout / f"{sid}.json").exists():
            resumed_n += 1  # resume: completed voice is never regenerated
        else:
            jobs.append(_job_for(i, sc))
    if resumed_n:
        print(f"[voice][stage=voice_generation] resume: {resumed_n}/{len(scenes)} scenes "
              f"reused, {len(jobs)} to generate", flush=True)
    if not jobs:
        print(f"[voice] sab scenes ready: {len(scenes)}")
        return
    engine_name = engine()
    if engine_name == "kokoro":
        from . import kokoro_voice, language_policy, voice_engine

        ev = language_policy.VOICE_NAME
        base_speed = voice_speed or kokoro_voice.BASE_SPEED
        telemetry = {"engine": "kokoro", "voice": ev, "generated": 0,
                     "failed": 0, "failures": []}
        fallback_ok = (config.get("KOKORO_EDGE_FALLBACK", "1") or "1").strip() != "0"
        for job in jobs:
            sid = job["id"]
            out_wav = vout / f"{sid}.wav"
            print(f"[voice] {sid} kokoro ({ev}): {job['text'][:48]}...")
            try:
                dur = kokoro_voice.synthesize_cached(
                    job["text"], out_wav, emotion=job.get("emotion") or "normal",
                    base_speed=base_speed)
                words = _estimate_words(job["text"], dur)
                _sidecar(sid, job["text"], out_wav, f"kokoro:{ev}", words=words)
                telemetry["generated"] += 1
            except Exception as exc:  # noqa: BLE001 - fallback keeps the video alive
                telemetry["failed"] += 1
                telemetry["failures"].append({"stage": "kokoro", "error": type(exc).__name__})
                print(f"[voice] {sid} kokoro fail ({type(exc).__name__}: {exc})")
                if not fallback_ok:
                    continue
                settings = voice_engine.load_settings()
                settings.voice = language_policy.EDGE_VOICE_NAME
                words = synth_edge(job["text"], out_wav, settings.voice,
                                   rate=settings.rate, settings=settings,
                                   telemetry=telemetry)
                if words is not None:
                    _sidecar(sid, job["text"], out_wav, f"edge:{settings.voice}", words=words)
                    print(f"[voice] {sid} edge fallback used")
        print(f"[voice] telemetry: {telemetry}")
        script["voice_telemetry"] = telemetry
    elif engine_name == "edge":
        # Phase 5: shared engine settings (one voice, configured rate/pitch/
        # volume, bounded timeout/retries) + a validated on-disk cache. One
        # telemetry dict collects attempts, retries, cache hits/misses and
        # validation failures for the whole script, then is printed once.
        from . import voice_engine

        settings = voice_engine.load_settings()
        ev = settings.voice
        telemetry = voice_engine.new_telemetry()
        cache = voice_engine.VoiceCache(
            settings.cache_dir or (config.ROOT / "voice_cache"))
        cache.cleanup_stale()
        for job in jobs:
            sid = job["id"]
            out_wav = vout / f"{sid}.wav"
            print(f"[voice] {sid} edge-tts ({ev}): {job['text'][:48]}...")
            words = synth_edge(job["text"], out_wav, ev, rate=settings.rate,
                               settings=settings, telemetry=telemetry,
                               cache_dir=settings.cache_dir or cache.dir)
            if words is not None:
                _sidecar(sid, job["text"], out_wav, f"edge:{ev}", words=words)
            else:
                print(f"[voice] {sid} edge-tts fail")
        print(f"[voice] telemetry: {telemetry}")
        script["voice_telemetry"] = telemetry
    still = [j["id"] for j in jobs if not (vout / f"{j['id']}.wav").exists()]
    if still:
        raise RuntimeError(
            f"Voice failed for scenes {still}: engine={engine_name}. TTS check karo."
        )
    print(f"[voice] scenes ready: {len(scenes)}")
