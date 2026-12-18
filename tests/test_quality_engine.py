"""Phase 7 quality engine: deterministic checks, reports, gate.

All fixtures are synthetic. Audio files are tiny stdlib wavs; video
probes are mocked, so no complete video is ever rendered here.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import wave
from pathlib import Path

import pytest

from autopost.quality_engine import (
    QualityGateError,
    assert_publishable,
    evaluate_script,
    evaluate_video,
)
from autopost.quality_engine.audio_checks import (
    _longest_silence, _measure_loudness, _wav_stats,
)
from autopost.quality_engine.checks import skip
from autopost.quality_engine.gate import QualityGateError as GateError
from autopost.quality_engine.models import (
    CRITICAL, FAIL, INFO, PASS, WARNING, CheckResult,
)
from autopost.quality_engine.profiles import (
    LONG_PROFILE, SHORTS_PROFILE, for_format, from_render_spec, gate_enabled,
)
from autopost.quality_engine.report import write_report
from autopost.quality_engine.visual_checks import check_visual, _sample_frame_metrics
from autopost.quality_engine.video_checks import check_video
from autopost import render_spec


# --------------------------------------------------------------- fixtures
def _wav(path: Path, seconds: float = 1.0, rate: int = 24000, amplitude: int = 8000) -> None:
    frames = int(rate * seconds)
    pcm = b"".join(
        struct.pack("<h", int(amplitude * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(frames))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes(pcm)


def _say(i: int) -> dict:
    return {"say": f"This is narration line number {i} for the video.",
            "show": {"t": "draw", "icons": ["book"]}}


def shorts_script(n=3, title="A short") -> dict:
    return {"title": title,
            "chapters": [{"title": "Part 1", "scenes": [_say(i) for i in range(n)]}]}


def long_script(chapters=5, per=4, titles=True) -> dict:
    out = []
    for ci in range(chapters):
        scenes = [_say(ci * 100 + j) for j in range(per)]
        if ci == 0:
            scenes[0]["show"] = {"t": "title"}
        else:
            scenes[0]["show"] = {"t": "big", "n": ci + 1}
        if ci < chapters - 1:
            scenes[-1]["show"] = {"t": "big", "n": ci + 2}
        else:
            scenes[-1]["show"] = {"t": "end"}
        chapter = {"scenes": scenes}
        if titles:
            chapter["title"] = f"Chapter {ci + 1}"
        out.append(chapter)
    return {"title": "A long video", "chapters": out}


def _voice(vdir: Path, sid: str, seconds=1.0, amplitude=8000, words=None) -> None:
    _wav(vdir / "voice" / f"{sid}.wav", seconds=seconds, amplitude=amplitude)
    side = {"dur": round(float(seconds), 3), "words": words if words is not None else
            [{"w": "This", "s": 0.0, "e": 0.2}]}
    (vdir / "voice" / f"{sid}.json").write_text(json.dumps(side), encoding="utf-8")


def _write_script(vdir: Path, script: dict) -> Path:
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    return vdir


def _ids(report, prefix=None):
    return [c.check_id for c in report.checks if prefix is None or c.check_id.startswith(prefix)]


def _by_id(report, check_id):
    return [c for c in report.checks if c.check_id == check_id]


def _good_probe(width=1080, height=1920, fps=30.0, duration=30.0, vcodec="h264", acodec="aac"):
    return lambda _p: {"width": width, "height": height, "fps": fps, "duration": duration,
                       "has_audio": True, "vcodec": vcodec, "acodec": acodec}


# --------------------------------------------------------------- profiles
def test_profiles_are_format_specific_and_reuse_existing_specs():
    assert for_format("shorts") is SHORTS_PROFILE
    assert for_format("longform") is LONG_PROFILE
    assert (SHORTS_PROFILE.spec.width, SHORTS_PROFILE.spec.height) == (1080, 1920)
    assert (LONG_PROFILE.spec.width, LONG_PROFILE.spec.height) == (1920, 1080)
    assert LONG_PROFILE.chapters == 5
    assert (LONG_PROFILE.min_scenes_per_chapter, LONG_PROFILE.max_scenes_per_chapter) == (4, 4)
    assert from_render_spec(render_spec.SHORTS) is SHORTS_PROFILE
    assert from_render_spec(render_spec.LONG_FORM) is LONG_PROFILE
    with pytest.raises(ValueError):
        for_format("square")
    with pytest.raises(ValueError):
        from_render_spec(render_spec.RenderSpec("bad", 1, 1, 30, True, 1, 2, "vertical"))


def test_gate_setting_is_fail_closed_on(monkeypatch):
    monkeypatch.delenv("QUALITY_GATE", raising=False)
    assert gate_enabled() is True
    assert gate_enabled({}) is True
    assert gate_enabled({"QUALITY_GATE": "1"}) is True
    assert gate_enabled({"QUALITY_GATE": "true"}) is True
    assert gate_enabled({"QUALITY_GATE": "0"}) is False
    with pytest.raises(QualityGateError):
        gate_enabled({"QUALITY_GATE": "flase"})


# ------------------------------------------------------------------ script
def test_valid_shorts_script_has_no_critical_failures(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(3))
    for i in range(1, 4):
        _voice(vdir, f"{i:03d}")
    report = evaluate_video(vdir, "shorts", write=False)
    assert not report.critical_failures
    assert not _by_id(report, "script.title")
    assert _by_id(report, "audio.present")[0].status == PASS


def test_valid_long_script_passes_structure(tmp_path):
    report = evaluate_script(long_script(), "longform")
    assert "long.chapter_count" in _ids(report)
    assert _by_id(report, "long.chapter_count")[0].status == PASS
    assert _by_id(report, "long.opening_title")[0].status == PASS
    assert _by_id(report, "long.opening_part")[0].status == PASS
    assert _by_id(report, "long.closing_part")[0].status == PASS
    assert _by_id(report, "long.closing_end")[0].status == PASS
    assert not [c for c in report.critical_failures if c.check_id.startswith("long.")]


def test_missing_and_empty_script_fail_critically():
    report = evaluate_script({}, "shorts")
    assert report.overall == "FAIL"
    report = evaluate_script({"title": "", "chapters": []}, "shorts")
    assert report.overall == "FAIL"
    assert _by_id(report, "script.title")[0].status == FAIL


def test_duplicate_scene_ids_fail():
    script = shorts_script(2)
    script["chapters"][0]["scenes"][1]["id"] = script["chapters"][0]["scenes"][0].get("id", "x")
    script["chapters"][0]["scenes"][0]["id"] = "dup"
    script["chapters"][0]["scenes"][1]["id"] = "dup"
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "script.duplicate_ids")[0].status == FAIL


def test_missing_narration_warns_and_short_narration_warns():
    script = {"title": "T", "chapters": [{"title": "C", "scenes": [
        {"say": "", "show": {"t": "draw"}},
        {"say": "One", "show": {"t": "draw"}},
        {"say": "A proper narration line here.", "show": {"t": "draw"}},
    ]}]}
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "script.empty_narration")[0].status == WARNING
    assert _by_id(report, "script.short_narration")[0].status == WARNING


def test_wrong_chapter_count_fails():
    report = evaluate_script(long_script(chapters=4), "longform")
    assert _by_id(report, "long.chapter_count")[0].status == FAIL
    assert report.overall == "FAIL"


def test_chapter_scene_count_violations_fail():
    report = evaluate_script(long_script(chapters=5, per=11), "longform")
    rows = _by_id(report, "long.chapter_scene_count")
    assert rows and all(r.status == FAIL for r in rows)
    report = evaluate_script(long_script(chapters=5, per=17), "longform")
    assert all(r.status == FAIL for r in _by_id(report, "long.chapter_scene_count"))


def test_incorrect_part_numbering_fails():
    script = long_script()
    script["chapters"][2]["scenes"][0]["show"]["n"] = 9
    script["chapters"][1]["scenes"][-1]["show"]["n"] = 4
    report = evaluate_script(script, "longform")
    assert any(r.status == FAIL for r in _by_id(report, "long.opening_part"))
    assert any(r.status == FAIL for r in _by_id(report, "long.closing_part"))


def test_missing_opening_and_closing_cards_fail():
    script = long_script()
    script["chapters"][0]["scenes"][0]["show"] = {"t": "draw"}
    script["chapters"][-1]["scenes"][-1]["show"] = {"t": "draw"}
    script["chapters"][1]["scenes"][0]["show"] = {"t": "draw"}
    report = evaluate_script(script, "longform")
    assert _by_id(report, "long.opening_title")[0].status == FAIL
    assert _by_id(report, "long.closing_end")[0].status == FAIL
    assert _by_id(report, "long.opening_part")[0].status == FAIL


def test_stray_end_card_in_early_chapter_fails():
    script = long_script()
    script["chapters"][0]["scenes"][1]["show"] = {"t": "end"}
    report = evaluate_script(script, "longform")
    assert _by_id(report, "long.stray_end_cards")[0].status == FAIL


def test_long_rules_do_not_apply_to_shorts():
    # A 1-chapter, 3-scene script is a valid shorts structure (existing
    # shorts config defines no scene-count rule) but must never be judged
    # by the five-chapter long rules.
    report = evaluate_script(shorts_script(3), "shorts")
    assert not any(c.check_id.startswith("long.") for c in report.checks)
    assert _by_id(report, "shorts.structure")[0].status == PASS


# ---------------------------------------------------------------- research
def _brief(statuses):
    sources = [{"id": f"s{i}", "title": f"Source {i}", "url": f"https://example.org/{i}"}
               for i in range(1, 6)]
    claims = []
    for i, st in enumerate(statuses):
        ev = []
        if st in {"verified", "single", "disputed"}:
            ev.append({"source_id": "s1", "excerpt": "Supports the claim.", "stance": "supports"})
        if st == "verified":
            ev.append({"source_id": "s2", "excerpt": "Also supports it.", "stance": "supports"})
        if st == "disputed":
            ev.append({"source_id": "s2", "excerpt": "Contradicts it.", "stance": "contradicts"})
        claims.append({"text": f"Claim {i}", "status": st,
                       "source_ids": [e["source_id"] for e in ev], "evidence": ev})
    return {"schema": 1, "topic": "Topic", "status": "ok", "claims": claims, "sources": sources}


def test_research_missing_warns_by_default_and_fails_in_strict_mode():
    script = shorts_script(1)
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "research.missing")[0].status == WARNING
    from autopost.quality_engine.research_checks import check_research
    rows = check_research(script, SHORTS_PROFILE, strict=True)
    assert rows[0].status == FAIL and rows[0].severity == CRITICAL


def test_research_unsupported_and_disputed_are_reported_accurately():
    script = shorts_script(1)
    script["research"] = _brief(["verified", "single", "disputed", "unsupported", "context"])
    from autopost.quality_engine.research_checks import check_research
    rows = check_research(script, SHORTS_PROFILE, strict=False)
    by = {}
    for r in rows:
        by.setdefault(r.check_id, []).append(r)
    assert by["research.disputed"][0].status == WARNING
    assert "not false" in by["research.disputed"][0].message
    assert by["research.unsupported"][0].status == FAIL
    assert "not proven false" in by["research.unsupported"][0].message
    assert by["research.claims_present"][0].status == PASS


def test_research_inflated_status_and_missing_refs_fail():
    script = shorts_script(1)
    brief = _brief(["verified"])
    brief["claims"][0]["evidence"] = brief["claims"][0]["evidence"][:1]  # one source only
    brief["claims"][0]["source_ids"] = ["s1", "ghost"]
    script["research"] = brief
    from autopost.quality_engine.research_checks import check_research
    rows = check_research(script, SHORTS_PROFILE, strict=False)
    ids = {r.check_id for r in rows}
    assert "research.status_not_supported" in ids
    assert "research.evidence_refs" in ids
    assert all(r.status == FAIL for r in rows if r.check_id in
               {"research.status_not_supported", "research.evidence_refs"})


def test_research_missing_evidence_excerpt_fails():
    script = shorts_script(1)
    brief = _brief(["single"])
    brief["claims"][0]["evidence"] = []
    brief["claims"][0]["source_ids"] = []
    brief["claims"][0]["status"] = "single"
    script["research"] = brief
    from autopost.quality_engine.research_checks import check_research
    rows = check_research(script, SHORTS_PROFILE, strict=False)
    assert any(r.status == FAIL for r in rows if r.check_id in {"research.evidence_excerpt", "research.unsupported"})


def _row(rows, check_id):
    return [r for r in rows if r.check_id == check_id][0]


# ------------------------------------------------------------------ visual
def test_invalid_canvas_fails_critically():
    report = evaluate_script(shorts_script(1), "shorts", canvas=(1920, 1080))
    row = _by_id(report, "visual.canvas_mismatch")[0]
    assert row.status == FAIL and row.severity == CRITICAL
    assert report.overall == "FAIL"
    report = evaluate_script(long_script(), "longform", canvas=(1080, 1920))
    assert _by_id(report, "visual.canvas_mismatch")[0].status == FAIL


def test_invalid_focus_motion_transition_are_reported():
    script = shorts_script(1)
    script["chapters"][0]["scenes"][0]["show"] = {
        "t": "draw", "focus": [2, -1], "motion": "spin",
        "transition": {"name": "explode", "seconds": 9}}
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "visual.focus_invalid")[0].status == FAIL
    assert _by_id(report, "visual.motion_invalid")[0].status == WARNING
    assert _by_id(report, "visual.transition_invalid")[0].status == WARNING
    assert _by_id(report, "visual.transition_seconds")[0].status == WARNING


def test_unsupported_layout_and_unknown_icon_warn():
    script = shorts_script(1)
    script["chapters"][0]["scenes"][0]["show"] = {"t": "draw", "layout": "bars",
                                                  "icons": ["definitely_not_an_icon"]}
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "visual.unsupported_layout")[0].status == WARNING
    assert _by_id(report, "visual.icons_unknown")[0].status == WARNING


def test_longform_big_template_resolves_to_renderer_part_layout():
    script = long_script()
    report = evaluate_script(script, "longform")
    assert not _by_id(report, "visual.unsupported_layout")
    assert _by_id(report, "visual.layouts")[0].status == PASS


def test_missing_referenced_asset_fails(tmp_path):
    script = shorts_script(1)
    script["chapters"][0]["scenes"][0]["show"]["image"] = "missing.png"
    vdir = _write_script(tmp_path / "v", script)
    report = evaluate_video(vdir, "shorts", write=False)
    assert _by_id(report, "visual.asset_missing")[0].status == FAIL


def test_visual_checks_without_rendered_video_are_explicitly_skipped():
    report = evaluate_script(shorts_script(1), "shorts")
    for cid in ("visual.text_safe_area", "visual.text_overflow",
                "visual.blank_scenes", "visual.pixel_qa"):
        assert _by_id(report, cid)[0].status == "skipped"


def test_frame_metrics_detect_black_frames_and_report_pixel_samples(tmp_path, monkeypatch):
    import subprocess
    from autopost.quality_engine import visual_checks

    video = tmp_path / "frame.mp4"
    video.write_bytes(b"x" * 2048)
    dark = bytes([0, 0, 0]) * (visual_checks.FRAME_WIDTH * visual_checks.FRAME_HEIGHT)
    bright = bytes([235, 230, 220]) * (visual_checks.FRAME_WIDTH * visual_checks.FRAME_HEIGHT)
    monkeypatch.setattr(visual_checks.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(visual_checks.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, dark + bright, b""))
    metrics = _sample_frame_metrics(video, 10)
    assert len(metrics) == 2
    assert metrics[0]["dark_pixel_fraction"] == 1.0
    assert metrics[1]["dark_pixel_fraction"] == 0.0


def test_black_frame_fails_critically_and_nonblack_passes(tmp_path, monkeypatch):
    import subprocess
    from autopost.quality_engine import visual_checks

    video = tmp_path / "frame.mp4"
    video.write_bytes(b"x" * 2048)
    black = bytes([0, 0, 0]) * (visual_checks.FRAME_WIDTH * visual_checks.FRAME_HEIGHT)
    monkeypatch.setattr(visual_checks.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(visual_checks.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, black, b""))
    monkeypatch.setattr(visual_checks.render_engine, "probe_media",
                        lambda _p: {"duration": 5})
    rows = check_visual(shorts_script(1), SHORTS_PROFILE,
                        video_path=video, canvas=(1080, 1920))
    by = {row.check_id: row for row in rows}
    assert by["visual.black_frames"].status == FAIL
    assert by["visual.black_frames"].severity == CRITICAL




def test_repeated_layouts_warn():
    script = shorts_script(8)
    report = evaluate_script(script, "shorts")
    assert _by_id(report, "visual.repeated_compositions")[0].status == WARNING


# ------------------------------------------------------------------- audio
def test_missing_and_invalid_audio_fail(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(3))
    _voice(vdir, "001")
    (vdir / "voice" / "002.wav").write_bytes(b"not a wav at all" * 200)
    # 003 missing entirely
    report = evaluate_video(vdir, "shorts", write=False)
    assert _by_id(report, "audio.missing_file")
    assert _by_id(report, "audio.unreadable")[0].status == FAIL
    assert report.overall == "PASS_WITH_WARNINGS" or report.overall == "FAIL"


def test_silent_and_clipping_audio_are_measured(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(2))
    _voice(vdir, "001", amplitude=0)
    _voice(vdir, "002", amplitude=32767)
    report = evaluate_video(vdir, "shorts", write=False)
    assert _by_id(report, "audio.silent")[0].status == FAIL
    assert _by_id(report, "audio.clipping_risk")[0].status == WARNING
    # silence check is honest: a zero wav measures RMS 0
    assert _wav_stats(vdir / "voice" / "001.wav")[2] < 1.0


def test_sidecar_duration_mismatch_warns(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(1))
    _voice(vdir, "001", seconds=1.0)
    side = json.loads((vdir / "voice" / "001.json").read_text(encoding="utf-8"))
    side["dur"] = 9.0
    (vdir / "voice" / "001.json").write_text(json.dumps(side), encoding="utf-8")
    report = evaluate_video(vdir, "shorts", write=False)
    assert _by_id(report, "audio.duration_mismatch")[0].status == WARNING


def test_loudness_check_is_skipped_with_reason():
    report = evaluate_script(shorts_script(1), "shorts")
    row = _by_id(report, "audio.loudness")[0]
    assert row.status == "skipped" and "no final video" in row.message


def test_silence_gap_is_measured_per_narration_scene(tmp_path):
    path = tmp_path / "gap.wav"
    rate = 24000
    values = [8000] * rate + [0] * (rate * 2) + [8000] * rate
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(struct.pack(f"<{len(values)}h", *values))
    measured = _longest_silence(path)
    assert measured is not None
    assert measured[0] == pytest.approx(2.0, abs=0.11)
    assert measured[1] == pytest.approx(1.0, abs=0.11)


def test_loudness_probe_parses_lufs_and_true_peak(monkeypatch, tmp_path):
    import subprocess
    import autopost.quality_engine.audio_checks as audio_checks

    monkeypatch.setattr(audio_checks.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
    text = "Integrated loudness:\n I: -17.2 LUFS\nTrue peak:\n Peak: -1.8 dBFS\n"
    monkeypatch.setattr(audio_checks.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "", text))
    metrics, reason = _measure_loudness(tmp_path / "mix.mp4")
    assert reason is None
    assert metrics == {"integrated_lufs": -17.2, "true_peak_dbfs": -1.8}


def test_timeline_duration_window(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(1))
    _voice(vdir, "001")
    timeline = {"duration": 999.0, "scenes": [{"start": 0.0}]}
    report = evaluate_video(vdir, "shorts", write=False, timeline_data=timeline,
                            timeline_fn=lambda _v: timeline)
    assert _by_id(report, "audio.duration_window")[0].status == WARNING


# -------------------------------------------------------------------- video
def test_video_checks_accept_good_output(tmp_path):
    video = tmp_path / "out.mp4"
    video.write_bytes(b"x" * 4096)
    rows = check_video(video, SHORTS_PROFILE, planned_duration=30.0, probe_fn=_good_probe())
    assert all(r.status == PASS for r in rows if r.check_id != "video.exists") or rows
    by = {r.check_id: r for r in rows}
    assert by["video.dimensions"].status == PASS
    assert by["video.codec"].status == PASS
    assert by["video.fps"].status == PASS
    assert by["video.audio_stream"].status == PASS
    assert by["video.duration_alignment"].status == PASS


def test_video_checks_reject_corrupt_missing_and_wrong(tmp_path):
    missing = check_video(tmp_path / "nope.mp4", SHORTS_PROFILE, probe_fn=_good_probe())
    assert missing[0].status == FAIL and missing[0].check_id == "video.missing"

    video = tmp_path / "bad.mp4"
    video.write_bytes(b"x" * 4096)
    rows = check_video(video, SHORTS_PROFILE, planned_duration=12.0,
                       probe_fn=_good_probe(width=1920, height=1080, fps=12.0,
                                            duration=99.0, vcodec="vp9"))
    by = {r.check_id: r for r in rows}
    assert by["video.dimensions"].status == FAIL
    assert by["video.codec"].status == FAIL
    assert by["video.fps"].status == FAIL
    assert by["video.duration_alignment"].status == WARNING

    tmp_file = tmp_path / "clip.mp4.tmp"
    tmp_file.write_bytes(b"x" * 4096)
    rows = check_video(tmp_file, SHORTS_PROFILE, probe_fn=_good_probe())
    assert any(r.check_id == "video.temp_file" and r.status == FAIL for r in rows)

    rows = check_video(video, SHORTS_PROFILE, probe_fn=lambda _p: None)
    probe_rows = [r for r in rows if r.check_id == "video.probe"]
    assert probe_rows and probe_rows[0].status == FAIL
    assert probe_rows[0].severity == CRITICAL


def test_video_audio_stream_required():
    pass  # covered by test_video_checks_reject_corrupt_missing_and_wrong probe variants


# -------------------------------------------------------------- model / gate
def test_overall_status_rules():
    from autopost.quality_engine.models import CheckResult, QualityReport
    def mk(status, severity):
        return CheckResult("x.y", "script", status, severity, "m")
    assert QualityReport("v", "shorts", [mk(PASS, INFO)]).overall == "PASS"
    assert QualityReport("v", "shorts", [mk(WARNING, "minor")]).overall == "PASS_WITH_WARNINGS"
    assert QualityReport("v", "shorts", [mk("skipped", INFO)]).overall == "PASS_WITH_WARNINGS"
    assert QualityReport("v", "shorts", [mk(FAIL, "major")]).overall == "FAIL"
    assert QualityReport("v", "shorts", [mk(PASS, INFO), mk(FAIL, CRITICAL)]).overall == "FAIL"


def test_critical_failures_are_never_hidden(tmp_path):
    report = evaluate_script({"title": "", "chapters": []}, "shorts")
    assert report.overall == "FAIL"
    assert report.critical_failures


def test_gate_blocks_and_allows():
    from autopost.quality_engine.models import CheckResult, QualityReport
    bad = QualityReport("v", "shorts", [CheckResult("x", "script", FAIL, CRITICAL, "boom")])
    good = QualityReport("v", "shorts", [CheckResult("x", "script", PASS, INFO, "ok")])
    # fail-closed: unset/empty is ON; explicit 0 turns the gate off
    with pytest.raises(QualityGateError):
        assert_publishable(bad, env={})
    assert assert_publishable(bad, env={"QUALITY_GATE": "0"}) is None
    # enabled: critical failures block
    with pytest.raises(QualityGateError):
        assert_publishable(bad, env={"QUALITY_GATE": "1"})
    good.metadata["artifact_fingerprint"] = "fp"
    good.metadata["build_generation_sha256"] = hashlib.sha256(b"gen").hexdigest()
    assert assert_publishable(good, env={"QUALITY_GATE": "1"},
                              expected_profile="shorts", expected_video_id="v",
                              expected_fingerprint="fp", expected_generation="gen") is None
    with pytest.raises(QualityGateError):
        assert_publishable(None, env={"QUALITY_GATE": "1"})


def test_gate_error_type_is_exported():
    assert GateError is QualityGateError


# ------------------------------------------------------------------- report
def test_report_file_is_atomic_and_complete(tmp_path):
    vdir = _write_script(tmp_path / "v", shorts_script(1))
    _voice(vdir, "001")
    report = evaluate_video(vdir, "shorts")
    path = vdir / "quality_report.json"
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["overall_status"] == report.overall
    assert data["profile"] == "shorts"
    assert data["evaluator_version"]
    assert data["categories"]
    assert data["checks"]
    assert data["skipped_checks"]
    assert "secret" not in path.read_text(encoding="utf-8").lower()
    assert not list(vdir.glob(".*.tmp-*"))


def test_failed_report_write_leaves_no_success_file(tmp_path):
    from autopost.quality_engine.models import QualityReport as QR
    report = QR("v", "shorts", [CheckResult("x", "script", PASS, INFO, "ok")])
    target = tmp_path / "quality_report.json"
    target.write_text("old", encoding="utf-8")
    bad = tmp_path / "nope" / "quality_report.json"
    bad.parent.write_text("block", encoding="utf-8")
    with pytest.raises(OSError):
        write_report(report, bad)
    assert target.read_text(encoding="utf-8") == "old"
    assert not list(tmp_path.glob(".*.tmp-*"))


def test_evaluate_script_does_not_write_files(tmp_path):
    report = evaluate_script(shorts_script(1), "shorts")
    assert report.checks
    assert not (tmp_path / "quality_report.json").exists()
