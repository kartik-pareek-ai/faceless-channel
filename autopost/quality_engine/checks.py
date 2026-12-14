"""Small shared helpers for all quality checks."""
from __future__ import annotations

from .models import CRITICAL, INFO, MAJOR, MINOR, PASS, SKIPPED, WARNING, CheckResult

CAT_SCRIPT = "script"
CAT_RESEARCH = "research"
CAT_VISUAL = "visual"
CAT_AUDIO = "audio"
CAT_VIDEO = "video"


def ok(check_id, category, message, expected=None, actual=None, ref="", severity=INFO):
    return CheckResult(check_id, category, PASS, severity, message,
                       expected=expected, actual=actual, reference=ref)


def fail(check_id, category, message, expected=None, actual=None, ref="",
         severity=MAJOR, action=""):
    return CheckResult(check_id, category, "fail", severity, message,
                       expected=expected, actual=actual, reference=ref, action=action)


def warn(check_id, category, message, expected=None, actual=None, ref="",
         action="", severity=MINOR):
    return CheckResult(check_id, category, WARNING, severity, message,
                       expected=expected, actual=actual, reference=ref, action=action)


def skip(check_id, category, reason, expected=None, ref="", severity=INFO):
    return CheckResult(check_id, category, SKIPPED, severity, reason,
                       expected=expected, actual=None, reference=ref)


def scenes_of(script: dict) -> list[dict]:
    """All scenes in order, each tagged with its chapter index and position."""
    out = []
    chapters = script.get("chapters") if isinstance(script, dict) else None
    if not isinstance(chapters, list):
        return out
    for ci, chapter in enumerate(chapters):
        if not isinstance(chapter, dict):
            continue
        scenes = chapter.get("scenes")
        if not isinstance(scenes, list):
            continue
        for si, scene in enumerate(scenes):
            if isinstance(scene, dict):
                row = dict(scene)
                row["_chapter"] = ci
                row["_pos"] = si
                out.append(row)
    return out


def say_of(scene: dict) -> str:
    return str(scene.get("say") or "").strip()


def show_of(scene: dict) -> dict:
    show = scene.get("show")
    return show if isinstance(show, dict) else {}


def template_of(scene: dict) -> str:
    return str(show_of(scene).get("t") or "").strip().lower()


def is_visual_only(scene: dict) -> bool:
    """Scenes the renderer holds with no narration (cards).

    Mirrors paper._scene_voice_dur: empty ``say`` means visual-only.
    """
    return say_of(scene) == ""
