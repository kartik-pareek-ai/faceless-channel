"""Story -> timeline.json. The story file is plain Python that calls the helpers below.

    python3 plan.py story.py            (writes timeline.json next to this file)

Timing rules built in (so every line can be read):
  - a caption arrives word by word (0.3 s + 0.04 s per extra word)
  - it holds max(1.5, 1.0 + 0.3 x words) seconds once complete, then leaves (0.3 s)
  - stack([...]) shows related lines together; each still gets its own read time
  - hand=True marks her handwriting on a note (already written; 0.8 s to read in)
Helpers: start_scene(id, why, tr="cut"|"dissolve", dur=0, builder=None), beat(name, dt),
wait(s), text(id, s, px, role, extra, hand, keep, lines, voice), stack([...], extra),
plus lists dips / sfx and optional globals silence, hero_t, cut_t, TITLE, COVER.
"""
import json
import math
import sys

FPS = 30
cur = 0.0
scenes, texts, beats = [], [], {}
scene = None


def words(s):
    return len(s.split())


def hold(s):
    return max(1.5, 1.0 + 0.3 * words(s))


def start_scene(sid, why, tr="cut", dur=0.0, builder=None):
    """builder: which scene builder draws it (defaults to the id) - lets two scenes share one look."""
    global scene
    if scene:
        scene["end"] = round(cur, 2)
    scene = {"id": sid, "builder": builder or sid, "start": round(cur, 2), "beats": {}, "transitionOut": {"type": tr, "dur": dur, "why": why}}
    scenes.append(scene)


def beat(name, dt=0.0):
    scene["beats"][name] = round(cur + dt, 2)


def wait(d):
    global cur
    cur += d


def audio_len(path):
    """Length of a voice file in seconds (ffprobe)."""
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


def text(tid, s, px=64, role=None, extra=0.0, hand=False, keep=False, lines=None, voice=None):
    """keep=True: next step starts while this text is still on (for notes that stay)."""
    global cur
    arrive = 0.8 if hand else 0.3 + 0.04 * (words(s) - 1)
    t0 = cur
    frm = t0 + arrive
    to = frm + hold(s) + extra
    if voice:                            # narrated line: the voice starts as the line arrives,
        d = audio_len(voice)             # and the line stays up until the voice ends + 0.6 s
        to = max(to, t0 + d + 0.6)
        VOICE.append({"at": round(t0, 3), "file": voice, "line": tid})
    item = {"id": tid, "text": s, "arrive": round(t0, 2), "from": round(frm, 2), "to": round(to, 2), "px": px}
    if role:
        item["role"] = role
    if hand:
        item["hand"] = True
    if lines:
        item["lines"] = lines           # how a note or printed page breaks the text
    texts.append(item)
    if not keep:
        cur = to + 0.3
    return item


def lyric(tid, s, words, to, px=100, hook=False, pale=False):
    """A sung line, timed to the song (absolute seconds; does not move the clock).
    words = the time each word appears. The line is complete 0.3 s after its last word, then holds until `to`.
    hook=True lets this line stand in for the hook check (it counts from its first word)."""
    assert len(words) == len(s.split()), f"{tid}: {len(s.split())} words but {len(words)} times"
    item = {"id": tid, "text": s, "arrive": words[0], "from": round(words[-1] + 0.3, 3), "to": to, "px": px,
            "role": "lyric", "wt": list(words)}
    if hook:
        item["hook"] = True
    if pale:
        item["pale"] = True
    texts.append(item)
    return item


def typed(tid, s, type_from, type_to, del_from, del_to, slow=False):
    """A message typed into the phone's box (never a caption). Per-character times are emitted once here:
    the scene draws from them and the key taps are placed from them."""
    n = len(s)
    step = (type_to - type_from) / n
    ct = [round(type_from + (k + 0.3 * math.sin(k * 12.9898 + 1.0)) * step, 3) for k in range(n)]
    ct[0] = max(ct[0], type_from)
    m = n
    if slow:
        dt = [round(del_from + k * (del_to - del_from) / m, 3) for k in range(m)]          # one letter at a time
    else:
        dt = [round(del_from + (del_to - del_from) * (k / m) ** 1.6, 3) for k in range(m)]  # a held backspace speeds up
    phone.append({"id": tid, "kind": "typed", "text": s, "type_from": type_from, "type_to": type_to,
                  "del_from": del_from, "del_to": del_to, "ct": ct, "dt": dt, "slow": slow})
    sfx.extend({"at": t, "what": "tap"} for t in ct)
    return phone[-1]


def chat(tid, s, at, kind="bubble"):
    """Text shown inside the phone UI (a received bubble, a status line). Never a caption."""
    phone.append({"id": tid, "kind": kind, "text": s, "at": at})
    return phone[-1]


def stack(lines, extra=0.0):
    """Lines that belong together: each arrives under the last once that one is mostly read,
    all leave together. Each still holds its own read time."""
    global cur
    items = []
    for i, line in enumerate(lines):            # (id, text, px) or (id, text, px, voice_file)
        tid, s, px = line[:3]
        it = text(tid, s, px, keep=True, voice=line[3] if len(line) > 3 else None)
        items.append(it)
        if i < len(lines) - 1:
            cur = it["from"] + 0.6 * hold(s)
    out = max(it["to"] for it in items) + extra
    for it in items:
        it["to"] = round(out, 2)
        it["stack"] = items[0]["id"]
    cur = out + 0.3
    return items



# ------------------------------------------------------------------ run the story
dips, sfx, VOICE = [], [], []
phone = []                # phone-UI strings: typed messages and chat bubbles (not captions)
TERMS = ["note", "day"]
MUSIC_PREFADED = False    # the music file already carries its own fades (sound.py then adds none)
silence = hero_t = cut_t = None
TITLE, COVER = "Untitled", ""
story = sys.argv[1] if len(sys.argv) > 1 else "story.py"
exec(compile(open(story, encoding="utf-8").read(), story, "exec"))
end = round(cur, 2)
scene["end"] = end
scene.pop("transitionOut", None)

# whole frames
r = lambda x: round(round(x * FPS) / FPS, 3)
for s in scenes:
    s["start"], s["end"] = r(s["start"]), r(s["end"])
    s["beats"] = {k: r(v) for k, v in s["beats"].items()}
for tx in texts:
    for k in ("arrive", "from", "to"):
        tx[k] = r(tx[k])

tl = {
    "meta": {"w": 1080, "h": 1920, "fps": FPS, "dur": r(end), "clock": "reads", "register": "handmade", "loop": False, "grid": "none", "music_prefaded": MUSIC_PREFADED},
    "objects": [{"id": "paper", "role": "constant", "what": "warm paper ground and the ink line"},
                {"id": "notes", "role": "hero", "what": "her notes in blue ink"}],
    "scenes": scenes,
    "cuts": [r(cut_t)] if cut_t is not None else [],
    "hero": {"t": r(hero_t), "what": "punchline"} if hero_t is not None else None,
    "silences": [silence] if silence else [],
    "dips": dips,
    "sfx_cues": sfx,
    "voice": VOICE,
    "texts": texts,
    "terms": TERMS,
    "phone": phone,
    "title": TITLE,
    "cover": COVER,
}
json.dump(tl, open("timeline.json", "w"), indent=1, ensure_ascii=False)
print("dur", r(end))
for s in scenes:
    print(f"{s['id']:9s} {s['start']:6.2f}-{s['end']:6.2f} {s['beats']}")
