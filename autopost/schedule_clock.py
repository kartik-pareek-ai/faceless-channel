"""IST schedule clock, run-context logging and missed-schedule checks.

GitHub cron uses UTC. The one production Shorts slot is 17:00 IST, which is
11:30 UTC. Long-form publishes on Wednesday 17:00 IST only. All date choices
use Asia/Kolkata so a UTC/IST boundary can never move a video to another day.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import state_io

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc

SHORTS_CRON = "30 11 * * *"
SHORTS_SLOT_IST = time(17, 0)
SHORTS_SLOT_UTC = time(11, 30)
LONG_WEEKDAY = 2  # Wednesday (Monday=0)
LONG_BUILD_CRON = "30 11 * * 2"    # Tuesday 17:00 IST, ready before Wednesday
LONG_PUBLISH_CRON = "30 11 * * 3"  # Wednesday 17:00 IST, publish only


def ensure_ist(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(UTC).astimezone(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC).astimezone(IST)
    return now.astimezone(IST)


def now_ist(now: datetime | None = None) -> datetime:
    return ensure_ist(now)


def today_ist(now: datetime | None = None) -> date:
    return ensure_ist(now).date()


def short_job_id(target_date: date | str) -> str:
    d = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
    return f"shorts-{d.isoformat()}"


def long_job_id(target_date: date | str) -> str:
    d = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
    return f"long-{d.isoformat()}"


def job_id_for(pipeline: str, target_date: date | str) -> str:
    if pipeline in ("shorts", "short"):
        return short_job_id(target_date)
    if pipeline in ("longform", "long"):
        return long_job_id(target_date)
    raise ValueError(f"unknown pipeline {pipeline!r}")


def next_upload_date(now: datetime | None, upload_days, claimed: set[str] | None = None) -> date:
    """First upload day whose video still needs a target date.

    Today counts only before the 17:00 IST slot; after the slot the next
    video is for the next upload day. ``claimed`` holds ISO dates already
    assigned to pending videos, so two buffer videos never share one date.
    """
    now_i = ensure_ist(now)
    days = {int(d) for d in upload_days}
    claimed = claimed or set()
    for offset in range(0, 32):
        day = now_i.date() + timedelta(days=offset)
        if day.weekday() not in days:
            continue
        if offset == 0 and now_i.timetz().replace(tzinfo=None) >= SHORTS_SLOT_IST:
            continue
        if day.isoformat() in claimed:
            continue
        return day
    raise ValueError("no upload day available in the next 31 days")


def next_long_target_date(now: datetime | None = None) -> date:
    """The next Wednesday 17:00 IST publication date."""
    now_i = ensure_ist(now)
    for offset in range(0, 8):
        day = now_i.date() + timedelta(days=offset)
        if day.weekday() != LONG_WEEKDAY:
            continue
        if offset == 0 and now_i.timetz().replace(tzinfo=None) >= SHORTS_SLOT_IST:
            continue
        return day
    raise ValueError("no Wednesday available in the next 7 days")


def cron_matches_ist(day: date, weekday: int) -> bool:
    """True when ``day`` is the expected weekly IST publish day."""
    return day is not None and day.weekday() == weekday


def parse_github_time(value: str) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(IST)


def _event_payload(env: dict) -> dict:
    path = env.get("GITHUB_EVENT_PATH")
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def run_context(env: dict | None = None, now: datetime | None = None) -> dict:
    """Safe, non-secret facts about this workflow run for logs and records."""
    env = os.environ if env is None else env
    now_i = ensure_ist(now)
    event = env.get("GITHUB_EVENT_NAME") or "local"
    payload = _event_payload(env)
    schedule_expr = str(payload.get("schedule") or "") if event == "schedule" else ""
    scheduled_at = None
    if schedule_expr in (SHORTS_CRON, LONG_BUILD_CRON, LONG_PUBLISH_CRON):
        scheduled_at = now_i.replace(hour=17, minute=0, second=0, microsecond=0).isoformat()
    return {
        "event": event,
        "event_ref": str(env.get("GITHUB_REF") or ""),
        "workflow": str(env.get("GITHUB_WORKFLOW") or ""),
        "job": str(env.get("GITHUB_JOB") or ""),
        "run_id": str(env.get("GITHUB_RUN_ID") or ""),
        "run_attempt": str(env.get("GITHUB_RUN_ATTEMPT") or ""),
        "job_id": str(env.get("GITHUB_RUN_ID") or "") + ":" + str(env.get("GITHUB_JOB") or ""),
        "runner": str(env.get("RUNNER_NAME") or ""),
        "sha": str(env.get("GITHUB_SHA") or "")[:12],
        "timezone": "Asia/Kolkata",
        "started_at_utc": now_i.astimezone(UTC).isoformat(timespec="seconds"),
        "started_at_ist": now_i.isoformat(timespec="seconds"),
        "scheduled_at_ist": scheduled_at,
        "schedule_cron": schedule_expr,
    }


def format_run_context(ctx: dict) -> str:
    return (
        "[run] event={event} run_id={run_id} job={job} job_id={job_id} "
        "schedule_cron={schedule_cron} scheduled_ist={scheduled_at_ist} "
        "started_utc={started_at_utc} started_ist={started_at_ist} tz={timezone}"
    ).format(**ctx)


def write_run_record(path, ctx: dict, *, result: str = "started", extra: dict | None = None) -> Path:
    record = dict(ctx)
    record["result"] = result
    if extra:
        record.update(extra)
    return state_io.atomic_write_json(path, record, backup=True)


def check_schedule_runs(runs, now: datetime | None = None, workflow: str = "Daily video") -> dict:
    """Check the GitHub runs list for a scheduled Daily video run today (IST)."""
    now_i = ensure_ist(now)
    want = now_i.date().isoformat()
    scheduled = []
    latest = None
    latest_dt = None
    for run in runs or []:
        if not isinstance(run, dict):
            continue
        event = str(run.get("event") or "")
        created = parse_github_time(str(run.get("created_at") or run.get("createdAt") or ""))
        item = {"event": event, "created_at": created.isoformat() if created else None,
                "conclusion": run.get("conclusion"), "status": run.get("status"),
                "id": run.get("id") or run.get("databaseId"), "name": run.get("name")}
        if created and (latest_dt is None or created > latest_dt):
            latest, latest_dt = item, created
        if event == "schedule" and created and created.date().isoformat() == want:
            scheduled.append(item)
    return {
        "ok": bool(scheduled),
        "expected_date_ist": want,
        "timezone": "Asia/Kolkata",
        "workflow": workflow,
        "scheduled_runs_today": scheduled,
        "latest_run": latest,
        "message": (
            f"scheduled run found for {want} IST" if scheduled else
            f"NO scheduled run for {want} IST (event=schedule). "
            "Manual runs do not prove the schedule works."
        ),
    }
