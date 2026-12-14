"""Visual quality checks from composition metadata and the render spec.

Only deterministic metadata is judged. Anything that needs real frame
inspection (true text overflow, blank-looking frames) is reported as
skipped or a manual-review warning, never as a fabricated pass.
"""
from __future__ import annotations

from pathlib import Path

from ..sketch import ICONS as SKETCH_ICONS
from ..visual import composition
from .checks import CRITICAL, MAJOR, MINOR, fail, ok, scenes_of, show_of, skip, template_of, warn

CATEGORY = "visual"
MAX_REPEAT_RATIO = 0.8


def check_visual(script, profile, vdir=None, canvas=None) -> list:
    out = []
    spec = profile.spec
    if canvas is not None:
        try:
            w, h = int(canvas[0]), int(canvas[1])
        except (TypeError, ValueError, IndexError):
            out.append(fail("visual.canvas_invalid", CATEGORY, "canvas size is invalid",
                            expected=[spec.width, spec.height], actual=canvas,
                            ref="canvas", action="Correct the render specification."))
        else:
            if (w, h) != (spec.width, spec.height):
                out.append(fail("visual.canvas_mismatch", CATEGORY,
                                "canvas does not match the format profile",
                                expected=[spec.width, spec.height], actual=[w, h],
                                ref="canvas", severity=CRITICAL,
                                action="Correct the render specification canvas."))
            else:
                out.append(ok("visual.canvas", CATEGORY, "canvas matches the profile",
                              expected=[spec.width, spec.height], actual=[w, h], ref="canvas"))
    else:
        out.append(skip("visual.canvas", CATEGORY,
                        "no canvas supplied; render spec checked instead of real pixels"))

    # Orientation isolation at spec level.
    if profile.name == "shorts" and spec.orientation != "vertical":
        out.append(fail("visual.orientation", CATEGORY, "shorts profile is not vertical",
                        expected="vertical", actual=spec.orientation, ref="profile",
                        action="Use the shorts render specification."))
    if profile.name == "longform" and spec.orientation != "landscape":
        out.append(fail("visual.orientation", CATEGORY, "long-form profile is not landscape",
                        expected="landscape", actual=spec.orientation, ref="profile",
                        action="Use the long-form render specification."))

    if not isinstance(script, dict):
        out.append(skip("visual.scenes", CATEGORY, "no script to inspect for visuals"))
        return out
    scenes = scenes_of(script)
    if not scenes:
        out.append(fail("visual.no_scenes", CATEGORY, "no scenes to check visually",
                        expected=">=1 scene", actual=0, ref="script",
                        action="Add scenes before rendering."))
        return out

    layout_counts: dict[str, int] = {}
    bad_layouts = bad_focus = bad_motion = bad_transition = 0
    bad_icons: list[str] = []
    for pos, scene in enumerate(scenes):
        ref = f"scene {pos + 1}"
        show = show_of(scene)
        layout = str(show.get("layout") or template_of(scene) or "").strip().lower()
        if layout:
            layout_counts[layout] = layout_counts.get(layout, 0) + 1
        if layout and layout not in profile.layouts:
            bad_layouts += 1
            out.append(warn("visual.unsupported_layout", CATEGORY,
                            "scene layout is not supported for this format",
                            expected=sorted(profile.layouts), actual=layout, ref=ref,
                            action="Use a layout supported by this format."))
        raw_focus = show.get("focus")
        if raw_focus is not None:
            valid = isinstance(raw_focus, (list, tuple)) and len(raw_focus) == 2
            if valid:
                try:
                    fx, fy = float(raw_focus[0]), float(raw_focus[1])
                    valid = 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0
                except (TypeError, ValueError):
                    valid = False
            if not valid:
                bad_focus += 1
                out.append(fail("visual.focus_invalid", CATEGORY,
                                "focus point is invalid (want two values in 0..1)",
                                expected="[0..1, 0..1]", actual=raw_focus, ref=ref,
                                action="Set focus to the centre or a safe point in the frame."))
        motion = str(show.get("motion") or "auto").strip().lower()
        if motion not in composition.MOTION_KINDS:
            bad_motion += 1
            out.append(warn("visual.motion_invalid", CATEGORY, "unsupported motion value",
                            expected=list(composition.MOTION_KINDS), actual=motion, ref=ref,
                            action="Use auto, pan, zoom or still."))
        raw_tr = show.get("transition")
        if raw_tr is not None:
            tr = raw_tr if isinstance(raw_tr, dict) else {"name": raw_tr}
            name = str(tr.get("name") or "").strip().lower()
            if name and name not in composition.TRANSITIONS:
                bad_transition += 1
                out.append(warn("visual.transition_invalid", CATEGORY,
                                "unsupported transition name",
                                expected=list(composition.TRANSITIONS), actual=name, ref=ref,
                                action="Use fade, dissolve or another supported transition."))
            secs = tr.get("seconds")
            if secs is not None:
                try:
                    s = float(secs)
                except (TypeError, ValueError):
                    s = -1.0
                if not (composition.MIN_TRANSITION_SECONDS <= s <= composition.MAX_TRANSITION_SECONDS):
                    bad_transition += 1
                    out.append(warn("visual.transition_seconds", CATEGORY,
                                    "transition seconds outside the allowed band (renderer clamps)",
                                    expected=[composition.MIN_TRANSITION_SECONDS,
                                              composition.MAX_TRANSITION_SECONDS],
                                    actual=secs, ref=ref,
                                    action="Keep transition seconds within the allowed band."))
        for icon in (show.get("icons") or []):
            if isinstance(icon, str) and icon not in SKETCH_ICONS:
                bad_icons.append(icon)
    if not bad_layouts:
        out.append(ok("visual.layouts", CATEGORY, "scene layouts are supported",
                      expected="supported layouts", actual=len(layout_counts), ref="scenes"))
    out.append(ok("visual.metadata", CATEGORY, "focus/motion/transition metadata checked",
                  expected="valid metadata",
                  actual={"bad_focus": bad_focus, "bad_motion": bad_motion,
                          "bad_transition": bad_transition},
                  ref="scenes"))
    if bad_icons:
        out.append(warn("visual.icons_unknown", CATEGORY,
                        "scenes reference icons the sketch library does not have",
                        expected="known icons", actual=sorted(set(bad_icons))[:5],
                        ref="scenes", action="Replace unknown icons with supported ones."))

    # Repeated compositions: deterministic metadata signal only.
    if scenes:
        top = max(layout_counts.values()) if layout_counts else 0
        ratio = top / len(scenes)
        if len(scenes) >= 6 and ratio > MAX_REPEAT_RATIO:
            out.append(warn("visual.repeated_compositions", CATEGORY,
                            "one layout dominates this video",
                            expected=f"top layout share <= {MAX_REPEAT_RATIO}",
                            actual=round(ratio, 3), ref="scenes",
                            action="Vary scene layouts where it helps the story."))
        else:
            out.append(ok("visual.repetition", CATEGORY, "layouts are not all the same",
                          expected=f"top layout share <= {MAX_REPEAT_RATIO}",
                          actual=round(ratio, 3) if scenes else 0, ref="scenes"))

    # Text-safe margins: metadata cannot prove real overflow.
    out.append(warn("visual.text_safe_area", CATEGORY,
                    "text-safe margins need manual review (no frame inspection was done)",
                    expected=composing_safe(spec), actual="not measured", ref="all scenes",
                    action="Check titles and captions stay inside the safe margins."))
    out.append(skip("visual.text_overflow", CATEGORY,
                    "text overflow cannot be measured reliably without frame inspection"))
    out.append(skip("visual.blank_scenes", CATEGORY,
                    "blank-looking frames cannot be detected without frame inspection"))
    out.append(skip("visual.pixel_qa", CATEGORY,
                    "pixel-perfect visual QA was not performed (no frame inspection)"))

    # Optional referenced image assets next to the script.
    if vdir is not None:
        out.extend(_asset_checks(script, Path(vdir)))
    return out


def composing_safe(spec) -> dict:
    return composition.safe_margins(spec)


def _asset_checks(script, vdir: Path) -> list:
    out = []
    refs: list[str] = []
    for scene in scenes_of(script):
        for key in ("image", "img", "asset", "file"):
            val = show_of(scene).get(key)
            if isinstance(val, str) and val.strip():
                refs.append(val.strip())
    if not refs:
        out.append(ok("visual.assets", CATEGORY, "no external image assets referenced",
                      expected="none referenced", actual=0, ref="scenes"))
        return out
    missing = [r for r in refs if not (vdir / r).is_file()]
    if missing:
        out.append(fail("visual.asset_missing", CATEGORY,
                        "referenced image asset is missing",
                        expected="asset exists", actual=missing[:5], ref="scenes",
                        action="Replace or regenerate the missing asset."))
    else:
        out.append(ok("visual.assets", CATEGORY, "referenced assets exist",
                      expected="all present", actual=len(refs), ref="scenes"))
    tiny = [r for r in refs if (vdir / r).exists() and (vdir / r).stat().st_size < 1024]
    if tiny:
        out.append(fail("visual.asset_too_small", CATEGORY,
                        "referenced asset is empty or truncated",
                        expected=">=1024 bytes", actual=tiny[:5], ref="scenes",
                        action="Replace or regenerate the asset."))
    return out
