"""Sound for a story: an optional music bed, with quiet cues on the story's beats.
Everything is placed from timeline.json: dips (music pulled down for a breath),
the full silence before "52.", and sfx_cues. Cues are generated in numpy (fixed seeds).
Usage: python sound.py <music.mp3 or empty string> <out.wav>   (no music: cues only)
"""
import json
import subprocess
import sys
import wave

import numpy as np

SR = 48000
tl = json.load(open("timeline.json"))
DUR = tl["meta"]["dur"]
N = int(SR * DUR)
rng = np.random.default_rng(48)


def tt(d):
    return np.arange(int(d * SR)) / SR


def band(x, lo, hi, order=2):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo > 0:
        g /= np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    if hi > 0:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def norm(x):
    m = np.abs(x).max()
    return x / m if m > 0 else x


def env(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na) ** 2
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr) ** 2
    return e


def noise(d, lo, hi):
    return band(rng.standard_normal(int(d * SR)), lo, hi)


def creak(d=1.3, f0=180):
    t = tt(d)
    f = f0 * (1 + 0.25 * np.sin(2 * np.pi * 1.7 * t) + 0.08 * rng.standard_normal(len(t)).cumsum() / np.sqrt(len(t)))
    ph = 2 * np.pi * np.cumsum(f) / SR
    pulses = (np.sin(ph) > 0.97).astype(float)          # stick-slip: a train of tiny clicks
    x = band(pulses + 0.15 * noise(d, 200, 3000), 250, 2600)
    return norm(x * env(len(t), 0.1, 0.4))


def paper_tap():
    t = tt(0.12)
    return norm(noise(0.12, 300, 4000) * np.exp(-t * 60))


def rustle(d):
    t = tt(d)
    grain = 0.5 + 0.5 * (band(rng.standard_normal(len(t)), 0, 40) > 0)
    return norm(noise(d, 1200, 8000) * np.sin(np.pi * t / d) ** 1.5 * grain)


def page():
    x = rustle(0.7)
    s = int(0.6 * SR)
    x[s:s + int(0.06 * SR)] += paper_tap()[: int(0.06 * SR)] * 0.8
    return norm(x)


def scratch(d, lo=2500, hi=9000):
    t = tt(d)
    strokes = np.abs(np.sin(np.pi * t * 7)) ** 2
    return norm(noise(d, lo, hi) * strokes * env(len(t), 0.02, 0.1))


def tick():
    t = tt(0.04)
    return norm(band(rng.standard_normal(len(t)), 1500, 6000) * np.exp(-t * 300) + np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 200))


def chair():
    return norm(creak(0.6, 95) * 0.7 + band(paper_tap(), 80, 600)[: 1] .sum() * 0)


def door():
    x = creak(1.1, 140)
    latch = np.zeros(int(0.2 * SR))
    lt = tt(0.03)
    latch[: len(lt)] = band(rng.standard_normal(len(lt)), 800, 5000) * np.exp(-lt * 200)
    return norm(np.concatenate([latch, x]))


def tear():
    d = 0.9
    t = tt(d)
    crackle = (band(rng.standard_normal(len(t)), 0, 300) > 0.3).astype(float)
    return norm(noise(d, 800, 7000) * (0.4 + crackle) * np.interp(t, [0, 0.1, 0.7, d], [0, 1, 0.8, 0]))


def buzz():
    """a phone vibrating on a soft surface: two short low pulses (about 170 Hz, with a little body noise)"""
    out = np.zeros(int(0.5 * SR))
    for a in (0.0, 0.2):
        n = int(0.13 * SR)
        t = np.arange(n) / SR
        pulse = (np.sin(2 * np.pi * 170 * t) + 0.5 * np.sin(2 * np.pi * 340 * t) + 0.6 * band(rng.standard_normal(n), 120, 900)) * np.sin(np.pi * t / 0.13) ** 0.8
        out[int(a * SR):int(a * SR) + n] += pulse
    return norm(out)


def tap():
    """a soft key tap on glass: a short thud with a little click on top"""
    t = tt(0.05)
    thud = np.sin(2 * np.pi * 210 * t) * np.exp(-t * 90)
    click = band(rng.standard_normal(len(t)), 1800, 5200) * np.exp(-t * 260)
    return norm(0.8 * thud + 0.35 * click)


GEN = {"buzz": (buzz, 0.2), "tap": (tap, 0.1), "creak": (creak, 0.16), "paper_tap": (paper_tap, 0.2), "unfold": (lambda: rustle(1.0), 0.16),
       "pen": (lambda: scratch(0.8), 0.07), "page": (page, 0.16), "tick": (tick, 0.1), "chair": (chair, 0.15),
       "pencil": (lambda: scratch(0.5, 1800, 7000), 0.07), "door": (door, 0.16), "tear": (tear, 0.2)}

# ---------------------------------------------------------------- music bed
m = np.zeros((N, 2))
if sys.argv[1]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-t", str(DUR), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    src = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)[:N]
    m[: len(src)] = src
t = np.arange(N) / SR
g = np.ones(N)
if not tl["meta"].get("music_prefaded"):
    g = np.clip(t / 1.0, 0, 1) ** 2
    g *= np.clip((DUR - t) / 3.5, 0, 1) ** 1.5      # a gentle tail under "Day 1." (a prefaded excerpt carries its own fades)
for d in tl["dips"]:                                 # pulled down for a breath, not silent
    a, b, k = d["from"], d["to"], d["gain"]
    dip = 1 - (1 - k) * np.clip((t - a) / 0.25, 0, 1) * np.clip((b - t) / 0.4, 0, 1)
    g *= dip
sil = tl["silences"][0] if tl["silences"] else {"from": -1.0, "to": -1.0}
g *= np.where(t < sil["from"], np.clip((sil["from"] - t) / 0.35, 0, 1) ** 2, np.where(t < sil["to"], 0.0, np.clip((t - sil["to"]) / 0.03, 0, 1)))
m *= g[:, None]

# ---------------------------------------------------------------- narration (optional)
# Each story line can carry a recorded or generated voice file (text(..., voice="vo/t1.wav")).
# The voice sits on top; the music ducks about 10 dB under it with soft 0.15 s ramps.
vo = np.zeros((N, 2))
for v in tl.get("voice", []):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", v["file"], "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    a = int(v["at"] * SR)
    if a >= N:
        continue
    x = x[: N - a]
    vo[a:a + len(x)] += x * v.get("gain", 1.0)
if tl.get("voice"):
    act = (np.abs(vo).max(axis=1) > 1e-3).astype(float)
    k = int(0.15 * SR)
    act = np.convolve(act, np.ones(2 * k) / (2 * k), mode="same").clip(0, 1)     # soft ramps around speech
    m *= (1 - 0.68 * act)[:, None]                                               # about -10 dB under the voice

# ---------------------------------------------------------------- cues + a little hallway air at the open
fx = np.zeros((N, 2))
if not tl["meta"].get("music_prefaded"):
    air = noise(3.2, 80, 900) * env(int(3.2 * SR), 0.3, 1.2)
    fx[: len(air)] += np.stack([air, air * 0.9], 1) * 0.02
def load_file(path):
    """A recorded or library sound (any format ffmpeg reads), as mono at SR."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


for c in tl["sfx_cues"]:
    if "file" in c:                                   # a sound file, e.g. from an earshot kit
        x = load_file(c["file"]) * c.get("gain", 0.25)   # library files are loud; 0.25 sits with the generated cues
    else:                                             # a generated cue
        fn, gain = GEN[c["what"]]
        x = fn() * gain * c.get("gain", 1.0)
    s = int(c["at"] * SR)
    if s >= N:
        continue
    x = x[: N - s]
    if sil["from"] * SR <= s < sil["to"] * SR:
        continue                                      # nothing breaks the silence before "52."
    fx[s:s + len(x)] += np.stack([x, x], 1)
s0, s1 = int(sil["from"] * SR), int(sil["to"] * SR)
fx[s0:s1] = 0

mix = m * 0.9 + fx + vo
with wave.open(sys.argv[2], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
seg = mix[max(0, s0 + 480):max(0, s1 - 480)]
print("silence peak", float(np.abs(seg).max()) if len(seg) else "n/a", "cues", len(tl["sfx_cues"]), "voice lines", len(tl.get("voice", [])))
