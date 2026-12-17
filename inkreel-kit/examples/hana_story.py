"""Hana: a lyric-style story (66.5 s) - the example for Hana's scenes, the phone hands and sung-line timing.

The film was first made for a song excerpt, with each caption word appearing when it is sung. The words here
are ORIGINAL placeholders (no song lyrics ship with the kit); the timings are kept so it renders as is.
For your own song: get word times with Whisper (see docs/music-and-references.md), then pass them to lyric().
Run:  python3 plan.py examples/hana_story.py   then   ./render.sh examples/hana_story.py still 15 24 46
      (MUSIC=your_excerpt.wav ./render.sh examples/hana_story.py hana for the full film)
"""
TITLE = "Hana"
COVER = "she typed it. then deleted it."
TERMS = ["message"]
MUSIC_PREFADED = True            # set True when your music excerpt carries its own fades (here: fade out 62.2-64.5)
dips = []
sfx = []
DUR = 66.5


def scene_at(t, sid, why, tr="cut", dur=0.0, builder=None):
    global cur
    cur = t
    start_scene(sid, why, tr=tr, dur=dur, builder=builder)


# ------------------------------------------------------------------ scenes
scene_at(0.0, "crowd", "open on the crowd: she is the one who stays still", builder="hana_crowd")
beat("brush", 6.0)
scene_at(11.3, "phone", "cut on the buzz: the only thing that reaches her", builder="hana_phone")
beat("pop"); beat("hover", 3.0)
scene_at(16.3, "room", "cut to where she is alone with it", builder="hana_room")
beat("eyes", 0.6); beat("sigh", 3.4)
scene_at(21.5, "type1", "cut back to the screen: she starts to type", builder="hana_typing")
scene_at(26.3, "face1", "cut to her face: what the words cost her", builder="hana_face")
scene_at(28.4, "type2", "back to the screen", builder="hana_typing")
scene_at(35.4, "face2", "her face again, a tiny hope", builder="hana_face")
scene_at(38.0, "type4", "the last message, the one she almost sends", builder="hana_typing")
scene_at(40.9, "room2", "she puts the phone down", tr="dissolve", dur=0.25, builder="hana_room")
beat("lower", 0.0)
scene_at(42.2, "golden", "into the dream: time and place jump", builder="hana_golden")
beat("rise"); beat("open", 2.6); beat("plane", 4.3)
scene_at(47.7, "sill", "the plane leaves the room", builder="hana_sill")
scene_at(49.7, "clouds", "it crosses the sky", builder="hana_clouds")
scene_at(52.4, "city", "to his city", builder="hana_city")
beat("speed", 2.0)
scene_at(57.3, "hug", "she reaches him", builder="hana_hug")
beat("dissolve", 2.1); beat("drop", 3.7)
scene_at(62.2, "end", "back to the real room: nobody there", builder="hana_end")
cur = DUR

# ------------------------------------------------------------------ sung lines
def spread(t0, t1, n):
    """word times evenly between the first and last word (use real sung times from Whisper instead)"""
    return [round(t0 + (t1 - t0) * i / max(1, n - 1), 2) for i in range(n)]


def line(tid, s, t0, t1, to, **kw):
    return lyric(tid, s, spread(t0, t1, len(s.split())), to, **kw)


L1 = line("L1", "Nobody ever looks twice at me", 2.62, 7.40, 11.05, hook=True)
L1["hook_t"] = 2.95                 # the QA hook check measures the first word as it appears
line("L2", "Except you", 11.32, 13.54, 15.9)
line("L3", "I hate that it's true", 16.30, 18.60, 21.1)
line("L4", "Maybe", 21.50, 21.50, 25.9)
line("L5", "I shouldn't", 26.32, 27.82, 31.0)
line("L6", "Just one message", 31.28, 32.72, 35.1)
line("L7", "Then I'm done", 35.44, 37.60, 40.6)
line("C1", "Close your eyes with me", 42.18, 44.16, 44.72)
line("C2", "Pretend it's simple", 44.82, 47.20, 47.60)
line("C3", "One paper plane", 47.68, 49.08, 49.65)
line("C4", "Over every cloud", 49.74, 52.00, 52.35)
line("C5", "Across the rooftops", 52.42, 53.72, 54.30)
line("C6", "Running toward the light", 54.38, 56.84, 57.25)
line("C7", "Hold on to me", 57.32, 58.82, 59.30)
line("C8", "Then I'm gone like dust", 59.36, 61.82, 62.60)

# the closing title is drawn inside the end scene (small, pale, at the bottom), timed here
texts.append({"id": "END", "text": "she logged off", "arrive": 64.6, "from": 64.6, "to": 66.5, "px": 54, "role": "title", "inworld": True})

# ------------------------------------------------------------------ the phone (never captions)
typed("T1", "are you still up?", 23.0, 25.4, 25.4, 25.9)
typed("T2", "i had a weird day", 28.4, 30.9, 30.9, 31.3)
typed("T3", "can i call you", 33.6, 35.0, 35.0, 35.36)
typed("T4", "i think i like you", 38.0, 39.8, 39.9, 40.9, slow=True)
chat("m1", "you home?", 11.3)
chat("m2", "hey… you there?", 62.6)
chat("st", "you · offline", 63.6, kind="status")

# ------------------------------------------------------------------ sound
sfx.append({"at": 11.3, "what": "buzz"})
sfx.append({"at": 62.6, "what": "buzz"})
silence = {"from": 64.5, "to": 66.5}
hero_t = 66.5
