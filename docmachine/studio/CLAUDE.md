# Documentary Machine studio: instructions for Claude Code

This folder turns a topic into a finished YouTube documentary, 5 to 60+ minutes long, with every frame drawn in code.
You (Claude Code) do the writing and the directing. The tools here do the voice, the drawing, the render and the mix.
No API keys are needed: the narration is Kokoro (a free local model) and you write every script yourself.

## Folder layout

```
my-channel/                  <- the project folder (open Claude Code here)
  studio/                    <- this folder: the engine. Do not edit core/ or bin/ unless asked.
    CLAUDE.md                <- you are reading it
    core/                    <- kit.js (drawing helpers), page.mjs, serve.mjs, fonts/
    player/                  <- the page that draws any moment of a film
    styles/<style>/          <- style engines: style.js + TEMPLATES.md (read this before writing scenes)
    bin/                     <- the commands below
    music/                   <- original music beds (cosmos, mystery, warm, epic, calm)
    models/                  <- the Kokoro voice model (downloaded by check.mjs --fetch)
  videos/<slug>/             <- one folder per film
    brief.md                 <- topic, length, audience, angle (you write it with the user)
    sources.md               <- every fact with its source (you keep it while researching)
    script.json              <- narration + one visual per scene (the only file the tools read)
    voice/  renders/  sheet.jpg  <slug>.mp4  captions.srt  youtube.json  thumb-1..3.jpg   <- made by the tools
```

## Commands (run from the project folder)

| Step | Command | What it does |
|---|---|---|
| check | `node studio/bin/check.mjs --fetch` | verifies Node, FFmpeg, Chrome, Python packages; downloads the voice model once |
| voice | `python studio/bin/voice.py videos/<slug>` | Kokoro reads every new or changed scene; faster-whisper times every word |
| audition | `python studio/bin/voice.py --audition "A test sentence." bm_george am_michael bf_emma` | compare voices |
| timeline | `node studio/bin/plan.mjs videos/<slug>` | scene starts and lengths from the voice; prints the total length |
| stills | `node studio/bin/stills.mjs videos/<slug> [--scenes 4,9] [--at 0.8]` | one frame per scene in sheet.jpg. ALWAYS look at it before rendering |
| render | `node studio/bin/render.mjs videos/<slug> [--workers 6] [--preview]` | renders in one-minute chunks; re-running only redraws changed chunks |
| assemble | `node studio/bin/assemble.mjs videos/<slug>` | voice + music (ducked) at -14 LUFS, captions.srt, youtube.json with chapters |
| thumbnails | `node studio/bin/thumb.mjs videos/<slug> --scene 12 --text "TWO TO FOUR WORDS"` | three 1280x720 thumbnails |
| everything | `node studio/bin/make.mjs videos/<slug>` | voice, timeline, stills, render, assemble in one go |
| speed test | `node studio/bin/bench.mjs videos/<slug>` | milliseconds per frame for every scene |

On Windows set `PYTHONUTF8=1` if Python prints encoding errors. Use `python3` on a Mac.

## The workflow (follow it in order, and stop where it says stop)

1. **Brief.** Agree with the user: topic, target length, audience, angle, style, voice. Write `videos/<slug>/brief.md`.
2. **Research.** Collect facts with sources in `sources.md` (one line per fact: claim, source, URL if you have web access). If you cannot verify a fact, leave it out or say it is uncertain in the narration ("about", "some estimates say").
3. **Outline.** Chapters with a one-line purpose each and target minutes. Show the user. **Stop and wait for approval.**
4. **Script.** Write `script.json` chapter by chapter (format below). Read every line as if spoken aloud. **Stop and let the user read it.** Changing words is free now; after voicing it costs time.
5. **Voice**, then **timeline**. Report the real length. If it is off target by more than 10%, add or cut scenes, not words inside scenes.
6. **Stills.** Run stills and open `sheet.jpg`. Fix every scene that looks empty, cramped, wrong or repetitive. Re-run stills for just those scenes (`--scenes`).
7. **Render**, then **assemble**. For films over 20 minutes, render in the background and tell the user the estimated time from the first progress lines.
8. **Publish pack.** Make thumbnails, review `youtube.json` (title under 70 characters, chapters start at 00:00).

## script.json format

```json
{
  "title": "How Big Is the Universe, Really?",
  "style": "cosmos",
  "voice": "bm_george",
  "speed": 0.94,
  "music": "cosmos",
  "musicVolume": 0.14,
  "lead": 0.35, "pause": 0.55, "chapterGap": 1.2,
  "youtube": { "title": "...", "hook": "first lines of the description", "tags": ["..."] },
  "chapters": [
    { "title": "Home", "scenes": [
      { "say": "Light travels at almost three hundred thousand kilometres every second.",
        "show": { "t": "stat", "value": 299792, "suffix": " km/s", "label": "The speed of light", "at": "three" } },
      { "say": "", "hold": 10, "show": { "t": "nebula", "seed": 4 } }
    ] }
  ]
}
```

- `say` is exactly what the narrator reads. Write numbers the way they are spoken ("nineteen sixty nine", "three point eight"). No brackets, stage directions, emoji or abbreviations the voice would misread.
- `show.t` is a template from `studio/styles/<style>/TEMPLATES.md`; the other keys are that template's props. Unknown templates fall back to calm text, so a typo never breaks a render, but check the sheet.
- `at` (and `at` inside list items) must be a word that appears in that scene's `say`. The visual lands the moment that word is spoken. Without `at`, items are spread evenly across the narration.
- `hold` adds seconds of picture after the voice; a scene with an empty `say` and a `hold` is a music-only breather (good in long calm films).
- `lead` (seconds before the voice starts), `pause` (after each scene), `chapterGap` (after each chapter) set the pacing of the whole film.
- Optional per scene: `voice`, `speed` (a different reader for a quote), `min` (minimum seconds).

## Length planning

- Kokoro reads about 160-170 words a minute at speed 0.95 and about 150 at 0.85.
- Plus pauses: roughly 1 second per scene at the default pacing, 2 seconds per scene in calm films.
- A scene is one idea: 15 to 40 words, 6 to 15 seconds. That is about 4 to 6 scenes a minute.
- 5 minutes ≈ 650-750 words, 30 scenes. 15 minutes ≈ 2,000-2,200 words, 80 scenes. 60 minutes ≈ 6,000-8,500 words, 220-320 scenes (calm pacing needs fewer words).
- For anything over 20 minutes, write the outline first, then each chapter as its own step, and keep a running list of facts already used so chapters never repeat.

## Writing rules (these make the film worth watching, and safe to monetise)

- Open with the most interesting thing, not an introduction. The first scene must make a promise the film keeps.
- Every chapter asks a question early and answers it before the chapter ends. Save the best reveal for late.
- Change the visual every scene. Never use the same template three times in a row; alternate "big picture" templates (map, planet, galaxy, board) with "detail" templates (stat, quote, points, timeline).
- Never invent quotes, statistics, documents or people. Never present a reconstruction as a real photograph or record. Real people are only named in factual context.
- Avoid medical, legal and financial advice. Use "about" for numbers that vary by source.
- Each film must be genuinely different: its own research, its own angle, a script the user has edited. Mass-produced, repetitive videos break YouTube's monetisation rules.

## Fixing scenes

- Empty-looking still: the `at` word comes late; move `at` earlier, or check the still at a later point with `--at 0.9`.
- Text overflowing: shorten labels (titles under 6 words, labels under 8).
- A template keeps repeating: pick another from TEMPLATES.md, or ask for a custom scene (below).
- Slow render: run `bench.mjs`; anything over 60 ms a frame should be simplified (fewer particles, cache with `s.layer`).

## Writing a new template or a whole new style

A style is one file, `studio/styles/<name>/style.js`, that exports:

```js
export const fonts = ['600 80px DocSerif'];          // fonts to load before drawing
export const crossfade = 0.6;                         // seconds of dissolve between scenes
export const templates = {                            // the scene types
  /** One line about it. p: { title, at } */
  myscene(c, s, t, p) { /* draw with the canvas 2D context c */ },
  fallback(c, s, t, p) { /* must never fail */ },
};
export function post(c, t, W, H) {}                   // optional: grain, vignette over every frame
export async function load() {}                       // optional: load data files before the first frame
```

- `c` is a 2D canvas context, cleared for you. `t` is seconds since the scene started. `p` is the scene's `show` object.
- `s` is the scene kit: `s.W`, `s.H`, `s.u` (1 unit = 1 px on a 1080-tall frame: write every size as `n * s.u`),
  `s.dur`, `s.voice`, `s.say`, `s.words`, `s.at(word)`, `s.beat(i, n)`, `s.life(t, at)`, `s.layer(key, w, h, draw)` (cached offscreen canvas), `s.rng(k)`.
- Helpers in `studio/core/kit.js`: `ease`, `seg`, `lerp`, `clamp`, `mix`, `alpha`, `wrap`, `fit`, `spaced`, `typed`, `rrect`, `circle`, `radial`, `linear`, `partialPath`, `smoothPts`, `fbm`, `fbm3`, `noise2`, `rng`, `fmtNum`.
- **The one rule: every pixel must depend only on `t` and `p`.** No `Math.random()`, `Date`, timers, `requestAnimationFrame`, network requests or state carried between frames. The renderer draws frames out of order on several workers at once. Use `s.rng(k)` or `rng(seed)` inside `s.layer()` builds for randomness.
- Fonts available: DocSerif (Cormorant Garamond), Inter, Jost, Archivo (Archivo Black), Anton, Mono (JetBrains Mono), Caveat, Hand, Slab, Bagel, Oleo, Pixel, PixelB.
- After writing a template, add a test scene to a scratch video and run stills before using it in a film.
