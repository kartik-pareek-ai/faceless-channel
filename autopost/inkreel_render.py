"""Render one faceless short with the inkreel kit.

The kit lives under ``inkreel-kit/`` and draws its own ink-handwriting text,
so no separate caption/subtitle overlay is added here. Voice wavs produced by
``autopost.edge_voice`` are attached to the story lines.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import config

ROOT = config.ROOT
KIT_DIR = ROOT / "inkreel-kit"
SCENE_IDS = [
    "locker", "note", "class", "textbook", "library", "book", "door",
    "room", "tally", "twist", "laugh", "black", "street", "back",
    "hana_crowd", "hana_phone", "hana_typing", "hana_room", "hana_face",
    "hana_golden", "hana_sill", "hana_clouds", "hana_city", "hana_hug",
    "hana_end",
]

# Romantic school love story scenes the LLM may bind to (subset of SCENE_IDS).
ROMANTIC_SCENES = [
    "locker", "note", "class", "textbook", "library", "book", "door",
    "room", "laugh", "street",
]
ROMANTIC_SCENE_DESCRIPTIONS = {
    "locker": "a boy opens his locker and a folded note falls out",
    "note": "the note opens, revealing her handwriting",
    "class": "classroom: boy and girl sit apart, he sinks, she writes",
    "textbook": "open textbook page with her taped note",
    "library": "library at 4 PM, clock, shelves, he waits",
    "book": "open book with her sticky note",
    "door": "music room door opens",
    "room": "music room, girl on the window seat",
    "laugh": "both laughing together",
    "street": "next morning walk to school, he runs to catch up",
}
MUSIC_BED = ROOT / "assets" / "music_bed.wav"


def _scenes(script: dict) -> list[dict]:
    chapters = script.get("chapters") or []
    out: list[dict] = []
    for ch in chapters:
        for sc in ch.get("scenes") or []:
            out.append(sc)
    if not out and isinstance(script.get("scenes"), list):
        out = list(script["scenes"])
    return out


def _say(sc: dict) -> str:
    for key in ("say", "text", "line", "narration"):
        value = sc.get(key)
        if value:
            return str(value).strip()
    return ""


def build_story_py(vdir: Path, script: dict) -> Path:
    scenes = _scenes(script)
    lines: list[str] = []
    lines.append("# Auto-generated inkreel story from faceless script.json")
    lines.append("TITLE = " + repr(str(script.get("title") or vdir.name)))
    lines.append("TERMS = []")
    lines.append("COVER = " + repr(str(script.get("hook") or script.get("title") or vdir.name)))
    lines.append("")
    for i, sc in enumerate(scenes, 1):
        sid = sc.get("scene") if isinstance(sc, dict) else None
        if sid not in ROMANTIC_SCENES:
            sid = SCENE_IDS[(i - 1) % len(SCENE_IDS)]
        text_value = _say(sc)
        if not text_value:
            continue
        quote = sc.get("quote") if isinstance(sc, dict) else None
        voice_path = (vdir / "voice" / f"{i:03d}.wav").resolve()
        px = 96 if i == 1 else 72
        role = "hook" if i == 1 else None
        lines.append(f'start_scene("{sid}", "scene {i}")')
        # If the scene carries a written quote (note/book/page/phone), draw it
        # on the in-world surface with hand=True so noteLines/pageLines pick it
        # up verbatim. keep=True so scene timing follows the voice, not the quote.
        if quote:
            if isinstance(quote, list):
                q_lines = [str(q).strip() for q in quote if str(q).strip()]
            else:
                q_lines = [ln.strip() for ln in str(quote).split("\n") if ln.strip()]
            # keep each line short so it fits on the note/page surface
            wrapped = []
            for ln in q_lines:
                words = ln.split()
                if len(words) <= 2:
                    wrapped.append(ln)
                else:
                    for i in range(0, len(words), 2):
                        wrapped.append(" ".join(words[i:i+2]))
            q_lines = wrapped
            if q_lines:
                q_text = "\n".join(q_lines)
                lines.append(f'text("q{i}", {q_text!r}, 76, hand=True, keep=True, lines={q_lines!r})')
        if role:
            lines.append(f'text("t{i}", {text_value!r}, {px}, role="hook", voice={str(voice_path)!r})')
        else:
            lines.append(f'text("t{i}", {text_value!r}, {px}, voice={str(voice_path)!r})')
        lines.append("")
    # make sure the timeline ends cleanly
    lines.append(f"# total scenes: {len(scenes)}")
    story_path = vdir / "inkreel_story.py"
    story_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return story_path


def build(vdir: Path) -> Path:
    vdir = Path(vdir).resolve()
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))

    # Voice first: attach real wavs to the story lines.
    from . import edge_voice

    edge_voice.build(vdir)

    story_path = build_story_py(vdir, script)
    slug = vdir.name

    if not KIT_DIR.exists():
        raise RuntimeError(f"inkreel kit missing: {KIT_DIR}")

    # Keep kit writes isolated enough for one run: render.sh writes into KIT_DIR.
    env = dict(os.environ)
    env.setdefault("PYTHON", "python3")
    if MUSIC_BED.exists():
        env["MUSIC"] = str(MUSIC_BED)
    env.setdefault("PORT", "8748")

    subprocess.run(
        ["bash", str(KIT_DIR / "render.sh"), str(story_path), slug],
        cwd=str(KIT_DIR),
        env=env,
        check=True,
    )

    produced = KIT_DIR / f"{slug}.mp4"
    if not produced.exists():
        # render.sh may sanitize names; fall back to out.mp4
        produced = KIT_DIR / "out.mp4"
    if not produced.exists():
        raise RuntimeError(f"inkreel render produced no mp4 for {slug}")

    target = vdir / f"{slug}.mp4"
    shutil.copy2(produced, target)

    # Keep a copy of the timeline for debugging/inspection.
    timeline = KIT_DIR / "timeline.json"
    if timeline.exists():
        shutil.copy2(timeline, vdir / "inkreel_timeline.json")

    return target