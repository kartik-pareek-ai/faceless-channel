# Stickman-Studio (MIT) attribution

The faceless-channel project adapts selected pieces of
[Stickman-Studio](https://github.com/atharv01h/Stickman-Studio) by
[Atharv Hatwar](https://github.com/atharv01h), licensed under the MIT
License. The original repository is used read-only; it is never modified.

## What was adapted

- `src/animation/stickman.py` -> `autopost/stickman/kinematics.py`
  (stickman kinematics, pose sequences, expressive drawing)
- `src/styles/style_packs.py` -> `autopost/stickman/style_packs.py`
  (style pack registry used by the kinematics)
- Ink-friendly wrapper: `autopost/stickman/ink_adapter.py`
- `src/engine/timeline_manager.py` + `src/engine/text_sanitizer.py` ->
  `autopost/stickman/timeline_manager.py` + `autopost/stickman/text_sanitizer.py`
  (audio/video sync + text cleanup)
- Compact ink-friendly subsets:
  - `autopost/stickman/backdrops.py` (sky/ground, swaying tree, camera pan)
  - `autopost/stickman/choreography.py` (walk/wave/hand/idle cycles)
  - `autopost/stickman/camera.py` (pan/zoom)
  - `autopost/stickman/procedural.py` (swaying tree, ticking watch)

## Ink/paper preservation

The adapted characters are drawn with a dark-ink foreground on the existing
aged-paper canvas, so the channel's ink/paper look, Kokoro `af_heart` voice,
English text, and romantic school story system are unchanged. Stickman motion
is an additive layer, not a replacement for the paper pipeline. Motion is
added to draw, map, fact and title scenes as subtle layers.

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