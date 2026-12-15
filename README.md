# SabScene Daily — free paper-collage Shorts for YouTube + Instagram

Ek topic do, ek short video ban ke YouTube **aur** Instagram Reel dono par upload ho jayi.
Sab kuch free chalta hai: koi paid server nahi, koi paid API nahi.

> **Roz ka kaam cloud par chalta hai (100% free GitHub Actions).**
> Roz 7:00 IST par 1 video banti hai, dono platform par jati hai, phir uska folder khud delete hota hai.
> Deploy aur dekh-rekh: `cloud/README.md`.

## About the channel

- **Naam:** SabScene Daily
- **Handle:** `@sabscene.daily` (Instagram live, YouTube par bhi yahi handle rakhna hai)
- **Kya milta hai:** har din ek chhoti sachi kahani — history, geography, trade, science.
  Har story paper-collage look me banti hai, pencil se banay hue chitra ke saath.
- **Format:** 1080x1920 vertical, 30-55 second, English narration (`bm_lewis`), on-screen captions.

## How one video is made

```
topic (research / topics.txt)
  -> autopost/shorts/director.py (script 6-9 scenes + visual plan)
  -> autopost/voice.py (edge-tts)     -> voice/NNN.wav + word timings
  -> autopost/paper.py (Pillow frames + ffmpeg) -> MP4 1080x1920
  -> YouTube Shorts upload -> Instagram Reel upload
```

Before either script, the research engine (`autopost/research_engine/`) searches for the topic, reads a bounded number of pages, extracts claims with their source evidence, and passes a brief to the director: verified facts may be stated, single-source facts must be softened, disputed facts must stay disputed. Default provider is free `rss` (Wikipedia + Google News RSS); no key needed. Settings are the `RESEARCH_*` env vars in `.env.example` (`RESEARCH_STRICT=1` stops a build when research finds nothing usable). Details: `docs/ARCHITECTURE.md`, "Research engine (Phase 4)".

Voice (Phase 5) always uses free Edge TTS with the English voice (`en-IN-PrabhatNeural` by default). `autopost/voice_engine.py` prepares the spoken text (numbers, years, abbreviations), splits long lines at sentence boundaries, retries transient failures with backoff, validates every wav before use, and caches audio by voice settings + text. Tune it with `TTS_RATE`, `TTS_PITCH`, `TTS_VOLUME`, `TTS_TIMEOUT`, `TTS_RETRIES`, `VOICE_CACHE_DIR` in `.env.example`. Details: `docs/ARCHITECTURE.md`, "Voice engine (Phase 5)".

The long video is a second, separate line: `autopost/longform/` makes a
1920x1080 five-chapter video (6-9 minutes) with its own script, visual plan,
pacing and render check. It never reuses the Short director. Module map and
ownership: `docs/ARCHITECTURE.md`.

## What a video looks like

- **Paper look:** aged cream paper, torn paper cards, tape, halftone dots, ink wash,
  ek crimson accent, bada condensed type. Sab code se banta hai (Pillow + ffmpeg),
  isliye browser, paid key ya internet ki zaroorat nahi.
- **Pencil drawings (live):** jis cheez ki baat ho rahi hai wahi banti hai — ship, port,
  coin, temple, crown, sword, elephant, train, rocket, 40+ drawing. Line 15 frame
  per second me stroke-by-stroke aati hai, isliye asli drawing dikhti hai.
  Drawings ka source `autopost/sketch.py` hai.
- **Maps:** asli map data repo me hai (`docmachine/studio/data/world.json`, Natural Earth,
  305 KB, offline). Map bhi pencil se banta hai — pehle desh ki rekha, phir wash
  (purane border ke liye kai desh ek saath), phir route, pin aur naam.
- **Music:** story ke mood se khud chunti hai (calm / mystery / epic / warm / cosmos).
  Fix karna ho to script me `"music": "epic"` likh do.
- **Photos:** paper style me photos nahi lagti (sab code se banta hai). `atlas9x16`
  par photos Wikimedia/Openverse se aati hain.
- **Do format, do layout (Phase 3):** Short vertical 1080x1920 me banta hai, long video
  landscape 1920x1080 me. Short ka layout `autopost/shorts/layouts.py` chunta hai, long
  video ka `autopost/longform/landscape.py` — wide frame ke liye asli 16:9 composition
  (text column + visual column, horizontal timeline, side-by-side comparison, bar chart,
  map plate). Short ka layout long video me stretch nahi hota.
- **Optional visual intent:** scene ke `show` me `layout`, `focus`, `motion` aur
  `transition` de sakte ho. Galat value chup-chaap default par chali jati hai, render
  kabhi fail nahi hota. Rules `autopost/visual/composition.py` me hain.
- **Other styles:** `atlas9x16` (purana map wala browser render) aur `cartoon9x16`
  backup ke liye rakhe hain. Default `paper9x16` hai.
- **Speed:** ek 30-55s video ka render is PC par ~3 minute, GitHub runner par ~4 minute.
  Map aur drawing frames 15 fps par bante hain, baaki scenes still + slow zoom
  (max 1.10 zoom, 6% tak camera drift). Naya dependency, GPU ya extra render pass nahi.

## Rules the robot follows

- Video tabhi "done" hoti hai jab YouTube **aur** Instagram dono par jaye. Ek platform fail ho
  to sirf wahi dobara try hota hai, dusra duplicate nahi hota. Dono done par folder khud delete.
- 1 upload/day per platform. Roz 7:00 IST, hafte ke 7 din. Backlog ek saath nahi jata.
- Weekly style trial `learnings.json` update karta hai, aur wo lessons agle script ke prompt me
  judte hain. Chuna gaya topic `topics_used.txt` me likha jata hai taaki repeat na ho.

## Setup (local, manual/test ke liye)

```bash
python --version   # 3.12+
node --version     # 20+
ffmpeg -version
```

Python packages:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r cloud/requirements-cloud.txt
```

Node packages (sirf `atlas9x16` style ke liye):

```bash
cd docmachine/studio
npm ci
./node_modules/.bin/playwright-core install --with-deps chromium-headless-shell
node bin/check.mjs --fetch   # Kokoro voice model download
```

Keys: `.env.example` copy karke `.env` banao. LLM chain: NVIDIA → OpenRouter → Groq → Gemini; jis provider ki key .env me hai wahi try hoga, pehla jo jawab de wahi chalega.

| Key | Kahan se |
|---|---|
| `NVIDIA_API_KEY` | build.nvidia.com → Settings → API Keys (free, `nvapi-` se shuru) |
| `OPENROUTER_API_KEY` (backup) | openrouter.ai → Keys (free models `:free` se khatam) |
| `GROQ_API_KEY` (backup) | console.groq.com → API Keys (free) |
| `GEMINI_API_KEY` (backup) | aistudio.google.com → API key (free; TTS wali hi key chalegi) |
| `ELEVENLABS_API_KEY` + `ELEVENLABS_VOICE_ID` (optional) | elevenlabs.io → Profile → API keys. Bina iske Kokoro chalega. |
| YouTube | Google Cloud → YouTube Data API v3 → OAuth Desktop client → `youtube_client_secret.json` project folder me |
| `IG_USER_ID` + `IG_ACCESS_TOKEN` | developers.facebook.com → app → Instagram product → long-lived token. IG account Business/Creator hona chahiye |

YouTube login (ek baar):

```bash
.venv/Scripts/python -m autopost.main auth
```

## Commands

Live (Atlas) commands:

| Command | Kaam |
|---|---|
| `.venv/Scripts/python -m autopost.main make-dm --topic "..."` | Sirf Atlas/cartoon video banao, upload nahi |
| `.venv/Scripts/python -m autopost.main auto --topic "..."` | Topic → research → script → voice → video → upload |
| `.venv/Scripts/python -m autopost.main auto --build-only` | Sirf video banao (upload nahi) |
| `.venv/Scripts/python -m autopost.main pick` | Ek auto-picked topic print karo |
| `.venv/Scripts/python -m autopost.main learn` | Style trial chalao, `learnings.json` update karo |
| `.venv/Scripts/python -m autopost.main topics` | Topic queue aur used topics dekho |

Scheduler (roz wala kaam, cloud isi ko chalata hai):

| Command | Kaam |
|---|---|
| `.venv/Scripts/python -m autopost.scheduler status` | Buffer + next slot dikhao |
| `.venv/Scripts/python -m autopost.scheduler build` | Buffer videos banao (upload nahi) |
| `.venv/Scripts/python -m autopost.scheduler catchup` | Owed upload (max 1/day) + buffer top-up |
| `.venv/Scripts/python -m autopost.scheduler tick` | Due video upload karo |
| `.venv/Scripts/python -m autopost.scheduler clean` | Purane posted videos hatao |

Har video `ready/<slug>/` me aati hai, saath me `meta.json`.

Legacy commands (`make`, `post`, `run`, `--legacy`) purane Pillow/HyperFrames renderer ke liye backup hain. Roz ka kaam unse nahi chalta.

Paper video alag se test karna ho to:

```bash
python -m autopost.paper docmachine/videos/<slug>            # full video
python -m autopost.paper docmachine/videos/<slug> --preview  # preview.mp4
```

## Tests

Rendering (Phase 6) uses one shared engine for Shorts 1080x1920 and long-form 1920x1080: measured voice durations drive scene timing, transitions are clamped to half a neighbour, the final file is validated and saved atomically, and `render_telemetry.json` records stage times, cache hits/misses and failure reasons. Defaults: Shorts medium/crf19, long-form veryfast/crf18; tune with `RENDER_*` / `MUSIC_VOLUME` in `.env.example`. Voice stays free Edge TTS (English). Details: docs/ARCHITECTURE.md, "Rendering engine (Phase 6)".

Quality (Phase 7) checks every script before rendering and the finished video after it: structure, research evidence, visual metadata, measured audio and ffprobe facts. Results go to quality_report.json with PASS / PASS_WITH_WARNINGS / FAIL; critical failures never hide behind a score. The publishing gate (QUALITY_GATE) is fail-closed: unset means ON; only an explicit `QUALITY_GATE=0` turns it off. A missing, unreadable or failing report blocks upload and keeps the files. Details: docs/ARCHITECTURE.md, "Quality engine (Phase 7)".

Tests network band karke chalte hain (koi LLM, TTS, YouTube ya Instagram call nahi),
aura koi API key ya `.env` nahi chahiye.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Cloud (roz wala asli system)

- Repo: private GitHub repo. Workflows: `daily-video.yml` (Shorts daily 17:00 IST), `longform-build.yml` (Tuesday 17:00 IST, build only), `longform-publish.yml` (Wednesday 17:00 IST, publish only), `schedule-watchdog.yml` (read-only missing-run alert), and manual `instagram-retry.yml`.
- Schedule: one Shorts slot per day at 17:00 IST (`30 11 * * *` UTC). Catchup publishes only today's eligible Shorts job (identity: `shorts-YYYY-MM-DD`); old or unassigned ready videos are quarantined and never published as today's video. Long-form runs only on Wednesday and is no longer part of catchup.
- Preflight (`python -m autopost.preflight --pipeline shorts --live`) runs before generation/upload and checks credentials, storage, TTS and destinations. Upload privacy repo variable `YT_PRIVACY` se aati hai (default private).
- Job timeout 45 minutes for Shorts, 120 minutes for the separate Long-form build, 30 minutes for Long-form publish.
- New troubleshooting commands: `python -m autopost.preflight --pipeline shorts --live`, `python tools/schedule_health.py`, `python -m autopost.quality_migration --check` / `--quarantine` / `--revalidate <folder>`, and Long-form `python -m autopost.long_video build-ready` / `publish-ready`.
- Free plan: mahine me ~450 minutes lagte hain (limit ~2,000). Koi paisa nahi.
- PC band ho tab bhi chalega. PC wala `FacelessCatchup` task iske saath band rakhna, warna duplicate upload ho sakta hai.
- Poori details: `cloud/README.md`.

## Dhyan rakho

- **YouTube limit:** 100 upload/day per project, aur hum roz 1 hi upload karte hain.
- **Instagram token:** ~60 din me expire hota hai (Feb 2027 tak valid hai), phir refresh karke `FACELESS_ENV` secret update karna padega.
- **YouTube token:** upload chalta rahe to khud refresh hota rahega. Lambe failure par PC se naya `youtube_token.json` bana kar `YT_TOKEN_JSON` secret update karna padega.
- **Voice:** default `VOICE_ENGINE=edge` (free edge-tts). `VOICE_ENGINE=dhvani` + `CONTENT_LANGUAGE=hindi` par Dhvani clone chalta hai. ElevenLabs/TTS_ENGINE sirf purane pipeline me hai.
- **GitHub schedule:** kabhi 15 min – 2 ghante late ho sakta hai. Buffer (3 videos) isiliye rakha hai taaki din miss na ho.
