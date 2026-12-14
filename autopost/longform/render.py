"""Landscape render of a long video: 1920x1080, no captions, then a spec check."""
from __future__ import annotations

import json
from pathlib import Path

from .. import paper
from ..render_spec import LONG_FORM, validate_output
from .pacing import duration_report

LW, LH = LONG_FORM.width, LONG_FORM.height


def render_long(vdir: Path, out_name: str | None = None,
                max_scenes: int | None = None) -> Path:
    """Render the chapter script landscape and validate the output spec.

    The paper renderer is shared code, but this module is the only place that
    puts it in landscape mode for a long video, and it always restores the
    portrait canvas afterwards.
    """
    vdir = Path(vdir).resolve()
    if max_scenes:
        script = json.loads((vdir / "script.json").read_text(encoding="utf-8"))
        kept, count = [], 0
        for ch in script.get("chapters") or []:
            scenes = (ch.get("scenes") or [])[:max_scenes - count]
            if scenes:
                kept.append({"title": ch.get("title", "Chapter"), "scenes": scenes})
                count += len(scenes)
            if count >= max_scenes:
                break
        script["chapters"] = kept
        (vdir / "script.json").write_text(
            json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    paper.set_canvas(LW, LH)
    try:
        out = paper.build(vdir, out_name=out_name or f"{vdir.name}.mp4",
                          captions_on=False, spec=LONG_FORM)
    finally:
        paper.set_canvas(1080, 1920)
    print(f"[long] built landscape {out}")
    out = validate_output(out, LONG_FORM)
    try:
        from ..paper import timeline
        print(f"[long] {duration_report(timeline(vdir)['duration'])}")
    except Exception as exc:  # noqa: BLE001 - a log line never fails a build
        print(f"[long] could not read duration ({type(exc).__name__})")
    return out
