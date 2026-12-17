"""Day 88: the example story. Run from the kit folder:  python3 plan.py examples/day88_story.py
Scene ids are scene-builder names from src/scenes.ts (see SKILL.md for the catalogue).
"""
TITLE = "Day 88"
COVER = "She left a note: I KNOW. :)"
# ------------------------------------------------------------------ the story (v4: day 88, notes
# already written, the 256-day twist, the walk to school)
dips = []        # music pulled down for a breath: {"from", "to", "gain"}
sfx = []         # quiet cues: {"at", "what"}
start_scene("locker", "cut on the note: the floor shot matches the close-up")
wait(0.1)
t1 = text("t1", "For 47 days, I looked at her. Like always.", 84, "hook", keep=True)
t1["box"] = [150, 300, 780, 300]
cur = t1["from"] + 0.45 * hold(t1["text"])
t1b = text("t1b", "I bet she had no idea.", 72, keep=True)
t1["to"] = t1b["to"]; t1["stack"] = t1b["stack"] = "t1"
cur = t1b["to"] + 0.25
beat("days")
t2a = text("t2a", "Days passed.", 72, keep=True)
cur = t2a["from"] + 0.7 * hold(t2a["text"])
beat("open")
sfx.append({"at": cur, "what": "creak"})
t2 = text("t2", "On day 88, she left a note.", 84, keep=True)
t2a["to"] = t2["to"]; t2a["stack"] = t2["stack"] = "t2a"
beat("fall", 1.0)
beat("land", 2.2)
sfx.append({"at": cur + 2.2, "what": "paper_tap"})
cur = max(t2["to"], cur + 2.6) + 0.25

start_scene("note", "time jumps to that night", tr="dissolve", dur=0.25)
beat("unfold", 0.05)
sfx.append({"at": cur + 0.05, "what": "unfold"})
wait(0.3)
t3 = text("t3", "It said two words.")
cur = t3["to"] + 0.3
dips.append({"from": t3["to"] - 0.25, "to": cur + 0.8, "gain": 0.25})
n1 = text("n1", "I know. :)", 150, hand=True, extra=0.8)

start_scene("class", "next morning", tr="cut", dur=0)
wait(0.2)
stack([("t5", "I didn't sleep.", 72), ("t6", "Had I scared her?", 72)], 0.2)
scene["beats"]["sink"] = texts[-1]["arrive"]

start_scene("textbook", "to the place the note names", tr="dissolve", dur=0.25)
beat("cover", 0.15)
sfx.append({"at": cur + 0.15, "what": "page"})
wait(0.25)
t8 = text("t8", "Day 99. Another note.")
cur = t8["to"] - 0.4
text("n2", "Library. 4:00 PM. Come alone.", 76, hand=True, extra=0.2, lines=["Library.", "4:00 PM.", "Come alone."])

start_scene("library", "cut on the book: chair shot to the page", tr="cut", dur=0)
beat("four", 0.2)
beat("sweep", 0.5)
beat("tenpast", 2.0)
sfx += [{"at": cur + 0.5 + k * 0.15, "what": "tick"} for k in range(0, 10, 3)]
wait(2.5)
text("t10", "She never came.", 84)
dips.append({"from": cur - 0.4, "to": cur + 0.7, "gain": 0.3})
sfx.append({"at": cur + 0.1, "what": "chair"})
beat("push")
wait(0.2)
text("t11", "But on her chair, there was a book.")

start_scene("book", "to the music room", tr="cut", dur=0)
beat("dogear", 0.1)
beat("underline", 0.9)
sfx += [{"at": cur + 0.1, "what": "page"}, {"at": cur + 0.9, "what": "pencil"}]
wait(0.7)
b1 = text("b1", "Some people look first. Some people look longer.", 54, extra=0.2, lines=["Some people look first.", "Some people look longer."])
b1["inworld"] = True
beat("flip")
sfx.append({"at": cur, "what": "page"})
wait(0.9)
text("n3", "Music room. Now.", 76, hand=True, extra=0.4, lines=["Music room.", "Now."])

start_scene("door", "push through the open door into the light", tr="cut", dur=0)
beat("push", 0.05)
sfx.append({"at": cur + 0.05, "what": "door"})
wait(1.3)

start_scene("room", "cut to her face", tr="cut", dur=0)
beat("shift", 0.5)
wait(0.2)
text("t16", "She was holding a notebook.", 72, extra=0.3)

start_scene("twist", "widen to both of them", tr="cut", dur=0)
beat("look", 0.2)
wait(0.9)
stack([("t20", "\u201cI\u2019ve left you a note every day for 256 days.\u201d", 64), ("t21", "\u201cYou only found one.\u201d", 72)], 0.3)
silence = {"from": round(cur - 0.05, 2), "to": round(cur + 0.55, 2)}
wait(0.55)
hero_t = cur
text("t22", "\u201cYou\u2019re slow.\u201d", 96, extra=0.5)

start_scene("laugh", "time jumps to the next morning", tr="dissolve", dur=0.4)
beat("laugh", 0.1)
wait(2.4)

start_scene("street", "cut behind them as they walk away", tr="cut", dur=0)
beat("walk", 0.0)
beat("run", 1.6)
beat("meet", 4.2)
wait(0.3)
text("t25", "The next morning\u2026", 72, extra=0.6)
cur = scene["start"] + 7.4

start_scene("back", "end")
beat("go", 0.0)
cut_t = cur
wait(1.4)
text("t26", "Day 1.", 150, extra=2.0)
wait(0.2)

