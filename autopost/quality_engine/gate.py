"""Publishing gate. Disabled by default; explicit opt-in only.

``assert_publishable`` is the one place a caller may ask "would quality
block this upload?". When QUALITY_GATE is off it always allows, so
existing upload behaviour is unchanged. When it is on, a report with an
overall FAIL raises ``QualityGateError`` before any upload call.
"""
from __future__ import annotations

from .models import OVERALL_FAIL
from .profiles import gate_enabled


class QualityGateError(RuntimeError):
    """Raised only when the gate is enabled and critical checks failed."""


def assert_publishable(report, env=None) -> None:
    """Block publishing on critical failures when the gate is enabled.

    Disabled gate (default): returns None and changes nothing.
    """
    if not gate_enabled(env):
        return None
    if report is None:
        raise QualityGateError("quality gate is on but no quality report exists")
    overall = getattr(report, "overall", None)
    if overall is None and isinstance(report, dict):
        overall = report.get("overall_status")
    if overall == OVERALL_FAIL or getattr(report, "critical_failures", None):
        ids = []
        failures = getattr(report, "critical_failures", None)
        if failures:
            ids = [getattr(c, "check_id", "?") for c in failures]
        elif isinstance(report, dict):
            ids = [c.get("check_id", "?") for c in report.get("critical_failures") or []]
        raise QualityGateError(
            "quality gate blocked publishing: " + ", ".join(ids or ["critical failures"]))
    return None
