"""Scene normalisation and timeline handling for the paper renderer."""
from __future__ import annotations

from autopost import dm_pipeline as dm
from autopost import sketch


def test_paper_unknown_template_becomes_safe_default():
    scenes = dm._normalise_paper_scenes(
        [
            {"say": "First line.", "show": {"t": "nonsense", "title": "Five word title"}},
            {"say": "Second line.", "show": {"t": "bogus"}},
        ],
        "Test topic",
    )
    assert [sc["show"]["t"] for sc in scenes] == ["title", "big"]


def test_paper_first_scene_is_always_title():
    scenes = dm._normalise_paper_scenes([{"say": "Hi.", "show": {"t": "draw", "icons": ["ship"]}}], "Topic")
    assert scenes[0]["show"]["t"] == "title"


def test_paper_text_is_shortened():
    long_title = "x" * 90
    scenes = dm._normalise_paper_scenes(
        [{"say": "Hi.", "show": {"t": "title", "title": long_title}}], "Topic")
    assert len(scenes[0]["show"]["title"]) <= 52


def test_draw_scene_unknown_icon_falls_back_to_keywords():
    scenes = dm._normalise_paper_scenes(
        [
            {"say": "Title line.", "show": {"t": "title"}},
            {"say": "The ship left the port at dawn.", "show": {"t": "draw", "icons": ["not_an_icon"]}},
        ],
        "Topic",
    )
    icons = scenes[1]["show"]["icons"]
    assert icons, "draw scene must keep at least one icon"
    assert all(name in sketch.ICONS for name in icons)


def test_draw_scene_without_any_hint_uses_book():
    scenes = dm._normalise_paper_scenes(
        [
            {"say": "Title line.", "show": {"t": "title"}},
            {"say": "Zzz qqq.", "show": {"t": "draw", "icons": ["not_an_icon"]}},
        ],
        "Topic",
    )
    assert scenes[1]["show"]["icons"] == ["book"]


def test_timeline_scene_is_capped_and_keeps_label_text():
    events = [{"when": str(1900 + i), "label": f"event {i}"} for i in range(6)]
    scenes = dm._normalise_paper_scenes(
        [
            {"say": "Title line.", "show": {"t": "title"}},
            {"say": "Many things happened.", "show": {"t": "timeline", "events": events}},
        ],
        "Topic",
    )
    timeline = scenes[1]["show"]
    assert timeline["t"] == "timeline"
    assert len(timeline["events"]) == 4
    assert timeline["events"][0] == {"when": "1900", "label": "event 0"}


def test_timeline_scene_without_events_gets_topic_fallback():
    scenes = dm._normalise_paper_scenes(
        [
            {"say": "Title line.", "show": {"t": "title"}},
            {"say": "Something happened.", "show": {"t": "timeline"}},
        ],
        "A long topic name",
    )
    assert scenes[1]["show"]["events"][0]["label"] == "A long topic name"


def test_all_scenes_reads_chapters_and_top_level_list():
    assert dm._all_scenes({"chapters": [{"scenes": [{"say": "a"}]}]}) == [{"say": "a"}]
    assert dm._all_scenes({"scenes": [{"say": "b"}]}) == [{"say": "b"}]
    assert dm._all_scenes({}) == []


def test_year_in_say_turns_scene_into_year():
    scenes = dm._ensure_year_scenes(
        [{"say": "In 1997 the first email reached India.", "show": {"t": "map"}}],
        "first email",
    )
    assert scenes[0]["show"]["t"] == "year"
    assert scenes[0]["show"]["year"] == 1997
    assert scenes[0]["show"]["label"]


def test_atlas_scene_list_gets_title_first_and_follow_last():
    scenes = dm._normalise_atlas_scenes(
        [
            {"say": "Hello there.", "show": {"t": "map"}},
            {"say": "Second line.", "show": {"t": "stat", "value": "5"}},
        ],
        "Topic",
    )
    assert scenes[0]["show"]["t"] == "title"
    assert "follow" in scenes[-1]["say"].lower()


def test_ensure_draw_scenes_reaches_two_draws():
    script = {"chapters": [{"scenes": [
        {"say": "A ship arrived with cotton.", "show": {"t": "fact", "value": "3", "label": "ships"}},
        {"say": "That changed the town.", "show": {"t": "fact", "value": "7", "label": "years"}},
        {"say": "Follow for more stories.", "show": {"t": "end", "title": "Follow"}},
    ]}]}
    dm._ensure_draw_scenes(script, "ships in Bombay")
    scenes = script["chapters"][0]["scenes"]
    draws = [sc for sc in scenes if sc["show"]["t"] == "draw"]
    assert len(draws) >= 2
    # end scene must stay last
    assert scenes[-1]["show"]["t"] == "end"
