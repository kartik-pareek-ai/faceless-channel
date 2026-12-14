"""Channel feedback that both directors read.

The owner's past notes, the design queue and the last quality-coach plan live
in ``channel_lessons.json``. They are prompt material, not direction: a
director decides how it writes, then adds ``lesson_block()`` like any other
input.
"""
from __future__ import annotations

from . import lessons as channel_lessons, llm
from .scene_fields import all_scenes

SEED_LESSONS = [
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

def lesson_block() -> str:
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
    for txt in SEED_LESSONS:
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

def last_design_plan() -> str:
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

def last_design_note() -> str:
    prev = last_design_plan()
    if not prev:
        return ""
    return (
        "PICHLI BAAR AI NE YE DESIGN SUDHAAR MAANGE THE (inhe is baar dhyan rakho, "
        "khaas karke icon aur animation wale):\n" + prev + "\n\n"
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

def design_block() -> str:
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

def record_design_ideas(script: dict, topic: str) -> None:
    """Har video ke baad design agent: design fix + naye icon/animation maang.

    Output channel_lessons.json ke state me save hota hai (design_queue,
    animation_queue, last_design_plan). Director unhe padhta hai. Naye icon
    ka code icon bot (autopost/icon_bot.py) khud banata hai aur test karke
    merge karta hai. Fail ho to skip, video rukti nahi.
    """
    try:
        flat = all_scenes(script)
        plan = " | ".join(
            f"{(sc.get('show') or {}).get('t', 'scene')}: {(sc.get('say') or '')[:90]}"
            for sc in flat
        ) or "(no scenes)"
        prompt = DESIGN_PROMPT.format(topic=topic, plan=plan, lessons=lesson_block() or "(none)")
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

def record_day_lessons(script: dict, topic: str) -> None:
    """Video banne ke BAAD ek chhota AI call: aaj ke video se 1-2 nayi seekh nikalo.

    Fail ho to khamoshi se skip. Ye loop hai jo quality ko din-b-din behtar karta hai:
    jo seekha, wo kal ke VISUAL_PROMPT + script prompt me jaayega.
    """
    try:
        flat = all_scenes(script)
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
            f"Topic: {topic}\nVideo plan:\n{plan}\n\nLessons so far:\n{lesson_block() or '(none)'}\n"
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
