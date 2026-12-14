"""One topic in, one finished video out."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import avatar_anim, config, instagram, llm, render, slides, sound, tts, youtube
from . import subtitles as subs

ASSETS = config.ROOT / "assets"


def slugify(text: str, limit: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:limit] or "video") + "-" + time.strftime("%Y%m%d-%H%M%S")


def _caption(script: dict) -> str:
    tags = " ".join(script.get("hashtags", []))
    return f"{script.get('caption', '').strip()}\n\n{tags}".strip()


def _beat_times(lines: list[str], words: list[dict], duration: float) -> list[tuple[float, float]]:
    """Start and end time of every narration line, taken from the word timings."""
    counts = [max(1, len(line.split())) for line in lines]
    total = sum(counts)

    starts: list[float] = []
    if words and len(words) >= total - 2:
        cursor = 0
        for count in counts:
            starts.append(words[min(cursor, len(words) - 1)]["start"])
            cursor += count
    else:
        chars = sum(len(line) for line in lines) or 1
        run = 0.0
        for line in lines:
            starts.append(run)
            run += duration * len(line) / chars

    times: list[tuple[float, float]] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else duration
        if end - start < 1.2:
            end = min(duration, start + 1.2)
        times.append((max(0.0, start), min(duration, end)))

    # keep it monotonic, whatever the model did
    cleaned: list[tuple[float, float]] = []
    for index, (start, end) in enumerate(times):
        if cleaned:
            start = max(start, cleaned[-1][0] + 0.6)
        if end <= start:
            end = start + 1.2
        cleaned.append((start, end))
    return cleaned


def build(topic: str, seconds: int = 40, keep_source: bool = False) -> dict:
    script = llm.build_script(topic, seconds)
    slug = slugify(topic)
    work = config.workdir_for(slug)

    narration = " ".join(script["lines"])
    audio = work / "voice.mp3"
    words = tts.synth(narration, audio, config.voice())
    duration = render.probe_duration(audio)
    print(f"[tts] {duration:.1f}s of audio, {len(words)} word timings")

    ass = subs.write_ass(words, work / "captions.ass", duration)

    avatar = slides.ensure_avatar(ASSETS / "avatar_raw.jpg", ASSETS / "avatar.png")
    sound.ensure_music_bed()

    scenes = script["scenes"]
    times = _beat_times(script["lines"], words, duration)
    beats: list[tuple[Path, float]] = []
    for index, scene in enumerate(scenes):
        image = slides.build_slide(scene, index, work / f"slide_{index:02d}.png")
        start, end = times[index]
        beats.append((image, end - start))
    print(f"[slides] {len(beats)} beats")

    # Lip-sync: mouth opens with the voice loudness, like the references.
    avatar_frames = avatar_anim.build_talking_clip(
        avatar, audio, work / "avatar_talk.webm", duration
    )
    print("[avatar] lip-sync clip built")

    # Music bed + pop/ding on beat changes, mixed under the voice.
    stat_beats = {
        i
        for i, scene in enumerate(scenes)
        if (scene.get("stat") or {}).get("value") or (scene.get("bullets") or [])
    }
    mixed = sound.build_mix(
        audio,
        work / "voice_mix.wav",
        duration,
        [start for start, _ in times],
        stat_beats,
    )
    print("[sound] music + sfx mixed")

    final = work / "final.mp4"
    render.render(work, mixed, ass, beats, avatar_frames, final)
    print(f"[render] {final}")

    if not keep_source:
        for image, _ in beats:
            image.unlink(missing_ok=True)
        (work / "beats.mp4").unlink(missing_ok=True)
        for beat_clip in work.glob("beat_*.mp4"):
            beat_clip.unlink(missing_ok=True)
        (work / "joined.mp4").unlink(missing_ok=True)
        for frame in avatar_frames.glob("*.png"):
            frame.unlink(missing_ok=True)
        avatar_frames.rmdir()
        (work / "avatar_talk.webm").unlink(missing_ok=True)
        (work / "beats.txt").unlink(missing_ok=True)

    meta = {
        "topic": topic,
        "slug": slug,
        "title": script["title"],
        "lines": script["lines"],
        "scenes": scenes,
        "caption": _caption(script),
        "hashtags": script.get("hashtags", []),
        "video": str(final),
        "duration": round(duration, 2),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "posted": {},
    }
    (work / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def _load_meta(meta: dict) -> dict:
    return json.loads(Path(meta).read_text(encoding="utf-8")) if isinstance(meta, str) else meta


def post(meta: dict, privacy: str | None = None, to_youtube: bool = True, to_instagram: bool = True) -> dict:
    meta = _load_meta(meta)
    video = Path(meta["video"])
    if not video.exists():
        raise FileNotFoundError(f"video not found: {video}")
    # None = YT_PRIVACY (default private). Galat value upload se pehle pakdo.
    privacy = privacy or config.yt_privacy()

    title = meta["title"]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    description = f"{_caption_from(meta)}\n\nMade with free tools."

    if to_youtube:
        try:
            meta["posted"]["youtube"] = youtube.upload(video, title, description, meta.get("hashtags", []), privacy)
        except Exception as exc:  # noqa: BLE001
            print(f"[youtube] failed: {exc}")
            meta["posted"]["youtube_error"] = str(exc)

    if to_instagram:
        try:
            meta["posted"]["instagram"] = instagram.publish_reel(video, _caption_from(meta))
        except Exception as exc:  # noqa: BLE001
            print(f"[instagram] failed: {exc}")
            meta["posted"]["instagram_error"] = str(exc)

    path = video.parent / "meta.json"
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def _caption_from(meta: dict) -> str:
    return f"{meta.get('caption', '').strip()}".strip()


def next_topic() -> str:
    if not config.TOPICS_FILE.exists():
        raise FileNotFoundError(f"{config.TOPICS_FILE.name} not found")
    used = set()
    if config.USED_TOPICS_FILE.exists():
        used = {line.strip().lower() for line in config.USED_TOPICS_FILE.read_text(encoding="utf-8").splitlines()}
    for line in config.TOPICS_FILE.read_text(encoding="utf-8").splitlines():
        topic = line.strip()
        if topic and not topic.startswith("#") and topic.lower() not in used:
            return topic
    raise RuntimeError("no unused topics left, add more lines to topics.txt")


def mark_used(topic: str) -> None:
    with open(config.USED_TOPICS_FILE, "a", encoding="utf-8") as handle:
        handle.write(topic.strip() + "\n")
