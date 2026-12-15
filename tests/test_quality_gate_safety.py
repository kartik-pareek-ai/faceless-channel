"""PR #50 corrections: strict report structure + stale-report safety.

All fixtures are synthetic. No video is rendered; evaluation is mocked
where a failure must be forced.
"""
from __future__ import annotations

import copy
import hashlib
import json

import pytest
from conftest import make_ready_long, make_ready_video

from autopost import dm_pipeline as dm
from autopost import long_video, youtube
from autopost.quality_engine import (
    artifact_fingerprint,
    assert_publishable,
    begin_quality_build,
    check_report_file,
    invalidate_old_report,
    read_generation,
    write_identity_manifest,
)
from autopost.quality_engine.gate import QualityGateError
from autopost.quality_engine.models import CheckResult, QualityReport


def _check(status="pass", severity="informational", cid="script.title"):
    return {"check_id": cid, "category": "script", "status": status,
            "severity": severity, "message": "m"}


def valid_report(profile="shorts", video_id="vid", overall="PASS", checks=None,
                 critical=None, fingerprint="fp", generation="gen"):
    if checks is None:
        checks = [_check()]
    if critical is None:
        critical = []
    return {
        "evaluator_version": "1.0.0",
        "video_id": video_id,
        "profile": profile,
        "evaluated_at": "2026-12-14T00:00:00+00:00",
        "overall_status": overall,
        "checks": checks,
        "critical_failures": critical,
        "metadata": {
            "artifact_fingerprint": fingerprint,
            "video_id": video_id,
            "build_generation_sha256": hashlib.sha256(
                str(generation).encode("utf-8")).hexdigest(),
        },
    }


ON = {"QUALITY_GATE": "1"}


# ------------------------------------------------------------- unit: shape
@pytest.mark.parametrize("mutate", [
    lambda r: r.clear(),                                            # {} blocks
    lambda r: r.pop("overall_status"),
    lambda r: r.update(overall_status="OK"),
    lambda r: r.update(overall_status="pass"),
    lambda r: r.pop("video_id"),
    lambda r: r.pop("profile"),
    lambda r: r.pop("evaluated_at"),
    lambda r: r.pop("evaluator_version"),
    lambda r: r.pop("checks"),
    lambda r: r.pop("critical_failures"),
    lambda r: r.update(video_id=""),
    lambda r: r.update(profile="square"),
    lambda r: r.update(checks=[]),
    lambda r: r.update(checks="x"),
    lambda r: r.update(checks=[42]),
    lambda r: r.update(checks=[{"status": "pass", "severity": "minor"}]),
    lambda r: r.update(checks=[_check(status="weird")]),
    lambda r: r.update(checks=[_check(severity="fatal")]),
    lambda r: r.update(critical_failures="x"),
    lambda r: r.update(critical_failures=[{"nope": 1}]),
])
def test_malformed_report_blocks_when_gate_on(mutate):
    report = valid_report()
    mutate(report)
    with pytest.raises(QualityGateError):
        assert_publishable(report, env=ON)


def test_malformed_report_allowed_when_gate_off():
    assert assert_publishable({}, env={"QUALITY_GATE": "0"}) is None
    assert assert_publishable(None, env={"QUALITY_GATE": "0"}) is None
    with pytest.raises(QualityGateError):
        assert_publishable({}, env={})


def test_identity_mismatch_blocks():
    with pytest.raises(QualityGateError):  # wrong profile
        assert_publishable(valid_report(profile="longform"), env=ON,
                           expected_profile="shorts")
    with pytest.raises(QualityGateError):  # wrong video id
        assert_publishable(valid_report(video_id="other"), env=ON,
                           expected_video_id="vid")
    with pytest.raises(QualityGateError):  # wrong fingerprint
        assert_publishable(valid_report(fingerprint="abc"), env=ON,
                           expected_fingerprint="xyz")


def test_contradictory_reports_block():
    # PASS but a check did not pass.
    r = valid_report(overall="PASS", checks=[_check(status="warning", severity="minor")])
    with pytest.raises(QualityGateError):
        assert_publishable(r, env=ON)
    # PASS with a critical failure listed.
    crit = _check(status="fail", severity="critical")
    r = valid_report(overall="PASS", checks=[crit], critical=[crit])
    with pytest.raises(QualityGateError):
        assert_publishable(r, env=ON)
    # PASS_WITH_WARNINGS with a critical failure.
    r = valid_report(overall="PASS_WITH_WARNINGS", checks=[crit], critical=[crit])
    with pytest.raises(QualityGateError):
        assert_publishable(r, env=ON)
    # FAIL with no critical failure at all.
    r = valid_report(overall="FAIL", checks=[_check(status="fail", severity="major")])
    with pytest.raises(QualityGateError):
        assert_publishable(r, env=ON)
    # Critical failure in checks but not listed.
    r = valid_report(overall="FAIL", checks=[crit], critical=[])
    with pytest.raises(QualityGateError):
        assert_publishable(r, env=ON)


FULL = dict(expected_profile="shorts", expected_video_id="vid",
            expected_fingerprint="fp", expected_generation="gen")


def test_valid_reports_pass_gate():
    assert assert_publishable(valid_report(), env=ON, **FULL) is None
    warn = valid_report(overall="PASS_WITH_WARNINGS",
                        checks=[_check(status="warning", severity="minor")])
    assert assert_publishable(warn, env=ON, **FULL) is None
    crit = _check(status="fail", severity="critical")
    bad = valid_report(overall="FAIL", checks=[crit], critical=[crit])
    with pytest.raises(QualityGateError):
        assert_publishable(bad, env=ON, **FULL)  # honest FAIL still blocks


def test_quality_report_object_validates_via_to_dict():
    good = QualityReport("vid", "shorts", [CheckResult("x", "script", "pass", "informational", "ok")])
    good.metadata["artifact_fingerprint"] = "fp"
    good.metadata["build_generation_sha256"] = hashlib.sha256(b"gen").hexdigest()
    assert assert_publishable(good, env=ON, expected_profile="shorts",
                              expected_video_id="vid", expected_fingerprint="fp",
                              expected_generation="gen") is None
    bad = QualityReport("vid", "shorts", [CheckResult("x", "script", "fail", "critical", "boom")])
    with pytest.raises(QualityGateError):
        assert_publishable(bad, env=ON, expected_profile="shorts", expected_video_id="vid",
                           expected_fingerprint="fp", expected_generation="gen")


def test_check_report_file(tmp_path):
    path = tmp_path / "quality_report.json"
    with pytest.raises(QualityGateError):  # missing
        check_report_file(path, env=ON)
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(QualityGateError):  # unreadable JSON
        check_report_file(path, env=ON)
    path.write_text(json.dumps([1, 2]), encoding="utf-8")
    with pytest.raises(QualityGateError):  # not an object
        check_report_file(path, env=ON)
    # Gate off: never raises, even for junk.
    assert check_report_file(path, env={"QUALITY_GATE": "0"}) is None
    with pytest.raises(QualityGateError):
        check_report_file(path, env={})


# ------------------------------------------------------- fingerprint/stale
def test_fingerprint_is_deterministic_and_content_bound(tmp_path):
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x" * 4096)
    fp1 = artifact_fingerprint(f)
    assert fp1 == artifact_fingerprint(f)
    f.write_bytes(b"y" * 4096)
    assert artifact_fingerprint(f) != fp1


def test_identity_manifest_binds_full_report_video_and_hashed_generation(tmp_path):
    folder = tmp_path / "vid"
    folder.mkdir()
    video = folder / "vid.mp4"
    video.write_bytes(b"finished video bytes")
    (folder / ".quality_generation").write_text("private-build-token", encoding="utf-8")
    report = valid_report(
        video_id="vid", fingerprint=artifact_fingerprint(video),
        generation="private-build-token")
    report["metadata"]["video_id"] = "vid"
    (folder / "quality_report.json").write_text(json.dumps(report), encoding="utf-8")

    manifest_path = write_identity_manifest(folder, video)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["quality_report_sha256"] == hashlib.sha256(
        (folder / "quality_report.json").read_bytes()).hexdigest()
    assert manifest["artifact_fingerprint"] == artifact_fingerprint(video)
    assert manifest["build_generation_sha256"] == hashlib.sha256(
        b"private-build-token").hexdigest()
    assert "private-build-token" not in manifest_path.read_text(encoding="utf-8")

    video.write_bytes(b"replaced video bytes")
    with pytest.raises(ValueError, match="fingerprint"):
        write_identity_manifest(folder, video)


def test_invalidate_old_report_removes_only_the_report(tmp_path):
    (tmp_path / "quality_report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "keep.txt").write_text("k", encoding="utf-8")
    invalidate_old_report(tmp_path)
    assert not (tmp_path / "quality_report.json").exists()
    assert (tmp_path / "keep.txt").is_file()


# ------------------------------------------------------------- shorts paths
@pytest.fixture
def post_env(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(dm, "READY", tmp_path / "ready")
    (tmp_path / "ready").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("YT_PRIVACY", "private")
    return tmp_path


def _shorts_meta(post_env, slug="vid"):
    meta = make_ready_video(post_env, slug)
    meta["hook"] = "hook"; meta["tags"] = []; meta["hashtags"] = []
    meta["ready_dir"] = str(post_env / "ready" / slug)
    return meta


def _shorts_report(post_env, slug="vid", **kw):
    folder = post_env / "ready" / slug
    kw.setdefault("profile", "shorts")
    kw.setdefault("video_id", slug)
    kw.setdefault("fingerprint", artifact_fingerprint(folder / f"{slug}.mp4"))
    (folder / "quality_report.json").write_text(json.dumps(valid_report(**kw)), encoding="utf-8")
    if "generation" not in kw:
        (folder / ".quality_generation").write_text("gen", encoding="utf-8")
    _write_identity_fixture(folder)


def _write_identity_fixture(folder):
    report_bytes = (folder / "quality_report.json").read_bytes()
    report = json.loads(report_bytes)
    token = (folder / ".quality_generation").read_text(encoding="utf-8").strip()
    (folder / "quality_identity.json").write_text(json.dumps({
        "schema_version": 1,
        "video_id": report["video_id"],
        "profile": report["profile"],
        "artifact_fingerprint": report["metadata"]["artifact_fingerprint"],
        "build_generation_sha256": hashlib.sha256(token.encode()).hexdigest(),
        "quality_report_sha256": hashlib.sha256(report_bytes).hexdigest(),
    }), encoding="utf-8")


def test_shorts_empty_report_blocks_before_upload(post_env, monkeypatch):
    meta = _shorts_meta(post_env)
    (post_env / "ready" / "vid" / "quality_report.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_shorts_wrong_profile_and_wrong_id_block(post_env, monkeypatch):
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    _shorts_meta(post_env)
    _shorts_report(post_env, profile="longform")
    with pytest.raises(QualityGateError):
        dm.post(_shorts_meta(post_env), "private", True, False)
    _shorts_report(post_env, video_id="someone-else")
    with pytest.raises(QualityGateError):
        dm.post(_shorts_meta(post_env), "private", True, False)
    assert called == []


def test_shorts_stale_fingerprint_blocks(post_env, monkeypatch):
    meta = _shorts_meta(post_env)
    _shorts_report(post_env, fingerprint="deadbeef")
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_shorts_valid_pass_and_warnings_allow(post_env, monkeypatch):
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT1")
    _shorts_meta(post_env)
    _shorts_report(post_env)
    assert dm.post(_shorts_meta(post_env), "private", True, False)["posted"]["youtube"] == "YT1"
    _shorts_report(post_env, overall="PASS_WITH_WARNINGS",
                   checks=[_check(status="warning", severity="minor")])
    assert dm.post(_shorts_meta(post_env), "private", True, False)["posted"]["youtube"] == "YT1"
    assert called == [1, 1]


def test_shorts_gate_off_ignores_empty_report(post_env, monkeypatch):
    meta = _shorts_meta(post_env)
    (post_env / "ready" / "vid" / "quality_report.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("QUALITY_GATE", "0")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    dm.post(meta, "private", True, False)
    assert called == [1]


# ------------------------------------------------------------ long-form path
def _long_report(long_env, slug, **kw):
    folder = long_env / "ready" / "long" / slug
    kw.setdefault("profile", "longform")
    kw.setdefault("video_id", slug)
    kw.setdefault("fingerprint", artifact_fingerprint(folder / f"{slug}.mp4"))
    (folder / "quality_report.json").write_text(json.dumps(valid_report(**kw)), encoding="utf-8")
    (folder / ".quality_generation").write_text(str(kw.get("generation", "gen")), encoding="utf-8")
    _write_identity_fixture(folder)


def test_long_empty_or_wrong_report_blocks_before_intent(long_env, monkeypatch):
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    meta = make_ready_long(long_env, "long-s1")
    (long_env / "ready" / "long" / "long-s1" / "quality_report.json").write_text("{}", encoding="utf-8")
    with pytest.raises(QualityGateError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    _long_report(long_env, "long-s1", profile="shorts")
    with pytest.raises(QualityGateError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []
    state_file = long_env / "long_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    assert "long-s1" not in (state.get("uploads") or {})


def test_long_valid_pass_allows(long_env, monkeypatch):
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "VIDP")
    meta = make_ready_long(long_env, "long-s2")
    _long_report(long_env, "long-s2")
    result = long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == [1]
    assert result["youtube_id"] == "VIDP"


# ---------------------------------------------- stale report after failed eval
def test_failed_evaluation_removes_stale_pass_report(tmp_path, monkeypatch):
    """Simulate the build flow: invalidate -> evaluation raises -> no report."""
    from autopost.quality_engine import evaluator

    vdir = tmp_path / "v"
    vdir.mkdir()
    (vdir / "quality_report.json").write_text(json.dumps(valid_report()), encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(evaluator, "write_report", boom)
    invalidate_old_report(vdir)
    with pytest.raises(RuntimeError):
        evaluator.evaluate_video(vdir, fmt="shorts", video=None)
    assert not (vdir / "quality_report.json").exists()
    # Gate on: the missing report blocks.
    with pytest.raises(QualityGateError):
        check_report_file(vdir / "quality_report.json", env=ON)


def test_failed_evaluation_then_gate_on_blocks_shorts_post(post_env, monkeypatch, tmp_path):
    """Stale PASS in source folder is removed before eval; nothing is copied."""
    meta = _shorts_meta(post_env)
    folder = post_env / "ready" / "vid"
    _shorts_report(post_env)  # stale valid PASS for the old file
    # Rebuild changes the file; evaluation fails, so invalidation must win.
    (folder / "vid.mp4").write_bytes(b"brand new render" * 64)
    invalidate_old_report(folder)
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_dm_build_invalidates_before_evaluating(monkeypatch):
    """Source check: both build paths invalidate before evaluate."""
    import inspect

    from autopost import dm_pipeline

    for fn in (dm_pipeline.build, dm_pipeline.resume_build):
        src = inspect.getsource(fn)
        assert "begin_quality_build" in src
        assert src.index("begin_quality_build") < src.index("_q_eval(vdir")


# ------------------------- fail-closed generation + fingerprint --------
def test_invalidate_old_report_returns_false_when_removal_fails(tmp_path, monkeypatch):
    """Deletion failure is visible to the caller, never silently OK."""
    (tmp_path / "quality_report.json").write_text("{}", encoding="utf-8")

    def boom(*a, **k):
        raise OSError("locked")

    monkeypatch.setattr(type(tmp_path / "quality_report.json"), "unlink", boom)
    assert invalidate_old_report(tmp_path) is False
    assert (tmp_path / "quality_report.json").exists()


def test_begin_quality_build_raises_when_removal_fails(tmp_path, monkeypatch):
    """Unproven freshness raises; the new generation token is already written."""
    (tmp_path / "quality_report.json").write_text("{}", encoding="utf-8")
    from autopost.quality_engine import evaluator
    monkeypatch.setattr(evaluator, "invalidate_old_report", lambda *a, **k: False)
    with pytest.raises(OSError):
        begin_quality_build(tmp_path)
    token = read_generation(tmp_path)
    assert token


def test_begin_quality_build_removes_report_and_rotates_generation(tmp_path):
    first = begin_quality_build(tmp_path)
    (tmp_path / "quality_report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "quality_identity.json").write_text("{}", encoding="utf-8")
    second = begin_quality_build(tmp_path)
    assert second != first
    assert read_generation(tmp_path) == second
    assert not (tmp_path / "quality_report.json").exists()
    assert not (tmp_path / "quality_identity.json").exists()


def test_stale_pass_cannot_authorize_rebuilt_artifact_shorts(post_env, monkeypatch):
    """Old PASS + rebuilt file + new generation token -> gate blocks, no upload."""
    meta = _shorts_meta(post_env)
    folder = post_env / "ready" / "vid"
    _shorts_report(post_env)  # valid PASS for the old file and token gen
    (folder / "vid.mp4").write_bytes(b"rebuilt bytes" * 64)
    begin_quality_build(folder)  # rebuild: token rotates, old report removed
    # Even if a stale PASS file somehow survives in the folder, it must not pass.
    _shorts_report(post_env, generation="gen")  # old token, folder token is new
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_missing_expected_fingerprint_blocks():
    """Callers can never skip the fingerprint check by passing None."""
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON)
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON, expected_fingerprint=None,
                           expected_generation="gen")


def test_missing_report_fingerprint_blocks():
    report = valid_report(fingerprint=None)
    with pytest.raises(QualityGateError):
        assert_publishable(report, env=ON, expected_fingerprint="fp",
                           expected_generation="gen")


def test_missing_generation_token_blocks_shorts(post_env, monkeypatch):
    """No .quality_generation file in the ready folder -> gate blocks."""
    meta = _shorts_meta(post_env)
    _shorts_report(post_env)
    (post_env / "ready" / "vid" / ".quality_generation").unlink()
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_fingerprint_failure_blocks_shorts(post_env, monkeypatch):
    """An OSError while hashing the ready file blocks when the gate is on."""
    meta = _shorts_meta(post_env)
    _shorts_report(post_env)
    monkeypatch.setenv("QUALITY_GATE", "1")
    called = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: called.append(1) or "YT")
    from autopost.quality_engine import evaluator
    def boom(*a, **k):
        raise OSError("unreadable")
    monkeypatch.setattr(evaluator, "artifact_fingerprint", boom)
    with pytest.raises(QualityGateError):
        dm.post(meta, "private", True, False)
    assert called == []


def test_intermediate_fingerprint_mismatch_blocks_long(long_env, monkeypatch):
    """Report stamped on the build file must not authorize a different ready file."""
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    meta = make_ready_long(long_env, "long-fp")
    _long_report(long_env, "long-fp")  # fingerprint of the current ready file
    folder = long_env / "ready" / "long" / "long-fp"
    (folder / "long-fp.mp4").write_bytes(b"different ready bytes" * 32)
    with pytest.raises(QualityGateError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []
    state_file = long_env / "long_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    assert "long-fp" not in (state.get("uploads") or {})


def test_missing_generation_token_blocks_long_without_intent(long_env, monkeypatch):
    monkeypatch.setenv("QUALITY_GATE", "1")
    calls = []
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: calls.append(1) or "V")
    meta = make_ready_long(long_env, "long-gen")
    _long_report(long_env, "long-gen")
    (long_env / "ready" / "long" / "long-gen" / ".quality_generation").unlink()
    with pytest.raises(QualityGateError):
        long_video._upload_long_meta(meta, long_env / "long_state.json")
    assert calls == []
    state_file = long_env / "long_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    assert "long-gen" not in (state.get("uploads") or {})


def test_generation_mismatch_blocks():
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(generation="old"), env=ON,
                           expected_fingerprint="fp", expected_generation="new")


# ------------------------- mandatory identity: no bypass --------------
@pytest.mark.parametrize("bad_generation", [None, "", "   ", "<missing>", 7])
def test_invalid_expected_generation_blocks(bad_generation):
    """None, empty, sentinel or non-string generation can never skip the check."""
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON, expected_profile="shorts",
                           expected_video_id="vid", expected_fingerprint="fp",
                           expected_generation=bad_generation)


@pytest.mark.parametrize("bad_report_generation", [None, "", "   "])
def test_missing_report_generation_blocks(bad_report_generation):
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(generation=bad_report_generation), env=ON, **FULL)
    report = valid_report()
    del report["metadata"]["build_generation_sha256"]
    with pytest.raises(QualityGateError):
        assert_publishable(report, env=ON, **FULL)


@pytest.mark.parametrize("missing", ["expected_profile", "expected_video_id"])
def test_missing_identity_argument_blocks(missing):
    kwargs = dict(FULL)
    kwargs[missing] = None
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON, **kwargs)
    kwargs[missing] = ""
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON, **kwargs)
    del kwargs[missing]
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env=ON, **kwargs)


def test_wrong_profile_and_video_id_block_with_full_identity():
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(profile="longform"), env=ON, **FULL)
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(video_id="other"), env=ON, **FULL)


def test_gate_off_ignores_missing_identity_arguments():
    assert assert_publishable(valid_report(), env={"QUALITY_GATE": "0"}) is None
    assert assert_publishable({}, env={"QUALITY_GATE": "0"}) is None
    assert check_report_file("nope.json", env={"QUALITY_GATE": "0"}) is None
    with pytest.raises(QualityGateError):
        assert_publishable(valid_report(), env={})
    with pytest.raises(QualityGateError):
        check_report_file("nope.json", env={})


def test_both_pipeline_callers_pass_full_identity():
    """Source check: Shorts and long-form supply profile, id, fingerprint, token."""
    import inspect

    shorts_src = inspect.getsource(dm.post)
    for token in ('expected_profile="shorts"', "expected_video_id=",
                  "expected_fingerprint=", "expected_generation="):
        assert token in shorts_src, token
    long_src = inspect.getsource(long_video._assert_quality_gate)
    for token in ('expected_profile="longform"', "expected_video_id=str(slug)",
                  "expected_fingerprint=fp", "expected_generation="):
        assert token in long_src, token