"""Long video (weekly 2x, 10-15 min, YouTube only) - SabScene Daily.

Shorts system ko haath NAHI lagata. Ye alag module hai:
- Topic: research.pick_topic (wahi shared pool, used mark hota hai)
- Script: LLM (4-provider chain) LONG_PROMPT se, 60+ scenes, chapters me.
- Visuals: paper renderer ke scene types reuse (title/draw/map/journey/year/fact/end).
- Voice: Kokoro bm_lewis (wahi) - studio/bin/voice.py se.
- Render: 1920x1080 landscape version (paper stills ko crop-pad nahi karta;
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

LONG_PROMPT = """Topic: {topic}
Research notes (trending headlines, may be empty): {notes}

Write a 10 to 14 minute LONG documentary for YouTube (landscape video).
This is NOT a short. The viewer stays for the full story.

Structure (follow exactly):
- title scene first (hook, 1-2 lines)
- then 5 chapters, each chapter 10-14 scenes
- chapter titles short: e.g. "The Beginning", "The Turn", "Why It Matters"
- last scene: end / outro (subscribe line)

Total scenes: 55 to 70. Har scene ka "say" 1-2 sentences (30-45 words) ho.
Poori script lagbhag 2000-2600 words ki ho (10-14 min narration).

Scene types (show.t) - sirf yehi use karo, har chapter me mix karo:
- title: {{"t":"title","kicker":"...","title":"...","sub":"..."}}
- draw: {{"t":"draw","kicker":"...","title":"...","icons":["train","crowd"],"labels":["...","..."]}}
- map: {{"t":"map","kicker":"...","places":[{{"name":"Bombay"}},{{"name":"Thane"}}],"caption":"..."}}
- journey: {{"t":"journey","kicker":"...","mode":"train","places":[{{"name":"Bombay"}},{{"name":"Thane"}}],"caption":"..."}}
- year: {{"t":"year","kicker":"...","year":1853,"label":"..."}}
- fact: {{"t":"fact","kicker":"...","value":"34","suffix":" km","label":"..."}}
- big: {{"t":"big","kicker":"...","title":"...","sub":"..."}}
- quote: {{"t":"quote","kicker":"...","text":"...","by":"..."}}
- timeline: {{"t":"timeline","kicker":"...","title":"...","events":[{{"when":"1853","label":"..."}},{{"when":"1863","label":"..."}}]}}
- points: {{"t":"points","kicker":"...","title":"...","items":[{{"text":"..."}},{{"text":"..."}}]}}
- end: {{"t":"end","title":"Follow for more","sub":"New story every week"}}

Icons (draw scenes ke liye, max 2 per scene): {draw_icons}

Rules:
- Har scene ka say natural documentary English me ho. Ratta mat maro.
- Har chapter me kam se kam 2 draw scenes aur 1 map/journey/year/fact scene ho.
- Places ke naam sahi likho (Bombay, Thane, Delhi, Kolkata jaise).
- Output: ONE JSON object only, no markdown.
{{"title":"...","hook":"...","tags":["...","..."],"chapters":[{{"title":"Chapter 1","scenes":[{{"say":"...","show":{{"t":"title","kicker":"...","title":"...","sub":"..."}}}}, ...]}}, ...]}}

Lessons from previous videos (follow these):
{lessons}"""

DEMO_SCRIPT = {
    "title": "India's First Train Journey",
    "hook": "On 16 April 1853, India's first train left Bombay for Thane.",
    "tags": ["india", "history", "first train", "bombay", "thane"],
    "voice": "bm_lewis",
    "speed": 0.98,
    "music": "auto",
    "chapters": [
        {"title": "Demo", "scenes": [
            {"say": "On the sixteenth of April eighteen fifty three, a small steam train left Bombay carrying about four hundred passengers.",
             "show": {"t": "title", "kicker": "INDIA'S FIRST TRAIN", "title": "Bombay to Thane", "sub": "16 April 1853"}},
            {"say": "The line ran only thirty four kilometres, but it changed how a whole country would travel forever.",
             "show": {"t": "journey", "kicker": "THE JOURNEY", "mode": "train",
                      "places": [{"name": "Bombay"}, {"name": "Thane"}], "caption": "Bombay to Thane, 34 km"}},
            {"say": "Crowds had gathered at the station hours before the whistle blew, waving as the little engine rolled past.",
             "show": {"t": "draw", "kicker": "THE CROWD", "title": "STEAM ARRIVES",
                      "icons": ["train", "crowd"], "labels": ["the train", "the crowd"]}},
            {"say": "Follow for one new long story like this, every single week.",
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
    """LLM se 55-70 scenes ki long script. Fail ho to demo jaisa chhota safe script."""
    try:
        from . import lessons as channel_lessons
        lessons = "\n".join(str(x) for x in (channel_lessons.load_state().get("lessons") or [])[-12:])
    except Exception:  # noqa: BLE001
        lessons = ""
    prompt = LONG_PROMPT.format(
        topic=topic, notes=notes or "(none)",
        draw_icons=", ".join(sorted(sketch.ICONS)[:40]),
        lessons=lessons or "(none)",
    )
    try:
        text = llm.chat_any(prompt)
        data = llm._extract_json(text) or {}
        chapters = data.get("chapters") or []
        total = sum(len((c.get("scenes") or [])) for c in chapters if isinstance(c, dict))
        if not isinstance(data, dict) or total < 20:
            raise ValueError(f"script bahut chhota aya ({total} scenes)")
    except Exception as exc:  # noqa: BLE001
        print(f"[long] LLM script fail ({exc}); demo-shape safe script chalegi")
        data = json.loads(json.dumps(DEMO_SCRIPT))
        data["title"] = topic[:80]
        chapters = data["chapters"]
    # scenes saaf karo: say khaali ho to hatao, show.t default big
    clean_chapters = []
    for ch in chapters:
        if not isinstance(ch, dict):
            continue
        scenes = []
        for sc in (ch.get("scenes") or []):
            if not isinstance(sc, dict):
                continue
            say = str(sc.get("say") or "").strip()
            if not say:
                continue
            show = sc.get("show") if isinstance(sc.get("show"), dict) else {"t": "big", "title": say[:60]}
            if show.get("t") not in ("title", "draw", "map", "journey", "year", "fact", "big",
                                     "quote", "timeline", "points", "end", "chapter"):
                show = {"t": "big", "title": say[:60], "sub": ""}
            scenes.append({"say": say[:400], "show": show})
        if scenes:
            clean_chapters.append({"title": str(ch.get("title") or "Chapter"), "scenes": scenes})
    if not clean_chapters:
        clean_chapters = DEMO_SCRIPT["chapters"]
    title = re.sub(r"\s+", " ", str(data.get("title") or topic)).strip()[:90] or topic
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()][:10]
    if not tags:
        tags = ["shorts", "india", "history", "documentary"]
    return {
        "title": title,
        "hook": str(data.get("hook") or topic)[:200],
        "tags": tags,
        "style": "paper16x9",
        "voice": "bm_lewis",
        "speed": 0.98,
        "music": "auto",
        "chapters": clean_chapters,
        "youtube": {"title": title, "hook": str(data.get("hook") or topic)[:200], "tags": tags},
    }


def voice_long(vdir: Path) -> None:
    """Kokoro se saare scenes ki voice (wahi studio voice.py)."""
    env = {**os.environ, "PYTHONUTF8": "1"}
    r = subprocess.run([str(VENV_PY), str(STUDIO / "bin" / "voice.py"), str(vdir)], env=env)
    if r.returncode != 0:
        raise RuntimeError(f"Kokoro voice step failed (exit {r.returncode})")


# ------------------------------------------------------------------ landscape stills
# Portrait paper.still ko landscape frame me fit karna sabse safe hai:
# paper bg landscape, portrait scene center me, side me halka blur-pad.
# Isse saare scene types (map/journey/draw) bina code change ke chalte hain.

def _landscape_still(scene: dict, idx: int, total: int, seed: int, progress: float = 1.0):
    from . import paper
    from PIL import Image, ImageDraw, ImageFilter

    port = paper.still(scene, idx, total, seed=seed, progress=progress)  # 1080x1920 RGBA
    # background: paper texture landscape
    bg = paper.paper_bg(seed).convert("RGBA").resize((LW, LH))
    # portrait strip ki height LH se match, width usi ratio se
    ph = LH
    pw = int(ph * port.width / port.height)
    strip = port.resize((pw, ph), Image.LANCZOS)
    # halka shadow + paste center
    shadow = Image.new("RGBA", (pw + 30, ph + 30), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle([15, 15, pw + 15, ph + 15], fill=(60, 46, 30, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    x0 = (LW - pw) // 2
    bg.alpha_composite(shadow, (x0 - 8, 12))
    bg.alpha_composite(strip, (x0, 0))
    return bg


def build_mp4(vdir: Path, out_name: str | None = None, max_scenes: int | None = None) -> Path:
    """Landscape stills + voice -> final mp4."""
    from . import paper

    vdir = Path(vdir).resolve()
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    flat = []
    for ch in script.get("chapters") or []:
        flat.extend(ch.get("scenes") or [])
    if max_scenes:
        flat = flat[:max_scenes]
    work = vdir / ".long"
    stills, clips = work / "stills", work / "clips"
    for p in (stills, clips):
        p.mkdir(parents=True, exist_ok=True)

    def sh(args):
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print((r.stderr or "")[-1500:])
            raise RuntimeError("ffmpeg failed")

    clips_list = []
    total_dur = 0.0
    text_path = work / "vo_list.txt"
    vo_parts = []
    for i, sc in enumerate(flat):
        sid = f"{i + 1:03d}"
        vf = vdir / "voice" / f"{sid}.json"
        dur = 4.0
        if vf.exists():
            try:
                dur = float(json.loads(vf.read_text(encoding="utf-8")).get("dur") or dur)
            except Exception:  # noqa: BLE001
                pass
        dur = max(2.6, dur + 0.74)
        total_dur += dur
        # picture: 3 frames (start/mid/end) -> slow zoom clip, tez nahi
        clip = clips / f"{sid}.mp4"
        if not clip.exists():
            # Ek hi still par slow zoompan (3-frame xfade se safe aur halka).
            fp = stills / f"{sid}.jpg"
            _landscape_still(sc, i, len(flat), seed=11 + i * 7, progress=1.0).convert("RGB").save(fp, quality=90)
            z = (f"min(1+0.08*on/({max(int(dur*FPS),30)}),1.08)" if i % 2 == 0
                 else f"max(1.08-0.08*on/({max(int(dur*FPS),30)}),1.0)")
            sh(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(fp),
                "-vf", f"scale={LW*2}:{LH*2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={LW}x{LH}:fps={FPS},"
                       "setsar=1,format=yuv420p",
                "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(clip)])
            pass  # zoompan clip pehle se poori duration ka hai
        clips_list.append(clip)
        # voice segment
        seg = work / f"vo_{sid}.wav"
        src = vdir / "voice" / f"{sid}.wav"
        if src.exists() and not seg.exists():
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                "-af", f"adelay=320:all=1,apad=whole_dur={dur:.3f}",
                "-t", f"{dur:.3f}", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(seg)])
        elif not seg.exists():
            sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                "-t", f"{dur:.3f}", "-c:a", "pcm_s16le", str(seg)])
        vo_parts.append(seg)

    # join clips (hard cut, tez aur safe for 60+ clips)
    listf = work / "clips.txt"
    listf.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips_list), encoding="utf-8")
    joined = work / "joined.mp4"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listf),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", str(joined)])

    # voice track concat
    text_path.write_text("".join(f"file '{p.as_posix()}'\n" for p in vo_parts), encoding="utf-8")
    voice = work / "voice.wav"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(text_path),
        "-c:a", "pcm_s16le", str(voice)])

    # music bed (auto mood wahi paper se)
    told = " ".join(str(sc.get("say") or "") for sc in flat)
    mood = paper.pick_mood(script, told) if hasattr(paper, "pick_mood") else "calm"
    bed = STUDIO / "music" / f"{mood}.wav"
    out = vdir / (out_name or "long.mp4")
    if bed.exists():
        fc = (
            f"[2:a]aresample=48000,volume=0.15,atrim=0:{total_dur:.2f},"
            f"afade=t=in:d=2,afade=t=out:st={max(0,total_dur-4):.2f}:d=4[m];"
            "[1:a][m]amix=inputs=2:duration=first:weights=1 1[aout]"
        )
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(voice),
            "-stream_loop", "-1", "-i", str(bed),
            "-filter_complex", fc,
            "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-shortest", str(out)])
    else:
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(voice),
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-shortest", str(out)])
    print(f"[long] built {out} scenes={len(flat)} dur~{total_dur:.0f}s mood={mood}")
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
                             script["tags"], privacy="public")
        result["youtube_id"] = vid
        print(f"[long] demo uploaded: {vid}")
    return result


def build_weekly_long() -> dict | None:
    """Asli weekly long: topic -> script -> voice -> 16:9 mp4 -> ready/long/. Upload nahi karta."""
    topic = research.pick_topic()
    print(f"[long] topic: {topic}")
    try:
        trends = research.fetch_trends(limit=8)
    except Exception:  # noqa: BLE001
        trends = []
    script = build_long_script(topic, notes="; ".join(trends[:5]))
    slug = _slug(script["title"]) + "-" + time.strftime("%Y%m%d-%H%M%S")
    vdir = VIDEOS / slug
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    voice_long(vdir)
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


def maybe_long(state_path: Path | None = None) -> dict | None:
    """Scheduler catchup se: aaj LONG_DAYS me hai aur is hafte 2 se kam hue hain to ek long upload karo."""
    today = datetime.now().date()
    if today.weekday() not in _long_days():
        return None
    state_file = state_path or (ROOT / "long_state.json")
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
    if not meta:
        return None
    from . import youtube
    video = Path(meta["ready_dir"]) / f"{meta['slug']}.mp4"
    vid = youtube.upload(video, meta["title"],
                         (meta.get("hook") or "") + "\n\nMade with free tools.",
                         meta.get("tags") or [], privacy="public")
    print(f"[long] uploaded: {vid}")
    state["uploaded_days"] = sorted(set((state.get("uploaded_days") or []) + [today.isoformat()]))
    state["last"] = {"day": today.isoformat(), "youtube_id": vid, "title": meta["title"]}
    try:
        state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    # uploaded file saaf (jagah bachegi)
    try:
        shutil.rmtree(meta["ready_dir"], ignore_errors=True)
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
        print("LONG RESULT:", json.dumps({"slug": meta["slug"], "title": meta["title"]}, ensure_ascii=False))
        return 0
    if cmd == "daily":
        res = maybe_long()
        print("LONG DAILY:", json.dumps(res, ensure_ascii=False) if res else "aaj long nahi")
        return 0
    print(f"unknown command: {cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
