"""Central English-only policy for all generated video content.

Every prompt, fallback line, caption, title, description, hashtag and
on-screen label produced by Shorts and Long-form must be English.
This module is the single source of that rule:

- ``SYSTEM_RULE`` / ``prompt_rule()`` text goes into generation prompts.
- ``voice()`` returns the English Kokoro voice (af_heart); Edge TTS is the
  emergency fallback when ``VOICE_ENGINE=edge`` is set.
- ``engine()`` returns ``"kokoro"`` by default, or ``"edge"`` for the
  emergency fallback.
- ``find_non_english()`` validates generated text before it is published:
  it flags sentences in a non-Latin script (Devanagari etc.) but allows
  Latin-script proper nouns, place names, brand names, URLs and
  technical terms, so valid English content is never rejected for them.
"""
from __future__ import annotations

import re

LANGUAGE_NAME = "english"
VOICE_NAME = "af_heart"
EDGE_VOICE_NAME = "en-IN-PrabhatNeural"
ENGINE_NAME = "kokoro"

SYSTEM_RULE = (
    "LANGUAGE RULE (highest priority): write every value — narration, "
    "hooks, titles, captions, descriptions, hashtags and on-screen text — "
    "in English only. No Hindi, no Hinglish, no other language, even if "
    "the topic names Indian people or places: names stay as proper nouns "
    "inside English sentences."
)

# Any non-Latin Unicode script block (Devanagari U+0900-097F, Bengali,
# Arabic, Cyrillic, CJK, Hangul, etc. via the broad ranges below).
_NON_LATIN = re.compile(
    "[\u0900-\u097F\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF\u0B00-\u0B7F"
    "\u0B80-\u0BFF\u0C00-\u0C7F\u0C80-\u0CFF\u0D00-\u0D7F\u0D80-\u0DFF"
    "\u0E00-\u0E7F\u0E80-\u0EFF\u0F00-\u0FFF\u1000-\u109F\u10A0-\u10FF"
    "\u1100-\u11FF\u1200-\u137F\u1780-\u17FF\u1800-\u18AF\u1E00-\u1EFF"
    "\u0400-\u04FF\u0500-\u052F\u0590-\u05FF\u0600-\u06FF\u0750-\u077F"
    "\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\u3040-\u309F\u30A0-\u30FF"
    "\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uFF66-\uFF9D]"
)


def is_english_only() -> bool:
    return True


def engine() -> str:
    """Default is free Kokoro TTS; edge is only the emergency fallback."""
    from . import config

    if (config.get("VOICE_ENGINE") or "").strip().lower() == "edge":
        return "edge"
    return ENGINE_NAME


def voice() -> str:
    """The one English production voice. Language settings never change it."""
    return EDGE_VOICE_NAME if engine() == "edge" else VOICE_NAME


def prompt_rule() -> str:
    return SYSTEM_RULE


def find_non_english(value: object) -> list[str]:
    """Return flagged fragments (non-Latin script runs) in ``value``.

    Latin-script text — including Indian proper nouns written in Latin
    letters, brand names, technical terms and URLs — is never flagged.
    """
    if not isinstance(value, str):
        return []
    return [m.group(0) for m in _NON_LATIN.finditer(value)]


def is_valid_english_text(value: object) -> bool:
    return not find_non_english(value)


def _walk(value, path=""):
    if isinstance(value, str):
        bad = find_non_english(value)
        if bad:
            yield (path or "$", value[:120])
    elif isinstance(value, dict):
        for key, item in value.items():
            if str(key) in IGNORED_KEYS:
                continue
            yield from _walk(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            yield from _walk(item, f"{path}[{i}]")


# Internal evidence, never spoken, shown or published. Wikipedia source
# dumps carry language menus (native script names), which flagged every
# Long build whose research ran (run 49427198288: 11 hits, all inside
# research.sources[*].text, published content clean). The keys below are
# skipped wherever they appear; everything else is still fully checked,
# including narration, titles, hooks, tags and on-screen text.
IGNORED_KEYS = frozenset({"research"})


def violations_in(obj: object) -> list[tuple[str, str]]:
    """All (path, sample) pairs in a nested script/meta object that
    contain non-English (non-Latin script) text in keys that are
    published or shown. The "research" evidence block is skipped (see
    IGNORED_KEYS)."""
    return list(_walk(obj))


def assert_english_only(obj: object, what: str = "generated content") -> None:
    """Raise ValueError if any generated text is not English.

    Callers choose the handling: builders may fall back to a safe English
    line, and the publish gate treats a violation as a block.
    """
    bad = violations_in(obj)
    if bad:
        where = ", ".join(path for path, _ in bad[:5])
        raise ValueError(
            f"{what} is not English-only ({where}): "
            f"{bad[0][1]!r} contains non-English script text"
        )
