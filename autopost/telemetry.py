"""Stage-level timing for one video build and its upload.

Every stage name is fixed, so the numbers stay comparable between runs:

  topic_selection, research, script_generation, visual_planning,
  voice_generation, video_render, packaging, upload_preparation,
  upload_youtube, upload_instagram

The long-video pipeline uses the same class with its own fixed names
(``LONG_STAGES``), so one module owns all timing code:

  long_topic_selection, long_research, long_script_generation,
  long_visual_director, long_voice_generation, long_render,
  long_ready_copy, long_upload

``video_render`` covers the whole paper renderer call (frames, encoding and
burned-in captions) because the renderer is a single function in this phase.

The numbers go into the per-video ``meta.json`` under ``timings``. They are
also printed one line per stage, so an Actions log shows where time went.

Rules:
- No secrets, no request headers, no prompts. Only stage name, status,
  seconds, retry count and a short error text.
- Timing never stops a video: an error inside this module is printed and
  ignored.
"""
from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager

# Fixed order. New stages must be added here, not invented at a call site.
STAGES = (
    "topic_selection",
    "research",
    "script_generation",
    "visual_planning",
    "voice_generation",
    "video_render",
    "packaging",
    "upload_preparation",
    "upload_youtube",
    "upload_instagram",
)

# Long-video stages. Same fixed-name rule as STAGES.
LONG_STAGES = (
    "long_topic_selection",
    "long_research",
    "long_script_generation",
    "long_visual_director",
    "long_voice_generation",
    "long_render",
    "long_ready_copy",
    "long_upload",
)


def _safe_error_text(exc: BaseException) -> str:
    text = str(exc)
    text = re.sub(
        r"(?i)(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|authorization)"
        r"([\"'\s:=]+)[^\s,;]+",
        r"\1\2[redacted]", text)
    text = re.sub(r"(?i)([?&](?:key|token|secret)=)[^&\s]+",
                  r"\1[redacted]", text)
    return text[:240]


class PipelineTimings:
    """Collect stage durations for one video."""

    def __init__(self) -> None:
        self.stages: dict[str, dict] = {}
        self._started = time.perf_counter()

    def record(self, stage: str, status: str, seconds: float,
               retries: int = 0, error: object | None = None) -> None:
        """Add one attempt of ``stage``. Repeated calls add up."""
        try:
            entry = self.stages.get(stage) or {
                "status": status,
                "seconds": 0.0,
                "attempts": 0,
                "retries": 0,
            }
            entry["status"] = status
            entry["seconds"] = round(float(entry["seconds"]) + max(0.0, float(seconds)), 3)
            entry["attempts"] = int(entry["attempts"]) + 1
            entry["retries"] = max(int(entry["retries"]), int(retries))
            if error is not None:
                entry["error"] = f"{type(error).__name__}: {_safe_error_text(error)}"
            else:
                entry.pop("error", None)
            self.stages[stage] = entry
        except Exception as exc:  # noqa: BLE001 - timing must never stop a video
            print(f"[timing] could not record {stage}: {exc}")

    @contextmanager
    def stage(self, stage: str, retries: int = 0):
        """Time a block. Records ``ok`` or ``failed`` and re-raises errors."""
        started = time.perf_counter()
        try:
            yield
        except BaseException as exc:
            self.record(stage, "failed", time.perf_counter() - started, retries, error=exc)
            print(json.dumps({
                "event": "pipeline_stage_failed",
                "stage": stage,
                "status": "failed",
                "error_type": type(exc).__name__,
                "reason": getattr(exc, "reason", "stage_error"),
                "message": _safe_error_text(exc),
                "retries": retries,
            }, ensure_ascii=True), flush=True)
            raise
        else:
            seconds = time.perf_counter() - started
            self.record(stage, "ok", seconds, retries)
            print(f"[timing] {stage}: {seconds:.1f}s")

    def as_dict(self) -> dict:
        """JSON-safe copy, with a total for the whole run."""
        try:
            out = {k: dict(v) for k, v in self.stages.items()}
            out["total"] = {
                "status": "ok" if all(v.get("status") == "ok" for v in self.stages.values()) else "partial",
                "seconds": round(time.perf_counter() - self._started, 3),
            }
            return out
        except Exception as exc:  # noqa: BLE001
            print(f"[timing] could not build timing dict: {exc}")
            return {}
