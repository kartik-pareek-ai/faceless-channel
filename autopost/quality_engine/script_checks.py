"""Pre-render script and structure checks. Read-only, never rewrites."""
from __future__ import annotations

import re

from .checks import CRITICAL, MAJOR, MINOR, fail, ok, scenes_of, say_of, show_of, skip, template_of, warn

MIN_NARRATION_WORDS = 2


def check_script(script, profile) -> list:
    out = []
    if not isinstance(script, dict) or not script:
        out.append(fail("script.missing", "script", "script data is missing",
                        expected="script dict", actual=type(script).__name__,
                        severity=CRITICAL,
                        action="Generate the script again before rendering."))
        return out
    if not str(script.get("title") or "").strip():
        out.append(fail("script.title", "script", "script has no title",
                        expected="non-empty title", actual=script.get("title"),
                        ref="script", severity=CRITICAL, action="Add the video title to the script."))

    chapters = script.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        out.append(fail("script.chapters", "script", "script has no chapters",
                        expected="at least one chapter", actual=chapters,
                        ref="script", severity=CRITICAL,
                        action="Repair the script scene plan."))
        return out

    scenes = scenes_of(script)
    out.append(ok("script.present", "script", f"script found with {len(scenes)} scenes",
                  expected=">=1 scene", actual=len(scenes)))
    if not scenes:
        out.append(fail("script.scenes_empty", "script", "script has chapters but no scenes",
                        expected=">=1 scene", actual=0, ref="script",
                        action="Add scenes to the script before rendering."))
        return out

    # identifiers: explicit ids must be unique; paper assigns positional ids.
    seen: dict[str, int] = {}
    dupes = []
    for pos, scene in enumerate(scenes):
        sid = str(scene.get("id") or "").strip()
        if sid:
            if sid in seen:
                dupes.append(sid)
            seen[sid] = pos
    if dupes:
        out.append(fail("script.duplicate_ids", "script",
                        "duplicate scene identifiers", expected="unique ids",
                        actual=sorted(set(dupes))[:5], ref=f"scenes {dupes[:1]}",
                        action="Give each scene a unique identifier."))
    else:
        out.append(ok("script.ids_unique", "script",
                      "scene identifiers are unique" if seen else
                      "scenes have no explicit ids (renderer assigns positions)",
                      expected="unique ids", actual=len(seen) or "positional"))

    # ordering + required fields + narration
    for pos, scene in enumerate(scenes):
        ref = f"scene {pos + 1} (chapter {scene['_chapter'] + 1})"
        if not isinstance(scene.get("show"), dict):
            out.append(fail("script.scene_show", "script",
                            "scene has no visual show data", expected="show dict",
                            actual=scene.get("show"), ref=ref,
                            action="Add the show/visual data for this scene."))
        if "say" not in scene:
            out.append(fail("script.scene_say_field", "script",
                            "scene has no say field", expected="say field",
                            actual=None, ref=ref,
                            action="Add the narration text or mark the scene visual-only."))
            continue
        say = say_of(scene)
        words = len(say.split())
        if not say:
            # Empty narration is allowed only for structural cards.
            t = template_of(scene)
            if t in {"title", "big", "end", "chapter", "part"}:
                continue
            out.append(warn("script.empty_narration", "script",
                            "scene has empty narration", expected="narration or a card",
                            actual="", ref=ref,
                            action="Add narration, or make this a structural card."))
        elif words < MIN_NARRATION_WORDS:
            out.append(warn("script.short_narration", "script",
                            "scene narration is very short", expected=f">={MIN_NARRATION_WORDS} words",
                            actual=words, ref=ref,
                            action="Lengthen the narration for this scene."))
    out.append(ok("script.scene_fields", "script", "scene fields checked",
                  expected="show + say fields", actual=len(scenes)))
    out.extend(_structure(script, profile))
    return out


def _structure(script, profile) -> list:
    out = []
    chapters = script.get("chapters") or []
    if profile.name == "shorts":
        out.append(ok("shorts.structure", "script",
                      f"shorts script has {len(chapters)} chapter block(s), "
                      f"{len(scenes_of(script))} scenes (no fixed scene-count rule)",
                      expected="existing shorts constraints",
                      actual={"chapters": len(chapters), "scenes": len(scenes_of(script))}))
        # Existing spec duration window is a render-spec matter; the planned
        # duration is checked in audio checks from measured timing.
        return out

    # Long-form: exactly five chapters, 4 scenes each, boundary cards.
    # The range comes from the profile, which reads the pacing constants.
    if len(chapters) != profile.chapters:
        out.append(fail("long.chapter_count", "script",
                        "long-form must have exactly five chapters",
                        expected=profile.chapters, actual=len(chapters), ref="chapters",
                        severity=CRITICAL,
                        action="Repair the chapter plan to five chapters."))
        return out
    out.append(ok("long.chapter_count", "script", "long-form has five chapters",
                  expected=profile.chapters, actual=len(chapters)))

    titles = [str(c.get("title") or "").strip() for c in chapters if isinstance(c, dict)]
    if len(titles) != len(chapters) or any(not t for t in titles):
        out.append(fail("long.chapter_titles", "script",
                        "every chapter needs a title", expected="5 titles",
                        actual=titles, ref="chapters",
                        action="Add the missing chapter titles."))
    elif len({t.lower() for t in titles}) != len(titles):
        out.append(warn("long.chapter_titles_unique", "script",
                        "chapter titles repeat", expected="unique titles",
                        actual=titles, ref="chapters",
                        action="Give each chapter its own title."))

    for ci, chapter in enumerate(chapters):
        scenes = chapter.get("scenes") if isinstance(chapter, dict) else None
        count = len(scenes) if isinstance(scenes, list) else 0
        ref = f"chapter {ci + 1}"
        if not (profile.min_scenes_per_chapter <= count <= profile.max_scenes_per_chapter):
            out.append(fail("long.chapter_scene_count", "script",
                            f"chapter has {count} scenes, expected "
                            f"{profile.min_scenes_per_chapter}-{profile.max_scenes_per_chapter}",
                            expected=[profile.min_scenes_per_chapter,
                                      profile.max_scenes_per_chapter],
                            actual=count, ref=ref, severity=CRITICAL,
                            action="Repair the chapter scene plan."))
        else:
            out.append(ok("long.chapter_scene_count", "script",
                          f"chapter scene count is {count}", expected=f"{profile.min_scenes_per_chapter}-{profile.max_scenes_per_chapter}",
                          actual=count, ref=ref))
        out.extend(_boundary_checks(chapter, ci, profile))
    return out


def _card(scene) -> str:
    return template_of(scene) if isinstance(scene, dict) else ""


def _part_number(scene):
    n = show_of(scene).get("n")
    try:
        return int(n)
    except (TypeError, ValueError):
        return None


def _boundary_checks(chapter, ci, profile) -> list:
    out = []
    scenes = chapter.get("scenes") or []
    if not scenes:
        return out
    ref = f"chapter {ci + 1}"
    total = profile.chapters

    if ci == 0:
        if _card(scenes[0]) != "title":
            out.append(fail("long.opening_title", "script",
                            "chapter 1 must open with the title card",
                            expected="title", actual=_card(scenes[0]) or None, ref=ref,
                            action="Put the title card first in chapter 1."))
        else:
            out.append(ok("long.opening_title", "script", "chapter 1 opens with the title card",
                          expected="title", actual="title", ref=ref))
    else:
        want = ci + 1
        got_t, got_n = _card(scenes[0]), _part_number(scenes[0])
        if got_t != "big" or got_n != want:
            out.append(fail("long.opening_part", "script",
                            f"chapter {want} must open with its PART card",
                            expected={"t": "big", "n": want},
                            actual={"t": got_t or None, "n": got_n}, ref=ref,
                            severity=CRITICAL,
                            action=f"Repair the opening card to PART {want}."))
        else:
            out.append(ok("long.opening_part", "script",
                          f"chapter {want} opens with PART {want}",
                          expected={"t": "big", "n": want},
                          actual={"t": "big", "n": want}, ref=ref))

    if ci < total - 1:
        want = ci + 2
        got_t, got_n = _card(scenes[-1]), _part_number(scenes[-1])
        if got_t != "big" or got_n != want:
            out.append(fail("long.closing_part", "script",
                            f"chapter {ci + 1} must close with the PART {want} card",
                            expected={"t": "big", "n": want},
                            actual={"t": got_t or None, "n": got_n}, ref=ref,
                            severity=CRITICAL,
                            action=f"Repair the closing card to PART {want}."))
        else:
            out.append(ok("long.closing_part", "script",
                          f"chapter {ci + 1} closes with PART {want}",
                          expected={"t": "big", "n": want},
                          actual={"t": "big", "n": want}, ref=ref))
        stray = [i + 1 for i, s in enumerate(scenes) if _card(s) == "end"]
        if stray:
            out.append(fail("long.stray_end_cards", "script",
                            "end card appears before the final chapter",
                            expected="no end cards in chapters 1-4", actual=stray,
                            ref=ref, action="Change stray end cards to PART cards."))
    else:
        if _card(scenes[-1]) != "end":
            out.append(fail("long.closing_end", "script",
                            "final chapter must close with the end card",
                            expected="end", actual=_card(scenes[-1]) or None, ref=ref,
                            action="Put the end card last in chapter 5."))
        else:
            out.append(ok("long.closing_end", "script", "final chapter closes with the end card",
                          expected="end", actual="end", ref=ref))
    return out
