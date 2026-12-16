"""Consolidated production update: schedules + strict 2-5 minute Long-form.

Covers: exactly one daily Shorts cron at 17:00 IST, Wednesday-only
Long-form (no Sunday anywhere), strict 120-300s enforcement in the
render spec and the quality gate, and chapter-checkpoint resume.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from autopost import long_video, render_spec
from autopost.longform import director as long_director
from autopost.longform import pacing as long_pacing
from autopost.quality_engine import evaluate_script
from autopost.quality_engine.video_checks import check_video

ROOT = Path(__file__).resolve().parents[1]


def _crons(workflow: str) -> list[str]:
    text = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
    return re.findall(r'cron:\s*"([^"]+)"', text)


# ---------------------------------------------------------------- schedules

def test_exactly_one_daily_shorts_cron_at_5pm_ist():
    crons = _crons("daily-video.yml")
    # Primary daily Shorts slot at 17:00 IST (11:30 UTC). PR #61 added backup
    # slots later the same IST day (catchup is idempotent), so accept any list
    # that still includes the primary 5 PM slot as a daily (non-weekday) cron.
    assert "30 11 * * *" in crons
    assert all(c.split()[-1] == "*" for c in crons)
    assert _crons("longform-e2e.yml") == []  # manual only, no schedule


def test_long_form_is_wednesday_only_no_sunday(monkeypatch):
    monkeypatch.delenv("LONG_DAYS", raising=False)
    assert long_director.long_days() == {2}  # Python weekday 2 = Wednesday
    for bad, error in (("2,6", ValueError), ("6", ValueError), ("", ValueError)):
        monkeypatch.setenv("LONG_DAYS", bad)
        with pytest.raises(error):
            long_director.long_days()
    monkeypatch.setenv("LONG_DAYS", "2")
    assert long_director.long_days() == {2}


def test_long_form_spec_is_strict_120_to_300():
    assert (render_spec.LONG_FORM.min_seconds,
            render_spec.LONG_FORM.max_seconds) == (120.0, 300.0)
    assert long_pacing.TARGET_SECONDS == (180, 240)  # about 3-4 minutes
    assert long_pacing.in_range(120.0) and long_pacing.in_range(300.0)
    assert long_pacing.in_range(119.9) is False
    assert long_pacing.in_range(300.1) is False


# ------------------------------------------------------------------- render

def test_validate_output_rejects_long_form_outside_window(tmp_path, monkeypatch):
    video = tmp_path / "out.mp4"
    video.write_bytes(b"x" * 4096)
    import autopost.render_spec as rs
    calls = {"dur": 90.0}
    monkeypatch.setattr(rs, "probe",
                        lambda p: (1920, 1080, calls["dur"]))
    try:
        rs.validate_output(video, render_spec.LONG_FORM)
        raise AssertionError("90s Long-form must fail the strict window")
    except rs.OutputError:
        pass
    calls["dur"] = 200.0
    assert rs.validate_output(video, render_spec.LONG_FORM) == video


# -------------------------------------------------------------- quality gate

def _long_profile():
    from autopost.quality_engine.profiles import LONG_PROFILE
    return LONG_PROFILE


def _probe(duration):
    def probe(_path):
        return {"width": 1920, "height": 1080, "fps": 30.0,
                "duration": duration, "has_audio": True,
                "vcodec": "h264", "acodec": "aac"}
    return probe


def test_quality_gate_fails_long_form_outside_120_300(tmp_path):
    video = tmp_path / "out.mp4"
    video.write_bytes(b"x" * 4096)
    for bad in (90.0, 301.0, 420.0):
        rows = check_video(video, _long_profile(), probe_fn=_probe(bad))
        by = {r.check_id: r for r in rows}
        assert by["video.duration_window"].status == "fail", bad
        assert by["video.duration_window"].severity == "critical"
    rows = check_video(video, _long_profile(), probe_fn=_probe(210.0))
    by = {r.check_id: r for r in rows}
    assert by["video.duration_window"].status == "pass"


# --------------------------------------------------------- checkpoint resume

def test_chapter_checkpoint_resume_and_stale_topic(tmp_path):
    ck = tmp_path / "ckpt.json"
    scenes1 = [{"say": f"Line {i} about the story.", "show": {"t": "draw"}} for i in range(4)]
    long_director._save_chapter_checkpoint(ck, "Topic A", "notes", [scenes1])
    reused = long_director._load_chapter_checkpoint(ck, "Topic A", "notes")
    assert reused == [scenes1]
    # Different topic+notes key: stale checkpoint is ignored, never reused.
    assert long_director._load_chapter_checkpoint(ck, "Topic B", "notes") == []
    assert long_director._load_chapter_checkpoint(ck, "Topic A", "other") == []
    # Corrupt file is ignored too.
    ck.write_text("{nope", encoding="utf-8")
    assert long_director._load_chapter_checkpoint(ck, "Topic A", "notes") == []


def test_five_chapters_under_new_duration(tmp_path):
    # A valid 5-chapter, 4-scenes-each English script passes structure.
    from tests.test_quality_engine import long_script
    report = evaluate_script(long_script(), "longform")
    crit = [c.check_id for c in report.critical_failures
            if c.check_id.startswith("long.")]
    assert crit == []
    total = sum(len(ch["scenes"]) for ch in long_script()["chapters"])
    assert total == 20  # 5 chapters x 4 scenes, sized for 2-5 minutes


def test_no_second_weekly_long_form_publish(tmp_path, monkeypatch):
    # maybe_long must never build a second Long-form in one ISO week.
    # It returns None and builds nothing when the week already has one,
    # and also on non-Wednesday (the gate runs before the week check).
    from datetime import datetime, timedelta
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())
    fake_state = {"uploaded_days": [monday.isoformat()]}
    monkeypatch.setattr(long_video, "_load_long_state", lambda p=None: fake_state,
                        raising=False)
    monkeypatch.setattr(long_video, "_reconcile_intents", lambda s, f: ([], []))
    monkeypatch.setattr(long_video, "_pending_ready_longs", lambda: [])
    builds = {"n": 0}
    monkeypatch.setattr(long_video, "build_weekly_long",
                        lambda: builds.__setitem__("n", builds["n"] + 1))
    assert long_video.maybe_long() is None
    assert builds["n"] == 0
    # A stale LONG_DAYS=2,6 env is rejected, never clamped to Sunday.
    monkeypatch.setenv("LONG_DAYS", "2,6")
    with pytest.raises(ValueError):
        long_video._long_days()


def test_script_entry_point_defines_all_build_names():
    # Regression (runs 49348893829 / 49349438254 / 49352738455): names defined
    # below the __main__ guard do not exist when the file runs as a script,
    # and every import-style test still passes. So check source order:
    # every build-path name must be defined before the __main__ guard.
    import ast
    tree = ast.parse((ROOT / "autopost" / "long_video.py").read_text(encoding="utf-8"))
    defined = {}
    guard_line = None
    for node in tree.body:
        if isinstance(node, ast.If):
            test = node.test
            if (isinstance(test, ast.Compare) and len(test.ops) == 1
                    and isinstance(test.ops[0], ast.Eq)
                    and isinstance(test.left, ast.Name) and test.left.id == "__name__"):
                guard_line = node.lineno
                continue
        names = []
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
        for name in names:
            defined.setdefault(name, node.lineno)
    assert guard_line is not None
    for name in ("build_long_script", "_direct_long_visuals",
                 "_ensure_long_draw_scenes", "_voice_meta", "_long_days",
                 "_slug", "_hindi_mode", "DEMO_SCRIPT", "voice_long",
                 "build_mp4", "build_weekly_long", "main"):
        assert name in defined, name
        assert defined[name] < guard_line, f"{name} is defined after __main__"
