"""Long-video stage timings, and timing must never hide a real error."""
from __future__ import annotations

import json

import pytest
from conftest import make_ready_long

from autopost import long_video, research, telemetry, youtube
from autopost.longform import director
from autopost.youtube import YouTubeError

SCRIPT = {"title": "Paper Story", "hook": "hook", "tags": [],
          "chapters": [{"title": "One", "scenes": []}]}


class _BrokenTimings:
    """A telemetry object that always fails."""

    stages: dict = {}

    def record(self, *args, **kwargs):
        raise RuntimeError("timing broke")

    def stage(self, stage, retries=0):
        raise RuntimeError("timing broke")

    def as_dict(self):
        raise RuntimeError("timing broke")


def fake_build_deps(monkeypatch, fail=None, tmp=None):
    from autopost.research_engine import models as re_models
    monkeypatch.setattr(research, "pick_long_topic", lambda: "A topic")
    # Phase 4: build_weekly_long now gathers a research brief before scripting.
    def _brief(topic, fmt):
        return re_models.ResearchBrief(topic=topic, fmt=fmt or "long", status="ok")
    monkeypatch.setattr("autopost.research_engine.gather_research", _brief)
    monkeypatch.setattr(long_video, "build_long_script",
                        lambda topic, notes="", **kw: dict(SCRIPT))
    monkeypatch.setattr(long_video, "_direct_long_visuals", lambda s, t: s)
    monkeypatch.setattr(long_video, "_ensure_long_draw_scenes", lambda s, t: s)

    def voice(vdir):
        if fail == "voice":
            raise RuntimeError("edge-tts down")

    def render(vdir, out_name=None, max_scenes=None):
        if fail == "render":
            raise RuntimeError("ffmpeg died")
        out = vdir / (out_name or "out.mp4")
        out.write_bytes(b"\x00" * 16)
        return out

    monkeypatch.setattr(long_video, "voice_long", voice)
    monkeypatch.setattr(long_video, "build_mp4", render)


def test_build_records_every_stage(long_env, monkeypatch):
    fake_build_deps(monkeypatch)
    meta = long_video.build_weekly_long()
    timings = meta["timings"]
    for stage in telemetry.LONG_STAGES:
        if stage == "long_upload":
            continue
        assert stage in timings, stage
        assert timings[stage]["status"] == "ok", stage
    saved = json.loads(
        (long_env / "ready" / "long" / meta["slug"] / "meta.json").read_text(encoding="utf-8"))
    assert saved["timings"]["long_render"]["status"] == "ok"


def test_research_failure_is_recorded_but_not_fatal(long_env, monkeypatch):
    fake_build_deps(monkeypatch)

    def no_net(topic, fmt):
        raise RuntimeError("no network")

    monkeypatch.setattr("autopost.research_engine.gather_research", no_net)
    meta = long_video.build_weekly_long()
    assert meta["timings"]["long_research"]["status"] == "failed"
    assert "no network" in meta["timings"]["long_research"]["error"]
    assert meta["timings"]["long_render"]["status"] == "ok"


@pytest.mark.parametrize("fail,stage", [("voice", "long_voice_generation"),
                                        ("render", "long_render")])
def test_failed_stage_is_identifiable(long_env, monkeypatch, fail, stage):
    fake_build_deps(monkeypatch, fail=fail)
    with pytest.raises(RuntimeError):
        long_video.build_weekly_long()
    path = long_env / "videos" / "long-build-timings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data[stage]["status"] == "failed"
    assert data[stage]["error"]


def test_upload_timing_lands_in_state(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-u")
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: "VID1")
    long_video._upload_long_meta(meta, long_env / "long_state.json")
    state = json.loads((long_env / "long_state.json").read_text(encoding="utf-8"))
    assert state["last"]["timings"]["long_upload"]["status"] == "ok"
    assert state["last"]["timings"]["long_upload"]["seconds"] >= 0


def test_telemetry_failure_does_not_hide_upload_failure(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-v")
    state_file = long_env / "long_state.json"

    def boom(*args, **kwargs):
        raise YouTubeError("quota")

    monkeypatch.setattr(youtube, "upload", boom)
    with pytest.raises(YouTubeError):
        long_video._upload_long_meta(meta, state_file, timings=_BrokenTimings())
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["uploads"]["long-v"]["status"] == "unknown"


def test_telemetry_failure_keeps_a_successful_upload(long_env, monkeypatch):
    meta = make_ready_long(long_env, "long-w")
    state_file = long_env / "long_state.json"
    monkeypatch.setattr(youtube, "upload", lambda *a, **k: "VID5")
    result = long_video._upload_long_meta(meta, state_file, timings=_BrokenTimings())
    assert result["youtube_id"] == "VID5"
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["uploads"]["long-w"]["status"] == "uploaded"


def test_stage_failure_is_structured_and_redacts_secrets(capsys):
    timings = telemetry.PipelineTimings()
    with pytest.raises(RuntimeError, match="API_KEY"):
        with timings.stage("long_render"):
            raise RuntimeError("API_KEY=private-value")

    record = json.loads(capsys.readouterr().out)
    assert record["event"] == "pipeline_stage_failed"
    assert record["stage"] == "long_render"
    assert record["status"] == "failed"
    assert record["reason"] == "stage_error"
    assert "private-value" not in json.dumps(record)
    assert "[redacted]" in record["message"]


@pytest.mark.parametrize(("exc", "reason", "classification"), [
    (RuntimeError("429 rate limit"), "provider_rate_limit", "rate_limited"),
    (TimeoutError("request timed out"), "provider_unavailable", "transient"),
])
def test_retry_diagnostics_classify_provider_failures(exc, reason, classification):
    assert director._retry_classification(exc) == (classification, reason)
    assert director._retry_classification(reason="too_few_scenes") == (
        "invalid_response", "too_few_scenes")
