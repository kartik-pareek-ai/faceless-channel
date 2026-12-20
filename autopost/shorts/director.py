"""Direction of one Short: script prompt, scene plan, visual plan.

The Shorts director owns the vertical format: 6-9 scenes, one title card,
one end card, big on-screen text and drawings that match the narration.
It shares only low-level helpers (LLM client, scene schema, text and
notes) with the long-video director.
"""
from __future__ import annotations

import hashlib
import re

from .. import config, llm, motion_presets, sketch
from ..director_notes import design_block, last_design_note, lesson_block
from ..scene_fields import all_scenes, clean_say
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

# Non-romantic inkreel scenes for topic-driven Shorts (story fallback, news,
# maps, trade, science). These never force the school-romance note/locker look.
TOPIC_SCENE_IDS = [
    "hana_city", "hana_crowd", "hana_phone", "hana_typing", "hana_clouds",
    "hana_room", "hana_face", "hana_golden", "hana_sill", "tally", "twist",
    "back", "black", "hana_end",
]

TOPIC_PROMPT = """Topic: {topic}
Research notes: {notes}

Write one 35-55 second vertical short (YouTube Shorts + Reels) about THIS topic.
Title, narration and scene plan must match the topic and the research facts.
Do NOT turn the topic into a school romance, and do NOT force notes, lockers,
classrooms, textbooks, libraries or a boy-girl love story unless the topic
itself is about those things.

Use ONLY these scene ids: {scenes}
Scene meanings: city/landscape = hana_city, people = hana_crowd, phone = hana_phone,
typing/typing message = hana_typing, clouds/sky/weather = hana_clouds, room = hana_room,
face/emotion = hana_face, golden light/turn = hana_golden, window/silhouette = hana_sill,
numbers/count = tally, surprise/reversal = twist, look back = back, ending = hana_end.

Each scene's "say" must describe what that scene id shows and must be about the topic.
Use a DIFFERENT ordered mix of at least 3 scene ids; never repeat one scene id for every line.
No mystery, no mansion, no random plot. Simple natural spoken English only.
No emotion tags, no stage directions. One idea per scene, 8-16 words per line.
Do not reuse any of these earlier titles: {avoid}

Output EXACTLY this JSON shape:
{{
  "title": "video title, under 60 chars",
  "hook": "one-sentence hook",
  "tags": ["tag1", "tag2", "tag3"],
  "scenes": [
    {{"scene": "one of the allowed scene ids", "say": "one narration sentence, 8-16 words", "quote": "only when a screen shows exact written words"}}
  ]
}}
4 to 5 scenes total. First scene starts the topic story, last scene ends it.
"""

INKREEL_PROMPT = """Topic: {topic}
Research notes: {notes}

Write one short romantic school love story PART (4 to 5 scenes) for a vertical short video.
The renderer draws FIXED ink-handwriting scenes. You must use ONLY these scene ids, each with its meaning:
- locker: a boy opens his locker and a folded note falls out
- note: the note opens, revealing her handwriting
- class: classroom, boy and girl sit apart, he sinks, she writes
- textbook: open textbook page with her taped note
- library: library at 4 PM, clock, shelves, he waits
- book: open book with her sticky note
- door: music room door opens
- room: music room, girl on the window seat
- laugh: both laughing together
- street: next morning walk to school, he runs to catch up

Characters: only "boy" and "girl". Story: a simple, emotional, romantic school love story
(ladka, ladki, school me milna, notes, books, classroom, library, street). 4 to 5 scenes.
Each scene's "say" must describe what that scene's visual shows (match the scene id).
Use a MIX of scenes so the video shows different places and the boy/girl characters (classroom, library, street, room, laugh) - do not reuse the same scene id for every line.
If a scene shows a written thing (note, textbook, book, blackboard, phone, letter), include a "quote" field with the EXACT words that appear on that written thing, matching what the narration says. The quote must be short (1-3 lines). Otherwise omit "quote".
No mystery, no mansion, no global race, no random plot. Simple English, one idea per scene.
Narration: natural spoken English only, with contractions (I'm, you're, don't), short speakable sentences, commas and ellipses where a breath is needed. No emotion tags, no stage directions.

Output EXACTLY this JSON shape:
{{
  "title": "video title, under 60 chars",
  "hook": "one-sentence hook",
  "tags": ["tag1", "tag2", "tag3"],
  "scenes": [
    {{"scene": "locker", "say": "one narration sentence, 8-16 words", "quote": "exact words on the note (only if written)"}}
  ]
}}
"scene" must be one of the ids above. 4 to 5 scenes total.
"""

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


WRITTEN_SCENES = {"note", "textbook", "book", "black"}


def extract_quote(say: str) -> str | None:
    """Extract a quoted written phrase from a narration line, if present."""
    import re
    m = re.search(r'["\u201c\u201d\u2018\u2019]([^"\u201c\u201d\u2018\u2019]{2,80})["\u201c\u201d\u2018\u2019]', say or "")
    if m:
        return m.group(1).strip()
    # fallback: text after "wrote" / "said" / "read"
    m = re.search(r'(?:wrote|written|said|read|taped|left)\s+(.+?)[.!?]?$', say or "", re.I)
    if m:
        words = m.group(1).strip().strip(chr(39)+chr(34)+chr(92)+". ").split()
        if 1 <= len(words) <= 8:
            return " ".join(words[:4]).strip(chr(39)+chr(34)+chr(92)+". ")
    return None


def match_scene_to_line(say: str) -> str | None:
    """Pick the scene id from strong location/object keywords, or None.

    Only strong keywords override the LLM's choice. Weak words (smile, note,
    laugh) do not, so a valid LLM scene is preserved.
    """
    low = (say or "").lower()
    if "textbook" in low or "taped note" in low:
        return "textbook"
    if "library" in low:
        return "library"
    if "classroom" in low or "class" in low:
        return "class"
    if "street" in low or "walk" in low or "morning" in low:
        return "street"
    if "locker" in low:
        return "locker"
    if "music room" in low or "door" in low:
        return "door"
    if "book" in low or "sticky" in low:
        return "book"
    # room is weak; only match if not already a stronger scene
    if "room" in low and "music" not in low:
        return "room"
    return None


def is_bad_line(say: str) -> bool:
    """True if the narration looks garbled or non-natural."""
    if not say:
        return True
    low = say.lower()
    bad_phrases = ["here is he", "here is she", "in a line", "here is he finds",
                   "here is she finds", "double", "random"]
    if any(p in low for p in bad_phrases):
        return True
    # double capital mid-sentence (e.g. "He finds a taped")
    import re
    if re.search(r"[a-z]\s+[A-Z][a-z]+\s+[a-z]+\s+[A-Z]", say):
        return True
    # too many words or too few
    words = say.split()
    if len(words) < 4 or len(words) > 22:
        return True
    # sentence must start with capital and end with punctuation
    if not (say[0].isupper()):
        return True
    return False


def validate_script_quotes(script: dict) -> None:
    """Raise if any written scene lacks an exact quote."""
    for sc in (script.get("chapters") or [{}])[0].get("scenes") or script.get("scenes") or []:
        sid = sc.get("scene")
        if sid in WRITTEN_SCENES and not (sc.get("quote") or sc.get("show", {}).get("quote")):
            raise ValueError(f"written scene '{sid}' has no quote: {sc.get('say')}")


def scene_sequence(script: dict) -> list[str]:
    """Ordered scene ids for a generated Shorts script."""
    try:
        scenes = all_scenes(script)
    except Exception:  # noqa: BLE001
        scenes = []
    out = []
    for sc in scenes or []:
        if isinstance(sc, dict):
            sid = sc.get("scene")
            if sid:
                out.append(str(sid))
    return out


def is_novel_scene_sequence(sequence, previous_sequences=None) -> bool:
    """True when this ordered scene list has not been used before."""
    seq = tuple(str(x) for x in (sequence or []) if str(x).strip())
    prev = {tuple(str(y) for y in (p or []) if str(y).strip())
            for p in (previous_sequences or [])}
    return seq not in prev and bool(seq)


def title_key(value) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def slug_key(value) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"-\d{8}-\d{6}$", "", text)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def duplicate_reason(script: dict, *, titles=None, slugs=None, concepts=None,
                     sequences=None) -> str:
    """Return why this script repeats an earlier video, or '' when it is new."""
    if not isinstance(script, dict):
        return ""
    title = title_key(script.get("title"))
    if title and title in {title_key(x) for x in (titles or []) if title_key(x)}:
        return "title"
    slug = slug_key(script.get("slug"))
    if slug and slug in {slug_key(x) for x in (slugs or []) if slug_key(x)}:
        return "slug"
    concept = title_key(script.get("concept"))
    if concept and concept in {title_key(x) for x in (concepts or []) if title_key(x)}:
        return "concept"
    if isinstance(script.get("scene_sequence"), (list, tuple)):
        seq = tuple(str(x) for x in script.get("scene_sequence") if str(x).strip())
    else:
        seq = tuple(scene_sequence(script))
    prev = {tuple(str(y) for y in (p or []) if str(y).strip())
            for p in (sequences or [])}
    if seq and seq in prev:
        return "scene sequence"
    return ""


def is_duplicate_script(script: dict, *, titles=None, slugs=None, concepts=None,
                        sequences=None) -> bool:
    return bool(duplicate_reason(script, titles=titles, slugs=slugs,
                                 concepts=concepts, sequences=sequences))


_ROMANTIC_FALLBACK = {
    "locker": ("He opened his locker and a folded note fell out.", None),
    "note": ("She had written meet me at the library after class.", "Meet me at the library."),
    "class": ("They sat apart in class but he could not focus.", None),
    "textbook": ("He found a taped note inside his textbook.", "Meet me at four."),
    "library": ("At four in the library he waited for her.", None),
    "book": ("He opened the book and found her sticky note.", "Wait for me."),
    "door": ("The music room door opened slowly.", None),
    "room": ("She sat on the window seat in the music room.", None),
    "laugh": ("They laughed together until the bell rang.", None),
    "street": ("Next morning he ran to catch up with her.", None),
}

_ROMANTIC_SEQUENCES = [
    ["locker", "note", "class", "library"],
    ["note", "textbook", "library", "street"],
    ["class", "book", "door", "room"],
    ["locker", "class", "book", "laugh"],
    ["note", "library", "door", "street"],
]

_TOPIC_SEQUENCES = [
    ["hana_city", "tally", "hana_phone", "twist", "hana_end"],
    ["hana_clouds", "hana_crowd", "hana_typing", "hana_face", "hana_golden"],
    ["hana_phone", "hana_crowd", "tally", "twist"],
    ["hana_sill", "hana_city", "hana_clouds", "hana_face", "hana_end"],
    ["hana_typing", "hana_phone", "hana_golden", "back"],
]


def _stable_seed(text: str) -> int:
    return int(hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:8], 16)


def _short_topic(topic: str, limit: int = 10) -> str:
    words = str(topic or "this story").split()
    return " ".join(words[:limit]).strip(" .,-:;") or "this story"


def _unique_title(base: str, avoid_titles=None, variation_seed: int = 0) -> str:
    title = re.sub(r"\s+", " ", str(base or "")).strip()[:60] or "Short story"
    avoid = {title_key(x) for x in (avoid_titles or []) if title_key(x)}
    if title_key(title) not in avoid:
        return title
    for n in range(1, 30):
        suffix = f" - Angle {variation_seed + n}"
        room = max(10, 60 - len(suffix))
        candidate = title[:room].rstrip() + suffix
        if title_key(candidate) not in avoid:
            return candidate
    return title


def _pick_sequence(sequences, previous=None, seed: int = 0):
    prev = {tuple(str(y) for y in (p or []) if str(y).strip()) for p in (previous or [])}
    start = seed % len(sequences)
    for offset in range(len(sequences)):
        seq = sequences[(start + offset) % len(sequences)]
        if tuple(seq) not in prev:
            return list(seq)
    return list(sequences[start])


def _topic_fallback_script(topic: str, variation_seed: int = 0,
                           previous_scene_sequences=None, avoid_titles=None) -> dict:
    seed = _stable_seed(topic) + int(variation_seed or 0)
    seq = _pick_sequence(_TOPIC_SEQUENCES, previous_scene_sequences, seed)
    short = _short_topic(topic)
    lines = [
        f"Here is the story behind {short}.",
        f"The key facts about {short} explain why it matters.",
        f"One detail shows how {short} works in real life.",
        f"From cause to effect, {short} connects the dots.",
        f"Follow for more clear stories about {short}.",
    ]
    scenes = []
    for i, sid in enumerate(seq):
        scenes.append({
            "scene": sid,
            "say": lines[i % len(lines)],
            "show": {"t": "big", "title": short[:40]},
        })
    title = _unique_title(topic, avoid_titles, variation_seed)
    tags = ["shorts", "explained", "news"]
    return {
        "title": title,
        "hook": str(topic)[:140],
        "tags": tags,
        "scenes": scenes,
    }


def _romantic_fallback_script(topic: str, variation_seed: int = 0,
                              previous_scene_sequences=None, avoid_titles=None) -> dict:
    seed = _stable_seed(topic) + int(variation_seed or 0)
    seq = _pick_sequence(_ROMANTIC_SEQUENCES, previous_scene_sequences, seed)
    scenes = []
    for sid in seq:
        say, quote = _ROMANTIC_FALLBACK.get(sid, ("They kept walking toward the school gate.", None))
        entry = {"scene": sid, "say": say}
        if quote:
            entry["quote"] = quote
        scenes.append(entry)
    title = _unique_title(topic, avoid_titles, variation_seed) or "A school story"
    return {
        "title": title,
        "hook": str(topic)[:140],
        "tags": ["shorts", "romance", "school"],
        "scenes": scenes,
    }


def build_script(topic: str, notes: str = "", lessons: str = "",
                part_number: int | None = None, total_parts: int | None = None,
                previous_scene_sequences=None, topic_mode: bool = False,
                avoid_titles=None, avoid_scene_sequences=None,
                variation_seed: int = 0, force_fallback: bool = False) -> dict:
    """One LLM call -> a 4-5 scene Shorts script.

    ``notes`` is research, ``lessons`` is weekly style feedback. By default the
    script uses the inkreel romantic scene binding (multi-part story parts).
    ``topic_mode=True`` writes a topic-driven short with non-romantic scenes;
    use it when the story system falls back to a research topic.
    """
    from .. import inkreel_render

    previous_all = list(previous_scene_sequences or []) + list(avoid_scene_sequences or [])
    all_notes = notes
    for extra in (lessons, lesson_block().strip()):
        if extra:
            all_notes = (all_notes + "\n" + extra).strip() if all_notes else extra

    variation_lines = []
    if part_number is not None and total_parts is not None:
        variation_lines.append(f"This is part {part_number} of {total_parts}; it must feel different from the other parts.")
    if previous_all:
        rendered = "; ".join(" -> ".join(str(x) for x in seq) for seq in previous_all)
        variation_lines.append("Previous videos already used these scene sequences: " + rendered)
        variation_lines.append("Use a different ordered mix of scenes and story beats. Do not repeat the same sequence or the same story beats.")
    if avoid_titles:
        variation_lines.append("Do not reuse these titles: " + "; ".join(str(t) for t in avoid_titles[:20]))
    variation_lines.append("VARIATION RULE: every part must change scene order, events and lines; never re-render the same script with only narration changed.")
    if variation_lines:
        variation_note = "\n".join(variation_lines)
        all_notes = (all_notes + "\n" + variation_note).strip() if all_notes else variation_note

    if topic_mode:
        prompt = TOPIC_PROMPT.format(
            topic=topic, notes=all_notes or "(none)",
            scenes=", ".join(TOPIC_SCENE_IDS),
            avoid="; ".join(str(t) for t in (avoid_titles or [])[:20]) or "(none)",
        )
        allowed = set(TOPIC_SCENE_IDS)
        fallback_ids = list(TOPIC_SCENE_IDS)
    else:
        prompt = INKREEL_PROMPT.format(topic=topic, notes=all_notes or "(none)")
        allowed = set(inkreel_render.ROMANTIC_SCENES)
        fallback_ids = ["locker", "note", "class", "textbook", "library"]

    data = None
    if not force_fallback:
        for attempt in range(3):
            try:
                if topic_mode:
                    candidate = llm.chat_json(prompt if attempt == 0 else prompt + "\n\nIMPORTANT: stay on the topic, use a different ordered scene mix, and use simple natural English only. Retry attempt %d." % (attempt + 1))
                else:
                    candidate = llm.chat_json(prompt if attempt == 0 else prompt + "\n\nIMPORTANT: every scene with a written note/book/page/phone MUST include a short 'quote' field with the exact words shown. Use simple natural English only, no garbled phrases. Retry attempt %d." % (attempt + 1))
                # validate narration quality before accepting
                bad = False
                for sc in (candidate.get("scenes") or []):
                    if isinstance(sc, dict) and is_bad_line(str(sc.get("say") or "")):
                        bad = True
                        break
                if bad and attempt < 2:
                    print(f"[shorts] bad narration line; retry {attempt + 1}")
                    continue
                data = candidate
                break
            except Exception as exc:  # noqa: BLE001
                print(f"[shorts] script LLM failed ({exc}); retry {attempt + 1}")
    if data is None:
        if topic_mode:
            print("[shorts] script LLM failed; using topic-driven fallback")
            data = _topic_fallback_script(topic, variation_seed, previous_all, avoid_titles)
        else:
            print("[shorts] script LLM failed; using varied inkreel fallback")
            data = _romantic_fallback_script(topic, variation_seed, previous_all, avoid_titles)

    raw_scenes = data.get("scenes") or []
    scenes = []
    for i, sc in enumerate(raw_scenes[:5]):
        if not isinstance(sc, dict):
            continue
        raw_say = clean_say(str(sc.get("say") or ""))
        if not raw_say:
            continue
        if topic_mode:
            sid = str(sc.get("scene") or "")
            if sid not in allowed:
                sid = fallback_ids[i % len(fallback_ids)]
            if is_bad_line(raw_say):
                raw_say = _topic_fallback_script(topic, variation_seed, previous_all, avoid_titles)["scenes"][i % len(_TOPIC_SEQUENCES[0])]["say"]
            entry = {"say": raw_say, "show": {"t": "big", "title": _short_topic(topic)[:40]}, "scene": sid}
            quote = sc.get("quote")
            if isinstance(quote, str) and quote.strip():
                entry["quote"] = quote.strip()
            scenes.append(entry)
            continue
        # scene id must match the narration; override LLM if mismatched
        matched = match_scene_to_line(raw_say)
        # Replace garbled lines with a clean default for that scene.
        if is_bad_line(raw_say):
            defaults = {sid: line for sid, (line, _quote) in _ROMANTIC_FALLBACK.items()}
            key = matched or str(sc.get("scene") or "")
            say = defaults.get(key, "He smiled and kept walking.")
        else:
            say = raw_say
        sid = sc.get("scene")
        if matched is not None:
            sid = matched
        if sid not in allowed:
            sid = fallback_ids[i % len(fallback_ids)]
        entry = {"say": say, "show": {"t": "big", "title": topic[:40]}, "scene": sid}
        quote = sc.get("quote")
        if isinstance(quote, str) and quote.strip():
            entry["quote"] = quote.strip()
        elif isinstance(quote, list):
            ql = [str(q).strip() for q in quote if str(q).strip()]
            if ql:
                entry["quote"] = ql
        # Guarantee: written scenes must carry an exact quote. Extract from say
        # if the LLM omitted it; never fall back to the full narration.
        if sid in WRITTEN_SCENES and "quote" not in entry:
            q = extract_quote(say)
            if q:
                entry["quote"] = q
            else:
                # last resort: a short slice of the spoken line, never the whole line
                entry["quote"] = " ".join(say.split()[:4])
        scenes.append(entry)

    if topic_mode:
        # Never accept a note-style/duplicate scene mix on a topic-driven short.
        sids = [str(sc.get("scene") or "") for sc in scenes]
        if len(scenes) < 3 or len(set(sids)) < 2 or any(s in WRITTEN_SCENES or s in ("locker", "class", "library", "street") for s in sids):
            data = _topic_fallback_script(topic, variation_seed, previous_all, avoid_titles)
            scenes = [{"scene": sc["scene"], "say": sc["say"],
                       "show": {"t": "big", "title": _short_topic(topic)[:40]}}
                      for sc in data["scenes"] if isinstance(sc, dict)]
    elif not scenes:
        data = _romantic_fallback_script(topic, variation_seed, previous_all, avoid_titles)
        scenes = [{"scene": sc["scene"], "say": sc["say"],
                   "show": {"t": "big", "title": topic[:40]},
                   **({"quote": sc["quote"]} if sc.get("quote") else {})}
                  for sc in data["scenes"] if isinstance(sc, dict)]

    # Guarantee: no written scene may proceed without an exact quote.
    if not topic_mode:
        try:
            validate_script_quotes({"chapters": [{"scenes": scenes}]})
        except ValueError as exc:
            print(f"[shorts] quote validation failed: {exc}")
            raise
    title = re.sub(r"\s+", " ", str(data.get("title") or topic)).strip()[:60] or topic
    title = _unique_title(title, avoid_titles, variation_seed)
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()][:8]
    if not tags:
        tags = ["shorts", "explained", "news"] if topic_mode else ["shorts", "romance", "school"]
    return {
        "title": title,
        "topic": topic,
        "concept": topic,
        "style": "paper9x16",
        "voice": config.voice(),
        "speed": 0.95,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.3,
        "pause": 0.35,
        "chapterGap": 0.8,
        "pacing": SHORTS_PACING.as_dict(),
        "youtube": {"title": title, "hook": str(data.get("hook") or topic)[:140], "tags": tags},
        "chapters": [{"title": "Main", "scenes": scenes}],
    }
