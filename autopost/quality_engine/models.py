"""Result types for quality checks. Plain data, JSON-safe, no I/O."""
from __future__ import annotations

from dataclasses import dataclass, field

VERSION = "1.0.0"

PASS = "pass"
FAIL = "fail"
WARNING = "warning"
SKIPPED = "skipped"
STATUSES = (PASS, FAIL, WARNING, SKIPPED)

CRITICAL = "critical"
MAJOR = "major"
MINOR = "minor"
INFO = "informational"
SEVERITIES = (CRITICAL, MAJOR, MINOR, INFO)

OVERALL_PASS = "PASS"
OVERALL_WARN = "PASS_WITH_WARNINGS"
OVERALL_FAIL = "FAIL"


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    category: str            # script, research, visual, audio, video
    status: str              # pass | fail | warning | skipped
    severity: str            # critical | major | minor | informational
    message: str
    expected: object = None
    actual: object = None
    reference: str = ""      # scene, chapter or file this concerns
    action: str = ""         # practical repair suggestion

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"bad quality status {self.status!r}")
        if self.severity not in SEVERITIES:
            raise ValueError(f"bad quality severity {self.severity!r}")

    @property
    def is_pass(self) -> bool:
        return self.status == PASS

    @property
    def is_critical_failure(self) -> bool:
        return self.status == FAIL and self.severity == CRITICAL

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "category": self.category,
            "status": self.status,
            "severity": self.severity,
            "message": self.message,
            "expected": self.expected,
            "actual": self.actual,
            "reference": self.reference,
            "action": self.action,
        }


@dataclass
class QualityReport:
    """One evaluation. ``overall`` is derived, never hand-written."""

    video_id: str
    profile: str             # shorts | longform
    checks: list = field(default_factory=list)
    evaluated_at: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def critical_failures(self) -> list:
        return [c for c in self.checks if c.is_critical_failure]

    @property
    def failures(self) -> list:
        return [c for c in self.checks if c.status == FAIL]

    @property
    def warnings(self) -> list:
        return [c for c in self.checks if c.status == WARNING]

    @property
    def skipped(self) -> list:
        return [c for c in self.checks if c.status == SKIPPED]

    @property
    def overall(self) -> str:
        if self.critical_failures:
            return OVERALL_FAIL
        if self.warnings or self.skipped or any(c.status == FAIL for c in self.checks):
            return OVERALL_WARN
        return OVERALL_PASS

    @property
    def passed(self) -> bool:
        return self.overall == OVERALL_PASS

    def category_summary(self) -> dict:
        out: dict = {}
        for c in self.checks:
            row = out.setdefault(c.category, {"pass": 0, "fail": 0, "warning": 0,
                                              "skipped": 0, "critical_failures": 0})
            row[c.status] = row.get(c.status, 0) + 1
            if c.is_critical_failure:
                row["critical_failures"] += 1
        return out

    def to_dict(self) -> dict:
        return {
            "evaluator_version": VERSION,
            "video_id": self.video_id,
            "profile": self.profile,
            "evaluated_at": self.evaluated_at,
            "overall_status": self.overall,
            "counts": {
                "checks": len(self.checks),
                "pass": len([c for c in self.checks if c.status == PASS]),
                "fail": len(self.failures),
                "warning": len(self.warnings),
                "skipped": len(self.skipped),
                "critical_failures": len(self.critical_failures),
            },
            "categories": self.category_summary(),
            "critical_failures": [c.to_dict() for c in self.critical_failures],
            "warnings": [c.to_dict() for c in self.warnings],
            "skipped_checks": [c.to_dict() for c in self.skipped],
            "checks": [c.to_dict() for c in self.checks],
            "metadata": dict(self.metadata),
        }
