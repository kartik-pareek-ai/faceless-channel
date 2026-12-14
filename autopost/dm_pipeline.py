"""Documentary Machine build: topic -> research -> LLM scenes -> Dhvani voice ->
atlas9x16 (main) / cartoon9x16 render -> ready folder (video + youtube.json).

Voice order: Dhvani 0.5 clone (main, Bunty ref) -> Kitten TTS (backup).
(kit_fallback local, free). Har scene par Dhvani pehle try hoga; fail ho to
Kitten chalega, taaki video hamesha pura bane.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import config, images, learn, lessons as channel_lessons, llm, motion_presets, research, sketch, telemetry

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
Research notes (trending headlines, may be empty): {notes}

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
PAPER_PROMPT = """Topic: {topic}
Research notes (trending headlines, may be empty): {notes}

Write a 35-55 second vertical short (YouTube Shorts + Reels) in PAPER COLLAGE style:
aged cream paper, torn paper cards, tape, halftone dots, ink wash, one crimson accent,
big condensed type. The look is calm and premium, not loud.

Narration language: SHUDDH HINDI in Devanagari script ONLY (for example: भारत का नया सैटेलाइट आकाश में है।). Har "say" poori tarah Devanagari Hindi me likho. English shabd sirf naam ho tabhi (जैसे ISRO, NavIC) — baaki sab Hindi. Numbers shabdon me likho (दो हज़ार छब्बीस), digits sirf year/value field me.
EMOTION TAGS (har "say" ke bilkul shuruat me ek tag zaroor lagao): [NORMAL]=aam baat, [EXCITED]=khushi/jeet/wow, [SAD]=dukh/bichhadna, [ANGRY]=gussa/tension. Example: "[EXCITED] वाह! भारत का सैटेलाइट आकाश में पहुँच गया!" Poora say SHUDDH HINDI (Devanagari) me likho — ek bhi English sentence nahi.
One idea per scene. Tell a story with a turn in the middle, not a list of facts.

Output EXACTLY this JSON shape:
{{
  "title": "video title, under 60 chars",
  "hook": "one-sentence hook for the description",
  "tags": ["tag1", "tag2", "tag3", "tag4"],
  "scenes": [
    {{"say": "one narration sentence, 8-16 words", "show": {{"t": "title|draw|map|journey|year|fact|quote|timeline|points|big|end", ...}}}}
  ]
}}

Scene templates (use only these):
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line"}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"],"caption":""}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}},{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Bombay"}},{{"name":"Thane"}}],"caption":"Bombay to Thane"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1853,"label":"what happened (no digits in label)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"2","suffix":" km","label":"what it means","note":"one short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1970","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new story every day"}}

DRAW icons (use these names only): ship, sail, anchor, port, coin, money, gem, jar, amphora,
temple, palace, crown, sword, flag, city, factory, train, plane, phone, rocket,
planet, star, sun, mountain, tree, leaf, wheat, elephant, camel, lamp, scroll, book,
hourglass, compass, bridge, well, lighthouse, fire,
person, person_wave, person_run, person_dance, person_point, crowd, cheering, dancing,
singing, flock, bird, horse, lion, snake, fish, bottle, bag, camera, radio, cycle.

Rules:
- 6 to 8 scenes. First scene is title, last scene is end.
- Use at least 2 draw scenes: the thing or the action the narrator names right then.
  The draw scene ki "say" me jo cheez/action hai, drawing me WAHI dikhni chahiye.
  Example: "ships left this port with cotton" -> {{"t":"draw","icons":["ship","port"]}}.
- LIVING CREATURES: stick-figure logon ke chehre par aankhon ke dot aur smile bane hote hain (code khud lagata hai).
  Jab narration me insaan, jaanwar, pakshi, bheed ya koi action aaye
  (dance, gaana, cheer, bheed), draw scene me stick-figure wala icon lagao:
  person, person_dance, person_wave, person_run, crowd, flock, bird, horse, lion,
  elephant, camel, fish, snake. Stick wala matlab: gol chehra, dandi badan, haath-paon.
- CROWD/ACTION scenes me label bhi likho, jaise {{"t":"draw","icons":["cheering"],"labels":["cheering"]}},
  taaki viewer ko screen dekh kar hi samajh aaye ki scene me kya ho raha hai.
- DAILY OBJECTS jab narration me aayein to unka bada proper diagram banao:
  bottle, bag, camera, radio, cycle, train, ship ke icons use karo.
- Use at least 1 map, 1 fact and 1 quote OR timeline. Never two of the same kind in a row.
- JOURNEY: jab cheez ek jagah se dusri jagah jati hai (train, ship, caravan), "journey" scene lagao.
  Map zoom hota hai, Bombay se Thane tak track bichhta hai, train usi par chalti hai. "mode" train/ship/plane/caravan.
- YEAR: jab narration me saal aaye (word me likho, jaise "eighteen fifty three"), screen par bada saal dikhao.
  "year" field me asli digits do (1853), label me saal mat likho — sirf kaam likho ("line opened").
- String/narrative: "say" me har year words me likho; digits sirf "year"/"value" field me.
- On a map, "highlight" is the land that matters in that scene: one ISO3 code like "IND",
  or many when the border of that time was bigger, like ["IND","PAK","BGD","NPL","BTN","LKA"].
- A map scene and a draw scene can share a place: the map shows where, the drawing shows what.
- Every text on screen is short: title 2-5 words, label 2-5 words, items 2-5 words.
- "say" is what the narrator reads. Keep numbers as words (twenty ten), and put the digits in "value".
- "when" must be a full year or range like 1997, 3000 BC, 1850-1900. Never a cut word.
- "value" must be a number, or a number with a short unit like 2010, 2 km, 40%.
- No emojis, no quotes inside values."""


_HI_RULES = (
    "Narration language: SHUDDH HINDI in Devanagari script ONLY (for example: भारत का नया सैटेलाइट आकाश में है।). "
    "Har \"say\" poori tarah Devanagari Hindi me likho. English shabd sirf naam ho tabhi (जैसे ISRO, NavIC) — baaki sab Hindi. "
    "Numbers shabdon me likho (दो हज़ार छब्बीस), digits sirf year/value field me.\n"
    "EMOTION TAGS (har \"say\" ke bilkul shuruat me ek tag zaroor lagao): [NORMAL]=aam baat, [EXCITED]=khushi/jeet/wow, "
    "[SAD]=dukh/bichhadna, [ANGRY]=gussa/tension. Example: \"[EXCITED] वाह! भारत का सैटेलाइट आकाश में पहुँच गया!\" "
    "Poora say SHUDDH HINDI (Devanagari) me likho — ek bhi English sentence nahi."
)
_EN_RULES = (
    "Narration language: natural spoken English ONLY. Har \"say\" poori tarah simple English me likho — "
    "Hindi/Devanagari kabhi nahi. Numbers words me (twenty twenty-six), digits sirf year/value field me.\n"
    "EMOTION TAGS: skip entirely — voice English hai, koi [TAG] mat lagao. "
    "Har \"say\" seedha English line ho."
)


def _english_script_prompt(prompt: str) -> str:
    """English mode me prompt ke Hindi narration/emotion paragraphs swap karo."""
    return prompt.replace(_HI_RULES, _EN_RULES)


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "video"
    return f"{slug}-{time.strftime('%Y%m%d-%H%M%S')}"


def _dm_chat(prompt: str) -> dict:
    # NVIDIA -> OpenRouter -> Groq -> Gemini, jis key ho. JSON parse bhi andar re-try.
    providers = llm._providers()
    if not providers:
        raise RuntimeError("koi LLM API key set nahi hai (.env check karo)")
    last = None
    for name, url, key, model, headers in providers:
        try:
            text = llm._chat(url, key, model, prompt, headers)
            if not isinstance(text, str):
                return text if isinstance(text, dict) else {}
            return llm._extract_json(text)
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f"[dm] {name} ({model}) failed: {exc}")
    raise RuntimeError(f"no LLM key worked (last: {last})")


_DANGLING = {"at", "in", "of", "to", "for", "with", "on", "by", "from", "and", "the", "a", "an"}


def _clean_say(say: str) -> str:
    """Narration ke aakhir me latka hua shabd hatao ("... in nineteen ninety five at.")."""
    txt = re.sub(r"\s+", " ", str(say or "")).strip()
    while True:
        m = re.search(r"\s+([A-Za-z']+)\s*([.!?])?$", txt)
        if not m:
            break
        if m.group(1).lower() not in _DANGLING:
            break
        txt = txt[: m.start()].rstrip(" ,") + (m.group(2) or ".")
    if txt and txt[-1] not in ".!?":
        txt += "."
    return txt


def _first_word(say: str) -> str:
    words = re.findall(r"[A-Za-z0-9']+", say or "")
    return words[0] if words else "start"


ATLAS_TEMPLATES = ("title", "map", "pin", "journey", "route", "stat", "timeline", "points", "year", "chapter", "globe", "empire", "battle", "quote", "travelPhoto")


def _year_in(text: str) -> int | None:
    """Narration me saal dhundo: 1997, 1,997, nineties..."""
    m = re.search(r"\b(1[5-9]\d{2}|20[0-4]\d)\b", (text or "").replace(",", ""))
    if m:
        return int(m.group(1))
    words = {
        "fifties": 1950, "sixties": 1960, "seventies": 1970, "eighties": 1980,
        "nineties": 1990, "noughties": 2000, "twenties": 2020,
    }
    low = (text or "").lower()
    for k, v in words.items():
        if k in low:
            return v
    # "nineteen ninety seven" jaise shabdon me likhe saal ko number banao
    words = re.findall(r"[a-z]+", low)
    cent = {"fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
            "nineteen": 19, "twenty": 20, "twentyone": 21}
    tens = {"ninety": 90, "eighty": 80, "seventy": 70, "sixty": 60,
            "fifty": 50, "forty": 40, "thirty": 30, "twenty": 20, "ten": 10,
            "oh": 0, "zero": 0}
    ones = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9}
    for i, w in enumerate(words):
        # "two thousand four" = 2004
        if w in ones and i + 2 < len(words) and words[i + 1] == "thousand":
            nxt = words[i + 2]
            if nxt in ones:
                return 2000 + ones[nxt]
            if nxt in tens:
                val = 2000 + tens[nxt]
                if i + 3 < len(words) and words[i + 3] in ones:
                    val += ones[words[i + 3]]
                return val
        if w in cent and i + 1 < len(words) and (words[i + 1] in tens or words[i + 1] in ones):
            val = cent[w] * 100
            j = i + 1
            if words[j] in tens:
                val += tens[words[j]]
                j += 1
            if j < len(words) and words[j] in ones:
                val += ones[words[j]]
            return val
    return None


def _label_from_say(say: str, fallback: str = "") -> str:
    """Scene ki narration se chhota screen label (saal ke shabd hata kar)."""
    txt = re.sub(r"[.!?].*$", "", say or "")
    txt = re.sub(r"\b(nineteen|twenty|eighteen|seventeen|fifteen)\b|\b(\d{3,4})\b", " ", txt, flags=re.I)
    txt = re.sub(r"\b(ninety|eighty|seventy|sixty|fifty|forty|thirty|ten|oh|seven|six|five|four|three|two|one|nine|eight)\b", " ", txt, flags=re.I)
    txt = re.sub(r"\s+", " ", txt).strip(" ,-")
    words = [w for w in txt.split() if w.lower() not in ("in", "the", "a", "an", "by", "of", "and", "was", "is", "that")]
    out = " ".join(words[:4]).strip()
    return (out or fallback or "Key moment")[:60]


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


PAPER_TEMPLATES = ("title", "draw", "map", "journey", "year", "fact", "quote", "timeline", "points", "big", "end")


def _short(text, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _normalise_paper_scenes(raw: list, topic: str) -> list[dict]:
    """Keep only the paper templates and the fields they need, so a frame never breaks."""
    scenes: list[dict] = []
    for i, sc in enumerate(raw[:9]):
        if not isinstance(sc, dict):
            continue
        say = _clean_say(str(sc.get("say") or ""))
        show = sc.get("show") if isinstance(sc.get("show"), dict) else {}
        t = show.get("t") if show.get("t") in PAPER_TEMPLATES else "big"
        if i == 0:
            t = "title"
        if not say:
            if i == 0:
                say = topic
            else:
                say = ("यही वो बात है जो ज़्यादातर लोग चूक जाते हैं।" if _hindi_mode()
                       else "And that is the part most people miss.")
        clean: dict = {"t": t}
        if show.get("kicker"):
            clean["kicker"] = _short(show["kicker"], 32).upper()
        if t == "title":
            clean["title"] = _short(show.get("title") or topic, 52)
            if show.get("sub"):
                clean["sub"] = _short(show["sub"], 56)
            places = []
            for pl in (show.get("places") or [])[:2]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": _short(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": _short(pl, 20)})
            if places:
                clean["places"] = places
        elif t == "draw":
            asked = show.get("icons") or []
            if isinstance(asked, str):
                asked = [asked]
            icons = [str(n).strip().lower() for n in asked if str(n).strip().lower() in sketch.ICONS][:2]
            if not icons:
                icons = sketch.icons_for(say)
            clean["icons"] = icons or ["book"]
            labels = []
            for lb in (show.get("labels") or [])[:2]:
                if isinstance(lb, str) and lb.strip():
                    labels.append(_short(lb, 22))
            if labels:
                clean["labels"] = labels
            if show.get("title"):
                clean["title"] = _short(show["title"], 34)
            if show.get("caption"):
                clean["caption"] = _short(show["caption"], 34)
        elif t == "map":
            places = []
            for pl in (show.get("places") or [])[:4]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": _short(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": _short(pl, 20)})
            clean["places"] = places or [{"name": _short(topic, 20)}]
            hot = show.get("highlight")
            if isinstance(hot, str):
                hot = [hot]
            if isinstance(hot, list):
                codes = [str(h).strip().upper() for h in hot if re.fullmatch(r"[A-Za-z]{3}", str(h).strip())][:12]
                if codes:
                    clean["highlight"] = codes
            if show.get("caption"):
                clean["caption"] = _short(show["caption"], 34)
        elif t == "journey":
            clean["mode"] = show.get("mode") if show.get("mode") in ("train", "ship", "plane", "caravan") else "train"
            places = []
            for pl in (show.get("places") or [])[:4]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": _short(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": _short(pl, 20)})
            clean["places"] = places or [{"name": "Bombay"}, {"name": "Thane"}]
            if show.get("caption"):
                clean["caption"] = _short(show["caption"], 34)
        elif t == "year":
            yr = show.get("year") or show.get("value")
            clean["year"] = _short(yr or "", 12)
            clean["label"] = _short(show.get("label") or topic, 46)
            if show.get("note"):
                clean["note"] = _short(show["note"], 90)
        elif t == "fact":
            clean["value"] = _short(show.get("value") or "", 10)
            if show.get("suffix"):
                clean["suffix"] = _short(show["suffix"], 8)
            clean["label"] = _short(show.get("label") or topic, 46)
            if show.get("note"):
                clean["note"] = _short(show["note"], 90)
        elif t == "quote":
            clean["text"] = _short(show.get("text") or topic, 90)
            if show.get("by"):
                clean["by"] = _short(show["by"], 34)
        elif t == "timeline":
            events = []
            for ev in (show.get("events") or [])[:4]:
                if isinstance(ev, dict) and (ev.get("when") or ev.get("label")):
                    events.append({"when": _short(ev.get("when"), 10), "label": _short(ev.get("label"), 40)})
            clean["events"] = events or [{"when": "", "label": _short(topic, 40)}]
            if show.get("title"):
                clean["title"] = _short(show["title"], 34)
        elif t == "points":
            items = []
            for it in (show.get("items") or [])[:4]:
                if isinstance(it, dict) and it.get("text"):
                    items.append({"text": _short(it["text"], 38)})
                elif isinstance(it, str) and it.strip():
                    items.append({"text": _short(it, 38)})
            clean["items"] = items or [{"text": _short(topic, 38)}]
            if show.get("title"):
                clean["title"] = _short(show["title"], 34)
        elif t == "big":
            try:
                clean["n"] = int(show.get("n") or (i + 1))
            except (TypeError, ValueError):
                clean["n"] = i + 1
            clean["title"] = _short(show.get("title") or topic, 44)
            if show.get("sub"):
                clean["sub"] = _short(show["sub"], 60)
        elif t == "end":
            clean["title"] = _short(show.get("title") or "Follow for more", 30)
            if show.get("sub"):
                clean["sub"] = _short(show["sub"], 70)
        scenes.append({"say": say, "show": clean})
    if not any(sc["show"].get("t") == "draw" for sc in scenes):
        # no drawing asked for: turn the scene with the most drawable words into one
        best, best_hits = None, 0
        for sc in scenes:
            if sc["show"].get("t") in ("title", "end", "map"):
                continue
            hits = len(sketch.icons_for(sc["say"]))
            if hits > best_hits:
                best, best_hits = sc, hits
        if best is not None and best_hits:
            icons = sketch.icons_for(best["say"])
            best["show"] = {"t": "draw", "kicker": best["show"].get("kicker", "THE PICTURE"),
                            "icons": icons, "labels": [n.replace("_", " ") for n in icons]}
    if not scenes:
        scenes = [{"say": topic, "show": {"t": "title", "title": _short(topic, 50)}}]
    return scenes



# ---------------------------------------------------------------- AI VISUAL DIRECTOR
VISUAL_PROMPT = """You are the VISUAL DIRECTOR of a faceless vertical short video channel (YouTube Shorts + Reels).
The script is already written. For each scene, decide WHICH visual will engage the viewer most.
You answer with ONE JSON object and nothing else.

Topic: {topic}
Style: paper9x16 - aged cream paper, torn cards, pencil drawings that draw themselves live,
real maps drawn on paper, big numbers, one crimson accent. Calm and premium, not loud.

Scenes (in order):
{scenes_list}

For every scene choose exactly one "t" from:
title, draw, map, journey, year, fact, quote, timeline, points, big, end
and the fields that template needs:
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"3-5 WORDS","sub":"short line","places":[{{"name":"Bombay"}},{{"name":"Thane"}}]}}
  (front page par hamesha NAMED map strip lagao: "places" me wo 2 jagah jinse baat shuru hoti hai)
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"2-4 words","icons":["train"],"labels":["steam engine"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train|ship|plane|caravan","places":[{{"name":"Start"}},{{"name":"End"}}],"caption":"Start to End"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1853,"label":"what happened, no digits"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1853","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT MATTERS","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new story every day"}}

DRAW icons (names only, inhi me se chunna - naye auto icons bhi shamil hain): {draw_icons}
BOT ANIMATION PRESETS (in kinds par bot ka apna motion feel laga hai, jaise tez count-up ya bounce): {motion_presets}
Renderer progress ko usi feel se warp karega, isliye fact/timeline/points/year/end me text hamesha chhota rakho.
Old list (reference): ship, sail, anchor, port, coin, money, gem, jar, amphora,
temple, palace, crown, sword, flag, city, factory, train, loco, plane, phone, rocket,
planet, star, sun, mountain, tree, leaf, wheat, elephant, camel, lamp, scroll, book,
hourglass, compass, bridge, well, lighthouse, fire,
person, person_wave, person_run, person_dance, person_point, crowd, cheering, dancing,
singing, flock, bird, horse, lion, snake, fish, bottle, bag, camera, radio, cycle.

ENGAGEMENT RULES (yahi kaam hai tumhara):
1. Har scene ka visual usi scene ki narration se match karna chahiye. Jo cheez boli ja rahi hai,
   wahi dikhni chahiye. "steam engine arrived" -> draw train. "dancing crowd" -> draw dancing.
   "Bombay to Thane" -> journey (map zoom + track + train chalkar jaana).
2. Pehla scene TITLE hai. Uski "places" me wo do jagah do jinse kahani shuru hoti hai,
   taaki front page par NAMED map aaye (sirf dot/pin nahi).
3. Jab narration me SAAL bole to us scene ko "year" banao (digits screen par bade dikhe).
   Jab cheez ek jagah se dusri jagah jaye to "journey" banao.
   Jab insaan/bheed/jaanwar/action aaye to "draw" banao (stick-figure icons).
   Jab roz ki cheez aaye (train, ship, bottle, bag, camera) to "draw" banao, bada diagram.
4. Ek jaisa visual do baar peeche-peeche mat lagao. Kam se kam 1 map/journey, 2 draw,
   1 fact, aur saal ho to 1 year lazimi. Har visual pichhle se alag feel hona chahiye.
5. Har scene me MOTION hoga (renderer progress se animate karta hai), tumhe sirf sahi
   visual chunna hai: fact me number 0 se count-up hoga, timeline ke events ek-ek karke
   aayenge, points ke cards ek-ek karke slide honge, quote ki lines ek-ek karke aayengi,
   big scene me number + title reveal hoga, end me circle banta hai, pin girta hai aur
   FOLLOW stamp lagta hai. Isliye text hamesha chhota rakho: title 2-5 words,
   label 2-4 words, note ek chhoti line. Bada saaf text hi motion me badiya lagta hai.
6. Journey me "mode" sahi do: train ke liye train, jahaz ke liye ship, hawai jahaz ke liye
   plane, oont/karwan ke liye caravan. Map me jab us samay ka border aaj se alag tha to
   "highlight" me un deshon ke ISO3 codes do (jaise IND, PAK, GBR) taaki purana border dikhe.
7. Draw me living chehre: jab log, bheed, cheering, dancing, gaana, daudna, haath hilana
   bole to icons me person_wave, person_run, person_dance, person_point, crowd, cheering,
   dancing, singing, flock, bird use karo (aankhon me dot, chehre par smiley - painting jaisa
   feel). Roz ki cheez aaye (steam engine, ship, bottle, bag, camera) to use bada diagram banao:
   icons me sirf wahi ek bada icon do, doosri chhoti cheez mat milaao.
8. Saal wala scene fact se alag rakho: saal bole to "year" (bada saal + "line opened"),
   ginti/size bole to "fact" (bada number count-up). Timeline tabhi jab 2 se zyada
   events ek saath dikhane hon; points tabhi jab 2-4 zaroori baatein ek-ek karke dikhani hon.
9. Aakhri scene END hai ("Follow for more"), usse pehle wala scene kabhi end jaisa mat banao.

Output EXACTLY:
{{"scenes":[{{"say":"...same sentence...","show":{{...}}}}]}}
"say" har scene me EXACT wahi rakho jo neeche di gayi hai. Sirf "show" badlo.
"""

VISUAL_KEEP = ("title", "draw", "map", "journey", "year", "fact", "quote", "timeline", "points", "big", "end")


# Owner ke past feedback se seekhi hui baatein (channel_lessons.json, git me).
# Ye hardcoded seed hai: jo user ne pehle se bataya, wahi pehle se AI ko pata ho.
_SEED_LESSONS = [
    "Front page par sirf dot/pin nahi: proper NAMED map aana chahiye (Bombay-Thane jaisi 2 jagah, naam ke saath).",
    "Safar ho to poora journey scene: map zoom, track bichhna, phir train track par chalti hui - audio ke saath sync.",
    "Saal ka scene bada saal screen par (jaise 1853), label neeche, line-open jaisa alag animation.",
    "Steam engine bada aur saaf diagram banao: lambi boiler, oonchi chimney, dhuwe ke gol, bade pahije, rod. Chhoti/car-jaisi train na ho.",
    "Log/bheed wale draw me stick-figure painting style: aankhon me dot, chehre par smiley, haath ke poses (wave/cheer/dance) - ye jaan laata hai.",
    "Animation smooth 30fps hona chahiye. Static card + sirf zoom cheap lagta hai.",
    "Har scene ka visual narration se match kare. Jo bola ja raha hai, wahi dikhe (object ho to bada diagram).",
    "Do same visual peeche-peeche na ho. Har scene pichhle se alag feel ho.",
    "Text badiya aur chhota rakho: bada saal/number, 2-5 shabd ka title. Zyada text motion me ganda lagta hai.",
    "Purane samay ke map me us samay ka border dikhao (highlight ISO3 codes se).",
]


def _lesson_block() -> str:
    try:
        items = channel_lessons.load_lessons()
    except Exception:  # noqa: BLE001
        items = []
    seen, rows = set(), []
    for it in items:
        txt = str(it).strip()
        if txt and txt.lower() not in seen:
            seen.add(txt.lower())
            rows.append(txt)
    for txt in _SEED_LESSONS:
        if txt.lower() not in seen:
            rows.append(txt)
    rows = rows[-40:]
    if not rows:
        return ""
    body = "\n".join(f"- {r}" for r in rows)
    return (
        "OWNER KE PAST FEEDBACK SE SEEKHI HUI BAATEIN (har naye video me inka dhyan rakho):\n"
        + body + "\n\n"
    )


DESIGN_PROMPT = """You are the DESIGN IMPROVEMENT AGENT of a faceless vertical short video channel (paper9x16 style).
The owner cannot review every video daily, so YOU must catch weak design yourself.
Read today's video plan. For the NEXT video, decide:
1. DESIGN FIX: kya badalna hai (icon, animation, layout, text size) - ek concrete change.
2. NEW ICON: agar koi cheez (object/animal/person action) sahi se dikh nahi sakti,
   to uska NAAM do (snake_case, jaise "steam_roller" ya "tea_cup") aur ek line me batao
   kaise banana chahiye (shape, parts). Sirf tab jab sach me naya icon chahiye.
3. NEW ANIMATION: agar koi scene type weak hai, to uska naam (snake_case) aur
   ek line me animation kaisa hona chahiye (kya move karega, kab).
Har baat ek line me, kul zyada se zyada 3 baatein. Purani seekh repeat mat karo.
Answer with ONE JSON object only, no markdown:
{{"design_fixes": ["ek line"], "new_icons": [{{"name": "snake_case", "how": "ek line me kaise banao"}}], "new_animations": [{{"name": "snake_case", "how": "ek line me animation kaisa"}}]}}

Topic: {topic}
Video plan:
{plan}

Owner ki seekhein (inhe repeat mat karo, inke aage badho):
{lessons}
"""


def _last_design_plan() -> str:
    try:
        state = channel_lessons.load_state()
    except Exception:  # noqa: BLE001
        return ""
    last = state.get("last_design_plan") or {}
    rows = []
    for f in last.get("design_fixes") or []:
        rows.append(f"design fix diya tha: {f}")
    for it in last.get("new_icons") or []:
        rows.append(f"naya icon manga tha: {it.get('name')} ({it.get('how')})")
    for it in last.get("new_animations") or []:
        rows.append(f"naya animation manga tha: {it.get('name')} ({it.get('how')})")
    return "\n".join(rows)


def _last_design_note() -> str:
    prev = _last_design_plan()
    if not prev:
        return ""
    return (
        "PICHLI BAAR AI NE YE DESIGN SUDHAAR MAANGE THE (inhe is baar dhyan rakho, "
        "khaas karke icon aur animation wale):\n" + prev + "\n\n"
    )


def _design_block() -> str:
    try:
        state = channel_lessons.load_state()
    except Exception:  # noqa: BLE001
        state = {}
    rows = []
    for it in state.get("design_queue") or []:
        if isinstance(it, dict):
            rows.append(f"- icon {it.get('name')}: {it.get('how')}")
    for it in state.get("animation_queue") or []:
        if isinstance(it, dict):
            rows.append(f"- animation {it.get('name')}: {it.get('how')}")
    for n in state.get("built_animations") or []:
        rows.append(f"- animation preset ready: {n} (bot ne banaya, renderer me laga hai)")
    if not rows:
        return ""
    return (
        "DESIGN QUEUE (owner/AI ne pehle maange hue naye icon aur animations - "
        "agar aaj ke scene me ye cheez mile to inka istemaal karo):\n"
        + "\n".join(rows) + "\n\n"
    )


def _record_design_ideas(script: dict, topic: str) -> None:
    """Har video ke baad design agent: design fix + naye icon/animation maang.

    Output channel_lessons.json ke state me save hota hai (design_queue,
    animation_queue, last_design_plan). Director unhe padhta hai. Naye icon
    ka code icon bot (autopost/icon_bot.py) khud banata hai aur test karke
    merge karta hai. Fail ho to skip, video rukti nahi.
    """
    try:
        flat = _all_scenes(script)
        plan = " | ".join(
            f"{(sc.get('show') or {}).get('t', 'scene')}: {(sc.get('say') or '')[:90]}"
            for sc in flat
        ) or "(no scenes)"
        prompt = DESIGN_PROMPT.format(topic=topic, plan=plan, lessons=_lesson_block() or "(none)")
        text = llm.chat_any(prompt)
        data = llm._extract_json(text) or {}
        fixes = [str(x).strip()[:220] for x in ((data.get("design_fixes") or [])[:2]) if str(x).strip()]
        icons = []
        for it in (data.get("new_icons") or [])[:2]:
            if isinstance(it, dict) and str(it.get("name") or "").strip():
                icons.append({"name": str(it["name"]).strip().lower().replace(" ", "_")[:40],
                              "how": str(it.get("how") or "")[:220]})
        anims = []
        for it in (data.get("new_animations") or [])[:2]:
            if isinstance(it, dict) and str(it.get("name") or "").strip():
                anims.append({"name": str(it["name"]).strip().lower().replace(" ", "_")[:40],
                              "how": str(it.get("how") or "")[:220]})
        if fixes or icons or anims:
            channel_lessons.append_state({
                "design_queue": icons,
                "animation_queue": anims,
                "last_design_plan": {"design_fixes": fixes, "new_icons": icons, "new_animations": anims,
                                    "topic": topic, "checked_at": channel_lessons.today_iso()},
            })
            if fixes:
                channel_lessons.append_lessons([f"DESIGN: {f}" for f in fixes])
            print(f"[design] fixes={fixes} icons={[i['name'] for i in icons]} animations={[a['name'] for a in anims]}")
    except Exception as exc:  # noqa: BLE001
        print(f"[design] skip ({exc})")


def _record_day_lessons(script: dict, topic: str) -> None:
    """Video banne ke BAAD ek chhota AI call: aaj ke video se 1-2 nayi seekh nikalo.

    Fail ho to khamoshi se skip. Ye loop hai jo quality ko din-b-din behtar karta hai:
    jo seekha, wo kal ke VISUAL_PROMPT + script prompt me jaayega.
    """
    try:
        flat = _all_scenes(script)
        plan = " | ".join(
            f"{(sc.get('show') or {}).get('t', 'scene')}: {(sc.get('say') or '')[:90]}"
            for sc in flat
        ) or "(no scenes)"
        prompt = (
            "You are the QUALITY COACH of a faceless vertical short video channel.\n"
            "You get ONE video that is about to be published. Read its plan and tell the team "
            "ONE or TWO concrete improvements for the NEXT video, based on the lessons below.\n"
            "Answer with ONE JSON object only, no markdown:\n"
            '{"lessons": ["short concrete lesson", "at most 160 characters each"]}\n\n'
            f"Topic: {topic}\nVideo plan:\n{plan}\n\nLessons so far:\n{_lesson_block() or '(none)'}\n"
            "Rules: har lesson specific ho (kya badlo, kyun). Khali baat mat likho. "
            "Purani lesson repeat mat karo. Zyada se zyada 2 lessons. "
            "Sirf is video ke plan par asal sudhaar batao."
        )
        text = llm.chat_any(prompt)
        data = llm._extract_json(text) or {}
        new = [str(x).strip()[:220] for x in ((data.get("lessons") or [])[:2]) if str(x).strip()]
        if new:
            channel_lessons.append_lessons(new)
            print(f"[lessons] aaj ki seekh jodi: {new}")
    except Exception as exc:  # noqa: BLE001 - seekh na mile to video rukti nahi
        print(f"[lessons] skip ({exc})")


def _direct_visuals(script: dict, topic: str) -> dict:
    """AI ko poora script do, har scene ka visual plan mangao (ek API call).

    Script pehle se bana hua hai; director sirf har scene ka "show" decide
    karta hai. Agar API fail ho, to purana script hi aage chalega - video
    kabhi nahi rukegi.
    """
    scenes_flat = _all_scenes(script)
    if not scenes_flat:
        return script
    lines = []
    for i, sc in enumerate(scenes_flat, 1):
        lines.append(f"{i}. say: {sc.get('say') or ''}")
        cur = (sc.get("show") or {}).get("t", "")
        lines.append(f"   current visual: {cur}")
    prompt = (_lesson_block() + _design_block() + _last_design_note()
              + VISUAL_PROMPT.format(topic=topic, scenes_list="\n".join(lines), motion_presets=", ".join(sorted(motion_presets.AUTO_MOTION)), draw_icons=", ".join(sorted(sketch.ICONS))))
    try:
        data = _dm_chat(prompt)
    except Exception as exc:  # noqa: BLE001
        print(f"[director] visual plan fail ({exc}); purana visual chalega")
        return script
    if not isinstance(data, dict):
        print("[director] jawab dict nahi aya, purana chalega")
        return script
    new_scenes = data.get("scenes") or []
    if not isinstance(new_scenes, list) or len(new_scenes) != len(scenes_flat):
        print(f"[director] plan ka size galat ({len(new_scenes)} vs {len(scenes_flat)}), purana chalega")
        return script
    cleaned = _normalise_paper_scenes(new_scenes, topic)
    if len(cleaned) != len(scenes_flat):
        print(f"[director] normalise ke baad size badla ({len(cleaned)} vs {len(scenes_flat)}), purana chalega")
        return script
    # director ke scenes ki "say" purani wali hi rakho (order/sentence safe)
    for old, new in zip(scenes_flat, cleaned):
        new["say"] = old.get("say") or new.get("say")
    # chapters wali asal jagah me wapas daalo
    flat_new = cleaned
    # _all_scenes asal dicts deta hai; unhi ko update karo
    for old, new in zip(scenes_flat, flat_new):
        old["show"] = new.get("show") or {}
    # title scene ki jagah (places) director deta hai - normalize me title
    # places rakhta hai to theek, warna purani jagah ham script se hi bharte hain
    print(f"[director] visual plan laga: {[ (s.get('show') or {}).get('t') for s in scenes_flat ]}")
    return script

def build_script(topic: str, style: str = "paper9x16", notes: str = "") -> dict:
    """LLM scenes -> Documentary Machine script.json shape."""
    lessons = learn.lessons_for_prompt()
    all_notes = notes
    if lessons:
        all_notes = (all_notes + "\n" + lessons).strip() if all_notes else lessons
    style_lessons = _lesson_block().strip()
    if style_lessons:
        all_notes = (all_notes + "\n" + style_lessons).strip() if all_notes else style_lessons
    if style == "paper9x16":
        prompt = PAPER_PROMPT.format(topic=topic, notes=all_notes or "(none)")
        if not _hindi_mode():
            prompt = _english_script_prompt(prompt)
    elif style == "cartoon9x16":
        # Cartoon trial ke liye: atlas prompt na lage, simple cartoon prompt use karo
        prompt = (
            f"Topic: {topic}\nWrite 6 scenes for a cartoon vertical short. "
            "First hook, last outro with FOLLOW. Output JSON with title, hook, tags, scenes[{say, show{t:hook|scene|stat|steps|outro}}]. "
            "Indian kid-friendly language, simple English/Hinglish."
        )
    else:
        prompt = DM_PROMPT.format(topic=topic, notes=all_notes or "(none)")
    try:
        data = _dm_chat(prompt)
    except Exception as exc:  # noqa: BLE001 - template fallback keeps the channel alive
        print(f"[dm] script LLM failed ({exc}); using safe atlas template scenes")
        data = {
            "title": topic[:60],
            "hook": topic,
            "tags": ["shorts", "india", "history"],
            "scenes": [
                {"say": f"Did you know this story about {topic}?", "show": {"t": "title", "kicker": "A HISTORY IN MAPS", "title": topic[:50], "sub": "The full story", "view": {"lon": 78, "lat": 22, "span": 55}}},
                {"say": "It all began at one place on the map of India.", "show": {"t": "travelPhoto", "photoQuery": "Mumbai skyline", "caption": "Mumbai", "view": {"lon": 78, "lat": 22, "span": 40}, "highlight": [{"iso": ["IND"], "color": "#b8322a", "at": "India"}]}},
                {"say": "It all began at one place on the map of India.", "show": {"t": "map", "view": {"lon": 78, "lat": 22, "span": 40}, "title": "Where it began", "labels": [{"name": "Mumbai", "lon": 72.87, "lat": 19.07, "at": "began"}], "highlight": [{"iso": ["IND"], "color": "#b8322a", "at": "India"}]}},
                {"say": "From there the route spread across the whole country.", "show": {"t": "journey", "mode": "caravan", "title": "The route spreads", "places": [{"name": "Mumbai", "lon": 72.87, "lat": 19.07}, {"name": "Delhi", "lon": 77.2, "lat": 28.61}, {"name": "Kolkata", "lon": 88.36, "lat": 22.57}]}},
            ],
        }
    if style == "paper9x16":
        scenes = _normalise_paper_scenes(data.get("scenes") or [], topic)
        # Guard (sirf Hindi mode me): say me Latin shabd mile to voice glitch
        # karta hai. Ek corrective retry - same prompt + sakht Hindi note.
        bad = [sc for sc in scenes if re.search(r"[A-Za-z]{3,}", sc.get("say") or "")] if _hindi_mode() else []
        if bad:
            print(f"[dm] {len(bad)} say lines me English shabd mile - pure Hindi me retry")
            retry_notes = ((all_notes + "\n") if all_notes else "") + (
                "zaroori: pichli baar 'say' me English/roman shabd aa gaye the. "
                "Is baar har 'say' 100% Devanagari Hindi me - ek bhi Latin letter nahi, "
                "angrezi shabd bhi nahi (voice clone unhe tod deta hai).")
            try:
                data2 = _dm_chat(PAPER_PROMPT.format(topic=topic, notes=retry_notes))
                scenes2 = _normalise_paper_scenes(data2.get("scenes") or [], topic)
                if scenes2 and len([s for s in scenes2
                                    if re.search(r"[A-Za-z]{3,}", s.get("say") or "")]) < len(bad):
                    scenes, data = scenes2, data2
            except Exception as exc:  # noqa: BLE001
                print(f"[dm] Hindi retry fail ({exc}); pehli script hi rahegi")
        if not any(sc["show"].get("t") == "end" for sc in scenes):
            if _hindi_mode():
                scenes.append({"say": "हर दिन एक नई कहानी के लिए फ़ॉलो करें।",
                               "show": {"t": "end", "title": "और कहानियाँ के लिए फ़ॉलो करें",
                                        "sub": "हर दिन एक नई कहानी"}})
            else:
                scenes.append({"say": "Follow for one new story every day.",
                               "show": {"t": "end", "title": "Follow for more",
                                        "sub": "One new story every day."}})
    elif style != "atlas9x16":
        scenes = _normalise_scenes(data.get("scenes") or [], topic)
    else:
        scenes = _normalise_atlas_scenes(data.get("scenes") or [], topic)
    title = re.sub(r"\s+", " ", str(data.get("title") or topic)).strip()[:60] or topic
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()][:8]
    if not tags:
        tags = ["shorts", "india", "history"]
    return {
        "title": title,
        "style": style,
        "voice": "dhvani",
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.3,
        "pause": 0.35,
        "chapterGap": 0.8,
        "youtube": {"title": title, "hook": str(data.get("hook") or topic)[:140], "tags": tags},
        "chapters": [{"title": "Main", "scenes": scenes}],
    }



def _dhvani_scene(text: str, out_wav: Path, speed: float | None = None) -> bool:
    """Dhvani 0.5 clone (Bunty ref). Fail ho to False."""
    try:
        from tts_engine.tts_generator import synth_scene
        return synth_scene(text, out_wav, engine="dhvani", speed=speed)
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] dhvani unavailable ({exc}), backup try hoga")
        return False

def _kitten_scene(text: str, out_wav: Path) -> bool:
    """Kitten TTS (backup). Fail ho to False."""
    try:
        from tts_engine.tts_generator import synth_scene
        return synth_scene(text, out_wav, engine="kitten")
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] kitten unavailable ({exc})")
        return False



def _clean_say_for_job(say: str) -> tuple[str, str]:
    """(emotion, clean text). Pehle tag se emotion, saare emotion tags text se hatao."""
    tag_re = r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]"
    m = re.search(tag_re, say or "")
    emotion = m.group(1).lower() if m else "normal"
    clean = re.sub(r"\s+", " ", re.sub(tag_re, "", say or "")).strip()
    return emotion, clean


def _jobs_for_scenes(scenes: list[dict]) -> list[dict]:
    jobs = []
    for i, sc in enumerate(scenes, 1):
        emotion, clean = _clean_say_for_job(sc.get("say") or "")
        jobs.append({"id": f"{i:03d}", "emotion": emotion, "text": clean})
    return jobs


def _make_sidecar(vout: Path, sid: str, say_clean: str, engine: str) -> bool:
    """voice/<sid>.json + <sid>.txt banao. Renderer yahi padhta hai."""
    wav = vout / f"{sid}.wav"
    if not wav.exists():
        return False
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
        capture_output=True, text=True)
    try:
        dur = float((probe.stdout or "").strip())
    except (ValueError, AttributeError):
        dur = max(1.0, len(say_clean.split()) / 2.2)
    if not dur or dur <= 0:
        dur = max(1.0, len(say_clean.split()) / 2.2)
    try:
        from .tts import _estimate_words
        words = _estimate_words(say_clean, dur)
    except Exception:
        words = []
    data = {"dur": round(dur, 3), "words": words}
    (vout / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")
    (vout / f"{sid}.txt").write_text(f"{engine}|{say_clean}", encoding="utf-8")
    return True



def resume_build(vdir) -> dict:
    """Script + voice folder vdir se Shorts video bana kar ready/ me daalo.
    Long (paper16x9) yahan nahi banti.
    """
    vdir = Path(vdir)
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    style = script.get("style") or "paper9x16"
    slug = vdir.name
    voice_scenes(vdir)
    if style == "paper9x16":
        from . import paper
        paper.build(vdir)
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
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
    }
    (vdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    READY.mkdir(parents=True, exist_ok=True)
    dest = READY / slug
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(vdir, dest, ignore=shutil.ignore_patterns("renders", "renders-preview", ".assemble", "stills", "voice", "cache"))
    print(f"[dm] ready -> {dest}")
    meta["ready_dir"] = str(dest)
    try:
        (dest / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"[dm] ready meta save failed (stage=resume_build slug={slug}): {exc}")
    return meta


def _hindi_mode() -> bool:
    """Hindi script+clone sirf tab jab dono flags ho (locked setup).
    Default ab: English script + edge-tts voice (tez + free)."""
    return (config.language() == "hindi"
            and config.get("VOICE_ENGINE", "edge").lower() == "dhvani")


def _edge_scene(text: str, out_wav: Path, voice: str, rate: str = "+8%") -> list | None:
    """edge-tts se scene banao: real WordBoundary timings ke saath wav.
    Success par words list, fail par None. Dhvani se ~50x tez."""
    import asyncio
    import edge_tts
    mp3 = out_wav.with_suffix(".mp3")

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
        words = []
        with open(mp3, "wb") as fh:
            async for chunk in comm.stream():
                kind = chunk.get("type")
                if kind == "audio":
                    fh.write(chunk["data"])
                elif kind == "WordBoundary":
                    words.append({
                        "w": chunk["text"],
                        "s": round(chunk["offset"] / 10_000_000, 3),
                        "e": round((chunk["offset"] + chunk["duration"]) / 10_000_000, 3),
                    })
        return words

    try:
        words = asyncio.run(run())
        if not mp3.exists() or mp3.stat().st_size < 500 or not words:
            return None
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
                        "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
                       check=True, capture_output=True)
        mp3.unlink(missing_ok=True)
        return words if out_wav.exists() and out_wav.stat().st_size > 1000 else None
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] edge-tts fail: {exc}")
        return None


def voice_engine() -> str:
    """Engine that ``voice_scenes()`` will really use: "edge" or "dhvani".

    One source of truth, so script metadata cannot claim the other engine.
    """
    return "edge" if config.get("VOICE_ENGINE", "edge").lower() == "edge" else "dhvani"


def voice_scenes(vdir: Path) -> None:
    """Voice: default edge-tts (English, free, seconds me). VOICE_ENGINE=dhvani
    + CONTENT_LANGUAGE=hindi ho tabhi Bunty clone (locked setup)."""
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    scenes = _all_scenes(script)
    voice_speed = script.get("speed")
    try:
        voice_speed = float(voice_speed) if voice_speed else None
    except (TypeError, ValueError):
        voice_speed = None
    vout = vdir / "voice"
    vout.mkdir(parents=True, exist_ok=True)
    from .tts import _estimate_words
    def _sidecar(sid: str, say_clean: str, wav: Path, engine: str,
                 words: list | None = None) -> bool:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
            capture_output=True, text=True,
        )
        try:
            dur = float(probe.stdout.strip())
        except ValueError:
            dur = max(1.0, len(say_clean.split()) / 2.2)
        data = {"dur": round(dur, 3),
                "words": words if words is not None else _estimate_words(say_clean, dur)}
        (vout / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")
        (vout / f"{sid}.txt").write_text(f"{engine}|{say_clean}", encoding="utf-8")
        return True
    def _job_for(i: int, sc: dict) -> dict:
        say = sc.get("say") or ""
        m = re.search(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]", say)
        emotion = m.group(1).lower() if m else "normal"
        clean = re.sub(r"\s+", " ", re.sub(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]", "", say)).strip()
        return {"id": f"{i:03d}", "emotion": emotion, "text": clean}
    jobs = []
    for i, sc in enumerate(scenes, 1):
        sid = f"{i:03d}"
        if not ((vout / f"{sid}.wav").exists() and (vout / f"{sid}.json").exists()):
            jobs.append(_job_for(i, sc))
    if not jobs:
        print(f"[voice] sab scenes ready: {len(scenes)}")
        return
    if voice_engine() == "edge":
        ev = config.voice()
        for job in jobs:
            sid = job["id"]
            out_wav = vout / f"{sid}.wav"
            print(f"[voice] {sid} edge-tts ({ev}): {job['text'][:48]}...")
            words = _edge_scene(job["text"], out_wav, ev)
            if words is not None:
                _sidecar(sid, job["text"], out_wav, f"edge:{ev}", words=words)
            else:
                print(f"[voice] {sid} edge-tts fail")
    else:
        for job in jobs:
            sid = job["id"]
            tagged = f"[{job.get('emotion', 'normal').upper()}] " + job["text"]
            out_wav = vout / f"{sid}.wav"
            # Owner feedback: emotion se speed badalne par voice me glitch/cut aata
            # tha. Ab har scene normal Bunty pace par - sirf script.speed.
            print(f"[voice] {sid} Dhvani clone (main): {job['text'][:48]}...")
            if _dhvani_scene(tagged, out_wav, speed=voice_speed):
                _sidecar(sid, job["text"], out_wav, "dhvani-clone")
            elif _kitten_scene(tagged, out_wav):
                print(f"[voice] {sid} Kitten backup chal gaya")
                _sidecar(sid, job["text"], out_wav, "kitten-backup")
            else:
                print(f"[voice] {sid} Dhvani aur Kitten dono fail")
    still = [j["id"] for j in jobs if not (vout / f"{j['id']}.wav").exists()]
    if still:
        raise RuntimeError(
            f"Voice nahi bani scenes {still}: "
            f"engine={config.get('VOICE_ENGINE', 'edge')}. Network/TTS check karo."
        )
    print(f"[voice] scenes ready: {len(scenes)}")

def _run(args: list[str], cwd: Path | None = None) -> None:
    print("[dm] $", " ".join(args))
    env = {**os.environ, "PYTHONUTF8": "1"}
    r = subprocess.run(args, cwd=str(cwd or ROOT), env=env)
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {' '.join(args)}")



def _all_scenes(script: dict) -> list[dict]:
    """script.json ke saare scenes (chapters ke andar ya seedha list).

    List ki copy nahi, asal dicts ki list deta hai taaki badlav asal
    script.json par lage (chapters[0].scenes).
    """
    if isinstance(script.get("scenes"), list):
        return script["scenes"]
    out: list[dict] = []
    for ch in script.get("chapters") or []:
        if isinstance(ch, dict):
            out += [sc for sc in (ch.get("scenes") or []) if isinstance(sc, dict)]
    return out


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
def build(topic: str | None = None, style: str = "") -> dict:
    style = style or config.get("VIDEO_STYLE", "paper9x16")
    # Stage timings: ek hi jagah collect hote hain, meta.json me jaate hain.
    timings = telemetry.PipelineTimings()
    with timings.stage("topic_selection"):
        if not topic:
            topic = research.pick_topic()
    print(f"[dm] topic: {topic}")
    with timings.stage("research"):
        trends = research.fetch_trends(limit=8)
    notes = "; ".join(trends[:5])
    with timings.stage("script_generation"):
        script = build_script(topic, style=style, notes=notes)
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

    try:
        with timings.stage("voice_generation"):
            voice_scenes(vdir)
    except Exception as exc:  # noqa: BLE001 - voice fail par video pending rehti hai
        print(f"[voice] failed (slug={slug}): {type(exc).__name__}: {exc}")
        return {"pending": True, "slug": slug, "vdir": str(vdir),
                "title": script.get("title", slug), "timings": timings.as_dict()}

    with timings.stage("video_render"):
        if style == "paper9x16":
            # Paper-collage renderer: Pillow + ffmpeg, no browser needed.
            from . import paper

            paper.build(vdir)
        else:
            _run(["node", str(STUDIO / "bin" / "plan.mjs"), str(vdir)])
            workers = os.environ.get("RENDER_WORKERS", "4")
            _run(["node", str(STUDIO / "bin" / "render.mjs"), str(vdir), "--size", "1080x1920", "--workers", workers])
            _run(["node", str(STUDIO / "bin" / "assemble.mjs"), str(vdir)])

    video = vdir / f"{slug}.mp4"
    if not video.exists():
        raise RuntimeError(f"final video missing: {video}")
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
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
        "timings": timings.as_dict(),
    }
    (vdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    _pack_started = time.perf_counter()
    READY.mkdir(parents=True, exist_ok=True)
    dest = READY / slug
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(vdir, dest, ignore=shutil.ignore_patterns("renders", "renders-preview", ".assemble", "stills", "voice", "cache"))
    print(f"[dm] ready -> {dest}")
    meta["ready_dir"] = str(dest)
    timings.record("packaging", "ok", time.perf_counter() - _pack_started)
    meta["timings"] = timings.as_dict()
    (vdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def _persist_meta(meta: dict, video: Path) -> None:
    """meta.json ko ready/ aur source folder dono me turant likho.

    Ek platform ka upload hote hi ye chalta hai. Beech me crash ho jaye to bhi
    agla run meta.json dekh kar usi platform ko dobara upload nahi karega.
    """
    slug = meta.get("slug") or ""
    dirs = [Path(meta.get("ready_dir") or meta.get("_ready_dir") or video.parent)]
    if slug:
        dirs.append(VIDEOS / slug)
    seen: set[str] = set()
    for folder in dirs:
        key = str(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "meta.json").write_text(
                json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            print(f"[dm] meta save failed (stage=post slug={slug}): {exc}")


def post(meta: dict, privacy: str | None = None, to_youtube: bool = True, to_instagram: bool = True) -> dict:
    """Upload a built video. Reuses autopost.youtube / autopost.instagram.

    Har platform ka apna status rakha jaata hai:
    - Jo platform pehle upload ho chuka hai, us par dobara upload NAHI hota
      (duplicate se bachne ke liye).
    - Jo fail hua, uska counter badhta hai taaki agle run me wahi platform
      dobara try ho.
    - `youtube_gave_up` / `instagram_gave_up` sirf tab lagta hai jab
      MAX_PLATFORM_ATTEMPTS baar fail ho jaye (jaise token dead) — warna
      ek video hamesha ke liye queue ko rokle rahegi.
    """
    from . import instagram, youtube

    timings = telemetry.PipelineTimings()
    _prep_started = time.perf_counter()
    video = Path(meta["video"])
    # ready/ wali copy hi upload karo (nayi rebuild wahi hoti hai).
    # meta["video"] docmachine source ko dikhata hai; agar dono me farak ho
    # to ready/ wali jeetegi, taaki purani file galti se upload na ho.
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
    title = meta["title"]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    description = f"{meta.get('hook', '')}\n\nMade with free tools."
    caption = meta.get("caption") or f"{meta.get('hook', '')}\n\n{' '.join(meta.get('hashtags', []))}"
    timings.record("upload_preparation", "ok", time.perf_counter() - _prep_started)
    # privacy None = YT_PRIVACY (default private). Galat value API call se pehle pakdo.
    privacy = privacy or config.yt_privacy()
    if to_youtube and privacy not in config.YT_PRIVACY_VALUES:
        raise ValueError(
            f"privacy={privacy!r} is invalid. Use one of: {', '.join(config.YT_PRIVACY_VALUES)}."
        )
    posted = dict(meta.get("posted") or {})
    if to_youtube and not posted.get("youtube"):
        _yt_started = time.perf_counter()
        try:
            posted["youtube"] = youtube.upload(video, title, description, meta.get("tags", []), privacy)
            posted.pop("youtube_error", None)
            timings.record("upload_youtube", "ok", time.perf_counter() - _yt_started,
                           retries=int(posted.get("youtube_fails", 0)))
        except Exception as exc:  # noqa: BLE001
            print(f"[dm][youtube] failed (slug={meta.get('slug')}): {type(exc).__name__}: {exc}")
            posted["youtube_error"] = str(exc)
            fails = int(posted.get("youtube_fails", 0)) + 1
            posted["youtube_fails"] = fails
            timings.record("upload_youtube", "failed", time.perf_counter() - _yt_started,
                           retries=fails, error=exc)
            if fails >= MAX_PLATFORM_ATTEMPTS:
                posted["youtube_gave_up"] = True
                print(f"[dm][youtube] {fails} baar fail — is video ke liye YouTube band")
        finally:
            # YouTube ka id turant disk par, taaki crash ho to duplicate na ho.
            meta["posted"] = posted
            _persist_meta(meta, video)
    if to_instagram and not posted.get("instagram"):
        _ig_started = time.perf_counter()
        try:
            posted["instagram"] = instagram.publish_reel(video, caption)
            posted.pop("instagram_error", None)
            timings.record("upload_instagram", "ok", time.perf_counter() - _ig_started,
                           retries=int(posted.get("instagram_fails", 0)))
        except Exception as exc:  # noqa: BLE001
            print(f"[dm][instagram] failed (slug={meta.get('slug')}): {type(exc).__name__}: {exc}")
            timings.record("upload_instagram", "failed", time.perf_counter() - _ig_started,
                           retries=int(posted.get("instagram_fails", 0)) + 1, error=exc)
            posted["instagram_error"] = str(exc)
            # code 1 (Meta temporary/internal error) par video band mat karo:
            # ye token dead nahi hai, Meta side thodi der baad theek hota hai.
            _transient = "unknown error" in str(exc).lower()
            if not _transient:
                fails = int(posted.get("instagram_fails", 0)) + 1
                posted["instagram_fails"] = fails
                if fails >= MAX_PLATFORM_ATTEMPTS:
                    posted["instagram_gave_up"] = True
                    print(f"[dm][instagram] {fails} baar fail — is video ke liye Instagram band")
            else:
                print("[dm][instagram] transient error, video band nahi hogi — agle run me retry")
        finally:
            # Instagram ka media id turant disk par, taaki crash ho to duplicate na ho.
            meta["posted"] = posted
            _persist_meta(meta, video)
    meta["posted"] = posted
    merged_timings = dict(meta.get("timings") or {})
    merged_timings.update(timings.as_dict())
    meta["timings"] = merged_timings
    _persist_meta(meta, video)
    # Auto-cleanup safety: agar dono platform par upload fail hua to file rakho.
    # Success par scheduler purani video folder hata dega (space saaf rahega).
    return meta
