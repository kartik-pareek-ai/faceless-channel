"""Stickman-Studio inspired choreography helper (MIT, Atharv Hatwar).

Maps elapsed time to a looping walk/pose cycle so a character never freezes.
"""
from __future__ import annotations

POSE_CYCLE = ("STAND", "WALK_RIGHT", "WALK_RIGHT", "POINT_RIGHT", "WALK_LEFT", "WAVE")


def pose_at(t: float, step: float = 0.7) -> str:
    if step <= 0:
        return POSE_CYCLE[0]
    idx = int(t / step) % len(POSE_CYCLE)
    return POSE_CYCLE[idx]


def hand_swing(t: float, amp: float = 18.0) -> float:
    import math
    return math.sin(t * 2.4) * amp
