"""Final review: quality gate wired into both publish paths.

Gate off (default) must change nothing. Gate on must block a FAIL or
missing report before any platform call, and must keep the files.
"""
from __future__ import annotations

import json
import hashlib

import pytest
from conftest import make_ready_long, make_ready_video

from autopost import dm_pipeline as dm
from autopost import long_video, youtube
from autopost.quality_engine.gate import QualityGateError


@pytest.fixture
def post_env(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(dm, "READY", tmp_path / "ready")
    (tmp_path / "ready").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("YT_PRIVACY", "private")
    return tmp_path


FAIL_REPORT = {
    "overall_status": "FAIL",
    "profile": "shorts",
    "critical_failures": [{"check_id": "script.title"}],
    "checks": [],
}

PASS_REPORT = {
    "overall_status": "PASS",
    "profile": "shorts",
    "critical_failures": [],
    "checks": [],
}


def _write_report(folder, data):
    report_path = folder / "quality_report.json"
    report_path.write_text(json.dumps(data), encoding="utf-8")
    if isinstance(data.get("metadata"), dict):
        token = "gen1"
        (folder / ".quality_generation").write_text(token, encoding="utf-8")
        report_bytes = report_path.read_bytes()
        (folder / "quality_identity.json").write_text(json.dumps({
            "schema_version": 1,
            "video_id": data["video_id"],
            "profile": data["profile"],
            "artifact_fingerprint": data["metadata"]["artifact_fingerprint"],
            "build_generation_sha256": hashlib.sha256(token.encode()).hexdigest(),
            "quality_report_sha256": hashlib.sha256(report_bytes).hexdigest(),
        }), encoding="utf-8")



def _full(profile, slug, overall, fingerprint, generation="gen1"):
    crit = {"check_id": "script.title", "category": "script", "status": "fail",
            "severity": "critical", "message": "m"}
    ok = {"check_id": "script.title", "category": "script", "status": "pass",
          "severity": "informational", "message": "m"}
    return {
        "evaluator_version": "1.0.0", "video_id": slug, "profile": profile,
        "evaluated_at": "2026-12-14T00:00:00+00:00", "overall_status": overall,
        "checks": [crit] if overall == "FAIL" else [ok],
        "critical_failures": [crit] if overall == "FAIL" else [],
        "metadata": {
            "artifact_fingerprint": fingerprint,
            "video_id": slug,
            "build_generation_sha256": hashlib.sha256(
                generation.encode("utf-8")).hexdigest(),
        },
    }


def _fp(folder, slug):
    from autopost.quality_engine.evaluator import artifact_fingerprint
    return artifact_fingerprint(folder / f"{slug}.mp4")

# ------------------------------------------------------------------ shorts
def test_shorts_post_gate_off_ignores_fail_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    _write_report(post_env / "ready" / "vid", FAIL_REPORT)
    monkeypatch.delenv("QUALITY_GATE", raising=False)
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    result = dm.post(meta, "private", True, False)
    assert called == [1]
    assert result["posted"]["youtube"] == "YT1"


def test_shorts_post_gate_on_blocks_fail_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    _write_report(post_env / "ready" / "vid", FAIL_REPORT)
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []
    assert (post_env / "ready" / "vid" / "vid.mp4").is_file()


def test_shorts_post_gate_on_blocks_missing_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_shorts_post_gate_on_allows_pass_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    _write_report(post_env / "ready" / "vid", _full("shorts", "vid", "PASS", _fp(post_env / "ready" / "vid", "vid")))
    (post_env / "ready" / "vid" / ".quality_generation").write_text("gen1", encoding="utf-8")
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    result = dm.post(meta, "private", True, False)
    assert called == [1]
    assert result["posted"]["youtube"] == "YT1"


def test_shorts_post_gate_on_blocks_broken_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    (post_env / "ready" / "vid" / "quality_report.json").write_text("{broken", encoding="utf-8")
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_shorts_post_gate_off_ignores_broken_report(post_env, monkeypatch):
    meta = make_ready_video(post_env, "vid")
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / "vid")
    (post_env / "ready" / "vid" / "quality_report.json").write_text("{broken", encoding="utf-8")
    monkeypatch.delenv("QUALITY_GATE", raising=False)
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    dm.post(meta, "private", True, False)
    assert called == [1]


# ------------------------------------------------------------------ long-form
def test_long_gate_on_blocks_before_intent(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-q")
    folder = long_env / "ready" / "long" / "long-q"
    _write_report(folder, FAIL_REPORT)
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    state_file = long_env / "long_state.json"
    with pytest.raises(QualityGateError):
        long_video._upload_long_meta(meta, state_file)
    assert calls == []
    # No intent may exist: a later fixed report can still upload cleanly.
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    assert "long-q" not in (state.get("uploads") or {})
    assert (folder / "long-q.mp4").is_file()


def test_long_gate_off_uploads_despite_fail_report(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-q2")
    _write_report(long_env / "ready" / "long" / "long-q2", FAIL_REPORT)
    monkeypatch.delenv("QUALITY_GATE", raising=False)
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "VIDQ")
    result = long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == [1]
    assert result["youtube_id"] == "VIDQ"


def test_long_gate_on_allows_pass_report(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-q3")
    _write_report(long_env / "ready" / "long" / "long-q3", _full("longform", "long-q3", "PASS", _fp(long_env / "ready" / "long" / "long-q3", "long-q3")))
    (long_env / "ready" / "long" / "long-q3" / ".quality_generation").write_text("gen1", encoding="utf-8")
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "VIDP")
    result = long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == [1]
    assert result["youtube_id"] == "VIDP"
