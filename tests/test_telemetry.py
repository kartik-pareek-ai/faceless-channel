"""Stage timings must be recorded and must never stop the pipeline."""
from __future__ import annotations

import pytest

from autopost import telemetry


def test_stage_records_ok_and_total():
    timings = telemetry.PipelineTimings()
    with timings.stage("research"):
        pass
    data = timings.as_dict()
    assert data["research"]["status"] == "ok"
    assert data["research"]["attempts"] == 1
    assert data["total"]["seconds"] >= 0


def test_stage_records_failure_and_reraises():
    timings = telemetry.PipelineTimings()
    with pytest.raises(ValueError):
        with timings.stage("voice_generation"):
            raise ValueError("edge-tts down")
    data = timings.as_dict()
    assert data["voice_generation"]["status"] == "failed"
    assert "edge-tts down" in data["voice_generation"]["error"]


def test_repeated_stage_adds_attempts():
    timings = telemetry.PipelineTimings()
    timings.record("upload_youtube", "failed", 0.2, retries=1, error="boom")
    timings.record("upload_youtube", "ok", 0.3, retries=2)
    entry = timings.as_dict()["upload_youtube"]
    assert entry["attempts"] == 2
    assert entry["status"] == "ok"
    assert entry["retries"] == 2
    assert "error" not in entry


def test_stage_names_are_fixed():
    assert "video_render" in telemetry.STAGES
    assert "upload_instagram" in telemetry.STAGES
