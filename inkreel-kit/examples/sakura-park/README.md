# Sakura park: an ambient scene in ink

<img src="../../../assets/sakura-park-preview.png" alt="Five frames: a boy in a yellow cap reads to his shiba under a cherry tree, from afternoon into golden hour" width="750">

A 24-second scene with no words. A boy reads a picture book to his shiba under a cherry tree in a Japanese park, while the light moves from afternoon into golden hour. [Silent preview](../../../assets/sakura-park-preview.mp4).

It uses the same engine as the story videos (the shared `lib/`, `capture.ts` and the sound approach) in a different look: thin ink on warm paper, faceless figures, and a park drawn like an elevation, with a pagoda, a red bridge, stone lanterns and falling petals. Use it as a starting point for mood pieces, loops and wordless scenes.

## What happens

| Time | Beat |
|---|---|
| 0–9 s | He reads and turns pages. The dog tilts her head at a sound. |
| 10–14 s | He turns the book to show her, and she leans in, wagging, tongue out. |
| 16–20 s | A sparrow lands, hops and pecks. They both watch it go, and crows fly home. |
| 21–24 s | A petal settles on the open page, the lantern lights, and he looks up. |

There's a slow push-in from 1.0× to 1.2× throughout, and the light changes through the `daynight` palette.

## Run it

```bash
cd kit/examples/sakura-park
./render.sh still 5 12 18                         # stills -> stills/
MUSIC=/path/track.mp3 ./render.sh                 # full render -> sakura-park.mp4 (music optional)
./render.sh sheets                                 # character sheets + green cutouts -> sheets/
```

## Files

| File | What it holds |
|---|---|
| `src/main.ts` | the scene timeline: page turns, the book shown to the dog, the sparrow, crows, petals, the camera |
| `src/kid.ts`, `src/dog.ts` | the two characters (see `assets/characters/sakura-boy` and `shiba`) |
| `src/bg.ts` | the park: sky, hills, pagoda, bridge, lanterns, the cherry tree, the mat |
| `src/sheet.ts` | the character-sheet page |
| `sound.py` | park ambience (leaves, far birds), page turns, toe taps, panting, the sparrow, crows and a wind chime, all generated with numpy from fixed seeds and timed to the beats |
