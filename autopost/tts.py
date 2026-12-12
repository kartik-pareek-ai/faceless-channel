"""Voiceover. Default: free edge-tts with real word timings.

If a key is set, a more natural voice is used and the word timings are
estimated from the spoken-word count (still accurate enough for captions):

- ``ELEVENLABS_API_KEY``: ElevenLabs. Free plan = 10k credits/month
  (~10 min), no commercial use + title must say elevenlabs.io. The paid
  Starter plan removes both limits and is the route to a natural voice.
- ``GEMINI_API_KEY``: Google Gemini 3.1 Flash TTS (free tier, commercial
  use allowed). Keys: aistudio.google.com.

Both engines write ``voice.mp3``; the module always returns word timings.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import edge_tts

from . import config

GEMINI_TTS_MODEL = "gemini-3.1-flash-tts-preview"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_TTS_MODEL}:generateContent"
)
ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech"
ELEVENLABS_VOICE = "TxGEqnHWrfWFTfGW9XjX"  # Josh: young male, energetic


def _estimate_words(text: str, duration: float) -> list[dict]:
    """Spread words over the known audio length (fallback timing source)."""
    tokens = text.split()
    if not tokens:
        return []
    weights = [len(tok) + 1 for tok in tokens]
    total = sum(weights)
    span = max(duration, 0.2)
    out: list[dict] = []
    cursor = 0.0
    for token, weight in zip(tokens, weights):
        piece = span * weight / total
        out.append({"text": token, "start": cursor, "end": cursor + piece})
        cursor += piece
    return out


def _probe_seconds(path: Path) -> float:
    import subprocess

    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def _synth_elevenlabs(text: str, out_mp3: Path, api_key: str) -> bool:
    import requests

    voice = config.get("ELEVENLABS_VOICE_ID", ELEVENLABS_VOICE)
    model = config.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")
    resp = requests.post(
        f"{ELEVENLABS_URL}/{voice}",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": model,
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.75, "style": 0.35},
        },
        timeout=180,
    )
    resp.raise_for_status()
    out_mp3.write_bytes(resp.content)
    return _probe_seconds(out_mp3) > 0.5


def _synth_gemini(text: str, out_mp3: Path, api_key: str) -> bool:
    import base64

    import requests

    voice = config.get("GEMINI_TTS_VOICE", "Puck")
    style = (
        "Read the following as an energetic young Indian male creator recording "
        "a vertical short video. Fast, clear, friendly, slight smile in the voice. "
        "Read only this text:\n"
    )
    resp = requests.post(
        GEMINI_URL,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": style + text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice}
                    }
                },
            },
        },
        timeout=180,
    )
    resp.raise_for_status()
    parts = resp.json()["candidates"][0]["content"]["parts"]
    audio_part = next((p for p in parts if "inlineData" in p), None)
    if not audio_part:
        return False
    raw = base64.b64decode(audio_part["inlineData"]["data"])
    # Gemini returns raw 16-bit PCM; wrap it in a WAV container.
    import io
    import wave as wav_mod

    buffer = io.BytesIO()
    with wav_mod.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(24000)
        handle.writeframes(raw)
    out_mp3.with_name(out_mp3.stem + "_raw.wav").write_bytes(buffer.getvalue())
    import subprocess

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(out_mp3.with_name(out_mp3.stem + "_raw.wav")),
         "-codec:a", "libmp3lame", "-q:a", "2", str(out_mp3)],
        check=True, capture_output=True,
    )
    out_mp3.with_name(out_mp3.stem + "_raw.wav").unlink(missing_ok=True)
    return _probe_seconds(out_mp3) > 0.5


def _spread(text: str, start: float, end: float) -> list[dict]:
    """Split one sentence over its time span, weighted by word length."""
    tokens = text.split()
    if not tokens:
        return []
    weights = [len(token) + 1 for token in tokens]
    total = sum(weights)
    span = max(end - start, 0.2)
    out: list[dict] = []
    cursor = start
    for token, weight in zip(tokens, weights):
        piece = span * weight / total
        out.append({"text": token, "start": cursor, "end": cursor + piece})
        cursor += piece
    return out


def synth(text: str, out_mp3: Path, voice: str, rate: str = "+8%") -> list[dict]:
    """Write an mp3 and return the word timings (seconds)."""
    engine = config.get("TTS_ENGINE", "auto").lower()
    eleven_key = config.get("ELEVENLABS_API_KEY")
    gemini_key = config.get("GEMINI_API_KEY")

    order: list[tuple[str, object]] = []
    # User choice: ElevenLabs first (free plan ~10 min/month). Gemini is the
    # free backup when the ElevenLabs quota runs out, then edge-tts.
    if engine in ("auto", "elevenlabs") and eleven_key:
        order.append(("elevenlabs", lambda: _synth_elevenlabs(text, out_mp3, eleven_key)))
    if engine in ("auto", "gemini") and gemini_key:
        order.append(("gemini", lambda: _synth_gemini(text, out_mp3, gemini_key)))
    if engine in ("auto", "edge"):
        order.append(("edge", None))

    for name, runner in order:
        if runner is None:
            break
        try:
            if runner():
                duration = _probe_seconds(out_mp3)
                print(f"[tts] {name} voice, {duration:.1f}s")
                return _estimate_words(text, duration)
        except Exception as exc:  # noqa: BLE001 - fall through to the next engine
            print(f"[tts] {name} failed: {exc}")

    words, sentences = _edge_run(text, out_mp3, voice, rate)
    if words:
        return words

    # Some voices only report whole sentences. Spread each sentence over its words.
    spread: list[dict] = []
    for sentence in sentences:
        spread.extend(_spread(sentence["text"], sentence["start"], sentence["end"]))
    if not spread:
        print("[tts] warning: no timing data from the voice service")
    return spread


def _edge_run(text: str, out_mp3: Path, voice: str, rate: str) -> tuple[list[dict], list[dict]]:
    async def run() -> tuple[list[dict], list[dict]]:
        communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
        words: list[dict] = []
        sentences: list[dict] = []
        with open(out_mp3, "wb") as handle:
            async for chunk in communicate.stream():
                kind = chunk.get("type")
                if kind == "audio":
                    handle.write(chunk["data"])
                elif kind == "WordBoundary":
                    words.append(
                        {
                            "text": chunk["text"],
                            "start": chunk["offset"] / 10_000_000,
                            "end": (chunk["offset"] + chunk["duration"]) / 10_000_000,
                        }
                    )
                elif kind == "SentenceBoundary":
                    sentences.append(
                        {
                            "text": chunk["text"],
                            "start": chunk["offset"] / 10_000_000,
                            "end": (chunk["offset"] + chunk["duration"]) / 10_000_000,
                        }
                    )
        return words, sentences

    return asyncio.run(run())
