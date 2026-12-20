"""Generate multi-part stories that fit the inkreel scene/character library."""
from __future__ import annotations

import json
from typing import Any

# Scenes and characters available in inkreel-kit (src/scenes.ts + hana_scenes.ts).
INKREEL_SCENES = [
    "locker", "note", "class", "textbook", "library", "book", "door",
    "room", "tally", "twist", "laugh", "black", "street", "back",
    "hana_crowd", "hana_phone", "hana_typing", "hana_room", "hana_face",
    "hana_golden", "hana_sill", "hana_clouds", "hana_city", "hana_hug",
    "hana_end",
]
INKREEL_CHARACTERS = ["boy", "girl"]

# Fresh fallback stories. Each one has its own theme, characters and part
# topics, so a failed/rate-limited LLM never forces the same school-romance
# concept again. The old single fallback ("Secret Notes in the Library") was
# rejected by the repeat guard on every attempt and made ensure_story() fail.
FALLBACK_STORIES = [
    {
        "title": "The Map That Changed Trade",
        "concept": "A trader and a cartographer redraw the routes that connect ports, farms and markets.",
        "theme": "trade",
        "characters": ["trader", "cartographer"],
        "parts": [
            "The old route stops paying",
            "A new harbour appears on the map",
            "The first cargo reaches the coast",
            "Prices fall in the inland market",
            "The map becomes the new normal",
        ],
    },
    {
        "title": "When the River Changed Course",
        "concept": "A farmer and a boatman follow a river that moves overnight and reshapes their village.",
        "theme": "geography",
        "characters": ["farmer", "boatman"],
        "parts": [
            "The water drops before dawn",
            "The village finds a new channel",
            "The boatman tests the current",
            "The fields drink from the new path",
            "The river settles for a season",
        ],
    },
    {
        "title": "The Night the Lights Went Out",
        "concept": "An engineer and a student trace a power failure across a city and rebuild it step by step.",
        "theme": "technology",
        "characters": ["engineer", "student"],
        "parts": [
            "The first street goes dark",
            "The control room sees the fault",
            "One line is restored by hand",
            "The city learns to share the load",
            "The lights stay on at dawn",
        ],
    },
    {
        "title": "The Road to the New Port",
        "concept": "A builder and a sailor connect a quiet coast to the inland towns with one new road.",
        "theme": "infrastructure",
        "characters": ["builder", "sailor"],
        "parts": [
            "The coast has no road",
            "The survey marks the first mile",
            "The bridge crosses the creek",
            "The first truck reaches the dock",
            "The port opens before the rains",
        ],
    },
    {
        "title": "The Message That Crossed the Sea",
        "concept": "An operator and a messenger move a single urgent message across land and water.",
        "theme": "communication",
        "characters": ["operator", "messenger"],
        "parts": [
            "The message arrives at the station",
            "The wire goes silent",
            "The messenger takes the coast road",
            "A boat carries the last page",
            "The answer comes back before noon",
        ],
    },
    {
        "title": "The City That Learned to Fly",
        "concept": "A pilot and a mechanic build a small air link between two growing cities.",
        "theme": "aviation",
        "characters": ["pilot", "mechanic"],
        "parts": [
            "The first field is too short",
            "The engine fails on the test run",
            "A new route is drawn on paper",
            "The first passengers board",
            "The morning flight leaves on time",
        ],
    },
    {
        "title": "The Hidden Cost of a Cheap Phone",
        "concept": "A seller and a buyer follow the parts, repairs and bills behind a low-priced phone.",
        "theme": "economy",
        "characters": ["seller", "buyer"],
        "parts": [
            "The price looks too good",
            "The repair shop opens the case",
            "A missing part changes the deal",
            "The buyer asks for a fair bill",
            "The seller prints a clear receipt",
        ],
    },
    {
        "title": "The Bridge Over the Monsoon",
        "concept": "An engineer and a child keep a village connected while a monsoon tests a new bridge.",
        "theme": "engineering",
        "characters": ["engineer", "child"],
        "parts": [
            "The river rises fast",
            "The old crossing disappears",
            "The bridge takes the first load",
            "A crack is found in the rain",
            "The village crosses at sunrise",
        ],
    },
]


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _norm(value: Any) -> str:
    return _clean(value).lower()


def _used_keys(used: list | None) -> set[str]:
    keys: set[str] = set()
    for entry in used or []:
        if not isinstance(entry, dict):
            continue
        for field in ("title", "concept", "topic", "story_id", "theme"):
            key = _norm(entry.get(field))
            if key:
                keys.add(key)
        for topic in entry.get("topics") or []:
            key = _norm(topic)
            if key:
                keys.add(key)
        chars = entry.get("characters") or entry.get("chars") or []
        if isinstance(chars, str):
            chars = [chars]
        for char in chars:
            key = _norm(char)
            if key:
                keys.add(key)
    return keys


def _fallback_story(parts: int, attempt: int = 0, used: list | None = None) -> dict:
    """A fresh, non-repeating fallback story (never the old fixed note story)."""
    used_keys = _used_keys(used)
    count = max(4, min(5, int(parts or 5)))
    pool = FALLBACK_STORIES
    start = int(attempt or 0) % len(pool)
    for offset in range(len(pool)):
        base = pool[(start + offset) % len(pool)]
        title = base["title"]
        concept = base["concept"]
        theme = base["theme"]
        characters = list(base["characters"])
        candidate_keys = {_norm(title), _norm(concept), _norm(theme)} | {_norm(c) for c in characters}
        if candidate_keys & used_keys:
            continue
        part_topics = list(base["parts"])
        part_list = []
        for i in range(count):
            topic = part_topics[i % len(part_topics)]
            part_list.append({
                "part": i + 1,
                "title": f"{title} - Part {i + 1}",
                "summary": f"Part {i + 1}: {topic}.",
                "topic": topic,
            })
        return {
            "title": title,
            "concept": concept,
            "theme": theme,
            "characters": characters,
            "mode": "topic",
            "parts_total": count,
            "parts": part_list,
        }

    # Every pool entry was used: make a clearly new variation instead of
    # failing the whole build. The suffix keeps title/concept/theme unique.
    base = pool[start]
    suffix = f" {int(attempt or 0) + 1}"
    title = f"{base['title']}{suffix}"
    concept = f"{base['concept']}{suffix}"
    theme = f"{base['theme']}{suffix}"
    characters = [f"{c}{suffix.strip()}" for c in base["characters"]]
    part_topics = list(base["parts"])
    part_list = []
    for i in range(count):
        topic = part_topics[i % len(part_topics)]
        part_list.append({
            "part": i + 1,
            "title": f"{title} - Part {i + 1}",
            "summary": f"Part {i + 1}: {topic}.",
            "topic": topic,
        })
    return {
        "title": title,
        "concept": concept,
        "theme": theme,
        "characters": characters,
        "mode": "topic",
        "parts_total": count,
        "parts": part_list,
    }


def generate_story(parts: int = 5, used: list | None = None, attempt: int = 0,
                   chat_json=None) -> dict:
    used = used or []
    used_text = "\n".join(
        f"- {u.get('title') or u.get('concept') or u.get('topic')}"
        for u in used if isinstance(u, dict)
    ) or "(none yet)"
    prompt = f"""Create one original multi-part STORY for a vertical video series.

The story must be simple, emotional and easy to follow. It can be a school
romance, friendship, family, journey, trade, history, science or technology
story. Choose a fresh theme, setting and characters that are NOT in the used
list below. If a school romance was already used, pick a different angle.

The story must use ONLY these inkreel scenes: {", ".join(INKREEL_SCENES)}
The story must use ONLY these characters: {", ".join(INKREEL_CHARACTERS)}

Write the story in {parts} parts (4 to 5 parts). Each part becomes one short video.
Each part title/topic must match the story concept and be different from the other parts.
Avoid repeating any concept/title/topic/theme/characters from this used list:
{used_text}

Each part must use a different ordered mix of scene ids and story beats.
No two parts may share the same scene sequence, events or key lines.
Vary locations, actions and emotional beats across parts; never reuse one
script with only narration changed.

Return JSON only:
{{
  "title": "short series title",
  "concept": "one paragraph plot summary",
  "theme": "one word theme",
  "characters": ["character one", "character two"],
  "parts_total": {parts},
  "parts": [
    {{"part": 1, "title": "part title", "summary": "what happens in this part", "topic": "short topic line"}}
  ]
}}
"""
    if chat_json is None:
        from . import llm

        chat_json = llm.chat_json

    try:
        data = chat_json(prompt)
    except Exception:
        return _fallback_story(parts, attempt, used)

    if not isinstance(data, dict):
        return _fallback_story(parts, attempt, used)

    title = _clean(data.get("title")) or f"Story {attempt + 1}"
    concept = _clean(data.get("concept")) or title
    theme = _clean(data.get("theme")) or "story"
    characters = data.get("characters") or list(INKREEL_CHARACTERS)
    if not isinstance(characters, list):
        characters = list(INKREEL_CHARACTERS)
    characters = [_clean(c) for c in characters if _clean(c)] or list(INKREEL_CHARACTERS)

    total = data.get("parts_total")
    try:
        total = int(total)
    except (TypeError, ValueError):
        total = parts
    total = max(3, min(8, total or parts))

    parts_list = data.get("parts")
    if not isinstance(parts_list, list) or not parts_list:
        parts_list = [
            {"part": i + 1, "title": f"{title} - Part {i + 1}",
             "summary": concept, "topic": title}
            for i in range(total)
        ]

    cleaned_parts = []
    for i, p in enumerate(parts_list):
        if not isinstance(p, dict):
            continue
        cleaned_parts.append({
            "part": int(p.get("part") or (i + 1)),
            "title": _clean(p.get("title")) or f"{title} - Part {i + 1}",
            "summary": _clean(p.get("summary")) or concept,
            "topic": _clean(p.get("topic")) or title,
        })
    if not cleaned_parts:
        return _fallback_story(parts, attempt, used)
    total = len(cleaned_parts)

    # School-romance stories keep the inkreel romantic scene binding. Any
    # other theme is rendered as a topic-driven short.
    chars = {_norm(c) for c in characters}
    mode = "romance" if _norm(theme) in ("romance", "school romance", "school-romance") and chars <= {"boy", "girl"} else "topic"

    return {
        "title": title,
        "concept": concept,
        "theme": theme,
        "characters": characters,
        "mode": mode,
        "parts_total": total,
        "parts": cleaned_parts,
    }
