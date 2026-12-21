"""Shorts production system: topic -> script -> voice -> 1080x1920 render ->
``ready/`` folder, then YouTube Shorts and Instagram Reels.

Direction, scene cleaning, voice and channel notes now live in their own
modules (``autopost.shorts``, ``autopost.scene_schema``, ``autopost.voice``,
``autopost.director_notes``). This module keeps the Shorts build, resume and
publish path, plus the old atlas/cartoon backup styles, which are not part of
the daily Shorts run.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import (config, director_notes, images, learn, llm, render_spec, research,
               scene_fields, scene_schema, schedule_clock, state_io, telemetry, voice)
from .shorts import director as shorts_director
from .shorts import pacing as shorts_pacing

ROOT = config.ROOT

STUDIO = ROOT / "docmachine" / "studio"

VIDEOS = ROOT / "docmachine" / "videos"
# Portable Python: Windows .venv\Scripts\python.exe, Linux/macOS .venv/bin/python,
# varna PATH ka python. Cloud (Linux VPS) par yehi chalega.

_win_py = ROOT / ".venv" / "Scripts" / "python.exe"

_posix_py = ROOT / ".venv" / "bin" / "python"

VENV_PY = _win_py if _win_py.exists() else (_posix_py if _posix_py.exists() else Path(sys.executable))

READY = ROOT / "ready"

MUSIC = {"mystery": "mystery", "epic": "epic", "cosmos": "cosmos", "warm": "warm", "calm": "calm"}

# Ek video ke liye ek platform par max kitni baar fail hone ke baad chhod dena
# (jaise token dead ho gaya ho). Iske pehle har run par dobara try hota hai.

MAX_PLATFORM_ATTEMPTS = 5

SETS = ["snow", "station", "street"]

SKIES = ["snow", "dusk", "day", "warm", "night", "dawn"]

POSES = ["idle", "point", "wow", "think", "hold"]

COATS = ["#1f8a8c", "#c2452d", "#e0a100", "#4a6fd4", "#7a3fa0", "#2e9e5b"]

DM_SYSTEM = "You direct a faceless vertical short video. Answer with ONE JSON object and nothing else."

DM_PROMPT = """Topic: {topic}
Research notes: {notes}
Research rules: use facts only from the research brief in the notes above. Do not invent unsupported dates, numbers, names, places or quotes.

Write a 35-55 second vertical short (YouTube Shorts + Reels) in ATLAS map documentary style.
This is the style the viewer liked most: antique map, places with pins, red routes, big years/numbers.
Topic can be anything that fits: history, geography, science, current affairs explained simply,
neutral politics explained simply, sports story, money story, or tech with a place/time story.
If topic is breaking news, explain the place and the why, do not just read headlines.
Narration language: SHUDDH HINDI in Devanagari script ONLY (for example: भारत का नया सैटेलाइट।). Har "say" poori tarah Devanagari Hindi me likho. English shabd sirf naam ho tabhi (जैसे ISRO, NavIC) — baaki sab Hindi. Numbers shabdon me likho (दो हज़ार छब्बीस), digits sirf year/value field me.

Output EXACTLY this JSON shape:
{{
  "title": "video title, under 60 chars",
  "hook": "one-sentence hook for the description",
  "tags": ["tag1", "tag2", "tag3", "tag4"],
  "scenes": [
    {{"say": "one narration sentence, 8-16 words", "show": {{"t": "title|map|pin|journey|route|stat|timeline|points|year|chapter|globe", ...fields below...}}}}
  ]
}}

Field guide per template "t" (include only the fields listed):
- title:   {{"t":"title","kicker":"A HISTORY IN MAPS","title":"BIG TITLE","sub":"small sub line","view":{{"lon":78,"lat":22,"span":55}}}}
- travelPhoto:{{"t":"travelPhoto","photoQuery":"Mumbai skyline","caption":"Mumbai","view":{{"lon":78,"lat":22,"span":60}},"highlight":[{{"iso":["IND"],"color":"#b8322a","at":"India"}}]}}
- map:     {{"t":"map","view":{{"lon":78,"lat":22,"span":60}},"title":"...","sub":"...","labels":[{{"name":"Mumbai","lon":72.87,"lat":19.07,"at":"Mumbai"}}],"routes":[{{"pts":[[72.87,19.07],[80.27,13.08]],"at":"route word"}}],"highlight":[{{"iso":["IND"],"color":"#b8322a","at":"India"}}]}}
- journey: {{"t":"journey","mode":"caravan","title":"...","places":[{{"name":"Start","lon":72.87,"lat":19.07}}, {{"name":"End","lon":80.27,"lat":13.08}}]}}
- pin:     {{"t":"pin","name":"Mumbai","lon":72.87,"lat":19.07,"note":"short note","facts":[{{"label":"Known for","value":"Gateway of India"}}]}}
- stat:    {{"t":"stat","value":6400,"suffix":" km","label":"one short label","view":{{"lon":78,"lat":22,"span":80}}}}
- timeline:{{"t":"timeline","title":"...","events":[{{"when":"1995","label":"short label"}}]}}
- points:  {{"t":"points","title":"...","items":[{{"text":"short point","at":"word from say"}}]}}
- year:    {{"t":"year","year":1995,"label":"what happened","view":{{"lon":78,"lat":22,"span":50}}}}
- chapter: {{"t":"chapter","n":1,"title":"Chapter name","sub":"short sub"}}
- globe:   {{"t":"globe","lon":78,"lat":22,"name":"India","sub":"short sub","highlight":[{{"iso":["IND"],"color":"#b8322a"}}]}}

Rules:
- 6 to 9 scenes total. First scene is title, last scene is points or chapter with FOLLOW title in say.
- Every "say" is ONE sentence the narrator speaks. Keep numbers as words when spoken (e.g. "nineteen ninety five").
- "at" must be a word that appears in that scene's "say". Use real lon/lat for Indian places you know.
- Use at least 1 travelPhoto, 1 map/journey with a route and 1 pin.
- Sejarah topics me "era":"ancient" top show me daal sakte ho jab purana zamaana ho.

ON-SCREEN TEXT RULES (viewer liked big clear text in the earlier videos):
- Jab bhi narration me koi saal aata hai (for example "nineteen ninety seven"), us scene ka show
  "year" ya "timeline" hona chahiye, taaki screen par bada saal dikhe. "say" me saal shabdon me
  likho (nineteen ninety seven), screen ke "year" field me asli digits (1997) do.
- History ya timeline wale topic me kam se kam 1 "year" scene aur 1 "timeline" scene rakho
  (2 se 4 events, chhote labels).
- "year" scene me "label" 2-5 shabd ka rakho, jaise "First email in India".
- Koi bhi text 5-7 shabd se lamba na rakho. Chhota text bada dikhta hai.
- No emojis, no quotes inside values."""

def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "video"
    return f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}"

ATLAS_TEMPLATES = ("title", "map", "pin", "journey", "route", "stat", "timeline", "points", "year", "chapter", "globe", "empire", "battle", "quote", "travelPhoto")

def _ensure_year_scenes(scenes: list[dict], topic: str) -> list[dict]:
    """Saal bolne par screen par bada saal dikhe (text set sahi rahe).

    - Koi year/timeline scene nahi hai, par narration me saal hai: us scene ko
      "year" bana do (label us sentence se).
    - "year" scene me label khaali hai to bhar do.
    """
    have_time = any(s["show"].get("t") in ("year", "timeline") for s in scenes)
    if not have_time:
        for sc in scenes:
            yr = _year_in(sc.get("say", ""))
            if yr is None:
                continue
            t = sc["show"].get("t")
            if t in ("title", "chapter", "points", "travelPhoto"):
                continue
            label = _label_from_say(sc["say"], str(sc["show"].get("title") or topic))
            sc["show"] = {
                "t": "year", "year": yr, "label": label[:60],
                "view": sc["show"].get("view") or {"lon": 78, "lat": 22, "span": 50},
            }
            have_time = True
            break
    for sc in scenes:
        show = sc["show"]
        if show.get("t") == "year" and not str(show.get("label") or "").strip():
            yr = _year_in(sc.get("say", ""))
            if yr and int(show.get("year") or 0) != yr:
                show["year"] = yr
            show["label"] = _label_from_say(sc["say"], topic)
    return scenes

def _normalise_atlas_scenes(raw: list, topic: str) -> list[dict]:
    """Atlas scenes ko safe karo: title pehle, valid templates, lon/lat numbers."""
    scenes = []
    for i, sc in enumerate(raw[:9]):
        if not isinstance(sc, dict):
            continue
        say = _clean_say(str(sc.get("say") or ""))
        show = sc.get("show") if isinstance(sc.get("show"), dict) else {}
        t = show.get("t")
        # Purane cartoon naam atlas me map karo (safety)
        tmap = {"hook": "title", "scene": "map", "steps": "points", "outro": "points"}
        if t not in ATLAS_TEMPLATES:
            t = tmap.get(t, "map")
        if i == 0:
            t = "title"
        if not say:
            say = topic if i == 0 else "And here is the best part."
        clean: dict = {"t": t}
        if show.get("era") == "ancient":
            clean["era"] = "ancient"
        # view / to camera
        for vk in ("view", "to"):
            v = show.get(vk)
            if isinstance(v, dict):
                try:
                    clean[vk] = {
                        "lon": float(v.get("lon", 78)),
                        "lat": float(v.get("lat", 22)),
                        "span": float(v.get("span", 60)),
                    }
                except Exception:
                    pass
        if t in ("title", "map"):
            clean["title"] = str(show.get("title") or topic)[:60]
            if show.get("sub"):
                clean["sub"] = str(show["sub"])[:60]
            if show.get("kicker"):
                clean["kicker"] = str(show["kicker"])[:40]
            clean.setdefault("view", {"lon": 78, "lat": 22, "span": 60})
        if t == "map":
            labels = []
            for lb in (show.get("labels") or [])[:5]:
                if isinstance(lb, dict) and lb.get("name"):
                    try:
                        labels.append({"name": str(lb["name"])[:30], "lon": float(lb.get("lon", 78)), "lat": float(lb.get("lat", 22)), "at": str(lb.get("at") or _first_word(say))})
                    except Exception:
                        pass
            if labels:
                clean["labels"] = labels
            routes = []
            for rt in (show.get("routes") or [])[:2]:
                pts = rt.get("pts") if isinstance(rt, dict) else None
                if pts:
                    routes.append({"pts": pts, "at": str(rt.get("at") or _first_word(say))})
            if routes:
                clean["routes"] = routes
            hl = []
            for h in (show.get("highlight") or [])[:3]:
                if isinstance(h, dict) and h.get("iso"):
                    hl.append({"iso": h["iso"], "color": str(h.get("color") or "#b8322a"), "at": str(h.get("at") or _first_word(say))})
            if hl:
                clean["highlight"] = hl
        if t in ("journey", "route"):
            clean["t"] = "journey"
            clean["mode"] = show.get("mode") if show.get("mode") in ("ship", "plane", "army", "caravan") else "caravan"
            if show.get("title"):
                clean["title"] = str(show["title"])[:60]
            places = []
            for pl in (show.get("places") or [])[:6]:
                if isinstance(pl, dict) and pl.get("name"):
                    try:
                        places.append({"name": str(pl["name"])[:30], "lon": float(pl.get("lon", 78)), "lat": float(pl.get("lat", 22))})
                    except Exception:
                        pass
            clean["places"] = places or [{"name": topic[:30], "lon": 78, "lat": 22}]
        if t == "pin":
            clean["name"] = str(show.get("name") or topic[:30])[:40]
            try:
                clean["lon"] = float(show.get("lon", 78))
                clean["lat"] = float(show.get("lat", 22))
            except Exception:
                clean["lon"], clean["lat"] = 78, 22
            if show.get("note"):
                clean["note"] = str(show["note"])[:60]
            facts = []
            for f in (show.get("facts") or [])[:3]:
                if isinstance(f, dict):
                    facts.append({"label": str(f.get("label") or "")[:30], "value": str(f.get("value") or "")[:40]})
            if facts:
                clean["facts"] = facts
        if t == "stat":
            try:
                clean["value"] = float(str(show.get("value") or 100).replace(",", ""))
            except Exception:
                clean["value"] = 100
            if show.get("suffix"):
                clean["suffix"] = str(show["suffix"])[:12]
            clean["label"] = str(show.get("label") or "")[:60]
            clean.setdefault("view", {"lon": 78, "lat": 22, "span": 80})
        if t == "timeline":
            events = []
            for ev in (show.get("events") or [])[:5]:
                if isinstance(ev, dict):
                    events.append({"when": str(ev.get("when") or "")[:14], "label": str(ev.get("label") or "")[:40]})
            clean["events"] = events or [{"when": "Now", "label": topic[:40]}]
            if show.get("title"):
                clean["title"] = str(show["title"])[:50]
        if t == "points":
            items = []
            raw_items = show.get("items") or []
            if t == "points" and i == len(raw) - 1 or (show.get("title") == "FOLLOW FOR MORE"):
                items = [{"text": "Follow for one new video every day", "at": _first_word(say)}]
            else:
                for it in raw_items[:4]:
                    if isinstance(it, dict) and it.get("text"):
                        items.append({"text": str(it["text"])[:50], "at": _first_word(say)})
                    elif isinstance(it, str) and it.strip():
                        items.append({"text": it.strip()[:50], "at": _first_word(say)})
            clean["items"] = items or [{"text": topic[:50], "at": _first_word(say)}]
            if show.get("title"):
                clean["title"] = str(show["title"])[:50]
        if t == "year":
            try:
                clean["year"] = int(float(show.get("year") or 2000))
            except Exception:
                clean["year"] = 2000
            clean["label"] = str(show.get("label") or "")[:60]
            clean.setdefault("view", {"lon": 78, "lat": 22, "span": 50})
        if t == "chapter":
            try:
                clean["n"] = int(show.get("n") or (i + 1))
            except (TypeError, ValueError):
                clean["n"] = i + 1
            clean["title"] = str(show.get("title") or topic)[:50]
            if show.get("sub"):
                clean["sub"] = str(show["sub"])[:60]
        if t == "travelPhoto":
            clean["photoQuery"] = str(show.get("photoQuery") or show.get("query") or topic)[:50]
            clean["caption"] = str(show.get("caption") or show.get("title") or topic)[:40]
            clean.setdefault("view", {"lon": 78, "lat": 22, "span": 60})
            hl = []
            for h in (show.get("highlight") or [])[:2]:
                if isinstance(h, dict) and h.get("iso"):
                    hl.append({"iso": h["iso"], "color": str(h.get("color") or "#b8322a"), "at": str(h.get("at") or _first_word(say))})
            if hl:
                clean["highlight"] = hl
        if t == "globe":
            try:
                clean["lon"] = float(show.get("lon", 78))
                clean["lat"] = float(show.get("lat", 22))
            except Exception:
                clean["lon"], clean["lat"] = 78, 22
            clean["name"] = str(show.get("name") or "India")[:40]
            if show.get("sub"):
                clean["sub"] = str(show["sub"])[:60]
            if show.get("highlight"):
                clean["highlight"] = show["highlight"][:3]
        scenes.append({"say": say, "show": clean})
    if not scenes:
        scenes = [{"say": topic, "show": {"t": "title", "title": topic[:50], "view": {"lon": 78, "lat": 22, "span": 60}}}]
    scenes = _ensure_year_scenes(scenes, topic)
    # Last scene follow wala ho (atlas me outro template nahi hai, points use karo)
    if "follow" not in scenes[-1]["say"].lower():
        scenes.append({
            "say": "Follow for one new video like this, every single day.",
            "show": {"t": "points", "title": "FOLLOW FOR MORE", "items": [{"text": "Follow for one new video every day", "at": "Follow"}]},
        })
    return scenes[:10]

def _normalise_scenes(raw: list, topic: str) -> list[dict]:
    """Force a valid scene list: hook first, outro last, safe fields only."""
    scenes = []
    for i, sc in enumerate(raw[:9]):
        if not isinstance(sc, dict):
            continue
        say = _clean_say(str(sc.get("say") or ""))
        show = sc.get("show") if isinstance(sc.get("show"), dict) else {}
        t = show.get("t") if show.get("t") in ("hook", "scene", "stat", "steps", "outro") else "scene"
        if i == 0:
            t = "hook"
        if not say:
            say = topic if i == 0 else "And here is the best part."
        clean: dict = {
            "t": t,
            "set": show.get("set") if show.get("set") in SETS else SETS[i % len(SETS)],
            "sky": show.get("sky") if show.get("sky") in SKIES else SKIES[i % len(SKIES)],
        }
        if t in ("scene", "hook", "stat") and show.get("train") is True and i in (0, 1, 2):
            clean["train"] = True
        if t == "scene":
            clean["pose"] = show.get("pose") if show.get("pose") in POSES else POSES[i % len(POSES)]
            if show.get("coat") in COATS:
                clean["coat"] = show["coat"]
            if show.get("banner"):
                clean["banner"] = str(show["banner"])[:40]
            term = show.get("terminal")
            if isinstance(term, dict) and term.get("lines"):
                clean["terminal"] = {
                    "title": str(term.get("title") or "terminal")[:40],
                    "lines": [str(x)[:60] for x in term["lines"][:5]],
                    "at": _first_word(say),
                }
        if t == "hook":
            lines = show.get("lines") if isinstance(show.get("lines"), list) and show["lines"] else [topic.upper()[:40]]
            clean["lines"] = [str(x).upper()[:42] for x in lines[:3]]
            if show.get("sub"):
                clean["sub"] = str(show["sub"])[:80]
        if t == "stat":
            clean["value"] = str(show.get("value") or "100%")[:16]
            clean["label"] = str(show.get("label") or "")[:60]
            clean["at"] = _first_word(say)
        if t == "steps":
            items = []
            for it in (show.get("items") or [])[:4]:
                if isinstance(it, dict) and it.get("text"):
                    items.append({"text": str(it["text"])[:36], "at": _first_word(say)})
                elif isinstance(it, str) and it.strip():
                    items.append({"text": it.strip()[:36], "at": _first_word(say)})
            clean["items"] = items or [{"text": topic[:36], "at": _first_word(say)}]
        if show.get("badge"):
            clean["badge"] = str(show["badge"])[:24]
        if show.get("badgeSub"):
            clean["badgeSub"] = str(show["badgeSub"])[:24]
        scenes.append({"say": say, "show": clean})
    if not scenes:
        scenes = [{"say": topic, "show": {"t": "hook", "set": "snow", "sky": "day", "lines": [topic.upper()[:40]]}}]
    if scenes[-1]["show"]["t"] != "outro":
        scenes.append({
            "say": "Follow for one new video like this, every single day.",
            "show": {"t": "outro", "set": "street", "sky": "warm", "title": "FOLLOW FOR MORE", "sub": "One new video every day"},
        })
    return scenes

def attach_photos(script: dict, topic: str, vdir: Path) -> int:
    """Atlas scenes me 2 real photos jodo (Wikimedia/Openverse, free).

    LLM jo photoQuery dega use karega; agar 2 se kam photo-scene bane
    to pin/map scenes par photo laga di jayegi. Photo na mile to scene
    bina photo ke normal map se chalega — video kabhi nahi rukti.
    Photo file vdir/images/ me image01.jpg naam se save hoti hai aur
    show.image = "images/image01.jpg" player ko milta hai.
    """
    if script.get("style") != "atlas9x16":
        return 0
    scenes = [sc for ch in script.get("chapters", []) for sc in ch.get("scenes", [])]
    img_dir = vdir / "images"
    used: set[str] = set()
    made = 0

    def _add_to(scene: dict, query: str, caption: str) -> None:
        nonlocal made
        if (scene.get("show") or {}).get("image"):
            return
        url = images.photo_for_scene(topic, query, made)
        if not url or url in used:
            return
        made += 1
        dest = img_dir / f"image{made:02d}.jpg"
        if images.download(url, dest):
            used.add(url)
            scene["show"]["image"] = f"images/image{made:02d}.jpg"
            if caption:
                scene["show"].setdefault("caption", caption[:40])
            print(f"[photo] scene {made}: {caption or query}")

    # 1) LLM ke travelPhoto scenes
    for sc in scenes:
        show = sc.get("show") or {}
        if show.get("t") == "travelPhoto":
            _add_to(sc, str(show.get("photoQuery") or topic), str(show.get("caption") or ""))
    # 2) 2 se kam ho to pin/map par photo lagao
    if sum(1 for sc in scenes if (sc.get("show") or {}).get("image")) < 2:
        for sc in scenes:
            show = sc.get("show") or {}
            if show.get("t") in ("pin", "map") and not show.get("image"):
                cap = str(show.get("name") or show.get("title") or topic)
                _add_to(sc, cap, cap)
                if sum(1 for s2 in scenes if (s2.get("show") or {}).get("image")) >= 2:
                    break
    return made

def resume_build(vdir) -> dict:
    """Script + voice folder vdir se Shorts video bana kar ready/ me daalo.
    Long (paper16x9) yahan nahi banti.
    """
    vdir = Path(vdir)
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    style = script.get("style") or "paper9x16"
    slug = vdir.name
    from .language_policy import assert_english_only as _assert_english
    _assert_english(script, "shorts script")
    voice_scenes(vdir)
    if style == "paper9x16":
        from . import inkreel_render
        inkreel_render.build(vdir)
    else:
        _run(["node", str(STUDIO / "bin" / "plan.mjs"), str(vdir)])
        workers = os.environ.get("RENDER_WORKERS", "4")
        _run(["node", str(STUDIO / "bin" / "render.mjs"), str(vdir), "--size", "1080x1920", "--workers", workers])
        _run(["node", str(STUDIO / "bin" / "assemble.mjs"), str(vdir)])
    video = vdir / f"{slug}.mp4"
    if not video.exists():
        found = sorted(vdir.glob("*.mp4"))
        if found:
            video = found[0]
        else:
            raise RuntimeError(f"final video missing: {video}")
    yt = {}
    yt_file = vdir / "youtube.json"
    if yt_file.exists():
        try:
            yt = json.loads(yt_file.read_text(encoding="utf-8"))
        except Exception:
            yt = {}
    ytb = script.get("youtube") or {}
    title = yt.get("title") or ytb.get("title") or script.get("title") or slug
    hook = yt.get("hook") or ytb.get("hook") or title
    tags = yt.get("tags") or ytb.get("tags") or []
    meta = {
        "topic": script.get("topic") or title,
        "slug": slug,
        "title": title,
        "hook": hook,
        "tags": tags,
        "hashtags": [f"#{t}" for t in tags],
        "caption": f"{hook}\n\n" + " ".join(f"#{t}" for t in tags),
        "video": str(video),
        "style": style,
        "renderer": "inkreel",
        "render_version": "inkreel-20261219-1",
        "scene_sequence": _scene_sequence,
        "voice_engine": voice.engine(),
        "voice": config.voice(),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
    }
    state_io.atomic_write_json(vdir / "meta.json", meta, backup=True)
    # English-only gate: non-English generated content never reaches ready/.
    from .language_policy import violations_in as _lp_violations
    _lp_bad = _lp_violations(meta)
    if _lp_bad:
        raise ValueError(f"generated content is not English-only: {_lp_bad[0][0]}: {_lp_bad[0][1]!r}")
    READY.mkdir(parents=True, exist_ok=True)
    # Quality evaluation failure is an explicit failed build, not a warning.
    try:
        from .quality_engine import evaluate_video as _q_eval
        from .quality_engine.evaluator import begin_quality_build as _q_begin, record_quality_failure
        _q_begin(vdir)  # fresh generation token; stale report removed
        _q_eval(vdir, fmt="shorts", video=video)
    except Exception as _qexc:  # noqa: BLE001
        try:
            record_quality_failure(vdir, _qexc, "shorts")
        except Exception:
            pass
        print(f"[quality] report failed ({type(_qexc).__name__}): {_qexc}")
        raise RuntimeError(
            f"quality evaluation failed; build is not publishable: {type(_qexc).__name__}: {_qexc}"
        ) from _qexc
    meta = _attach_shorts_identity(meta, vdir, video)
    state_io.atomic_write_json(vdir / "meta.json", meta, backup=True)

    dest = READY / slug
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(vdir, dest, ignore=shutil.ignore_patterns("renders", "renders-preview", ".assemble", "stills", "voice", "cache"))
    print(f"[dm] ready -> {dest}")
    meta["ready_dir"] = str(dest)
    try:
        state_io.atomic_write_json(dest / "meta.json", meta, backup=True)
    except OSError as exc:
        print(f"[dm] ready meta save failed (stage=resume_build slug={slug}): {exc}")
        raise
    return meta

def _run(args: list[str], cwd: Path | None = None) -> None:
    print("[dm] $", " ".join(args))
    env = {**os.environ, "PYTHONUTF8": "1"}
    r = subprocess.run(args, cwd=str(cwd or ROOT), env=env)
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(args)}")

def _ensure_draw_scenes(script: dict, topic: str) -> dict:
    """Paper script me kam se kam 2 draw scenes rakho (fallback safe).

    Pehle script["scenes"] dhundta tha jabki scenes chapters me hote hain,
    isliye ye guarantee asal script par lagti hi nahi thi.
    """
    scenes = _all_scenes(script)
    if not scenes:
        return script

    def _t(sc):
        return (sc.get("show") or {}).get("t") or sc.get("t") or ""

    def _n_draw():
        return sum(1 for sc in scenes if _t(sc) == "draw")

    try:
        from . import sketch as _sk
        best_i, best_n = -1, 0
        for i, sc in enumerate(scenes):
            if _t(sc) == "draw" or _t(sc) in ("title", "end"):
                continue
            icons = _sk.icons_for((sc.get("say") or "") + " " + str((sc.get("show") or {}).get("title", "")))
            if len(icons) > best_n:
                best_i, best_n = i, len(icons)
        if best_i >= 0 and best_n > 0:
            sc = scenes[best_i]
            icons = _sk.icons_for((sc.get("say") or "") + " " + str((sc.get("show") or {}).get("title", "")))
            sc["show"] = {"t": "draw", "icons": icons[:2],
                          "labels": [n.replace("_", " ") for n in icons[:2]]}
            if "say" not in sc:
                sc["say"] = sc.get("text") or ""
            print(f"[dm] auto-draw scene #{best_i} icons={icons[:2]}")
    except Exception as exc:  # noqa: BLE001
        print(f"[dm] auto-draw skip ({exc})")

    _tries = 0
    while _n_draw() < 2 and _tries < 3:
        _tries += 1
        try:
            from . import sketch as _sk
            icons = _sk.icons_for(topic) or ["city", "flag"]
        except Exception:
            icons = ["city", "flag"]
        new_sc = {"say": f"Here is {topic} in a line.",
                  "show": {"t": "draw", "icons": icons[:2],
                           "labels": [n.replace("_", " ") for n in icons[:2]]}}
        # chapters wali list me jodo taaki naya scene asal script me aaye
        chapter_scenes = None
        if not isinstance(script.get("scenes"), list):
            for ch in script.get("chapters") or []:
                if isinstance(ch, dict) and isinstance(ch.get("scenes"), list):
                    chapter_scenes = ch["scenes"]
                    break
        if chapter_scenes is not None:
            if chapter_scenes and _t(chapter_scenes[-1]) == "end":
                chapter_scenes.insert(len(chapter_scenes) - 1, new_sc)
            else:
                chapter_scenes.append(new_sc)
        else:
            if scenes and _t(scenes[-1]) == "end":
                scenes.insert(len(scenes) - 1, new_sc)
            else:
                scenes.append(new_sc)
        scenes = _all_scenes(script)
        print(f"[dm] auto-draw extra scene joda icons={icons[:2]}")
    return script

def _script_history() -> dict:
    """Titles, slugs, concepts and scene sequences already used in the buffer/history."""
    from . import story_state

    titles: set[str] = set()
    slugs: set[str] = set()
    concepts: set[str] = set()
    sequences: set[tuple] = set()
    posted = ROOT / "posted_log.json"
    if posted.exists():
        try:
            data = json.loads(posted.read_text(encoding="utf-8"))
            for entry in data if isinstance(data, list) else []:
                if not isinstance(entry, dict):
                    continue
                if entry.get("title"):
                    titles.add(str(entry["title"]))
                if entry.get("slug"):
                    slugs.add(str(entry["slug"]))
        except Exception:  # noqa: BLE001 - history is best-effort
            pass
    if READY.exists():
        for folder in READY.iterdir():
            if not folder.is_dir() or folder.name == "long":
                continue
            meta = _read_json(folder / "meta.json")
            if not meta:
                continue
            if meta.get("title"):
                titles.add(str(meta["title"]))
            if meta.get("slug") or folder.name:
                slugs.add(str(meta.get("slug") or folder.name))
            if meta.get("concept"):
                concepts.add(str(meta["concept"]))
            seq = meta.get("scene_sequence")
            if not seq:
                sc = _read_json(folder / "script.json")
                seq = shorts_director.scene_sequence(sc) if sc else []
            if seq:
                sequences.add(tuple(str(x) for x in seq))
    try:
        st = story_state.load_state()
        for entry in st.get("used_concepts") or []:
            if not isinstance(entry, dict):
                continue
            if entry.get("title"):
                titles.add(str(entry["title"]))
            if entry.get("story_id") and entry.get("story_id") != entry.get("title"):
                titles.add(str(entry["story_id"]))
            if entry.get("concept"):
                concepts.add(str(entry["concept"]))
        current = story_state.current_story(st) or {}
        for seq in current.get("used_scene_sequences") or []:
            if seq:
                sequences.add(tuple(str(x) for x in seq))
    except Exception:  # noqa: BLE001
        pass
    return {"titles": titles, "slugs": slugs, "concepts": concepts, "sequences": sequences}


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _generate_script(topic: str, style: str, notes: str,
                     part_number=None, total_parts=None,
                     previous_scene_sequences=None) -> dict:
    """Generate a script and never accept a duplicate title/concept/scene sequence."""
    history = _script_history()
    avoid_titles = set(history["titles"])
    sequences = set(history["sequences"])
    for seq in previous_scene_sequences or []:
        if seq:
            sequences.add(tuple(str(x) for x in seq))
    try:
        from . import story_state
        st = story_state.load_state()
        for entry in st.get("used_concepts") or []:
            if isinstance(entry, dict) and entry.get("concept"):
                history["concepts"].add(str(entry["concept"]))
    except Exception:  # noqa: BLE001
        pass

    def _reject_reason(candidate: dict) -> str:
        reason = shorts_director.duplicate_reason(
            candidate, titles=history["titles"], slugs=history["slugs"],
            concepts=history["concepts"], sequences=sequences,
        )
        if reason or style != "paper9x16":
            return reason
        seq = shorts_director.scene_sequence(candidate)
        if previous_scene_sequences and not shorts_director.is_novel_scene_sequence(seq, previous_scene_sequences):
            return "scene sequence"
        return ""

    last_reason = ""
    for attempt in range(5):
        candidate = build_script(
            topic, style=style, notes=notes,
            part_number=part_number, total_parts=total_parts,
            previous_scene_sequences=previous_scene_sequences,
            avoid_titles=sorted(avoid_titles),
            avoid_scene_sequences=[list(s) for s in sequences],
            variation_seed=attempt,
        )
        reason = _reject_reason(candidate)
        if not reason:
            return candidate
        last_reason = reason
        print(f"[dm] duplicate script ({reason}); regenerating")
        if candidate.get("title"):
            avoid_titles.add(str(candidate["title"]))
        seq = shorts_director.scene_sequence(candidate)
        if seq:
            sequences.add(tuple(str(x) for x in seq))

    # Last chance: deterministic fallback with a fresh variation.
    candidate = build_script(
        topic, style=style, notes=notes,
        part_number=part_number, total_parts=total_parts,
        previous_scene_sequences=previous_scene_sequences,
        avoid_titles=sorted(avoid_titles),
        avoid_scene_sequences=[list(s) for s in sequences],
        variation_seed=7,
        force_fallback=True,
    )
    reason = _reject_reason(candidate)
    if reason:
        raise RuntimeError(f"could not generate a non-duplicate script ({reason})")
    return candidate


def build(topic: str | None = None, style: str = "") -> dict:
    style = style or config.get("VIDEO_STYLE", "paper9x16")
    # Stage timings: ek hi jagah collect hote hain, meta.json me jaate hain.
    timings = telemetry.PipelineTimings()
    _story_id = None
    _story_title = None
    _story_part = None
    _story_total = None
    with timings.stage("topic_selection"):
        if not topic:
            try:
                from . import story_state

                _state, _story, _created = story_state.ensure_story()
                _part = story_state.part_info(_story)
                topic = _part.get("topic") or _story.get("title") or research.pick_topic()
                _story_id = _story.get("story_id") or _story.get("id")
                _story_title = _story.get("title")
                _story_part = _part.get("part_number")
                _story_total = _part.get("total_parts")
                print(f"[dm] story part {_part.get('part_number')}/{_part.get('total_parts')}: {_part.get('title')}")
            except Exception as exc:  # noqa: BLE001 - fallback to normal topic
                print(f"[dm] story system fallback ({exc})")
                topic = research.pick_topic()
        else:
            # Explicit topic: always treated as a romantic school story.
            pass
    print(f"[dm] topic: {topic}")
    brief = None
    try:
        with timings.stage("research"):
            from .research_engine import ResearchError, gather_research

            brief = gather_research(topic, "short")
            if brief.status == "failed":
                raise ResearchError("research gave no usable evidence", brief)
    except Exception as exc:  # noqa: BLE001 - strict mode decides below
        from .research_engine.config import load as _load_research

        brief = getattr(exc, "brief", None) or brief
        if _load_research().strict:
            raise
        print(f"[dm] research failed ({type(exc).__name__}); continuing without a brief")
    from .research_engine.brief import brief_text as _brief_text

    notes = _brief_text(brief) if brief is not None else ""
    script_brief = brief.to_dict() if brief is not None else None
    _prev_scene_sequences = []
    try:
        from . import story_state as _ss

        _st = _ss.load_state()
        _cs = _ss.current_story(_st)
        if _cs and (_cs.get("story_id") or _cs.get("id")) == _story_id:
            _prev_scene_sequences = [list(x) for x in (_cs.get("used_scene_sequences") or []) if x]
    except Exception:  # noqa: BLE001
        _prev_scene_sequences = []

    with timings.stage("script_generation"):
        script = _generate_script(
            topic, style=style, notes=notes,
            part_number=_story_part, total_parts=_story_total,
            previous_scene_sequences=_prev_scene_sequences,
        )
    if script_brief is not None:
        script["research"] = script_brief
    from .shorts import director as _sd_variety

    _scene_sequence = _sd_variety.scene_sequence(script) if style == "paper9x16" else []
    slug = _slug(script["title"])
    vdir = VIDEOS / slug
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[dm] script -> {vdir}")
    try:
        n_photo = attach_photos(script, topic, vdir)
        if n_photo:
            (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"[photo] {n_photo} real photo(s) lagi")
    except Exception as exc:  # noqa: BLE001 - photo na mile to map video chalegi
        print(f"[photo] skip ({exc})")

    if style == "paper9x16":
        # AI VISUAL DIRECTOR: pehle script, phir har scene ka visual plan (1 API call)
        # Fallback jaan-boojh kar hai: plan na mile to purana script chalta hai.
        with timings.stage("visual_planning"):
            try:
                script = _direct_visuals(script, topic)
                (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                print(f"[director] skip ({exc})")
    if style == "paper9x16":
        flat = _all_scenes(script)
        n_draw = sum(1 for sc in flat if (sc.get("show") or {}).get("t") == "draw")
        if n_draw < 2:
            # Fallback/auto-draw: sabse zyada drawing-wale shabd wala scene draw banao,
            # phir bhi kam ho to ek aur auto-draw scene jodo. Video rukegi nahi.
            print(f"[dm] script me {n_draw} draw scene mile; auto-draw laga raha hoon")
            script = _ensure_draw_scenes(script, topic)
            (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            print(f"[dm] draw scenes: {n_draw}")
    # Seekhne wala loop (paper9x16): video banne se pehle aaj ke plan se seekh nikalo.
    # Fail-safe hai - exception aaye to bhi build aage badhegi.
    if style == "paper9x16":
        try:
            _record_day_lessons(script, topic)
        except Exception as exc:  # noqa: BLE001
            print(f"[lessons] skip ({exc})")
        try:
            _record_design_ideas(script, topic)
        except Exception as exc:  # noqa: BLE001
            print(f"[design] skip ({exc})")

    from .language_policy import assert_english_only as _assert_english
    _assert_english(script, "shorts script")
    try:
        with timings.stage("voice_generation"):
            voice_scenes(vdir)
    except Exception as exc:  # noqa: BLE001 - voice fail par video pending rehti hai
        print(f"[voice] failed (slug={slug}): {type(exc).__name__}: {exc}")
        return {"pending": True, "slug": slug, "vdir": str(vdir),
                "title": script.get("title", slug), "timings": timings.as_dict()}

    with timings.stage("video_render"):
        if style == "paper9x16":
            # Ink reel renderer: headless Chrome frames + ffmpeg (no captions overlay).
            from . import inkreel_render

            inkreel_render.build(vdir)
        else:
            _run(["node", str(STUDIO / "bin" / "plan.mjs"), str(vdir)])
            workers = os.environ.get("RENDER_WORKERS", "4")
            _run(["node", str(STUDIO / "bin" / "render.mjs"), str(vdir), "--size", "1080x1920", "--workers", workers])
            _run(["node", str(STUDIO / "bin" / "assemble.mjs"), str(vdir)])

    video = vdir / f"{slug}.mp4"
    if not video.exists():
        raise RuntimeError(f"final video missing: {video}")
    # The Shorts output spec: vertical 1080x1920. A wrong size is a real bug.
    video = render_spec.validate_output(video, render_spec.SHORTS)
    yt = {}
    yt_file = vdir / "youtube.json"
    if yt_file.exists():
        try:
            yt = json.loads(yt_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            yt = {}
    meta = {
        "topic": topic,
        "slug": slug,
        "title": yt.get("title") or script["youtube"]["title"],
        "hook": yt.get("hook") or script["youtube"]["hook"],
        "tags": yt.get("tags") or script["youtube"]["tags"],
        "hashtags": [f"#{t}" for t in (yt.get("tags") or script["youtube"]["tags"])],
        "caption": f"{yt.get('hook') or script['youtube']['hook']}\n\n" + " ".join(f"#{t}" for t in (yt.get('tags') or script['youtube']['tags'])),
        "video": str(video),
        "style": style,
        "renderer": "inkreel",
        "render_version": "inkreel-20261219-1",
        "voice_engine": voice.engine(),
        "voice": config.voice(),
        "concept": script.get("concept") or topic,
        "scene_sequence": _scene_sequence,
        "story_id": _story_id,
        "story_title": _story_title,
        "story_part": _story_part,
        "story_total_parts": _story_total,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
        "timings": timings.as_dict(),
    }
    state_io.atomic_write_json(vdir / "meta.json", meta, backup=True)

    # English-only gate: non-English generated content never reaches ready/.
    from .language_policy import violations_in as _lp_violations
    _lp_bad = _lp_violations(meta)
    if _lp_bad:
        raise ValueError(f"generated content is not English-only: {_lp_bad[0][0]}: {_lp_bad[0][1]!r}")

    _pack_started = time.perf_counter()
    # Quality evaluation failure is an explicit failed build, not a warning.
    try:
        from .quality_engine import evaluate_video as _q_eval
        from .quality_engine.evaluator import begin_quality_build as _q_begin, record_quality_failure
        _q_begin(vdir)  # fresh generation token; stale report removed
        _q_eval(vdir, fmt="shorts", video=video)
    except Exception as _qexc:  # noqa: BLE001
        try:
            record_quality_failure(vdir, _qexc, "shorts")
        except Exception:
            pass
        print(f"[quality] report failed ({type(_qexc).__name__}): {_qexc}")
        raise RuntimeError(
            f"quality evaluation failed; build is not publishable: {type(_qexc).__name__}: {_qexc}"
        ) from _qexc
    meta = _attach_shorts_identity(meta, vdir, video)
    state_io.atomic_write_json(vdir / "meta.json", meta, backup=True)

    READY.mkdir(parents=True, exist_ok=True)
    dest = READY / slug
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(vdir, dest, ignore=shutil.ignore_patterns("renders", "renders-preview", ".assemble", "stills", "voice", "cache"))
    print(f"[dm] ready -> {dest}")
    meta["ready_dir"] = str(dest)
    timings.record("packaging", "ok", time.perf_counter() - _pack_started)
    meta["timings"] = timings.as_dict()
    state_io.atomic_write_json(vdir / "meta.json", meta, backup=True)
    state_io.atomic_write_json(dest / "meta.json", meta, backup=True)
    _record_story_progress(_story_id, _scene_sequence)
    return meta


def _record_story_progress(story_id, scene_sequence) -> None:
    """Save the used scene sequence and advance the current story part.

    Only a build that actually used a story part may advance it. Explicit-topic
    builds and story-system fallbacks have no story_id and must leave the story
    lock untouched.
    """
    if not story_id:
        return
    try:
        from . import story_state

        st = story_state.load_state()
        cs = story_state.current_story(st)
        if not cs or (_cs_id := (cs.get("story_id") or cs.get("id"))) != story_id:
            return
        if scene_sequence:
            cs.setdefault("used_scene_sequences", [])
            if scene_sequence not in cs["used_scene_sequences"]:
                cs["used_scene_sequences"].append(scene_sequence)
            story_state.save_state(st)
        story_state.advance_part(state=st)
    except Exception as exc:  # noqa: BLE001
        print(f"[dm] story advance failed: {exc}")


def rebuild_ready_part(ready_dir: Path) -> dict:
    """Re-voice and re-render one ready buffer part in place (same slug/slot).

    Used to move pending edge-voice buffer parts to Kokoro while keeping the
    story sequence and target dates unchanged.
    """
    ready_dir = Path(ready_dir)
    old = json.loads((ready_dir / "meta.json").read_text(encoding="utf-8"))
    slug = old.get("slug") or ready_dir.name
    vdir = VIDEOS / slug
    if vdir.exists():
        shutil.rmtree(vdir)
    vdir.mkdir(parents=True, exist_ok=True)
    for name in ("script.json", "youtube.json"):
        src = ready_dir / name
        if src.is_file():
            shutil.copy2(src, vdir / name)
    if (ready_dir / "images").is_dir():
        shutil.copytree(ready_dir / "images", vdir / "images")
    if not (vdir / "script.json").is_file():
        raise FileNotFoundError(f"script.json missing in {ready_dir}")
    new_meta = resume_build(vdir)
    for key in ("target_date", "scheduled_job_id", "video_id", "story_id",
                "story_title", "story_part", "story_total_parts", "created"):
        if old.get(key) is not None:
            new_meta[key] = old[key]
    new_meta["voice_engine"] = voice.engine()
    new_meta["voice"] = config.voice()
    new_meta["render_version"] = "inkreel-20261219-1"
    state_io.atomic_write_json(vdir / "meta.json", new_meta, backup=True)
    dest = READY / slug
    if dest.is_dir():
        state_io.atomic_write_json(dest / "meta.json", new_meta, backup=True)
    elif ready_dir.is_dir():
        state_io.atomic_write_json(ready_dir / "meta.json", new_meta, backup=True)
    return new_meta

def _upload_days_from_config() -> list[int]:
    raw = config.get("UPLOAD_DAYS", "0,1,2,3,4,5,6") or "0,1,2,3,4,5,6"
    days = [int(p) for p in raw.split(",") if p.strip().isdigit() and 0 <= int(p) <= 6]
    return days or [0, 1, 2, 3, 4, 5, 6]


def _claimed_shorts_dates() -> set[str]:
    claimed: set[str] = set()
    if not READY.exists():
        return claimed
    for d in READY.iterdir():
        if not d.is_dir() or d.name == "long":
            continue
        m = state_io.read_json(d / "meta.json", {}) or {}
        posted = m.get("posted") or {}
        dests = m.get("destinations") or ["youtube", "instagram"]
        if m.get("pipeline_type") == "shorts" and m.get("target_date"):
            if not all(posted.get(p) for p in dests):
                claimed.add(str(m["target_date"])[:10])
    return claimed


def _attach_shorts_identity(meta: dict, vdir: Path, video: Path) -> dict:
    from . import job_identity, preflight
    try:
        dests = preflight.configured_destinations("shorts")
    except Exception:
        dests = ["youtube", "instagram"]
    # Scheduler kabhi-kabhi aaj-ke-liye video maangta hai (catchup ne upload
    # day miss hone se rokne ke liye). SHORTS_TARGET_DATE set ho to wahi target.
    forced = (os.environ.get("SHORTS_TARGET_DATE") or "").strip()
    if forced:
        target = forced
    else:
        target = schedule_clock.next_upload_date(None, _upload_days_from_config(),
                                                 _claimed_shorts_dates())
    return job_identity.apply_identity(meta, pipeline="shorts", target_date=target,
                                       destinations=dests, video=video, vdir=vdir)


def _persist_meta(meta: dict, video: Path) -> None:
    """Atomically write meta.json into ready/ and the source folder.

    The old valid file stays in place if a write fails. A failed write raises
    so a lost receipt is visible instead of silently allowing a duplicate.
    """
    slug = meta.get("slug") or ""
    dirs = [Path(meta.get("ready_dir") or meta.get("_ready_dir") or video.parent)]
    if slug:
        dirs.append(VIDEOS / slug)
    seen: set[str] = set()
    saved = 0
    for folder in dirs:
        key = str(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            state_io.atomic_write_json(folder / "meta.json", meta, backup=True)
            saved += 1
        except OSError as exc:
            print(f"[dm] meta save failed (stage=post slug={slug}): {exc}")
    if saved == 0:
        raise OSError(f"could not persist meta.json for {slug or video.name}")

def _video_duration(video) -> float | None:
    try:
        from . import render_engine
        info = render_engine.probe_media(Path(video))
        if info and float(info.get("duration") or 0) > 0:
            return float(info["duration"])
    except Exception:  # noqa: BLE001
        return None
    return None


def _post_youtube(meta: dict, video: Path, title: str, description: str,
                  posted: dict, privacy: str, today: str, timings) -> None:
    from . import youtube
    if posted.get("youtube"):
        return
    vid = posted.get("youtube_video_id")
    status = posted.get("youtube_status")
    if vid and status in ("processing", "rejected", "unknown"):
        try:
            vr = youtube.verify_publication(str(vid), expected_privacy=privacy)
        except youtube.YouTubePublicationError as exc:
            posted.update(youtube_status="rejected", youtube_error=str(exc)[:300])
            posted.pop("youtube_gave_up", None)
            return
        except Exception as exc:  # noqa: BLE001
            posted["youtube_error"] = f"verification pending: {type(exc).__name__}: {exc}"[:300]
            posted["youtube_status"] = "processing"
            return
        if getattr(vr, "status", "confirmed") == "confirmed":
            posted["youtube"] = str(vid)
            posted.update(youtube_status="confirmed",
                          youtube_url=getattr(vr, "url", None) or f"https://www.youtube.com/watch?v={vid}")
            posted.pop("youtube_error", None)
            posted.pop("youtube_intent", None)
        else:
            posted["youtube_status"] = str(getattr(vr, "status", "processing"))
        return
    if status in ("unknown", "rejected") and not vid:
        # Never blind-retry an upload with an unknown outcome. Reconcile first.
        try:
            match = youtube.find_uploaded_match(
                str(meta.get("title") or title), day=today,
                duration_seconds=meta.get("duration"), privacy=privacy)
        except Exception as exc:  # noqa: BLE001
            posted["youtube_error"] = f"reconciliation pending: {type(exc).__name__}: {exc}"[:300]
            return
        if not match:
            posted["youtube_error"] = (
                "upload outcome is unknown and remote reconciliation found no safe match; "
                "manual check required before any retry")
            return
        posted["youtube_video_id"] = str(match)
        posted["youtube_status"] = "processing"
        return
    if status == "confirmed" and vid:
        posted["youtube"] = str(vid)
        return
    started = time.perf_counter()
    intent = {
        "job_id": meta.get("scheduled_job_id"),
        "video_id": meta.get("video_id") or meta.get("slug"),
        "generation_id": meta.get("generation_id"),
        "day": today,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "pending",
    }
    posted["youtube_intent"] = intent
    posted["youtube_status"] = "pending"
    meta["posted"] = posted
    _persist_meta(meta, video)
    try:
        result = youtube.upload(video, title, description, meta.get("tags", []), privacy)
    except youtube.YouTubePublicationError as exc:
        got = getattr(exc, "video_id", None)
        if got:
            posted["youtube_video_id"] = str(got)
            posted["youtube_status"] = "rejected"
            intent["status"] = "rejected"
            intent["video_id"] = str(got)
            posted["youtube_intent"] = intent
        else:
            posted["youtube_status"] = "unknown"
            intent["status"] = "unknown"
        posted["youtube_error"] = str(exc)[:300]
        posted.pop("youtube_gave_up", None)
        timings.record("upload_youtube", "failed", time.perf_counter() - started, error=exc)
        return
    except youtube.YouTubeError as exc:
        # Auth/config errors from get_service happen before the upload call,
        # so nothing was sent. Retry is safe after the token is fixed.
        posted["youtube_status"] = "failed"
        intent["status"] = "failed"
        posted["youtube_error"] = f"upload failed before send: {type(exc).__name__}: {exc}"[:300]
        posted["youtube_intent"] = intent
        posted.pop("youtube_gave_up", None)
        timings.record("upload_youtube", "failed", time.perf_counter() - started, error=exc)
        return
    except Exception as exc:  # noqa: BLE001 - outcome unknown; reconcile before retry
        text = str(exc)
        low = text.lower()
        token_error = any(k in low for k in (
            "invalid_grant", "expired", "revoked", "invalid token",
            "token has been", "refresherror", "unauthorized", "401",
        ))
        if token_error:
            posted["youtube_status"] = "failed"
            intent["status"] = "failed"
        else:
            posted["youtube_status"] = "unknown"
            intent["status"] = "unknown"
        posted["youtube_error"] = f"upload failed, outcome unknown: {type(exc).__name__}: {exc}"[:300]
        posted["youtube_intent"] = intent
        posted.pop("youtube_gave_up", None)
        timings.record("upload_youtube", "failed", time.perf_counter() - started, error=exc)
        return
    got_id = str(getattr(result, "video_id", result))
    rstatus = str(getattr(result, "status", "confirmed"))
    if rstatus != "confirmed":
        posted["youtube_video_id"] = got_id
        posted["youtube_status"] = "processing"
        intent["status"] = "processing"
        intent["video_id"] = got_id
        posted["youtube_intent"] = intent
        posted.pop("youtube_error", None)
        timings.record("upload_youtube", "pending", time.perf_counter() - started)
        return
    posted["youtube"] = got_id
    posted.update(youtube_status="confirmed",
                  youtube_url=getattr(result, "url", None) or f"https://www.youtube.com/watch?v={got_id}")
    posted.pop("youtube_error", None)
    posted.pop("youtube_intent", None)
    posted.pop("youtube_gave_up", None)
    timings.record("upload_youtube", "ok", time.perf_counter() - started,
                   retries=int(posted.get("youtube_fails", 0)))


def _post_instagram(meta: dict, video: Path, caption: str, posted: dict,
                    today: str, timings) -> None:
    from . import instagram
    if posted.get("instagram"):
        return
    status = posted.get("instagram_status")
    if posted.get("instagram_intent") or status in ("unknown", "processing"):
        intent = posted.get("instagram_intent") or {}
        started_at = str(intent.get("started_at") or "")
        try:
            match = instagram.reconcile_published(caption, started_at=started_at)
        except Exception as exc:  # noqa: BLE001
            posted["instagram_error"] = f"reconciliation pending: {type(exc).__name__}: {exc}"[:300]
            if status == "unknown":
                return
            match = None
        if match:
            posted["instagram"] = str(match)
            posted.update(instagram_status="confirmed")
            posted.pop("instagram_error", None)
            posted.pop("instagram_intent", None)
            posted.pop("instagram_gave_up", None)
            return
        if status == "unknown":
            posted["instagram_error"] = (
                posted.get("instagram_error") or
                "publish outcome unknown; manual reconciliation required before retry")
            return
    if status in ("rejected", "permanent_error", "failed_max_attempts"):
        return
    started = time.perf_counter()
    intent = {
        "job_id": meta.get("scheduled_job_id"),
        "video_id": meta.get("video_id") or meta.get("slug"),
        "generation_id": meta.get("generation_id"),
        "day": today,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "caption_sha256": hashlib.sha256(caption.encode("utf-8")).hexdigest(),
        "status": "pending",
    }
    posted["instagram_intent"] = intent
    posted["instagram_status"] = "pending"
    meta["posted"] = posted
    _persist_meta(meta, video)
    try:
        mid = instagram.publish_reel(video, caption)
        posted["instagram"] = str(mid)
        posted.update(instagram_status="confirmed")
        posted.pop("instagram_error", None)
        posted.pop("instagram_gave_up", None)
        posted.pop("instagram_intent", None)
        timings.record("upload_instagram", "ok", time.perf_counter() - started,
                       retries=int(posted.get("instagram_fails", 0)))
    except instagram.InstagramUnknownError as exc:
        posted["instagram_status"] = "unknown"
        posted["instagram_error"] = str(exc)[:300]
        intent["status"] = "unknown"
        posted["instagram_intent"] = intent
        posted.pop("instagram_gave_up", None)
        timings.record("upload_instagram", "pending", time.perf_counter() - started, error=exc)
    except Exception as exc:  # noqa: BLE001
        text = str(exc)
        fails = int(posted.get("instagram_fails", 0)) + 1
        posted["instagram_fails"] = fails
        posted["instagram_error"] = text[:300]
        permanent = "permanent Meta error" in text or "API access blocked" in text
        if permanent:
            posted["instagram_status"] = "permanent_error"
            posted["instagram_gave_up"] = True  # visible failure, NOT completion
        elif fails >= MAX_PLATFORM_ATTEMPTS:
            posted["instagram_status"] = "failed_max_attempts"
            posted["instagram_gave_up"] = True  # visible failure, NOT completion
        else:
            posted["instagram_status"] = "failed"
            intent["status"] = "failed"
            posted["instagram_intent"] = intent
        timings.record("upload_instagram", "failed", time.perf_counter() - started,
                       retries=fails, error=exc)


def post(meta: dict, privacy: str | None = None, to_youtube: bool = True, to_instagram: bool = True) -> dict:
    """Publish one ready video with independent, verified platform states."""
    timings = telemetry.PipelineTimings()
    _prep_started = time.perf_counter()
    video = Path(meta["video"])
    ready_dir0 = Path(meta.get("ready_dir") or meta.get("_ready_dir") or video.parent)
    ready_video = ready_dir0 / f"{meta.get('slug', '')}.mp4" if meta.get("slug") else None
    if ready_video and ready_video.exists():
        video = ready_video
    elif ready_dir0.exists():
        found = sorted(ready_dir0.glob("*.mp4"))
        if found:
            video = found[0]
    if not video.exists():
        raise FileNotFoundError(f"video not found: {video}")
    dests = meta.get("destinations")
    if isinstance(dests, list) and dests:
        to_youtube = to_youtube and "youtube" in dests
        to_instagram = to_instagram and "instagram" in dests
    if to_youtube or to_instagram:
        from .quality_engine.gate import check_report_file as _q_check
        from .quality_engine.profiles import gate_enabled as _q_gate_on
        from .quality_engine.evaluator import artifact_fingerprint as _q_fp
        from .quality_engine.evaluator import read_generation as _q_gen
        from .quality_engine.gate import QualityGateError as _QGE
        _qdir = Path(meta.get("ready_dir") or meta.get("_ready_dir") or video.parent)
        try:
            _qfp = _q_fp(video)
        except OSError as _qexc:
            if _q_gate_on():
                raise _QGE(f"could not fingerprint the file being published: {_qexc}") from _qexc
            _qfp = None
        _qgen = _q_gen(_qdir)
        _q_check(_qdir / "quality_report.json",
                 expected_profile="shorts",
                 expected_video_id=str(meta.get("slug") or video.stem),
                 expected_fingerprint=_qfp,
                 expected_generation=_qgen if _qgen is not None else "<missing>")
    title = meta["title"]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    description = f"{meta.get('hook', '')}\n\nMade with free tools."
    caption = meta.get("caption") or f"{meta.get('hook', '')}\n\n{' '.join(meta.get('hashtags', []))}"
    timings.record("upload_preparation", "ok", time.perf_counter() - _prep_started)
    privacy = privacy or config.yt_privacy()
    if to_youtube and privacy not in config.YT_PRIVACY_VALUES:
        raise ValueError(
            f"privacy={privacy!r} is invalid. Use one of: {', '.join(config.YT_PRIVACY_VALUES)}."
        )
    posted = dict(meta.get("posted") or {})
    meta["posted"] = posted
    today = schedule_clock.today_ist().isoformat()
    if meta.get("duration") is None:
        dur = _video_duration(video)
        if dur is not None:
            meta["duration"] = dur
    if to_youtube:
        _post_youtube(meta, video, title, description, posted, privacy, today, timings)
        meta["posted"] = posted
        _persist_meta(meta, video)
    if to_instagram:
        _post_instagram(meta, video, caption, posted, today, timings)
        meta["posted"] = posted
        _persist_meta(meta, video)
    meta["posted"] = posted
    merged_timings = dict(meta.get("timings") or {})
    merged_timings.update(timings.as_dict())
    meta["timings"] = merged_timings
    _persist_meta(meta, video)
    return meta


# --------------------------------------------------------------- shared names
# Other modules, the scheduler and the tests still import these from here.
_dm_chat = llm.chat_json
_hindi_mode = config.hindi_mode
_clean_say = scene_fields.clean_say
_first_word = scene_fields.first_word
_year_in = scene_fields.year_in
_label_from_say = scene_fields.label_from_say
_short = scene_fields.short_text
_all_scenes = scene_fields.all_scenes
PAPER_TEMPLATES = scene_schema.TEMPLATES
_normalise_paper_scenes = scene_schema.normalise_scenes
PAPER_PROMPT = shorts_director.PAPER_PROMPT
VISUAL_PROMPT = shorts_director.VISUAL_PROMPT
_english_script_prompt = shorts_director.english_script_prompt
_lesson_block = director_notes.lesson_block
_design_block = director_notes.design_block
_last_design_note = director_notes.last_design_note
_record_design_ideas = director_notes.record_design_ideas
_record_day_lessons = director_notes.record_day_lessons
voice_engine = voice.engine
voice_scenes = None
try:
    from . import edge_voice as _edge_voice
    voice_scenes = _edge_voice.build
except Exception:
    voice_scenes = voice.speak_scenes
_direct_visuals = shorts_director.direct_visuals


def build_script(topic: str, style: str = "paper9x16", notes: str = "",
                part_number: int | None = None, total_parts: int | None = None,
                previous_scene_sequences=None, **kwargs) -> dict:
    """A script for one short. Paper is the live style and uses the director.

    The atlas and cartoon styles are old backups: they keep their prompts here
    so the daily Shorts path does not carry them.
    """
    if style == "paper9x16":
        return shorts_director.build_script(
            topic, notes=notes, lessons=learn.lessons_for_prompt(),
            part_number=part_number, total_parts=total_parts,
            previous_scene_sequences=previous_scene_sequences, **kwargs)
    if style == "cartoon9x16":
        prompt = (
            f"Topic: {topic}\nWrite 6 scenes for a cartoon vertical short. "
            "First hook, last outro with FOLLOW. Output JSON with title, hook, tags, "
            "scenes[{say, show{t:hook|scene|stat|steps|outro}}]. "
            "Indian kid-friendly language, simple English/Hinglish."
        )
    else:
        prompt = DM_PROMPT.format(topic=topic, notes=notes or "(none)")
    try:
        data = _dm_chat(prompt)
    except Exception as exc:  # noqa: BLE001 - the template fallback keeps the channel alive
        print(f"[dm] script LLM failed ({exc}); using safe atlas template scenes")
        data = {
            "title": topic[:60],
            "hook": topic,
            "tags": ["shorts", "india", "history"],
            "scenes": [
                {"say": f"Did you know this story about {topic}?",
                 "show": {"t": "title", "kicker": "A HISTORY IN MAPS", "title": topic[:50],
                          "sub": "The full story", "view": {"lon": 78, "lat": 22, "span": 55}}},
                {"say": "It all began at one place on the map of India.",
                 "show": {"t": "travelPhoto", "photoQuery": "Mumbai skyline", "caption": "Mumbai",
                          "view": {"lon": 78, "lat": 22, "span": 40},
                          "highlight": [{"iso": ["IND"], "color": "#b8322a", "at": "India"}]}},
                {"say": "It all began at one place on the map of India.",
                 "show": {"t": "map", "view": {"lon": 78, "lat": 22, "span": 40},
                          "title": "Where it began",
                          "labels": [{"name": "Mumbai", "lon": 72.87, "lat": 19.07, "at": "began"}],
                          "highlight": [{"iso": ["IND"], "color": "#b8322a", "at": "India"}]}},
                {"say": "From there the route spread across the whole country.",
                 "show": {"t": "journey", "mode": "caravan", "title": "The route spreads",
                          "places": [{"name": "Mumbai", "lon": 72.87, "lat": 19.07},
                                     {"name": "Delhi", "lon": 77.2, "lat": 28.61},
                                     {"name": "Kolkata", "lon": 88.36, "lat": 22.57}]}},
            ],
        }
    if style == "atlas9x16":
        scenes = _normalise_atlas_scenes(data.get("scenes") or [], topic)
    else:
        scenes = _normalise_scenes(data.get("scenes") or [], topic)
    title = re.sub(r"\s+", " ", str(data.get("title") or topic)).strip()[:60] or topic
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()][:8]
    if not tags:
        tags = ["shorts", "india", "history"]
    return {
        "title": title,
        "style": style,
        "voice": config.voice(),
        "voice_engine": voice.engine(),
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.3,
        "pause": 0.35,
        "chapterGap": 0.8,
        "pacing": shorts_pacing.SHORTS_PACING.as_dict(),
        "youtube": {"title": title, "hook": str(data.get("hook") or topic)[:140], "tags": tags},
        "chapters": [{"title": "Main", "scenes": scenes}],
    }
