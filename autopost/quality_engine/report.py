"""Atomic quality report writing. One JSON file, no secrets, no media."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .models import VERSION


def write_report(report, path) -> Path:
    """Write the report atomically (temp file in the same folder + replace).

    On any failure the temp file is removed and the exception propagates,
    so a failed evaluation is never left looking like a successful one.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return path


def report_path_for(vdir, name: str = "quality_report.json") -> Path:
    return Path(vdir) / name


__all__ = ["VERSION", "report_path_for", "write_report"]
