"""Keep the safest long-video state when git and the Actions cache disagree.

``long_state.json`` is committed by the daily run, but the runner also keeps a
copy in the Actions cache. A cache restore can therefore put an older file over
a newer committed one. This module merges the two without ever losing progress:

- an ``uploaded`` record beats ``pending`` and ``unknown`` for the same slug,
- ``unknown`` beats ``pending``: YouTube may already have the video, so a
  downgrade to ``pending`` could allow a duplicate upload,
- a known ``youtube_id`` and ``day`` are never lost,
- every uploaded day is kept (union),
- ``last`` stays on the newest day,
- a file that is missing or not valid JSON is ignored, not treated as empty
  state.

Run it after the cache restore step:

    python -m autopost.long_state_guard .long_state.checkout.json long_state.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Higher wins. "unknown" outranks "pending": an unknown upload may already be on
# YouTube, so keeping "pending" could send the same video twice.
STATUS_RANK = {"pending": 1, "unknown": 2, "uploaded": 3}
# A status we do not know is as uncertain as "unknown".
UNCERTAIN_RANK = STATUS_RANK["unknown"]


def _rank(record: dict) -> int:
    status = str(record.get("status") or "").strip().lower()
    if not status:
        return 0
    return STATUS_RANK.get(status, UNCERTAIN_RANK)


def _keep_ids(merged: dict, other: dict) -> dict:
    """Never drop a known video id or day from the losing record."""
    for key in ("youtube_id", "day"):
        if merged.get(key) in (None, "") and other.get(key) not in (None, ""):
            merged[key] = other[key]
    return merged


def load_state(path) -> dict | None:
    """Read one JSON object, or None when the file is missing or broken."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _days(state: dict) -> list[str]:
    raw = state.get("uploaded_days")
    if not isinstance(raw, list):
        return []
    return [str(d)[:10] for d in raw if isinstance(d, str) and d]


def _records(state: dict) -> dict:
    raw = state.get("uploads")
    return raw if isinstance(raw, dict) else {}


def merge_states(committed: dict, cached: dict) -> dict:
    """Merge two states. ``committed`` wins a tie because git is the record
    of the last run that finished and saved its state."""
    if not isinstance(committed, dict):
        return cached if isinstance(cached, dict) else {}
    if not isinstance(cached, dict):
        return committed

    out = dict(committed)
    out["uploaded_days"] = sorted(set(_days(committed)) | set(_days(cached)))

    a, b = _records(committed), _records(cached)
    uploads: dict = {}
    for slug in list(a) + [s for s in b if s not in a]:
        left, right = a.get(slug), b.get(slug)
        if not isinstance(left, dict):
            uploads[slug] = right
            continue
        if not isinstance(right, dict):
            uploads[slug] = left
            continue
        left_rank, right_rank = _rank(left), _rank(right)
        merged = dict(left)
        if right_rank > left_rank:
            # The better status wins, but its empty fields do not erase known ones.
            merged.update({k: v for k, v in right.items() if v not in (None, "")})
            merged = _keep_ids(merged, left)
        elif right_rank == left_rank:
            # Same status: fill gaps from the cache copy, never overwrite.
            merged.update({k: v for k, v in right.items()
                           if merged.get(k) in (None, "") and v not in (None, "")})
        merged = _keep_ids(_keep_ids(merged, left), right)
        uploads[slug] = merged
    out["uploads"] = uploads

    last = committed.get("last")
    cached_last = cached.get("last")
    if isinstance(cached_last, dict) and (
            not isinstance(last, dict)
            or str(cached_last.get("day") or "") > str(last.get("day") or "")):
        out["last"] = cached_last
    return out


def keep_newest(committed_path, current_path) -> str:
    """Merge the saved copy into the live file. Return a short status."""
    committed = load_state(committed_path)
    current = load_state(current_path)
    if committed is None and current is None:
        return "both files missing or broken; nothing to do"
    chosen = merge_states(committed or {}, current or {})
    Path(current_path).write_text(
        json.dumps(chosen, indent=2, ensure_ascii=False), encoding="utf-8")
    return (f"kept {len(chosen.get('uploads') or {})} record(s), "
            f"{len(chosen.get('uploaded_days') or [])} day(s)")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print(__doc__)
        return 2
    print(f"[long-state] {keep_newest(argv[0], argv[1])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
