"""Post-render checks on a finished artifact, using Phase 6 probing.

Reuses ``render_engine.probe_media``; it does not add a second ffprobe
wrapper. When ffprobe is unavailable every measurement is reported as
skipped, never invented.
"""
from __future__ import annotations

from pathlib import Path

from .. import render_engine
from .checks import CRITICAL, fail, ok, skip, warn

CATEGORY = "video"
TEMP_SUFFIXES = (".tmp", ".part", ".temp")
FPS_TOLERANCE = 1.5
AV_TOLERANCE_FRACTION = 0.05


def check_video(video_path, profile, planned_duration=None, probe_fn=None) -> list:
    out = []
    spec = profile.spec
    path = Path(video_path) if video_path is not None else None
    if path is None:
        out.append(skip("video.not_supplied", CATEGORY,
                        "no rendered video supplied; post-render checks skipped"))
        return out
    ref = path.name
    if path.suffix.lower() in TEMP_SUFFIXES or ".tmp." in path.name:
        out.append(fail("video.temp_file", CATEGORY,
                        "artifact looks like a temporary file, not a final output",
                        expected="final mp4 name", actual=path.name, ref=ref,
                        action="Publish only the atomically saved final file."))
    if not path.is_file():
        out.append(fail("video.missing", CATEGORY, "rendered video file is missing",
                        expected="existing file", actual=None, ref=ref,
                        action="Re-run the render; inspect the rendering failure."))
        return out
    size = path.stat().st_size
    if size < render_engine.MIN_CLIP_BYTES:
        out.append(fail("video.too_small", CATEGORY, "rendered video is empty or truncated",
                        expected=f">={render_engine.MIN_CLIP_BYTES} bytes", actual=size,
                        ref=ref, action="Re-run the render; inspect the encoding failure."))
        return out
    out.append(ok("video.exists", CATEGORY, "rendered video exists and is non-empty",
                  expected=f">={render_engine.MIN_CLIP_BYTES} bytes", actual=size, ref=ref))

    if path.suffix.lower() != ".mp4":
        out.append(fail("video.container", CATEGORY, "rendered video is not an mp4",
                        expected=".mp4", actual=path.suffix or "(none)", ref=ref,
                        action="Re-encode to the profile MP4 container."))

    probe = probe_fn or render_engine.probe_media
    try:
        info = probe(path)
    except Exception:  # noqa: BLE001 - a probe error is a finding
        info = None
    if not info:
        out.append(fail("video.probe", CATEGORY,
                        "ffprobe could not read the artifact; publication is blocked",
                        expected="readable mp4 probe result", actual=None, ref=ref,
                        severity=CRITICAL,
                        action="Fix the artifact/tool and re-run the quality evaluation."))
        return out

    width, height = int(info.get("width") or 0), int(info.get("height") or 0)
    if (width, height) != (spec.width, spec.height):
        out.append(fail("video.dimensions", CATEGORY, "video dimensions do not match the profile",
                        expected=[spec.width, spec.height], actual=[width, height], ref=ref,
                        action="Correct the render specification and re-render."))
    else:
        out.append(ok("video.dimensions", CATEGORY, "video dimensions match the profile",
                      expected=[spec.width, spec.height], actual=[width, height], ref=ref))
    if width and height:
        want_ratio = spec.width / spec.height
        got_ratio = width / height
        if abs(got_ratio - want_ratio) > 0.01:
            out.append(fail("video.aspect_ratio", CATEGORY, "aspect ratio does not match the profile",
                            expected=round(want_ratio, 4), actual=round(got_ratio, 4), ref=ref,
                            action="Correct the render specification aspect ratio."))
    vcodec = str(info.get("vcodec") or "").lower()
    if vcodec and vcodec != "h264":
        out.append(fail("video.codec", CATEGORY, "video codec is not H.264",
                        expected="h264", actual=vcodec, ref=ref,
                        action="Re-encode with the H.264 profile."))
    elif vcodec:
        out.append(ok("video.codec", CATEGORY, "video codec is H.264",
                      expected="h264", actual=vcodec, ref=ref))
    fps = float(info.get("fps") or 0.0)
    if fps <= 0:
        out.append(skip("video.fps", CATEGORY, "frame rate could not be measured", ref=ref))
    elif abs(fps - spec.fps) > FPS_TOLERANCE:
        out.append(fail("video.fps", CATEGORY, "frame rate does not match the profile",
                        expected=spec.fps, actual=round(fps, 3), ref=ref,
                        action="Re-encode at the profile frame rate."))
    else:
        out.append(ok("video.fps", CATEGORY, "frame rate matches the profile",
                      expected=spec.fps, actual=round(fps, 3), ref=ref))
    duration = float(info.get("duration") or 0.0)
    if duration <= 0:
        out.append(fail("video.duration", CATEGORY, "video has no measurable duration",
                        expected=">0 seconds", actual=duration, ref=ref,
                        action="Re-run the render; inspect the encoding failure."))
    else:
        out.append(ok("video.duration", CATEGORY, "video duration measured",
                      expected=">0 seconds", actual=round(duration, 3), ref=ref))
        if spec.name == "longform":
            # Strict 2-5 minute publication rule: final encoded duration
            # outside 120-300s is a critical failure and blocks publish.
            if not (spec.min_seconds <= duration <= spec.max_seconds):
                out.append(fail("video.duration_window", CATEGORY,
                                "long-form duration is outside the strict 120-300s window",
                                expected=[spec.min_seconds, spec.max_seconds],
                                actual=round(duration, 3), ref=ref, severity=CRITICAL,
                                action="Do not publish: rebuild to 2-5 minutes and re-render."))
            else:
                out.append(ok("video.duration_window", CATEGORY,
                              "long-form duration is inside the strict 120-300s window",
                              expected=[spec.min_seconds, spec.max_seconds],
                              actual=round(duration, 3), ref=ref,
                              severity=CRITICAL))
        elif not (spec.min_seconds * 0.5 <= duration <= spec.max_seconds * 2):
            out.append(warn("video.duration_window", CATEGORY,
                            "video duration is far outside the format window",
                            expected=[spec.min_seconds, spec.max_seconds],
                            actual=round(duration, 3), ref=ref,
                            action="Check pacing and the render timeline."))
        if planned_duration is not None:
            tol = max(1.0, duration * AV_TOLERANCE_FRACTION)
            if abs(duration - float(planned_duration)) > tol:
                out.append(warn("video.duration_alignment", CATEGORY,
                                "video duration disagrees with the render plan",
                                expected=round(float(planned_duration), 3),
                                actual=round(duration, 3), ref=ref,
                                action="Inspect scene timing and final audio alignment."))
            else:
                out.append(ok("video.duration_alignment", CATEGORY,
                              "video duration aligns with the render plan",
                              expected=round(float(planned_duration), 3),
                              actual=round(duration, 3), ref=ref))
    if not info.get("has_audio"):
        out.append(fail("video.audio_stream", CATEGORY, "video has no audio stream",
                        expected="audio stream present", actual=False, ref=ref,
                        action="Re-run the final audio mix and encode."))
    else:
        out.append(ok("video.audio_stream", CATEGORY, "video has an audio stream",
                      expected=True, actual=str(info.get("acodec") or "present"), ref=ref))
        acodec = str(info.get("acodec") or "").lower()
        if acodec and acodec != "aac":
            out.append(warn("video.audio_codec", CATEGORY, "audio codec is not AAC",
                            expected="aac", actual=acodec, ref=ref,
                            action="Re-encode audio with the AAC profile."))
    return out
