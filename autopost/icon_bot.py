"""Auto build bot: design_queue se icon + animation_queue se motion preset khud banata hai, test karta hai.

Flow:
1. channel_lessons.json ki design_queue padho (AI design agent ne maange hue icon).
2. Jo icon sketch.ICONS me pehle se nahi hai, uske liye LLM se strokes (0..100 box
   ke points) mangao.
3. Strokes validate karo + asal me draw karke test karo. Pass ho tabhi aage.
4. autopost/sketch.py ke AUTO_ICONS block me icon jodo, queue se hatao,
   built_icons me daalo aur ek seekh likho.
5. Workflow is change ko dekh kar branch + PR banayega, test dobara chala kar merge karega.

Fail-safe hai: koi icon/animation fail ho to queue me pada rehta hai (agla run try karega),
video flow rukta nahi. Animation yahan scene code nahi banti: bot sirf motion preset
data (speed/ease/pop) banata hai, aur paper.py us data se har frame warp karta hai.
Isliye galat preset bhi video tod nahi sakta - sirf feel badlegi, scene poora dikhega.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path

from . import lessons as channel_lessons, llm, motion_presets, sketch

ROOT = Path(__file__).resolve().parent.parent
SKETCH_PATH = ROOT / "autopost" / "sketch.py"
AUTO_START = "# __AUTO_ICONS_START__"
AUTO_END = "# __AUTO_ICONS_END__"
MAX_PER_RUN = int(os.environ.get("ICON_BOT_MAX_PER_RUN", "0") or 0)  # 0 = sab (koi limit nahi)
MOTION_PATH = ROOT / "autopost" / "motion_presets.py"
MOTION_START = "# __AUTO_MOTION_START__"
MOTION_END = "# __AUTO_MOTION_END__"

ICON_PROMPT = """You draw simple pencil icons for a video channel.
Reply with ONE JSON object only, no markdown, no code.
The icon "{name}" must be drawn as strokes in a 0..100 box (x right, y down).
How it should look: {how}

Output exactly like this shape:
{{"strokes": [[[10, 80], [50, 20], [90, 80]], [[20, 60], [80, 60]]]}}

Rules:
- 6 to 18 strokes. Har stroke 2 se 20 points ki list ho.
- Har point sirf do numbers ho: [x, y], dono 0 se 100 ke beech.
- Side view, bada aur saaf silhouette. Jo cheez hai wahi pehchan me aaye.
- Sirf outline lines. Text, numbers, fill, rang mat likho.
- Sirf JSON do, aur kuch nahi."""


def _valid_name(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9_]{1,39}", name or ""))


def validate_strokes(raw) -> list[list[list[float]]] | None:
    """LLM ke strokes ko saaf karke wapas do. Galat ho to None."""
    if not isinstance(raw, list) or not (3 <= len(raw) <= 40):
        return None
    out = []
    total_points = 0
    for stroke in raw:
        if not isinstance(stroke, (list, tuple)) or not (2 <= len(stroke) <= 30):
            return None
        pts = []
        for pt in stroke:
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                return None
            try:
                x, y = float(pt[0]), float(pt[1])
            except (TypeError, ValueError):
                return None
            if not (math.isfinite(x) and math.isfinite(y)):
                return None
            if x < -5 or x > 105 or y < -5 or y > 105:
                return None
            pts.append([round(max(0.0, min(100.0, x)), 1), round(max(0.0, min(100.0, y)), 1)])
        if len(pts) >= 2:
            out.append(pts)
            total_points += len(pts)
    if len(out) < 3 or total_points > 400:
        return None
    return out


def _draw_test(name: str, strokes) -> bool:
    """Asal me draw karke dekho ki koi error na aaye aur kuch bane."""
    try:
        import random
        from PIL import Image, ImageDraw
        layer = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        old = sketch.ICONS.get(name)
        sketch.ICONS[name] = [[tuple(p) for p in s] for s in strokes]
        try:
            got = sketch.draw(d, name, (10, 10, 290, 290), 1.0, random.Random(3), sketch.INK, 5)
        finally:
            if old is None:
                sketch.ICONS.pop(name, None)
            else:
                sketch.ICONS[name] = old
        return got > 0.9
    except Exception as exc:  # noqa: BLE001
        print(f"[icon_bot] draw test fail ({name}): {exc}")
        return False


def _ask_icon(name: str, how: str) -> list[list[list[float]]] | None:
    prompt = ICON_PROMPT.format(name=name, how=how or name)
    for attempt in range(2):
        text = llm.chat_any(prompt)
        data = llm._extract_json(text) or {}
        raw = data.get("strokes")
        if raw is None and isinstance(data.get("icon"), dict):
            raw = data["icon"].get("strokes")
        strokes = validate_strokes(raw)
        if strokes:
            return strokes
        print(f"[icon_bot] {name}: galat strokes aaye (try {attempt + 1}), dobara pooch raha hoon")
        prompt = prompt + "\nPichla jawab galat tha. Sirf sahi JSON strokes do."
    return None


def _auto_block(strokes_by_name: dict) -> str:
    lines = [AUTO_START, "AUTO_ICONS: dict = {"]
    for name in sorted(strokes_by_name):
        lines.append(f"    {name!r}: {strokes_by_name[name]!r},")
    lines.append("}")
    lines.append(AUTO_END)
    return "\n".join(lines)


def _write_sketch(strokes_by_name: dict) -> None:
    text = SKETCH_PATH.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert text.count(AUTO_START) == 1 and text.count(AUTO_END) == 1, "AUTO markers nahi mile"
    start = text.index(AUTO_START)
    end = text.index(AUTO_END) + len(AUTO_END)
    text = text[:start] + _auto_block(strokes_by_name) + text[end:]
    SKETCH_PATH.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


ANIM_PROMPT = """You tune the animation feel for a faceless short video channel (paper look).
Reply with ONE JSON object only, no markdown.
A new animation named "{name}" is needed. How it should feel: {how}

Output exactly like this shape:
{{"kind": "fact", "speed": 1.4, "ease": "bounce_out", "pop": 0.08, "delay": 0.0}}

Rules:
- "kind" sirf inme se ek ho: title, big, fact, timeline, points, quote, map, draw, journey, year, end.
- "speed" 0.5 se 2.0 ke beech ka number.
- "ease" sirf inme se ek ho: linear, ease_out, ease_in_out, bounce_out, back_out.
- "pop" 0.0 se 0.3 ke beech (0 = no zoom punch).
- "delay" 0.0 se 0.2 ke beech.
- Sirf JSON do, aur kuch nahi."""


def validate_preset(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    if kind not in motion_presets.KINDS:
        return None
    ease = str(raw.get("ease") or "ease_out").strip().lower()
    if ease not in motion_presets.EASES:
        ease = "ease_out"
    try:
        speed = float(raw.get("speed", 1.0))
        pop = float(raw.get("pop", 0.0))
        delay = float(raw.get("delay", 0.0))
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(speed) and math.isfinite(pop) and math.isfinite(delay)):
        return None
    return {"speed": round(max(0.5, min(2.0, speed)), 2),
            "ease": ease,
            "pop": round(max(0.0, min(0.3, pop)), 2),
            "delay": round(max(0.0, min(0.2, delay)), 2)}


def _ask_animation_full(name: str, how: str):
    """(kind, preset) do ya None. Kind validate karein."""
    prompt = ANIM_PROMPT.format(name=name, how=how or name)
    for attempt in range(2):
        text = llm.chat_any(prompt)
        data = llm._extract_json(text) or {}
        preset = validate_preset(data)
        if preset:
            return str(data.get("kind") or "").strip().lower(), preset
        print(f"[icon_bot] animation {name}: galat preset aaya (try {attempt + 1}), dobara pooch raha hoon")
        prompt = prompt + "\nPichla jawab galat tha. Sirf sahi JSON preset do."
    return None


def _motion_test(name: str, kind: str, preset: dict) -> bool:
    """Preset laga kar asal me kuch frames render kar ke dikhao."""
    try:
        from . import paper
        old = motion_presets.AUTO_MOTION.get(kind)
        motion_presets.AUTO_MOTION[kind] = preset
        try:
            scenes = {
                "fact": {"t": "fact", "value": "34", "suffix": " km", "label": "test"},
                "year": {"t": "year", "year": 1853, "label": "test"},
                "points": {"t": "points", "items": [{"text": "one"}, {"text": "two"}]},
                "timeline": {"t": "timeline", "events": [{"when": "1853", "label": "a"}, {"when": "1854", "label": "b"}]},
                "end": {"t": "end", "title": "Follow"},
                "title": {"t": "title", "title": "Test", "places": [{"name": "Bombay"}, {"name": "Thane"}]},
                "big": {"t": "big", "n": 1, "title": "Test"},
                "quote": {"t": "quote", "text": "test line", "by": "tester"},
                "draw": {"t": "draw", "icons": ["ship"]},
                "map": {"t": "map", "places": [{"name": "Mumbai"}, {"name": "Delhi"}]},
                "journey": {"t": "journey", "mode": "train", "places": [{"name": "Bombay"}, {"name": "Thane"}]},
            }
            sc = {"show": scenes.get(kind, {"t": "fact", "value": "34", "label": "test"})}
            for prog in (0.0, 0.3, 0.6, 1.0):
                img = paper.still(sc, 0, 1, 11, prog)
                assert img.size == (1080, 1920)
            # endpoints sahi hon: 0 khaali-ish, 1 par kuch dikhe
            warped0, _ = motion_presets.warp(kind, 0.0)
            warped1, _ = motion_presets.warp(kind, 1.0)
            assert warped0 == 0.0 and warped1 == 1.0
        finally:
            if old is None:
                motion_presets.AUTO_MOTION.pop(kind, None)
            else:
                motion_presets.AUTO_MOTION[kind] = old
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[icon_bot] animation test fail ({name}): {exc}")
        return False


def _write_motion(presets: dict) -> None:
    text = MOTION_PATH.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert text.count(MOTION_START) == 1 and text.count(MOTION_END) == 1, "AUTO_MOTION markers nahi mile"
    lines = [MOTION_START, "AUTO_MOTION: dict = {"]
    for kind in motion_presets.KINDS:
        if kind in presets:
            lines.append(f"    {kind!r}: {presets[kind]!r},")
    lines.append("}")
    lines.append(MOTION_END)
    start = text.index(MOTION_START)
    end = text.index(MOTION_END) + len(MOTION_END)
    text = text[:start] + "\n".join(lines) + text[end:]
    MOTION_PATH.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def _save_state(state: dict) -> None:
    p = ROOT / "channel_lessons.json"
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run() -> dict:
    state = channel_lessons.load_state()
    queue = state.get("design_queue") or []
    built = list(state.get("built_icons") or [])
    todo = []
    for it in queue:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip().lower().replace(" ", "_")
        if _valid_name(name) and name not in sketch.ICONS and name not in built:
            todo.append((name, str(it.get("how") or "")))
    if not todo:
        print("[icon_bot] icon queue khaali hai; animation queue check kar raha hoon")
    if not llm._providers():
        print("[icon_bot] koi LLM key nahi mili, skip")
        return {"changed": False, "icons": [], "animations": []}

    made: dict[str, list] = {}
    current_auto = dict(getattr(sketch, "AUTO_ICONS", {}) or {})
    for name, how in todo[:MAX_PER_RUN] if MAX_PER_RUN > 0 else todo:
        try:
            strokes = _ask_icon(name, how)
        except Exception as exc:  # noqa: BLE001 - ek icon fail ho to baaki chalein
            print(f"[icon_bot] {name}: LLM fail ({exc}), queue me rehne do")
            continue
        if not strokes:
            print(f"[icon_bot] {name}: icon nahi bana, queue me rehne do")
            continue
        if not _draw_test(name, strokes):
            continue
        made[name] = [[tuple(p) for p in s] for s in strokes]
        print(f"[icon_bot] {name}: icon ban gaya ({len(strokes)} strokes), test pass")

    if not made:
        print("[icon_bot] koi icon nahi bana")
        made = {}

    names = sorted(made)
    if made:
        merged = dict(current_auto)
        merged.update(made)
        _write_sketch(merged)
        state["built_icons"] = sorted(set(built) | set(names))
        state["design_queue"] = [
            it for it in queue
            if not (isinstance(it, dict) and str(it.get("name") or "").strip().lower().replace(" ", "_") in made)
        ]

    # --- animation_queue: bot khud preset banaye, test kare, queue se hataaye ---
    anim_queue = state.get("animation_queue") or []
    built_anims = list(state.get("built_animations") or [])
    made_anims = []
    current_motion = dict(motion_presets.AUTO_MOTION)
    for it in anim_queue:
        if not isinstance(it, dict):
            continue
        anm = str(it.get("name") or "").strip().lower().replace(" ", "_")
        if not _valid_name(anm) or anm in built_anims:
            continue
        try:
            pair = _ask_animation_full(anm, str(it.get("how") or ""))
        except Exception as exc:  # noqa: BLE001 - ek animation fail ho to baaki chalein
            print(f"[icon_bot] animation {anm}: LLM fail ({exc}), queue me rehne do")
            continue
        if not pair:
            print(f"[icon_bot] animation {anm}: preset nahi bana, queue me rehne do")
            continue
        akind, preset = pair
        if not _motion_test(anm, akind, preset):
            continue
        current_motion[akind] = preset
        made_anims.append(f"{anm}({akind})")
        print(f"[icon_bot] animation {anm}: {akind} preset ban gaya, test pass")

    if made_anims:
        _write_motion(current_motion)
        state["built_animations"] = sorted(set(built_anims) | set(made_anims))
        state["animation_queue"] = [
            it for it in anim_queue
            if not (isinstance(it, dict) and f"{str(it.get('name') or '').strip().lower().replace(' ', '_')}({str(it.get('kind') or '')})" in made_anims)
            and not (isinstance(it, dict) and str(it.get("name") or "").strip().lower().replace(" ", "_") in {m.split("(")[0] for m in made_anims})
        ]

    if made or made_anims:
        _save_state(state)
        notes = []
        if made:
            notes += [f"AUTO ICON: '{n}' bot ne banaya aur test pass kiya" for n in names]
        if made_anims:
            notes += [f"AUTO ANIMATION: '{n}' bot ne preset banaya aur test pass kiya" for n in made_anims]
        channel_lessons.append_lessons(notes)
        print(f"[icon_bot] UPDATE icons={names} animations={made_anims}")
        return {"changed": True, "icons": names, "animations": made_anims}
    return {"changed": False, "icons": [], "animations": []}


def main() -> int:
    result = run()
    _gh_out = os.environ.get("GITHUB_OUTPUT", "")
    out = Path(_gh_out) if _gh_out else None
    if out:
        with out.open("a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if result['changed'] else 'false'}\n")
            fh.write(f"icons={','.join(result.get('icons') or [])}\n")
            fh.write(f"animations={','.join(result.get('animations') or [])}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
