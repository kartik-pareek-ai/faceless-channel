"""Phase 7 quality evaluation: deterministic checks for both pipelines.

This package only reads. It never edits a script, research brief, audio
file, asset or video. ``evaluate_video`` runs the pre-render checks and,
when a rendered file is supplied, the post-render checks. It writes one
atomic JSON report and returns an overall status:

- PASS              every required check passed
- PASS_WITH_WARNINGS no failures, but warnings or skipped checks
- FAIL              at least one failed check (severity is reported separately)

The publishing gate is separate and disabled by default. See ``gate.py``.
"""
from .evaluator import evaluate_video, evaluate_script
from .evaluator import artifact_fingerprint, begin_quality_build, invalidate_old_report, read_generation
from .gate import QualityGateError, assert_publishable, check_report_file, validate_report
from .identity import write_identity_manifest
from .models import CheckResult, QualityReport

__all__ = [
    "CheckResult",
    "QualityGateError",
    "QualityReport",
    "artifact_fingerprint",
    "assert_publishable",
    "check_report_file",
    "begin_quality_build",
    "invalidate_old_report",
    "read_generation",
    "validate_report",
    "write_identity_manifest",
    "evaluate_script",
    "evaluate_video",
]
