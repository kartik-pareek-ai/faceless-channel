"""Renders the final 1080x1920 video with ffmpeg.

Each beat is a still slide. Beats are joined with short dissolve/wipe
transitions like the reference videos, the lip-syncing cartoon avatar sits
at the bottom corner, and the captions are burned in.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

WIDTH = 1080
HEIGHT = 1920
FPS = 30
AVATAR_HEIGHT = 620
AVATAR_X = 700  # bottom-right corner, like the reference videos
ZOOM = "min(1+0.00018*on,1.09)"
TRANSITION = 0.25  # seconds, dissolve/wipe between beats


class RenderError(RuntimeError):
    pass


def _run(args: list[str], cwd: Path) -> None:
    result = subprocess.run(
        args, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-12:]
        raise RenderError("ffmpeg failed:\n" + "\n".join(tail))


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        raise RenderError(f"could not read the duration of {path.name}") from None


def _slide_clip(image: Path, seconds: float, out: Path, work: Path) -> None:
    big_w, big_h = WIDTH + 108, HEIGHT + 192
    _run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            image.name,
            "-t",
            f"{max(seconds, 0.6):.3f}",
            "-vf",
            f"scale={big_w}:{big_h},"
            f"zoompan=z='{ZOOM}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            out.name,
        ],
        work,
    )


def _join_with_transitions(clips: list[Path], total: float, work: Path) -> Path:
    """Join beat clips with xfade dissolves, alternating a wipe."""
    if len(clips) == 1:
        return clips[0]
    inputs: list[str] = []
    for clip in clips:
        inputs += ["-i", clip.name]
    filters: list[str] = []
    offsets: list[float] = []
    # Each beat clip already contains its own duration; xfade eats TRANSITION
    # seconds from the overlap, so offsets shrink by TRANSITION each step.
    run = 0.0
    labels: list[str] = []
    durations: list[float] = []
    for clip in clips:
        durations.append(probe_duration(work / clip.name))
    offset = durations[0] - TRANSITION
    offsets.append(offset)
    for index in range(1, len(clips)):
        kind = "fade" if index % 2 == 1 else "wipeleft"
        left = "[0:v]" if index == 1 else f"[x{index - 1}]"
        if index == 1:
            filters.append(
                f"[0:v][1:v]xfade=transition={kind}:duration={TRANSITION}:offset={offsets[-1]:.3f}[x1]"
            )
        else:
            filters.append(
                f"[x{index - 1}][{index}:v]xfade=transition={kind}:duration={TRANSITION}:offset={offsets[-1]:.3f}[x{index}]"
            )
        if index < len(durations) - 1:
            offsets.append(offsets[-1] + durations[index] - TRANSITION)
    last = f"[x{len(clips) - 1}]"
    _run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", last, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "joined.mp4"],
        work,
    )
    return work / "joined.mp4"


def render(
    work: Path,
    audio: Path,
    subtitles: Path,
    slides: list[tuple[Path, float]],
    avatar_frames: Path,
    out_path: Path,
) -> Path:
    if not slides:
        raise RenderError("no slides to render")

    clips: list[str] = []
    for index, (image, seconds) in enumerate(slides):
        clip = work / f"beat_{index:02d}.mp4"
        _slide_clip(image, seconds, clip, work)
        clips.append(clip.name)

    duration = probe_duration(audio)
    joined = _join_with_transitions([work / name for name in clips], duration, work)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            joined.name,
            "-i",
            audio.name,
            "-framerate",
            str(FPS),
            "-i",
            str(avatar_frames / "f%05d.png"),
            "-filter_complex",
            f"[2:v]format=rgba,scale=-1:{AVATAR_HEIGHT}[av];"
            f"[0:v][av]overlay=x={AVATAR_X}:y=H-h:format=auto:alpha=1,"
            f"subtitles={subtitles.name}[v]",
            "-map",
            "[v]",
            "-map",
            "1:a",
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            out_path.name,
        ],
        work,
    )
    return work / out_path.name
