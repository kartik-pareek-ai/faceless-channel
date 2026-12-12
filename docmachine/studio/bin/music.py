"""Original background music, synthesised from scratch, so there is nothing to license and no copyright claim.
  python studio/bin/music.py            writes studio/music/{cosmos,mystery,warm,epic,calm}.wav (4 minutes each, loop cleanly)
  python studio/bin/music.py cosmos 300 writes one mood at a chosen length in seconds
"""
import sys, os
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, fftconvolve

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'music')
rng = np.random.default_rng(7)

def hz(n): return 440.0 * 2 ** ((n - 69) / 12)
def env(n, a, r):
    e = np.ones(n); A, R = int(a * SR), int(r * SR)
    if A: e[:A] = np.linspace(0, 1, A) ** 2
    if R: e[-R:] *= np.linspace(1, 0, R) ** 2
    return e
def lp(x, f, order=2): return sosfilt(butter(order, f, 'low', fs=SR, output='sos'), x)
def hp(x, f, order=2): return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)

def pad(note, dur, bright=900, detune=0.12, voices=5):
    n = int(dur * SR); t = np.arange(n) / SR; x = np.zeros(n)
    for v in range(voices):
        f = hz(note + (v - voices // 2) * detune / voices * 2) * (1 + rng.uniform(-.0015, .0015))
        ph = rng.uniform(0, 1)
        saw = 2 * ((t * f + ph) % 1) - 1
        x += saw
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * t / rng.uniform(6, 11) + rng.uniform(0, 6))
    x = lp(x / voices, bright * (0.6 + 0.6 * lfo.mean()))
    return x * env(n, dur * 0.35, dur * 0.4) * (0.75 + 0.25 * lfo)

def bell(note, dur, decay=2.5):
    n = int(dur * SR); t = np.arange(n) / SR; f = hz(note)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 3) + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 6)
    return x * np.exp(-t / decay) * env(n, 0.004, 0.2)

def pluck(note, dur, decay=1.2):
    n = int(dur * SR); t = np.arange(n) / SR; f = hz(note)
    x = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.5 + k * 1.2)) / k for k in range(1, 7))
    return x * np.exp(-t / decay) * env(n, 0.003, 0.15)

def drone(note, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    x = np.sin(2 * np.pi * hz(note) * t) + 0.5 * np.sin(2 * np.pi * hz(note + 12) * t + 0.3 * np.sin(2 * np.pi * 0.07 * t))
    return lp(x, 400) * env(n, 4, 4)

def reverb(x, secs=4.5, wet=0.45):
    n = int(secs * SR); t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t / (secs / 6.9))[:, None]
    ir[:, 0] = lp(ir[:, 0], 5000); ir[:, 1] = lp(ir[:, 1], 5000)
    y = np.stack([fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in range(2)], 1)
    y /= np.abs(y).max() + 1e-9
    return x * (1 - wet) + y * wet * np.abs(x).max()

def place(buf, sig, at, pan=0.0, gain=1.0):
    i = int(at * SR) % len(buf); sig = sig * gain
    L, R = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    end = min(len(buf), i + len(sig)); k = end - i
    buf[i:end, 0] += sig[:k] * L; buf[i:end, 1] += sig[:k] * R
    if k < len(sig):   # wrap around so the loop is seamless
        rest = sig[k:]; buf[:len(rest), 0] += rest * L; buf[:len(rest), 1] += rest * R

MOODS = {
    # chord progressions as MIDI notes; tempo in seconds per chord
    'cosmos':  dict(chords=[[50, 57, 64, 69, 76], [46, 53, 62, 65, 72], [43, 50, 59, 66, 74], [45, 52, 61, 64, 71]], per=16, bright=700, bells=True, scale=[74, 76, 78, 81, 83, 86, 88]),
    'mystery': dict(chords=[[45, 52, 57, 60, 64], [41, 48, 53, 57, 60], [43, 50, 55, 58, 62], [40, 47, 52, 56, 59]], per=14, bright=520, pulse=True, scale=[69, 72, 74, 76, 79]),
    'warm':    dict(chords=[[48, 55, 64, 67, 72], [45, 52, 60, 64, 69], [41, 48, 57, 60, 65], [43, 50, 59, 62, 67]], per=8, bright=1100, plucks=True, scale=[72, 74, 76, 79, 81, 84]),
    'epic':    dict(chords=[[38, 45, 50, 57, 62], [34, 41, 46, 53, 58], [36, 43, 48, 55, 60], [33, 40, 45, 52, 57]], per=10, bright=850, drone=26, scale=[62, 65, 67, 69, 72]),
    'calm':    dict(chords=[[52, 59, 64, 68, 71], [49, 56, 61, 64, 68], [45, 52, 57, 61, 64], [47, 54, 59, 63, 66]], per=18, bright=600, bells=True, scale=[76, 78, 80, 83, 85]),
}

def make(name, secs=240):
    m = MOODS[name]; n = int(secs * SR); buf = np.zeros((n, 2))
    per = m['per']; steps = int(secs // per)
    for k in range(steps):
        ch = m['chords'][k % len(m['chords'])]
        for j, note in enumerate(ch):
            place(buf, pad(note, per * 1.6, m['bright']), k * per - per * 0.3, pan=(j - 2) * 0.25, gain=0.16 if j else 0.22)
        if m.get('drone'): place(buf, drone(m['drone'], per * 1.5), k * per, gain=0.25)
    sc = m['scale']
    if m.get('bells'):
        for i in range(int(secs / 5)):
            place(buf, bell(sc[rng.integers(len(sc))], 6), i * 5 + rng.uniform(0, 3), pan=rng.uniform(-.7, .7), gain=0.05)
    if m.get('plucks'):
        for i in range(int(secs / 1.0)):
            if rng.random() < .55: place(buf, pluck(sc[rng.integers(len(sc))] - 12, 2.5), i * 1.0, pan=rng.uniform(-.5, .5), gain=0.07)
    if m.get('pulse'):
        for i in range(int(secs / 2)):
            place(buf, lp(pluck(33, 1.5, .5), 300), i * 2, gain=0.22)
            if rng.random() < .25: place(buf, bell(sc[rng.integers(len(sc))], 5, 1.5), i * 2 + 1, pan=rng.uniform(-.8, .8), gain=0.035)
    buf = np.stack([hp(buf[:, 0], 40), hp(buf[:, 1], 40)], 1)
    buf = reverb(buf, 5.0, 0.5)
    buf = buf / (np.abs(buf).max() + 1e-9) * 0.7
    os.makedirs(OUT, exist_ok=True)
    sf.write(os.path.join(OUT, name + '.wav'), buf.astype(np.float32), SR)
    print('music:', name, f'{secs}s')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a: make(a[0], int(a[1]) if len(a) > 1 else 240)
    else:
        for k in MOODS: make(k)
