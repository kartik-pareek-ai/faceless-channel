# Faceless Channel — free YouTube Shorts + Instagram Reels (paper-collage engine)

Ek topic do, video ban ke dono jagah upload ho jayegi.

> **Roz ka kaam cloud par chalta hai (100% free GitHub Actions).**
> Roz 7:00 IST par 1 video banti hai aur YouTube + Instagram par upload hoti hai.
> Deploy aur dekh-rekh: `cloud/README.md`.

## Live system (paper collage)

```
topic (research / topics.txt)
  -> script (free LLM, 6-8 scenes + on-screen text)
  -> voice (Kokoro local free)  -> voice/NNN.wav + word timings
  -> autopost/paper.py (Pillow frames + ffmpeg) -> MP4 1080x1920
  -> YouTube Shorts upload -> Instagram Reel upload
```

- **Style:** `paper9x16` ab default hai (`.env` me `VIDEO_STYLE` se badal sakte ho).
  Look: aged cream paper, torn paper cards, tape, halftone dots, ink wash, ek crimson
  accent, bada condensed type. Ye look char video skills se liya gaya hai — Bang Motion,
  Vox Explainer, Huashu Art Motion, Claude Drawing — par render code me hota hai
  (Pillow + ffmpeg), isliye browser ya paid key ki zaroorat nahi.
- **Photos:** paper style me photos nahi lagti (sab code se banta hai). `atlas9x16`
  par photos Wikimedia/Openverse se aati hain.

- **Other styles:** `atlas9x16` (purana map wala look, browser render) aur `cartoon9x16`
  backup ke liye rakhe hain.
- **Photos:** Wikimedia/Openverse se (free). Photo na mile to map scene chalega.
- **Voice:** Kokoro local, free (`bm_lewis`). Har scene ka word timing whisper se aata hai,
  isliye captions bolne ke saath match karte hain.
- **Maps:** asli map data repo me hai (`docmachine/studio/data/world.json`, Natural Earth,
  305 KB). Map scene pencil se draw hota hai: pehle desh ki rekha, phir route, phir pin aur naam.
- **Music:** story ke mood se khud chunti hai (calm / mystery / epic / warm / cosmos).
  Fix karna ho to script me `"music": "epic"` likh do.
- **Rule:** video tabhi "done" hoti hai jab YouTube **aur** Instagram dono par chali jaye. Ek platform fail ho to sirf wahi dobara try hota hai, dusra duplicate nahi hota. Dono done par folder khud delete ho jata hai.
- **1 upload/day per platform.** Roz 7:00 IST, hafte ke 7 din. Backlog ek saath nahi jata.
- **Learning:** weekly style trial (atlas vs cartoon) `learnings.json` update karta hai, aur wo lessons agle script ke prompt me judte hain. Chuna gaya topic `topics_used.txt` me likha jata hai taaki repeat na ho.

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

Keys: `.env.example` copy karke `.env` banao.

| Key | Kahan se |
|---|---|
| `NVIDIA_API_KEY` | build.nvidia.com → Settings → API Keys (free, `nvapi-` se shuru) |
| `OPENROUTER_API_KEY` (backup) | openrouter.ai → Keys (free models `:free` se khatam) |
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

## Cloud (roz wala asli system)

- Repo: private GitHub repo, workflow `.github/workflows/daily-video.yml`.
- Schedule: roz 01:30 UTC = 07:00 IST. Buffer target 3 videos.
- Free plan: mahine me ~250 minutes lagte hain (limit ~2,000). Koi paisa nahi.
- PC band ho tab bhi chalega. PC wala `FacelessCatchup` task iske saath band rakhna, warna duplicate upload ho sakta hai.
- Poori details: `cloud/README.md`.

## Dhyan rakho

- **YouTube limit:** 100 upload/day per project, aur hum roz 1 hi upload karte hain.
- **Instagram token:** ~60 din me expire hota hai (Feb 2027 tak valid hai), phir refresh karke `FACELESS_ENV` secret update karna padega.
- **YouTube token:** upload chalta rahe to khud refresh hota rahega. Lambe failure par PC se naya `youtube_token.json` bana kar `YT_TOKEN_JSON` secret update karna padega.
- **ElevenLabs:** free key par `402 paid_plan_required` aata hai isliye abhi Kokoro voice chal rahi hai. Key chal padi to ElevenLabs pehle try hoga, fail ho to Kokoro fallback.
- **GitHub schedule:** kabhi 15 min – 2 ghante late ho sakta hai. Buffer (3 videos) isiliye rakha hai taaki din miss na ho.
