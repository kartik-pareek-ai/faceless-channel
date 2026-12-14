"""How long a scene holds on screen.

The data type is shared; the numbers are not. The Shorts system and the long
video system each own their pacing (``autopost.shorts.pacing`` and
``autopost.longform.pacing``) and write it into the script. The renderer only
reads that block, so one system can change pace without touching the other.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

DEFAULT_LEAD = 0.32          # silence before the narrator starts a scene
DEFAULT_PAUSE = 0.42         # breath after a scene
DEFAULT_MIN_SCENE = 2.6


@dataclass(frozen=True)
class Pacing:
    lead: float = DEFAULT_LEAD
    pause: float = DEFAULT_PAUSE
    min_scene: float = DEFAULT_MIN_SCENE

    def as_dict(self) -> dict:
        return asdict(self)


def from_script(script: dict) -> Pacing:
    """Pacing from a script's ``pacing`` block, else the old defaults."""
    raw = (script or {}).get("pacing")
    if not isinstance(raw, dict):
        return Pacing()

    def num(key: str, default: float) -> float:
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError):
            return default
        return value if value >= 0 else default

    return Pacing(lead=num("lead", DEFAULT_LEAD),
                  pause=num("pause", DEFAULT_PAUSE),
                  min_scene=num("min_scene", DEFAULT_MIN_SCENE))
