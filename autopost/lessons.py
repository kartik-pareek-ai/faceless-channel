"""Roz ki seekh ka hisaab (channel_lessons.json).

Har din video banne ke baad AI coach ek chhota sa jawab deta hai:
"kal ke liye 1-2 sudhaar". Wo baatein yahan save hoti hain (git me, taaki
schedule pe bhi chalein), aur agle din VISUAL_PROMPT + script prompt me
jaati hain. Isi loop se channel ki quality din-b-din behtar hoti hai -
ek baar sikhi hui baat dobara seekhne ki zaroorat nahi padti.
"""
from __future__ import annotations

import json
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "channel_lessons.json"
_MAX = 60  # aakhri 60 seekhein hi rakho, purani khud nikal jaayengi


def today_iso() -> str:
    from . import schedule_clock
    return schedule_clock.today_ist().isoformat()


def load_state() -> dict:
    """channel_lessons.json ka poora state (lessons + design queue + analysis).

    Purani file ho (sirf lessons list) to khaali state deta hai.
    """
    try:
        data = json.loads(_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def append_state(patch: dict) -> dict:
    """State me beech-beech ke hisaab jodo: design queue, analyzed_ids, aadi.

    lessons list ko haath nahi lagata. Nayi keys overwrite, purani keys badhti hain.
    """
    state = load_state()
    cur = load_lessons()
    state["lessons"] = cur
    for key, val in (patch or {}).items():
        if key == "lessons":
            continue
        if key in ("design_queue", "animation_queue") and isinstance(val, list):
            existing = state.get(key) or []
            names = {str(x.get("name") or "") for x in existing if isinstance(x, dict)}
            for it in val:
                if isinstance(it, dict) and it.get("name") not in names:
                    existing.append(it)
                    names.add(it.get("name"))
            state[key] = existing[-40:]
        elif key in ("built_icons", "built_animations") and isinstance(val, list):
            existing = list(state.get(key) or [])
            for x in val:
                if x not in existing:
                    existing.append(x)
            state[key] = existing[-200:]
        elif key == "analyzed_ids" and isinstance(val, list):
            existing = list(state.get(key) or [])
            for x in val:
                if x not in existing:
                    existing.append(x)
            state[key] = existing[-200:]
        else:
            state[key] = val
    _PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def load_lessons() -> list[str]:
    try:
        data = json.loads(_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - file na ho / kharab ho to khaali shuru karo
        return []
    if isinstance(data, dict):
        data = data.get("lessons") or []
    if not isinstance(data, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for it in data:
        txt = str(it or "").strip()
        key = txt.lower()
        if txt and key not in seen:
            seen.add(key)
            out.append(txt)
    return out[-_MAX:]


def append_lessons(new_items) -> list[str]:
    """Nayi seekhein jodo, purani ke saath mila kar aakhri _MAX hi rakho.

    Baaki state (design queue, analyzed_ids) ko bhi saath me rakhta hai -
    sirf lessons likhne par queue udd nahi jaati.
    """
    state = load_state()
    cur = state.get("lessons") if isinstance(state.get("lessons"), list) else load_lessons()
    seen = {str(x).lower() for x in cur}
    for it in new_items or []:
        txt = str(it or "").strip()[:220]
        if txt and txt.lower() not in seen:
            seen.add(txt.lower())
            cur.append(txt)
    cur = cur[-_MAX:]
    state["lessons"] = cur
    _PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur
