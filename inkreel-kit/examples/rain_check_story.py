"""Rain Check: the second example - a 22 s story on four scenes. Run: ./render.sh examples/rain_check_story.py rain"""
COVER = "She asked: walk me home?"
TITLE = "Rain Check"
start_scene("class", "cut to the note")
wait(0.2)
text("t1", "Every day, she sat two rows ahead.", 84, "hook")   # add voice="vo/t1.wav" to narrate (docs/narration.md)
start_scene("note", "next morning", tr="dissolve", dur=0.25)
beat("unfold", 0.05)
wait(0.3)
text("a", "Then one day, a note.")
text("n1", "Walk me home?", 140, hand=True, extra=0.6)
start_scene("street", "cut behind them")
beat("walk", 0.0); beat("run", 1.0); beat("meet", 3.4)
wait(0.3)
text("b", "So I did.", 72, extra=2.4)
start_scene("back", "end")
beat("go", 0.0)
wait(0.6)
silence = {"from": cur, "to": cur + 0.5}   # a breath of true silence...
wait(0.5)
hero_t = cur                               # ...before the line the film builds to
text("c", "Every day after.", 96, extra=1.6)
