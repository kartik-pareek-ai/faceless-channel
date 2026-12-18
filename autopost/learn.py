"""Khud seekhne wala loop — faceless romantic school story quality time ke saath badhegi.

Koi naya paid service nahi, sab isi PC par:

  1. RESEARCH — Shorts/Reels best practices (hook first 2 sec, ek line = ek scene,
     characters + quote visible, scene line se match, story continuity).
  2. TRIAL — inkreel style par test scripts banao, scene rules par score karo.
  3. LESSONS — winner aur lessons learnings.json me save; agle scripts me inject.

  python -m autopost.main learn      ek trial abhi chalao
  python -m autopost.scheduler learn weekly trial
"""
from __future__ import annotations

import json
import time

from . import config
from .shorts import director as shorts_director

ROOT = config.ROOT
LEARNINGS_FILE = ROOT / "learnings.json"
TRIALS_FILE = ROOT / "style_trials.json"

WRITTEN_SCENES = {"note", "textbook", "book", "black"}

ALLOWED_SCENES = {
    "locker", "note", "class", "textbook", "library", "book", "door", "room",
    "laugh", "street",
}


class LearnError(RuntimeError):
    """A trial run produced nothing usable, so nothing may be written."""


BEST_PRACTICES = [
    "Hook in first 2 seconds: big on-screen title + spoken question or surprise.",
    "One idea per scene. Screen text short, narration one sentence.",
    "Keep total 20-45 seconds for Shorts/Reels.",
    "Every written surface (note, textbook, book) must show the EXACT quote, fully visible, never clipped.",
    "Characters must be fully inside the frame; classroom shows full body behind desk; meeting scene shows both facing each other.",
    "Scene id must match the narration (locker=locker, library=library, street=street).",
    "Use a MIX of scene ids across one video; never reuse the same id for every line.",
    "4 to 5 scenes per part; simple English, spoken naturally.",
    "No mystery/mansion/race plot; simple romantic school story only.",
    "Numbers as words in narration; short speakable sentences.",
]


def _score_scenes(scenes: list[dict]) -> dict:
    """Ek faceless script ko rules par score karo (0-100)."""
    if not scenes:
        return {"score": 0, "reasons": ["empty script"]}
    scene_ids = [s.get("scene") for s in scenes if isinstance(s, dict)]
    reasons = []
    score = 30
    if 4 <= len(scenes) <= 5:
        score += 15; reasons.append("4-5 scenes (+15)")
    else:
        reasons.append(f"scene count {len(scenes)} (want 4-5)")
    if scene_ids and all(s in ALLOWED_SCENES for s in scene_ids):
        score += 20; reasons.append("all scene ids allowed (+20)")
    else:
        bad = [s for s in scene_ids if s not in ALLOWED_SCENES]
        reasons.append(f"disallowed scenes {bad}")
    if len(set(scene_ids)) == len(scene_ids) and scene_ids:
        score += 10; reasons.append("no duplicate scene ids (+10)")
    else:
        reasons.append("duplicate scene ids")
    written = [s for s in scenes if isinstance(s, dict) and s.get("scene") in WRITTEN_SCENES]
    quoted = [s for s in written if s.get("quote")]
    if written:
        if len(quoted) == len(written):
            score += 15; reasons.append("all written scenes have quote (+15)")
        else:
            score += 5; reasons.append(f"quotes {len(quoted)}/{len(written)}")
    if "class" in scene_ids:
        score += 5; reasons.append("classroom scene (+5)")
    if any(s in scene_ids for s in ("street", "laugh", "room", "library")):
        score += 5; reasons.append("meeting/romance scene (+5)")
    if all(isinstance(s, dict) and str(s.get("say") or "").strip() for s in scenes):
        score += 10; reasons.append("all scenes have narration (+10)")
    return {
        "score": min(score, 100),
        "scene_count": len(scenes),
        "unique_scenes": len(set(scene_ids)),
        "written_scenes": len(written),
        "quoted_scenes": len(quoted),
        "has_class": "class" in scene_ids,
        "reasons": reasons,
    }


def run_trial_once(topic: str = "A folded note hidden in her textbook") -> dict:
    """Ek trial: script banao (render nahi), score karo, lessons likho."""
    results = {}
    try:
        script = shorts_director.build_script(topic)
        scenes = (script.get("chapters") or [{}])[0].get("scenes") or script.get("scenes") or []
        sc = _score_scenes(scenes)
        results["inkreel"] = {**sc, "title": script.get("title", ""), "scenes": len(scenes)}
        print(f"[learn] inkreel: score {sc['score']}/100 scenes={sc['scene_count']} quoted={sc['quoted_scenes']}")
    except Exception as exc:  # noqa: BLE001
        results["inkreel"] = {"score": 0, "error": str(exc)}
        print(f"[learn] inkreel trial failed: {exc}")

    failed = [k for k, v in results.items() if v.get("error")]
    if failed and len(failed) == len(results):
        detail = "; ".join(f"{k}: {results[k]['error']}" for k in failed)
        raise LearnError(f"all trials failed: {detail}")

    winner = max(results, key=lambda k: results[k].get("score", 0))
    lessons = {
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "best_practices": BEST_PRACTICES,
        "last_trial": {"topic": topic, "results": results, "winner": winner},
        "rules_for_next_script": [
            "Use 4-5 scenes per part with a MIX of scene ids.",
            "Every written surface (note, textbook, book) must include a short 'quote' field with exact words.",
            "Keep characters fully inside frame; classroom full body; meeting scenes face-to-face.",
            "Scene id must match narration; no duplicate scene ids in one part.",
            "Simple English, spoken naturally, no emotion tags.",
        ],
    }
    try:
        LEARNINGS_FILE.write_text(json.dumps(lessons, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise LearnError(f"learnings.json write failed: {exc}") from exc
    try:
        hist = []
        if TRIALS_FILE.exists():
            try:
                hist = json.loads(TRIALS_FILE.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                hist = []
        if not isinstance(hist, list):
            hist = []
        hist.append({"topic": topic, "results": results, "winner": winner,
                    "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        TRIALS_FILE.write_text(json.dumps(hist[-30:], indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise LearnError(f"trials.json write failed: {exc}") from exc
    print(f"[learn] winner={winner} -> learnings.json updated")
    return lessons


def lessons_for_prompt() -> str:
    """shorts_director prompt ke liye chhota lessons text."""
    if not LEARNINGS_FILE.exists():
        return ""
    try:
        data = json.loads(LEARNINGS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return ""
    rules = data.get("rules_for_next_script") or []
    if not rules:
        return ""
    return "Lessons from past trials (apply these):\n" + "\n".join(f"- {r}" for r in rules[:6])
