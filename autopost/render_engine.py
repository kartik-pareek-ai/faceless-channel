"""Phase 6 rendering engine: shared, low-level render primitives.

The paper renderer (``autopost.paper``) still draws every scene and owns the
Shorts and long-form entry points. This module owns the parts both formats
share, so neither pipeline copies them:

- one validated output profile per format (Shorts 1080x1920, long-form
  1920x1080) with portrait/landscape isolation,
- scene timing that accounts for xfade overlaps, so picture, captions and
  the narration track share one timeline and nothing is cut at the end,
- bounded ffmpeg execution (argument lists only, timeouts, thread caps),
- truthful output validation (real ffprobe numbers, never invented),
- atomic final-file replacement and a small validated clip cache.

No heavyweight dependency is added. Everything is stdlib plus ffmpeg.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from .visual import composition

REASON_INVALID_SPEC = "invalid_spec"
REASON_INVALID_TIMING = "invalid_timing"
REASON_MISSING_ASSET = "missing_asset"
REASON_FFMPEG_UNAVAILABLE = "ffmpeg_unavailable"
REASON_FFMPEG_TIMEOUT = "ffmpeg_timeout"
REASON_ENCODING_FAILED = "encoding_failed"
REASON_OUTPUT_VALIDATION = "output_validation_failed"
REASON_DISK = "disk_error"

MIN_CLIP_BYTES = 1024
_ALLOWED_PRESETS = ("ultrafast", "veryfast", "fast", "medium", "slow")
DEFAULT_TIMEOUT = 3600          # seconds, per ffmpeg command, clamped below
MAX_WORKERS = 4                 # hard cap; the 2 vCPU runner defaults to 2


class RenderError(RuntimeError):
    """A render failure with a machine-readable ``reason``."""

    def __init__(self, message: str, reason: str = REASON_ENCODING_FAILED):
        super().__init__(message)
        self.reason = reason


# --------------------------------------------------------------------- profiles
@dataclass(frozen=True)
class EncodingProfile:
    """One output format. ``preset``/``crf`` describe the final encode."""

    name: str
    width: int
    height: int
    fps: int
    preset: str = "medium"
    crf: int = 19
    pix_fmt: str = "yuv420p"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    sample_rate: int = 48000
    faststart: bool = True
    # Scene clips and the join are intermediates, encoded faster/lighter.
    join_preset: str = "ultrafast"
    join_crf: int = 17
    clip_preset: str = "veryfast"
    clip_crf: int = 18

    def final_args(self) -> list[str]:
        args = ["-c:v", "libx264", "-preset", self.preset, "-crf", str(self.crf),
                "-pix_fmt", self.pix_fmt, "-r", str(self.fps),
                "-c:a", self.audio_codec, "-b:a", self.audio_bitrate,
                "-ar", str(self.sample_rate)]
        if self.faststart:
            args += ["-movflags", "+faststart"]
        return args

    def join_args(self) -> list[str]:
        return ["-c:v", "libx264", "-preset", self.join_preset,
                "-crf", str(self.join_crf), "-pix_fmt", self.pix_fmt]


SHORTS_PROFILE = EncodingProfile("shorts", 1080, 1920, 30, preset="medium", crf=19)
LONG_PROFILE = EncodingProfile("longform", 1920, 1080, 30, preset="veryfast", crf=18)


def profile_for(spec) -> EncodingProfile:
    """The one profile for a render spec; a portrait spec never gets the
    landscape profile here (and vice versa)."""
    if spec.orientation == "vertical" and (spec.width, spec.height) == (1080, 1920):
        return SHORTS_PROFILE
    if spec.orientation == "landscape" and (spec.width, spec.height) == (1920, 1080):
        return LONG_PROFILE
    raise RenderError(
        f"no encoding profile for spec {spec.name} "
        f"({spec.width}x{spec.height}, {spec.orientation})",
        reason=REASON_INVALID_SPEC)


@dataclass(frozen=True)
class RenderSettings:
    profile: EncodingProfile
    timeout: int = DEFAULT_TIMEOUT
    threads: int = 2
    music_gain: float = 0.17     # optional music bed only; narration untouched


def _clamp_int(raw, default: int, low: int, high: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


def _clamp_float(raw, default: float, low: float, high: float) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


def load_settings(profile: EncodingProfile, env=None) -> RenderSettings:
    """Validated settings from the environment, with safe defaults.

    ``RENDER_PRESET``/``RENDER_CRF`` tune the final encode only;
    ``RENDER_TIMEOUT`` bounds each ffmpeg command; ``RENDER_THREADS`` caps
    ffmpeg threads; ``MUSIC_VOLUME`` (0..1) scales the optional music bed.
    """
    env = os.environ if env is None else env
    preset = str(env.get("RENDER_PRESET") or "").strip().lower()
    if preset not in _ALLOWED_PRESETS:
        preset = profile.preset
    crf = _clamp_int(env.get("RENDER_CRF"), profile.crf, 0, 51)
    final = EncodingProfile(
        profile.name, profile.width, profile.height, profile.fps,
        preset=preset, crf=crf, pix_fmt=profile.pix_fmt,
        audio_codec=profile.audio_codec, audio_bitrate=profile.audio_bitrate,
        sample_rate=profile.sample_rate, faststart=profile.faststart,
        join_preset=profile.join_preset, join_crf=profile.join_crf,
        clip_preset=profile.clip_preset, clip_crf=profile.clip_crf)
    return RenderSettings(
        profile=final,
        timeout=_clamp_int(env.get("RENDER_TIMEOUT"), DEFAULT_TIMEOUT, 60, 14400),
        threads=_clamp_int(env.get("RENDER_THREADS"), bounded_workers(0, cpu_count=4), 1, MAX_WORKERS),
        music_gain=_clamp_float(env.get("MUSIC_VOLUME"), 0.17, 0.0, 1.0))


def bounded_workers(requested: int = 0, cpu_count=None) -> int:
    """Frame-worker count, always bounded (Phase 1's PAPER_WORKERS scheme,
    capped for the 2 vCPU / 8 GB production runner)."""
    if requested and requested > 0:
        return max(1, min(MAX_WORKERS, int(requested)))
    cpu = cpu_count or os.cpu_count() or 2
    return max(1, min(2, cpu))


def check_canvas(profile: EncodingProfile, width: int, height: int) -> None:
    """Portrait/landscape isolation: the canvas must match the profile."""
    if (int(width), int(height)) != (profile.width, profile.height):
        raise RenderError(
            f"canvas {width}x{height} does not match the {profile.name} "
            f"profile {profile.width}x{profile.height}",
            reason=REASON_INVALID_SPEC)


# --------------------------------------------------------------------- ffmpeg
def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RenderError("ffmpeg/ffprobe not found on PATH",
                          reason=REASON_FFMPEG_UNAVAILABLE)


def run_command(args, timeout=None, cwd=None):
    """Run one command from an argument list (never a shell string).

    Bounded by ``timeout`` seconds. Raises RenderError with a clear reason;
    the captured stderr tail is included for the log, never secrets.
    """
    argv = [str(a) for a in args]
    if not argv:
        raise RenderError("empty command", reason=REASON_ENCODING_FAILED)
    try:
        result = subprocess.run(
            argv, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=DEFAULT_TIMEOUT if timeout is None else int(timeout))
    except FileNotFoundError as exc:
        raise RenderError(f"command not found: {argv[0]}",
                          reason=REASON_FFMPEG_UNAVAILABLE) from exc
    except subprocess.TimeoutExpired as exc:
        raise RenderError(f"{argv[0]} timed out after {exc.timeout}s",
                          reason=REASON_FFMPEG_TIMEOUT) from exc
    except OSError as exc:
        raise RenderError(f"could not start {argv[0]}: {exc}",
                          reason=REASON_DISK) from exc
    if result.returncode != 0:
        tail = "\n".join((result.stderr or "").strip().splitlines()[-12:])
        raise RenderError(f"{argv[0]} failed:\n{tail}",
                          reason=REASON_ENCODING_FAILED)
    return result


def _fps_of(rate) -> float:
    try:
        num, den = str(rate).split("/")
        den_f = float(den)
        return float(num) / den_f if den_f else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_media(path) -> dict | None:
    """Real media facts from ffprobe, or None when they cannot be read.

    Returns width/height/fps/duration/has_audio/codecs. Nothing here is
    estimated; callers must treat None as "unknown", never as 0 or a guess.
    """
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate:"
             "format=duration", "-of", "json", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout or "{}")
    except ValueError:
        return None
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    try:
        duration = float((data.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = 0.0
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": _fps_of(video.get("r_frame_rate") or video.get("avg_frame_rate")),
        "duration": duration,
        "has_audio": bool(audio),
        "vcodec": str(video.get("codec_name") or ""),
        "acodec": str(audio.get("codec_name") or ""),
    }


def measure_duration(path) -> float | None:
    """Measured duration of an audio file (ffprobe, then stdlib wav frames)."""
    info = probe_media(path)
    if info and info["duration"] > 0:
        return info["duration"]
    try:
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate()
            if rate:
                return wf.getnframes() / float(rate)
    except Exception:  # noqa: BLE001 - not a wav, or unreadable
        return None
    return None


def validate_render_output(path, profile: EncodingProfile, probe_fn=None) -> dict:
    """Verify a finished encode against its profile or raise RenderError.

    Existence, size, real dimensions, frame rate, duration and an audio
    stream are all checked when ffprobe can read the file. An unreadable
    probe is a failure here, not a silent pass.
    """
    video = Path(path)
    if not video.is_file():
        raise RenderError(f"render output missing: {video.name}",
                          reason=REASON_OUTPUT_VALIDATION)
    if video.stat().st_size < MIN_CLIP_BYTES:
        raise RenderError(f"render output too small: {video.name} "
                          f"({video.stat().st_size} bytes)",
                          reason=REASON_OUTPUT_VALIDATION)
    info = (probe_fn or probe_media)(video)
    if info is None:
        raise RenderError(f"could not probe render output: {video.name}",
                          reason=REASON_OUTPUT_VALIDATION)
    if (info["width"], info["height"]) != (profile.width, profile.height):
        raise RenderError(
            f"render output is {info['width']}x{info['height']}, "
            f"{profile.name} profile says {profile.width}x{profile.height}",
            reason=REASON_OUTPUT_VALIDATION)
    if info["duration"] <= 0:
        raise RenderError(f"render output has no duration: {video.name}",
                          reason=REASON_OUTPUT_VALIDATION)
    if not info["has_audio"]:
        raise RenderError(f"render output has no audio stream: {video.name}",
                          reason=REASON_OUTPUT_VALIDATION)
    if info["fps"] and abs(info["fps"] - profile.fps) > 1.5:
        raise RenderError(
            f"render output is {info['fps']:.2f} fps, profile says {profile.fps}",
            reason=REASON_OUTPUT_VALIDATION)
    return info


def atomic_replace(src, dst) -> Path:
    """Move ``src`` onto ``dst`` atomically where the filesystem allows it.

    The temp copy (same folder as ``dst``) is removed on every path, so a
    failed final encode can never leave a half-written file at ``dst``.
    """
    src, dst = Path(src), Path(dst)
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve().parent == dst.resolve().parent:
            os.replace(src, dst)
            return dst
        tmp = dst.with_name(f".{dst.name}.tmp-{os.getpid()}")
        try:
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
        src.unlink(missing_ok=True)
        return dst
    except OSError as exc:
        raise RenderError(f"could not save {dst.name}: {exc}",
                          reason=REASON_DISK) from exc


# --------------------------------------------------------------------- timing
def bound_transition_seconds(requested: float, prev_dur: float, curr_dur: float) -> float:
    """A transition may never eat more than half of either neighbour."""
    secs = min(float(requested), prev_dur / 2.0, curr_dur / 2.0)
    return round(max(0.0, secs), 3)


def plan_transitions(scenes) -> list[dict]:
    """One transition plan per scene (index 0 = none, it is the opening).

    Each entry: scene index, xfade name, bounded seconds, and the xfade
    ``offset`` on the joined timeline. Offsets account for every overlap
    before them, so they are never negative and never past the first clip.
    """
    plans: list[dict] = []
    offset = 0.0
    prev_dur = None
    for i, sc in enumerate(scenes):
        dur = float(sc["dur"])
        if i == 0:
            plans.append({"index": 0, "name": "fade", "seconds": 0.0, "offset": 0.0})
        else:
            name, requested = composition.transition_of(sc.get("show") or {})
            seconds = bound_transition_seconds(requested, prev_dur, dur)
            offset = round(offset + prev_dur - seconds, 3)
            plans.append({"index": i, "name": name, "seconds": seconds,
                          "offset": offset})
        prev_dur = dur
    return plans


def plan_timeline(scenes):
    """Apply transition overlaps to scene starts; return (scenes, total).

    ``dur`` stays the clip length. ``start`` becomes the scene's place on
    the joined timeline and ``display_dur`` the span it owns there (its
    narration segment length), so picture, words and audio share exactly
    one clock. The last scene keeps its full length: nothing is cut off.
    """
    planned = [dict(sc) for sc in scenes]
    for sc in planned:
        dur = float(sc.get("dur") or 0)
        if not (dur > 0) or dur != dur:  # zero, negative or NaN
            raise RenderError(f"scene {sc.get('id')} has invalid duration {dur!r}",
                              reason=REASON_INVALID_TIMING)
    plans = plan_transitions(planned)
    for sc, plan in zip(planned, plans):
        sc["start"] = plan["offset"]
        sc["transition"] = {"name": plan["name"], "seconds": plan["seconds"]}
        sc["xfade_offset"] = plan["offset"]
    for i, sc in enumerate(planned):
        if i + 1 < len(planned):
            sc["display_dur"] = round(planned[i + 1]["start"] - sc["start"], 3)
        else:
            sc["display_dur"] = round(float(sc["dur"]), 3)
        if sc["display_dur"] <= 0:
            raise RenderError(f"scene {sc.get('id')} has no display span",
                              reason=REASON_INVALID_TIMING)
    total = 0.0
    if planned:
        total = round(planned[-1]["start"] + float(planned[-1]["dur"]), 3)
    return planned, total


# --------------------------------------------------------------------- clip cache
def clip_cache_key(scene: dict, idx: int, total: int, profile: EncodingProfile) -> str:
    """Identity of one rendered scene clip: its scene data, canvas size,
    duration, position and the clip encode settings. Change any of them
    and the key changes, so stale clips are never reused."""
    payload = {
        "show": scene.get("show") or {},
        "dur": round(float(scene.get("dur") or 0), 3),
        "idx": idx,
        "total": total,
        "size": [profile.width, profile.height],
        "fps": profile.fps,
        "clip": [profile.clip_preset, profile.clip_crf, profile.pix_fmt],
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def cache_get(cache_dir: Path, key: str, profile: EncodingProfile, probe_fn=None):
    """Validated cached clip path, or None (corrupt entries are dropped)."""
    path = Path(cache_dir) / f"{key}.mp4"
    if not path.is_file() or path.stat().st_size < MIN_CLIP_BYTES:
        return None
    info = (probe_fn or probe_media)(path)
    if info is not None and (info["width"], info["height"]) not in (
            (0, 0), (profile.width, profile.height)):
        path.unlink(missing_ok=True)
        return None
    return path


def cache_put(cache_dir: Path, key: str, src) -> Path:
    """Store a clip under its key, atomically (temp file + replace)."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    dst = cache_dir / f"{key}.mp4"
    tmp = cache_dir / f".{key}.tmp-{os.getpid()}"
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)
    return dst


def new_telemetry() -> dict:
    """One telemetry dict per render; filled in place by the renderer."""
    return {
        "scenes": 0,
        "transitions": 0,
        "cache_hits": 0,
        "cache_misses": 0,
        "missing_audio_scenes": [],
        "steps": {},
        "seconds": 0.0,
        "failed": False,
        "failure_reason": "",
    }


def stamp_step(telemetry: dict, name: str, seconds: float) -> None:
    telemetry.setdefault("steps", {})[name] = round(float(seconds), 3)
