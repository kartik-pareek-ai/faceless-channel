# Stickman-Studio (MIT) attribution

The faceless-channel project adapts selected pieces of
[Stickman-Studio](https://github.com/atharv01h/Stickman-Studio) by
[Atharv Hatwar](https://github.com/atharv01h), licensed under the MIT
License. The original repository is used read-only; it is never modified.

## What was adapted

Python (preview/paper path):
- `src/animation/stickman.py` -> `autopost/stickman/kinematics.py`
- `src/styles/style_packs.py` -> `autopost/stickman/style_packs.py`
- Ink-friendly wrapper: `autopost/stickman/ink_adapter.py`
- `src/engine/timeline_manager.py` + `src/engine/text_sanitizer.py` ->
  `autopost/stickman/timeline_manager.py` + `autopost/stickman/text_sanitizer.py`
- Compact ink-friendly subsets: `autopost/stickman/backdrops.py`,
  `autopost/stickman/choreography.py`, `autopost/stickman/camera.py`,
  `autopost/stickman/procedural.py`

TypeScript (live inkreel path, `inkreel-kit/`):
- `inkreel-kit/src/motionlayer.ts` — additive 2D motion layer ported from
  Stickman-Studio concepts: ink stickman walk cycle with arm/leg swing,
  swaying procedural tree, ticking watch, continuous backdrop motion.
  Wired into `inkreel-kit/src/main.ts` so every scene gets living motion.

## Ink/paper preservation

The adapted motion is an additive layer on the existing ink-on-paper canvas.
The channel's ink/paper look, ink text (no separate captions), Kokoro
`af_heart` voice, English text, and romantic school story system are
unchanged. Stickman motion is additive, not a replacement.

## MIT License

Copyright (c) Atharv Hatwar

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
PY