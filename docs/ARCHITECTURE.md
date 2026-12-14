# Architecture: two production systems, one shared base

The channel runs two independent production lines. They use the same free
building blocks, but neither one can change the output of the other.

```
autopost/
  shorts/                 Shorts and Reels system (vertical, daily)
    director.py           script prompt, scene plan, visual plan
    pacing.py             6-9 scenes, 35-55 seconds
    layouts.py            vertical layout table (phone-safe compositions)
  longform/               long YouTube system (landscape, Wed + Sun)
    director.py           chapter plan, chapter prompts, long visual plan
    pacing.py             5 chapters, 6-9 minutes
    layouts.py            landscape layout table (16:9 compositions)
    landscape.py          native 1920x1080 scene drawing
    render.py             landscape render + output check
  visual/composition.py   shared visual rules: focus, motion, transition, layout pick
  dm_pipeline.py          Shorts build / resume / publish
  long_video.py           long build, upload, long_state.json
  voice.py                scene voiceover (Edge TTS, Dhvani kept as is)
  scene_schema.py         scene JSON cleaning for the paper renderer
  scene_fields.py         one line of narration text: clean, short, find a year
  director_notes.py       owner lessons, design queue, quality-coach notes
  pacing.py               Pacing data type (values live per system)
  render_spec.py          output spec per system + validation
  paper.py                paper renderer (drawing, map, scenes, ffmpeg)
  llm.py                  provider clients (chat_any, chat_json)
  research.py             topic pool, trends, used-topic files
  telemetry.py            stage timings
```

## Who owns what

| Responsibility | Owner |
| --- | --- |
| Short script, scene count, visual plan | `shorts/director.py` |
| Long chapter plan, chapter script, long visual plan | `longform/director.py` |
| Shorts pacing | `shorts/pacing.py` |
| Long pacing, chapter count, duration target | `longform/pacing.py` |
| Short output spec (1080x1920, captions on) | `render_spec.SHORTS` |
| Long output spec (1920x1080, captions off) | `render_spec.LONG_FORM` |
| Landscape render and its check | `longform/render.py` |
| Landscape compositions | `longform/landscape.py` + `longform/layouts.py` |
| Vertical compositions | `shorts/layouts.py` |
| Visual metadata rules (focus, motion, transition) | `visual/composition.py` |
| Landscape/portrait frame size | `paper.set_canvas` (one caller each) |
| Voiceover and word timings | `voice.py` |
| Scene field cleaning | `scene_schema.py` |
| Upload and duplicate protection | `dm_pipeline.post`, `long_video` |
| Schedules | GitHub Actions workflows (unchanged) |

## Rules this keeps

- A short is 6-9 scenes; a long video is 5 chapters of 12-16 scenes. Neither
  number is read by the other system.
- A long video is never a stretched short: it has its own prompt, its own
  visual director and its own render spec.
- The paper renderer is shared code, and so is the scene schema. That is
  drawing and data cleaning, not direction.
- The script carries its own `pacing` block, so the renderer reads the pace
  from the script instead of a global.
- Each render is checked against its own spec: frame size must match, length
  is reported but never deletes a finished video.

## Visual engine (Phase 3)

`paper.py` is still the one render/encode pipeline, but the frame it draws now
depends on the canvas:

- **Portrait (1080x1920).** `shorts/layouts.py` maps a scene template to a
  vertical layout. `compare` and `bars` are not in that table: a two-column
  comparison and a bar chart do not read at 9:16. `paper.still` uses the table
  to pick the drawing function, so a scene may name a different vertical-safe
  layout and an unknown one falls back to the plain part card.
- **Landscape (1920x1080).** `paper.still` hands the frame to
  `longform/landscape.py`, which draws real 16:9 compositions: a title column
  beside a route plate, a part card, three-up cards, a horizontal timeline, a
  left-aligned number with a text column, a wide quote, a map plate, a moving
  route, a diagram plate, a year plate, a two-card comparison with a VS disc, a
  bar chart, and an end card. Nothing is stretched from the portrait layout.
- **No scene fits every layout.** The template is the default; the director may
  ask for one of the format's layouts when the narration calls for it.

The long video also gets two templates the Short never sees: `compare` and
`chart`. `scene_schema.normalise_scenes(..., extra_templates=...)` accepts them
for the long director only, cleans them (items capped at 4, bars at 5, numbers
must be finite and non-negative) and falls back to a plain card when there is
nothing usable to draw.

### Visual metadata

A scene may carry optional intent inside `show`:

| Key | Values | Effect |
| --- | --- | --- |
| `layout` | a layout of that format | composition override |
| `focus` | `[x, y]`, 0..1 | ffmpeg zoompan anchor |
| `motion` | `pan`, `zoom`, `still` | camera move for the clip |
| `transition` | `{name, seconds}` | xfade into the scene |

`visual/composition.py` validates all of it before the renderer sees it: focus
is kept inside the page, transitions are limited to 0.20-0.60 s and to six
xfade names, motion to three kinds. Invalid values are dropped, and a missing
value uses the old default (centre focus, `fade` at 0.42 s), so a script with
no metadata renders as before. A transition is also clamped to half of the
previous scene, so a short scene can never break the join.

### Cost

The landscape renderer draws with the same primitives as the portrait one:
Pillow, cached fonts, one torn card per scene, the cached map strokes. Motion
is bounded (max 1.10 zoom, max 6% camera drift), frame size is fixed by the
spec, and the existing bounded multiprocessing pool is unchanged. No new
dependency, no GPU, no extra pass over the frames.

## Compatibility

`dm_pipeline` and `long_video` keep their old public names (`voice_scenes`,
`build_long_script`, `build_mp4` and the rest) as aliases, so the scheduler,
the workflows, the tests and older scripts keep working. New code should
import from the owning module.
