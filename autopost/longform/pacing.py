"""Pacing and shape of one long video: five chapters, 6-9 minutes."""
from __future__ import annotations

from ..pacing import Pacing

CHAPTERS = 5
MIN_SCENES_PER_CHAPTER = 12
MAX_SCENES_PER_CHAPTER = 16
TARGET_SECONDS = (360, 540)      # the owner's 6-9 minute target
WARN_SECONDS = (300, 660)        # 5-10 min: outside this, the log says so

# Same numbers the paper renderer used before the split, now named per system.
LONG_PACING = Pacing(lead=0.32, pause=0.42, min_scene=2.6)


def duration_report(seconds: float) -> str:
    """One short log line that says whether a render hit the target."""
    low, high = TARGET_SECONDS
    if low <= seconds <= high:
        return f"{seconds / 60:.1f} min: inside the {low // 60}-{high // 60} minute target"
    return (f"{seconds / 60:.1f} min: outside the {low // 60}-{high // 60} minute target "
            f"(warning only, the video is kept)")
