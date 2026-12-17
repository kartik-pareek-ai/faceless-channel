"""Free Kokoro TTS (hexgrad/Kokoro-82M) for natural English narration.

Default voice engine: ``KPipeline(lang_code='a')`` with voice ``af_heart``.
Audio is 24 kHz mono PCM wav, written atomically. No paid API or voice is
used. Edge TTS stays available only as an emergency fallback.

The voice is shaped per line:
- mood-based speed variation inside 0.9-1.05 (sad/whisper slower, excited
  faster)
- short spoken chunks with real silence pauses after commas, ellipsis and
  sentence ends
- natural contractions (do not -> don't, I am -> I'm)
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
import wave
from pathlib import Path

import numpy as np

VOICE = "af_heart"
LANG_CODE = "a"
SAMPLE_RATE = 24000
BASE_SPEED = 0.95
SPEED_MIN = 0.90
SPEED_MAX = 1.05

# Light mood offsets added to the script base speed, then clamped to
# [SPEED_MIN, SPEED_MAX]. Never leaves the 0.9-1.05 band.
EMOTION_OFFSETS = {
    "normal": 0.0,
    "excited": 0.08,
    "surprise": 0.05,
    "angry": 0.02,
    "firm": 0.0,
    "question": 0.02,
    "warm": -0.03,
    "sad": -0.05,
    "whisper": -0.05,
    "shout": 0.07,
}

# Pause after a punctuation mark, in seconds.
PAUSE_COMMA = 0.10
PAUSE_COLON = 0.12
PAUSE_SEMICOLON = 0.14
PAUSE_SENTENCE = 0.20
PAUSE_ELLIPSIS = 0.32
PAUSE_END = 0.0

MAX_CHUNK_CHARS = 90
TRIM_THRESHOLD = 0.008


def speed_for(emotion: str | None, base_speed: float | None = BASE_SPEED) -> float:
    """Mood-based speed inside 0.9-1.05. Unknown mood = base speed."""
    try:
        base = float(base_speed) if base_speed else BASE_SPEED
    except (TypeError, ValueError):
        base = BASE_SPEED
    base = max(SPEED_MIN, min(SPEED_MAX, base))
    key = str(emotion or "normal").strip().lower()
    offset = EMOTION_OFFSETS.get(key, 0.0)
    return round(max(SPEED_MIN, min(SPEED_MAX, base + offset)), 3)


# ---------------------------------------------------------------- contractions
_CONTRACTIONS = [
    (r"\bI am\b", "I'm"),
    (r"\bI will\b", "I'll"),
    (r"\bI would\b", "I'd"),
    (r"\bI have\b", "I've"),
    (r"\byou are\b", "you're"),
    (r"\byou will\b", "you'll"),
    (r"\byou have\b", "you've"),
    (r"\bwe are\b", "we're"),
    (r"\bwe will\b", "we'll"),
    (r"\bwe have\b", "we've"),
    (r"\bthey are\b", "they're"),
    (r"\bthey will\b", "they'll"),
    (r"\bthey have\b", "they've"),
    (r"\bhe is\b", "he's"),
    (r"\bshe is\b", "she's"),
    (r"\bit is\b", "it's"),
    (r"\bthat is\b", "that's"),
    (r"\bthere is\b", "there's"),
    (r"\bwhat is\b", "what's"),
    (r"\bwho is\b", "who's"),
    (r"\bhere is\b", "here's"),
    (r"\blet us\b", "let's"),
    (r"\bdo not\b", "don't"),
    (r"\bdoes not\b", "doesn't"),
    (r"\bdid not\b", "didn't"),
    (r"\bis not\b", "isn't"),
    (r"\bare not\b", "aren't"),
    (r"\bwas not\b", "wasn't"),
    (r"\bwere not\b", "weren't"),
    (r"\bhave not\b", "haven't"),
    (r"\bhas not\b", "hasn't"),
    (r"\bhad not\b", "hadn't"),
    (r"\bwill not\b", "won't"),
    (r"\bwould not\b", "wouldn't"),
    (r"\bcould not\b", "couldn't"),
    (r"\bshould not\b", "shouldn't"),
    (r"\bcan not\b", "can't"),
    (r"\bcannot\b", "can't"),
]


def _match_case(original: str, replacement: str) -> str:
    if not original:
        return replacement
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def contract_text(text: str) -> str:
    """Turn formal phrases into natural spoken contractions."""
    out = text or ""
    for pattern, repl in _CONTRACTIONS:
        def _sub(match: re.Match, _repl: str = repl) -> str:
            return _match_case(match.group(0), _repl)

        out = re.sub(pattern, _sub, out, flags=re.IGNORECASE)
    return out


def prepare_kokoro_text(text: str) -> str:
    """Deterministic spoken text: numbers/abbreviations + contractions."""
    from . import voice_engine

    prepared = voice_engine.prepare_text(text)
    return re.sub(r"\s+", " ", contract_text(prepared)).strip()


# ---------------------------------------------------------------- chunking
def _split_long_clause(clause: str, pause: float) -> list[tuple[str, float]]:
    """Split one very long clause at spaces, never cutting words."""
    words = clause.split()
    if len(clause) <= MAX_CHUNK_CHARS:
        return [(clause, pause)]
    out: list[tuple[str, float]] = []
    buf = ""
    for word in words:
        if buf and len(buf) + 1 + len(word) > MAX_CHUNK_CHARS:
            out.append((buf, 0.05))
            buf = word
        else:
            buf = f"{buf} {word}".strip()
    if buf:
        out.append((buf, pause))
    return out


def split_with_pauses(text: str) -> list[tuple[str, float]]:
    """Split narration into short spoken chunks with a pause after each.

    Commas, colons, semicolons, ellipsis and sentence ends become chunk
    boundaries. Very long clauses split at spaces. Order and punctuation stay
    intact so Kokoro reads the same words.
    """
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    fragments: list[tuple[str, str]] = []
    buf = ""
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        buf += ch
        mark = None
        if ch == ".":
            j = i
            while j + 1 < n and text[j + 1] == ".":
                j += 1
            if j > i:
                buf += text[i + 1:j + 1]
                i = j
                mark = "ellipsis"
            elif i + 1 >= n or text[i + 1].isspace() or text[i + 1] in "\"')]}":
                mark = "sentence"
        elif ch in "!?":
            mark = "sentence"
        elif ch == "…":
            mark = "ellipsis"
        elif ch == ";":
            mark = "semicolon"
        elif ch == ":":
            mark = "colon"
        elif ch == ",":
            mark = "comma"
        if mark:
            # Keep a closing quote/bracket with the sentence it closes.
            while i + 1 < n and text[i + 1] in "\"')]}":
                i += 1
                buf += text[i]
            fragments.append((buf.strip(), mark))
            buf = ""
        i += 1
    if buf.strip():
        fragments.append((buf.strip(), "end"))

    pause_by_mark = {
        "comma": PAUSE_COMMA, "colon": PAUSE_COLON, "semicolon": PAUSE_SEMICOLON,
        "sentence": PAUSE_SENTENCE, "ellipsis": PAUSE_ELLIPSIS, "end": PAUSE_END,
    }
    chunks: list[tuple[str, float]] = []
    for fragment, mark in fragments:
        if not fragment:
            continue
        pause = pause_by_mark.get(mark, PAUSE_END)
        chunks.extend(_split_long_clause(fragment, pause))
    if chunks:
        # The final chunk never needs a trailing gap after it.
        last_text, _ = chunks[-1]
        chunks[-1] = (last_text, PAUSE_END)
    return chunks


# ---------------------------------------------------------------- synthesis
_PIPELINE = None


def get_pipeline():
    """Lazy Kokoro pipeline. Downloads the free model once into HF_HOME."""
    global _PIPELINE
    if _PIPELINE is None:
        from kokoro import KPipeline

        _PIPELINE = KPipeline(lang_code=LANG_CODE)
    return _PIPELINE


def _trim(audio: np.ndarray, sr: int) -> np.ndarray:
    idx = np.where(np.abs(audio) > TRIM_THRESHOLD)[0]
    if len(idx) == 0:
        return audio
    start = max(0, int(idx[0]) - int(sr * 0.02))
    end = min(len(audio), int(idx[-1]) + int(sr * 0.05))
    return audio[start:end]


def _as_audio(value, sr: int) -> tuple[np.ndarray, int]:
    audio = np.asarray(value, dtype=np.float32).reshape(-1)
    return audio, sr


def _write_wav(path: Path, audio: np.ndarray, sr: int) -> None:
    """Atomic mono 16-bit PCM wav write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2").tobytes()
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}-", suffix=".tmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def synthesize(text: str, out_wav: Path, *, emotion: str = "normal",
               base_speed: float | None = BASE_SPEED, pipeline=None) -> float:
    """Read text with Kokoro af_heart into a 24 kHz mono wav.

    Returns the measured duration in seconds. Raises on failure so the
    caller can fall back to Edge TTS or fail the scene loudly.
    """
    out_wav = Path(out_wav)
    prepared = prepare_kokoro_text(text)
    chunks = split_with_pauses(prepared)
    if not chunks:
        raise RuntimeError("empty narration text")
    speed = speed_for(emotion, base_speed)
    pipe = pipeline if pipeline is not None else get_pipeline()
    pieces: list[np.ndarray] = []
    sr = SAMPLE_RATE
    for chunk, pause in chunks:
        produced = False
        for result in pipe(chunk, voice=VOICE, speed=speed):
            if hasattr(result, "audio") and getattr(result, "audio", None) is not None:
                audio = result.audio
            elif isinstance(result, (tuple, list)) and len(result) >= 3:
                audio = result[2]
            else:
                audio = result
            audio, got_sr = _as_audio(audio, sr)
            if got_sr and int(got_sr) != SAMPLE_RATE and len(audio):
                audio = np.interp(
                    np.linspace(0.0, 1.0, int(len(audio) * SAMPLE_RATE / int(got_sr))),
                    np.linspace(0.0, 1.0, len(audio)), audio).astype(np.float32)
            if len(audio):
                pieces.append(_trim(audio, SAMPLE_RATE))
                produced = True
        if not produced:
            raise RuntimeError(f"Kokoro returned no audio for {chunk[:40]!r}")
        if pause > 0:
            pieces.append(np.zeros(int(SAMPLE_RATE * pause), dtype=np.float32))
    audio = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    if len(audio) == 0:
        raise RuntimeError("Kokoro returned empty audio")
    _write_wav(out_wav, audio, SAMPLE_RATE)
    return round(len(audio) / float(SAMPLE_RATE), 3)


def _cache_dir(cache_dir=None) -> Path:
    from . import config

    raw = cache_dir or (config.get("VOICE_CACHE_DIR") or "").strip() or (config.ROOT / "voice_cache")
    path = Path(raw) / "kokoro"
    path.mkdir(parents=True, exist_ok=True)
    return path


def synthesize_cached(text: str, out_wav: Path, *, emotion: str = "normal",
                      base_speed: float | None = BASE_SPEED, pipeline=None,
                      cache_dir=None) -> float:
    """Synthesize with an on-disk cache keyed by voice, speed and text."""
    from . import voice_engine

    prepared = prepare_kokoro_text(text)
    speed = speed_for(emotion, base_speed)
    key = hashlib.sha256(
        f"kokoro|{VOICE}|{speed:.3f}|{prepared}".encode("utf-8")).hexdigest()[:32]
    cdir = _cache_dir(cache_dir)
    cached = cdir / f"{key}.wav"
    ok, _ = voice_engine.validate_wav(cached)
    if ok:
        dest = Path(out_wav)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), prefix=f".{dest.name}-", suffix=".tmp")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            tmp.write_bytes(cached.read_bytes())
            os.replace(tmp, dest)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return round(voice_engine.probe_duration(dest) or 0.0, 3)
    duration = synthesize(text, out_wav, emotion=emotion, base_speed=base_speed, pipeline=pipeline)
    try:
        ok, _ = voice_engine.validate_wav(Path(out_wav))
        if ok:
            fd, tmp_name = tempfile.mkstemp(dir=str(cdir), prefix=".kokoro-", suffix=".tmp")
            os.close(fd)
            tmp = Path(tmp_name)
            try:
                tmp.write_bytes(Path(out_wav).read_bytes())
                tmp = Path(tmp_name)
                os.replace(tmp, cached)
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
    except OSError:
        pass
    return duration
