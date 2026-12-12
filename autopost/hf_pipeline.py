"""HyperFrames pipeline: HTML/CSS/GSAP animation rendered to MP4.

Same script and voice as autopost.pipeline, but the picture is built as an
editable HyperFrames composition (cream slides, animated headline, chips,
word captions, lip-syncing avatar) instead of static Pillow images.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import avatar_anim, config, llm, pipeline, slides, sound, tts
from . import subtitles as subs

HERE = config.ROOT / "hf-video"
CLI_VERSION = "0.10.36"
W, H = 1080, 1920

BG = "#f3ede4"
INK = "#141414"
ACCENT = "#e0533a"
MUTED = "#6f6a60"


def _accent_spans(headline: str, accent: str) -> str:
    wanted = {re.sub(r"[^a-z0-9%]+", "", p.lower()) for p in str(accent or "").split() if p.strip()}

    def norm(tok: str) -> str:
        return re.sub(r"[^a-z0-9%]+", "", tok.lower())

    if not any(norm(t) in wanted for t in headline.split()):
        with_digit = [t for t in headline.split() if any(c.isdigit() for c in t)]
        if with_digit:
            wanted = {norm(with_digit[0])}
    parts = []
    for tok in headline.split():
        cls = "w accent" if norm(tok) in wanted and norm(tok) else "w"
        parts.append(f'<span class="{cls}">{html.escape(tok)}</span>')
    return " ".join(parts)


def _scene_html(index: int, scene: dict, start: float, end: float) -> str:
    duration = max(end - start, 0.1)
    label = html.escape(str(scene.get("label", "")).strip())
    if label and not label.startswith("//"):
        label = "// " + label
    headline = _accent_spans(str(scene.get("headline", "")).strip() or f"Part {index + 1}",
                             str(scene.get("accent", "")))
    chips = ""
    bullets = [str(b).strip() for b in (scene.get("bullets") or []) if str(b).strip()][:3]
    stat = scene.get("stat") or {}
    if isinstance(stat, dict) and str(stat.get("value", "")).strip():
        chips = (
            f'<div class="stat"><div class="stat-value">{html.escape(str(stat["value"]))}</div>'
            f'<div class="stat-label">{html.escape(str(stat.get("label", "")).upper())}</div></div>'
        )
    elif bullets:
        items = "".join(
            f'<div class="chip"><span class="chip-bar"></span><span>{html.escape(b)}</span></div>'
            for b in bullets
        )
        chips = f'<div class="chips">{items}</div>'
    direction = "left" if index % 2 == 0 else "right"
    return f"""
    <section id="scene{index}" class="clip scene" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="1" data-dir="{direction}">
      <div class="label">{html.escape(label.lower())}</div>
      <h1 class="headline">{headline}</h1>
      <div class="rule"></div>
      {chips}
    </section>"""


def _caption_groups(words: list[dict]) -> list[dict]:
    return subs._group(words) if words else []


def build_composition(meta_words: list[dict], scenes: list[dict], times: list[tuple[float, float]],
                      total: float, audio_src: str, avatar_src: str) -> str:
    """One self-contained HyperFrames index.html for this video."""
    scene_html = "\n".join(
        _scene_html(i, scene, start, end) for i, (scene, (start, end)) in enumerate(zip(scenes, times))
    )
    groups = _caption_groups(meta_words)
    caption_html = []
    for i, group in enumerate(groups):
        start = group["start"]
        end = groups[i + 1]["start"] if i + 1 < len(groups) else total - 0.1
        dur = max(end - start, 0.05)
        caption_html.append(
            f'<div id="cap{i}" class="clip caption" data-start="{start:.3f}" '
            f'data-duration="{dur:.3f}" data-track-index="4">{html.escape(group["text"].upper())}</div>'
        )
    caption_html = "\n".join(caption_html)

    levels = avatar_anim._loudness(Path(audio_src), fps=10)
    mouth_keys = []
    for i, level in enumerate(levels):
        amount = avatar_anim._open_amount(level)
        mouth_keys.append(
            f'tl.to("#mouth",{{scaleY:{max(0.06, amount):.3f},duration:0.09,ease:"none"}},{i / 10:.2f});'
        )
    bob_keys = []
    for step in range(int(total / 0.35) + 1):
        t = step * 0.35
        y = 6.0 * __import__("math").sin(2 * __import__("math").pi * t / 2.8)
        bob_keys.append(f'tl.to("#avatarBox",{{y:{y:.1f},duration:0.35,ease:"sine.inOut"}},{t:.2f});')

    scene_anims = []
    for i, (scene, (start, _end)) in enumerate(zip(scenes, times)):
        sel = f"#scene{i}"
        direction = -70 if i % 2 == 0 else 70
        scene_anims.append(
            f'tl.fromTo("{sel}",{{opacity:0,x:{direction},filter:"blur(6px)"}},'
            f'{{opacity:1,x:0,filter:"blur(0px)",duration:0.32,ease:"power3.out"}},{start:.3f});'
            f'tl.fromTo("{sel} .w",{{y:46,opacity:0}},{{y:0,opacity:1,duration:0.34,stagger:0.06,ease:"power3.out"}},{start + 0.04:.3f});'
            f'tl.fromTo("{sel} .rule",{{scaleX:0}},{{scaleX:1,duration:0.4,ease:"power3.out"}},{start + 0.12:.3f});'
        )
        if scene.get("bullets"):
            scene_anims.append(
                f'tl.fromTo("{sel} .chip",{{scale:0.6,opacity:0,y:24}},'
                f'{{scale:1,opacity:1,y:0,duration:0.4,stagger:0.13,ease:"back.out(2)"}},{start + 0.3:.3f});'
            )
        if (scene.get("stat") or {}).get("value"):
            scene_anims.append(
                f'tl.fromTo("{sel} .stat",{{scale:0.5,opacity:0}},'
                f'{{scale:1,opacity:1,duration:0.45,ease:"back.out(1.8)"}},{start + 0.25:.3f});'
            )
    cap_anims = "\n".join(
        f'tl.fromTo("#cap{i}",{{scale:0.65,opacity:0}},{{scale:1,opacity:1,duration:0.14,ease:"power2.out"}},{g["start"]:.3f});'
        for i, g in enumerate(groups)
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={W}, height={H}" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  html,body {{ width:{W}px; height:{H}px; overflow:hidden; background:{BG}; }}
  #root {{ position:relative; width:{W}px; height:{H}px; background:{BG}; font-family:"Arial Black",Arial,sans-serif; overflow:hidden; }}
  .grid {{ position:absolute; inset:0; background-image:linear-gradient(to right, rgba(0,0,0,0.035) 1px, transparent 1px),linear-gradient(to bottom, rgba(0,0,0,0.035) 1px, transparent 1px); background-size:60px 60px; }}
  .scene {{ position:absolute; inset:0; padding:0 76px; }}
  .label {{ position:absolute; left:76px; top:92px; font-family:Consolas,monospace; font-size:36px; color:{MUTED}; letter-spacing:0.02em; }}
  .headline {{ position:absolute; left:76px; top:190px; width:928px; font-size:104px; line-height:1.14; font-weight:900; color:{INK}; letter-spacing:-0.01em; }}
  .headline .w {{ display:inline-block; }}
  .headline .accent {{ color:{ACCENT}; }}
  .rule {{ position:absolute; left:76px; top:640px; width:240px; height:8px; border-radius:4px; background:{ACCENT}; transform-origin:left center; }}
  .chips {{ position:absolute; left:76px; top:760px; width:928px; }}
  .chip {{ display:flex; align-items:center; gap:32px; background:#fff; border-radius:34px; padding:44px 40px; margin-bottom:24px; box-shadow:0 18px 34px rgba(0,0,0,0.14); font-size:54px; color:{INK}; }}
  .chip-bar {{ width:8px; height:44px; border-radius:4px; background:{ACCENT}; flex:none; }}
  .stat {{ position:absolute; left:0; top:760px; width:1080px; text-align:center; }}
  .stat-value {{ font-size:300px; color:{ACCENT}; line-height:1; }}
  .stat-label {{ font-family:Consolas,monospace; font-size:40px; color:{MUTED}; margin-top:18px; }}
  .caption {{ position:absolute; left:50%; bottom:470px; transform:translateX(-50%); max-width:900px; text-align:center; font-size:76px; font-weight:900; line-height:1.15; color:#fff; text-shadow:3px 3px 0 #101010,-3px 3px 0 #101010,3px -3px 0 #101010,-3px -3px 0 #101010,0 6px 0 #101010; }}
  #avatarBox {{ position:absolute; right:28px; bottom:28px; width:330px; z-index:6; }}
  #avatarBox img {{ width:100%; display:block; }}
  #mouth {{ position:absolute; left:38.9%; top:40.4%; width:21.5%; height:5.2%; background:#602c28; border-radius:50%; transform-origin:center center; overflow:hidden; }}
  #mouth::after {{ content:""; position:absolute; left:35%; bottom:4%; width:30%; height:42%; background:#d66e69; border-radius:50%; }}
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total:.3f}" data-width="{W}" data-height="{H}" data-fps="30">
  <div class="grid"></div>
  {scene_html}
  {caption_html}
  <div id="avatarBox" class="clip" data-start="0" data-duration="{total:.3f}" data-track-index="6">
    <img src="{html.escape(avatar_src)}" alt="" />
    <div id="mouth"></div>
  </div>
  <audio class="clip" src="{html.escape(audio_src)}" data-start="0" data-duration="{total:.3f}" data-track-index="7" data-volume="1"></audio>
</div>
<script>
  window.__timelines = window.__timelines || {{}};
  const tl = gsap.timeline({{ paused: true }});
  {chr(10).join(scene_anims)}
  {cap_anims}
  {chr(10).join(bob_keys)}
  {chr(10).join(mouth_keys)}
  window.__timelines["main"] = tl;
  tl.seek(0);
</script>
</body>
</html>
"""


def build(topic: str, seconds: int = 30, keep_source: bool = False) -> dict:
    script = llm.build_script(topic, seconds)
    slug = pipeline.slugify(topic)
    work = config.workdir_for(slug)

    narration = " ".join(script["lines"])
    audio = work / "voice.mp3"
    words = tts.synth(narration, audio, config.voice())
    duration = pipeline.render.probe_duration(audio)
    total = duration + 0.4
    print(f"[tts] {duration:.1f}s of audio, {len(words)} word timings")

    scenes = script["scenes"]
    times = pipeline._beat_times(script["lines"], words, duration)
    print(f"[slides] {len(scenes)} beats")

    avatar = slides.ensure_avatar(config.ROOT / "assets" / "avatar_raw.jpg", config.ROOT / "assets" / "avatar.png")
    sound.ensure_music_bed()
    stat_beats = {
        i for i, scene in enumerate(scenes)
        if (scene.get("stat") or {}).get("value") or (scene.get("bullets") or [])
    }
    mixed = sound.build_mix(
        audio, work / "voice_mix.wav", duration, [s for s, _ in times], stat_beats
    )
    print("[sound] music + sfx mixed")

    # HyperFrames project in hf-video/, media copied next to the template.
    assets_dir = HERE / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(avatar, assets_dir / "avatar.png")
    shutil.copyfile(mixed, assets_dir / "voice_mix.wav")

    comp = build_composition(words, scenes, times, total, "assets/voice_mix.wav", "assets/avatar.png")
    (HERE / "index.html").write_text(comp, encoding="utf-8")

    final = work / "final.mp4"
    npx = shutil.which("npx.cmd") or shutil.which("npx") or "npx.cmd"
    cmd = [
        npx, "--yes", f"hyperframes@{CLI_VERSION}", "render",
        "--quality", "delivery", "-o", str(final),
    ]
    print("[render] hyperframes:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True)
    print(result.stdout[-2000:])
    if result.returncode != 0:
        print(result.stderr[-3000:])
        raise RuntimeError("HyperFrames render failed")
    if not final.exists() or final.stat().st_size == 0:
        raise RuntimeError("HyperFrames render produced no file")

    probed = pipeline.render.probe_duration(final)
    print(f"[render] {final} ({probed:.1f}s)")

    meta = {
        "topic": topic,
        "slug": slug,
        "title": script["title"],
        "lines": script["lines"],
        "scenes": scenes,
        "caption": pipeline._caption(script),
        "hashtags": script.get("hashtags", []),
        "video": str(final),
        "duration": round(duration, 2),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
        "engine": "hyperframes",
    }
    (work / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta
