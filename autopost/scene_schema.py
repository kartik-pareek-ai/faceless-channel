"""The scene JSON schema that the paper renderer draws (shared low level).

A scene is ``{"say": ..., "show": {"t": template, ...}}``. The renderer must
never crash on an LLM answer, so this module turns any list of dicts into
scenes with known template names, short text and real numbers.

This is schema work, not directing. Each production system decides its own
scene count, order and pacing, then calls this one cleaner.
"""
from __future__ import annotations

import re

from . import config, sketch
from .scene_fields import clean_say, short_text
from .visual import composition

TEMPLATES = ("title", "draw", "map", "journey", "year", "fact", "quote", "timeline", "points", "big", "end")
# Landscape-only templates. A Short never asks for these; the long director does.
LONG_TEMPLATES = TEMPLATES + ("compare", "chart")


def _num(value) -> float | None:
    """A finite number from a value that may carry commas or a unit."""
    out = composition._finite(str(value or "").replace(",", "").replace("%", "").strip())
    return out if out is not None and out >= 0 else None


def _side(raw, fallback_title: str) -> dict:
    """One side of a comparison: a short title and up to four items."""
    side = raw if isinstance(raw, dict) else {}
    items = []
    for item in side.get("items") or []:
        text = item.get("text") if isinstance(item, dict) else item
        if str(text or "").strip():
            items.append({"text": short_text(text, 64)})
        if len(items) >= composition.MAX_COMPARE_ITEMS:
            break
    return {"title": short_text(side.get("title") or fallback_title, 30),
            "items": items}


def normalise_scenes(raw: list, topic: str, limit: int | None = 9,
                    force_first_title: bool = True,
                    extra_templates: tuple = ()) -> list[dict]:
    """Keep only the paper templates and the fields they need, so a frame never breaks.

    ``limit`` caps how many scenes come back (Shorts use 9). ``None`` keeps
    every scene, for chapters. ``force_first_title`` makes scene 0 the title
    card; a long chapter starts with its own template instead.
    ``extra_templates`` lets a format add its own templates (the long video
    adds ``compare`` and ``chart``). Visual metadata is validated here too.
    """
    allowed = TEMPLATES + tuple(extra_templates)
    scenes: list[dict] = []
    for i, sc in enumerate(raw[:limit] if limit else raw):
        if not isinstance(sc, dict):
            continue
        say = clean_say(str(sc.get("say") or ""))
        show = sc.get("show") if isinstance(sc.get("show"), dict) else {}
        t = show.get("t") if show.get("t") in allowed else "big"
        if i == 0 and force_first_title:
            t = "title"
        if not say:
            if i == 0:
                say = topic
            else:
                say = ("यही वो बात है जो ज़्यादातर लोग चूक जाते हैं।" if config.hindi_mode()
                       else "And that is the part most people miss.")
        clean: dict = {"t": t}
        if show.get("kicker"):
            clean["kicker"] = short_text(show["kicker"], 32).upper()
        if t == "title":
            clean["title"] = short_text(show.get("title") or topic, 52)
            if show.get("sub"):
                clean["sub"] = short_text(show["sub"], 56)
            places = []
            for pl in (show.get("places") or [])[:2]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": short_text(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": short_text(pl, 20)})
            if places:
                clean["places"] = places
        elif t == "draw":
            asked = show.get("icons") or []
            if isinstance(asked, str):
                asked = [asked]
            icons = [str(n).strip().lower() for n in asked if str(n).strip().lower() in sketch.ICONS][:2]
            if not icons:
                icons = sketch.icons_for(say)
            clean["icons"] = icons or ["book"]
            labels = []
            for lb in (show.get("labels") or [])[:2]:
                if isinstance(lb, str) and lb.strip():
                    labels.append(short_text(lb, 22))
            if labels:
                clean["labels"] = labels
            if show.get("title"):
                clean["title"] = short_text(show["title"], 34)
            if show.get("caption"):
                clean["caption"] = short_text(show["caption"], 34)
        elif t == "map":
            places = []
            for pl in (show.get("places") or [])[:4]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": short_text(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": short_text(pl, 20)})
            clean["places"] = places or [{"name": short_text(topic, 20)}]
            hot = show.get("highlight")
            if isinstance(hot, str):
                hot = [hot]
            if isinstance(hot, list):
                codes = [str(h).strip().upper() for h in hot if re.fullmatch(r"[A-Za-z]{3}", str(h).strip())][:12]
                if codes:
                    clean["highlight"] = codes
            if show.get("caption"):
                clean["caption"] = short_text(show["caption"], 34)
        elif t == "journey":
            clean["mode"] = show.get("mode") if show.get("mode") in ("train", "ship", "plane", "caravan") else "train"
            places = []
            for pl in (show.get("places") or [])[:4]:
                if isinstance(pl, dict) and pl.get("name"):
                    places.append({"name": short_text(pl["name"], 20)})
                elif isinstance(pl, str) and pl.strip():
                    places.append({"name": short_text(pl, 20)})
            clean["places"] = places or [{"name": "Bombay"}, {"name": "Thane"}]
            if show.get("caption"):
                clean["caption"] = short_text(show["caption"], 34)
        elif t == "year":
            yr = show.get("year") or show.get("value")
            clean["year"] = short_text(yr or "", 12)
            clean["label"] = short_text(show.get("label") or topic, 46)
            if show.get("note"):
                clean["note"] = short_text(show["note"], 90)
        elif t == "fact":
            clean["value"] = short_text(show.get("value") or "", 10)
            if show.get("suffix"):
                clean["suffix"] = short_text(show["suffix"], 8)
            clean["label"] = short_text(show.get("label") or topic, 46)
            if show.get("note"):
                clean["note"] = short_text(show["note"], 90)
        elif t == "quote":
            clean["text"] = short_text(show.get("text") or topic, 90)
            if show.get("by"):
                clean["by"] = short_text(show["by"], 34)
        elif t == "timeline":
            events = []
            for ev in (show.get("events") or [])[:4]:
                if isinstance(ev, dict) and (ev.get("when") or ev.get("label")):
                    events.append({"when": short_text(ev.get("when"), 10), "label": short_text(ev.get("label"), 40)})
            clean["events"] = events or [{"when": "", "label": short_text(topic, 40)}]
            if show.get("title"):
                clean["title"] = short_text(show["title"], 34)
        elif t == "points":
            items = []
            for it in (show.get("items") or [])[:4]:
                if isinstance(it, dict) and it.get("text"):
                    items.append({"text": short_text(it["text"], 38)})
                elif isinstance(it, str) and it.strip():
                    items.append({"text": short_text(it, 38)})
            clean["items"] = items or [{"text": short_text(topic, 38)}]
            if show.get("title"):
                clean["title"] = short_text(show["title"], 34)
        elif t == "big":
            try:
                clean["n"] = int(show.get("n") or (i + 1))
            except (TypeError, ValueError):
                clean["n"] = i + 1
            clean["title"] = short_text(show.get("title") or topic, 44)
            if show.get("sub"):
                clean["sub"] = short_text(show["sub"], 60)
        elif t == "end":
            clean["title"] = short_text(show.get("title") or "Follow for more", 30)
            if show.get("sub"):
                clean["sub"] = short_text(show["sub"], 70)
        elif t == "compare":
            clean["left"] = _side(show.get("left"), "Before")
            clean["right"] = _side(show.get("right"), "After")
            if show.get("title"):
                clean["title"] = short_text(show["title"], 44)
            if not clean["left"]["items"] and not clean["right"]["items"]:
                clean = {"t": "big", "kicker": clean.get("kicker", "PART"),
                         "title": short_text(topic, 44)}
        elif t == "chart":
            bars = []
            for bar in (show.get("bars") or []):
                if not isinstance(bar, dict):
                    continue
                value = _num(bar.get("value"))
                if value is None:
                    continue
                bars.append({"label": short_text(bar.get("label") or "", 26),
                             "value": round(value, 3)})
                if len(bars) >= composition.MAX_BARS:
                    break
            if show.get("title"):
                clean["title"] = short_text(show["title"], 44)
            if show.get("unit"):
                clean["unit"] = short_text(show["unit"], 8)
            if bars:
                clean["bars"] = bars
            else:
                # No usable numbers: a chart would draw an empty frame.
                clean = {"t": "big", "kicker": clean.get("kicker", "PART"),
                         "title": short_text(show.get("title") or topic, 44)}
        # Optional visual intent is kept only when it is valid. A bad hint is
        # dropped here, not at draw time.
        clean.update(composition.clean_visual(show))
        scenes.append({"say": say, "show": clean})
    if not any(sc["show"].get("t") == "draw" for sc in scenes):
        # no drawing asked for: turn the scene with the most drawable words into one
        best, best_hits = None, 0
        for sc in scenes:
            if sc["show"].get("t") in ("title", "end", "map"):
                continue
            hits = len(sketch.icons_for(sc["say"]))
            if hits > best_hits:
                best, best_hits = sc, hits
        if best is not None and best_hits:
            icons = sketch.icons_for(best["say"])
            best["show"] = {"t": "draw", "kicker": best["show"].get("kicker", "THE PICTURE"),
                            "icons": icons, "labels": [n.replace("_", " ") for n in icons]}
    if not scenes:
        scenes = [{"say": topic, "show": {"t": "title", "title": short_text(topic, 50)}}]
    return scenes



# ---------------------------------------------------------------- AI VISUAL DIRECTOR
