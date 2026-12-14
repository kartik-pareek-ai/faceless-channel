# Architecture: two production systems, one shared base

The channel runs two independent production lines. They use the same free
building blocks, but neither one can change the output of the other.

```
autopost/
  shorts/                 Shorts and Reels system (vertical, daily)
    director.py           script prompt, scene plan, visual plan
    pacing.py             6-9 scenes, 35-55 seconds
  longform/               long YouTube system (landscape, Wed + Sun)
    director.py           chapter plan, chapter prompts, long visual plan
    pacing.py             5 chapters, 6-9 minutes
    render.py             landscape render + output check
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

## Compatibility

`dm_pipeline` and `long_video` keep their old public names (`voice_scenes`,
`build_long_script`, `build_mp4` and the rest) as aliases, so the scheduler,
the workflows, the tests and older scripts keep working. New code should
import from the owning module.
