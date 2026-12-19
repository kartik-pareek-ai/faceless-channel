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


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _fallback_story(parts: int, attempt: int = 0) -> dict:
    suffix = f" {attempt + 1}" if attempt else ""
    title = f"Secret Notes in the Library{suffix}"
    concept = (
        f"A shy boy and a warm-hearted girl exchange secret notes across a school year, "
        f"learning to speak up and fall in love{suffix}."
    )
    part_count = max(4, min(5, parts))
    part_list = []
    for i in range(1, part_count + 1):
        part_list.append({
            "part": i,
            "title": f"{title} - Part {i}",
            "summary": f"Part {i} of the story about speaking up.",
            "topic": f"{title} part {i} of {part_count}",
        })
    return {
        "title": title,
        "concept": concept,
        "theme": "friendship",
        "characters": list(INKREEL_CHARACTERS),
        "parts_total": part_count,
        "parts": part_list,
    }


def generate_story(parts: int = 5, used: list | None = None, attempt: int = 0,
                   chat_json=None) -> dict:
    used = used or []
    used_text = "\n".join(
        f"- {u.get('title') or u.get('concept') or u.get('topic')}" for u in used if isinstance(u, dict)
    ) or "(none yet)"
    prompt = f"""Create one original multi-part ROMANTIC SCHOOL LOVE STORY for a vertical video series.

The story must be a simple, emotional romantic school love story: a boy and a girl meet at school,
exchange notes, share books and moments in classroom, library and street. No mystery, no mansion,
no global race, no random plot. Simple English.

The story must use ONLY these inkreel scenes: {", ".join(INKREEL_SCENES)}
The story must use ONLY these characters: {", ".join(INKREEL_CHARACTERS)}

Write the story in {parts} parts (4 to 5 parts). Each part becomes one short video.
Each part title/topic must sound romantic and school-related (notes, books, classroom, library, street).
Avoid repeating any concept/title/theme/characters from this used list:
{used_text}

Each part must use a different ordered mix of scene ids and story beats.
No two parts may share the same scene sequence, events or key lines.
Vary locations, actions and emotional beats across parts; never reuse one
script with only narration changed.

Return JSON only:
{{
  "title": "short romantic series title",
  "concept": "one paragraph plot summary",
  "theme": "romance",
  "characters": ["boy", "girl"],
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
        return _fallback_story(parts, attempt)

    if not isinstance(data, dict):
        return _fallback_story(parts, attempt)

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
        return _fallback_story(parts, attempt)
    total = len(cleaned_parts)

    return {
        "title": title,
        "concept": concept,
        "theme": theme,
        "characters": characters,
        "parts_total": total,
        "parts": cleaned_parts,
    }