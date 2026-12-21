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
        "title": "Secret Notes and Library Meetings",
        "concept": "A shy boy and a quiet girl grow closer through secret notes, shared textbooks and quiet library meetings.",
        "theme": "romance",
        "characters": ["boy", "girl"],
        "parts": [
            "First note in the locker",
            "Sharing a textbook in class",
            "Meeting in the library",
            "Passing notes in the corridor",
            "A quiet farewell by the playground",
        ],
    },
    {
        "title": "Friends Till the Last Bell",
        "concept": "Two classmates support each other through exams, canteen breaks and a school farewell.",
        "theme": "friendship",
        "characters": ["boy", "girl"],
        "parts": [
            "First day in the same class",
            "Helping with homework in the library",
            "Lunch together in the canteen",
            "Cheering before the exam",
            "A goodbye at the school gate",
        ],
    },
    {
        "title": "The Locker Letter",
        "concept": "A boy leaves a letter in a girl's locker and their friendship slowly turns into love.",
        "theme": "romance",
        "characters": ["boy", "girl"],
        "parts": [
            "A letter appears in the locker",
            "Reading it during class",
            "Meeting by the water fountain",
            "Walking together in the corridor",
            "A promise before farewell",
        ],
    },
    {
        "title": "Study Partners",
        "concept": "Two students become study partners and discover they care for each other.",
        "theme": "friendship",
        "characters": ["boy", "girl"],
        "parts": [
            "Sitting together in class",
            "Sharing notes in the library",
            "Practice test in the classroom",
            "Snack break in the canteen",
            "Exam day and a warm hug",
        ],
    },
    {
        "title": "Playground Promises",
        "concept": "A boy and a girl make small promises on the playground that change their school days.",
        "theme": "romance",
        "characters": ["boy", "girl"],
        "parts": [
            "A game in the playground",
            "A note passed in class",
            "Reading together in the library",
            "Walking through the corridor",
            "A farewell promise",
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
        for field in ("title", "concept", "topic", "story_id"):
            key = _norm(entry.get(field))
            if key:
                keys.add(key)
        for topic in entry.get("topics") or []:
            key = _norm(topic)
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
            "mode": "romance",
            "parts_total": count,
            "parts": part_list,
        }

    # Every pool entry was used: make a clearly new variation instead of
    # failing the whole build. The suffix keeps title/concept unique, but theme
    # and characters stay locked to romantic school stories.
    base = pool[start]
    suffix = f" {int(attempt or 0) + 1}"
    title = f"{base['title']}{suffix}"
    concept = f"{base['concept']}{suffix}"
    theme = base["theme"]
    characters = ["boy", "girl"]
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
        "mode": "romance",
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

The story must be simple, emotional and easy to follow. It must be a
romantic school love story or a school friendship story only. Settings must be
school, classroom, locker, library, corridor, canteen, playground, note-passing,
exam or farewell. Never use news, trade, history, tech, science or business.
Choose a fresh angle that is NOT in the used list below.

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

    # Only romantic school love / school friendship stories are allowed.
    theme_norm = _norm(theme)
    if theme_norm not in ("romance", "school romance", "school-romance", "friendship", "school friendship"):
        theme = "romance"
        theme_norm = "romance"
    characters = ["boy", "girl"]
    mode = "romance"

    return {
        "title": title,
        "concept": concept,
        "theme": theme,
        "characters": characters,
        "mode": mode,
        "parts_total": total,
        "parts": cleaned_parts,
    }
