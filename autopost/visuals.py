"""Free stock footage from Pexels. Falls back to generated gradients."""
from __future__ import annotations

from pathlib import Path

import requests

from . import config

PEXELS_SEARCH = "https://api.pexels.com/videos/search"


def _pick_file(video: dict) -> str | None:
    best = None
    best_score = -1
    for item in video.get("video_files", []):
        width = item.get("width") or 0
        height = item.get("height") or 0
        if not item.get("link") or width < 720:
            continue
        score = 0 if height > width else -1_000_000
        score += min(width, 1440)
        if item.get("file_type") == "video/mp4":
            score += 100
        if score > best_score:
            best, best_score = item["link"], score
    return best


def download_clips(queries: list[str], out_dir: Path, per_query: int = 1) -> list[Path]:
    key = config.get("PEXELS_API_KEY")
    out_dir.mkdir(parents=True, exist_ok=True)
    clips: list[Path] = []
    if not key:
        print("[visuals] no PEXELS_API_KEY, skipping stock footage")
        return clips

    index = 0
    for query in queries:
        try:
            resp = requests.get(
                PEXELS_SEARCH,
                params={"query": query, "orientation": "portrait", "per_page": 6},
                headers={"Authorization": key},
                timeout=60,
            )
            resp.raise_for_status()
            videos = resp.json().get("videos", [])
        except Exception as exc:  # noqa: BLE001
            print(f"[visuals] search failed for {query!r}: {exc}")
            continue

        taken = 0
        for video in videos:
            if taken >= per_query:
                break
            link = _pick_file(video)
            if not link:
                continue
            target = out_dir / f"clip_{index:02d}.mp4"
            try:
                with requests.get(link, stream=True, timeout=180) as raw:
                    raw.raise_for_status()
                    with open(target, "wb") as handle:
                        for block in raw.iter_content(chunk_size=1 << 16):
                            handle.write(block)
            except Exception as exc:  # noqa: BLE001
                print(f"[visuals] download failed: {exc}")
                token = target.with_suffix(".part")
                token.unlink(missing_ok=True)
                continue
            clips.append(target)
            index += 1
            taken += 1

    print(f"[visuals] got {len(clips)} clips")
    return clips
