# SabScene Daily - free paper-collage Shorts for YouTube + Instagram

Ek topic do, ek short video ban ke YouTube **aur** Instagram Reel dono par upload ho jayi. Sab kuch free.

> Roz 17:00 IST par 1 video (100% free GitHub Actions). Details: `cloud/README.md`.

## About

- **Naam:** SabScene Daily
- **YouTube:** https://www.youtube.com/@sabscene.dailyy (handle `@sabscene.dailyy`)
- **Instagram:** `@sabscene.daily` (live)
- **Kya milta hai:** har din ek chhoti sachi kahani. Paper-collage look, pencil drawings, offline maps.
- **Format:** 1080x1920 vertical, 30-55s, English (`af_heart` Kokoro), captions. Default style `paper9x16`.

## How one video is made

```
topic -> director -> voice -> paper render -> upload
```

Research engine (`autopost/research_engine/`): topic search, claims+evidence, brief to director. Default provider free `rss`. `RESEARCH_*` env vars. Long video alag: `autopost/longform/` 1920x1080. Details: `docs/ARCHITECTURE.md`.

Voice: free Kokoro (`af_heart`), Edge fallback on failure. Tune `TTS_*` / `VOICE_CACHE_DIR`.

Paper look: aged cream paper, pencil drawings live (40+), mood-based music, real offline maps. Render ~3-4 min.

## Rules

- Video "done" tabhi jab YouTube **aur** Instagram dono par jaye. Ek fail to sirf wahi retry.
- 1 upload/day/platform. Roz 17:00 IST.
- Weekly style trial `learnings.json` update. Topic `topics_used.txt`.

## Setup (local)

```
python --version  # 3.12+
python -m venv .venv
.venv/Scripts/python -m pip install -r cloud/requirements-cloud.txt
```

Keys: `.env.example` to `.env`. LLM chain NVIDIA to OpenRouter to Groq to Gemini. `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, YouTube OAuth, `IG_USER_ID` + `IG_ACCESS_TOKEN`. YouTube login: `.venv/Scripts/python -m autopost.main auth`.

## Commands

- `autopost.main auto --topic ...` : Topic to research to script to voice to video to upload
- `autopost.main auto --build-only` : Sirf video
- `autopost.scheduler status` / `build` / `catchup` / `tick` / `clean`
- python -m pytest : 483 pass, 2 skip

Legacy (make, post, run, --legacy) purane renderer backup.

## Cloud

- Workflows: `daily-video.yml` (Shorts 17:00 IST), `longform-build.yml` (Tue 17:00 build), `longform-publish.yml` (Wed 17:00 publish), `schedule-watchdog.yml`, `instagram-retry.yml`.
- Schedule: one Shorts slot/day 17:00 IST (`30 11 * * *` UTC). Catchup publishes only today's eligible Shorts job. Long-form only Wed.
- Preflight: python -m autopost.preflight --pipeline shorts --live. Upload privacy repo var `YT_PRIVACY` (default private).
- Timeout: 45 min Shorts, 120 min build, 30 min publish. Free ~450 min/month.
- PC band ho tab bhi chalega. PC `FacelessCatchup` task band rakhna warna duplicate.

## Dhyan rakho

- YouTube limit 100 upload/day/project.
- Instagram token ~60 din (Feb 2027); phir `FACELESS_ENV` secret update.
- YouTube token upload chalta rahe to khud refresh.
- Voice default Kokoro `af_heart` (Edge fallback). `VOICE_ENGINE=dhvani` + `CONTENT_LANGUAGE=hindi` par Dhvani clone.
- GitHub schedule 15 min to 2 hr late. Buffer (3 videos) isliye.
