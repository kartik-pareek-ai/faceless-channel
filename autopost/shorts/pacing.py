"""Pacing of one Short: how many scenes, how long each scene holds."""
from __future__ import annotations

from ..pacing import Pacing

# One short is one scene list: first scene is the title, last scene is the end.
MIN_SCENES = 6
MAX_SCENES = 9
TARGET_SECONDS = (35, 55)

# Same numbers the renderer used before the split, now named per system.
SHORTS_PACING = Pacing(lead=0.32, pause=0.42, min_scene=2.6)
