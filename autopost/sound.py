"""Sound design layer: music bed + pop/ding sound effects.

The reference videos run a soft music bed under the voice and play a tiny
pop or ding on most scene changes. This module rebuilds that:

- music: the instrumental stem measured from the first reference video
  (``assets/music_bed.wav``), looped low under the voice. Because the stem
  was separated from a real video, it is only used when the file exists;
  otherwise the video simply has voice only and no error.
- sfx: tiny synthesized pops/dings (no downloads) placed on beat changes,
  a soft click on chip/stat beats.
"""
from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

from . import config

SR = 48000
MUSIC_BED = config.ROOT / "assets" / "music_bed.wav"
MUSIC_LEVEL = 0.16  # voice stays clearly on top


def _synth(kind: str, seconds: float) -> bytes:
    """One tiny PCM sound: pop (short sine burst) or ding (bright bell)."""
    count = int(SR * seconds)
    frames = bytearray()
    if kind == "ding":
        freq, decay = 1568.0, 7.0
    elif kind == "click":
        freq, decay = 2400.0, 40.0
    else:  # pop
        freq, decay = 520.0, 22.0
    for i in range(count):
        t = i / SR
        env = math.exp(-decay * t)
        # pop sweeps down a little, like a bubble
        f = freq * (1 - 0.45 * t / seconds) if kind == "pop" else freq
        sample = math.sin(2 * math.pi * f * t) * env * 0.8
        if kind == "ding":
            sample += 0.35 * math.sin(2 * math.pi * freq * 2.76 * t) * env
        frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))
    return bytes(frames)


def _write_clicks(duration: float, events: list[tuple[float, str]], out: Path) -> Path:
    total = int(duration * SR)
    mix = [0.0] * total
    for at, kind in events:
        seconds = 0.10 if kind == "ding" else 0.07
        data = _synth(kind, seconds)
        samples = struct.unpack(f"<{len(data) // 2}h", data)
        start = int(at * SR)
        for i, value in enumerate(samples):
            pos = start + i
            if 0 <= pos < total:
                mix[pos] += value / 32768.0
    with wave.open(str(out), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SR)
        handle.writeframes(
            b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 30000)) for v in mix)
        )
    return out


def build_mix(
    voice: Path,
    out: Path,
    duration: float,
    beat_starts: list[float],
    stat_beats: set[int] | None = None,
) -> Path:
    """Mix voice + music bed + SFX into one stereo wav for the renderer."""
    stat_beats = stat_beats or set()
    events: list[tuple[float, str]] = []
    for index, at in enumerate(beat_starts):
        if at <= 0.05 or at >= duration - 0.1:
            continue
        kind = "ding" if index in stat_beats else "pop"
        events.append((at, kind))
    clicks = _write_clicks(duration, events, voice.parent / "sfx.wav")

    inputs = ["-i", str(voice), "-i", str(clicks)]
    filters = ["[0:a]aresample=48000[voice]", "[1:a]aresample=48000[sfx]"]
    labels = ["[voice]", "[sfx]"]

    music = MUSIC_BED
    if music.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filters.append(
            f"[2:a]atrim=end={duration:.3f},asetpts=N/SR/T,"
            f"volume={MUSIC_LEVEL},aresample=48000[music]"
        )
        labels.append("[music]")

    joined = "".join(labels)
    filters.append(f"{joined}amix=inputs={len(labels)}:normalize=0,loudnorm=I=-16:TP=-2:LRA=11[a]")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[a]", "-ar", str(SR), str(out)],
        check=True,
        capture_output=True,
    )
    clicks.unlink(missing_ok=True)
    return out


def ensure_music_bed() -> bool:
    """Copy the music stem measured from reference video 19394, once."""
    if MUSIC_BED.exists():
        return True
    stem = config.ROOT / "ref-analysis" / "video-19394" / "stems" / "music.wav"
    if not stem.exists():
        return False
    shutil.copyfile(stem, MUSIC_BED)
    return True
