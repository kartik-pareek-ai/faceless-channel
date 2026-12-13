"""Hindi TTS — Dhvani 0.5 (main, clone) + Kitten TTS (backup).

Dhvani: assets/bunty_ref.wav (3.25s) + bunty_ref.txt se Bunty ki awaaz
clone karke bolta hai. steps=5 default (tez). Model pehle `cache/dhvani_repo`,
phir C:/tmp/dhvaani_local (local test), phir HF mirror se aata hai.

Kitten: Dhvani fail ho to backup. MFCC/sample-rate alag hai, isliye iska
audio pipeline me resample hota hai.

Usage (repo root se):
    python -m tts_engine.tts_generator --text "line" --out out.wav
    python -m tts_engine.tts_generator --text-file script.txt --out out.wav
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SAMPLE_RATE = 24000
TAG_RE = re.compile(r"\[(NORMAL|EXCITED|SAD|ANGRY|SURPRISE|WHISPER|FIRM|WARM|QUESTION|SHOUT)\]")

_models: dict = {}


def load_config() -> dict:
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def parse_segments(text: str) -> list[tuple[str, str]]:
    """Script ko (emotion, text) segments me todo. Tag nahi hai to normal."""
    parts = TAG_RE.split(text)
    segments: list[tuple[str, str]] = []
    emotion = "normal"
    for part in parts:
        if part in ("NORMAL", "EXCITED", "SAD", "ANGRY", "SURPRISE", "WHISPER", "FIRM", "WARM", "QUESTION", "SHOUT"):
            emotion = part.lower()
            continue
        chunk = (part or "").strip()
        if chunk:
            segments.append((emotion, chunk))
    if not segments and text.strip():
        segments.append(("normal", text.strip()))
    return segments


def clean_text_for_tts(text: str) -> str:
    """Tags aur extra spaces saaf karke sirf bolne wala text do."""
    return re.sub(r"\s+", " ", TAG_RE.sub("", text or "")).strip()


def _split_sentences(text: str, max_chars: int) -> list[str]:
    """Lambe text ko ~max_chars ke tukdo me todo (sentence boundary dhundho)."""
    out: list[str] = []
    buf = ""
    for sentence in re.split(r"(?<=[।.!?])\s+", text):
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(buf) + len(sentence) + 1 <= max_chars:
            buf = f"{buf} {sentence}".strip()
        else:
            if buf:
                out.append(buf)
            while len(sentence) > max_chars:
                out.append(sentence[:max_chars].strip())
                sentence = sentence[max_chars:].strip()
            buf = sentence
    if buf:
        out.append(buf)
    return [s for s in out if s]


def _dhvani_model_dir() -> Path:
    env_dir = os.environ.get("DHVANI_MODEL_DIR")
    if env_dir and (Path(env_dir) / "model.safetensors").exists():
        return Path(env_dir)
    for cand in (ROOT / "cache" / "dhvani_repo", Path(r"C:\tmp\dhvaani_local")):
        if (cand / "model.safetensors").exists():
            return cand
    return ROOT / "cache" / "dhvani_repo"


def _load_dhvani():
    if "dhvani" not in _models:
        import torch
        n = os.cpu_count() or 4
        # Saare cores use karo — 2 vCPU runner par n-1=1 thread inference ko aadha slow karta tha.
        per = int(os.environ.get("DHVANI_THREADS", "0") or 0) or max(1, n)
        torch.set_num_threads(per)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        try:
            torch.backends.mkldnn.enabled = True
        except Exception:
            pass
        sys.path.insert(0, str(ROOT / "dhvani"))
        from dhvaani import DhVaani

        model_dir = _dhvani_model_dir()
        if not (model_dir / "model.safetensors").exists():
            from huggingface_hub import snapshot_download
            snapshot_download(
                repo_id="skandyruban/dhvaani-0.5",
                local_dir=str(model_dir),
                ignore_patterns=["*.md", "samples/*", ".cache/*"],
            )
        if not (model_dir / "_backend").exists():
            import shutil
            src = ROOT / "dhvani" / "_backend"
            if src.exists():
                shutil.copytree(src, model_dir / "_backend", dirs_exist_ok=True)
        if not (model_dir / "dhvaani.py").exists():
            import shutil
            shutil.copy(ROOT / "dhvani" / "dhvaani.py", model_dir / "dhvaani.py")
        _models["dhvani"] = DhVaani(model_dir=str(model_dir))
        print("[tts_engine] Dhvani 0.5 loaded (clone, Bunty)")
    return _models["dhvani"]


def _load_kitten():
    if "kitten" not in _models:
        from kittenml import KittenTTS

        cfg = load_config()
        kit = cfg.get("kitten", {})
        _models["kitten"] = KittenTTS(
            model_name=kit.get("model", "KittenML/kitten-tts-2"),
            device=kit.get("device") or None,
        )
        print("[tts_engine] Kitten TTS loaded (backup)")
    return _models["kitten"]


def _gen_dhvani(text: str, tmp_wav: Path, steps: int = 5, speed: float = 1.0) -> "object":
    import soundfile as sf
    import torch

    cfg = load_config()
    ref_wav = ROOT / cfg.get("dhvani", {}).get("ref_wav", "assets/bunty_ref.wav")
    ref_txt = ROOT / cfg.get("dhvani", {}).get("ref_txt", "assets/bunty_ref.txt")
    ref_text = ref_txt.read_text(encoding="utf-8").strip()
    tts = _load_dhvani()
    with torch.inference_mode():
        tts.synthesize(text, str(ref_wav), ref_text, str(tmp_wav),
                       num_step=steps, speed=speed, seed=666)
    arr, sr = sf.read(str(tmp_wav))
    if sr != SAMPLE_RATE:
        raise RuntimeError(f"Dhvani sample rate {sr} hai, {SAMPLE_RATE} chahiye")
    return arr.astype("float32")


def _gen_kitten(model, text: str, voice: str = "expr-voice-5-m") -> "object":
    import inspect
    import numpy as np

    # Kitten 0.9.x me do API hain: legacy (speed=...) aur naya bada model
    # (voice/reference, speed nahi). Dono ke saath chale, isliye signature dekho.
    try:
        params = inspect.signature(model.generate).parameters
    except Exception:
        params = {}
    kwargs: dict = {}
    if "voice" in params:
        kwargs["voice"] = voice
    if "speed" in params:
        kwargs["speed"] = 1.0
    audio = model.generate(text, **kwargs)
    arr = np.asarray(audio, dtype=np.float32).reshape(-1)
    # Kitten 24kHz bhejta hai; alag ho to simple resample (linear) kar do.
    sr = int(getattr(model, "sample_rate", 24000) or 24000)
    if sr != SAMPLE_RATE and len(arr):
        n_out = int(round(len(arr) * SAMPLE_RATE / sr))
        arr = np.interp(np.linspace(0, len(arr) - 1, n_out), np.arange(len(arr)), arr).astype(np.float32)
    return arr


def available_engines() -> list[str]:
    """Kaunsi engines is machine par ready hain."""
    out = []
    try:
        sys.path.insert(0, str(ROOT / "dhvani"))
        __import__("dhvaani")
        out.append("dhvani")
    except Exception:
        pass
    try:
        __import__("kittenml")
        out.append("kitten")
    except Exception:
        pass
    return out


def synthesize(text: str, out_path, engine: str = "dhvani", device: str = "auto",
               pause_ms: int = 200, steps: int | None = None, speed: float | None = None) -> Path:
    """Tagged script -> ek final wav. Har tukde ke beech pause (default 200ms)."""
    import numpy as np
    import soundfile as sf

    cfg = load_config()
    if steps is None:
        steps = int(cfg.get("dhvani", {}).get("steps", 5))
    chunk_chars = int(cfg.get("chunk_chars", 140))
    tmp_wav = ROOT / "tts_tmp_scene.wav"
    chunks: list = []
    silence = np.zeros(int(SAMPLE_RATE * pause_ms / 1000), dtype=np.float32)

    kitten_model = None
    if engine == "kitten":
        kitten_model = _load_kitten()
        kitten_voice = cfg.get("kitten", {}).get("voice", "expr-voice-5-m")

    for _emotion, seg_text in parse_segments(text):
        for piece in _split_sentences(seg_text, chunk_chars):
            piece = clean_text_for_tts(piece)
            if not piece:
                continue
            if engine == "kitten":
                audio = _gen_kitten(kitten_model, piece, kitten_voice)
            else:
                audio = _gen_dhvani(piece, tmp_wav, steps=steps,
                                    speed=float(speed or 1.0))
            chunks.append(audio)
            chunks.append(silence)
    if chunks:
        chunks.pop()
    merged = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".mp3":
        from pydub import AudioSegment

        wav_path = out_path.with_suffix(".wav")
        sf.write(str(wav_path), merged, SAMPLE_RATE)
        AudioSegment.from_wav(str(wav_path)).export(str(out_path), format="mp3")
        wav_path.unlink(missing_ok=True)
    else:
        sf.write(str(out_path), merged, SAMPLE_RATE)
    return out_path


def synth_scene(text: str, out_wav, engine: str = "dhvani", speed: float | None = None) -> bool:
    """Ek scene ka audio banao. Fail ho to False (caller backup try karega)."""
    try:
        synthesize(text, out_wav, engine=engine, speed=speed)
        p = Path(out_wav)
        return p.exists() and p.stat().st_size > 1000
    except Exception as exc:  # noqa: BLE001
        print(f"[tts_engine] {engine} scene fail: {exc}")
        return False


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Dhvani (main) + Kitten (backup) Hindi TTS")
    ap.add_argument("--text", default="")
    ap.add_argument("--text-file", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--engine", default="dhvani", choices=["dhvani", "kitten"])
    ap.add_argument("--steps", type=int, default=None, help="Dhvani num_step (default: config, 5 tez, 6 behtar)")
    ap.add_argument("--pause-ms", type=int, default=200)
    a = ap.parse_args()
    text = Path(a.text_file).read_text(encoding="utf-8") if a.text_file else a.text
    synthesize(text, a.out, engine=a.engine, pause_ms=a.pause_ms, steps=a.steps)
    print("saved:", a.out)
