# The Documentary Machine: studio

Make 5, 15 and 60-minute YouTube documentaries entirely with code, directed by Claude Code.

## Start here

1. Install Node.js 20+, Python 3.11+ and FFmpeg (lesson 2 has the exact commands).
2. Put this `studio/` folder and the `videos/` folder inside one project folder, for example `my-channel/`.
3. Open a terminal in `my-channel/`, run `claude`, and say:
   > Read studio/CLAUDE.md and set up this studio: npm install and npx playwright install chromium-headless-shell inside studio/, pip install kokoro-onnx faster-whisper soundfile numpy scipy, python studio/bin/music.py, then node studio/bin/check.mjs --fetch until everything is ready.
4. Make the demo film: `node studio/bin/make.mjs videos/demo`

## What is inside

| Folder | What it is |
|---|---|
| `CLAUDE.md` | the operating manual Claude Code follows: workflow, script format, writing rules, the style contract |
| `bin/` | the commands: voice, plan, stills, render, assemble, thumb, make, check, bench, music, bake, docs |
| `styles/` | 27 documentary style engines (warmap, cosmos, atlas, casefile, ledger, sketchbook, chalkboard, blueprint, manuscript, abyss, circuit, arcade, pulp, newsreel, fieldguide, diorama, boldtype, archive, anime, oldmasters, nightmap, doodleages, empire, cast, cutpaper, storybook, isoworld), each with `TEMPLATES.md` |
| `core/`, `player/` | the drawing kit, the fonts and the page that draws any moment of a film |
| `music/` | original music beds, created by `python studio/bin/music.py` |
| `models/` | the free Kokoro voice model, downloaded by `node studio/bin/check.mjs --fetch` |

`videos/` holds the demo, the three sample films from the course (5, 15 and 60 minutes) with their full scripts, and a sample script for every style (`videos/sample-*` and `videos/m1-*`). Render any of them yourself: `node studio/bin/make.mjs videos/journey-to-the-edge`.

## Licences

The studio code is yours to use for your own videos. Fonts are SIL Open Font License (Cormorant Garamond, Inter, Jost, Archivo Black, Anton, JetBrains Mono, Caveat, Architects Daughter, Alfa Slab One, Bagel Fat One, Oleo Script, Silkscreen). Map data: Natural Earth (public domain). Voice: Kokoro (Apache 2.0). Music: synthesised by `music.py`, free to use. Please do not resell or share the studio itself.
