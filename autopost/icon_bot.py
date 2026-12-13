"""Auto icon bot: design_queue se naya icon khud banata hai, test karta hai.

Flow:
1. channel_lessons.json ki design_queue padho (AI design agent ne maange hue icon).
2. Jo icon sketch.ICONS me pehle se nahi hai, uske liye LLM se strokes (0..100 box
   ke points) mangao.
3. Strokes validate karo + asal me draw karke test karo. Pass ho tabhi aage.
4. autopost/sketch.py ke AUTO_ICONS block me icon jodo, queue se hatao,
   built_icons me daalo aur ek seekh likho.
5. Workflow is change ko dekh kar branch + PR banayega, test dobara chala kar merge karega.

Fail-safe hai: koi icon fail ho to queue me pada rehta hai (agla run try karega),
video flow rukta nahi. Animation queue yahan nahi banti - uska code scene renderer
me hota hai, isliye wo human/PR ke liye chhodi gayi hai.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

from . import config, lessons as channel_lessons, llm, sketch

ROOT = Path(__file__).resolve().parent.parent
SKETCH_PATH = ROOT / "autopost" / "sketch.py"
AUTO_START = "# __AUTO_ICONS_START__"
AUTO_END = "# __AUTO_ICONS_END__"
MAX_PER_RUN = 2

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
        print("[icon_bot] queue khaali ya sab icon pehle se bane hue hain, kuch nahi karna")
        return {"changed": False, "icons": []}
    if not llm._providers():
        print("[icon_bot] koi LLM key nahi mili, skip")
        return {"changed": False, "icons": []}

    made: dict[str, list] = {}
    current_auto = dict(getattr(sketch, "AUTO_ICONS", {}) or {})
    for name, how in todo[:MAX_PER_RUN]:
        strokes = _ask_icon(name, how)
        if not strokes:
            print(f"[icon_bot] {name}: icon nahi bana, queue me rehne do")
            continue
        if not _draw_test(name, strokes):
            continue
        made[name] = [[tuple(p) for p in s] for s in strokes]
        print(f"[icon_bot] {name}: icon ban gaya ({len(strokes)} strokes), test pass")

    if not made:
        return {"changed": False, "icons": []}

    merged = dict(current_auto)
    merged.update(made)
    _write_sketch(merged)

    names = sorted(made)
    state["built_icons"] = sorted(set(built) | set(names))
    state["design_queue"] = [
        it for it in queue
        if not (isinstance(it, dict) and str(it.get("name") or "").strip().lower().replace(" ", "_") in made)
    ]
    _save_state(state)
    channel_lessons.append_lessons([f"AUTO ICON: '{n}' bot ne banaya aur test pass kiya" for n in names])
    print(f"[icon_bot] SKETCH UPDATE: {names}")
    return {"changed": True, "icons": names}


def main() -> int:
    result = run()
    out = Path(__import__("os").environ.get("GITHUB_OUTPUT", "")) if __import__("os").environ.get("GITHUB_OUTPUT") else None
    if out:
        with out.open("a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if result['changed'] else 'false'}\n")
            fh.write(f"icons={','.join(result['icons'])}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
