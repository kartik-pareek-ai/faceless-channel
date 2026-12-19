"""Evaluator: runs every check category and writes one report.

Stages stay observable: each category is timed into report metadata,
and the report file is written atomically. Evaluation only reads; it
never repairs anything.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import paper as paper_module
from . import profiles as profile_mod
from .audio_checks import check_audio
from .identity import (
    GENERATION_NAME,
    IDENTITY_NAME,
    generation_digest,
    sha256_file,
    write_identity_manifest,
)
from .models import QualityReport
from .report import report_path_for, write_report
from .research_checks import check_research
from .script_checks import check_script
from .video_checks import check_video
from .visual_checks import check_visual


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_script(vdir: Path) -> dict:
    data = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _canvas_of(profile) -> tuple[int, int]:
    return (profile.spec.width, profile.spec.height)



def artifact_fingerprint(video) -> str:
    """Return a full SHA-256 digest of the rendered file."""
    return sha256_file(Path(video))


def read_generation(vdir, token_name: str = GENERATION_NAME) -> str | None:
    """Current build-generation token for ``vdir``, or None if absent."""
    try:
        token = (Path(vdir) / token_name).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return token or None


def invalidate_old_report(vdir, report_name: str = "quality_report.json") -> bool:
    """Remove stale report and public identity evidence before evaluation.

    Returns True only when no report remains. A False result is explicit:
    callers must not treat a following evaluation as fresh. Only the one
    report and its identity manifest for this folder are touched.
    """
    targets = (Path(vdir) / report_name, Path(vdir) / IDENTITY_NAME)
    try:
        for target in targets:
            target.unlink(missing_ok=True)
    except OSError:
        return False
    return not any(target.exists() for target in targets)


def begin_quality_build(vdir, report_name: str = "quality_report.json",
                        token_name: str = GENERATION_NAME) -> str:
    """Start a fresh quality generation for a newly built artifact.

    Writes a new random token first, so any stale report immediately
    stops matching this folder's generation. Then removes the old
    report and verifies it is gone. Raises OSError when freshness cannot
    be established; callers must then skip evaluation (the render itself
    still stands, and the publishing gate blocks on the missing or
    mismatched report). Returns the new token.
    """
    import uuid

    vdir = Path(vdir)
    vdir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    (vdir / token_name).write_text(token + chr(10), encoding="utf-8")

    if not invalidate_old_report(vdir, report_name):
        raise OSError(f"could not remove stale quality report in {vdir}")
    return token



def evaluate_video(vdir, fmt="shorts", video=None, canvas=None, timeline_data=None,
                   probe_fn=None, strict=None, write=True, report_name="quality_report.json",
                   timeline_fn=None):
    """Evaluate one video folder (pre-render checks, plus post-render).

    ``fmt`` is "shorts" or "longform" (a RenderSpec also works). When
    ``video`` is given, post-render checks run on that artifact. When
    ``timeline_data`` is not given, the Phase 6 timeline is rebuilt from
    the folder with ``paper.timeline`` (read-only) if the script loads.
    Returns the QualityReport; writes quality_report.json atomically
    unless ``write=False``.
    """
    vdir = Path(vdir).resolve() if vdir is not None else None
    if hasattr(fmt, "width") and hasattr(fmt, "name"):
        profile = profile_mod.from_render_spec(fmt)
    elif isinstance(fmt, str) and fmt.strip():
        profile = profile_mod.for_format(fmt)
    else:
        profile = profile_mod.SHORTS_PROFILE

    script: dict = {}
    script_error = ""
    if vdir is not None:
        try:
            script = _load_script(vdir)
        except Exception as exc:  # noqa: BLE001 - reported as a failed check
            script_error = f"{type(exc).__name__}: {exc}"

    ink_tl = vdir / "inkreel_timeline.json" if vdir is not None else None
    if ink_tl is not None and ink_tl.is_file():
        try:
            raw = json.loads(ink_tl.read_text(encoding="utf-8"))
            meta = raw.get("meta") if isinstance(raw, dict) else {}
            scenes = raw.get("scenes") if isinstance(raw, dict) else []
            if isinstance(meta, dict) and meta.get("dur") is not None:
                timeline_data = {
                    "duration": meta.get("dur"),
                    "scenes": [
                        {"start": (sc.get("start") if isinstance(sc, dict) else None)}
                        for sc in (scenes or []) if isinstance(sc, dict)
                    ],
                }
        except (OSError, ValueError, TypeError, AttributeError):
            timeline_data = None

    if timeline_data is None and vdir is not None and script:
        fn = timeline_fn or paper_module.timeline
        try:
            timeline_data = fn(vdir)
        except Exception:  # noqa: BLE001 - checks below report what they can
            timeline_data = None

    report = QualityReport(
        video_id=vdir.name if vdir is not None else (Path(video).stem if video else "unknown"),
        profile=profile.name,
        evaluated_at=_now(),
        metadata={
            "profile": profile.timing(),
            "video": str(video) if video else None,
            "canvas_checked": list(canvas) if canvas else None,
            "artifact_fingerprint": artifact_fingerprint(video) if video and Path(video).is_file() else None,
            "video_id": vdir.name if vdir is not None else None,
            "build_generation_sha256": (
                generation_digest(vdir) if vdir is not None
                and read_generation(vdir) is not None else None),
            "script_error": script_error or None,
            "phases": {},
        },
    )

    def run(name, fn):
        started = time.perf_counter()
        try:
            rows = fn()
        except Exception as exc:  # noqa: BLE001 - one bad category must not hide the rest
            from .checks import fail
            rows = [fail(f"{name}.internal_error", name,
                         f"check category failed internally: {type(exc).__name__}",
                         expected="checks complete", actual=str(exc)[:200],
                         action="Inspect the evaluator; the input was not changed.")]
        report.metadata["phases"][name] = round(time.perf_counter() - started, 3)
        report.checks.extend(rows)
        return rows

    if script_error:
        from .checks import fail as _fail
        run("script", lambda: [_fail("script.load", "script",
                                      "script.json could not be read", expected="readable script",
                                      actual=script_error[:200], ref="script.json",
                                      action="Regenerate or repair script.json.")])
    else:
        run("script", lambda: check_script(script, profile))
    run("research", lambda: check_research(script, profile, strict=strict))
    run("visual", lambda: check_visual(
        script, profile, vdir=vdir, canvas=canvas or _canvas_of(profile),
        video_path=video, probe_fn=probe_fn))
    run("audio", lambda: check_audio(
        script, profile, vdir=vdir, timeline_data=timeline_data, video_path=video))
    planned = None
    if timeline_data is not None:
        try:
            planned = float(timeline_data.get("duration"))
        except (TypeError, ValueError, AttributeError):
            planned = None
    run("video", lambda: check_video(video, profile, planned_duration=planned,
                                      probe_fn=probe_fn))

    report.metadata["overall"] = report.overall
    report.metadata["critical_failures"] = [c.check_id for c in report.critical_failures]
    if write and vdir is not None:
        target = write_report(report, report_path_for(vdir, report_name))
        if video is not None and Path(video).is_file() \
                and report.metadata.get("build_generation_sha256"):
            write_identity_manifest(vdir, Path(video), target)
    return report


def record_quality_failure(vdir, exc, profile: str = "shorts",
                           report_name: str = "quality_failure.json") -> Path:
    """Write an explicit failed-state marker when evaluation itself raises."""
    from . import state_io
    vdir = Path(vdir)
    vdir.mkdir(parents=True, exist_ok=True)
    payload = {
        "profile": profile,
        "failed_at": _now(),
        "error_type": type(exc).__name__,
        "error": str(exc)[:500],
        "publishable": False,
        "required_action": "Fix the evaluation error and rebuild; do not publish.",
    }
    return state_io.atomic_write_json(vdir / report_name, payload)


def evaluate_script(script, fmt="shorts", vdir=None, canvas=None, timeline_data=None,
                    probe_fn=None, strict=None):
    """Evaluate an in-memory script dict without writing a report file."""
    import tempfile
    if vdir is not None:
        return evaluate_video(vdir, fmt=fmt, canvas=canvas, timeline_data=timeline_data,
                              probe_fn=probe_fn, strict=strict, write=False)
    with tempfile.TemporaryDirectory(prefix="quality-") as tmp:
        vdir = Path(tmp)
        (vdir / "script.json").write_text(json.dumps(script or {}), encoding="utf-8")
        return evaluate_video(vdir, fmt=fmt, canvas=canvas, timeline_data=timeline_data,
                              probe_fn=probe_fn, strict=strict, write=False,
                              timeline_fn=lambda _v: None)
