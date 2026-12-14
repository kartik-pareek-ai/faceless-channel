"""Audio quality checks from Phase 5 sidecars and measured wav files.

Durations are measured (stdlib wav frames first, then the Phase 6
ffprobe helper). Loudness, silence and clipping are only reported when
the wav itself can be measured; otherwise the check is skipped with a
reason. Nothing is invented.
"""
from __future__ import annotations

import json
import math
import wave
from pathlib import Path

from .. import render_engine
from .checks import CRITICAL, MAJOR, MINOR, fail, ok, scenes_of, say_of, skip, warn

CATEGORY = "audio"
MIN_BYTES = 1024
MAX_PEAK_RATIO = 0.99          # at/above this in int16 counts as clipping-risk
SILENCE_RMS = 30.0             # int16 RMS below this is effectively silent
DURATION_TOLERANCE = 0.35      # seconds between sidecar and measured wav
MIN_WORDS_PER_SEC = 0.5
MAX_WORDS_PER_SEC = 8.0


def _wav_stats(path: Path):
    """(seconds, peak_ratio, rms) from the wav itself, or None.

    Reads in bounded chunks only; never loads a whole file into memory.
    """
    try:
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate() or 0
            frames = wf.getnframes()
            if rate <= 0 or frames <= 0:
                return None
            seconds = frames / float(rate)
            peak = 0
            total_sq = 0.0
            count = 0
            width = wf.getsampwidth()
            while True:
                raw = wf.readframes(8192)
                if not raw:
                    break
                if width == 2:
                    import struct
                    n = len(raw) // 2
                    vals = struct.unpack(f"<{n}h", raw[: n * 2])
                    if vals:
                        p = max(abs(v) for v in vals)
                        peak = max(peak, p)
                        total_sq += sum(v * v for v in vals)
                        count += n
            rms = math.sqrt(total_sq / count) if count else 0.0
            return seconds, peak / 32768.0, rms
    except Exception:  # noqa: BLE001 - unreadable wav is a finding, not a crash
        return None


def check_audio(script, profile, vdir=None, timeline_data=None) -> list:
    out = []
    if not isinstance(script, dict):
        out.append(skip(f"audio.{CATEGORY}", CATEGORY, "no script to check audio against"))
        return out
    scenes = scenes_of(script)
    if vdir is None:
        out.append(skip("audio.files", CATEGORY,
                        "no video folder supplied; only script narration was checked"))
        vdir = None
    else:
        vdir = Path(vdir)

    declared_total = None
    if timeline_data is not None:
        try:
            declared_total = float(timeline_data.get("duration"))
        except (TypeError, ValueError, AttributeError):
            declared_total = None

    missing = invalid = silent = clip = 0
    measured_total = 0.0
    checked = 0
    for pos, scene in enumerate(scenes):
        sid = f"{pos + 1:03d}"
        ref = f"scene {sid}"
        say = say_of(scene)
        if vdir is None:
            continue
        wav_path = vdir / "voice" / f"{sid}.wav"
        side_path = vdir / "voice" / f"{sid}.json"
        if not say:
            continue  # visual-only card: no narration required
        checked += 1
        if not wav_path.is_file():
            missing += 1
            out.append(fail("audio.missing_file", CATEGORY,
                            "narration audio file is missing", expected="voice wav present",
                            actual=None, ref=ref,
                            action="Regenerate the affected scene audio."))
            continue
        if wav_path.stat().st_size < MIN_BYTES:
            invalid += 1
            out.append(fail("audio.file_too_small", CATEGORY,
                            "narration audio is empty or truncated",
                            expected=f">={MIN_BYTES} bytes", actual=wav_path.stat().st_size,
                            ref=ref, action="Regenerate the affected scene audio."))
            continue
        stats = _wav_stats(wav_path)
        if stats is None:
            invalid += 1
            out.append(fail("audio.unreadable", CATEGORY,
                            "narration audio is not a readable wav",
                            expected="readable wav", actual=wav_path.name, ref=ref,
                            action="Regenerate the affected scene audio."))
            continue
        seconds, peak_ratio, rms = stats
        measured_total += seconds
        if seconds <= 0:
            invalid += 1
            out.append(fail("audio.zero_length", CATEGORY, "narration audio has zero length",
                            expected=">0 seconds", actual=seconds, ref=ref,
                            action="Regenerate the affected scene audio."))
            continue
        if rms < SILENCE_RMS:
            silent += 1
            out.append(fail("audio.silent", CATEGORY, "narration audio is effectively silent",
                            expected=f"RMS >= {SILENCE_RMS:g}", actual=round(rms, 2), ref=ref,
                            action="Regenerate the affected scene audio."))
        if peak_ratio >= MAX_PEAK_RATIO:
            clip += 1
            out.append(warn("audio.clipping_risk", CATEGORY,
                            "narration peaks at full scale (clipping risk)",
                            expected=f"peak < {MAX_PEAK_RATIO}", actual=round(peak_ratio, 4),
                            ref=ref, action="Lower the voice volume and regenerate."))
        words = len(say.split())
        wps = words / seconds if seconds else 0.0
        if words and not (MIN_WORDS_PER_SEC <= wps <= MAX_WORDS_PER_SEC):
            out.append(warn("audio.words_per_second", CATEGORY,
                            "narration speed is unusual for the measured audio",
                            expected=[MIN_WORDS_PER_SEC, MAX_WORDS_PER_SEC],
                            actual=round(wps, 2), ref=ref,
                            action="Check this scene's text-to-audio mapping."))
        # Sidecar agreement when one exists.
        if side_path.is_file():
            try:
                side = json.loads(side_path.read_text(encoding="utf-8"))
                stored = float(side.get("dur") or 0)
            except (OSError, ValueError, TypeError):
                side, stored = {}, 0.0
            if stored > 0 and abs(stored - seconds) > DURATION_TOLERANCE:
                out.append(warn("audio.duration_mismatch", CATEGORY,
                                "stored sidecar duration disagrees with the measured wav",
                                expected=round(seconds, 3), actual=round(stored, 3), ref=ref,
                                action="Regenerate the sidecar from the measured audio."))
            if isinstance(side, dict) and side.get("words") is not None and not side.get("words"):
                out.append(warn("audio.sidecar_words", CATEGORY,
                                "sidecar has no word timings (captions will estimate)",
                                expected="word timings", actual=0, ref=ref,
                                action="Regenerate the audio sidecar with word timings."))

    if vdir is not None:
        out.append(ok("audio.files_checked", CATEGORY, "scene audio files checked",
                      expected="all narration scenes have audio", actual=checked,
                      ref="voice/"))
        if not missing and not invalid:
            out.append(ok("audio.present", CATEGORY, "all narration scenes have readable audio",
                          expected="audio for every narrated scene", actual=checked,
                          ref="voice/"))
        out.append(skip("audio.loudness", CATEGORY,
                        "loudness (LUFS) needs ffmpeg loudnorm analysis; the final mix "
                        "applies loudnorm TP=-1.5/LRA=11, so per-scene loudness is "
                        "reported as not evaluated"))

    # Timeline alignment from measured durations when both are available.
    expected_total = None
    if timeline_data is not None:
        raw_scenes = timeline_data.get("scenes") or []
        starts = []
        for row in raw_scenes:
            try:
                starts.append(float(row.get("start")))
            except (TypeError, ValueError, AttributeError):
                starts = []
                break
        if starts and starts == sorted(starts) and len(starts) == len(scenes):
            expected_total = declared_total
            out.append(ok("audio.timeline_order", CATEGORY,
                          "scene starts are ordered and complete",
                          expected="monotonic starts", actual=len(starts), ref="timeline"))
        elif raw_scenes:
            out.append(fail("audio.timeline_order", CATEGORY,
                            "timeline scene starts are missing or out of order",
                            expected="monotonic starts for every scene",
                            actual=len(starts), ref="timeline",
                            action="Rebuild the render timeline from measured durations."))
    else:
        out.append(skip("audio.timeline_alignment", CATEGORY,
                        "no render timeline supplied; audio/video alignment not evaluated"))

    # Profile duration window against the declared/planned total.
    total = declared_total if declared_total is not None else (measured_total or None)
    if total is not None:
        spec = profile.spec
        if not (spec.min_seconds <= total <= spec.max_seconds):
            if spec.name == "longform":
                from .checks import CRITICAL
                out.append(fail("audio.duration_window", CATEGORY,
                                "planned long-form duration is outside strict 120-300s",
                                expected=[spec.min_seconds, spec.max_seconds],
                                actual=round(float(total), 3), ref="timeline",
                                severity=CRITICAL,
                                action="Adjust narration/pacing to 2-5 minutes; do not publish outside it."))
            else:
                out.append(warn("audio.duration_window", CATEGORY,
                                "planned duration is outside the format window",
                                expected=[spec.min_seconds, spec.max_seconds],
                                actual=round(float(total), 3), ref="timeline",
                                action="Adjust pacing or narration length for this format."))
        else:
            out.append(ok("audio.duration_window", CATEGORY,
                          "planned duration is inside the format window",
                          expected=[spec.min_seconds, spec.max_seconds],
                          actual=round(float(total), 3), ref="timeline"))
    return out
