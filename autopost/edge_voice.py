"""Free voice for the paper/inkreel pipeline.

Default: Kokoro TTS (hexgrad/Kokoro-82M, ``af_heart``), 24 kHz mono wav, with
mood-based speed (0.9-1.05), short spoken chunks, pauses on commas/ellipsis
and natural contractions. Edge TTS stays only as the emergency fallback
(``VOICE_ENGINE=edge`` or if Kokoro fails and fallback is enabled).

Same output contract as before:
``voice/NNN.wav`` + ``voice/NNN.json`` (``dur`` + ``words`` with ``w``/``s``/``e``)
+ ``voice/NNN.txt`` stamp. Every renderer reads those files unchanged.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import config, kokoro_voice, language_policy, voice


def _emotion_and_rate(say: str):
    """Return (emotion, clean_text, rate, pitch) for an edge narration line."""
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


async def _speak(text: str, voice_name: str, rate: str, mp3: Path,
                 pitch: str = "+0Hz") -> tuple[list[dict], list[dict]]:
    import edge_tts

    words: list[dict] = []
    sentences: list[dict] = []
    communicate = edge_tts.Communicate(text, voice_name, rate=rate, pitch=pitch,
                                       boundary="WordBoundary")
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


def _spread_sentence_words(sentences: list[dict]) -> list[dict]:
    """Edge reported only sentences: spread each over its words."""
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
    return spread


def _edge_scene(sid: str, clean_text: str, emotion: str, out_dir: Path,
                tmp: Path, speed: float) -> tuple[list[dict], float]:
    voice_name = language_policy.EDGE_VOICE_NAME
    _, _, rate, pitch = _emotion_and_rate(f"[{emotion.upper()}] {clean_text}")
    mp3 = tmp / f"{sid}.mp3"
    words, sentences = asyncio.run(_speak(clean_text, voice_name, rate, mp3, pitch))
    if not words and sentences:
        words = _spread_sentence_words(sentences)
    wav = out_dir / f"{sid}.wav"
    dur = _to_wav(mp3, wav)
    mp3.unlink(missing_ok=True)
    return words, dur


def build(vdir: Path) -> int:
    """Voice every scene in script.json. Returns number of scenes voiced."""
    script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
    if isinstance(script, dict) and script.get("voice") != config.voice():
        script["voice"] = config.voice()
        (vdir / "script.json").write_text(
            json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    out = vdir / "voice"
    out.mkdir(parents=True, exist_ok=True)
    engine = voice.engine()
    edge_voice_name = language_policy.EDGE_VOICE_NAME
    speed = float(script.get("speed", 0.95) or 0.95)
    fallback_ok = (config.get("KOKORO_EDGE_FALLBACK", "1") or "1").strip() != "0"
    from .tts import _estimate_words
    made = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for sid, sc in _scenes(script):
            say = (sc.get("say") or "").strip()
            if not say:
                continue
            sc_speed = float(sc.get("speed", speed) or speed)
            emotion, clean_text = voice.emotion_and_text(say)
            emotion = (emotion or "normal").lower()
            wav, js, txt = out / f"{sid}.wav", out / f"{sid}.json", out / f"{sid}.txt"
            if engine == "kokoro":
                stamp = f"kokoro:{kokoro_voice.VOICE}|speed={kokoro_voice.speed_for(emotion, sc_speed):.2f}|{clean_text}"
                if wav.exists() and js.exists() and txt.exists():
                    old_stamp = txt.read_text(encoding="utf-8", errors="ignore")
                    if old_stamp.startswith(f"kokoro:{kokoro_voice.VOICE}|"):
                        continue  # resume: same engine/voice already voiced
                try:
                    dur = kokoro_voice.synthesize_cached(
                        clean_text, wav, emotion=emotion, base_speed=sc_speed)
                    words = _estimate_words(clean_text, dur)
                    js.write_text(json.dumps({"dur": round(dur, 3), "words": words}),
                                  encoding="utf-8")
                    txt.write_text(stamp, encoding="utf-8")
                    made += 1
                    print(f"[voice] {sid} kokoro {dur:.1f}s {len(words)} words")
                    continue
                except Exception as exc:  # noqa: BLE001 - emergency fallback
                    print(f"[voice] {sid} kokoro fail ({type(exc).__name__}: {exc})")
                    if not fallback_ok:
                        raise
            # Edge TTS path: explicit emergency fallback or Kokoro failure.
            if engine == "edge":
                stamp = f"{edge_voice_name}|{clean_text}"
                if wav.exists() and js.exists() and txt.exists():
                    old_stamp = txt.read_text(encoding="utf-8", errors="ignore")
                    if not old_stamp.startswith("kokoro:"):
                        continue
            words, dur = _edge_scene(sid, clean_text, emotion, out, tmp_dir, sc_speed)
            js.write_text(json.dumps({"dur": round(dur, 3), "words": words}), encoding="utf-8")
            txt.write_text(f"{edge_voice_name}|{clean_text}", encoding="utf-8")
            made += 1
            print(f"[voice] {sid} edge-tts {dur:.1f}s {len(words)} words")
    return made
