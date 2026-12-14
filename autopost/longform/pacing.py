"""Pacing and shape of one long video: five chapters, 2-5 minutes.

Strict duration rule: the final encoded video must be 120-300 seconds
(target about 3-4 minutes). Anything outside that fails quality
validation and is never published; see ``render_spec.LONG_FORM`` and
``quality_engine.video_checks``. Scene counts are sized to that runtime:
a 25-40 word narration line at the channel voice rate takes roughly
10-17 seconds, so 4 scenes per chapter (20 total) lands near 200-260
seconds including lead/pause. The old 12-16 scenes per chapter (60-80
scenes, 6-9 minutes) is gone: it cost 60-80 TTS calls and thousands of
rendered frames for narration the runtime cannot carry.
"""
from __future__ import annotations

from ..pacing import Pacing

CHAPTERS = 5
MIN_SCENES_PER_CHAPTER = 4
MAX_SCENES_PER_CHAPTER = 5
TARGET_SECONDS = (180, 240)      # about 3-4 minutes
MIN_SECONDS = 120.0              # hard floor: must fail below this
MAX_SECONDS = 300.0              # hard ceiling: must fail above this
WARN_SECONDS = (MIN_SECONDS, MAX_SECONDS)

# Same numbers the paper renderer used before the split, now named per system.
LONG_PACING = Pacing(lead=0.32, pause=0.42, min_scene=2.6)


def in_range(seconds: float) -> bool:
    """True only inside the hard 120-300 second publication window."""
    return MIN_SECONDS <= float(seconds) <= MAX_SECONDS


def duration_report(seconds: float) -> str:
    """One short log line that says whether a render hit the hard window."""
    low, high = WARN_SECONDS
    if low <= seconds <= high:
        return (f"{seconds / 60:.1f} min: inside the strict 2-5 minute "
                f"window ({low:.0f}-{high:.0f}s)")
    return (f"{seconds / 60:.1f} min: OUTSIDE the strict 2-5 minute window "
            f"({low:.0f}-{high:.0f}s) - quality validation must fail this video")
