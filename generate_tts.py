"""Dhvani 0.5 clone TTS — GitHub Actions (CPU) ke liye optimized runner.

Yahi file local aur GitHub dono par chalti hai. GitHub par chhota Bunty
reference clip (assets/bunty_ref.wav, ~3.25s) use hota hai, isliye har
flow-matching step chhota rehta hai aur time kam lagta hai.

Input : ek text file. Ek line = ek scene/section. Khaali lines chhod di jati hain.
Output: ek merged WAV (24kHz mono) + har batch ka alag WAV (debug/artifacts ke liye).

Batches: chhoti lines ko ~140 characters tak jod kar ek hi call me bheja jata hai.
Isse reference-encoding overhead kam hota hai. Batch ke beech me 200ms pause.

Note: DhVaani.synthesize() metrics return nahi karta, isliye yahan wall-clock
se RTF naapa jata hai. PyTorch CPU par 2 threads set hote hain (GitHub runner
2 vCPU deta hai). num_step default 5 hai; --steps flag se 5 vs 6 test karo.
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

import soundfile as sf

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "dhvani"))

SR = 24000
PAUSE_MS = 200          # batch ke beech pause
BATCH_CHARS = 140       # ek call me zyada se zyada characters


def split_batches(lines, max_chars=BATCH_CHARS):
    """Chhoti lines ko jod kar batches banao. Koi line kabhi split nahi hogi,
    chaahe wo 140 chars se lambi ho — wo apne aap ek batch banegi."""
    batches, cur = [], ""
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if cur and len(cur) + 1 + len(ln) > max_chars:
            batches.append(cur)
            cur = ln
        else:
            cur = f"{cur} {ln}" if cur else ln
    if cur:
        batches.append(cur)
    return batches


def main():
    ap = argparse.ArgumentParser(description="Dhvani Hindi TTS (CPU, GitHub-optimized)")
    ap.add_argument("--input", required=True, help="input text file, 1 line = 1 scene")
    ap.add_argument("--out", default="output.wav", help="final merged wav")
    ap.add_argument("--workdir", default="tts_parts", help="per-batch wav folder")
    ap.add_argument("--steps", type=int, default=5, help="flow steps: 5 tez, 6 thoda behtar quality (default 5)")
    ap.add_argument("--batch-chars", type=int, default=BATCH_CHARS)
    ap.add_argument("--ref-wav", default=str(ROOT / "assets" / "bunty_ref.wav"))
    ap.add_argument("--ref-txt", default=str(ROOT / "assets" / "bunty_ref.txt"))
    ap.add_argument("--model-dir", default=None, help="Dhvani model folder; default cache/dhvani_repo")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=666)
    args = ap.parse_args()

    t_setup_start = time.time()

    # --- CPU threads: GitHub runner par sirf 2 vCPU milte hain ---
    import torch
    torch.set_num_threads(max(1, min(2, os.cpu_count() or 2)))
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass  # interop threads ek baar set hone ke baad dobara set nahi hote
    # Linux x64 par oneDNN/MKLDNN on by default rehta hai; explicit enable rakho.
    try:
        torch.backends.mkldnn.enabled = True
    except Exception:
        pass

    # --- reference clip + transcript ---
    ref_text = Path(args.ref_txt).read_text(encoding="utf-8").strip()
    ref_info = sf.info(args.ref_wav)
    print(f"ref: {args.ref_wav} | {ref_info.duration:.2f}s @ {ref_info.samplerate}Hz | text chars={len(ref_text)}")
    if ref_info.duration > 6:
        print("WARNING: ref clip 6s se lamba hai — speed kam hogi, 3-3.5s rakho.")

    # --- model folder: pehle local cache, phir HF mirror download ---
    model_dir = Path(args.model_dir) if args.model_dir else ROOT / "cache" / "dhvani_repo"
    if not (model_dir / "model.safetensors").exists():
        print(f"model nahi mila [{model_dir}] — HF mirror se download kar raha hoon...")
        from huggingface_hub import snapshot_download
        snapshot_download(
            repo_id="skandyruban/dhvaani-0.5",
            local_dir=str(model_dir),
            ignore_patterns=["*.md", "samples/*", ".cache/*"],
        )
        print("download done.")

    # Cache ki hui model files ko dhvani/ code ke saath jodo: dhvaani.py
    # model_dir me dhvani.py dhoondhta hai; hum model_dir hi de denge,
    # lekin _backend dhvani/ folder me hai. Dono milana zaroori hai.
    dhvaani_code_dir = ROOT / "dhvani"
    if not (model_dir / "_backend").exists():
        import shutil
        backend_src = dhvaani_code_dir / "_backend"
        if backend_src.exists():
            shutil.copytree(backend_src, model_dir / "_backend", dirs_exist_ok=True)
    if not (model_dir / "dhvaani.py").exists():
        import shutil
        shutil.copy(dhvaani_code_dir / "dhvaani.py", model_dir / "dhvaani.py")

    t_load0 = time.time()
    from dhvaani import DhVaani
    tts = DhVaani(model_dir=str(model_dir))
    t_load = time.time() - t_load0
    print(f"model load: {t_load:.1f}s | device={tts.device} | threads={torch.get_num_threads()}")

    # --- input lines -> batches ---
    lines = Path(args.input).read_text(encoding="utf-8").splitlines()
    lines = [l for l in lines if l.strip()]
    batches = split_batches(lines, args.batch_chars)
    print(f"input lines={len(lines)} batches={len(batches)} (max {args.batch_chars} chars/call) steps={args.steps}")

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    pause = [0.0] * int(SR * PAUSE_MS / 1000)
    parts = []
    t_gen_start = time.time()
    total_audio = 0.0
    batch_times = []

    for i, batch in enumerate(batches):
        part_path = workdir / f"part_{i:03d}.wav"
        t0 = time.time()
        with torch.inference_mode():
            tts.synthesize(batch, args.ref_wav, ref_text, str(part_path),
                           num_step=args.steps, speed=args.speed, seed=args.seed + i)
        dt = time.time() - t0
        x, sr = sf.read(str(part_path))
        assert sr == SR, f"part sr {sr} != {SR}"
        dur = len(x) / sr
        batch_times.append((dt, dur))
        total_audio += dur
        print(f"  batch {i+1}/{len(batches)} chars={len(batch)} audio={dur:.1f}s gen={dt:.1f}s rtf={dt/max(dur,0.01):.2f}x")
        parts.append(x)

    t_gen = time.time() - t_gen_start
    audio_total = total_audio + PAUSE_MS/1000 * max(0, len(parts)-1)

    # --- merge: batches ke beech 200ms pause ---
    import numpy as np
    merged = []
    for i, p in enumerate(parts):
        if i > 0:
            merged.append(np.array(pause, dtype=p.dtype))
        merged.append(p)
    final = np.concatenate(merged) if merged else np.zeros(0)
    if len(final):
        sf.write(args.out, final, SR, subtype="PCM_16")
    else:
        sf.write(args.out, np.zeros(SR, dtype="int16"), SR, subtype="PCM_16")

    # --- summary ---
    total_wall = time.time() - t_setup_start
    rtf = t_gen / max(audio_total, 0.01)
    print()
    print("=" * 60)
    print(" SUMMARY")
    print("=" * 60)
    print(f" Input lines            : {len(lines)}")
    print(f" Batches                : {len(batches)} (max {args.batch_chars} chars/call)")
    print(f" Steps (num_step)       : {args.steps}")
    print(f" Model load time        : {t_load:.1f}s")
    print(f" Generation time        : {t_gen:.1f}s")
    print(f" Total wall time        : {total_wall:.1f}s")
    print(f" Audio duration         : {audio_total:.1f}s ({audio_total/60:.2f} min)")
    print(f" Effective RTF          : {rtf:.2f}x  (gen time / audio time)")
    print(f" GitHub Runner Minutes  : ~{total_wall/60:.2f} min (is job ka wall time)")
    if batch_times:
        print(f" Per-batch RTF min/med/max: {min(a/b for a,b in batch_times):.2f} / {statistics.median([a/b for a,b in batch_times]):.2f} / {max(a/b for a,b in batch_times):.2f}")
    print(f" Output                 : {args.out}")
    print("=" * 60)

    summary = {
        "lines": len(lines), "batches": len(batches), "steps": args.steps,
        "load_s": round(t_load, 1), "generation_s": round(t_gen, 1),
        "wall_s": round(total_wall, 1), "audio_s": round(audio_total, 1),
        "rtf": round(rtf, 2),
    }
    Path("tts_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
