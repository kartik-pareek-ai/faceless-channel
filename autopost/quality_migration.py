"""Safe handling for legacy ready videos without the quality identity manifest.

Old ready folders are never deleted. They are listed, can be marked with a
QUARANTINE.json notice, and can be re-evaluated explicitly. The publish gate
still blocks them until a fresh report and identity manifest exist.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import quality_engine as qe
from . import state_io

REQUIRED_FIELDS = ("video_id", "generation_id", "pipeline_type", "target_date",
                   "scheduled_job_id", "destinations")
REQUIRED_FILES = ("quality_report.json", "quality_identity.json", ".quality_generation")


def _folders(root: Path) -> list[tuple[Path, str]]:
    root = Path(root)
    out: list[tuple[Path, str]] = []
    ready = root / "ready"
    if (ready / "long").is_dir():
        for d in sorted((ready / "long").iterdir()):
            if d.is_dir():
                out.append((d, "longform"))
    if ready.is_dir():
        for d in sorted(ready.iterdir()):
            if d.is_dir() and d.name != "long":
                out.append((d, "shorts"))
    return out


def scan_legacy(root: Path) -> list[dict]:
    """Return ready folders with missing identity fields or manifest files."""
    issues: list[dict] = []
    for folder, pipeline in _folders(root):
        if not (folder / "meta.json").is_file():
            continue
        meta = state_io.read_json(folder / "meta.json", {}) or {}
        missing = []
        for name in REQUIRED_FIELDS:
            if not meta.get(name):
                missing.append(f"meta.{name}")
        for name in REQUIRED_FILES:
            if not (folder / name).is_file():
                missing.append(name)
        if missing:
            issues.append({
                "path": str(folder),
                "slug": meta.get("slug") or folder.name,
                "pipeline_type": pipeline,
                "missing": missing,
            })
    return issues


def quarantine(root: Path, *, apply: bool = False) -> list[dict]:
    """Write QUARANTINE.json markers for legacy folders; never delete files."""
    found = scan_legacy(root)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for item in found:
        folder = Path(item["path"])
        marker = folder / "QUARANTINE.json"
        item["marker"] = str(marker)
        if apply and not marker.exists():
            state_io.atomic_write_json(marker, {
                "reason": "legacy ready item without quality identity/manifest",
                "missing": item["missing"],
                "detected_at": now,
                "required_action": (
                    "Revalidate with python -m autopost.quality_migration "
                    f"--revalidate \"{folder}\" or rebuild the video; do not publish as-is."
                ),
            })
    return found


def revalidate(root: Path, folder) -> dict:
    """Re-evaluate one folder and write a fresh report/identity when possible."""
    folder = Path(folder)
    meta = state_io.read_json(folder / "meta.json", {}) or {}
    pipeline = meta.get("pipeline_type") or ("longform" if folder.parent.name == "long" else "shorts")
    fmt = "longform" if pipeline == "longform" else "shorts"
    videos = sorted(folder.glob("*.mp4"))
    if not (folder / "script.json").is_file() or len(videos) != 1:
        return {"ok": False, "folder": str(folder),
                "error": "need script.json and exactly one mp4 to revalidate; rebuild manually"}
    qe.begin_quality_build(folder)
    report = qe.evaluate_video(folder, fmt=fmt, video=videos[0])
    return {"ok": report.overall != "FAIL", "folder": str(folder),
            "overall": report.overall,
            "failed": [c.check_id for c in report.checks if c.status == "fail"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Legacy quality identity migration")
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--quarantine", action="store_true")
    parser.add_argument("--revalidate", default="")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if args.revalidate:
        res = revalidate(root, args.revalidate)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    found = quarantine(root, apply=args.quarantine)
    print(json.dumps({"mode": "quarantine" if args.quarantine else "check",
                      "count": len(found), "items": found}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
