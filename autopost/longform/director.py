"""Direction of a long video: five chapters, 6-9 minutes, landscape.

A long video is not a stretched Short. It has its own chapter plan, its
own scene counts and pacing, its own visual prompt, and its own render
spec. It shares only low-level helpers with the Shorts system.
"""
from __future__ import annotations

import re

from .. import config, llm, motion_presets, scene_schema, sketch, voice
from ..director_notes import design_block, last_design_note, lesson_block
from ..scene_schema import LONG_TEMPLATES
from .pacing import LONG_PACING, MAX_SCENES_PER_CHAPTER, MIN_SCENES_PER_CHAPTER

LONG_PROMPT = """Topic: {topic}
Research notes: {notes}
Research rules: use facts only from the research brief in the notes above. Do not invent unsupported dates, numbers, names, places or quotes. Keep disputed facts disputed or leave them out.
Write a 6 to 9 minute LONG DOCUMENTARY in PAPER COLLAGE style (aged cream paper,
torn cards, tape, halftone dots, ink wash, one crimson accent, big condensed type).
Calm and premium, not loud. Landscape YouTube video.
Narration: Hindi (Devanagari script) natural narrator style. Simple words. One idea per scene.
Tell a full story with turns, not a list of facts.
Structure:
- 5 chapters. Har chapter 12-16 scenes. Total 60-80 scenes.
- Pehla scene: title (hook). Aakhri scene: end (Follow for more).
- Har chapter ke beech me ek "big" scene (PART 2 / naya turn) lagao.
EMOTION TAGS (har "say" ke bilkul shuruat me ek tag zaroor lagao, Devanagari Hindi me):
- [NORMAL] = aam baat, kahani sunana, samjhana.
- [EXCITED] = khushi, jeet, wow moment, energy wali line.
- [SAD] = dukh, bichhadna, haar, emotional line.
- [ANGRY] = gussa, faisla, tension/suspense wali line.
- Tag ke baad asli Hindi line likho. Aur bhi tags chalenge: [SURPRISE]=hairani, [WHISPER]=raaz/fusfusana, [FIRM]=pakka faisla, [WARM]=dostana sahara, [QUESTION]=sawal hook, [SHOUT]=chetaavni. Example: "[EXCITED] वाह! कमाल हो गया!"
- Poora "say" shuddh Hindi (Devanagari) me likho. English words kam se kam rakho.
Har scene ka "say": 1-2 sentences, 25-40 words. Poori script 1100-1500 words (6-9 min).
Numbers words me likho ("eighteen fifty three"), digits sirf value/year fields me.
Scene templates (sirf yehi t use karo, har scene me ek):
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}],"caption":"Delhi to Jaipur"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened (no digits)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"one short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}
Rules (Shorts wale hi rules, bas lambe video ke liye):
- Har chapter me kam se kam 4 draw scenes, 1 map ya journey, 1 fact/quote/timeline.
- Ek hi type ke 2 scenes peeche-peeche mat rakho.
- DRAW icons: {draw_icons}
- LIVING CREATURES: jab narration me logon/bheed/jaanwar/action aaye, draw me
  person_wave, person_run, crowd, flock, bird, horse, elephant, camel, fish, snake lagao.
  Stick figures ke chehre par aankh dot + smile code khud banta hai.
- JOURNEY: jab cheez ek jagah se dusri jagah jati hai to journey scene lagao.
- YEAR: jab saal aaye to year scene, bada saal screen par.
- Har text short: title 2-5 words, label 2-5 words.
- Output EXACTLY ek JSON object, no markdown:
{{"title":"under 60 chars","hook":"one sentence","tags":["t1","t2"],
  "chapters":[{{"title":"Chapter 1","scenes":[{{"say":"...","show":{{"t":"title",...}}}}}}]}}
Lessons (pehle ke videos se seekha, follow karo):
{lessons}"""

CHAPTER_PROMPT = """Topic: {topic}
Research notes: {notes}
Use facts only from this chapter's supported evidence in the research brief. Do not repeat facts used in earlier chapters and do not invent unsupported dates, numbers, names, places or quotes.
Chapter {num} of {total}: "{chapter_title}"
Previous chapters (do NOT repeat): {prev_titles}
Story so far (last lines): {story_so_far}
Write ONLY this chapter: {min_scenes} to {max_scenes} scenes (never fewer than {min_scenes},
never more than {max_scenes}), each 1-2 sentences (22-32 words) IN HINDI (Devanagari script),
narrator style. Numbers words me likho ("अठारह सौ तिरपन"), digits sirf value/year fields me.
Scene templates (sirf yehi t, har scene me ek):
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"BIG TITLE","sub":"one short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"two to four words","icons":["ship","port"],"labels":["a port","cargo"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}],"caption":"Delhi to Jaipur"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened (no digits)"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT HAPPENED","title":"short title","items":[{{"text":"short point"}}]}}
- compare:  {{"t":"compare","kicker":"SIDE BY SIDE","title":"short title","left":{{"title":"Before","items":[{{"text":"short point"}}]}},"right":{{"title":"After","items":[{{"text":"short point"}}]}}}}
  (only when the narration really contrasts two things: then, now; cost, gain)
- chart:    {{"t":"chart","kicker":"BY THE NUMBERS","title":"short title","unit":"%","bars":[{{"label":"short","value":64}},{{"label":"short","value":41}}]}}
  (only when the narration gives two or more numbers that share a unit; max 5 bars)
- big:      {{"t":"big","n":{num},"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}
Rules:
- Pehla scene: chapter 1 me title, sirf aakhri chapter me end. Beech me har chapter ki
  shuruaat big scene se karo (naya PART).
- Har chapter me kam se kam 4 draw scenes (jo cheez narration me aaye, usi ki drawing),
  1 map/journey, 1 fact/quote/timeline. Drawing pehle rakho.
- compare aur chart sirf tab jab narration me sach me tulna (do cheezein) ya do se zyada
  aankde hon. Warna wahi purane templates rakho. Har chapter me compare/chart zaroori nahi.
- Ek hi type peeche-peeche mat rakho.
- DRAW icons inhi me se: {draw_icons}
- Jab logon/bheed/jaanwar/action aaye to draw me person_wave, crowd, flock, bird,
  horse, elephant lagao.
- Jab cheez ek jagah se dusri jaye to journey. Jab saal aaye to year scene.
- Har text short: title 2-5 words.
EMOTION TAGS (har "say" ke bilkul shuruat me ek tag zaroor):
- [NORMAL] = aam baat / samjhana. [EXCITED] = khushi/jeet/wow.
- [SAD] = dukh/bichhadna. [ANGRY] = gussa/tension.
- Aur bhi tags chalenge: [SURPRISE]=hairani, [WHISPER]=raaz/fusfusana, [FIRM]=pakka faisla, [WARM]=dostana sahara, [QUESTION]=sawal hook, [SHOUT]=chetaavni. Example: "[EXCITED] वाह! कमाल हो गया!"
- Output EXACTLY ek JSON object, no markdown:
{{"scenes":[{{"say":"...","show":{{...}}}}]}}
Lessons: {lessons}"""

CHAPTER_PLAN = [
    "Shuruaat: pehle kya tha, aur ye kahani kyun shuru hui",
    "Beech ka sangharsh: mushkilein, paisa, log, rukawat",
    "Woh din: sabse bada pal, jab sab badal gaya",
    "Asar: iske baad kya-kya badla, kis-kis ki zindagi",
    "Aaj: woh cheez aaj kahan khadi hai, aur aage kya",
]

DEMO_SCRIPT = {
    "title": "Chandrayaan: Bharat Ka Chaand Tak Safar",
    "hook": "23 August 2023 ko Bharat ka Chandrayaan-3 chaand ke dakshini hisse par utra.",
    "tags": ["india", "space", "chandrayaan", "isro", "moon"],
    "voice_engine": "dhvani",
    "voice": "dhvani",
    "speed": 0.98,
    "music": "auto",
    "chapters": [
        {"title": "Demo", "scenes": [
            {"say": "[EXCITED] बाइस तेईस अगस्त दो हज़ार तेईस को भारत का चंद्रयान तीन चाँद के दक्षिणी हिस्से पर उतरा।",
             "show": {"t": "title", "kicker": "CHANDRAYAAN-3", "title": "Chaand Par Bharat", "sub": "23 August 2023"}},
            {"say": "[NORMAL] ये सफ़र आसान नहीं था। चाँद की सतह पर उतरना दुनिया के सबसे मुश्किल कामों में से एक माना जाता है।",
             "show": {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
                      "places": [{"name": "Sriharikota"}, {"name": "Moon"}], "caption": "Earth to Moon"}},
            {"say": "[EXCITED] जैसे ही लैंडर छुआ, पूरे देश में खुशी की लहर दौड़ गई। हर घर में तालियाँ बजने लगीं।",
             "show": {"t": "draw", "kicker": "THE MOMENT", "title": "LANDING",
                      "icons": ["rocket", "moon"], "labels": ["the lander", "the moon"]}},
            {"say": "[NORMAL] फ़ॉलो करो, हर हफ़्ते एक और लंबी कहानी, काग़ज़ पर बनी हुई।",
             "show": {"t": "end", "title": "Follow for more", "sub": "One long story, twice a week"}},
        ]},
    ],
}

def long_days() -> set[int]:
    """Hafta ke 2 din (default Wed=2, Sun=6 Python weekday). Env LONG_DAYS=2,6"""
    raw = (config.get("LONG_DAYS", "2,6") or "2,6").strip()
    days = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            d = int(part)
            if 0 <= d <= 6:
                days.add(d)
    return days or {2, 6}

def slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:52]
    return slug or "long-video"

def short_title(topic: str) -> str:
    words = re.sub(r"[^A-Za-z ]", " ", topic).split()[:5]
    return " ".join(words).title() or "A True Story"

def _title_card(topic: str) -> dict:
    return {"t": "title", "kicker": "A STORY IN PAPER", "title": short_title(topic),
            "sub": ("ek sacchi kahani" if config.hindi_mode() else "a true story"),
            "places": []}


def _end_card() -> dict:
    return {"t": "end", "title": "Follow for more",
            "sub": "One long story every week"}


def _big_card(n: int, old: dict | None = None) -> dict:
    """A PART card. A usable title from the old card is kept."""
    card = {"t": "big", "n": n, "kicker": "PART",
            "title": "the story continues", "sub": "next turn"}
    title = str((old or {}).get("title") or "").strip()
    if title and (old or {}).get("t") not in ("title", "end"):
        card["title"] = title[:44]
    return card


def apply_chapter_boundaries(chapters: list[dict], topic: str = "",
                             start: int = 0, total: int | None = None) -> list[dict]:
    """Give every chapter its opening and closing card. Only ``show`` changes.

    Chapter 1 opens on the title card; chapters 2-5 open on PART 2 to PART 5.
    Chapters 1-4 close on a PART card that names the NEXT chapter, so chapter 1
    closes on PART 2 and chapter 2 opens on PART 2. The last chapter closes on
    the end card, and it is the only chapter that may show an end card at all.

    ``start`` and ``total`` let one chapter be fixed on its own, like a
    fallback chapter, and still know its place in the video.
    """
    if not chapters:
        return chapters
    total = total or len(chapters)
    final = total - 1
    for offset, ch in enumerate(chapters):
        ci = start + offset
        is_final = ci == final
        scenes = [sc for sc in (ch.get("scenes") or []) if isinstance(sc, dict)]
        if not scenes:
            continue
        for sc in (scenes[0], scenes[-1]):
            sc.setdefault("show", {})
        # A follow card in the middle of the story becomes a part card that
        # announces the next chapter.
        if not is_final:
            for sc in scenes:
                if (sc.get("show") or {}).get("t") == "end":
                    sc["show"] = _big_card(ci + 2)
        want_first = "title" if ci == 0 else "big"
        if scenes[0]["show"].get("t") != want_first:
            scenes[0]["show"] = (_title_card(topic) if ci == 0
                                  else _big_card(ci + 1, scenes[0]["show"]))
        elif want_first == "big":
            scenes[0]["show"]["n"] = ci + 1
        want_last = "end" if is_final else "big"
        if scenes[-1]["show"].get("t") != want_last:
            scenes[-1]["show"] = (_end_card() if is_final
                                   else _big_card(ci + 2, scenes[-1]["show"]))
        elif want_last == "big":
            # The closing card names the next chapter: chapter 1 closes on PART 2.
            scenes[-1]["show"]["n"] = ci + 2
    return chapters


def fallback_chapter_scenes(topic: str, ci: int, total_ch: int) -> list[dict]:
    """LLM bilkul fail ho to bhi 12 scenes. HAR chapter ke liye ALAG lines.
    Pehle ek hi 12 beats har chapter me repeat hoti thi (2.5 min wahi
    baat baar-baar). Ab har chapter apni kahani bolta hai."""
    intro_lines = [
        f"[NORMAL] चलिए शुरू करते हैं। {topic} की कहानी में बहुत कुछ छिपा है।",
        f"[NORMAL] अब कहानी आगे बढ़ती है। {topic} के इस हिस्से में सबसे बड़ी चुनौती सामने आई।",
        f"[NORMAL] दिल थाम कर बैठिए। {topic} का ये मोड़ सबसे भावुक है, सुनकर आप हिल जायेंगे।",
        f"[EXCITED] और अब सबसे रोमांचक हिस्सा! {topic} में वो पल आया जिसका सबको इंतज़ार था।",
        f"[NORMAL] कहानी अपने अंतिम चरण में है। {topic} से जो सीख मिली, वो हमेशा काम आएगी।",
    ]
    title_beat = ("draw", intro_lines[ci % 5], {"t": "title", "kicker": "A STORY IN PAPER", "title": short_title(topic), "sub": "ek sacchi kahani", "places": []})
    places = {
        0: [("shuruaat", "[NORMAL] उस समय की दुनिया आज से बिल्कुल अलग थी। हालात मुश्किल थे, साधन कम थे, और आगे बढ़ना एक बड़ी चुनौती माना जाता था।",
             {"t": "map", "kicker": "ON THE MAP", "places": [{"name": "Delhi"}, {"name": "Jaipur"}], "highlight": ["IND"], "caption": "North India"}),
            ("draw", "[NORMAL] एक सवाल सबके मन में था। क्या ये सच में हो पाएगा? किसी को भरोसा नहीं था, और हर कोई जवाब का इंतज़ार कर रहा था।",
             {"t": "draw", "kicker": "THE PICTURE", "title": "lohe ka ghoda?", "icons": ["ship", "port"], "labels": ["the port", "cargo"]})],
        1: [("draw", "[NORMAL] सपने से सच तक का रास्ता आसान नहीं था। पैसा जुगाड़ना पड़ा, रास्ता नापना पड़ा, और हज़ारों मज़दूरों को एक काम पर लगाना पड़ा।",
             {"t": "draw", "kicker": "BUILDING", "title": "kaam shuru", "icons": ["horse", "anchor"], "labels": ["workers", "the site"]}),
            ("fact", "[NORMAL] इसके पीछे बहुत सारा पैसा और पसीना लगा। लेकिन सब जानते थे कि अगर ये रास्ता बन गया तो देश की तस्वीर बदल जाएगी।",
             {"t": "fact", "kicker": "THE NUMBER", "value": "5", "suffix": " saal", "label": "mehnat ka waqt"})],
        2: [("year", "[EXCITED] और फिर वो दिन आया, जिसका सबको लंबे समय से इंतज़ार था। सुबह से ही भीड़ जुटने लगी थी, सबकी आँखें एक ही दिशा में टिकी हुई थीं।",
             {"t": "year", "kicker": "THE YEAR", "year": 2023, "label": "wo khaas din"}),
            ("draw", "[EXCITED] कहीं तालियों की आवाज़ थी, कहीं बच्चों की चीखें। लोग हाथ हिला रहे थे, जैसे कोई अपना ही घर से विदा हो रहा हो।",
             {"t": "draw", "kicker": "THE CROWD", "title": "bheed", "icons": ["crowd", "person_wave"], "labels": ["the crowd", "waving"]})],
        3: [("journey", "[EXCITED] फिर वो पल आया, और सबकी सांसें थम गईं। चारों तरफ से तालियों और जयकारों की आवाज़ आने लगी।",
             {"t": "journey", "kicker": "THE JOURNEY", "mode": "train", "places": [{"name": "Delhi"}, {"name": "Jaipur"}], "caption": "Delhi to Jaipur"}),
            ("quote", "[SAD] कुछ लोग डर भी रहे थे। उन्हें लगा था कि ये भारी लोहे की गाड़ी ज़मीन पर पलट जाएगी, और सफ़र अधूरा रह जायेगा।",
             {"t": "quote", "kicker": "VOICES", "text": "That day, distance itself began to shrink.", "by": "people of India"})],
        4: [("points", "[NORMAL] उस एक छोटे सफ़र ने तीन बड़ी चीज़ें बदल दीं। सफ़र तेज़ हो गया, व्यापार बढ़ा, और दूर बैठे शहर एक-दूसरे के पास आ गये।",
             {"t": "points", "kicker": "WHY IT MATTERS", "title": "three changes", "items": [{"text": "travel became faster"}, {"text": "trade grew"}, {"text": "towns joined cities"}]}),
            ("timeline", "[NORMAL] आज वही छोटी सी लाइन पूरे देश में फैल चुकी है। करोड़ों लोग हर दिन उसी सपने पर सफ़र करते हैं।",
             {"t": "timeline", "kicker": "THE TIMELINE", "title": "how it grew", "events": [{"when": "shuruaat", "label": "pehla kadam"}, {"when": "aaj", "label": "badi kamyabi"}]})],
    }
    beats = [title_beat]
    seen = []
    for _k, say, show in places.get(ci, []):
        beats.append((_k, say, dict(show)))
    # A fallback chapter must still reach 12-16 scenes. These six beats rotate
    # with the chapter, so two chapters do not tell the same lines in order.
    extra_lines = [
        f"[NORMAL] {topic} की इस कहानी में एक और परत है, जिसे अक्सर लोग नहीं देखते।",
        "[NORMAL] उस ज़माने में हर फ़ैसला एक बड़ी कीमत माँगता था, और हर कदम सोच समझ कर लिया जाता था।",
        "[SURPRISE] और तभी कुछ ऐसा हुआ जो किसी ने सोचा भी नहीं था।",
        "[WHISPER] पर्दे के पीछे बहुत सारी बातें चल रही थीं, जिनका ज़िक्र कहीं नहीं था।",
        "[EXCITED] जो लोग साथ खड़े रहे, उन्होंने इतिहास खुद लिख डाला।",
        "[NORMAL] समय बीतता गया, और तस्वीर धीरे-धीरे बदलती गई।",
        "[FIRM] ये कहानी इस बात का सबूत है कि हौसला हारने से कुछ नहीं मिलता।",
        "[WARM] उस दिन के बाद लोगों के दिलों में एक उम्मीद बन गई।",
    ]
    extra_shows = [
        {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
         "places": [{"name": "Delhi"}, {"name": "Jaipur"}], "caption": "the long road"},
        {"t": "draw", "kicker": "THE PICTURE", "title": "the wait",
         "icons": ["hourglass", "book"], "labels": ["the wait", "the story"]},
        {"t": "year", "kicker": "THE YEAR", "year": 2024, "label": "the turning point"},
        {"t": "points", "kicker": "WHY IT MATTERS", "title": "what changed",
         "items": [{"text": "the risk"}, {"text": "the reward"}]},
        {"t": "quote", "kicker": "THE ARGUMENT", "text": "History is made by those who stay.",
         "by": "the story so far"},
        {"t": "fact", "kicker": "THE NUMBER", "value": "5", "suffix": " saal",
         "label": "the years it took"},
    ]
    _start = ci % len(extra_lines)
    for _k, _show in enumerate(extra_shows):
        beats.append((_show["t"].lower(), extra_lines[(_start + _k) % len(extra_lines)],
                      dict(_show)))
    tail_draw = [
        "[NORMAL] उस दौर में दूरियां बहुत बड़ी थीं। एक संदेश भेजने में हफ्ते लग जाते थे, और लोग अपनों से बरसों दूर रह जाते थे।",
        "[NORMAL] काम करने वालों के हाथों में छाले पड़े थे। धरती का सीना चीर कर रास्ता बनाना आसान नहीं था, हर कदम पर मेहनत लगी।",
        "[NORMAL] वहाँ खड़े लोगों की आंखें नम थीं। कोई खुशी से रो रहा था, कोई हैरानी से देख रहा था, सबके चेहरे पर एक ही भाव था।",
        "[NORMAL] वहाँ खड़े लोग हाथ हिलाते रह गये। पल आंखों से ओझल हो गया, लेकिन दिलों में उसकी गूंज बनी रही।",
        "[NORMAL] आज जब हम उसी रास्ते पर चलते हैं, तो लगता है जैसे इतिहास हमारे सामने खड़ा हो। वही जमीन, वही आसमान, बस समय बदल गया है।",
    ]
    tail_big = [
        "[ANGRY] लेकिन असली कहानी तो इसके बाद शुरू होती है। सोचिए, एक छोटी सी लाइन ने पूरे देश को कैसे बदल डाला।",
        "[ANGRY] और फिर वो हुआ, जिसकी किसी को उम्मीद नहीं थी। रुकिए, कहानी का सबसे बड़ा मोड़ अभी बाकी है।",
        "[ANGRY] बस, अब पलटकर मत देखना। जो हुआ, वो इतिहास बन गया, और उसका असर आज तक दिखता है।",
        "[EXCITED] और यहीं से कहानी एक नया मोड़ लेती है। अगला हिस्सा सुनकर आप हैरान रह जायेंगे।",
        "[NORMAL] कहानी अपने आखिरी पड़ाव पर है, लेकिन इसका सबक हमेशा याद रहेगा। छोटी शुरुआत, बड़ा बदलाव।",
    ]
    tail_end = [
        "[NORMAL] फ़ॉलो करो, हर हफ़्ते एक और लंबी कहानी, काग़ज़ पर बनी हुई।",
        "[NORMAL] कहानी यहीं खत्म नहीं होती। फ़ॉलो करो, अगली कहानी और भी बड़ी है।",
        "[SAD] इस कहानी का अंत यहीं है, लेकिन यादें हमेशा रहेंगी। फ़ॉलो करो, ऐसी ही और कहानियां आएंगी।",
        "[EXCITED] वाह! ये थी वो कहानी। फ़ॉलो करो, अगली कहानी इससे भी ज्यादा रोमांचक है!",
        "[NORMAL] इतनी सी कहानी, इतना बड़ा सबक। फ़ॉलो करो, हर हफ़्ते एक नई लंबी कहानी।",
    ]
    _i = ci % 5
    beats.append(("draw", tail_draw[_i],
                  {"t": "draw", "kicker": "THE PICTURE", "title": "still rolling", "icons": ["train", "city"], "labels": ["the train", "the city"]}))
    beats.append(("big", tail_big[_i],
                  {"t": "big", "n": ci + 1, "kicker": "PART", "title": "the story continues", "sub": "next turn"}))
    beats.append(("end", tail_end[_i],
                  {"t": "end", "title": "Follow for more", "sub": "One long story every week"}))
    out = [{"say": say, "show": dict(show)} for _k, say, show in beats]
    for sc in out:
        seen.append(sc["say"][:60])
    return apply_chapter_boundaries([{"title": f"part {ci + 1}", "scenes": out}],
                                    topic, start=ci, total=total_ch)[0]["scenes"]

def fallback_chapter_scenes_en(topic: str, ci: int, total_ch: int) -> list[dict]:
    """English mode fallback: LLM fail ho to bhi har chapter alag lines."""
    part = f"part {ci + 1} of {total_ch}"
    says = [
        f"Let's begin. This is {part} of the story of {topic}.",
        f"In those days, everything was different. The challenges were real, and the path was not easy.",
        f"Hold your breath. This is the most emotional turn of {topic} so far.",
        f"Now for the most exciting part. The moment everyone has been waiting for is here.",
        f"The story is moving toward its final stage. What happens here will stay with you.",
        f"Every step of this journey carried risk, effort, and a little bit of luck.",
        f"People gathered from miles around, all eyes fixed on the same place.",
        f"And then it happened — the moment that changed everything we thought we knew.",
        f"Look at what came next. The impact reached far beyond what anyone expected.",
        f"This chapter of {topic} shows how one decision can reshape an entire era.",
        f"The story of {topic} is not finished yet, but its lessons are already clear.",
        f"Follow for one long story every week, drawn on paper.",
    ]
    kinds = ["title", "map", "draw", "fact", "journey", "draw", "year",
             "quote", "timeline", "draw", "points", "end"]
    shows = {
        "title": {"t": "title", "kicker": "A STORY IN PAPER", "title": short_title(topic),
                  "sub": "a true story", "places": []},
        "map": {"t": "map", "kicker": "ON THE MAP", "places": [{"name": "Delhi"}, {"name": "Mumbai"}],
                "highlight": ["IND"], "caption": "India"},
        "draw": {"t": "draw", "kicker": "THE PICTURE", "title": "the moment",
                 "icons": ["train", "city"], "labels": ["the journey", "the city"]},
        "fact": {"t": "fact", "kicker": "THE NUMBER", "value": str(ci + 1), "suffix": "",
                 "label": "this part of the story"},
        "journey": {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
                    "places": [{"name": "Delhi"}, {"name": "Mumbai"}], "caption": "the route"},
        "year": {"t": "year", "kicker": "THE YEAR", "year": 2024, "label": "the turning point"},
        "quote": {"t": "quote", "kicker": "THE ARGUMENT", "text": "History is made by those who show up.",
                  "by": "the story so far"},
        "timeline": {"t": "timeline", "kicker": "THE TIMELINE", "title": "how it grew",
                     "events": [{"when": "start", "label": "the beginning"},
                                {"when": "now", "label": "today"}]},
        "points": {"t": "points", "kicker": "WHY IT MATTERED", "title": "the stakes",
                   "items": [{"text": "the risk"}, {"text": "the reward"}]},
        "end": {"t": "end", "title": "Follow for more",
                "sub": "One long story every week"},
    }
    out = [{"say": says[k % len(says)], "show": dict(shows[kinds[k % len(kinds)]])}
           for k in range(12)]
    return apply_chapter_boundaries([{"title": f"part {ci + 1}", "scenes": out}],
                                    topic, start=ci, total=total_ch)[0]["scenes"]

def en_prompt(text: str) -> str:
    """English mode me prompt ke Hindi narration/emotion paragraphs swap karo."""
    if config.hindi_mode():
        return text
    return (text
        .replace("IN HINDI (Devanagari script),",
                 "IN ENGLISH,")
        .replace('Numbers words me likho ("अठारह सौ तिरपन")',
                 'Numbers words me likho ("eighteen fifty three")')
        .replace(
            "EMOTION TAGS (har \"say\" ke bilkul shuruat me ek tag zaroor):\n"
            "- [NORMAL] = aam baat / samjhana. [EXCITED] = khushi/jeet/wow.\n"
            "- [SAD] = dukh/bichhadna. [ANGRY] = gussa/tension.\n"
            "- Aur bhi tags chalenge: [SURPRISE]=hairani, [WHISPER]=raaz/fusfusana, "
            "[FIRM]=pakka faisla, [WARM]=dostana sahara, [QUESTION]=sawal hook, "
            "[SHOUT]=chetaavni. Example: \"[EXCITED] वाह! कमाल हो गया!\"",
            "EMOTION TAGS: none — English voice, no tags. Har \"say\" seedha English line."))

def bound_chapter(scenes: list[dict], max_scenes: int = MAX_SCENES_PER_CHAPTER) -> list[dict]:
    """Cut a long chapter to the cap, but always keep its closing scene.

    The closing scene carries the next-part card, or the end card in the last
    chapter, so it must never be cut away.
    """
    if len(scenes) <= max_scenes:
        return scenes
    return scenes[:max_scenes - 1] + [scenes[-1]]


def build_script(topic: str, notes: str = "") -> dict:
    """Chapter-wise LLM calls: har chapter ek call, 12-16 scenes each.
    Ek call me 60 scenes unreliable tha (max_tokens 4000 se cut).
    A chapter with fewer than MIN_SCENES_PER_CHAPTER scenes is retried, and a
    chapter with more than MAX_SCENES_PER_CHAPTER scenes is bounded."""
    from .. import lessons as channel_lessons
    try:
        lessons = "\n".join(str(x) for x in (channel_lessons.load_state().get("lessons") or [])[-12:])
    except Exception:  # noqa: BLE001
        lessons = ""
    chapters: list[dict] = []
    prev_titles: list[str] = []
    story_lines: list[str] = []
    # Chapter plan topic se derive karo: fixed train-plan har topic par repeat nahi.
    plan_templates = [
        ("The beginning: what came before, and why this story started" if not config.hindi_mode() else
         "Shuruaat: pehle kya tha, aur ye kahani kyun shuru hui"),
        ("The middle struggle: problems, money, people, obstacles" if not config.hindi_mode() else
         "Beech ka sangharsh: mushkilein, paisa, log, rukawat"),
        ("The big day: the moment everything changed" if not config.hindi_mode() else
         "Woh din: sabse bada pal, jab sab badal gaya"),
        ("The aftermath: what changed after, whose lives" if not config.hindi_mode() else
         "Asar: iske baad kya-kya badla, kis-kis ki zindagi"),
        ("Today: where it stands now, and what comes next" if not config.hindi_mode() else
         "Aaj: woh cheez aaj kahan khadi hai, aur aage kya"),
    ]
    total_ch = len(plan_templates)
    CHAPTER_PLAN_LOCAL = plan_templates
    title_out = topic
    hook_out = topic
    tags_out = ["india", "history", "documentary", "story"]
    for ci, ch_title in enumerate(CHAPTER_PLAN_LOCAL):
        prompt = en_prompt(CHAPTER_PROMPT.format(
            topic=topic, notes=notes or "(none)",
            num=ci + 1, total=total_ch, chapter_title=ch_title,
            prev_titles="; ".join(prev_titles) or "(none)",
            story_so_far=" ".join(story_lines[-2:]) or "(start of story)",
            draw_icons=", ".join(sorted(sketch.ICONS)),
            lessons=lessons or "(none)",
            min_scenes=MIN_SCENES_PER_CHAPTER,
            max_scenes=MAX_SCENES_PER_CHAPTER,
        ))
        scenes = []
        for attempt in range(3):
            try:
                text = llm.chat_any(prompt)
                data = llm._extract_json(text) or {}
                raw = data.get("scenes") or []
                scenes = normalise_scenes(
                    [sc for sc in raw if isinstance(sc, dict)], topic)
                scenes = bound_chapter(scenes)
                if len(scenes) >= MIN_SCENES_PER_CHAPTER:
                    break
                print(f"[long] chapter {ci+1} short ({len(scenes)} < "
                      f"{MIN_SCENES_PER_CHAPTER}), retry...")
                scenes = []
            except Exception as exc:  # noqa: BLE001
                print(f"[long] chapter {ci+1} fail ({exc}), retry...")
                scenes = []
        if not scenes:
            # LLM 3 attempts fail. Abhi ke liye chapter-wise fallback (har chapter alag).
            # NOTE: fallback har chapter me alag lines deta hai, repeat nahi hoga.
            scenes = (fallback_chapter_scenes_en(topic, ci, total_ch)
                      if not config.hindi_mode() else
                      fallback_chapter_scenes(topic, ci, total_ch))
        chapters.append({"title": ch_title, "scenes": scenes})
        prev_titles.append(ch_title)
        for sc in scenes[-2:]:
            story_lines.append(str(sc.get("say") or "")[:160])
        print(f"[long] chapter {ci+1} ready: {len(scenes)} scenes")
        if ci == 0:
            try:
                ask = ("Reply with ONE JSON only, no markdown: "
                       '{"title":"video title under 60 chars about ' + topic + '",'
                       '"hook":"one sentence hook","tags":["t1","t2"]}')
                t1 = llm._extract_json(llm.chat_any(ask))
                if isinstance(t1, dict) and t1.get("title"):
                    title_out = str(t1["title"]).strip()[:90]
                    hook_out = str(t1.get("hook") or topic).strip()[:200]
                    if t1.get("tags"):
                        tags_out = [str(x).strip() for x in t1["tags"] if str(x).strip()][:8] or tags_out
            except Exception:  # noqa: BLE001
                pass
    # One place enforces the title / part / end cards for every chapter.
    chapters = apply_chapter_boundaries(chapters, topic)
    all_says = [str(sc.get("say") or "").strip() for ch in chapters for sc in ch["scenes"]]
    seen_says = set()
    dups = 0
    for s_line in all_says:
        if s_line[:80] in seen_says:
            dups += 1
        seen_says.add(s_line[:80])
    if dups:
        print(f"[long] WARN: {dups} duplicate say lines script me hain!")
    total_words = sum(len(str(sc.get("say") or "").split()) for ch in chapters for sc in ch["scenes"])
    print(f"[long] script words: {total_words} (target 1050-1400 ~ 5-10 min Hindi narration)")
    flat = [sc for ch in chapters for sc in ch["scenes"]]
    if not any(sc["show"].get("t") == "end" for sc in flat):
        chapters[-1]["scenes"][-1]["show"] = {"t": "end", "title": "Follow for more",
                                               "sub": "One long story every week"}
    return {
        "title": title_out,
        "hook": hook_out,
        "tags": tags_out,
        "style": "paper16x9",
        **voice_meta(),
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.32,
        "pause": 0.42,
        "pacing": LONG_PACING.as_dict(),
        "chapters": chapters,
        "youtube": {"title": title_out, "hook": hook_out, "tags": tags_out},
    }


def normalise_scenes(raw: list, topic: str) -> list[dict]:
    """Clean chapter scenes with the shared schema, with no 9-scene cap.

    A long chapter has 12-16 scenes and starts with its own part card, so the
    title card is not forced here.
    """
    return scene_schema.normalise_scenes(raw, topic, limit=None, force_first_title=False,
                                         extra_templates=LONG_TEMPLATES)


def ensure_draw_scenes(script: dict, topic: str) -> dict:
    """Every long chapter needs at least 4 draw scenes (owner rule).

    When a chapter is short on drawings, the most drawable narration lines
    become draw scenes. Nothing else in the chapter changes.
    """
    for ch in script.get("chapters") or []:
        scenes = ch.get("scenes") or []
        n_draw = sum(1 for sc in scenes if (sc.get("show") or {}).get("t") == "draw")
        need = max(0, 4 - n_draw)
        guard = 0
        while need > 0 and guard < 10:
            guard += 1
            best_i, best_n = -1, 0
            for i, sc in enumerate(scenes):
                # Boundary cards are structure, never drawing material.
                if (sc.get("show") or {}).get("t") in ("draw", "title", "big", "end"):
                    continue
                icons = sketch.icons_for((sc.get("say") or "") + " "
                                         + str((sc.get("show") or {}).get("title", "")))
                if len(icons) > best_n:
                    best_i, best_n = i, len(icons)
            if best_i < 0 or best_n == 0:
                break
            sc = scenes[best_i]
            icons = sketch.icons_for((sc.get("say") or "") + " "
                                     + str((sc.get("show") or {}).get("title", "")))
            old_show = sc.get("show") or {}
            sc["show"] = {"t": "draw", "kicker": "DRAWING",
                          "title": old_show.get("title", "") or "",
                          "icons": icons[:2],
                          "labels": [x.replace("_", " ") for x in icons[:2]]}
            print(f"[long] auto-draw in chapter '{ch.get('title')}' icons={icons[:2]}")
            need -= 1
    return script


def direct_visuals(script: dict, topic: str) -> dict:
    """One visual plan per chapter, with its own long-form prompt.

    The narration never changes here, only ``show``. A failed or wrong-size
    answer keeps the visual the chapter already has, so a long build is never
    blocked by the director.
    """
    header = lesson_block() + design_block() + last_design_note()
    for ch in script.get("chapters") or []:
        scenes = ch.get("scenes") or []
        if not scenes:
            continue
        lines = []
        for i, sc in enumerate(scenes, 1):
            lines.append(f"{i}. say: {sc.get('say') or ''}")
            lines.append(f"   current visual: {(sc.get('show') or {}).get('t', '')}")
        prompt = header + VISUAL_PROMPT.format(
            topic=topic, chapter=str(ch.get("title") or ""),
            scenes_list="\n".join(lines),
            motion_presets=", ".join(sorted(motion_presets.AUTO_MOTION)),
            draw_icons=", ".join(sorted(sketch.ICONS)))
        applied = False
        for _attempt in range(2):
            try:
                data = llm.chat_json(prompt)
            except Exception as exc:  # noqa: BLE001
                print(f"[long-director] chapter '{ch.get('title')}' failed ({exc})")
                break
            if not isinstance(data, dict):
                continue
            raw = data.get("scenes") or []
            if not isinstance(raw, list) or len(raw) != len(scenes):
                continue
            cleaned = normalise_scenes(raw, topic)
            if len(cleaned) != len(scenes):
                continue
            # The chapter's opening and closing cards are structure. The
            # visual director may only change the scenes in between.
            first = dict(scenes[0].get("show") or {})
            last = dict(scenes[-1].get("show") or {})
            for old, new in zip(scenes, cleaned):
                old["show"] = new.get("show") or {}
            if first.get("t") in ("title", "big"):
                scenes[0]["show"] = first
            if last.get("t") in ("big", "end"):
                scenes[-1]["show"] = last
            print(f"[long-director] '{ch.get('title')}' plan applied ({len(scenes)} scenes)")
            applied = True
            break
        if not applied:
            print(f"[long-director] '{ch.get('title')}' keeps its current visuals")
    return script


def voice_meta() -> dict:
    """Engine and voice that the shared voice module will really use."""
    engine = voice.engine()
    return {"voice_engine": engine,
            "voice": "dhvani" if engine == "dhvani" else config.voice()}


VISUAL_PROMPT = """You are the VISUAL DIRECTOR of a faceless LANDSCAPE documentary channel.
These are YouTube long videos: 1920x1080, 6-9 minutes, five chapters of a true story.
The narration is already written for this chapter. For every scene decide WHICH visual
holds a viewer for 25-40 seconds of calm documentary, and answer with ONE JSON object only.

Topic: {topic}
Chapter: {chapter}
Style: paper9x16 - aged cream paper, torn cards, pencil drawings that draw themselves,
real maps on paper, big numbers, one crimson accent. Calm and premium, never loud.

Scenes of this chapter, in order:
{scenes_list}

For every scene choose exactly one "t" from:
title, draw, map, journey, year, fact, quote, timeline, points, big, end
and only the fields that template needs:
- title:    {{"t":"title","kicker":"A STORY IN PAPER","title":"3-5 WORDS","sub":"short line","places":[{{"name":"Delhi"}},{{"name":"Jaipur"}}]}}
- draw:     {{"t":"draw","kicker":"THE PICTURE","title":"2-4 words","icons":["train"],"labels":["steam engine"]}}
- map:      {{"t":"map","kicker":"ON THE MAP","places":[{{"name":"Place"}}],"highlight":["IND"],"caption":"Region"}}
- journey:  {{"t":"journey","kicker":"THE JOURNEY","mode":"train|ship|plane|caravan","places":[{{"name":"Start"}},{{"name":"End"}}],"caption":"Start to End"}}
- year:     {{"t":"year","kicker":"THE YEAR","year":1947,"label":"what happened, no digits"}}
- fact:     {{"t":"fact","kicker":"THE NUMBER","value":"34","suffix":" km","label":"what it means","note":"short line"}}
- quote:    {{"t":"quote","kicker":"THE ARGUMENT","text":"one short sentence","by":"who said it"}}
- timeline: {{"t":"timeline","kicker":"THE TIMELINE","title":"short title","events":[{{"when":"1947","label":"short label"}}]}}
- points:   {{"t":"points","kicker":"WHY IT MATTERS","title":"short title","items":[{{"text":"short point"}}]}}
- compare:  {{"t":"compare","kicker":"SIDE BY SIDE","title":"short title","left":{{"title":"Before","items":[{{"text":"short point"}}]}},"right":{{"title":"After","items":[{{"text":"short point"}}]}}}}
- chart:    {{"t":"chart","kicker":"BY THE NUMBERS","title":"short title","unit":"%","bars":[{{"label":"short","value":64}},{{"label":"short","value":41}}]}}
- big:      {{"t":"big","n":1,"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}

Use compare only when the narration really sets two things against each other. Use chart only
when the narration gives two or more numbers with the same unit, at most five bars.

OPTIONAL VISUAL INTENT (add it only when it genuinely helps, never required):
- "layout": title, part, cards, timeline, stat, quote, map, journey, draw, year, compare, bars, end
- "focus": [x, y] from 0 to 1, where the viewer's eye should land in the frame
- "motion": "pan", "zoom" or "still"
- "transition": {{"name": "fade|dissolve|wipeleft|wiperight|slideleft|circleopen", "seconds": 0.42}}
Put these keys inside "show", next to "t". Never change "say".

DRAW icons (pick from these names only): {draw_icons}
BOT ANIMATION PRESETS (the renderer warps progress with these feels): {motion_presets}

LONG-FORM RULES (different from a short):
1. A long video is watched over minutes, so variety beats speed. Never repeat the same
   template twice in a row. Each chapter needs at least 4 draw scenes, 1 map or journey,
   and 1 fact, quote or timeline.
2. Match the narration. The thing being spoken about is the thing on screen. People,
   crowds, animals and actions become stick-figure draw scenes; objects become one big
   clear diagram; a change of place becomes a journey.
3. Keep the chapter's own opening and closing scenes as they are: a chapter starts with
   its part card and the video ends on the end card. Do not turn them into a title card.
4. Every year that is spoken becomes a year scene. Every distance or number becomes a
   fact, not a sentence on screen.
5. Text stays short: title 2-5 words, label 2-4 words, note one short line. Big clear
   text is what reads well at 1080p across a room.
6. Historical borders: give "highlight" the ISO3 codes of the land that mattered then.

Output EXACTLY:
{{"scenes":[{{"say":"...same sentence...","show":{{...}}}}]}}
Keep the "say" of every scene EXACTLY as given. Change only "show".
"""
LONG_VISUAL_KEEP = ("title", "draw", "map", "journey", "year", "fact", "quote",
                    "timeline", "points", "big", "end")
