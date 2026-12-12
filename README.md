# autopost — free YouTube Shorts + Instagram Reels bot (Atlas engine)

Ek topic do, video ban ke dono jagah upload ho jayegi.

> **Ab roz ka kaam cloud par chalta hai (100% free GitHub Actions).**
> Roz 7:00 IST par 1 video banti hai aur YouTube + Instagram par upload hoti hai.
> Deploy aur dekh-rekh: `cloud/README.md`. Neeche wali purani HyperFrames
> commands ab backup/manual ke liye hain.


## Naya setup (HyperFrames)

Video ab **HyperFrames** se banta hai — HTML/CSS animation, jo coding agents
(Claude Code / Codex / Antigravity) ke liye bana hai. Purana Pillow/ffmpeg
renderer `--legacy` flag se ab bhi chal sakta hai.

```
topic -> script (free LLM) -> voice (ElevenLabs main, free backup edge-tts)
      -> HyperFrames animation (hf-video/) -> MP4 1080x1920
      -> YouTube Shorts upload -> Instagram Reel upload
```

Animation me hai: cream slide, bada headline (ek word orange), white chips,
neeche bada caption, avatar lip-sync (mouth voice ke saath hilta hai) aur bob,
music bed + pop/ding SFX.

## Voice plan

- **ElevenLabs free** main voice hai. Free plan me ~10 min/month milta hai.
- Plan: mahine me ~4 videos, har video ~30 sec = ~2 min/month. Quota aaram se chalega.
- Ye personal use hai, channel views badhne par premium liya ja sakta hai —
  tab monetization me koi dikkat nahi hogi.
- Key `.env` me daalo: `ELEVENLABS_API_KEY=...`
- Key mile bina bhi video banega (free edge-tts voice fallback).

## Setup

```bash
python --version        # 3.12+
node --version          # 22.19+ (HyperFrames ke liye)
ffmpeg -version
```

Python packages:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

HyperFrames CLI pehle se is project ke `hf-video/` folder me pinned hai
(`npx hyperframes@0.10.36`). Pehli baar `npx hyperframes skills update`
chala sakte ho, agent skills ke liye.

Keys: `.env.example` copy karke `.env` banao.

| Key | Kahan se |
|---|---|
| `NVIDIA_API_KEY` | build.nvidia.com → Settings → API Keys (free, `nvapi-`) |
| `ELEVENLABS_API_KEY` | elevenlabs.io → Profile → API keys (free plan) |
| YouTube | Google Cloud → YouTube Data API v3 → OAuth Desktop client → `youtube_client_secret.json` project folder me |
| `IG_USER_ID` + `IG_ACCESS_TOKEN` | developers.facebook.com → app → Instagram product → long-lived token. IG account Business/Creator hona chahiye |

YouTube login (ek baar):

```bash
.venv/Scripts/python -m autopost.main auth
```

## Commands

| Command | Kaam |
|---|---|
| `.venv/Scripts/python -m autopost.main make --topic "..."` | Sirf video banao (HyperFrames) |
| `.venv/Scripts/python -m autopost.main make --topic "..." --legacy` | Purana Pillow renderer |
| `.venv/Scripts/python -m autopost.main run --count 1` | Queue se video + upload |
| `.venv/Scripts/python -m autopost.main run --privacy unlisted` | Pehla test upload |
| `.venv/Scripts/python -m autopost.main post --dir output/<slug>` | Bani hui video post karo |

Har video `output/<slug>/final.mp4` me aati hai, saath me `meta.json`.

## Dhyan rakho

- **YouTube limit:** 100 upload/day per project. Roz 1 video kaafi hai.
- **Instagram token:** 60 din me expire hota hai, refresh karna padega.
- **ElevenLabs quota:** free plan ~10 min/month. 4 videos/mahine (~30 sec each) ≈ 2 min — safe hai.
- **Baad me:** daily research topics (trending/news) auto-find karke queue bharna.
