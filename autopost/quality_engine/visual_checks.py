"""Visual quality checks from composition metadata and the render spec.

Only deterministic metadata is judged. Anything that needs real frame
inspection (true text overflow, blank-looking frames) is reported as
skipped or a manual-review warning, never as a fabricated pass.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

from ..sketch import ICONS as SKETCH_ICONS
from .. import render_engine
from ..longform import layouts as long_layouts
from ..shorts import layouts as short_layouts
from ..visual import composition
from .checks import CRITICAL, MAJOR, MINOR, fail, ok, scenes_of, show_of, skip, template_of, warn

CATEGORY = "visual"
MAX_REPEAT_RATIO = 0.8


FRAME_WIDTH = 160
FRAME_HEIGHT = 90
FRAME_SAMPLE_SECONDS = 5
MAX_FRAME_SAMPLES = 60
BLACK_MEAN_LUMA = 12.0
BLACK_PIXEL_FRACTION = 0.99
UNIFORM_STDDEV = 1.0


def _sample_frame_metrics(video_path: Path, duration: float) -> list[dict]:
    if shutil.which("ffmpeg") is None:
        raise FileNotFoundError("ffmpeg is not installed")
    frame_count = min(MAX_FRAME_SAMPLES,
                      max(1, math.ceil(duration / FRAME_SAMPLE_SECONDS)))
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video_path),
         "-vf", f"fps=1/{FRAME_SAMPLE_SECONDS},"
                f"scale={FRAME_WIDTH}:{FRAME_HEIGHT}:flags=area",
         "-frames:v", str(frame_count), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=120, check=False,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace").splitlines()[-1:] or ["decode failed"]
        raise RuntimeError(f"ffmpeg frame decode failed: {detail[0][:240]}")
    frame_bytes = FRAME_WIDTH * FRAME_HEIGHT * 3
    if not result.stdout or len(result.stdout) % frame_bytes:
        raise RuntimeError("ffmpeg returned an incomplete frame sample")

    metrics = []
    for index in range(len(result.stdout) // frame_bytes):
        frame = result.stdout[index * frame_bytes:(index + 1) * frame_bytes]
        luminance = []
        dark = 0
        for offset in range(0, frame_bytes, 3):
            red, green, blue = frame[offset:offset + 3]
            value = 0.2126 * red + 0.7152 * green + 0.0722 * blue
            luminance.append(value)
            dark += value < BLACK_MEAN_LUMA
        mean = sum(luminance) / len(luminance)
        variance = sum((value - mean) ** 2 for value in luminance) / len(luminance)
        metrics.append({
            "time_seconds": index * FRAME_SAMPLE_SECONDS,
            "mean_luma": round(mean, 2),
            "stddev_luma": round(math.sqrt(variance), 2),
            "dark_pixel_fraction": round(dark / len(luminance), 4),
        })
    return metrics


def _frame_checks(video_path, profile, probe_fn=None) -> list:
    if video_path is None:
        reason = "no rendered video supplied"
        return [
            skip("visual.text_safe_area", CATEGORY, reason),
            skip("visual.text_overflow", CATEGORY, reason),
            skip("visual.blank_scenes", CATEGORY, reason),
            skip("visual.pixel_qa", CATEGORY, reason),
        ]
    path = Path(video_path)
    if not path.is_file():
        return [
            fail("visual.frame_decode", CATEGORY,
                 "rendered video is missing; frame QA cannot run",
                 expected="readable video", actual=path.name, ref=path.name,
                 action="Regenerate the video before evaluating its frames."),
            skip("visual.text_safe_area", CATEGORY, "rendered video is missing"),
            skip("visual.text_overflow", CATEGORY, "rendered video is missing"),
            skip("visual.blank_scenes", CATEGORY, "rendered video is missing"),
            skip("visual.pixel_qa", CATEGORY, "rendered video is missing"),
        ]
    probe = probe_fn or render_engine.probe_media
    info = probe(path)
    if not info or float(info.get("duration") or 0) <= 0:
        return [
            fail("visual.video_probe", CATEGORY,
                 "video probe failed; frame QA could not run and publication is blocked",
                 expected="valid video probe with duration", actual=None, ref=path.name,
                 action="Fix the artifact or ffprobe and evaluate again."),
            skip("visual.text_safe_area", CATEGORY, "video duration is unavailable"),
            skip("visual.text_overflow", CATEGORY, "video duration is unavailable"),
            skip("visual.blank_scenes", CATEGORY, "video duration is unavailable"),
            skip("visual.pixel_qa", CATEGORY, "video duration is unavailable"),
        ]
    try:
        metrics = _sample_frame_metrics(path, float(info["duration"]))
    except FileNotFoundError as exc:
        reason = f"frame decoder unavailable: {exc}"
        return [
            fail("visual.frame_decode", CATEGORY,
                 "ffmpeg is unavailable; frame QA could not run",
                 expected="ffmpeg frame sampling", actual=reason, ref=path.name,
                 action="Install ffmpeg on the runner and evaluate again."),
            skip("visual.text_safe_area", CATEGORY,
                 "text bounds require OCR; no OCR engine is configured"),
            skip("visual.text_overflow", CATEGORY,
                 "text overflow requires OCR or renderer text geometry"),
            skip("visual.blank_scenes", CATEGORY, reason),
            skip("visual.pixel_qa", CATEGORY, reason),
        ]
    except (OSError, subprocess.TimeoutExpired) as exc:
        reason = f"frame sample could not be decoded: {type(exc).__name__}"
        return [
            skip("visual.text_safe_area", CATEGORY,
                 "text bounds require OCR; no OCR engine is configured"),
            skip("visual.text_overflow", CATEGORY,
                 "text overflow requires OCR or renderer text geometry"),
            fail("visual.frame_decode", CATEGORY, reason,
                 expected="sampled frames decode", actual=str(exc)[:160],
                 ref=path.name, action="Check the final video with ffmpeg."),
            skip("visual.blank_scenes", CATEGORY, reason),
            skip("visual.pixel_qa", CATEGORY, reason),
        ]
    except RuntimeError as exc:
        return [
            skip("visual.text_safe_area", CATEGORY,
                 "text bounds require OCR; no OCR engine is configured"),
            skip("visual.text_overflow", CATEGORY,
                 "text overflow requires OCR or renderer text geometry"),
            fail("visual.frame_decode", CATEGORY, str(exc),
                 expected="sampled frames decode", actual=path.name,
                 ref=path.name, action="Check the final video with ffmpeg."),
            skip("visual.blank_scenes", CATEGORY, str(exc)),
            skip("visual.pixel_qa", CATEGORY, str(exc)),
        ]

    if not metrics:
        return [
            fail("visual.frame_decode", CATEGORY,
                 "no frames were decoded from the rendered video",
                 expected="at least one sampled frame", actual=0,
                 ref=path.name, action="Check the final video with ffmpeg."),
            skip("visual.text_safe_area", CATEGORY, "no sampled frames were decoded"),
            skip("visual.text_overflow", CATEGORY, "no sampled frames were decoded"),
            skip("visual.blank_scenes", CATEGORY, "no sampled frames were decoded"),
            skip("visual.pixel_qa", CATEGORY, "no sampled frames were decoded"),
        ]
    black_frames = [row for row in metrics
                    if row["dark_pixel_fraction"] >= BLACK_PIXEL_FRACTION]
    blank_frames = [row for row in metrics
                    if row["stddev_luma"] < UNIFORM_STDDEV]
    if black_frames:
        out = [fail("visual.black_frames", CATEGORY,
                    "near-black frame(s) found in the sampled video",
                    expected=f"no frame with >= {BLACK_PIXEL_FRACTION:.0%} near-black pixels",
                    actual=black_frames, ref=path.name,
                    severity=CRITICAL,
                    action="Inspect the listed timestamps and repair the render.")]
    else:
        out = [ok("visual.black_frames", CATEGORY,
                  "no near-black frames found in sampled video",
                  expected=0, actual=0, ref=path.name)]
    if blank_frames:
        out.append(warn("visual.blank_scenes", CATEGORY,
                        "uniform frame(s) found; verify they are intentional",
                        expected="no unintended uniform frames", actual=blank_frames,
                        ref=path.name,
                        action="Review the listed timestamps for blank scenes."))
    else:
        out.append(ok("visual.blank_scenes", CATEGORY,
                      "sampled frames contain visible image variation",
                      expected="non-uniform sampled frames",
                      actual=len(metrics), ref=path.name))
    out.extend([
        ok("visual.pixel_qa", CATEGORY,
           "sampled frame decode and pixel metrics completed",
           expected={"width": FRAME_WIDTH, "height": FRAME_HEIGHT,
                     "max_samples": MAX_FRAME_SAMPLES},
           actual={"frames": len(metrics),
                   "minimum_mean_luma": min(x["mean_luma"] for x in metrics),
                   "minimum_luma_stddev": min(x["stddev_luma"] for x in metrics)},
           ref=path.name),
        skip("visual.text_safe_area", CATEGORY,
             "text bounds require OCR or layout-specific text geometry; "
             "pixel sampling cannot distinguish text from decorative art",
             expected=composing_safe(profile.spec), ref="all scenes"),
        skip("visual.text_overflow", CATEGORY,
             "text overflow requires OCR or renderer text geometry; "
             "no OCR engine is configured"),
    ])
    return out


def check_visual(script, profile, vdir=None, canvas=None,
                 video_path=None, probe_fn=None) -> list:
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
        chapter = scene.get("_chapter", 0) + 1
        scene_in_chapter = scene.get("_pos", pos) + 1
        ref = f"chapter {chapter}, scene {scene_in_chapter} (scene {pos + 1})"
        show = show_of(scene)
        requested = str(show.get("layout") or "").strip().lower().replace(" ", "_")
        layouts = long_layouts if profile.name == "longform" else short_layouts
        layout = layouts.choose(show)
        if layout:
            layout_counts[layout] = layout_counts.get(layout, 0) + 1
        if requested and requested not in profile.layouts:
            bad_layouts += 1
            out.append(warn("visual.unsupported_layout", CATEGORY,
                            "explicit layout hint is unsupported; renderer fallback is checked",
                            expected=sorted(profile.layouts), actual=requested, ref=ref,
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

    out.extend(_frame_checks(video_path, profile, probe_fn=probe_fn))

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
