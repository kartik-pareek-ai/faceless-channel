"""Stickman-Studio inspired choreography helper (MIT, Atharv Hatwar).

Maps elapsed time to looping walk/wave/hand/idle cycles so characters never
freeze. Includes helpers for hand swing and idle bob.
"""
from __future__ import annotations

import math

WALK_CYCLE = ("WALK_RIGHT", "WALK_RIGHT", "STAND", "WALK_LEFT", "WALK_LEFT", "STAND")
WAVE_CYCLE = ("STAND", "WAVE", "WAVE", "STAND")
HAND_CYCLE = ("STAND", "POINT_RIGHT", "POINT_RIGHT", "STAND")
IDLE_CYCLE = ("STAND", "STAND", "STAND")


def pose_at(t: float, mode: str = "walk", step: float = 0.6) -> str:
    if step <= 0:
        return "STAND"
    cycles = {
        "walk": WALK_CYCLE,
        "wave": WAVE_CYCLE,
        "hand": HAND_CYCLE,
        "idle": IDLE_CYCLE,
    }
    cyc = cycles.get(mode, WALK_CYCLE)
    idx = int(t / step) % len(cyc)
    return cyc[idx]


def hand_swing(t: float, amp: float = 18.0) -> float:
    return math.sin(t * 2.4) * amp


def idle_bob(t: float, amp: float = 3.0) -> float:
    return math.sin(t * 1.8) * amp
