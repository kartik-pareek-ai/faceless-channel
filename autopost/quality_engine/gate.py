"""Publishing gate. Disabled by default; explicit opt-in only.

``assert_publishable`` is the one place a caller may ask "would quality
block this upload?". When QUALITY_GATE is off it always allows, so
existing upload behaviour is unchanged.

When the gate is on, the report is validated structurally before it may
allow anything: a missing, unreadable, malformed, contradictory or
identity-mismatched report blocks publication. ``{}`` can never pass.
The caller supplies the expected profile, video identifier and artifact
fingerprint so a report written for another pipeline, video or file
cannot authorize this upload.
"""
from __future__ import annotations

import json
import hashlib
from pathlib import Path

from .models import (
    OVERALL_FAIL,
    OVERALL_PASS,
    OVERALL_WARN,
    SEVERITIES,
    STATUSES,
    QualityReport,
)

PROFILES = ("shorts", "longform")
OVERALLS = (OVERALL_PASS, OVERALL_WARN, OVERALL_FAIL)
REQUIRED_FIELDS = ("video_id", "profile", "evaluated_at", "evaluator_version",
                   "overall_status", "checks", "critical_failures")


class QualityGateError(RuntimeError):
    """Raised only when the gate is enabled and the report cannot pass."""


def _fail(msg: str):
    raise QualityGateError(f"quality gate blocked publishing: {msg}")


def _report_dict(report) -> dict:
    if isinstance(report, QualityReport):
        data = report.to_dict()
        if not data.get("evaluated_at"):
            data["evaluated_at"] = "object"
        return data
    if isinstance(report, dict):
        return report
    _fail(f"report is a {type(report).__name__}, not a supported report object")


def validate_report(report, *, expected_profile=None, expected_video_id=None,
                    expected_fingerprint=None, expected_generation="<missing>") -> str:
    """Validate report structure and identity. Return overall status.

    Raises QualityGateError on any problem. This runs only when the gate
    is enabled (callers check ``gate_enabled`` first, or use
    ``assert_publishable`` which does).
    """
    data = _report_dict(report)

    for name in REQUIRED_FIELDS:
        if name not in data:
            _fail(f"report is missing required field {name!r}")

    video_id = data["video_id"]
    if not isinstance(video_id, str) or not video_id.strip():
        _fail("report video_id is missing or invalid")
    if not isinstance(expected_video_id, str) or not expected_video_id.strip():
        _fail("no video_id could be established for the upload")
    if video_id != expected_video_id:
        _fail(f"report is for video {video_id!r}, not {expected_video_id!r}")

    profile = data["profile"]
    if profile not in PROFILES:
        _fail(f"report profile {profile!r} is not one of {PROFILES}")
    if expected_profile not in PROFILES:
        _fail("no valid profile could be established for the upload")
    if profile != expected_profile:
        _fail(f"report profile is {profile!r}, not {expected_profile!r}")

    for name in ("evaluated_at", "evaluator_version"):
        if not isinstance(data[name], str) or not data[name].strip():
            _fail(f"report {name} is missing or invalid")

    overall = data["overall_status"]
    if overall not in OVERALLS:
        _fail(f"report overall_status {overall!r} is not one of {OVERALLS}")

    checks = data["checks"]
    if not isinstance(checks, list) or not checks:
        _fail("report checks is not a non-empty list")
    critical_ids = set()
    for entry in checks:
        if not isinstance(entry, dict):
            _fail("report contains a malformed check entry")
        cid = entry.get("check_id")
        if not isinstance(cid, str) or not cid.strip():
            _fail("report contains a check entry without a valid check_id")
        if entry.get("status") not in STATUSES:
            _fail(f"check {cid!r} has invalid status {entry.get('status')!r}")
        if entry.get("severity") not in SEVERITIES:
            _fail(f"check {cid!r} has invalid severity {entry.get('severity')!r}")
        if entry["status"] == "fail" and entry["severity"] == "critical":
            critical_ids.add(cid)
        if overall == OVERALL_PASS and entry["status"] != "pass":
            _fail(f"report claims PASS but check {cid!r} is {entry['status']!r}")

    listed = data["critical_failures"]
    if not isinstance(listed, list):
        _fail("report critical_failures is not a list")
    listed_ids = set()
    for entry in listed:
        if not isinstance(entry, dict) or not isinstance(entry.get("check_id"), str) \
                or not entry["check_id"].strip():
            _fail("report contains a malformed critical_failures entry")
        listed_ids.add(entry["check_id"])

    if listed_ids != critical_ids:
        _fail("report critical_failures do not match its checks")
    failed_ids = {entry["check_id"] for entry in checks if entry["status"] == "fail"}
    if critical_ids and overall != OVERALL_FAIL:
        _fail("report is not FAIL but contains critical failures")
    if failed_ids and overall != OVERALL_FAIL:
        _fail("report is not FAIL but contains failed checks")
    if overall == OVERALL_FAIL and not failed_ids:
        _fail("report claims FAIL but contains no failed checks")
    if overall == OVERALL_WARN and any(entry["status"] == "fail" for entry in checks):
        _fail("report claims PASS_WITH_WARNINGS but contains failed checks")

    meta = data.get("metadata")
    if not isinstance(meta, dict):
        _fail("report metadata is missing or invalid")
    # Fingerprint is mandatory when the gate is on: a missing expected
    # value is a failure, never a skip.
    if not isinstance(expected_fingerprint, str) or not expected_fingerprint.strip():
        _fail("no fingerprint could be established for the file being published")
    actual = meta.get("artifact_fingerprint")
    if not isinstance(actual, str) or not actual.strip():
        _fail("report has no artifact fingerprint")
    if actual != expected_fingerprint:
        _fail("report artifact fingerprint does not match the file being published")

    # The report stores a one-way digest; the raw generation token remains
    # local to the build directory and is never published in an artifact.
    if not isinstance(expected_generation, str) or not expected_generation.strip() \
            or expected_generation == "<missing>":
        _fail("no build generation could be established for this folder")
    actual_generation = meta.get("build_generation_sha256")
    if not isinstance(actual_generation, str) or not actual_generation.strip():
        _fail("report has no build generation digest")
    expected_generation_digest = hashlib.sha256(
        expected_generation.encode("utf-8")).hexdigest()
    if actual_generation != expected_generation_digest:
        _fail("report does not belong to the current build generation")

    return overall


def assert_publishable(report, env=None, *, expected_profile=None,
                       expected_video_id=None, expected_fingerprint=None,
                       expected_generation="<missing>") -> None:
    """Block publishing when the gate is enabled and the report cannot pass.

    Disabled gate (default): returns None and changes nothing, whatever
    the report looks like. Enabled gate: validates structure and
    identity, then blocks on FAIL / critical failures.
    """
    from .profiles import gate_enabled

    if not gate_enabled(env):
        return None
    if report is None:
        raise QualityGateError("quality gate is on but no quality report exists")
    # English-only: generated content in a non-English script blocks even
    # if every other identity matches (central policy, language_policy).
    from ..language_policy import violations_in as _lp_violations

    _lp_data = report.to_dict() if isinstance(report, QualityReport) else report
    _lp_bad = _lp_violations(_lp_data.get("metadata") or {})
    if _lp_bad:
        raise QualityGateError(
            "quality gate blocked publishing: generated content is not English-only "
            f"({_lp_bad[0][1]!r})"
        )
    overall = validate_report(
        report, expected_profile=expected_profile,
        expected_video_id=expected_video_id,
        expected_fingerprint=expected_fingerprint,
        expected_generation=expected_generation)
    if overall == OVERALL_FAIL:
        data = report.to_dict() if isinstance(report, QualityReport) else report
        ids = [c.get("check_id", "?") for c in data.get("checks") or []
               if c.get("status") == "fail"]
        raise QualityGateError("quality gate blocked publishing: " +
                               ", ".join(ids or ["failed checks"]))
    return None


def check_report_file(path, env=None, *, expected_profile=None,
                      expected_video_id=None, expected_fingerprint=None,
                      expected_generation="<missing>") -> None:
    """Gate-check one report file. Missing/unreadable blocks when on."""
    from .profiles import gate_enabled

    if not gate_enabled(env):
        return None
    p = Path(path)
    if not p.is_file():
        raise QualityGateError(f"quality gate is on but no report exists at {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable report cannot pass an on gate
        raise QualityGateError(f"quality report {p} is unreadable: {exc}") from exc
    if not isinstance(data, dict):
        raise QualityGateError(f"quality report {p} is not a JSON object")
    assert_publishable(data, env=env, expected_profile=expected_profile,
                       expected_video_id=expected_video_id,
                       expected_fingerprint=expected_fingerprint,
                       expected_generation=expected_generation)
    if gate_enabled(env):
        from .identity import IDENTITY_NAME, validate_identity_manifest
        try:
            validate_identity_manifest(
                p.parent / IDENTITY_NAME, p,
                expected_video_id=expected_video_id,
                expected_profile=expected_profile,
                expected_fingerprint=expected_fingerprint,
                expected_generation=expected_generation,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise QualityGateError(
                f"quality identity manifest is missing, invalid or mismatched: {exc}") from exc
    return None
