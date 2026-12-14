"""Long video (weekly 2x, 5-10 min, YouTube only) - SabScene Daily.
Shorts system ko haath NAHI lagata. Ye alag module hai:
- Topic: research.pick_topic (wahi shared pool, used mark hota hai)
- Script: LLM (4-provider chain) LONG_PROMPT se, 60+ scenes, chapters me.
- Visuals: paper renderer ke scene types reuse (title/draw/map/journey/year/fact/end).
- Voice: Dhvani clone (dm_pipeline.voice_scenes), Bunty ref clone.
- Render: 1920x1080 landscape, paper.build captions_on=False (koi caption plate nahi);
  scenes landscape me dobara draw hote hain chhote helpers se).
Demo mode: --demo chhota script (4 scenes) banakar turant video dega
taaki owner dekh sake. Upload sirf `maybe_long()` se, hafte me 2 din
(Wednesday + Sunday IST, LONG_DAYS env se badal sakte ho).
Usage:
  python -m autopost.long_video daily        # scheduler catchup se call hota hai
  python -m autopost.long_video demo         # chhota demo video, upload nahi
  python -m autopost.long_video demo --upload   # demo video upload karke dikhao
"""
from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from . import config, llm, motion_presets, research, sketch
ROOT = config.ROOT
STUDIO = ROOT / "docmachine" / "studio"
VIDEOS = ROOT / "docmachine" / "videos"
READY = ROOT / "ready"
_win_py = ROOT / ".venv" / "Scripts" / "python.exe"
_posix_py = ROOT / ".venv" / "bin" / "python"
VENV_PY = _win_py if _win_py.exists() else (_posix_py if _posix_py.exists() else Path(sys.executable))
# Landscape size: YouTube long video standard.
LW, LH = 1920, 1080
FPS = 30


def _save_long_state(path: Path, state: dict) -> None:
    """Long upload ka state likho.

    Fail ho to run ko fail dikhao: state na likhne par agle hafte wahi long
    video dobara upload ho sakti hai (duplicate).
    """
    try:
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"long state write failed ({path.name}): {exc}") from exc


def _hindi_mode() -> bool:
    """Hindi script+clone sirf tab jab dono flags ho (locked setup).
    Default: English script + edge-tts voice."""
    return (config.language() == "hindi"
            and config.get("VOICE_ENGINE", "edge").lower() == "dhvani")


def _en_prompt(text: str) -> str:
    """English mode me prompt ke Hindi narration/emotion paragraphs swap karo."""
    if _hindi_mode():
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


LONG_PROMPT = """Topic: {topic}
Research notes (trending headlines, may be empty): {notes}
Write a 6 to 9 minute LONG DOCUMENTARY in PAPER COLLAGE style (aged cream paper,
torn cards, tape, halftone dots, ink wash, one crimson accent, big condensed type).
Calm and premium, not loud. Landscape YouTube video.
Narration: Hindi (Devanagari script) natural narrator style. Simple words. One idea per scene.
Tell a full story with turns, not a list of facts.
Structure:
- 5 chapters. Har chapter 12-16 scenes. Total 60-75 scenes.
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
Chapter {num} of {total}: "{chapter_title}"
Previous chapters (do NOT repeat): {prev_titles}
Story so far (last lines): {story_so_far}
Write ONLY this chapter: 12 scenes, each 1-2 sentences (22-32 words) IN HINDI (Devanagari script),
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
- big:      {{"t":"big","n":{num},"kicker":"PART","title":"short title","sub":"one short line"}}
- end:      {{"t":"end","title":"Follow for more","sub":"one new long story every week"}}
Rules:
- Pehla scene: chapter 1 me title, sirf aakhri chapter me end. Beech me har chapter ki
  shuruaat big scene se karo (naya PART).
- Har chapter me kam se kam 4 draw scenes (jo cheez narration me aaye, usi ki drawing),
  1 map/journey, 1 fact/quote/timeline. Drawing pehle rakho.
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
def _long_days() -> set[int]:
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
def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:52]
    return slug or "long-video"
def build_long_script(topic: str, notes: str = "") -> dict:
    """Chapter-wise LLM calls: har chapter ek call (14 scenes), total 65+ scenes.
    Ek call me 60 scenes unreliable tha (max_tokens 4000 se cut)."""
    from . import lessons as channel_lessons
    try:
        lessons = "\n".join(str(x) for x in (channel_lessons.load_state().get("lessons") or [])[-12:])
    except Exception:  # noqa: BLE001
        lessons = ""
    chapters: list[dict] = []
    prev_titles: list[str] = []
    story_lines: list[str] = []
    # Chapter plan topic se derive karo: fixed train-plan har topic par repeat nahi.
    plan_templates = [
        ("The beginning: what came before, and why this story started" if not _hindi_mode() else
         "Shuruaat: pehle kya tha, aur ye kahani kyun shuru hui"),
        ("The middle struggle: problems, money, people, obstacles" if not _hindi_mode() else
         "Beech ka sangharsh: mushkilein, paisa, log, rukawat"),
        ("The big day: the moment everything changed" if not _hindi_mode() else
         "Woh din: sabse bada pal, jab sab badal gaya"),
        ("The aftermath: what changed after, whose lives" if not _hindi_mode() else
         "Asar: iske baad kya-kya badla, kis-kis ki zindagi"),
        ("Today: where it stands now, and what comes next" if not _hindi_mode() else
         "Aaj: woh cheez aaj kahan khadi hai, aur aage kya"),
    ]
    total_ch = len(plan_templates)
    CHAPTER_PLAN_LOCAL = plan_templates
    title_out = topic
    hook_out = topic
    tags_out = ["india", "history", "documentary", "story"]
    for ci, ch_title in enumerate(CHAPTER_PLAN_LOCAL):
        prompt = _en_prompt(CHAPTER_PROMPT.format(
            topic=topic, notes=notes or "(none)",
            num=ci + 1, total=total_ch, chapter_title=ch_title,
            prev_titles="; ".join(prev_titles) or "(none)",
            story_so_far=" ".join(story_lines[-2:]) or "(start of story)",
            draw_icons=", ".join(sorted(sketch.ICONS)),
            lessons=lessons or "(none)",
        ))
        scenes = []
        for attempt in range(3):
            try:
                text = llm.chat_any(prompt)
                data = llm._extract_json(text) or {}
                raw = data.get("scenes") or []
                scenes = _normalise_long_scenes(
                    [sc for sc in raw if isinstance(sc, dict)], topic)
                # pehle chapter me title pakka, aakhri me end pakka
                if ci == 0 and scenes and scenes[0]["show"].get("t") != "title":
                    scenes[0]["show"] = {"t": "title", "kicker": "A STORY IN PAPER",
                                          "title": _short_title(topic),
                                          "sub": ("ek sacchi kahani" if _hindi_mode()
                                                  else "a true story"),
                                          "places": []}
                if ci == total_ch - 1 and scenes and scenes[-1]["show"].get("t") != "end":
                    scenes[-1]["show"] = {"t": "end", "title": "Follow for more",
                                           "sub": "One long story every week"}
                if len(scenes) >= 9:
                    break
                print(f"[long] chapter {ci+1} chhota aya ({len(scenes)}), retry...")
            except Exception as exc:  # noqa: BLE001
                print(f"[long] chapter {ci+1} fail ({exc}), retry...")
                scenes = []
        if not scenes:
            # LLM 3 attempts fail. Abhi ke liye chapter-wise fallback (har chapter alag).
            # NOTE: fallback har chapter me alag lines deta hai, repeat nahi hoga.
            scenes = (_fallback_chapter_scenes_en(topic, ci, total_ch)
                      if not _hindi_mode() else
                      _fallback_chapter_scenes(topic, ci, total_ch))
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
        "voice_engine": "dhvani",
        "voice": "dhvani",
        "speed": 0.98,
        "music": "auto",
        "musicVolume": 0.17,
        "lead": 0.32,
        "pause": 0.42,
        "chapters": chapters,
        "youtube": {"title": title_out, "hook": hook_out, "tags": tags_out},
    }
def _short_title(topic: str) -> str:
    words = re.sub(r"[^A-Za-z ]", " ", topic).split()[:5]
    return " ".join(words).title() or "A True Story"
def _fallback_chapter_scenes(topic: str, ci: int, total_ch: int) -> list[dict]:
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
    title_beat = ("draw", intro_lines[ci % 5], {"t": "title", "kicker": "A STORY IN PAPER", "title": _short_title(topic), "sub": "ek sacchi kahani", "places": []})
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
    if ci == 0:
        out[0]["show"] = {"t": "title", "kicker": "A STORY IN PAPER", "title": _short_title(topic), "sub": "ek sacchi kahani", "places": []}
    elif out[-1]["show"]["t"] == "end" and ci < total_ch - 1:
        out[-1]["show"] = {"t": "big", "n": ci + 1, "kicker": "PART", "title": "the story continues", "sub": "next turn"}
    return out


def _fallback_chapter_scenes_en(topic: str, ci: int, total_ch: int) -> list[dict]:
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
        "title": {"t": "title", "kicker": "A STORY IN PAPER", "title": _short_title(topic),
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
    if ci < total_ch - 1:
        out[-1]["show"] = {"t": "big", "n": ci + 1, "kicker": "PART",
                           "title": "the story continues", "sub": "next turn"}
    if ci == 0:
        out[0]["show"] = dict(shows["title"])
    return out


def _normalise_long_scenes(raw_scenes: list, topic: str) -> list[dict]:
    """Shorts ke _normalise_paper_scenes ko bina 9-scene cap ke chalao.
    Wo function pehle 9 scenes hi leta hai (Shorts ke liye sahi hai).
    Long me har chapter 12-16 scenes hai, isliye cap hata kar chunks me chalate hain."""
    from . import dm_pipeline
    out: list[dict] = []
    idx = 0
    while idx < len(raw_scenes):
        chunk = raw_scenes[idx:idx + 9]
        cleaned = dm_pipeline._normalise_paper_scenes(chunk, topic)
        # pehla scene title-force sirf pehle chunk me sahi hai; baad me big rakho
        if idx > 0 and cleaned and cleaned[0]["show"].get("t") == "title":
            cleaned[0]["show"]["t"] = "big"
            cleaned[0]["show"].pop("places", None)
        out.extend(cleaned)
        idx += 9
    return out
def _ensure_long_draw_scenes(script: dict, topic: str) -> dict:
    """Long me draw guarantee: har chapter me kam se kam 4 draw scenes.
    Owner maang: jo cheez narration me aaye, uski drawing on-time bane.
    Kam hon to sabse drawable scenes ko draw me badal dete hain."""
    from . import dm_pipeline  # noqa: F401
    for ch in script.get("chapters") or []:
        scenes = ch.get("scenes") or []
        n_draw = sum(1 for sc in scenes if (sc.get("show") or {}).get("t") == "draw")
        need = max(0, 4 - n_draw)
        guard = 0
        while need > 0 and guard < 10:
            guard += 1
            best_i, best_n = -1, 0
            for i, sc in enumerate(scenes):
                tt = (sc.get("show") or {}).get("t")
                if tt in ("draw", "title", "end"):
                    continue
                icons = sketch.icons_for((sc.get("say") or "") + " " + str((sc.get("show") or {}).get("title", "")))
                if len(icons) > best_n:
                    best_i, best_n = i, len(icons)
            if best_i < 0 or best_n == 0:
                break
            sc = scenes[best_i]
            icons = sketch.icons_for((sc.get("say") or "") + " " + str((sc.get("show") or {}).get("title", "")))
            old_show = sc.get("show") or {}
            sc["show"] = {"t": "draw", "kicker": "DRAWING",
                          "title": old_show.get("title", "") or "",
                          "icons": icons[:2],
                          "labels": [x.replace("_", " ") for x in icons[:2]]}
            print(f"[long] auto-draw lagaya chapter '{ch.get('title')}' icons={icons[:2]}")
            need -= 1
    return script
def _direct_long_visuals(script: dict, topic: str) -> dict:
    """AI VISUAL DIRECTOR - Shorts wala hi, par chapter-wise (har chapter ek call).
    Har scene ka say purana hi rehta hai, sirf show badalta hai.
    Fail ho to purana script chalega (video rukegi nahi)."""
    from . import dm_pipeline, motion_presets
    header = (dm_pipeline._lesson_block() + dm_pipeline._design_block()
              + dm_pipeline._last_design_note())
    for ch in script.get("chapters") or []:
        flat = ch.get("scenes") or []
        if not flat:
            continue
        lines = []
        for i, sc in enumerate(flat, 1):
            lines.append(f"{i}. say: {sc.get('say') or ''}")
            lines.append(f"   current visual: {(sc.get('show') or {}).get('t', '')}")
        prompt = header + dm_pipeline.VISUAL_PROMPT.format(
            topic=topic, scenes_list="\n".join(lines),
            motion_presets=", ".join(sorted(motion_presets.AUTO_MOTION)),
            draw_icons=", ".join(sorted(sketch.ICONS)))
        flat_ok = False
        for attempt in range(2):
            try:
                data = dm_pipeline._dm_chat(prompt)
            except Exception as exc:  # noqa: BLE001
                print(f"[long-director] chapter '{ch.get('title')}' fail ({exc})")
                break
            if not isinstance(data, dict):
                continue
            new_scenes = data.get("scenes") or []
            if not isinstance(new_scenes, list) or len(new_scenes) != len(flat):
                continue
            cleaned = _normalise_long_scenes(new_scenes, topic)
            if len(cleaned) != len(flat):
                continue
            # pehle/aakhri scene ki pehchan rakho
            if flat and flat[0]["show"].get("t") == "title" and cleaned[0]["show"].get("t") != "title":
                cleaned[0]["show"] = dict(flat[0]["show"])
            if flat and flat[-1]["show"].get("t") == "end" and cleaned[-1]["show"].get("t") != "end":
                cleaned[-1]["show"] = dict(flat[-1]["show"])
            for old, new in zip(flat, cleaned):
                old["show"] = new.get("show") or {}
            print(f"[long-director] '{ch.get('title')}' plan laga ({len(flat)} scenes)")
            flat_ok = True
            break
        if not flat_ok:
            print(f"[long-director] '{ch.get('title')}' purana visual chalega")
    return script
def voice_long(vdir: Path) -> None:
    """Dhvani voice — Shorts wala hi dm_pipeline.voice_scenes (Dhvani + Kitten backup)."""

    from . import dm_pipeline
    dm_pipeline.voice_scenes(Path(vdir))
# ------------------------------------------------------------------ landscape render
# PORTRAIT PAPER NAHI. Seedha paper scene code landscape canvas par chalta hai:
# paper.set_canvas(1920,1080) ke baad har scene_title/draw/map/journey/year
# poore frame me banta hai, asal animation (pen draw-on, track, train) ke saath.
# Shorts ke liye set_canvas kabhi call nahi hota, isliye Shorts bilkul same rahega.
def build_mp4(vdir: Path, out_name: str | None = None, max_scenes: int | None = None) -> Path:
    """Landscape paper.build: har frame par asal animation, NO captions, music."""
    from . import paper
    vdir = Path(vdir).resolve()
    if max_scenes:
        script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
        kept, count = [], 0
        for ch in script.get("chapters") or []:
            scenes = (ch.get("scenes") or [])[:max_scenes - count]
            if scenes:
                kept.append({"title": ch.get("title", "Chapter"), "scenes": scenes})
                count += len(scenes)
            if count >= max_scenes:
                break
        script["chapters"] = kept
        (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    paper.set_canvas(LW, LH)
    try:
        out = paper.build(vdir, out_name=out_name or f"{vdir.name}.mp4", captions_on=False)
    finally:
        paper.set_canvas(1080, 1920)
    print(f"[long] built landscape {out}")
    return out
def build_demo(upload: bool = False) -> dict:
    """Chhota demo: 4 scenes, voice + video, (upload=False to sirf file)."""
    script = DEMO_SCRIPT
    slug = "demo-long-" + time.strftime("%Y%m%d-%H%M%S")
    vdir = VIDEOS / slug
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    voice_long(vdir)
    out = build_mp4(vdir, out_name="demo-long.mp4")
    result = {"slug": slug, "video": str(out), "title": script["title"]}
    if upload:
        from . import youtube
        vid = youtube.upload(out, script["title"],
                             script["hook"] + "\n\nMade with free tools.",
                             script["tags"], privacy=config.yt_privacy())
        result["youtube_id"] = vid
        print(f"[long] demo uploaded: {vid}")
    return result
def build_weekly_long() -> dict | None:
    """Asli weekly long: topic -> script -> voice -> 16:9 mp4 -> ready/long/. Upload nahi karta."""
    topic = research.pick_long_topic()
    print(f"[long] topic (long pool): {topic}")
    try:
        trends = research.fetch_trends(limit=8)
    except Exception:  # noqa: BLE001
        trends = []
    script = build_long_script(topic, notes="; ".join(trends[:5]))
    script = _direct_long_visuals(script, topic)
    script = _ensure_long_draw_scenes(script, topic)
    slug = _slug(script["title"]) + "-" + time.strftime("%Y%m%d-%H%M%S")
    vdir = VIDEOS / slug
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")

    try:
        voice_long(vdir)
    except Exception as exc:
        raise

    out = build_mp4(vdir, out_name=f"{slug}.mp4")

    meta = {
        "topic": topic, "slug": slug, "title": script["title"],
        "hook": script["hook"], "tags": script["tags"],
        "video": str(out), "style": "paper16x9",
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
    }
    dest = READY / "long" / slug
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copy(out, dest / out.name)
    meta["ready_dir"] = str(dest)
    (dest / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[long] ready -> {dest}")
    return meta

def _upload_long_meta(meta: dict, state_file=None, ready_dir: Path | None = None) -> dict:
    """Ready long meta ko YouTube par upload karo + long_state update + folder saaf.

    meta me saved absolute paths purane runner ke hote hain - isliye video
    hamesha meta.json wali folder me dhundte hain.
    """
    from . import youtube
    state_file = state_path_resolved(state_file)
    base = Path(ready_dir) if ready_dir else None
    if base is None or not base.exists():
        base = Path(meta.get("ready_dir") or "")
    if not base.exists():
        base = Path(meta.get("video") or "").parent
    video = base / f"{meta.get('slug')}.mp4"
    if not video.exists():
        cand = sorted(base.glob("*.mp4")) if base.exists() else []
        if cand:
            video = cand[0]
    ready_dir = base
    vid = youtube.upload(video, meta["title"],
                         (meta.get("hook") or "") + "\n\nMade with free tools.",
                         meta.get("tags") or [], privacy=config.yt_privacy())
    print(f"[long] uploaded: {vid}")
    today = datetime.now().date().isoformat()
    try:
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    except Exception:
        state = {}
    state["uploaded_days"] = sorted(set((state.get("uploaded_days") or []) + [today]))
    state["last"] = {"day": today, "youtube_id": vid, "title": meta["title"]}
    _save_long_state(state_file, state)
    try:
        shutil.rmtree(ready_dir, ignore_errors=True)
    except Exception:
        pass
    try:
        shutil.rmtree(VIDEOS / str(meta.get("slug") or ""), ignore_errors=True)
    except Exception:
        pass
    return {"youtube_id": vid, "title": meta["title"]}


def state_path_resolved(state_file=None):
    return Path(state_file) if state_file else (ROOT / "long_state.json")


def _pending_ready_longs() -> list[Path]:
    """ready/long/ me bane par abhi tak upload na hue long videos."""
    base = READY / "long"
    if not base.exists():
        return []
    return sorted(base.glob("*/meta.json"))


def maybe_long(state_path: Path | None = None) -> dict | None:
    """Scheduler catchup se: aaj LONG_DAYS me hai aur is hafte 2 se kam hue hain to ek long upload karo."""
    state_file = state_path or (ROOT / "long_state.json")
    # Pehle pichle pending ready longs upload karo - build ho chuka tha,
    # bas upload fail hua tha. Naya build tabhi jab koi pending na ho.
    pendings = _pending_ready_longs()
    for meta_path in pendings:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            res = _upload_long_meta(meta, state_file, ready_dir=meta_path.parent)
            print(f"[long] pending ready upload ho gaya: {res.get('youtube_id')}")
            return res
        except Exception as exc:  # noqa: BLE001
            print(f"[long] pending ready upload fail ({meta_path.parent.name}): {exc}")
    if pendings:
        # Upload fail ho raha hai - naya ghanton ka build mat karo, agle run retry
        return None
    today = datetime.now().date()
    if today.weekday() not in _long_days():
        return None
    try:
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    except Exception:  # noqa: BLE001
        state = {}
    # is hafte kitne long hue (Mon-Sun)
    monday = today - __import__("datetime").timedelta(days=today.weekday())
    try:
        hist = [datetime.strptime(d[:10], "%Y-%m-%d").date() for d in (state.get("uploaded_days") or [])]
    except Exception:  # noqa: BLE001
        hist = []
    this_week = [d for d in hist if monday <= d <= today]
    if len(this_week) >= 2 or today.isoformat() in state.get("uploaded_days", []):
        return None
    print("[long] aaj long video ka din hai, ban raha hai...")
    meta = build_weekly_long()

    if not meta or meta.get("pending"):

        return None

    from . import youtube
    video = Path(meta["ready_dir"]) / f"{meta['slug']}.mp4"
    vid = youtube.upload(video, meta["title"],
                         (meta.get("hook") or "") + "\n\nMade with free tools.",
                         meta.get("tags") or [], privacy=config.yt_privacy())
    print(f"[long] uploaded: {vid}")
    state["uploaded_days"] = sorted(set((state.get("uploaded_days") or []) + [today.isoformat()]))
    state["last"] = {"day": today.isoformat(), "youtube_id": vid, "title": meta["title"]}
    _save_long_state(state_file, state)
    # uploaded file saaf (jagah bachegi)
    try:
        shutil.rmtree(meta["ready_dir"], ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass
    # source vdir (voice wavs + script + frames) bhi hatao - warna
    # docmachine/videos cache har hafte GB jama karta jaata
    try:
        shutil.rmtree(VIDEOS / meta["slug"], ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass
    return {"youtube_id": vid, "title": meta["title"]}
def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "demo":
        res = build_demo(upload="--upload" in argv)
        print("DEMO RESULT:", json.dumps(res, ensure_ascii=False))
        return 0
    if cmd == "build":
        meta = build_weekly_long()
        print("LONG RESULT:", json.dumps(meta or {"pending": True}, ensure_ascii=False))

        return 0
    if cmd == "daily":
        res = maybe_long()
        print("LONG DAILY:", json.dumps(res, ensure_ascii=False) if res else "aaj long nahi")
        return 0
    print(f"unknown command: {cmd}")
    return 2
if __name__ == "__main__":
    raise SystemExit(main())
