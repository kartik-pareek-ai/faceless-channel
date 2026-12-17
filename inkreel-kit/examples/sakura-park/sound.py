"""Soundtrack for the sakura reading scene: park ambience, cues timed to src/main.ts, the owner's music bed.

Usage: python sound.py <music.mp3 or empty string> <out.wav>
Writes a 24 s stereo 48 kHz WAV (unmastered) plus stems in the same folder.
Everything except the music is made in numpy, deterministic (fixed seeds).
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR, DUR = 48000, 24.0
N = int(SR * DUR)
rng = np.random.default_rng(7)


def t_(d):
    return np.arange(int(d * SR)) / SR


def band(x, lo, hi, order=2):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo > 0:
        g /= np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if hi > 0:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def smooth_noise(n, rate, seed):
    """Random curve with about `rate` changes per second, values ~0..1."""
    r = np.random.default_rng(seed)
    k = max(2, int(n / SR * rate) + 2)
    pts = r.random(k)
    x = np.linspace(0, k - 1, n)
    i = np.floor(x).astype(int)
    u = x - i
    u = u * u * (3 - 2 * u)
    return pts[i] * (1 - u) + pts[np.minimum(i + 1, k - 1)] * u


def env(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na) ** 2
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr) ** 2
    return e


def pan(x, p):
    """p -1 left … +1 right, equal power."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1)


def place(bus, x, at, p=0.0, gain=1.0):
    s = int(at * SR)
    if s >= N:
        return
    x = x[: N - s]
    bus[s : s + len(x)] += pan(x * gain, p)


def reverb(st, seconds=0.9, wet=0.25, seed=3):
    r = np.random.default_rng(seed)
    out = st.copy()
    tt = t_(seconds)
    for ch in range(2):
        ir = r.standard_normal(len(tt)) * np.exp(-tt * 6.5 / seconds)
        ir = band(ir, 200, 7000)
        ir /= np.sqrt((ir ** 2).sum())
        n = len(st) + len(ir)
        y = np.fft.irfft(np.fft.rfft(st[:, ch], n) * np.fft.rfft(ir, n), n)[: len(st)]
        out[:, ch] = st[:, ch] * (1 - wet) + y * wet * 1.6
    return out


def norm(x, peak=1.0):
    m = np.abs(x).max()
    return x * (peak / m) if m > 0 else x


# ------------------------------------------------------------------ ambience
def ambience():
    st = np.zeros((N, 2))
    # leaves in a light breeze: band noise, slow gusts, fast rustle grain; each channel its own
    gust = 0.45 + 0.55 * smooth_noise(N, 0.25, 11) ** 1.5
    for ch in range(2):
        nz = band(rng.standard_normal(N), 300, 3200)
        grain = 0.55 + 0.45 * smooth_noise(N, 14, 20 + ch)
        st[:, ch] += nz * gust * grain * 0.9
    # low air of the park
    low = band(np.cumsum(rng.standard_normal(N)) * 0.02, 30, 220)
    st += np.stack([low, low * 0.9], 1) * 2.2
    st *= env(N, 1.2, 0.6)[:, None]  # FFT filtering is circular: fade the edges so nothing clicks
    return norm(st, 0.5)


def chirp_note(f0, f1, d, harm=0.18, seed=0):
    tt = t_(d)
    f = f0 + (f1 - f0) * (tt / d)
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * tt / d) ** 1.6
    return (np.sin(ph) + harm * np.sin(2 * ph)) * e


def far_birds_bus():
    st = np.zeros((N, 2))
    r = np.random.default_rng(31)
    t = 0.3
    while t < DUR - 0.5:
        kind = r.integers(0, 3)
        base = r.uniform(3000, 4800)
        p = r.uniform(-0.8, 0.8)
        if kind == 0:
            for k in range(int(r.integers(2, 4))):
                place(st, chirp_note(base * 1.1, base * 0.8, 0.07), t + k * 0.13, p, r.uniform(0.5, 1))
        elif kind == 1:
            place(st, chirp_note(base * 0.7, base * 1.15, 0.22, 0.08), t, p, 0.7)
        else:
            for k in range(7):
                place(st, chirp_note(base, base * 0.92, 0.035), t + k * 0.045, p, 0.55)
        t += r.uniform(1.2, 3.4)
    for ch in range(2):
        st[:, ch] = band(st[:, ch], 0, 6500)
    return reverb(norm(st, 0.5), 1.2, 0.45, 5)


# ------------------------------------------------------------------ cues
def page_turn():
    d = 0.85
    tt = t_(d)
    nz = band(rng.standard_normal(len(tt)), 1200, 9000)
    shape = np.interp(tt, [0, 0.08, 0.35, 0.6, 0.78, d], [0, 0.35, 0.8, 0.5, 0.25, 0])
    crinkle = 0.5 + 0.5 * (smooth_noise(len(tt), 60, int(rng.integers(1e6))) > 0.6)
    x = nz * shape * crinkle
    # the page settles: a soft papery slap
    sl = t_(0.05)
    slap = band(rng.standard_normal(len(sl)), 300, 3500) * np.exp(-sl * 90)
    s0 = int(0.74 * SR)
    x[s0 : s0 + len(sl)] += slap * 2.2
    return norm(x, 1)


def soft_rustle(d=0.8):
    tt = t_(d)
    nz = band(rng.standard_normal(len(tt)), 400, 4000)
    return norm(nz * np.sin(np.pi * tt / d) ** 2 * (0.6 + 0.4 * smooth_noise(len(tt), 25, 9)), 1)


def tap():
    tt = t_(0.06)
    return norm(band(rng.standard_normal(len(tt)), 150, 1800) * np.exp(-tt * 110), 1)


def pant(d):
    tt = t_(d)
    nz = band(rng.standard_normal(len(tt)), 600, 2600)
    beat = np.abs(np.sin(np.pi * 3.1 * tt)) ** 3
    return norm(nz * beat * env(len(tt), 0.3, 0.4), 1)


def sparrow_chirp(seed):
    r = np.random.default_rng(seed)
    out = np.zeros(int(0.5 * SR))
    k = int(r.integers(2, 4))
    for i in range(k):
        f = r.uniform(4200, 5600)
        n = chirp_note(f * 1.15, f * 0.75, r.uniform(0.05, 0.08), 0.3)
        n += band(np.random.default_rng(seed + i).standard_normal(len(n)), 3000, 8000) * 0.12 * np.sin(np.pi * np.arange(len(n)) / len(n))
        s = int(i * 0.11 * SR)
        out[s : s + len(n)] += n
    return norm(out, 1)


def flutter(d):
    tt = t_(d)
    nz = band(rng.standard_normal(len(tt)), 250, 2500)
    am = np.abs(np.sin(np.pi * 19 * tt)) ** 4
    return norm(nz * am * env(len(tt), 0.08, 0.3), 1)


def caw(seed):
    r = np.random.default_rng(seed)
    d = 0.32
    tt = t_(d)
    f = 520 * (1 - 0.18 * tt / d) * (1 + 0.012 * np.sin(2 * np.pi * 28 * tt))
    ph = 2 * np.pi * np.cumsum(f) / SR
    saw = sum(np.sin(k * ph) / k for k in range(1, 14))
    x = band(saw, 700, 2600) + band(r.standard_normal(len(tt)), 900, 2400) * 0.35
    return norm(x * np.interp(tt, [0, 0.03, 0.22, d], [0, 1, 0.8, 0]), 1)


def furin(seed, scale=1.0):
    r = np.random.default_rng(seed)
    d = 3.2
    tt = t_(d)
    f0 = 2350 * r.uniform(0.99, 1.01)
    x = np.zeros(len(tt))
    for ratio, amp, dec in [(1, 1, 1.4), (2.32, 0.45, 2.4), (4.25, 0.25, 3.6), (6.63, 0.12, 5)]:
        x += amp * np.sin(2 * np.pi * f0 * ratio * tt + r.uniform(0, 6)) * np.exp(-tt * dec)
    x *= 1 + 0.15 * np.sin(2 * np.pi * 5.5 * tt)  # the bell sways
    strike = np.minimum(1, tt / 0.002)
    return norm(x * strike, scale)


def cues():
    fx = np.zeros((N, 2))
    # page turns (kid is left of centre)
    for at in [3.4, 7.6, 14.6, 20.9]:
        place(fx, page_turn(), at + 0.02, -0.35, 0.85)
    # turning the book to the dog and back
    place(fx, soft_rustle(0.9), 9.9, -0.25, 0.42)
    place(fx, soft_rustle(0.9), 13.0, -0.25, 0.36)
    # toe taps on the straw mat (the toe comes back down at the end of each pulse)
    for at in [1.6, 6.0, 12.2, 16.2, 23.0]:
        place(fx, tap(), at + 0.36, -0.2, 0.22)
    # the shiba pants happily while the book faces it
    place(fx, pant(2.6), 10.8, 0.05, 0.22)
    # sparrow: flies in, chirps, hops, flies off
    place(fx, flutter(1.1), 15.8, 0.75, 0.22)
    place(fx, flutter(0.6), 16.5, 0.1, 0.3)
    for at, s in [(17.15, 1), (18.2, 2), (19.05, 3), (19.75, 4)]:
        place(fx, sparrow_chirp(s), at, -0.05, 0.42)
    for at in [17.6, 18.5]:
        place(fx, tap(), at + 0.22, -0.05, 0.12)
    place(fx, flutter(1.4), 19.7, -0.4, 0.3)
    return fx


def distant():
    st = np.zeros((N, 2))
    # crows heading home: right to left with the drawn crows
    for at, p, s in [(18.7, 0.7, 1), (19.15, 0.65, 2), (20.3, 0.2, 3), (20.75, 0.1, 4), (21.9, -0.3, 5)]:
        place(st, caw(s), at, p, 0.5)
    for ch in range(2):
        st[:, ch] = band(st[:, ch], 0, 3200)
    st = reverb(st, 1.4, 0.6, 9)
    # fūrin: once far off at the start, again as the boy looks up
    bells = np.zeros((N, 2))
    place(bells, furin(1, 0.5), 0.5, 0.55, 1)
    place(bells, furin(2), 22.6, 0.5, 1)
    place(bells, furin(3, 0.6), 23.05, 0.5, 1)
    bells = reverb(bells, 1.6, 0.35, 12)
    return st, bells


def music(path):
    if not path:                 # no track given: ambience and cues only
        return np.zeros((N, 2))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(DUR), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    m = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    out = np.zeros((N, 2))
    out[: len(m)] = m[:N]
    e = env(N, 1.5, 3.0)
    return out * e[:, None]


def write(path, st):
    st = np.clip(st, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())


def rms_db(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-12)


if __name__ == "__main__":
    music_path, out = sys.argv[1], Path(sys.argv[2])
    amb = ambience()
    birds = far_birds_bus()
    fx = cues()
    crows, bells = distant()
    mus = music(music_path)
    # levels relative to each other (dB), chosen so the music is a bed and the cues sit on top
    stems = {
        "ambience": amb * 10 ** (-31.5 / 20) / np.sqrt((amb ** 2).mean()),
        "birds": birds * 0.10,
        "fx": fx,
        "crows": crows * 0.32,
        "bells": bells * 0.2,
        "music": mus * 10 ** (-3 / 20),
    }
    mix = sum(stems.values()) * env(N, 0.03, 0.08)[:, None]
    for k, v in stems.items():
        print(f"{k:9s} rms {rms_db(v):6.1f} dBFS  peak {20 * np.log10(np.abs(v).max() + 1e-12):6.1f}")
    print(f"mix       rms {rms_db(mix):6.1f} dBFS  peak {20 * np.log10(np.abs(mix).max()):6.1f}")
    for k, v in stems.items():
        write(out.with_name(f"stem_{k}.wav"), v)
    write(out, mix * min(1.0, 0.9 / np.abs(mix).max()))
