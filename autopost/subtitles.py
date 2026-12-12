"""Builds an ASS subtitle file with big short caption groups."""
from __future__ import annotations

from pathlib import Path

from PIL import ImageFont

MAX_WIDTH = 900  # usable pixels between the side margins
BASE_SIZE = 80
MIN_SIZE = 52
_FONT_CANDIDATES = ("arialbd.ttf", "ariblk.ttf", "C:/Windows/Fonts/ariblk.ttf")

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,80,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,1,0,1,10,4,2,80,80,600,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

FADE = r"{\fad(60,60)}"


def _ts(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    rest = seconds % 60
    return f"{hours}:{minutes:02d}:{rest:05.2f}"


def _clean(text: str) -> str:
    return text.replace("{", "").replace("}", "").replace("\n", " ").strip().upper()


def _measure(text: str, size: int) -> int:
    for name in _FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(name, size)
        except OSError:
            continue
        return int(font.getlength(text))
    return int(len(text) * size * 0.72)


def _font_size(text: str) -> int:
    """Shrinks the caption font when a line would run past the frame edge."""
    size = BASE_SIZE
    while size > MIN_SIZE and _measure(text, size) > MAX_WIDTH:
        size -= 4
    return size


def _group(words: list[dict], max_words: int = 3, max_chars: int = 18) -> list[dict]:
    groups: list[dict] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        groups.append(
            {
                "text": " ".join(w["text"] for w in current),
                "start": current[0]["start"],
                "end": current[-1]["end"],
            }
        )
        current.clear()

    for word in words:
        current.append(word)
        text_len = len(" ".join(w["text"] for w in current))
        if len(current) >= max_words or text_len >= max_chars:
            flush()
    flush()
    return groups


def write_ass(words: list[dict], out_path: Path, audio_duration: float) -> Path:
    if words:
        groups = _group(words)
    else:
        groups = [{"text": "", "start": 0.0, "end": audio_duration}]
    lines = [HEADER]
    for index, group in enumerate(groups):
        start = group["start"]
        end = groups[index + 1]["start"] if index + 1 < len(groups) else audio_duration
        if end <= start:
            end = start + 0.35
        text = _clean(group["text"])
        size = _font_size(text)
        style = f"\\fs{size}" if size != BASE_SIZE else ""
        lines.append(
            f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{FADE}{{{style}}}{text}\n"
        )
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path
