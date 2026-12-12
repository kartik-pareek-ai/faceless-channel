"""Avatar animation: a talking mouth plus a gentle bob.

The reference videos all show the same cartoon side character at the bottom
corner, talking while he is on screen. A full AI lip-sync model needs a real
human face and a GPU, and it does not work on a flat cartoon drawing. So this
module does the simpler thing that reads the same on screen:

1. It reads the voice track's loudness envelope frame by frame.
2. When the voice is loud, it draws the mouth open; when quiet, closed.
3. It adds a small up-down bob so the character feels alive.

The mouth is drawn over the avatar's closed-smile line, so the original
expression is kept. Output is a short transparent WebM/PNG-sequence clip
that the renderer overlays on the slides.
"""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageDraw

FPS = 30

# Mouth position inside assets/avatar.png (832x976), measured on the face:
# a wide closed smile under the nose, chin crease below it.
MOUTH_CX = 0.497   # fraction of width  (413 / 832)
MOUTH_CY = 0.412   # fraction of height (402 / 976)
MOUTH_W = 0.215    # mouth width, fraction of avatar width
OPEN_H = 0.052     # max open height, fraction of avatar height

SKIN = (196, 143, 105, 255)
MOUTH_IN = (96, 44, 40, 255)
TONGUE = (214, 110, 105, 255)
LINE = (28, 22, 20, 255)


def _loudness(audio: Path, fps: int = FPS) -> list[float]:
    """Per-frame loudness (0..1) of the voice, from a 16 kHz mono wav."""
    if not audio.exists():
        return []
    tmp = audio.with_suffix(".lipsync.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(audio),
            "-ar", "16000", "-ac", "1", "-f", "wav", str(tmp),
        ],
        check=False,
        capture_output=True,
    )
    if not tmp.exists():
        return []
    try:
        with wave.open(str(tmp), "rb") as handle:
            frames = handle.readframes(handle.getnframes())
            rate = handle.getframerate()
            width = handle.getsampwidth()
    finally:
        tmp.unlink(missing_ok=True)
    if width != 2 or not frames:
        return []

    import struct

    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    per_frame = max(1, rate // fps)
    levels: list[float] = []
    for start in range(0, len(samples), per_frame):
        chunk = samples[start : start + per_frame]
        if not chunk:
            break
        peak = max(abs(s) for s in chunk) / 32768.0
        levels.append(min(1.0, peak * 1.6))
    return levels


def _open_amount(level: float) -> float:
    """Map loudness to mouth openness; small sounds keep the mouth shut."""
    if level < 0.10:
        return 0.0
    return min(1.0, (level - 0.10) / 0.55)


def draw_mouth(img: Image.Image, amount: float) -> Image.Image:
    """Return a copy of the avatar with the mouth opened by `amount` (0..1)."""
    if amount <= 0.02:
        return img
    out = img.copy()
    w, h = out.size
    cx, cy = MOUTH_CX * w, MOUTH_CY * h
    mw = MOUTH_W * w
    mh = OPEN_H * h * amount
    draw = ImageDraw.Draw(out)

    # erase the closed smile line with skin colour first
    pad = 6
    draw.rounded_rectangle(
        [cx - mw / 2 - pad, cy - mh - pad * 2, cx + mw / 2 + pad, cy + mh + pad * 2],
        radius=10,
        fill=SKIN,
    )
    # open mouth: dark oval with a tongue at the bottom, slight smile corners
    draw.ellipse([cx - mw / 2, cy - mh / 2, cx + mw / 2, cy + mh / 2], fill=MOUTH_IN)
    draw.ellipse(
        [cx - mw * 0.30, cy + mh * 0.08, cx + mw * 0.30, cy + mh * 0.48],
        fill=TONGUE,
    )
    # smile corners so it still looks like the same character
    for side in (-1, 1):
        x = cx + side * mw / 2
        draw.line([x - side * 8, cy, x + side * 2, cy - mh * 0.35], fill=LINE, width=7)
    return out


def build_talking_clip(
    avatar: Path,
    audio: Path,
    out_path: Path,
    duration: float,
    fps: int = FPS,
) -> Path:
    """Render the bobbing, lip-syncing avatar frames.

    Returns the folder with f00000.png... frames (RGBA, true transparency)
    at `fps`. The renderer consumes the PNG sequence directly because
    this ffmpeg build loses VP9 alpha in WebM.
    """
    base = Image.open(avatar).convert("RGBA")
    levels = _loudness(audio, fps)
    frames = int(round(duration * fps)) or 1
    if not levels:
        levels = [0.0] * frames

    fade = 6  # frames of mouth easing so the flap does not look mechanical
    amount = 0.0
    sequence_dir = out_path.parent / (out_path.stem + "_frames")
    sequence_dir.mkdir(parents=True, exist_ok=True)

    for index in range(frames):
        level = levels[min(index, len(levels) - 1)]
        target = _open_amount(level)
        amount += (target - amount) * 0.55
        frame = draw_mouth(base, amount)
        # gentle bob, about one breath every 2.8 seconds
        import math

        dy = int(6 * math.sin(2 * math.pi * (index / fps) / 2.8))
        if dy:
            shifted = Image.new("RGBA", frame.size, (0, 0, 0, 0))
            shifted.alpha_composite(frame, dest=(0, dy))
            frame = shifted
        frame.save(sequence_dir / f"f{index:05d}.png")

    # Encode as an alpha WebM. NOTE: this ffmpeg build drops alpha for VP9
    # (yuva420p comes out as yuv420p), so the renderer overlays the PNG
    # sequence directly. The sequence is kept on purpose.
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(fps),
            "-i", str(sequence_dir / "f%05d.png"),
            "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "32",
            "-pix_fmt", "yuva420p",
            str(out_path),
        ],
        check=False,
        capture_output=True,
    )
    return sequence_dir
