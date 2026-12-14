"""Khud seekhne wala loop — video quality time ke saath khud badhegi.

Ye sikha hai user ki maang par: "apni video quality ko or improve
karta rhe timely" aur "khud se sikhta rahe aur khud se develop karta rahe".

Kaam ye karta hai (koi naya paid service nahi, sab isi PC par):

  1. RESEARCH — YouTube Shorts ke liye jaane-pehchane best practices
     (hook pehle 2 second me, ek point ek scene, size, caption meri
     knowledge se likhi hui list — net band ho to bhi kaam karega).
  2. TRIAL — dono styles (atlas + cartoon) ka same topic par chhota
     test: script banao, scenes check karo (photo hai ya nahi, route
     hai ya nahi, follow wala last scene hai ya nahi). Koi fixed rule
     nahi chalata — score file me save hota hai.
  3. LESSONS — jo jeeta, jo haara, aur kya badalna hai, ye
     `learnings.json` me save hota hai. Agli script banate time
     dm_pipeline.build_script in lessons ko prompt me jodta hai —
     isliye agla video purane se behtar hota hai.

Honest baat: ye YouTube analytics nahi padhta (wo channel ka data hai,
abhi upload hi nahi hua). Jab pehli videos upload ho jayengi aur views
aayenge, tab asli seekh analytics se aayegi. Tab tak ye rules + trial
par seekhta hai.

  python -m autopost.main learn      ek trial abhi chalao, lessons file banao
  python -m autopost.scheduler learn weekly trial (PC on ho to)
"""
from __future__ import annotations

import json
import time

from . import config

ROOT = config.ROOT
LEARNINGS_FILE = ROOT / "learnings.json"
TRIALS_FILE = ROOT / "style_trials.json"


class LearnError(RuntimeError):
    """A trial run produced nothing usable, so nothing may be written."""

# --- Research: jaane-pehchane Shorts/Reels rules (ChatGPT knowledge se) ---
BEST_PRACTICES = [
    "Hook in first 2 seconds: big title on screen + spoken question or surprise.",
    "One idea per scene. Screen text short (5-7 words), narration one sentence.",
    "Keep total 35-55 seconds for Shorts/Reels. Last scene = follow CTA.",
    "Real photos beat cartoons for trust; map+route beats plain text for geography/history.",
    "Posts every day at 7:00 IST; 1 per day max (no spam ban).",
    "Captions on (burnt-in SRT is fine) — many watch muted.",
    "Title under 60 chars, #Shorts at end. 3-5 hashtags max, no stuffed tags.",
    "No copyrighted photos/music: Wikimedia/Openverse + own Dhvani voice = safe.",
    "Vary scene type every 1-2 scenes (pin -> route -> stat) to hold attention.",
    "Numbers spoken as words (nineteen ninety-five) so voice reads them right.",
]


def _score_scenes(scenes: list[dict]) -> dict:
    """Ek script ko rules par score karo (0-100)."""
    if not scenes:
        return {"score": 0, "photo_scenes": 0, "map_scenes": 0, "reasons": ["empty script"]}
    photo = sum(1 for s in scenes if (s.get("show") or {}).get("image"))
    maps = sum(1 for s in scenes if (s.get("show") or {}).get("t") in ("map", "journey", "route", "pin", "globe"))
    stats = sum(1 for s in scenes if (s.get("show") or {}).get("t") in ("stat", "year", "timeline"))
    has_follow = "follow" in (scenes[-1].get("say") or "").lower()
    score = 40
    reasons = []
    if photo >= 2:
        score += 25; reasons.append("photo scenes >=2 (+25)")
    elif photo == 1:
        score += 10; reasons.append("photo scenes =1 (+10)")
    else:
        reasons.append("no photo scene (0) — photos trust badhati hain")
    if maps >= 2:
        score += 20; reasons.append("map/route scenes >=2 (+20)")
    elif maps == 1:
        score += 8; reasons.append("map scenes =1 (+8)")
    if stats >= 1:
        score += 7; reasons.append("stat/year/timeline hai (+7)")
    if has_follow:
        score += 8; reasons.append("last scene follow CTA (+8)")
    return {"score": min(score, 100), "photo_scenes": photo, "map_scenes": maps,
            "stat_scenes": stats, "has_follow": has_follow, "reasons": reasons}


def run_trial_once(topic: str = "How the internet reached India: the full story") -> dict:
    """Dono styles par ek trial: script banao (render nahi), score karo, lessons likho."""
    from . import dm_pipeline

    results = {}
    for style in ("atlas9x16", "cartoon9x16"):
        try:
            script = dm_pipeline.build_script(topic, style=style)
            scenes = script["chapters"][0]["scenes"]
            # Cartoon style me photo field nahi hota — score waisa hi aayega (honest).
            sc = _score_scenes(scenes)
            results[style] = {**sc, "title": script.get("title", ""), "scenes": len(scenes)}
            print(f"[learn] {style}: score {sc['score']}/100 photos={sc['photo_scenes']} maps={sc['map_scenes']}")
        except Exception as exc:  # noqa: BLE001
            results[style] = {"score": 0, "error": str(exc)}
            print(f"[learn] {style} trial failed: {exc}")

    failed = [style for style, res in results.items() if res.get("error")]
    if len(failed) == len(results):
        # Dono style fail: winner "0/100" likhna jhoot hai. Caller (scheduler)
        # ise failure samjhe aur last_learn_day aage na badhaye.
        detail = "; ".join(f"{s}: {results[s]['error']}" for s in failed)
        raise LearnError(f"all style trials failed: {detail}")

    winner = max(results, key=lambda s: results[s].get("score", 0))
    lessons = {
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "best_practices": BEST_PRACTICES,
        "last_trial": {"topic": topic, "results": results, "winner": winner},
        "rules_for_next_script": [
            f"Winning style so far: {winner}. Default stays atlas9x16 unless trial says otherwise.",
            "Har video me kam se kam 2 real photo scenes (Wikimedia se) — cartoon se zyada trust.",
            "Har video me kam se kam 2 map/route/pin scenes.",
            "Pehla scene title/hook, aakhri scene FOLLOW FOR MORE.",
            "Numbers bolne me words me (nineteen ninety five), screen par digits.",
        ],
    }
    try:
        LEARNINGS_FILE.write_text(json.dumps(lessons, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise LearnError(f"learnings.json write failed: {exc}") from exc
    # Trial history bhi rakho (chhoti file, har trial par ek line)
    hist = []
    if TRIALS_FILE.exists():
        try:
            hist = json.loads(TRIALS_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            hist = []
    hist.append({"at": lessons["updated_at"], "topic": topic, "winner": winner,
                 "scores": {k: v.get("score", 0) for k, v in results.items()}})
    try:
        TRIALS_FILE.write_text(json.dumps(hist[-30:], indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise LearnError(f"style_trials.json write failed: {exc}") from exc
    print(f"[learn] winner={winner} -> learnings.json updated")
    return lessons


def lessons_for_prompt() -> str:
    """dm_pipeline prompt ke liye chhota lessons text. File na ho to khaali."""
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
