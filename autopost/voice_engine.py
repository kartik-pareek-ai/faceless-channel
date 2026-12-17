"""Phase 5 voice engine: shared Edge TTS primitives (emergency fallback).

Kokoro TTS (``autopost.kokoro_voice``) is the default production engine.
Edge TTS stays here as the free emergency fallback. This module owns
everything around one narration text: preparation, segmentation, bounded
retries, audio validation, caching, and atomic file writes. ``voice.py``
keeps the scene-level contract (per-scene wav + sidecar) and the Dhvani path
unchanged; the Edge path now delegates segment synthesis here.

Nothing here invents an audio duration. Durations are measured with ffprobe;
when measurement is impossible the caller records a validation failure and
the estimate fallback in ``voice.make_sidecar`` stays clearly a fallback.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config

# ---------------------------------------------------------------- settings
MIN_MP3_BYTES = 200
MIN_WAV_BYTES = 1000
MAX_SEG_CHARS = 700
MIN_SEG_CHARS = 120


def _get_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int(config.get(name) or default)
    except (TypeError, ValueError):
        value = default
    return max(lo, min(hi, value))


def _get_float(name: str, default: float, lo: float, hi: float) -> float:
    try:
        value = float(config.get(name) or default)
    except (TypeError, ValueError):
        value = default
    return max(lo, min(hi, value))


def _clean_percent(raw: str, default: str) -> str:
    raw = (raw or "").strip()
    if not re.fullmatch(r"[+-]?\d+%", raw):
        return default
    return raw


def _clean_pitch(raw: str) -> str:
    raw = (raw or "").strip()
    if not re.fullmatch(r"[+-]?\d+Hz", raw):
        return "+0Hz"
    return raw


@dataclass
class VoiceSettings:
    """One production voice configuration, shared by Shorts and long-form."""

    voice: str = "en-IN-PrabhatNeural"
    rate: str = "+8%"
    pitch: str = "+0Hz"
    volume: str = "+0%"
    timeout: float = 30.0
    retries: int = 2
    retry_delay: float = 0.5
    cache_dir: Path | None = field(default=None, repr=False)

    @property
    def cache_key(self) -> str:
        raw = "|".join(["edge", self.voice, self.rate, self.pitch,
                        self.volume, "wav24000"])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def text_key(self, prepared: str) -> str:
        return hashlib.sha256(
            f"{self.cache_key}|{prepared}".encode("utf-8")).hexdigest()[:24]


def load_settings() -> VoiceSettings:
    # English-only policy: the voice is fixed. TTS_VOICE in .env can no
    # longer select a Hindi (or any other) voice.
    from . import language_policy

    voice = language_policy.voice()
    cache_dir = (config.get("VOICE_CACHE_DIR") or "").strip()
    return VoiceSettings(
        voice=voice,
        rate=_clean_percent(config.get("TTS_RATE"), "+8%"),
        pitch=_clean_pitch(config.get("TTS_PITCH")),
        volume=_clean_percent(config.get("TTS_VOLUME"), "+0%"),
        timeout=_get_float("TTS_TIMEOUT", 30.0, 2.0, 120.0),
        retries=_get_int("TTS_RETRIES", 2, 0, 4),
        retry_delay=_get_float("TTS_RETRY_DELAY", 0.5, 0.0, 10.0),
        cache_dir=Path(cache_dir) if cache_dir else None,
    )


# ---------------------------------------------------------------- text prep
_ABBREV = {
    "mr": "Mister", "mrs": "Missus", "dr": "Doctor", "st": "Saint",
    "vs": "versus", "etc": "etcetera", "approx": "approximately",
    "fig": "figure", "no": "number", "km": "kilometres", "cm": "centimetres",
    "mt": "metres", "ft": "feet", "sq": "square", "dept": "department",
    "gen": "General", "col": "Colonel", "sgt": "Sergeant", "capt": "Captain",
    "lt": "Lieutenant", "prof": "Professor", "rev": "Reverend",
    "jan": "January", "feb": "February", "mar": "March", "apr": "April",
    "jun": "June", "jul": "July", "aug": "August", "sep": "September",
    "sept": "September", "oct": "October", "nov": "November", "dec": "December",
}
_MONTHS = {"january", "february", "march", "april", "may", "june", "july",
           "august", "september", "october", "november", "december"}

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven",
         "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
         "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
         "eighty", "ninety"]


def _num_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, rem = divmod(n, 10)
        return _TENS[tens] + (f" {_ONES[rem]}" if rem else "")
    if n < 1000:
        hundreds, rem = divmod(n, 100)
        return _ONES[hundreds] + " hundred" + (f" {_num_words(rem)}" if rem else "")
    if n < 10000:
        thousands, rem = divmod(n, 1000)
        return _num_words(thousands) + " thousand" + (f" {_num_words(rem)}" if rem else "")
    return str(n)


def _year_words(year: int) -> str:
    if 1100 <= year <= 1999:
        hi, lo = divmod(year, 100)
        if lo == 0:
            return f"{_num_words(hi)} hundred"
        return f"{_num_words(hi)} {_num_words(lo) if lo >= 10 else _ONES[lo]}"
    if 2000 <= year <= 2099:
        rest = year - 2000
        if rest == 0:
            return "two thousand"
        return "two thousand " + _num_words(rest)
    return _num_words(year)


@dataclass
class Pronunciation:
    """Optional, explicit name fixes from ``VOICE_PRONUNCIATIONS``.

    Format: ``Wrong Name=right name;Other=other``. Empty means no mapping.
    This never guesses: only exact, owner-supplied entries are applied.
    """

    mapping: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Pronunciation":
        raw = config.get("VOICE_PRONUNCIATIONS")
        out: dict[str, str] = {}
        for part in raw.split(";"):
            part = part.strip()
            if "=" in part:
                wrong, right = part.split("=", 1)
                wrong, right = wrong.strip(), right.strip()
                if wrong and right:
                    out[wrong] = right
        return cls(out)

    def apply(self, text: str) -> str:
        for wrong, right in self.mapping.items():
            text = re.sub(re.escape(wrong), right, text, flags=re.IGNORECASE)
        return text


def _expand_abbrev(match: re.Match) -> str:
    word = match.group(0)
    core = word.rstrip(".")
    repl = _ABBREV.get(core.lower())
    # The dot of "Dr."/"St." is not a sentence end: drop it.
    return repl if repl is not None else word


def prepare_text(text: str, pron: Pronunciation | None = None) -> str:
    """Deterministic, conservative TTS text. Original stays in the script.

    - collapse whitespace, strip markdown-ish markers and control chars
    - expand common abbreviations (``Dr.`` -> ``Doctor``) unless the token
      is a month-day/name context handled below
    - ``$``/``%``/``&`` become words; digit groups become number words;
      plain years (1000-2099) read as years
    - decimal numbers keep their spoken form (``3.5`` -> ``three point five``)
    - optional explicit pronunciation map, applied last
    """
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text or "")
    # Emotion tags are stripped by voice.py already; drop any leftover here so
    # a tag can never be spoken aloud.
    t = re.sub(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]", " ", t, flags=re.IGNORECASE)
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return ""

    def _money(m: re.Match) -> str:
        return f"{_num_words(int(m.group(1).replace(',', '')))} dollars"

    def _percent(m: re.Match) -> str:
        return f"{_num_words(int(m.group(1)))} percent"

    t = re.sub(r"\$\s*([\d,]+)", _money, t)
    t = re.sub(r"(\d+)\s*%", _percent, t)
    t = t.replace("&", " and ")

    def _time(m: re.Match) -> str:
        return f"{_num_words(int(m.group(1)))} {_num_words(int(m.group(2)))}"

    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", _time, t)

    def _decimal(m: re.Match) -> str:
        whole, frac = m.group(1), m.group(2)
        frac_words = " ".join(_ONES[int(d)] for d in frac)
        return f"{_num_words(int(whole))} point {frac_words}"

    t = re.sub(r"\b(\d+)\.(\d+)\b", _decimal, t)

    def _number(m: re.Match) -> str:
        digits = m.group(0).replace(",", "")
        value = int(digits)
        before = t[max(0, m.start() - 24):m.start()].strip().lower()
        tokens = re.findall(r"[a-z$%]+", before)
        prev_word = tokens[-1] if tokens else ""
        quantity_words = {"$", "%", "rs", "kg", "km", "metres", "meters",
                          "feet", "ft", "cms", "cm", "dollars", "rupees"}
        # A bare 4-digit number in 1000-2099 reads as a year, unless the word
        # before it says it is a quantity ("500 metres", "1000 km" stay counts).
        if (1000 <= value <= 2099 and len(digits) == 4 and "," not in m.group(0)
                and prev_word not in quantity_words):
            return _year_words(value)
        return _num_words(value)

    t = re.sub(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+\b", _number, t)

    def _abbrev(m: re.Match) -> str:
        token = m.group(0)
        core = token.rstrip(".").lower()
        # "No. 5" is a number marker; "St." before a place/name is Saint.
        return _expand_abbrev(m) if core in _ABBREV else token

    # Month abbreviations before a day number: "Jan. 5" / "Jan 5" -> January 5.
    t = re.sub(
        r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(?=\d)",
        lambda m: _ABBREV[m.group(1).lower()] + " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\b[A-Za-z]{1,5}\.", _abbrev, t)
    t = re.sub(r"\bapprox\b", "approximately", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip()
    if pron is not None and pron.mapping:
        t = pron.apply(t)
    return t


# ---------------------------------------------------------------- segmentation
_SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


def segment_text(text: str, max_chars: int = MAX_SEG_CHARS) -> list[str]:
    """Split into safe speech segments at sentence boundaries first.

    Very long sentences split at commas/semicolons, then at spaces. Words
    are never cut. Order is preserved; empty output means empty input.
    """
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    max_chars = max(80, min(max_chars, 2000))
    sentences = [s.strip() for s in _SENT_END.split(text) if s.strip()]
    out: list[str] = []
    buf = ""
    for sent in sentences:
        if len(sent) > max_chars:
            if buf:
                out.append(buf)
                buf = ""
            out.extend(_hard_split(sent, max_chars))
            continue
        if buf and len(buf) + 1 + len(sent) > max_chars:
            out.append(buf)
            buf = sent
        else:
            buf = f"{buf} {sent}".strip()
    if buf:
        out.append(buf)
    return out


def _hard_split(sent: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    rest = sent.strip()
    while len(rest) > max_chars:
        cut = rest.rfind(",", 0, max_chars)
        if cut < max_chars * 0.4:
            cut = rest.rfind(";", 0, max_chars)
        if cut < max_chars * 0.4:
            cut = rest.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        piece = rest[:cut].strip()
        if piece:
            pieces.append(piece)
        rest = rest[cut:].lstrip(",; ")
    if rest.strip():
        pieces.append(rest.strip())
    return pieces


# ---------------------------------------------------------------- audio probe
def probe_duration(path: Path) -> float | None:
    """Real duration in seconds, or None. Never fabricates a number.

    ffprobe first (any format). When ffprobe is missing or cannot read the
    file and the file is a wav, the stdlib ``wave`` module measures the
    real frame count instead — still a measurement, never an estimate.
    """
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True,
        )
        dur = float((probe.stdout or "").strip())
        if dur > 0:
            return dur
    except Exception:  # noqa: BLE001 - fall through to the wav measurement
        pass
    # Try the stdlib wav reader regardless of suffix: cache temp files use
    # ".tmp" while holding wav data, and wave.open rejects non-wav files.
    try:
        import wave

        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate()
            if rate:
                return wf.getnframes() / float(rate)
    except Exception:  # noqa: BLE001
        return None
    return None


def validate_wav(path: Path, *, min_bytes: int = MIN_WAV_BYTES) -> tuple[bool, str]:
    """(ok, reason). Checks existence, size and a real measured duration."""
    if not path.exists():
        return False, "missing"
    try:
        size = path.stat().st_size
    except OSError:
        return False, "missing"
    if size < min_bytes:
        return False, f"too_small:{size}"
    dur = probe_duration(path)
    if dur is None:
        return False, "unreadable"
    if dur <= 0:
        return False, "zero_duration"
    return True, "ok"


def expected_range_ok(dur: float, text: str, *, rate: str = "+8%") -> bool:
    """Sanity range only: speech is roughly 2.0-3.2 words/sec at +8%.

    Used to flag wildly wrong audio, never to invent a duration.
    """
    words = max(len(text.split()), 1)
    try:
        pct = float(rate.strip("%"))
    except ValueError:
        pct = 8.0
    wps = 2.55 * (1.0 + pct / 100.0)
    lo, hi = words / (wps * 2.2), words / (wps * 0.35) + 1.0
    return lo <= dur <= hi


def _validate_and_measure_wav(wav: Path, prepared_text: str, settings: VoiceSettings) -> tuple[float | None, str]:
    """(measured duration, reason). Reason "ok" only for real, sane audio."""
    ok, reason = validate_wav(wav)
    if not ok:
        return None, reason
    dur = probe_duration(wav)
    if dur is None:
        return None, "unreadable"
    if not expected_range_ok(dur, prepared_text, rate=settings.rate):
        return dur, "duration_out_of_range"
    return dur, "ok"


# ---------------------------------------------------------------- cache
class VoiceCache:
    """On-disk wav cache keyed by (settings, prepared text).

    Writes are atomic (temp file + os.replace in the same folder), reads are
    validated before reuse, and corrupt entries are dropped. One entry per
    prepared-text hash, so different segment texts never collide.
    """

    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, settings: VoiceSettings, prepared: str) -> Path:
        return self.dir / f"{settings.text_key(prepared)}.wav"

    def get(self, settings: VoiceSettings, prepared: str) -> Path | None:
        path = self.path_for(settings, prepared)
        ok, _ = validate_wav(path)
        if ok:
            return path
        if path.exists():  # corrupt or truncated: drop it, never reuse
            try:
                path.unlink()
            except OSError:
                pass
        return None

    def put(self, settings: VoiceSettings, prepared: str, src: Path) -> Path:
        dest = self.path_for(settings, prepared)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.dir), prefix=".voice-", suffix=".tmp")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            tmp.write_bytes(src.read_bytes())
            ok, _ = validate_wav(tmp)
            if not ok:
                tmp.unlink(missing_ok=True)
                raise VoiceError("cache entry failed validation", reason="invalid_cache_entry")
            os.replace(tmp, dest)
            return dest
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    def cleanup_stale(self, max_age_s: float = 3600.0) -> int:
        """Remove leftover temp files from crashed runs. Returns count."""
        removed = 0
        now = time.time()
        for path in self.dir.glob(".voice-*"):
            try:
                if now - path.stat().st_mtime > max_age_s:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
        return removed


def default_cache() -> VoiceCache:
    settings = load_settings()
    directory = settings.cache_dir or (config.ROOT / "voice_cache")
    return VoiceCache(directory)


# ---------------------------------------------------------------- synthesis
class VoiceError(RuntimeError):
    """Voice generation failed. ``reason`` is machine-readable, no secrets."""

    def __init__(self, message: str, reason: str = "tts_failed"):
        super().__init__(message)
        self.reason = reason


def _atomic_copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), prefix=f".{dest.name}-", suffix=".tmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        tmp.write_bytes(src.read_bytes())
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


async def _stream_edge(text: str, settings: VoiceSettings, mp3_path: Path) -> list[dict]:
    import edge_tts  # imported lazily: tests mock the transport below

    comm = edge_tts.Communicate(
        text, settings.voice,
        rate=settings.rate, volume=settings.volume, pitch=settings.pitch,
        boundary="WordBoundary",
        connect_timeout=int(settings.timeout),
        receive_timeout=int(settings.timeout),
    )
    words: list[dict] = []
    with open(mp3_path, "wb") as fh:
        async for chunk in comm.stream():
            kind = chunk.get("type")
            if kind == "audio":
                fh.write(chunk["data"])
            elif kind == "WordBoundary":
                words.append({
                    "w": chunk["text"],
                    "s": round((chunk.get("offset") or 0) / 10_000_000, 3),
                    "e": round(((chunk.get("offset") or 0) + (chunk.get("duration") or 0)) / 10_000_000, 3),
                })
    return words


def _run_edge_once(text: str, settings: VoiceSettings, work_dir: Path) -> tuple[list[dict], Path]:
    """One attempt. Returns (words, mp3_path). Raises VoiceError on failure."""
    mp3 = work_dir / "seg.mp3"
    try:
        words = _async_run(lambda: _stream_edge(text, settings, mp3))
    except Exception as exc:  # noqa: BLE001 - classified for the caller
        name = type(exc).__name__.lower()
        if "timeout" in name or "timed" in name:
            raise VoiceError(f"edge-tts timeout: {exc}", reason="timeout") from exc
        if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
            raise VoiceError(f"edge-tts network error: {exc}", reason="network") from exc
        raise VoiceError(f"edge-tts failed: {exc}", reason="service") from exc
    if not mp3.exists() or mp3.stat().st_size < MIN_MP3_BYTES:
        raise VoiceError("edge-tts returned empty audio", reason="empty_audio")
    return words, mp3


def _async_run(coro_factory):
    """Run a transport factory and return its result.

    The factory returns either a coroutine (real edge-tts) or a plain value
    (mocked transports in tests). Plain values run directly; coroutines run
    on a fresh selector loop, or in a helper thread when a loop is already
    running in this thread. This keeps one code path for production and
    tests without an event loop fighting the suite network block.
    """
    import inspect

    coro = coro_factory()
    if not inspect.iscoroutine(coro):
        return coro() if callable(coro) else coro
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _drive(coro)
    import threading

    box: dict = {}

    def _target():
        try:
            box["value"] = _drive(coro)
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _drive(coro):
    """Run one coroutine on a fresh selector loop."""
    import asyncio

    loop = asyncio.SelectorEventLoop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        try:
            loop.close()
        except Exception:  # noqa: BLE001
            pass
        asyncio.set_event_loop(None)


def _mp3_to_wav(mp3: Path, wav: Path) -> None:
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
         "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
        capture_output=True, text=True,
    )
    if result.returncode != 0 or not wav.exists():
        raise VoiceError("ffmpeg could not decode edge-tts audio", reason="decode_failed")


@dataclass
class SynthResult:
    wav: Path
    words: list[dict] = field(default_factory=list)
    duration: float | None = None
    segments: int = 1
    from_cache: bool = False
    attempts: int = 0
    retries: int = 0


def synthesize_segment(text: str, out_wav: Path, settings: VoiceSettings,
                       cache: VoiceCache | None = None,
                       telemetry: dict | None = None) -> SynthResult:
    """Generate one narration segment with retries, validation, cache.

    ``text`` is prepared (not normalized) text. Returns words from the last
    generated segment (tests/mocks may return none) and the measured
    duration. Raises VoiceError with a machine-readable reason; partial
    files are removed so a failure cannot look like a finished scene.
    """
    started = time.perf_counter()
    prepared = prepare_text(text)
    if not prepared:
        raise VoiceError("empty narration text", reason="empty_text")
    segments = segment_text(prepared)
    if not segments:
        raise VoiceError("empty narration text", reason="empty_text")

    cache = cache or default_cache()
    telemetry = telemetry if telemetry is not None else {}
    telemetry.setdefault("segments", 0)
    telemetry["segments"] += len(segments)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    total_words: list[dict] = []
    total_attempts = 0
    total_retries = 0
    seg_wavs: list[Path] = []
    durations: list[float] = []

    with tempfile.TemporaryDirectory(prefix="voice-seg-", dir=str(out_wav.parent)) as td:
        work = Path(td)
        for idx, seg in enumerate(segments):
            cached = cache.get(settings, seg)
            if cached is not None:
                telemetry["cache_hits"] = telemetry.get("cache_hits", 0) + 1
                seg_wav = work / f"seg{idx}.wav"
                seg_wav.write_bytes(cached.read_bytes())
                seg_wavs.append(seg_wav)
                durations.append(probe_duration(seg_wav) or 0.0)
                continue
            telemetry["cache_misses"] = telemetry.get("cache_misses", 0) + 1
            words, attempts = _synthesize_with_retries(seg, settings, work, telemetry)
            total_attempts += attempts
            total_retries += max(attempts - 1, 0)
            seg_wav = work / f"seg{idx}.wav"
            _mp3_to_wav(work / "seg.mp3", seg_wav)
            dur_seg, reason = _validate_and_measure_wav(seg_wav, seg, settings)
            if reason != "ok":
                telemetry["validation_failures"] = telemetry.get("validation_failures", 0) + 1
                raise VoiceError(f"generated audio failed validation ({reason})",
                                 reason="invalid_audio")
            cache.put(settings, seg, seg_wav)
            seg_wavs.append(seg_wav)
            durations.append(dur_seg or 0.0)
            _offset_words(total_words, words, seg_wavs[:-1], durations)
        if len(seg_wavs) == 1:
            _atomic_copy(seg_wavs[0], out_wav)
            words = total_words or _last_words(seg_wavs, work)
        else:
            _concat_wavs(seg_wavs, out_wav, work)
            words = total_words
        if not words:
            # Cached audio has no word timings. Estimate them from the real
            # measured duration (as the Dhvani path always did) instead of
            # writing an empty captions list.
            try:
                from .tts import _estimate_words

                words = _estimate_words(prepared, probe_duration(out_wav) or sum(durations))
            except Exception:  # noqa: BLE001
                words = []

    ok, reason = validate_wav(out_wav)
    if not ok:
        out_wav.unlink(missing_ok=True)
        telemetry["validation_failures"] = telemetry.get("validation_failures", 0) + 1
        raise VoiceError(f"final audio failed validation ({reason})", reason="invalid_audio")
    dur = probe_duration(out_wav)
    telemetry["generated"] = telemetry.get("generated", 0) + 1
    telemetry["seconds"] = round(telemetry.get("seconds", 0.0) + (time.perf_counter() - started), 3)
    telemetry["retries"] = telemetry.get("retries", 0) + total_retries
    telemetry["attempts"] = telemetry.get("attempts", 0) + total_attempts
    telemetry["total_duration"] = round(telemetry.get("total_duration", 0.0) + (dur or 0.0), 3)
    return SynthResult(wav=out_wav, words=words, duration=dur,
                       segments=len(segments), from_cache=False,
                       attempts=total_attempts, retries=total_retries)


def _last_words(seg_wavs: list[Path], work: Path) -> list[dict]:
    return []


def _offset_words(total: list[dict], words: list[dict], prior: list[Path],
                  prior_durations: list[float] | None = None) -> None:
    if not words:
        return
    if prior_durations:
        offset = sum(prior_durations[:-1] if len(prior_durations) > len(prior) else prior_durations)
    else:
        offset = 0.0
        for wav in prior:
            dur = probe_duration(wav)
            if dur:
                offset += dur
    for w in words:
        item = dict(w)
        item["s"] = round(float(item.get("s") or 0.0) + offset, 3)
        item["e"] = round(float(item.get("e") or 0.0) + offset, 3)
        total.append(item)


def _synthesize_with_retries(seg: str, settings: VoiceSettings, work: Path,
                             telemetry: dict) -> tuple[list[dict], int]:
    attempts = settings.retries + 1
    last: VoiceError | None = None
    for attempt in range(attempts):
        telemetry["attempts"] = telemetry.get("attempts", 0) + 1
        try:
            words, _mp3 = _run_edge_once(seg, settings, work)
            return words, attempt + 1
        except VoiceError as exc:
            last = exc
            telemetry.setdefault("failures", []).append(
                {"stage": "edge_tts", "error": exc.reason})
            if attempt + 1 >= attempts:
                break
            telemetry["retries"] = telemetry.get("retries", 0) + 1
            time.sleep(min(10.0, settings.retry_delay * (2 ** attempt)))
    raise last or VoiceError("edge-tts failed", reason="service")


def _concat_wavs(seg_wavs: list[Path], out_wav: Path, work: Path) -> None:
    list_file = work / "concat.txt"
    list_file.write_text("".join(f"file '{p.resolve()}'\n" for p in seg_wavs), encoding="utf-8")
    tmp_out = work / "joined.wav"
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(list_file), "-c:a", "pcm_s16le", str(tmp_out)],
        capture_output=True, text=True,
    )
    if result.returncode != 0 or not tmp_out.exists():
        raise VoiceError("ffmpeg could not assemble narration segments", reason="decode_failed")
    _atomic_copy(tmp_out, out_wav)


def new_telemetry() -> dict:
    return {
        "engine": "edge", "segments": 0, "generated": 0, "attempts": 0,
        "retries": 0, "cache_hits": 0, "cache_misses": 0,
        "validation_failures": 0, "total_duration": 0.0, "seconds": 0.0,
        "failed": 0, "failures": [],
    }
