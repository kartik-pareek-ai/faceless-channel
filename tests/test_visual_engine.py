"""Phase 3: the format-aware visual engine.

These tests draw real still frames (no video encode, no ffmpeg) and check the
contract: each format has its own layout table and its own canvas, bad visual
metadata falls back instead of raising, and the structural cards survive.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from autopost import paper, render_spec, scene_schema
from autopost.longform import director as long_director
from autopost.longform import landscape
from autopost.longform import layouts as long_layouts
from autopost.shorts import layouts as short_layouts
from autopost.visual import composition

ROOT = Path(__file__).resolve().parents[1]

SHOWS = {
    "title": {"t": "title", "kicker": "TEST", "title": "A wide story",
              "sub": "one line", "places": [{"name": "Delhi"}, {"name": "Jaipur"}]},
    "big": {"t": "big", "n": 2, "kicker": "PART", "title": "The next part", "sub": "turn"},
    "points": {"t": "points", "title": "Why it mattered",
               "items": [{"text": "one"}, {"text": "two"}, {"text": "three"}]},
    "timeline": {"t": "timeline", "title": "How it grew",
                 "events": [{"when": "1853", "label": "start"},
                            {"when": "2024", "label": "now"}]},
    "fact": {"t": "fact", "value": "34", "suffix": " km", "label": "the distance"},
    "quote": {"t": "quote", "text": "One clear line holds the eye.", "by": "Someone"},
    "map": {"t": "map", "title": "On the map",
            "places": [{"name": "Delhi"}, {"name": "Mumbai"}], "highlight": ["IND"]},
    "journey": {"t": "journey", "places": [{"name": "Delhi"}, {"name": "Jaipur"}]},
    "draw": {"t": "draw", "title": "The engine", "icons": ["loco"], "labels": ["engine"]},
    "year": {"t": "year", "year": 1853, "label": "the first line"},
    "compare": {"t": "compare", "title": "Then and now",
                "left": {"title": "Then", "items": [{"text": "days"}]},
                "right": {"title": "Now", "items": [{"text": "hours"}]}},
    "chart": {"t": "chart", "title": "Fares", "unit": "%",
              "bars": [{"label": "rail", "value": 64}, {"label": "road", "value": 41}]},
    "end": {"t": "end", "title": "Follow for more", "sub": "weekly"},
}


@pytest.fixture
def landscape_canvas():
    paper.set_canvas(render_spec.LONG_FORM.width, render_spec.LONG_FORM.height)
    try:
        yield
    finally:
        paper.set_canvas(render_spec.SHORTS.width, render_spec.SHORTS.height)


# ------------------------------------------------------------------- canvases
def test_output_specs_keep_their_own_shape():
    assert (render_spec.SHORTS.width, render_spec.SHORTS.height) == (1080, 1920)
    assert (render_spec.LONG_FORM.width, render_spec.LONG_FORM.height) == (1920, 1080)
    assert render_spec.SHORTS.orientation != render_spec.LONG_FORM.orientation
    assert render_spec.SHORTS.captions is True
    assert render_spec.LONG_FORM.captions is False


def test_portrait_canvas_still_renders_a_short():
    img = paper.still({"show": SHOWS["title"]}, 0, 1, 11, 0.5)
    assert img.size == (1080, 1920)


def test_every_landscape_layout_renders_at_1920x1080(landscape_canvas):
    for name, show in SHOWS.items():
        img = paper.still({"show": show}, 0, len(SHOWS), 11, 0.9)
        assert img.size == (1920, 1080), name


def test_draw_scene_reports_the_layout_it_used(landscape_canvas):
    from PIL import Image, ImageDraw

    for name, show in SHOWS.items():
        img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        used = landscape.draw_scene(img, ImageDraw.Draw(img, "RGBA"),
                                    {"show": show}, 0, 5, 0.9)
        assert used == long_layouts.choose(show), name


# --------------------------------------------------------------- layout tables
def test_shorts_and_long_layout_tables_are_separate():
    assert "compare" not in short_layouts.LAYOUTS
    assert "bars" not in short_layouts.LAYOUTS
    assert {"compare", "bars"} <= long_layouts.LAYOUTS
    assert short_layouts.LAYOUTS != long_layouts.LAYOUTS


def test_every_schema_template_has_a_layout_in_both_formats():
    for template in scene_schema.TEMPLATES:
        assert short_layouts.choose({"t": template}) in short_layouts.LAYOUTS, template
        assert long_layouts.choose({"t": template}) in long_layouts.LAYOUTS, template


def test_long_only_templates_get_a_vertical_fallback():
    assert short_layouts.choose({"t": "compare"}) == short_layouts.DEFAULT_LAYOUT
    assert short_layouts.choose({"t": "chart"}) == short_layouts.DEFAULT_LAYOUT
    assert long_layouts.choose({"t": "compare"}) == "compare"
    assert long_layouts.choose({"t": "chart"}) == "bars"


def test_unknown_layout_falls_back_to_the_template_layout():
    assert short_layouts.choose({"t": "map", "layout": "compare"}) == "map"
    assert long_layouts.choose({"t": "map", "layout": "nonsense"}) == "map"
    assert long_layouts.choose({"layout": "cards"}) == "cards"
    assert long_layouts.choose({"t": "not_a_template"}) == long_layouts.DEFAULT_LAYOUT


def test_safe_margins_follow_the_orientation():
    portrait = composition.safe_margins(render_spec.SHORTS)
    wide = composition.safe_margins(render_spec.LONG_FORM)
    assert portrait["bottom"] > portrait["top"]
    assert wide["left"] == wide["right"]
    assert wide["left"] < portrait["left"] + 200


# ------------------------------------------------------------- metadata rules
def test_clean_visual_keeps_valid_hints():
    out = composition.clean_visual({
        "layout": "Cards", "focus": [0.25, 0.75], "motion": "zoom",
        "emphasis": "quote", "transition": {"name": "wipeleft", "seconds": 0.5},
    })
    assert out["layout"] == "cards"
    assert out["focus"] == [0.25, 0.75]
    assert out["motion"] == "zoom"
    assert out["emphasis"] == "quote"
    assert out["transition"] == {"name": "wipeleft", "seconds": 0.5}


def test_clean_visual_drops_bad_hints_without_raising():
    assert composition.clean_visual({}) == {}
    assert "layout" not in composition.clean_visual({"layout": 5})
    assert "focus" not in composition.clean_visual({"focus": ["a", "b"]})
    assert "focus" not in composition.clean_visual({"focus": [1]})
    assert "motion" not in composition.clean_visual({"motion": "spin"})
    assert "transition" not in composition.clean_visual({"transition": "melt"})
    assert composition.clean_visual({"transition": {"name": "fade", "seconds": "soon"}}) == \
        {"transition": {"name": "fade"}}
    assert "emphasis" not in composition.clean_visual({"emphasis": "shout"})


def test_focus_and_transition_are_clamped():
    assert composition.focus_of({}) == (0.5, 0.5)
    fx, fy = composition.focus_of({"focus": [2, -3]})
    assert composition.MAX_PAN <= fx <= 1 - composition.MAX_PAN
    assert composition.MAX_PAN <= fy <= 1 - composition.MAX_PAN
    assert composition.transition_of({}) == (composition.DEFAULT_TRANSITION,
                                            composition.DEFAULT_TRANSITION_SECONDS)
    name, seconds = composition.transition_of({"transition": {"name": "fade", "seconds": 9}})
    assert name == "fade" and seconds == composition.MAX_TRANSITION_SECONDS
    assert composition.motion_of({"motion": "still"}) == "still"
    assert composition.motion_of({}) == "auto"


# ------------------------------------------------------------ schema cleaning
def test_shorts_schema_does_not_accept_long_only_templates():
    scenes = scene_schema.normalise_scenes(
        [{"say": "a line", "show": {"t": "compare"}}, {"say": "a line", "show": {"t": "chart"}}],
        "topic", force_first_title=False)
    assert [sc["show"]["t"] for sc in scenes] == ["big", "big"]


def test_long_schema_cleans_compare_and_chart():
    raw = [{"say": "one", "show": SHOWS["compare"]}, {"say": "two", "show": SHOWS["chart"]}]
    scenes = scene_schema.normalise_scenes(raw, "topic", limit=None, force_first_title=False,
                                           extra_templates=scene_schema.LONG_TEMPLATES)
    assert scenes[0]["show"]["t"] == "compare"
    assert scenes[0]["show"]["left"]["title"] == "Then"
    assert scenes[0]["show"]["right"]["items"][0]["text"] == "hours"
    assert scenes[1]["show"]["t"] == "chart"
    assert scenes[1]["show"]["bars"][0] == {"label": "rail", "value": 64.0}
    assert scenes[1]["show"]["unit"] == "%"


def test_compare_and_chart_are_capped():
    sides = {"left": {"items": [{"text": f"p{i}"} for i in range(9)]},
             "right": {"items": [{"text": f"q{i}"} for i in range(9)]}}
    bars = [{"label": f"b{i}", "value": i + 1} for i in range(9)]
    scenes = scene_schema.normalise_scenes(
        [{"say": "one", "show": {"t": "compare", **sides}},
         {"say": "two", "show": {"t": "chart", "bars": bars}}],
        "topic", limit=None, force_first_title=False,
        extra_templates=scene_schema.LONG_TEMPLATES)
    assert len(scenes[0]["show"]["left"]["items"]) == composition.MAX_COMPARE_ITEMS
    assert len(scenes[1]["show"]["bars"]) == composition.MAX_BARS


def test_empty_compare_or_chart_falls_back_safely():
    scenes = scene_schema.normalise_scenes(
        [{"say": "one", "show": {"t": "chart", "bars": [{"label": "x", "value": "many"}]}},
         {"say": "two", "show": {"t": "compare"}}],
        "topic", limit=None, force_first_title=False,
        extra_templates=scene_schema.LONG_TEMPLATES)
    assert [sc["show"]["t"] for sc in scenes] == ["big", "big"]
    assert all(sc["show"]["title"] for sc in scenes)


def test_invalid_visual_metadata_is_dropped_at_schema_time():
    scenes = scene_schema.normalise_scenes(
        [{"say": "one", "show": {"t": "fact", "value": "3", "layout": "compare",
                                 "focus": [4, -1], "motion": "spin",
                                 "transition": {"name": "melt"}}}],
        "topic", force_first_title=False)
    show = scenes[0]["show"]
    assert "layout" not in show or show["layout"] in long_layouts.LAYOUTS
    assert show["focus"] == [1.0, 0.0]
    assert "motion" not in show
    assert "transition" not in show


# ---------------------------------------------------------------- reliability
def test_landscape_renderer_survives_missing_data(landscape_canvas):
    from PIL import Image, ImageDraw

    for show in ({"t": "chart"}, {"t": "compare", "left": "x"},
                 {"t": "timeline"}, {"t": "map", "places": ["Delhi"]},
                 {"t": "stat"}, {"t": "nonsense"}, {}):
        img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        used = landscape.draw_scene(img, ImageDraw.Draw(img, "RGBA"),
                                    {"show": show}, 0, 3, 1.0)
        assert used in long_layouts.LAYOUTS


def test_structural_cards_keep_their_text(landscape_canvas):
    title = scene_schema.normalise_scenes(
        [{"say": "hook", "show": SHOWS["title"]}], "the topic")[0]["show"]
    assert title["t"] == "title" and title["title"]
    chapter = scene_schema.normalise_scenes(
        [{"say": "turn", "show": SHOWS["big"]}], "the topic", force_first_title=False)[0]["show"]
    assert chapter["t"] == "big" and chapter["n"] == 2
    end = scene_schema.normalise_scenes(
        [{"say": "bye", "show": SHOWS["end"]}], "the topic", force_first_title=False)[0]["show"]
    assert end["t"] == "end"
    for show in (title, chapter, end):
        assert paper.still({"show": show}, 0, 1, 11, 0.8).size == (1920, 1080)


def test_long_schema_has_no_nine_scene_limit():
    raw = [{"say": f"line {i}", "show": {"t": "fact", "value": str(i), "label": "x"}}
           for i in range(14)]
    scenes = long_director.normalise_scenes(raw, "topic")
    assert len(scenes) == 14


def test_long_director_accepts_compare_and_chart():
    raw = [{"say": "one", "show": SHOWS["compare"]},
           {"say": "two", "show": SHOWS["chart"]}]
    scenes = long_director.normalise_scenes(raw, "topic")
    assert [sc["show"]["t"] for sc in scenes] == ["compare", "chart"]


# ------------------------------------------------------------------ isolation
def test_long_renderer_never_imports_the_shorts_pipeline():
    for name in ("landscape.py", "layouts.py", "render.py", "director.py"):
        text = (ROOT / "autopost" / "longform" / name).read_text(encoding="utf-8")
        assert "autopost.shorts" not in text, name
        assert "from ..shorts" not in text, name


def test_text_fields_stay_short():
    show = scene_schema.normalise_scenes(
        [{"say": "line", "show": {"t": "title", "title": "T" * 400, "sub": "S" * 400}},
         {"say": "line", "show": {"t": "fact", "value": "9" * 40, "label": "L" * 400}}],
        "topic")
    assert len(show[0]["show"]["title"]) <= 52
    assert len(show[0]["show"]["sub"]) <= 56
    assert len(show[1]["show"]["label"]) < 400
