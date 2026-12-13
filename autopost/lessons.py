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
    """Nayi seekhein jodo, purani ke saath mila kar aakhri _MAX hi rakho."""
    cur = load_lessons()
    seen = {x.lower() for x in cur}
    for it in new_items or []:
        txt = str(it or "").strip()[:220]
        if txt and txt.lower() not in seen:
            seen.add(txt.lower())
            cur.append(txt)
    cur = cur[-_MAX:]
    _PATH.write_text(json.dumps({"lessons": cur}, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur
