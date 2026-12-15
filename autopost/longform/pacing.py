"""Pacing and shape of one long video: five chapters, 2-5 minutes.

Strict duration rule: the final encoded video must be 120-300 seconds
(target about 3-4 minutes). Anything outside that fails quality
validation and is never published; see ``render_spec.LONG_FORM`` and
``quality_engine.video_checks``. Scene counts are sized to that runtime.
Measured on the real production voice (run 49421728961, 14 Dec 2026):
643 words spoke in 294.8 seconds of audio, about 131 words per minute,
and the render added about 8.5 seconds of pauses, giving a 303.3 second
video that the strict rule correctly rejected. So the word budget is
450-550 words total (20-24 words per narration line), 4 scenes per
chapter (20 total). That lands near 210-260 seconds: safely inside
120-300 with real margin on both sides. The old 500-750 word target at
25-40 words per line, and the 12-16 scenes per chapter before it, are
gone: they could only overshoot the ceiling.
"""
from __future__ import annotations

from ..pacing import Pacing

CHAPTERS = 5
MIN_SCENES_PER_CHAPTER = 4
MAX_SCENES_PER_CHAPTER = 4
TARGET_WORDS = (450, 550)        # whole script; measured ~131 wpm -> 206-252s voice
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
