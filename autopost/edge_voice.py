"""Fast voice for the paper pipeline: edge-tts per scene, no local model.

Same output contract as ``docmachine/studio/bin/voice.py`` (Kokoro):
``voice/NNN.wav`` + ``voice/NNN.json`` (``dur`` + ``words`` with ``w``/``s``/``e``)
+ ``voice/NNN.txt`` stamp. Every renderer reads those files unchanged.

Why edge-tts: it is a free Microsoft neural voice that returns REAL word
boundaries, so there is no 350 MB Kokoro model and no faster-whisper pass —
a whole video's voice step drops from minutes to seconds on a GitHub runner.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import edge_tts

from . import config, voice


def _emotion_and_rate(say: str):
    """Return (emotion, clean_text, rate, pitch) for a narration line."""
    emotion, clean = voice.emotion_and_text(say)
    emotion = (emotion or "normal").lower()
    rate_map = {"normal": "-2%", "excited": "+3%", "sad": "-5%", "angry": "+0%",
                "surprise": "+2%", "whisper": "-8%", "warm": "-2%", "question": "-1%"}
    pitch_map = {"normal": "-2Hz", "excited": "+2Hz", "sad": "-4Hz", "angry": "+0Hz",
                 "surprise": "+1Hz", "whisper": "-6Hz", "warm": "-3Hz", "question": "-1Hz"}
    rate = rate_map.get(emotion, "-2%")
    pitch = pitch_map.get(emotion, "-2Hz")
    return emotion, clean, rate, pitch



def _scenes(script: dict):
    n = 0
    chapters = script.get("chapters") or []
    for ch in chapters:
        for sc in ch.get("scenes") or []:
            n += 1
            yield f"{n:03d}", sc
    if not chapters and isinstance(script.get("scenes"), list):
        for sc in script["scenes"]:
            n += 1
            yield f"{n:03d}", sc


def _rate(speed: float) -> str:
    pct = int(round((speed - 1.0) * 100))
    return f"{pct:+d}%" if pct else "+0%"


async def _speak(text: str, voice: str, rate: str, mp3: Path, pitch: str = "+0Hz") -> tuple[list[dict], list[dict]]:
    words: list[dict] = []
    sentences: list[dict] = []
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    with open(mp3, "wb") as handle:
        async for chunk in communicate.stream():
            kind = chunk.get("type")
            if kind == "audio":
                handle.write(chunk["data"])
            elif kind == "WordBoundary":
                words.append({
                    "w": chunk["text"],
                    "s": round(chunk["offset"] / 10_000_000, 3),
                    "e": round((chunk["offset"] + chunk["duration"]) / 10_000_000, 3),
                })
            elif kind == "SentenceBoundary":
                sentences.append({
                    "w": chunk["text"],
                    "s": round(chunk["offset"] / 10_000_000, 3),
                    "e": round((chunk["offset"] + chunk["duration"]) / 10_000_000, 3),
                })
    return words, sentences


def _to_wav(mp3: Path, wav: Path) -> float:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(wav)],
        check=True, capture_output=True,
    )
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
        capture_output=True, text=True,
    )
    try:
        return float(probe.stdout.strip())
    except ValueError:
        return 0.0


def build(vdir: Path) -> int:
    """Voice every scene in script.json. Returns number of scenes voiced."""
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    out = vdir / "voice"
    out.mkdir(parents=True, exist_ok=True)
    voice = config.voice()  # English Edge TTS voice name
    speed = float(script.get("speed", 0.98) or 0.98)
    made = 0
    with tempfile.TemporaryDirectory() as tmp:
        for sid, sc in _scenes(script):
            say = (sc.get("say") or "").strip()
            if not say:
                continue
            sc_speed = float(sc.get("speed", speed) or speed)
            emotion, clean_text, rate, pitch = _emotion_and_rate(say)
            stamp = f"{voice}|{rate}|{pitch}|{clean_text}"
            wav, js, txt = out / f"{sid}.wav", out / f"{sid}.json", out / f"{sid}.txt"
            if wav.exists() and js.exists() and txt.exists():
                continue
            mp3 = Path(tmp) / f"{sid}.mp3"
            words, sentences = asyncio.run(_speak(clean_text, voice, rate, mp3, pitch))
            if not words and sentences:
                # Voice reported only sentences: spread each over its words.
                spread: list[dict] = []
                for sent in sentences:
                    tokens = sent["w"].split()
                    weights = [len(t) + 1 for t in tokens] or [1]
                    total = sum(weights) or 1
                    span = max(sent["e"] - sent["s"], 0.2)
                    cur = sent["s"]
                    for tok, wt in zip(tokens, weights):
                        piece = span * wt / total
                        spread.append({"w": tok, "s": round(cur, 3), "e": round(cur + piece, 3)})
                        cur += piece
                words = spread
            dur = _to_wav(mp3, wav)
            mp3.unlink(missing_ok=True)
            js.write_text(json.dumps({"dur": round(dur, 3), "words": words}), encoding="utf-8")
            h = hashlib.md5(stamp.encode("utf-8")).hexdigest()[:16]
            txt.write_text(stamp)
            made += 1
            print(f"[voice] {sid} edge-tts {dur:.1f}s {len(words)} words")
    return made
