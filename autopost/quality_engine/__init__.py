"""Phase 7 quality evaluation: deterministic checks for both pipelines.

This package only reads. It never edits a script, research brief, audio
file, asset or video. ``evaluate_video`` runs the pre-render checks and,
when a rendered file is supplied, the post-render checks. It writes one
atomic JSON report and returns an overall status:

- PASS              no critical failures and every required check passed
- PASS_WITH_WARNINGS no critical failures, but warnings or skipped checks
- FAIL              at least one critical failure

The publishing gate is separate and disabled by default. See ``gate.py``.
"""
from .evaluator import evaluate_video, evaluate_script
from .gate import QualityGateError, assert_publishable
from .models import CheckResult, QualityReport

__all__ = [
    "CheckResult",
    "QualityGateError",
    "QualityReport",
    "assert_publishable",
    "evaluate_script",
    "evaluate_video",
]
