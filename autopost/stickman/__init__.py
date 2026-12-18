"""Stickman-Studio (MIT) adapted helpers for the faceless ink/paper pipeline.

This package vendors small, focused pieces of the Stickman-Studio project
(https://github.com/atharv01h/Stickman-Studio, copyright Atharv Hatwar,
MIT license) so the faceless channel can reuse its stickman kinematics,
procedural object engine and timeline ideas without depending on the full
desktop app. See docs/STICKMAN_STUDIO_ATTRIBUTION.md for full credit.

Only adapted (ink-friendly) subsets are vendored here; the original
repository is never modified.
"""
from __future__ import annotations

__all__ = ["ink_style", "kinematics"]