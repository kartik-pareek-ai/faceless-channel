"""Stable identity for every ready video and its scheduled publish job.

A video may publish only when its stored target date and scheduled job id
match today's slot. This stops an old buffer item from publishing as today's
content and keeps Shorts and Long-form jobs separate.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime

from . import schedule_clock
from .quality_engine.evaluator import artifact_fingerprint, read_generation

PIPELINES = ("shorts", "longform")
ALLOWED_DESTINATIONS = ("youtube", "instagram")


def generation_id_for(vdir, video=None) -> str | None:
    token = read_generation(vdir)
    if token:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
    if video:
        try:
            return artifact_fingerprint(video)
        except OSError:
            return None
    return None


def apply_identity(meta: dict, *, pipeline: str, target_date: date | str,
                   destinations, video, vdir) -> dict:
    """Write identity fields onto a meta dict (mutates and returns it)."""
    if pipeline not in PIPELINES:
        raise ValueError(f"unknown pipeline {pipeline!r}")
    d = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
    slug = str(meta.get("slug") or "")
    if not slug:
        raise ValueError("meta has no slug for job identity")
    dests = []
    for p in destinations or []:
        p = str(p).strip().lower()
        if p not in ALLOWED_DESTINATIONS:
            raise ValueError(f"unsupported destination {p!r}")
        if p not in dests:
            dests.append(p)
    if not dests:
        raise ValueError("meta needs at least one destination")
    if pipeline == "longform" and dests != ["youtube"]:
        raise ValueError("long-form publishes to YouTube only")
    meta.update({
        "video_id": slug,
        "generation_id": generation_id_for(vdir, video),
        "pipeline_type": pipeline,
        "target_date": d.isoformat(),
        "scheduled_job_id": schedule_clock.job_id_for(pipeline, d),
        "destinations": dests,
    })
    return meta


def validate_identity(meta: dict, *, pipeline: str | None = None,
                      target_date: date | str | None = None) -> list[str]:
    errors: list[str] = []
    slug = meta.get("slug") or meta.get("video_id")
    if not slug:
        errors.append("missing slug/video_id")
    if meta.get("video_id") and meta.get("slug") and meta["video_id"] != meta["slug"]:
        errors.append("video_id does not match slug")
    if not meta.get("generation_id"):
        errors.append("missing generation_id")
    ptype = meta.get("pipeline_type")
    if ptype not in PIPELINES:
        errors.append("missing or invalid pipeline_type")
    if pipeline and ptype != pipeline:
        errors.append(f"pipeline_type {ptype!r} is not {pipeline!r}")
    raw_date = meta.get("target_date")
    d = None
    if not raw_date:
        errors.append("missing target_date")
    else:
        try:
            d = date.fromisoformat(str(raw_date)[:10])
        except ValueError:
            errors.append("invalid target_date")
    if target_date is not None and d is not None:
        want = target_date if isinstance(target_date, date) else date.fromisoformat(str(target_date))
        if d != want:
            errors.append(f"target_date {d.isoformat()} is not {want.isoformat()}")
    if d is not None and ptype in PIPELINES:
        expected_job = schedule_clock.job_id_for(ptype, d)
        if meta.get("scheduled_job_id") != expected_job:
            errors.append("scheduled_job_id does not match pipeline and target_date")
    dests = meta.get("destinations")
    if not isinstance(dests, list) or not dests:
        errors.append("missing destinations")
    else:
        bad = [p for p in dests if p not in ALLOWED_DESTINATIONS]
        if bad:
            errors.append(f"invalid destinations {bad}")
        if ptype == "longform" and set(dests) != {"youtube"}:
            errors.append("long-form destinations must be youtube only")
    return errors


def is_eligible(meta: dict, *, pipeline: str, now: datetime | None = None,
                platforms=None) -> tuple[bool, list[str]]:
    today = schedule_clock.today_ist(now)
    errors = validate_identity(meta, pipeline=pipeline, target_date=today)
    if platforms:
        dests = set(meta.get("destinations") or [])
        missing = [p for p in platforms if p not in dests]
        if missing:
            errors.append(f"platform(s) not in destinations: {missing}")
    return (not errors), errors
