"""Light FFmpeg and renderer smoke tests on a tiny synthetic fixture."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from autopost import paper

HAVE_FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg is not installed")
def test_ffmpeg_builds_a_tiny_playable_clip(tmp_path):
    out = tmp_path / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "testsrc=size=180x320:rate=15", "-t", "1",
         "-pix_fmt", "yuv420p", str(out)],
        check=True,
    )
    assert out.stat().st_size > 0
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(out)],
        capture_output=True, text=True, check=True,
    )
    assert 0.5 < float(probe.stdout.strip()) < 2.0


def test_paper_renders_one_still_frame():
    scene = {"show": {"t": "title", "kicker": "TEST", "title": "A TEST TITLE",
                      "sub": "one small line"}}
    img = paper.still(scene, 0, 1, 11, 0.5)
    assert img.size == (1080, 1920)
