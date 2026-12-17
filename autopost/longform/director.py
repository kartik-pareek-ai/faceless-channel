"""Direction of a long video: five chapters, 2-5 minutes, landscape.

A long video is not a stretched Short. It has its own chapter plan, its
own scene counts and pacing, its own visual prompt, and its own render
spec. It shares only low-level helpers with the Shorts system. Runtime
is strict: 120-300 seconds final encoded duration, target 3-4 minutes,
4 scenes per chapter (20 total), each scene one concise 1-2 sentence
narration line sized to that runtime. The word budget is 450-550 words
for the whole script, measured against the real voice rate (about
131 words per minute, run 49421728961).
"""
from __future__ import annotations

import json
import os
import re

from .. import config, language_policy, llm, motion_presets, scene_schema, sketch, voice
from ..director_notes import design_block, last_design_note, lesson_block
from ..scene_schema import LONG_TEMPLATES
from .pacing import LONG_PACING, MAX_SCENES_PER_CHAPTER, MIN_SCENES_PER_CHAPTER

LONG_PROMPT = """Topic: {topic}
Research notes: {notes}
Research rules: use facts only from the research brief in the notes above. Do not invent unsupported dates, numbers, names, places or quotes. Keep disputed facts disputed or leave them out.
Write a 2 to 5 minute LONG DOCUMENTARY in PAPER COLLAGE style (aged cream paper,
torn cards, tape, halftone dots, ink wash, one crimson accent, big condensed type).
Calm and premium, not loud. Landscape YouTube video.
Narration: natural spoken English only. Simple words. One idea per scene.
Tell a full story with turns, not a list of facts.
Structure:
- 5 chapters. Four scenes per chapter. Twenty scenes total.
- Open with the title/hook. Close with the end card.
- Start every chapter after the first with a "big" PART card.
Every scene's "say": 1-2 sentences, 20-24 words. Total script 450-550 words.
Spell out numbers in English; digits are allowed only in value/year fields.
Use only these scene templates, one per scene:
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}],"caption":"Delhi to Jaipur"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened (no digits)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"one short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}
Rules:
- Each chapter should include at least 2 draw scenes, 1 map or journey, and
  1 fact/quote/timeline.
- Do not repeat the same scene type consecutively.
- DRAW icons: {draw_icons}
- LIVING CREATURES: jab narration me logon/bheed/jaanwar/action aaye, draw me
  person_wave, person_run, crowd, flock, bird, horse, elephant, camel, fish, snake lagao.
  Stick figures ke chehre par aankh dot + smile code khud banta hai.
- JOURNEY: jab cheez ek jagah se dusri jagah jati hai to journey scene lagao.
- YEAR: jab saal aaye to year scene, bada saal screen par.
- Keep all text short: titles and labels should be 2-5 words.
- Output exactly one JSON object with no markdown:
{{"title":"under 60 chars","hook":"one sentence","tags":["t1","t2"],
  "chapters":[{{"title":"Chapter 1","scenes":[{{"say":"...","show":{{"t":"title",...}}}}}}]}}
Lessons from earlier videos:
{lessons}"""

CHAPTER_PROMPT = """Topic: {topic}
Research notes: {notes}
Use facts only from this chapter's supported evidence in the research brief. Do not repeat facts used in earlier chapters and do not invent unsupported dates, numbers, names, places or quotes.
Chapter {num} of {total}: "{chapter_title}"
Previous chapters (do NOT repeat): {prev_titles}
Story so far (last lines): {story_so_far}
Write ONLY this chapter: {min_scenes} to {max_scenes} scenes (never fewer than {min_scenes},
never more than {max_scenes}), each 1-2 sentences (20-24 words) IN ENGLISH,
narrator style. Spell out numbers in English; digits are allowed only in value/year fields.
Scene templates (use only these values for t, one per scene):
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}],"caption":"Delhi to Jaipur"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened (no digits)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- compare:  {{"t":"compare","kicker":"SIDE BY SIDE","title":"short title","left":{{"title":"Before","items":[{{"text":"short point"}}]}},"right":{{"title":"After","items":[{{"text":"short point"}}]}}}}
  (only when the narration really contrasts two things: then, now; cost, gain)
- chart:    {{"t":"chart","kicker":"BY THE NUMBERS","title":"short title","unit":"%","bars":[{{"label":"short","value":64}},{{"label":"short","value":41}}]}}
  (only when the narration gives two or more numbers that share a unit; max 5 bars)
- big:      {{"t":"big","n":{num},"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}
Rules:
- Chapter 1 starts with title; only the last chapter ends with end. Start every later
  chapter with a big scene for its new PART.
- Each chapter should include at least 2 draw scenes related to narration,
  1 map/journey, and 1 fact/quote/timeline. Place the drawing first.
- compare aur chart sirf tab jab narration me sach me tulna (do cheezein) ya do se zyada
  aankde hon. Warna wahi purane templates rakho. Har chapter me compare/chart zaroori nahi.
- Ek hi type peeche-peeche mat rakho.
- DRAW icons inhi me se: {draw_icons}
- Jab logon/bheed/jaanwar/action aaye to draw me person_wave, crowd, flock, bird,
  horse, elephant lagao.
- Jab cheez ek jagah se dusri jaye to journey. Jab saal aaye to year scene.
- Keep every on-screen text field short: titles and labels should be 2-5 words.
- Do not add emotion tags; write every narration line in English only.
  Example: "That discovery changed the course of the journey."
- Output EXACTLY ek JSON object, no markdown:
{{"scenes":[{{"say":"...","show":{{...}}}}]}}
Lessons: {lessons}"""

CHAPTER_PLAN = [
]

DEMO_SCRIPT = {
    "title": "Chandrayaan-3: India's Journey to the Moon",
    "hook": "On 23 August 2023, India's Chandrayaan-3 landed near the Moon's south pole.",
    "tags": ["india", "space", "chandrayaan", "isro", "moon"],
    "voice_engine": language_policy.engine(),
    "voice": language_policy.voice(),
    "speed": 0.98,
    "music": "auto",
    "chapters": [
        {"title": "Demo", "scenes": [
            {"say": "On twenty-three August twenty twenty-three, India's Chandrayaan-3 landed near the southern part of the Moon.",
             "show": {"t": "title", "kicker": "CHANDRAYAAN-3", "title": "India on the Moon", "sub": "23 August 2023"}},
            {"say": "The journey was not easy. Landing on the Moon is considered one of the hardest tasks in the world.",
             "show": {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
                      "places": [{"name": "Sriharikota"}, {"name": "Moon"}], "caption": "Earth to Moon"}},
            {"say": "As soon as the lander touched down, a wave of joy swept across the country. Applause rang in every home.",
             "show": {"t": "draw", "kicker": "THE MOMENT", "title": "LANDING",
                      "icons": ["rocket", "moon"], "labels": ["the lander", "the moon"]}},
            {"say": "Follow for another long story every week, made on paper.",
             "show": {"t": "end", "title": "Follow for more", "sub": "One long story every week"}},
        ]},
    ],
}

def long_days() -> set[int]:
    """Exactly one day per week: Wednesday (Python weekday 2).

    Env LONG_DAYS can still narrow the set, but Sunday (6) is never
    added by default and a configured set is clamped to Wednesday only,
    so a stale ``LONG_DAYS=2,6`` in secrets cannot resurrect the old
    twice-a-week schedule.
    """
    if "LONG_DAYS" in os.environ:
        raw = os.environ["LONG_DAYS"].strip()
    else:
        raw = (config.get("LONG_DAYS", "2") or "2").strip()
    if not raw:
        raise ValueError("LONG_DAYS is empty; Wednesday only (2) is allowed")
    days = set()
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit():
            raise ValueError(f"LONG_DAYS={raw!r} has invalid day {part!r}; use 2 (Wednesday) only")
        d = int(part)
        if not 0 <= d <= 6:
            raise ValueError(f"LONG_DAYS={raw!r} has out-of-range day {d}; use 2 (Wednesday) only")
        days.add(d)
    if days != {2}:
        raise ValueError(
            f"LONG_DAYS={raw!r} is invalid: long-form runs Wednesday only (2); "
            "Sunday (6) and other days are not allowed")
    return {2}

def slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:52]
    return slug or "long-video"

def short_title(topic: str) -> str:
    words = re.sub(r"[^A-Za-z ]", " ", topic).split()[:5]
    return " ".join(words).title() or "A True Story"

def _title_card(topic: str) -> dict:
    return {"t": "title", "kicker": "A STORY IN PAPER", "title": short_title(topic),
            "sub": "a true story",
            "places": []}


def _end_card() -> dict:
    return {"t": "end", "title": "Follow for more",
            "sub": "One long story every week"}


def _big_card(n: int, old: dict | None = None) -> dict:
    """A PART card. A usable title from the old card is kept."""
    card = {"t": "big", "n": n, "kicker": "PART",
            "title": "the story continues", "sub": "next turn"}
    title = str((old or {}).get("title") or "").strip()
    if title and (old or {}).get("t") not in ("title", "end"):
        card["title"] = title[:44]
    return card


def apply_chapter_boundaries(chapters: list[dict], topic: str = "",
                             start: int = 0, total: int | None = None) -> list[dict]:
    """Give every chapter its opening and closing card. Only ``show`` changes.

    Chapter 1 opens on the title card; chapters 2-5 open on PART 2 to PART 5.
    Chapters 1-4 close on a PART card that names the NEXT chapter, so chapter 1
    closes on PART 2 and chapter 2 opens on PART 2. The last chapter closes on
    the end card, and it is the only chapter that may show an end card at all.

    ``start`` and ``total`` let one chapter be fixed on its own, like a
    fallback chapter, and still know its place in the video.
    """
    if not chapters:
        return chapters
    total = total or len(chapters)
    final = total - 1
    for offset, ch in enumerate(chapters):
        ci = start + offset
        is_final = ci == final
        scenes = [sc for sc in (ch.get("scenes") or []) if isinstance(sc, dict)]
        if not scenes:
            continue
        for sc in (scenes[0], scenes[-1]):
            sc.setdefault("show", {})
        # A follow card in the middle of the story becomes a part card that
        # announces the next chapter.
        if not is_final:
            for sc in scenes:
                if (sc.get("show") or {}).get("t") == "end":
                    sc["show"] = _big_card(ci + 2)
        want_first = "title" if ci == 0 else "big"
        if scenes[0]["show"].get("t") != want_first:
            scenes[0]["show"] = (_title_card(topic) if ci == 0
                                  else _big_card(ci + 1, scenes[0]["show"]))
        elif want_first == "big":
            scenes[0]["show"]["n"] = ci + 1
        want_last = "end" if is_final else "big"
        if scenes[-1]["show"].get("t") != want_last:
            scenes[-1]["show"] = (_end_card() if is_final
                                   else _big_card(ci + 2, scenes[-1]["show"]))
        elif want_last == "big":
            # The closing card names the next chapter: chapter 1 closes on PART 2.
            scenes[-1]["show"]["n"] = ci + 2
    return chapters


def fallback_chapter_scenes_en(topic: str, ci: int, total_ch: int) -> list[dict]:
    """English mode fallback: LLM fail ho to bhi har chapter alag lines."""
    part = f"part {ci + 1} of {total_ch}"
    says = [
        f"Let's begin. This is {part} of the story of {topic}.",
        f"In those days, everything was different. The challenges were real, and the path was not easy.",
        f"Hold your breath. This is the most emotional turn of {topic} so far.",
        f"Now for the most exciting part. The moment everyone has been waiting for is here.",
        f"The story is moving toward its final stage. What happens here will stay with you.",
        f"Every step of this journey carried risk, effort, and a little bit of luck.",
        f"People gathered from miles around, all eyes fixed on the same place.",
        f"And then it happened — the moment that changed everything we thought we knew.",
        f"Look at what came next. The impact reached far beyond what anyone expected.",
        f"This chapter of {topic} shows how one decision can reshape an entire era.",
        f"The story of {topic} is not finished yet, but its lessons are already clear.",
        f"Follow for one long story every week, drawn on paper.",
    ]
    kinds = ["title", "map", "draw", "fact", "end"]
    shows = {
        "title": {"t": "title", "kicker": "A STORY IN PAPER", "title": short_title(topic),
                  "sub": "a true story", "places": []},
        "map": {"t": "map", "kicker": "ON THE MAP", "places": [{"name": "Delhi"}, {"name": "Mumbai"}],
                "highlight": ["IND"], "caption": "India"},
        "draw": {"t": "draw", "kicker": "THE PICTURE", "title": "the moment",
                 "icons": ["train", "city"], "labels": ["the journey", "the city"]},
        "fact": {"t": "fact", "kicker": "THE NUMBER", "value": str(ci + 1), "suffix": "",
                 "label": "this part of the story"},
        "journey": {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
                    "places": [{"name": "Delhi"}, {"name": "Mumbai"}], "caption": "the route"},
        "year": {"t": "year", "kicker": "THE YEAR", "year": 2024, "label": "the turning point"},
        "quote": {"t": "quote", "kicker": "THE ARGUMENT", "text": "History is made by those who show up.",
                  "by": "the story so far"},
        "timeline": {"t": "timeline", "kicker": "THE TIMELINE", "title": "how it grew",
                     "events": [{"when": "start", "label": "the beginning"},
                                {"when": "now", "label": "today"}]},
        "points": {"t": "points", "kicker": "WHY IT MATTERED", "title": "the stakes",
                   "items": [{"text": "the risk"}, {"text": "the reward"}]},
        "end": {"t": "end", "title": "Follow for more",
                "sub": "One long story every week"},
    }
    out = [{"say": says[k % len(says)], "show": dict(shows[kinds[k % len(kinds)]])}
           for k in range(MIN_SCENES_PER_CHAPTER)]
    return apply_chapter_boundaries([{"title": f"part {ci + 1}", "scenes": out}],
                                    topic, start=ci, total=total_ch)[0]["scenes"]

def en_prompt(text: str) -> str:
    """Return the English-only long-form prompt."""
    return text


def _retry_classification(exc: BaseException | None = None,
                          reason: str = "") -> tuple[str, str]:
    if reason:
        return "invalid_response", reason
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    text = str(exc or "").lower()
    if status == 429 or "429" in text or "rate limit" in text:
        return "rate_limited", "provider_rate_limit"
    if status in {500, 502, 503, 504} or any(
            word in text for word in ("timeout", "timed out", "connection", "temporarily")):
        return "transient", "provider_unavailable"
    return "unknown", "provider_or_response_error"


def bound_chapter(scenes: list[dict], max_scenes: int = MAX_SCENES_PER_CHAPTER) -> list[dict]:
    """Cut a long chapter to the cap, but always keep its closing scene.

    The closing scene carries the next-part card, or the end card in the last
    chapter, so it must never be cut away.
    """
    if len(scenes) <= max_scenes:
        return scenes
    return scenes[:max_scenes - 1] + [scenes[-1]]


def _chapter_checkpoint_key(topic: str, notes: str) -> str:
    import hashlib
    return hashlib.sha256(f"{topic}\n{notes or ''}".encode("utf-8", "replace")).hexdigest()


def _save_chapter_checkpoint(path, topic: str, notes: str, chapters_scenes: list) -> None:
    """Atomically save completed chapters so a rerun resumes, not restarts."""
    from pathlib import Path as _P
    p = _P(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.tmp")
        data = {"topic": topic, "key": _chapter_checkpoint_key(topic, notes),
                "chapters": chapters_scenes}
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except OSError as exc:  # noqa: BLE001 - checkpoint loss must not fail a build
        print(f"[long] checkpoint save failed ({exc})")


def _load_chapter_checkpoint(path, topic: str, notes: str) -> list:
    """Completed chapter scene-lists from a checkpoint for THIS topic+notes,
    else []. Corrupt, stale or wrong-topic checkpoints are ignored."""
    from pathlib import Path as _P
    p = _P(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("key") != _chapter_checkpoint_key(topic, notes):
        return []
    chapters = data.get("chapters")
    if not isinstance(chapters, list):
        return []
    out = []
    for scenes in chapters:
        if not isinstance(scenes, list) or not (MIN_SCENES_PER_CHAPTER <= len(scenes) <= MAX_SCENES_PER_CHAPTER):
            return []
        if not all(isinstance(sc, dict) and str(sc.get("say") or "").strip() for sc in scenes):
            return []
        out.append(scenes)
    return out[:5]


def build_script(topic: str, notes: str = "", checkpoint_path=None) -> dict:
    """Chapter-wise LLM calls: har chapter ek call, 4 scenes each.
    Ek call me 60 scenes unreliable tha (max_tokens 4000 se cut).
    A chapter with fewer than MIN_SCENES_PER_CHAPTER scenes is retried, and a
    chapter with more than MAX_SCENES_PER_CHAPTER scenes is bounded.

    ``checkpoint_path`` (optional Path): after every chapter the partial
    script {topic, notes, chapters_done} is written atomically, so an
    interrupted run can resume the remaining chapters instead of
    regenerating finished ones. A valid checkpoint for the same
    topic+notes is reused (see _load_chapter_checkpoint).
    """
    import time as _time
    _t0 = _time.perf_counter()
    from .. import lessons as channel_lessons
    try:
        lessons = "\n".join(str(x) for x in (channel_lessons.load_state().get("lessons") or [])[-12:])
    except Exception:  # noqa: BLE001
        lessons = ""
    chapters: list[dict] = []
    prev_titles: list[str] = []
    story_lines: list[str] = []
    # Chapter plan topic se derive karo: fixed train-plan har topic par repeat nahi.
    plan_templates = [
        "The beginning: what came before, and why this story started",
        "The middle struggle: problems, money, people, obstacles",
        "The big day: the moment everything changed",
        "The aftermath: what changed after, whose lives",
        "Today: where it stands now, and what comes next",
    ]
    total_ch = len(plan_templates)
    CHAPTER_PLAN_LOCAL = plan_templates
    title_out = topic
    hook_out = topic
    tags_out = ["india", "history", "documentary", "story"]
    # Resume: completed chapters from a checkpoint of the SAME topic+notes
    # are kept. Anything else starts fresh; a stale checkpoint never wins.
    resumed = _load_chapter_checkpoint(checkpoint_path, topic, notes) if checkpoint_path else []
    if resumed:
        print(f"[long] RESUME: {len(resumed)} completed chapters reused from checkpoint")
    for ci, ch_title in enumerate(CHAPTER_PLAN_LOCAL):
        _ch_t0 = _time.perf_counter()
        if ci < len(resumed):
            scenes = resumed[ci]
            chapters.append({"title": ch_title, "scenes": scenes})
            prev_titles.append(ch_title)
            for sc in scenes[-2:]:
                story_lines.append(str(sc.get("say") or "")[:160])
            print(f"[long][stage=script_generation chapter={ci + 1}/{total_ch}] "
                  f"resumed: {len(scenes)} scenes (elapsed {_time.perf_counter() - _t0:.1f}s)", flush=True)
            continue
        prompt = en_prompt(CHAPTER_PROMPT.format(
            topic=topic, notes=notes or "(none)",
            num=ci + 1, total=total_ch, chapter_title=ch_title,
            prev_titles="; ".join(prev_titles) or "(none)",
            story_so_far=" ".join(story_lines[-2:]) or "(start of story)",
            draw_icons=", ".join(sorted(sketch.ICONS)),
            lessons=lessons or "(none)",
            min_scenes=MIN_SCENES_PER_CHAPTER,
            max_scenes=MAX_SCENES_PER_CHAPTER,
        ))
        scenes = []
        for attempt in range(3):
            try:
                print(f"[long][stage=script_generation chapter={ci + 1}/{total_ch} "
                      f"scene=attempt-{attempt + 1}] generating (elapsed {_time.perf_counter() - _t0:.1f}s)", flush=True)
                text = llm.chat_any(prompt)
                data = llm._extract_json(text) or {}
                raw = data.get("scenes") or []
                scenes = normalise_scenes(
                    [sc for sc in raw if isinstance(sc, dict)], topic)
                scenes = bound_chapter(scenes)
                if len(scenes) >= MIN_SCENES_PER_CHAPTER:
                    break
                classification, reason = _retry_classification(
                    reason="too_few_scenes")
                print(json.dumps({
                    "event": "pipeline_retry",
                    "stage": "script_generation",
                    "chapter": ci + 1,
                    "attempt": attempt + 1,
                    "classification": classification,
                    "reason": reason,
                    "scene_count": len(scenes),
                    "retrying": attempt < 2,
                }), flush=True)
                scenes = []
            except Exception as exc:  # noqa: BLE001
                classification, reason = _retry_classification(exc)
                print(json.dumps({
                    "event": "pipeline_retry",
                    "stage": "script_generation",
                    "chapter": ci + 1,
                    "attempt": attempt + 1,
                    "classification": classification,
                    "reason": reason,
                    "error_type": type(exc).__name__,
                    "retrying": attempt < 2,
                }), flush=True)
                scenes = []
            if attempt < 2:
                _time.sleep(2 * (attempt + 1))  # bounded backoff for Groq 429 / transient errors
        if not scenes:
            # LLM 3 attempts fail. Abhi ke liye chapter-wise fallback (har chapter alag).
            # NOTE: fallback har chapter me alag lines deta hai, repeat nahi hoga.
            scenes = fallback_chapter_scenes_en(topic, ci, total_ch)
        chapters.append({"title": ch_title, "scenes": scenes})
        prev_titles.append(ch_title)
        for sc in scenes[-2:]:
            story_lines.append(str(sc.get("say") or "")[:160])
        print(f"[long] chapter {ci+1} ready: {len(scenes)} scenes")
        print(f"[long][stage=script_generation chapter={ci + 1}/{total_ch}] "
              f"done scenes={len(scenes)} chapter_elapsed={_time.perf_counter() - _ch_t0:.1f}s "
              f"total_elapsed={_time.perf_counter() - _t0:.1f}s", flush=True)
        if checkpoint_path:
            _save_chapter_checkpoint(checkpoint_path, topic, notes,
                                     [ch["scenes"] for ch in chapters])
        if ci == 0:
            try:
                ask = ("Reply with ONE JSON only, no markdown: "
                       '{"title":"video title under 60 chars about ' + topic + '",'
                       '"hook":"one sentence hook","tags":["t1","t2"]}')
                t1 = llm._extract_json(llm.chat_any(ask))
                if isinstance(t1, dict) and t1.get("title"):
                    title_out = str(t1["title"]).strip()[:90]
                    hook_out = str(t1.get("hook") or topic).strip()[:200]
                    if t1.get("tags"):
                        tags_out = [str(x).strip() for x in t1["tags"] if str(x).strip()][:8] or tags_out
            except Exception:  # noqa: BLE001
                pass
    # One place enforces the title / part / end cards for every chapter.
    chapters = apply_chapter_boundaries(chapters, topic)
    all_says = [str(sc.get("say") or "").strip() for ch in chapters for sc in ch["scenes"]]
    seen_says = set()
    dups = 0
    for s_line in all_says:
        if s_line[:80] in seen_says:
            dups += 1
        seen_says.add(s_line[:80])
    if dups:
        print(f"[long] WARN: {dups} duplicate say lines script me hain!")
    total_words = sum(len(str(sc.get("say") or "").split()) for ch in chapters for sc in ch["scenes"])
    print(f"[long] script words: {total_words} (target 450-550 for strict 2-5 min)")
    flat = [sc for ch in chapters for sc in ch["scenes"]]
    if not any(sc["show"].get("t") == "end" for sc in flat):
        chapters[-1]["scenes"][-1]["show"] = {"t": "end", "title": "Follow for more",
                                               "sub": "One long story every week"}
    return {
        "title": title_out,
        "hook": hook_out,
        "tags": tags_out,
        "style": "paper16x9",
        **voice_meta(),
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.32,
        "pause": 0.42,
        "pacing": LONG_PACING.as_dict(),
        "chapters": chapters,
        "youtube": {"title": title_out, "hook": hook_out, "tags": tags_out},
    }


def normalise_scenes(raw: list, topic: str) -> list[dict]:
    """Clean chapter scenes with the shared schema, with no 9-scene cap.

    A long chapter has 4 scenes and starts with its own part card, so the
    title card is not forced here.
    """
    return scene_schema.normalise_scenes(raw, topic, limit=None, force_first_title=False,
                                         extra_templates=LONG_TEMPLATES)


def ensure_draw_scenes(script: dict, topic: str) -> dict:
    """Every long chapter needs at least 2 draw scenes (owner rule).

    When a chapter is short on drawings, the most drawable narration lines
    become draw scenes. Nothing else in the chapter changes.
    """
    for ch in script.get("chapters") or []:
        scenes = ch.get("scenes") or []
        n_draw = sum(1 for sc in scenes if (sc.get("show") or {}).get("t") == "draw")
        need = max(0, 2 - n_draw)
        guard = 0
        while need > 0 and guard < 10:
            guard += 1
            best_i, best_n = -1, 0
            for i, sc in enumerate(scenes):
                # Boundary cards are structure, never drawing material.
                if (sc.get("show") or {}).get("t") in ("draw", "title", "big", "end"):
                    continue
                icons = sketch.icons_for((sc.get("say") or "") + " "
                                         + str((sc.get("show") or {}).get("title", "")))
                if len(icons) > best_n:
                    best_i, best_n = i, len(icons)
            if best_i < 0 or best_n == 0:
                break
            sc = scenes[best_i]
            icons = sketch.icons_for((sc.get("say") or "") + " "
                                     + str((sc.get("show") or {}).get("title", "")))
            old_show = sc.get("show") or {}
            sc["show"] = {"t": "draw", "kicker": "DRAWING",
                          "title": old_show.get("title", "") or "",
                          "icons": icons[:2],
                          "labels": [x.replace("_", " ") for x in icons[:2]]}
            print(f"[long] auto-draw in chapter '{ch.get('title')}' icons={icons[:2]}")
            need -= 1
    return script


def direct_visuals(script: dict, topic: str) -> dict:
    """One visual plan per chapter, with its own long-form prompt.

    The narration never changes here, only ``show``. A failed or wrong-size
    answer keeps the visual the chapter already has, so a long build is never
    blocked by the director.
    """
    header = lesson_block() + design_block() + last_design_note()
    for ch in script.get("chapters") or []:
        scenes = ch.get("scenes") or []
        if not scenes:
            continue
        lines = []
        for i, sc in enumerate(scenes, 1):
            lines.append(f"{i}. say: {sc.get('say') or ''}")
            lines.append(f"   current visual: {(sc.get('show') or {}).get('t', '')}")
        prompt = header + VISUAL_PROMPT.format(
            topic=topic, chapter=str(ch.get("title") or ""),
            scenes_list="\n".join(lines),
            motion_presets=", ".join(sorted(motion_presets.AUTO_MOTION)),
            draw_icons=", ".join(sorted(sketch.ICONS)))
        applied = False
        for _attempt in range(2):
            try:
                data = llm.chat_json(prompt)
            except Exception as exc:  # noqa: BLE001
                print(f"[long-director] chapter '{ch.get('title')}' failed ({exc})")
                break
            if not isinstance(data, dict):
                continue
            raw = data.get("scenes") or []
            if not isinstance(raw, list) or len(raw) != len(scenes):
                continue
            cleaned = normalise_scenes(raw, topic)
            if len(cleaned) != len(scenes):
                continue
            # The chapter's opening and closing cards are structure. The
            # visual director may only change the scenes in between.
            first = dict(scenes[0].get("show") or {})
            last = dict(scenes[-1].get("show") or {})
            for old, new in zip(scenes, cleaned):
                old["show"] = new.get("show") or {}
            if first.get("t") in ("title", "big"):
                scenes[0]["show"] = first
            if last.get("t") in ("big", "end"):
                scenes[-1]["show"] = last
            print(f"[long-director] '{ch.get('title')}' plan applied ({len(scenes)} scenes)")
            applied = True
            break
        if not applied:
            print(f"[long-director] '{ch.get('title')}' keeps its current visuals")
    return script


def voice_meta() -> dict:
    """Engine and voice that the shared voice module will really use."""
    from .. import language_policy

    engine = language_policy.engine()
    return {"voice_engine": engine, "voice": language_policy.voice()}


VISUAL_PROMPT = """You are the VISUAL DIRECTOR of a faceless LANDSCAPE documentary channel.
These are YouTube long videos: 1920x1080, 2-5 minutes, five chapters of a true story.
The narration is already written for this chapter. For every scene decide WHICH visual
holds a viewer for about 10-17 seconds of calm documentary, and answer with ONE JSON object only.

Topic: {topic}
Chapter: {chapter}
Style: paper9x16 - aged cream paper, torn cards, pencil drawings that draw themselves,
real maps on paper, big numbers, one crimson accent. Calm and premium, never loud.

Scenes of this chapter, in order:
{scenes_list}

For every scene choose exactly one "t" from:
title, draw, map, journey, year, fact, quote, timeline, points, big, end
and only the fields that template needs:
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"3-5 WORDS","sub":"short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"2-4 words","icons":["train"],"labels":["steam engine"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train|ship|plane|caravan","places":[{{"name":"Start"}},{{"name":"End"}}],"caption":"Start to End"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened, no digits"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT MATTERS","title":"short title","items":[{{"text":"short point"}}]}}
- compare:  {{"t":"compare","kicker":"SIDE BY SIDE","title":"short title","left":{{"title":"Before","items":[{{"text":"short point"}}]}},"right":{{"title":"After","items":[{{"text":"short point"}}]}}}}
- chart:    {{"t":"chart","kicker":"BY THE NUMBERS","title":"short title","unit":"%","bars":[{{"label":"short","value":64}},{{"label":"short","value":41}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}

Use compare only when the narration really sets two things against each other. Use chart only
when the narration gives two or more numbers with the same unit, at most five bars.

OPTIONAL VISUAL INTENT (add it only when it genuinely helps, never required):
- "layout": title, part, cards, timeline, stat, quote, map, journey, draw, year, compare, bars, end
- "focus": [x, y] from 0 to 1, where the viewer's eye should land in the frame
- "motion": "pan", "zoom" or "still"
- "transition": {{"name": "fade|dissolve|wipeleft|wiperight|slideleft|circleopen", "seconds": 0.42}}
Put these keys inside "show", next to "t". Never change "say".

DRAW icons (pick from these names only): {draw_icons}
BOT ANIMATION PRESETS (the renderer warps progress with these feels): {motion_presets}

LONG-FORM RULES (different from a short):
1. A long video is watched over minutes, so variety beats speed. Never repeat the same
   template twice in a row. Each chapter needs at least 2 draw scenes, 1 map or journey,
   and 1 fact, quote or timeline.
2. Match the narration. The thing being spoken about is the thing on screen. People,
   crowds, animals and actions become stick-figure draw scenes; objects become one big
   clear diagram; a change of place becomes a journey.
3. Keep the chapter's own opening and closing scenes as they are: a chapter starts with
   its part card and the video ends on the end card. Do not turn them into a title card.
4. Every year that is spoken becomes a year scene. Every distance or number becomes a
   fact, not a sentence on screen.
5. Text stays short: title 2-5 words, label 2-4 words, note one short line. Big clear
   text is what reads well at 1080p across a room.
6. Historical borders: give "highlight" the ISO3 codes of the land that mattered then.

Output EXACTLY:
{{"scenes":[{{"say":"...same sentence...","show":{{...}}}}]}}
Keep the "say" of every scene EXACTLY as given. Change only "show".
"""
LONG_VISUAL_KEEP = ("title", "draw", "map", "journey", "year", "fact", "quote",
                    "timeline", "points", "big", "end")
