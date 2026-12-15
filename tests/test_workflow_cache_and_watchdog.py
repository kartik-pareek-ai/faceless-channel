"""Regression tests for workflow cache isolation and the schedule watchdog.

These guard two production hazards:
- Long-form cache must stay separate from the Daily Shorts cache.
- The watchdog must check the Tuesday build on Tuesday UTC, not Thursday.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import yaml

from autopost import long_video, schedule_clock

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def _text(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def _load(name: str) -> dict:
    return yaml.safe_load(_text(name))


def _cache_steps(workflow: dict) -> list[dict]:
    steps = []
    for job in (workflow.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            uses = str(step.get("uses") or "")
            if uses.startswith("actions/cache/restore@") or uses.startswith("actions/cache/save@"):
                steps.append(step)
    return steps


def _key(step: dict) -> str:
    return str((step.get("with") or {}).get("key") or "")


def _paths(step: dict) -> set[str]:
    raw = str((step.get("with") or {}).get("path") or "")
    return {line.strip() for line in raw.splitlines() if line.strip()}


def _restore_keys(step: dict) -> set[str]:
    raw = str((step.get("with") or {}).get("restore-keys") or "")
    return {line.strip() for line in raw.splitlines() if line.strip()}


def _by_use(steps: list[dict], kind: str) -> dict:
    return {("restore" if kind == "restore" else "save"): step
            for step in steps if str(step.get("uses") or "").startswith(f"actions/cache/{kind}@")}


def _crons(name: str) -> list[str]:
    return re.findall(r'cron:\s*"([^"]+)"', _text(name))


# --------------------------------------------------- cache namespace isolation
def test_longform_workflows_use_only_dedicated_cache_namespace():
    for name in ("longform-build.yml", "longform-publish.yml"):
        assert "faceless-buffer-" not in _text(name), name
        steps = _cache_steps(_load(name))
        assert _by_use(steps, "restore") and _by_use(steps, "save"), name
        assert _key(_by_use(steps, "restore")["restore"]).startswith("faceless-longform-")
        assert _restore_keys(_by_use(steps, "restore")["restore"]) == {"faceless-longform-"}
        assert _key(_by_use(steps, "save")["save"]).startswith("faceless-longform-")


def test_shorts_workflows_use_only_buffer_cache_namespace():
    for name in ("daily-video.yml", "instagram-retry.yml"):
        assert "faceless-longform-" not in _text(name), name
        steps = _cache_steps(_load(name))
        assert steps, name
        for step in steps:
            assert _key(step).startswith("faceless-buffer-"), (name, step.get("name"))
            if str(step.get("uses") or "").startswith("actions/cache/restore@"):
                assert _restore_keys(step) == {"faceless-buffer-"}, (name, step.get("name"))


def test_longform_build_and_publish_share_exact_long_only_paths():
    build_steps = _cache_steps(_load("longform-build.yml"))
    publish_steps = _cache_steps(_load("longform-publish.yml"))
    build_restore = _by_use(build_steps, "restore")["restore"]
    build_save = _by_use(build_steps, "save")["save"]
    publish_restore = _by_use(publish_steps, "restore")["restore"]
    publish_save = _by_use(publish_steps, "save")["save"]
    expected = {"ready/long", "long_state.json", "topics_used_long.txt"}
    for step in (build_restore, build_save, publish_restore, publish_save):
        paths = _paths(step)
        assert paths == expected, (step.get("name"), paths)
        assert "ready" not in paths
        assert ".buffer_state.cache.json" not in paths
        assert "topics_used.txt" not in paths
        assert "docmachine/videos" not in paths
    # Wednesday's restore can match Tuesday's build save, and never Shorts.
    expected_key = "faceless-longform-${{ github.run_id }}"
    assert _key(build_save) == expected_key
    assert _key(publish_restore) == expected_key
    assert _key(publish_save) == expected_key
    assert _restore_keys(publish_restore) == {"faceless-longform-"}


def test_longform_cache_steps_run_in_required_order():
    publish_steps = _load("longform-publish.yml")["jobs"]["publish"]["steps"]
    restore_idx = next(i for i, s in enumerate(publish_steps)
                       if str(s.get("uses") or "").startswith("actions/cache/restore@"))
    publish_idx = next(i for i, s in enumerate(publish_steps)
                       if "publish-ready" in str(s.get("run") or ""))
    assert restore_idx < publish_idx
    build_steps = _load("longform-build.yml")["jobs"]["build"]["steps"]
    build_idx = next(i for i, s in enumerate(build_steps)
                     if "build-ready" in str(s.get("run") or ""))
    save_idx = next(i for i, s in enumerate(build_steps)
                    if str(s.get("uses") or "").startswith("actions/cache/save@"))
    assert build_idx < save_idx


# -------------------------------------------------------- watchdog weekdays
def test_watchdog_checks_tuesday_build_and_wednesday_publish():
    raw = _text("schedule-watchdog.yml")
    assert "thursday" not in raw.lower()
    script = "\n".join(
        str(step.get("run") or "")
        for step in _load("schedule-watchdog.yml")["jobs"]["check"]["steps"])
    assert "--workflow daily-video.yml" in script
    pairs = re.findall(
        r'if \[ "\$\(date -u \+%u\)" = "(\d)" \]; then\s*\n\s*(.*?)\n\s*fi',
        script, flags=re.S)
    by_workflow = {}
    for day, body in pairs:
        match = re.search(r"--workflow\s+([\w.-]+\.yml)", body)
        if match:
            by_workflow[match.group(1)] = day
    assert by_workflow.get("longform-build.yml") == "2"
    assert by_workflow.get("longform-publish.yml") == "3"
    assert "4" not in {day for day, _ in pairs}


def test_watchdog_weekday_matches_workflow_cron_days():
    assert _crons("daily-video.yml") == ["30 11 * * *"]
    build_cron = _crons("longform-build.yml")
    publish_cron = _crons("longform-publish.yml")
    assert build_cron == ["30 11 * * 2"]   # Tuesday 17:00 IST
    assert publish_cron == ["30 11 * * 3"]  # Wednesday 17:00 IST
    assert _crons("schedule-watchdog.yml") == ["0 14 * * *"]  # 19:30 IST
    # At 11:30 and 14:00 UTC the IST weekday is still the same day.
    assert build_cron[0].split()[4] == "2"
    assert publish_cron[0].split()[4] == "3"


def test_schedule_check_uses_today_ist_for_build_and_publish():
    tuesday_watchdog = datetime(2026, 12, 15, 19, 30, tzinfo=schedule_clock.IST)
    build_runs = [{"event": "schedule", "created_at": "2026-12-15T11:35:00Z"}]
    ok = schedule_clock.check_schedule_runs(build_runs, now=tuesday_watchdog)
    assert ok["ok"] is True
    assert ok["expected_date_ist"] == "2026-12-15"
    missing = [{"event": "workflow_dispatch", "created_at": "2026-12-15T12:00:00Z"}]
    missed = schedule_clock.check_schedule_runs(missing, now=tuesday_watchdog)
    assert missed["ok"] is False
    assert missed["expected_date_ist"] == "2026-12-15"
    wednesday_watchdog = datetime(2026, 12, 16, 19, 30, tzinfo=schedule_clock.IST)
    publish_runs = [{"event": "schedule", "created_at": "2026-12-16T11:35:00Z"}]
    assert schedule_clock.check_schedule_runs(publish_runs, now=wednesday_watchdog)["ok"] is True
    # Tuesday's build run must not satisfy Wednesday's publish check.
    assert schedule_clock.check_schedule_runs(build_runs, now=wednesday_watchdog)["ok"] is False


def test_long_quality_gate_docstring_states_fail_closed_default():
    import inspect
    doc = inspect.getdoc(long_video._assert_quality_gate) or ""
    assert "fail-closed" in doc
    assert "on by default" in doc
    assert "off by default" not in doc
