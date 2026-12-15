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
  voice_engine.py         Phase 5: shared Edge TTS primitives (prep, cache, validate)
  scene_schema.py         scene JSON cleaning for the paper renderer
  scene_fields.py         one line of narration text: clean, short, find a year
  director_notes.py       owner lessons, design queue, quality-coach notes
  pacing.py               Pacing data type (values live per system)
  render_spec.py          output spec per system + validation
  paper.py                paper renderer (drawing, map, scenes, ffmpeg)
  llm.py                  provider clients (chat_any, chat_json)
  research.py             topic pool, trends, used-topic files
  research_engine/        Phase 4: source-backed research briefs (see below)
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
| Voiceover and word timings | `voice.py` (Edge path delegates to `voice_engine.py`) |
| Research questions, sources, claims, brief | `research_engine/` |
| Topic pool and used-topic files | `research.py` (unchanged) |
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

## Research engine (Phase 4)

`autopost/research_engine/` runs **before** script generation in both
pipelines. `dm_pipeline.build` (stage `research`) and
`long_video.build_weekly_long` (stage `long_research`) call
`gather_research(topic, format)`; the resulting brief text is passed to the
director as `notes`, and the structured brief is stored on the script as
`script["research"]` for traceability. Neither format imports the other
format's director; the engine is shared low-level code, like `scene_schema`.

Pipeline: normalized topic + format -> deterministic research questions ->
provider search (bounded) -> sequential page retrieval (timeout, capped
size) -> claim extraction -> classification -> validated brief -> director.

### Provider interface

`providers.SearchProvider` has two methods: `search(queries, limit, timeout)`
(discovery only; it never decides what is true) and
`fetch(url, timeout, max_chars)` (clean plain text, or `FetchError`).
Implementations: `rss` (default, free: Wikipedia search + Google News RSS),
`tavily` and `brave` (optional APIs; without a key, or when they return
nothing, both fall back to the free RSS/Wikipedia search). Add a provider by
subclassing `SearchProvider`, adding its name to `PROVIDERS` in
`research_engine/config.py`, and returning it from `make_provider`.

### Evidence and verification semantics

`Claim.status` is **recomputed from attached evidence**, never trusted from
an LLM or a provider flag: `verified` = 2+ independent supporting sources
(duplicate content fingerprints count once), `single` = exactly one,
`disputed` = contradicting evidence or conflicting numbers for the same
subject, `unsupported` = no usable evidence (dropped from the brief).
`primary` is metadata (known institutional hosts), not proof. No numeric
confidence score is produced. LLM extraction is verified mechanically:
every excerpt must occur verbatim in the cited page; otherwise the claim is
dropped. When no LLM is available, a deterministic sentence extractor runs
instead; snippet-only fallback claims always classify as `single`.

### Depth, cache, retries, failure

Shorts default: 3 queries / 5 sources / 6 claims. Long-form default:
8 / 15 / 25, claims tagged to chapters 1-5, missing chapters listed. All
limits are env-configurable and clamped in `research_engine/config.py`
(`RESEARCH_PROVIDER`, `RESEARCH_*_DEPTH`, `*_QUERIES`, `*_SOURCES`,
`*_CLAIMS`, `TIMEOUT`, `RETRIES`, `RETRY_DELAY`, `CACHE_SECONDS`,
`CACHE_DIR`, `STRICT`, `MIN_EVIDENCE`; see `.env.example`).

Cache: one JSON file per hash of (normalized topic, format, provider, depth,
limits) under `research_cache/` (or `RESEARCH_CACHE_DIR`), atomic write,
expiry from `created_at`, corrupt/expired/wrong-topic files discarded and
re-fetched. Only validated briefs are stored.

Retries: transient provider/fetch errors retry with bounded backoff
(`RETRIES`, `RETRY_DELAY`, capped at 10s); non-transient errors fail fast.
Fetch is sequential with a per-request timeout — no crawling, no parallel
hammering, sized for the 2 vCPU / 8 GB runner.

Failure: no usable evidence -> brief `status="failed"` with no claims, and
the brief text tells the director to keep narration general. With
`RESEARCH_STRICT=1` the build stops (stage recorded `failed`); otherwise the
failure is recorded in telemetry and the build continues — it never looks
successful. Telemetry lives on `brief.telemetry` (provider, queries,
discovered/retrieved/failed retrievals, claims, claims-with-evidence,
contradictions, retries, cache reason, seconds, failure stages). Secrets are
never logged; `ResearchSettings` keeps API keys out of `repr`.

Limitations: Wikipedia/Google News RSS and plain-HTTP fetching miss paywalled
or JS-only pages (recorded as failed retrievals, never invented); primary-vs
-secondary is a host list, not editorial judgement; chapter assignment is
round-robin bookkeeping, not semantic placement; contradiction detection is
a conservative numeric-overlap heuristic; Tavily/Brave paths are implemented
but unexercised without keys.

## Voice engine (Phase 5)

`autopost/voice_engine.py` is the shared Edge TTS layer both pipelines use
through `voice.speak_scenes`. Edge TTS and the English voice stay the only
production configuration; the Dhvani path in `voice.py` is unchanged.

- **Configuration:** one shared `VoiceSettings` (voice from `TTS_VOICE`,
  default `en-IN-PrabhatNeural`; `TTS_RATE`/`TTS_PITCH`/`TTS_VOLUME` validated
  with safe defaults; `TTS_TIMEOUT`, `TTS_RETRIES`, `TTS_RETRY_DELAY` clamped).
  See `.env.example`.
- **Text preparation:** deterministic and conservative — whitespace, leftover
  emotion tags, abbreviations (`Dr.` -> `Doctor`), `$`/`%`/`&`, times, decimals,
  and numbers/years become spoken words. The script text is never changed;
  only the spoken copy is prepared. Optional owner pronunciations come from
  `VOICE_PRONUNCIATIONS` (`Wrong=Right;...`); nothing is guessed.
- **Segmentation:** long narration splits at sentence boundaries first, then
  at commas/semicolons, then spaces. Words are never cut and order is kept.
- **Validation:** generated audio must exist, pass a size floor, decode, and
  have a measured ffprobe duration in a sane words-per-second range before
  it counts as success. Durations are measured, never invented; the Dhvani
  estimate fallback stays only for that path.
- **Cache:** `voice_cache/` (or `VOICE_CACHE_DIR`), keyed by
  voice+rate+pitch+volume+prepared text. Writes are atomic (temp + replace),
  reads are validated, corrupt entries are dropped, failed audio is never
  cached. Stale temp files are cleaned on each run.
- **Retries/failure:** transient network/service/timeout errors retry with
  bounded backoff; empty or invalid audio fails with a machine-readable
  reason and leaves no stale wav behind, so a failed scene cannot look
  finished. Per-script telemetry (attempts, retries, cache hits/misses,
  validation failures, total duration, seconds) is printed and stored on
  `script["voice_telemetry"]`.
- **Synchronization:** scenes keep their order in both formats; long-form
  chapter/scene order and opening/closing cards are untouched. Sidecars keep
  the measured duration and word timings the renderers already read.

Resource use is bounded: one sequential Edge TTS call at a time, capped
segment/text sizes, temp files under the scene folder removed on success or
failure. No heavyweight model and no GPU dependency were added.

## Rendering engine (Phase 6)

`autopost/render_engine.py` owns the parts both formats share; `paper.py`
still draws every scene (Phase 3 look unchanged) and calls the engine for
timing, ffmpeg, validation and saving. Shorts (1080x1920, vertical) and
long-form (1920x1080, landscape) stay logically separate: a spec/canvas
mismatch is rejected before anything renders, and each format has one
default profile (Shorts medium/crf19, long-form veryfast/crf18, H.264,
MP4, yuv420p, AAC 48 kHz 192k, faststart; `RENDER_PRESET`/`RENDER_CRF`
override the final encode only).

Stages, in order: validate spec and canvas; build the timeline from
measured Phase 5 audio (sidecar duration first, then the real wav, then
a word-rate estimate only when no audio exists; visual-only scenes use
the pacing minimum); render/reuse scene clips; plan transitions; join;
build the narration track from display spans; mix audio (ducked optional
music bed at `MUSIC_VOLUME`, never required; loudnorm TP=-1.5/LRA=11
unchanged); encode to a temp file; probe the real output (size,
dimensions, fps, duration, audio stream) and reject anything invalid;
replace the final file atomically. The work folder is cleaned on success
and on failure, and every failure writes `render_telemetry.json` with a
reason (`invalid_spec`, `invalid_timing`, `missing_asset`,
`ffmpeg_unavailable`, `ffmpeg_timeout`, `encoding_failed`,
`output_validation_failed`, `disk_error`) next to the success counts
(scene/transition counts, cache hits/misses, step seconds, total seconds,
output bytes). A failed render is never recorded as a success.

Transitions: the composition layer's fade/dissolve/etc. are bounded to
half of either neighbour, the first scene has none, offsets account for
every overlap, and the last scene keeps its full length, so the final
narration is never cut and picture, captions and audio share one clock.

Cache: rendered scene clips are reused from `<video>/.render-cache/`
only when the key (scene data, canvas, duration, position, clip encode
settings) still matches and ffprobe agrees on the size; writes are
atomic and corrupt entries are dropped. Final outputs are never cached.

Resources: frame workers and ffmpeg threads are bounded (hard cap 4,
default 2 on the 2 vCPU / 8 GB runner), every ffmpeg call carries a
timeout, commands are argument lists (never shell strings), and no full
video is loaded into memory. No benchmark has been run yet.

## Quality engine (Phase 7)

`autopost/quality_engine/` is read-only: it checks a script folder (and,
when given, the finished video) and writes one atomic
`quality_report.json`. It never edits a script, brief, audio file or
video, and it makes no network call.

Profiles are separate per format and reuse existing rules: Shorts
1080x1920 (no fixed scene-count rule; existing config still owns it) and
long-form 1920x1080 with exactly five chapters of 12-16 scenes, the
chapter 1 title card, PART 2-5 opening cards with correct numbers,
PART closing cards for chapters 1-4, and the final end card.

Checks: script structure and narration mapping; research brief shape,
claim statuses (verified/single/disputed/unsupported/context recomputed
from evidence, so a label cannot be inflated), missing citations and
strict mode (RESEARCH_STRICT); visual metadata from Phase 3
(layouts per format, focus, motion, transitions, icons, repeated
layouts); audio from Phase 5 sidecars plus measured wav frames
(duration, clipping risk, words-per-second, sidecar agreement and
in-scene silence gaps); post-render facts from Phase 6 ffprobe (size,
dimensions, aspect, H.264, fps, duration plan alignment, audio stream).
With a rendered MP4, FFmpeg samples up to 60 frames at five-second
intervals, reports pixel metrics, fails near-black sampled frames, and
warns on uniform frames for review. The final mix is also measured for
integrated LUFS and true peak. Text-safe margins and text overflow remain
SKIPPED: pixel sampling cannot distinguish text from decorative art, and
no OCR or renderer text geometry is configured. These checks require later
visual review; a skipped check is never represented as a pass.

Status model: PASS (no failed checks and no warnings/skips),
PASS_WITH_WARNINGS (no failed checks, but warnings or skipped checks
remain), FAIL (one or more failed checks, regardless of severity). There
is no numeric score; counts per category are in the report. Every result
carries expected/actual values, a scene/chapter/file reference and a
repair suggestion.

Publishing gate: fail-closed. Unset/empty `QUALITY_GATE` means ON; only
explicit `0/false/no/off` turns it off, and any other value raises.
`assert_publishable` raises before upload on a FAIL, missing or invalid
report, and the ready files are kept. `YT_PRIVACY=public` is unchanged.
Long-form and Shorts gate checks share the same rules.

Production reliability (Stages A-G):
- Schedules use Asia/Kolkata and one Shorts slot (17:00 IST). Long-form is
  split: `longform-build.yml` on Tuesday builds `ready/long` for Wednesday,
  `longform-publish.yml` on Wednesday only publishes today's eligible item.
- Every ready video carries `video_id`, `generation_id`, `pipeline_type`,
  `target_date`, `scheduled_job_id` and `destinations` (`autopost/job_identity.py`).
  A video publishes only when all fields match today's IST slot; stale,
  legacy or wrong-pipeline items are reported in `_QUARANTINE.json` and never
  deleted.
- Publishing writes an intent before upload, confirms publication remotely
  (YouTube processing status/privacy; Instagram caption+timestamp+reel), and
  records receipts only after confirmation. Unknown outcomes are not retried
  blindly; rejected/failed states keep files for manual review.
- State writes use `autopost/state_io.py` (atomic temp file + fsync + backup)
  and a publish lock. Queue items that `gave_up` or are unconfirmed do not
  count as done.
- `autopost/preflight.py` runs read-only checks before expensive generation.
  `autopost/quality_migration.py` scans/quarantines/revalidates legacy items.
  `tools/schedule_health.py` fails when today's IST date has no scheduled run.
- Generation failures in quality evaluation now fail the build explicitly;
  missing video probes are critical failures. Long-form remains Wednesday-only,
  YouTube-only, 1920x1080, 120-300s, five chapters, Edge TTS English.

Wiring (final integration review): `dm_pipeline.build`/`resume_build`
and `long_video` build now run the evaluator after rendering and copy
`quality_report.json` into the ready folder. `dm_pipeline.post` and
`long_video._upload_long_meta` check that ready-folder report before
any platform call; when the gate is on, a FAIL, missing, or unreadable
report blocks the upload and keeps the files. A report failure during
build never fails a good render.

Gate safety (PR #50 review): with `QUALITY_GATE=1` the report is
validated before it can allow anything. Required fields (`video_id`,
`profile`, `evaluated_at`, `evaluator_version`, `overall_status`,
`checks`, `critical_failures`) must exist and be well-formed; status
must be PASS, PASS_WITH_WARNINGS or FAIL; profile, slug and an
artifact fingerprint must match the file being published. PASS with a
non-pass check, or any critical failure under a non-FAIL status, blocks.
Each build starts a fresh quality generation: `begin_quality_build`
writes a new random token to `.quality_generation` first, then removes
the old report and identity manifest and checks that both are gone. If
freshness cannot be proved, evaluation is skipped and the gate blocks.
The report stores the generation token's SHA-256 digest and the complete
MP4 SHA-256 fingerprint. `quality_identity.json` binds those values to
the report's SHA-256, video ID and profile; it contains no raw generation
token or credential. The gate checks this manifest against the report,
expected build identity and actual upload artifact, so a stale or
mismatched PASS cannot authorize a different file. The raw generation
token remains local to the build/ready directories and is excluded from
the GitHub Actions artifact allowlist.

The LUFS range (-24 to -14 LUFS) and true-peak ceiling (-1 dBFS) are
recommendations and currently produce warnings when exceeded; an
integrated `-inf` mix is a critical failure. Narration silence is measured
per WAV in 100 ms windows at or below -50 dBFS: gaps from 1.5 seconds warn
and gaps of at least four seconds fail. These thresholds do not replace
listening review. OCR/text-safe-margin review and human judgement of
visual composition still require later local Desktop AI review. No
2-vCPU/8-GB benchmark is claimed; that resource-constrained run remains
for local hardware testing. When FFmpeg/ffprobe measurements are
unavailable, affected checks report SKIPPED with a reason rather than
inventing a pass.
