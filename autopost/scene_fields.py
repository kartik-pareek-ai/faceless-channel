"""Small text helpers that both directors use on one narration line.

Nothing here knows about a production system: clean one line, find one year,
make one short on-screen label. Both systems get the same text behaviour
without either director importing the other.
"""
from __future__ import annotations

import re

DANGLING = {"at", "in", "of", "to", "for", "with", "on", "by", "from", "and", "the", "a", "an"}

def clean_say(say: str) -> str:
    """Narration ke aakhir me latka hua shabd hatao ("... in nineteen ninety five at.")."""
    txt = re.sub(r"\s+", " ", str(say or "")).strip()
    while True:
        m = re.search(r"\s+([A-Za-z']+)\s*([.!?])?$", txt)
        if not m:
            break
        if m.group(1).lower() not in DANGLING:
            break
        txt = txt[: m.start()].rstrip(" ,") + (m.group(2) or ".")
    if txt and txt[-1] not in ".!?":
        txt += "."
    return txt

def first_word(say: str) -> str:
    words = re.findall(r"[A-Za-z0-9']+", say or "")
    return words[0] if words else "start"

def year_in(text: str) -> int | None:
    """Narration me saal dhundo: 1997, 1,997, nineties..."""
    m = re.search(r"\b(1[5-9]\d{2}|20[0-4]\d)\b", (text or "").replace(",", ""))
    if m:
        return int(m.group(1))
    words = {
        "fifties": 1950, "sixties": 1960, "seventies": 1970, "eighties": 1980,
        "nineties": 1990, "noughties": 2000, "twenties": 2020,
    }
    low = (text or "").lower()
    for k, v in words.items():
        if k in low:
            return v
    # "nineteen ninety seven" jaise shabdon me likhe saal ko number banao
    words = re.findall(r"[a-z]+", low)
    cent = {"fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
            "nineteen": 19, "twenty": 20, "twentyone": 21}
    tens = {"ninety": 90, "eighty": 80, "seventy": 70, "sixty": 60,
            "fifty": 50, "forty": 40, "thirty": 30, "twenty": 20, "ten": 10,
            "oh": 0, "zero": 0}
    ones = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9}
    for i, w in enumerate(words):
        # "two thousand four" = 2004
        if w in ones and i + 2 < len(words) and words[i + 1] == "thousand":
            nxt = words[i + 2]
            if nxt in ones:
                return 2000 + ones[nxt]
            if nxt in tens:
                val = 2000 + tens[nxt]
                if i + 3 < len(words) and words[i + 3] in ones:
                    val += ones[words[i + 3]]
                return val
        if w in cent and i + 1 < len(words) and (words[i + 1] in tens or words[i + 1] in ones):
            val = cent[w] * 100
            j = i + 1
            if words[j] in tens:
                val += tens[words[j]]
                j += 1
            if j < len(words) and words[j] in ones:
                val += ones[words[j]]
            return val
    return None

def label_from_say(say: str, fallback: str = "") -> str:
    """Scene ki narration se chhota screen label (saal ke shabd hata kar)."""
    txt = re.sub(r"[.!?].*$", "", say or "")
    txt = re.sub(r"\b(nineteen|twenty|eighteen|seventeen|fifteen)\b|\b(\d{3,4})\b", " ", txt, flags=re.I)
    txt = re.sub(r"\b(ninety|eighty|seventy|sixty|fifty|forty|thirty|ten|oh|seven|six|five|four|three|two|one|nine|eight)\b", " ", txt, flags=re.I)
    txt = re.sub(r"\s+", " ", txt).strip(" ,-")
    words = [w for w in txt.split() if w.lower() not in ("in", "the", "a", "an", "by", "of", "and", "was", "is", "that")]
    out = " ".join(words[:4]).strip()
    return (out or fallback or "Key moment")[:60]

def short_text(text, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]

def all_scenes(script: dict) -> list[dict]:
    """script.json ke saare scenes (chapters ke andar ya seedha list).

    List ki copy nahi, asal dicts ki list deta hai taaki badlav asal
    script.json par lage (chapters[0].scenes).
    """
    if isinstance(script.get("scenes"), list):
        return script["scenes"]
    out: list[dict] = []
    for ch in script.get("chapters") or []:
        if isinstance(ch, dict):
            out += [sc for sc in (ch.get("scenes") or []) if isinstance(sc, dict)]
    return out
