"""Free narration for a whole video: Kokoro (local, open model) reads every scene, then faster-whisper
finds the time of every word so the animation can land on it.

  python studio/bin/voice.py videos/<slug>            voice every scene that is new or changed
  python studio/bin/voice.py videos/<slug> --only 12  redo one scene
  python studio/bin/voice.py videos/<slug> --part 1/4  a quarter of the scenes (run 1/4 .. 4/4 at once on a big CPU)
  python studio/bin/voice.py videos/<slug> --retime   re-time scenes whose word list looks wrong (no re-voicing)
  python studio/bin/voice.py --audition "A sentence" bm_george am_michael bf_emma   compare voices

Writes videos/<slug>/voice/NNN.wav (24 kHz mono), NNN.json (words) and NNN.txt (the text it read).
A scene is voiced again only when its text, voice or speed changed, so re-running costs nothing.
"""
import sys, os, json, re, time, hashlib, shutil
import numpy as np, soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, '..', 'models')

def load_kokoro():
    from kokoro_onnx import Kokoro
    m, v = os.path.join(MODELS, 'kokoro-v1.0.onnx'), os.path.join(MODELS, 'voices-v1.0.bin')
    if not (os.path.exists(m) and os.path.exists(v)):
        sys.exit('The Kokoro model is missing. Run:  node studio/bin/check.mjs --fetch   (downloads about 350 MB once)')
    return Kokoro(m, v)

def chunks(text, limit=320):
    """Kokoro reads best in pieces of a few sentences."""
    parts, cur = [], ''
    for s in re.split(r'(?<=[.!?;:])\s+', text.strip()):
        if cur and len(cur) + len(s) > limit:
            parts.append(cur); cur = s
        else:
            cur = (cur + ' ' + s).strip()
    if cur: parts.append(cur)
    return parts

def speak(k, text, voice, speed):
    out, sr = [], 24000
    for i, piece in enumerate(chunks(text)):
        audio, sr = k.create(piece, voice=voice, speed=speed, lang='en-gb' if voice.startswith('b') else 'en-us')
        audio = trim(audio, sr)
        if i: out.append(np.zeros(int(sr * 0.28), dtype=np.float32))
        out.append(audio.astype(np.float32))
    a = np.concatenate(out) if out else np.zeros(sr, dtype=np.float32)
    return a, sr

def trim(a, sr, thr=0.012):
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx): return a
    s, e = max(0, idx[0] - int(sr * 0.03)), min(len(a), idx[-1] + int(sr * 0.08))
    return a[s:e]

def timings(wm, x16, say, dur):
    """word start/end times from faster-whisper, cleaned: in order, inside the audio, never more words than the script has"""
    segs, _ = wm.transcribe(x16, language='en', word_timestamps=True, vad_filter=False, beam_size=1, condition_on_previous_text=False)
    out, last = [], -1.0
    for sg in segs:
        for w in (sg.words or []):
            if w.start < last - 0.05 or w.start > dur + 0.1: continue
            out.append({'w': w.word.strip(), 's': round(w.start, 3), 'e': round(min(w.end, dur), 3)}); last = w.start
    return out[:max(1, len(say.split()) + 2)]

def scenes_of(script):
    n = 0
    for ci, ch in enumerate(script['chapters']):
        for sc in ch['scenes']:
            n += 1
            yield f'{n:03d}', ci, sc

def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__); return
    if args[0] == '--audition':
        text, voices = args[1], args[2:] or ['bm_george', 'am_michael', 'bf_emma', 'af_heart']
        k = load_kokoro(); os.makedirs('auditions', exist_ok=True)
        for v in voices:
            a, sr = speak(k, text, v, 0.95); sf.write(f'auditions/{v}.wav', a, sr); print('auditions/' + v + '.wav')
        return
    vdir = args[0]; only = args[args.index('--only') + 1] if '--only' in args else None
    part = [int(x) for x in args[args.index('--part') + 1].split('/')] if '--part' in args else None   # --part 2/4: every 4th scene, starting at the 2nd
    script = json.load(open(os.path.join(vdir, 'script.json'), encoding='utf-8'))
    voice, speed = script.get('voice', 'bm_george'), float(script.get('speed', 0.95))
    out = os.path.join(vdir, 'voice'); os.makedirs(out, exist_ok=True)
    cache = os.path.join(out, 'cache'); os.makedirs(cache, exist_ok=True)
    todo = []
    for sid, ci, sc in scenes_of(script):
        if only and int(sid) != int(only): continue
        if part and (int(sid) - 1) % part[1] != part[0] - 1: continue
        say = sc['say'].strip()
        if not say: continue
        v = sc.get('voice', voice); sp = float(sc.get('speed', speed))
        stamp = f'{v}|{sp}|{say}'; h = hashlib.md5(stamp.encode('utf-8')).hexdigest()[:16]
        if os.path.exists(os.path.join(cache, h + '.json')) and not only:
            for ext in ('.wav', '.json'): shutil.copyfile(os.path.join(cache, h + ext), os.path.join(out, sid + ext))
            open(os.path.join(out, sid + '.txt'), 'w', encoding='utf-8').write(stamp)
            continue
        todo.append((sid, say, v, sp, stamp, h))
    if '--retime' in args:
        from faster_whisper import WhisperModel
        wm = WhisperModel(script.get('whisper', 'base.en'), device='cpu', compute_type='int8', cpu_threads=8); fixed = 0
        for sid, ci, sc in scenes_of(script):
            say = sc['say'].strip(); jf = os.path.join(out, sid + '.json')
            if not say or not os.path.exists(jf): continue
            d = json.load(open(jf, encoding='utf-8')); n = len(say.split())
            if '--all' not in args and abs(len(d['words']) - n) <= max(2, n // 6): continue
            a, sr = sf.read(os.path.join(out, sid + '.wav'), dtype='float32')
            x = np.interp(np.arange(0, len(a) * 16000 / sr) * sr / 16000, np.arange(len(a)), a).astype(np.float32)
            d['words'] = timings(wm, x, say, d['dur']); json.dump(d, open(jf, 'w', encoding='utf-8')); fixed += 1
            h = hashlib.md5(open(os.path.join(out, sid + '.txt'), encoding='utf-8').read().encode('utf-8')).hexdigest()[:16]
            shutil.copyfile(jf, os.path.join(cache, h + '.json'))
            print(f'  retimed {sid}: {n} words in script, {len(d["words"])} heard')
        print(f'voice: retimed {fixed} scene(s)'); return
    if not todo:
        print('voice: nothing to do, every scene is already voiced'); return
    print(f'voice: {len(todo)} scene(s) to read')
    k = load_kokoro()
    from faster_whisper import WhisperModel
    wm = WhisperModel(script.get('whisper', 'base.en'), device='cpu', compute_type='int8', cpu_threads=8)
    t0 = time.time(); total = 0.0
    for n, (sid, say, v, sp, stamp, h) in enumerate(todo):
        a, sr = speak(k, say, v, sp)
        sf.write(os.path.join(out, sid + '.wav'), a, sr)
        dur = len(a) / sr; total += dur
        # word times: whisper listens to what Kokoro said (16 kHz mono float)
        x = np.interp(np.arange(0, len(a) * 16000 / sr) * sr / 16000, np.arange(len(a)), a).astype(np.float32)
        words = timings(wm, x, say, dur)
        json.dump({'dur': round(dur, 3), 'words': words}, open(os.path.join(out, sid + '.json'), 'w', encoding='utf-8'))
        open(os.path.join(out, sid + '.txt'), 'w', encoding='utf-8').write(stamp)
        for ext in ('.wav', '.json'): shutil.copyfile(os.path.join(out, sid + ext), os.path.join(cache, h + ext))
        print(f'  {sid}  {dur:5.1f}s  {len(words)} words   ({n + 1}/{len(todo)}, {time.time() - t0:.0f}s)')
    print(f'voice: done, {total / 60:.1f} min of narration in {time.time() - t0:.0f}s')

if __name__ == '__main__':
    main()
