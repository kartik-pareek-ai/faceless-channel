"""Direction of one Short: script prompt, scene plan, visual plan.

The Shorts director owns the vertical format: 6-9 scenes, one title card,
one end card, big on-screen text and drawings that match the narration.
It shares only low-level helpers (LLM client, scene schema, text and
notes) with the long-video director.
"""
from __future__ import annotations

import re

from .. import config, llm, motion_presets, sketch
from ..director_notes import design_block, last_design_note, lesson_block
from ..scene_fields import all_scenes
from ..scene_schema import normalise_scenes
from .pacing import MAX_SCENES as SCENE_LIMIT, SHORTS_PACING

PAPER_PROMPT = """Topic: {topic}
Research notes: {notes}
Research rules: use facts only from the research brief in the notes above. Do not invent unsupported dates, numbers, names, places or quotes to fill a scene. If the brief is thin, keep the narration general.

Write a 35-55 second vertical short (YouTube Shorts + Reels) in PAPER COLLAGE style:
aged cream paper, torn paper cards, tape, halftone dots, ink wash, one crimson accent,
big condensed type. The look is calm and premium, not loud.

Narration language: SHUDDH HINDI in Devanagari script ONLY (for example: भारत का नया सैटेलाइट आकाश में है।). Har "say" poori tarah Devanagari Hindi me likho. English shabd sirf naam ho tabhi (जैसे ISRO, NavIC) — baaki sab Hindi. Numbers shabdon me likho (दो हज़ार छब्बीस), digits sirf year/value field me.
EMOTION TAGS (har "say" ke bilkul shuruat me ek tag zaroor lagao): [NORMAL]=aam baat, [EXCITED]=khushi/jeet/wow, [SAD]=dukh/bichhadna, [ANGRY]=gussa/tension. Example: "[EXCITED] वाह! भारत का सैटेलाइट आकाश में पहुँच गया!" Poora say SHUDDH HINDI (Devanagari) me likho — ek bhi English sentence nahi.
One idea per scene. Tell a story with a turn in the middle, not a list of facts.

Output EXACTLY this JSON shape:
{{
  "title": "video title, under 60 chars",
  "hook": "one-sentence hook for the description",
  "tags": ["tag1", "tag2", "tag3", "tag4"],
  "scenes": [
    {{"say": "one narration sentence, 8-16 words", "show": {{"t": "title|draw|map|journey|year|fact|quote|timeline|points|big|end", ...}}}}
  ]
}}

Scene templates (use only these):
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line"}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"],"caption":""}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}},{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Bombay"}},{{"name":"Thane"}}],"caption":"Bombay to Thane"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1853,"label":"what happened (no digits in label)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"2","suffix":" km","label":"what it means","note":"one short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1970","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new story every day"}}

DRAW icons (use these names only): ship, sail, anchor, port, coin, money, gem, jar, amphora,
temple, palace, crown, sword, flag, city, factory, train, plane, phone, rocket,
planet, star, sun, mountain, tree, leaf, wheat, elephant, camel, lamp, scroll, book,
hourglass, compass, bridge, well, lighthouse, fire,
person, person_wave, person_run, person_dance, person_point, crowd, cheering, dancing,
singing, flock, bird, horse, lion, snake, fish, bottle, bag, camera, radio, cycle.

Rules:
- 6 to 8 scenes. First scene is title, last scene is end.
- Use at least 2 draw scenes: the thing or the action the narrator names right then.
  The draw scene ki "say" me jo cheez/action hai, drawing me WAHI dikhni chahiye.
  Example: "ships left this port with cotton" -> {{"t":"draw","icons":["ship","port"]}}.
- LIVING CREATURES: stick-figure logon ke chehre par aankhon ke dot aur smile bane hote hain (code khud lagata hai).
  Jab narration me insaan, jaanwar, pakshi, bheed ya koi action aaye
  (dance, gaana, cheer, bheed), draw scene me stick-figure wala icon lagao:
  person, person_dance, person_wave, person_run, crowd, flock, bird, horse, lion,
  elephant, camel, fish, snake. Stick wala matlab: gol chehra, dandi badan, haath-paon.
- CROWD/ACTION scenes me label bhi likho, jaise {{"t":"draw","icons":["cheering"],"labels":["cheering"]}},
  taaki viewer ko screen dekh kar hi samajh aaye ki scene me kya ho raha hai.
- DAILY OBJECTS jab narration me aayein to unka bada proper diagram banao:
  bottle, bag, camera, radio, cycle, train, ship ke icons use karo.
- Use at least 1 map, 1 fact and 1 quote OR timeline. Never two of the same kind in a row.
- JOURNEY: jab cheez ek jagah se dusri jagah jati hai (train, ship, caravan), "journey" scene lagao.
  Map zoom hota hai, Bombay se Thane tak track bichhta hai, train usi par chalti hai. "mode" train/ship/plane/caravan.
- YEAR: jab narration me saal aaye (word me likho, jaise "eighteen fifty three"), screen par bada saal dikhao.
  "year" field me asli digits do (1853), label me saal mat likho — sirf kaam likho ("line opened").
- String/narrative: "say" me har year words me likho; digits sirf "year"/"value" field me.
- On a map, "highlight" is the land that matters in that scene: one ISO3 code like "IND",
  or many when the border of that time was bigger, like ["IND","PAK","BGD","NPL","BTN","LKA"].
- A map scene and a draw scene can share a place: the map shows where, the drawing shows what.
- Every text on screen is short: title 2-5 words, label 2-5 words, items 2-5 words.
- "say" is what the narrator reads. Keep numbers as words (twenty ten), and put the digits in "value".
- "when" must be a full year or range like 1997, 3000 BC, 1850-1900. Never a cut word.
- "value" must be a number, or a number with a short unit like 2010, 2 km, 40%.
- No emojis, no quotes inside values."""

_HI_RULES = (
    "Narration language: SHUDDH HINDI in Devanagari script ONLY (for example: भारत का नया सैटेलाइट आकाश में है।). "
    "Har \"say\" poori tarah Devanagari Hindi me likho. English shabd sirf naam ho tabhi (जैसे ISRO, NavIC) — baaki sab Hindi. "
    "Numbers shabdon me likho (दो हज़ार छब्बीस), digits sirf year/value field me.\n"
    "EMOTION TAGS (har \"say\" ke bilkul shuruat me ek tag zaroor lagao): [NORMAL]=aam baat, [EXCITED]=khushi/jeet/wow, "
    "[SAD]=dukh/bichhadna, [ANGRY]=gussa/tension. Example: \"[EXCITED] वाह! भारत का सैटेलाइट आकाश में पहुँच गया!\" "
    "Poora say SHUDDH HINDI (Devanagari) me likho — ek bhi English sentence nahi."
)

_EN_RULES = (
    "Narration language: natural spoken English ONLY. Har \"say\" poori tarah simple English me likho — "
    "Hindi/Devanagari kabhi nahi. Numbers words me (twenty twenty-six), digits sirf year/value field me.\n"
    "EMOTION TAGS: skip entirely — voice English hai, koi [TAG] mat lagao. "
    "Har \"say\" seedha English line ho."
)

def english_script_prompt(prompt: str) -> str:
    """English mode me prompt ke Hindi narration/emotion paragraphs swap karo."""
    return prompt.replace(_HI_RULES, _EN_RULES)

VISUAL_PROMPT = """You are the VISUAL DIRECTOR of a faceless vertical short video channel (YouTube Shorts + Reels).
The script is already written. For each scene, decide WHICH visual will engage the viewer most.
You answer with ONE JSON object and nothing else.

Topic: {topic}
Style: paper9x16 - aged cream paper, torn cards, pencil drawings that draw themselves live,
real maps drawn on paper, big numbers, one crimson accent. Calm and premium, not loud.

Scenes (in order):
{scenes_list}

For every scene choose exactly one "t" from:
title, draw, map, journey, year, fact, quote, timeline, points, big, end
and the fields that template needs:
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"3-5 WORDS","sub":"short line","places":[{{"name":"Bombay"}},{{"name":"Thane"}}]}}
  (front page par hamesha NAMED map strip lagao: "places" me wo 2 jagah jinse baat shuru hoti hai)
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"2-4 words","icons":["train"],"labels":["steam engine"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train|ship|plane|caravan","places":[{{"name":"Start"}},{{"name":"End"}}],"caption":"Start to End"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1853,"label":"what happened, no digits"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1853","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT MATTERS","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new story every day"}}

DRAW icons (names only, inhi me se chunna - naye auto icons bhi shamil hain): {draw_icons}
BOT ANIMATION PRESETS (in kinds par bot ka apna motion feel laga hai, jaise tez count-up ya bounce): {motion_presets}
Renderer progress ko usi feel se warp karega, isliye fact/timeline/points/year/end me text hamesha chhota rakho.
Old list (reference): ship, sail, anchor, port, coin, money, gem, jar, amphora,
temple, palace, crown, sword, flag, city, factory, train, loco, plane, phone, rocket,
planet, star, sun, mountain, tree, leaf, wheat, elephant, camel, lamp, scroll, book,
hourglass, compass, bridge, well, lighthouse, fire,
person, person_wave, person_run, person_dance, person_point, crowd, cheering, dancing,
singing, flock, bird, horse, lion, snake, fish, bottle, bag, camera, radio, cycle.

ENGAGEMENT RULES (yahi kaam hai tumhara):
1. Har scene ka visual usi scene ki narration se match karna chahiye. Jo cheez boli ja rahi hai,
   wahi dikhni chahiye. "steam engine arrived" -> draw train. "dancing crowd" -> draw dancing.
   "Bombay to Thane" -> journey (map zoom + track + train chalkar jaana).
2. Pehla scene TITLE hai. Uski "places" me wo do jagah do jinse kahani shuru hoti hai,
   taaki front page par NAMED map aaye (sirf dot/pin nahi).
3. Jab narration me SAAL bole to us scene ko "year" banao (digits screen par bade dikhe).
   Jab cheez ek jagah se dusri jagah jaye to "journey" banao.
   Jab insaan/bheed/jaanwar/action aaye to "draw" banao (stick-figure icons).
   Jab roz ki cheez aaye (train, ship, bottle, bag, camera) to "draw" banao, bada diagram.
4. Ek jaisa visual do baar peeche-peeche mat lagao. Kam se kam 1 map/journey, 2 draw,
   1 fact, aur saal ho to 1 year lazimi. Har visual pichhle se alag feel hona chahiye.
5. Har scene me MOTION hoga (renderer progress se animate karta hai), tumhe sirf sahi
   visual chunna hai: fact me number 0 se count-up hoga, timeline ke events ek-ek karke
   aayenge, points ke cards ek-ek karke slide honge, quote ki lines ek-ek karke aayengi,
   big scene me number + title reveal hoga, end me circle banta hai, pin girta hai aur
   FOLLOW stamp lagta hai. Isliye text hamesha chhota rakho: title 2-5 words,
   label 2-4 words, note ek chhoti line. Bada saaf text hi motion me badiya lagta hai.
6. Journey me "mode" sahi do: train ke liye train, jahaz ke liye ship, hawai jahaz ke liye
   plane, oont/karwan ke liye caravan. Map me jab us samay ka border aaj se alag tha to
   "highlight" me un deshon ke ISO3 codes do (jaise IND, PAK, GBR) taaki purana border dikhe.
7. Draw me living chehre: jab log, bheed, cheering, dancing, gaana, daudna, haath hilana
   bole to icons me person_wave, person_run, person_dance, person_point, crowd, cheering,
   dancing, singing, flock, bird use karo (aankhon me dot, chehre par smiley - painting jaisa
   feel). Roz ki cheez aaye (steam engine, ship, bottle, bag, camera) to use bada diagram banao:
   icons me sirf wahi ek bada icon do, doosri chhoti cheez mat milaao.
8. Saal wala scene fact se alag rakho: saal bole to "year" (bada saal + "line opened"),
   ginti/size bole to "fact" (bada number count-up). Timeline tabhi jab 2 se zyada
   events ek saath dikhane hon; points tabhi jab 2-4 zaroori baatein ek-ek karke dikhani hon.
9. Aakhri scene END hai ("Follow for more"), usse pehle wala scene kabhi end jaisa mat banao.

Output EXACTLY:
{{"scenes":[{{"say":"...same sentence...","show":{{...}}}}]}}
"say" har scene me EXACT wahi rakho jo neeche di gayi hai. Sirf "show" badlo.
"""

VISUAL_KEEP = ("title", "draw", "map", "journey", "year", "fact", "quote", "timeline", "points", "big", "end")


# Owner ke past feedback se seekhi hui baatein (channel_lessons.json, git me).
# Ye hardcoded seed hai: jo user ne pehle se bataya, wahi pehle se AI ko pata ho.

def direct_visuals(script: dict, topic: str) -> dict:
    """AI ko poora script do, har scene ka visual plan mangao (ek API call).

    Script pehle se bana hua hai; director sirf har scene ka "show" decide
    karta hai. Agar API fail ho, to purana script hi aage chalega - video
    kabhi nahi rukegi.
    """
    scenes_flat = all_scenes(script)
    if not scenes_flat:
        return script
    lines = []
    for i, sc in enumerate(scenes_flat, 1):
        lines.append(f"{i}. say: {sc.get('say') or ''}")
        cur = (sc.get("show") or {}).get("t", "")
        lines.append(f"   current visual: {cur}")
    prompt = (lesson_block() + design_block() + last_design_note()
              + VISUAL_PROMPT.format(topic=topic, scenes_list="\n".join(lines), motion_presets=", ".join(sorted(motion_presets.AUTO_MOTION)), draw_icons=", ".join(sorted(sketch.ICONS))))
    try:
        data = llm.chat_json(prompt)
    except Exception as exc:  # noqa: BLE001
        print(f"[director] visual plan fail ({exc}); purana visual chalega")
        return script
    if not isinstance(data, dict):
        print("[director] jawab dict nahi aya, purana chalega")
        return script
    new_scenes = data.get("scenes") or []
    if not isinstance(new_scenes, list) or len(new_scenes) != len(scenes_flat):
        print(f"[director] plan ka size galat ({len(new_scenes)} vs {len(scenes_flat)}), purana chalega")
        return script
    cleaned = normalise_scenes(new_scenes, topic)
    if len(cleaned) != len(scenes_flat):
        print(f"[director] normalise ke baad size badla ({len(cleaned)} vs {len(scenes_flat)}), purana chalega")
        return script
    # director ke scenes ki "say" purani wali hi rakho (order/sentence safe)
    for old, new in zip(scenes_flat, cleaned):
        new["say"] = old.get("say") or new.get("say")
    # chapters wali asal jagah me wapas daalo
    flat_new = cleaned
    # _all_scenes asal dicts deta hai; unhi ko update karo
    for old, new in zip(scenes_flat, flat_new):
        old["show"] = new.get("show") or {}
    # title scene ki jagah (places) director deta hai - normalize me title
    # places rakhta hai to theek, warna purani jagah ham script se hi bharte hain
    print(f"[director] visual plan laga: {[ (s.get('show') or {}).get('t') for s in scenes_flat ]}")
    return script


def build_script(topic: str, notes: str = "", lessons: str = "") -> dict:
    """One LLM call -> a 6-9 scene Shorts script for the paper9x16 style.

    ``notes`` is research, ``lessons`` is the weekly style feedback from
    ``learn``. The owner-note and design blocks are Shorts prompt input too, so
    the Shorts director owns all of its own prompt material.
    """
    all_notes = notes
    for extra in (lessons, lesson_block().strip()):
        if extra:
            all_notes = (all_notes + "\n" + extra).strip() if all_notes else extra
    prompt = PAPER_PROMPT.format(topic=topic, notes=all_notes or "(none)")
    if not config.hindi_mode():
        prompt = english_script_prompt(prompt)
    try:
        data = llm.chat_json(prompt)
    except Exception as exc:  # noqa: BLE001 - a fallback keeps the channel alive
        print(f"[shorts] script LLM failed ({exc}); using the safe template script")
        data = {
            "title": topic[:60],
            "hook": topic,
            "tags": ["shorts", "india", "history"],
            "scenes": [
                {"say": f"Did you know this story about {topic}?",
                 "show": {"t": "title", "kicker": "A STORY IN PAPER", "title": topic[:50],
                          "sub": "The full story"}},
                {"say": "It all began at one place, a long time ago.",
                 "show": {"t": "map", "kicker": "ON THE MAP", "places": [{"name": "India"}],
                          "highlight": ["IND"], "caption": "India"}},
                {"say": "Then one thing changed everything.",
                 "show": {"t": "draw", "kicker": "THE PICTURE", "icons": ["book"],
                          "labels": ["the story"]}},
                {"say": "Follow for one new story every day.",
                 "show": {"t": "end", "title": "Follow for more",
                          "sub": "One new story every day."}},
            ],
        }
    scenes = normalise_scenes(data.get("scenes") or [], topic, limit=SCENE_LIMIT)
    # Hindi mode: a Latin word makes the clone voice glitch. One strict retry.
    bad = [sc for sc in scenes if re.search(r"[A-Za-z]{3,}", sc.get("say") or "")] \
        if config.hindi_mode() else []
    if bad:
        print(f"[shorts] {len(bad)} narration lines have Latin words; retrying in Hindi")
        retry_notes = ((all_notes + "\n") if all_notes else "") + (
            "zaroori: pichli baar 'say' me English/roman shabd aa gaye the. "
            "Is baar har 'say' 100% Devanagari Hindi me - ek bhi Latin letter nahi, "
            "angrezi shabd bhi nahi (voice clone unhe tod deta hai).")
        try:
            data2 = llm.chat_json(PAPER_PROMPT.format(topic=topic, notes=retry_notes))
            scenes2 = normalise_scenes(data2.get("scenes") or [], topic, limit=SCENE_LIMIT)
            if scenes2 and len([s for s in scenes2
                                if re.search(r"[A-Za-z]{3,}", s.get("say") or "")]) < len(bad):
                scenes, data = scenes2, data2
        except Exception as exc:  # noqa: BLE001
            print(f"[shorts] Hindi retry failed ({exc}); keeping the first script")
    if not any(sc["show"].get("t") == "end" for sc in scenes):
        if config.hindi_mode():
            scenes.append({"say": "\u0939\u0930 \u0926\u093f\u0928 \u090f\u0915 \u0928\u0908 \u0915\u0939\u093e\u0928\u0940 \u0915\u0947 \u0932\u093f\u090f \u092b\u093c\u0949\u0932\u094b \u0915\u0930\u0947\u0902\u0964",
                           "show": {"t": "end", "title": "Follow for more",
                                    "sub": "One new story every day"}})
        else:
            scenes.append({"say": "Follow for one new story every day.",
                           "show": {"t": "end", "title": "Follow for more",
                                    "sub": "One new story every day."}})
    title = re.sub(r"\s+", " ", str(data.get("title") or topic)).strip()[:60] or topic
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()][:8]
    if not tags:
        tags = ["shorts", "india", "history"]
    return {
        "title": title,
        "style": "paper9x16",
        "voice": "dhvani",
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.3,
        "pause": 0.35,
        "chapterGap": 0.8,
        "pacing": SHORTS_PACING.as_dict(),
        "youtube": {"title": title, "hook": str(data.get("hook") or topic)[:140], "tags": tags},
        "chapters": [{"title": "Main", "scenes": scenes}],
    }
