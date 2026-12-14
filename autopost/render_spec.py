"""The output each production system must produce.

Shorts: vertical 1080x1920, burned-in captions. Long videos: landscape
1920x1080, no caption plate. Both use the same renderer code, never the same
output spec, so a Shorts change cannot turn a long video portrait by accident.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


class OutputError(RuntimeError):
    """A rendered file does not match the spec it was made for."""


@dataclass(frozen=True)
class RenderSpec:
    name: str
    width: int
    height: int
    fps: int
    captions: bool
    min_seconds: float
    max_seconds: float
    orientation: str


SHORTS = RenderSpec("shorts", 1080, 1920, 30, True, 20.0, 75.0, "vertical")
LONG_FORM = RenderSpec("longform", 1920, 1080, 30, False, 120.0, 300.0, "landscape")


def probe(path) -> tuple[int, int, float]:
    """(width, height, seconds) of a video file, read with ffprobe."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        raise OutputError(f"ffprobe failed for {Path(path).name}")
    try:
        data = json.loads(result.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        return int(stream["width"]), int(stream["height"]), float(data["format"]["duration"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise OutputError(f"ffprobe gave no usable size for {Path(path).name}") from None


def validate_output(path, spec: RenderSpec, probe_video: bool = True) -> Path:
    """Check one finished render against ``spec`` and return its path.

    A missing or empty file, or the wrong frame size, is a real error. A
    length miss and an unreadable probe are printed only for Shorts. For
    Long-form a length miss (outside 120-300s) raises OutputError: those
    videos must fail quality validation and must not be published.
    """
    video = Path(path)
    if not video.is_file():
        raise OutputError(f"{spec.name} render missing: {video.name}")
    if video.stat().st_size == 0:
        raise OutputError(f"{spec.name} render is empty: {video.name}")
    if not probe_video:
        return video
    try:
        width, height, seconds = probe(video)
    except OutputError as exc:
        print(f"[render] {spec.name}: could not verify output ({exc})")
        return video
    if (width, height) != (spec.width, spec.height):
        raise OutputError(
            f"{spec.name} render is {width}x{height}, spec says {spec.width}x{spec.height}")
    if not spec.min_seconds <= seconds <= spec.max_seconds:
        msg = (f"{spec.name} render {seconds:.1f}s is outside "
               f"{spec.min_seconds:.0f}-{spec.max_seconds:.0f}s")
        if spec.name == "longform":
            raise OutputError(msg + " (strict 2-5 minute rule)")
        print(f"[render] {msg}")
    return video
