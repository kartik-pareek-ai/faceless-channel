"""Every long chapter holds 4 scenes (strict 2-5 min), from the LLM or fallback."""
from __future__ import annotations

import json

import pytest

from autopost.longform import director as long_director
from autopost.longform import pacing as long_pacing


def make_scenes(count: int) -> list[dict]:
    return [{"say": f"[NORMAL] Story line number {i} for this chapter.",
             "show": {"t": "draw", "icons": ["book"]}} for i in range(count)]


def fake_calls(monkeypatch, factory) -> list[str]:
    """Every provider call answers with ``factory(call_number)`` scenes."""
    calls: list[str] = []

    def chat(prompt: str) -> str:
        calls.append(prompt)
        return json.dumps({"scenes": factory(len(calls))})

    monkeypatch.setattr(long_director.llm, "chat_any", chat)
    return calls


def fake_llm(monkeypatch, scene_count: int) -> list[str]:
    """Every provider call answers with ``scene_count`` valid scenes."""
    return fake_calls(monkeypatch, lambda call: make_scenes(scene_count))


def test_constants_match_the_long_form_requirement():
    assert long_director.MIN_SCENES_PER_CHAPTER == 4
    assert long_director.MAX_SCENES_PER_CHAPTER == 4
    assert long_pacing.MIN_SCENES_PER_CHAPTER == 4
    assert long_pacing.MAX_SCENES_PER_CHAPTER == 4
    assert long_pacing.TARGET_WORDS == (450, 550)
    assert long_pacing.TARGET_SECONDS == (180, 240)
    assert long_pacing.MIN_SECONDS == 120.0
    assert long_pacing.MAX_SECONDS == 300.0
    assert long_director.long_days() == {2}  # Wednesday only, no Sunday


def test_chapter_prompt_asks_for_the_real_range():
    assert "{min_scenes}" in long_director.CHAPTER_PROMPT
    assert "{max_scenes}" in long_director.CHAPTER_PROMPT
    prompt = long_director.CHAPTER_PROMPT.format(
        topic="t", notes="n", num=1, total=5, chapter_title="c",
        prev_titles="none", story_so_far="none", draw_icons="book",
        lessons="none", min_scenes=4, max_scenes=4)
    assert "4 to 4 scenes" in prompt
    # Measured against the real voice (131 wpm, run 49421728961): a
    # 500-750 word script at 25-40 words per line rendered at 303s and
    # was correctly rejected by the strict rule.
    assert "20-24 words" in prompt
    assert "450-550" in long_director.LONG_PROMPT
    assert "500-750" not in long_director.LONG_PROMPT
    assert "500-750" not in long_director.CHAPTER_PROMPT


def test_four_scenes_are_all_kept(monkeypatch):
    fake_llm(monkeypatch, 4)
    script = long_director.build_script("A test topic")
    chapter = script["chapters"][0]
    assert len(chapter["scenes"]) == 4
    # The narration is kept exactly as the LLM wrote it.
    assert chapter["scenes"][0]["say"] == "[NORMAL] Story line number 0 for this chapter."
    assert all(sc["say"].startswith("[NORMAL] Story line") for sc in chapter["scenes"])


def test_a_short_chapter_is_retried(monkeypatch):
    calls = fake_llm(monkeypatch, 2)
    script = long_director.build_script("A test topic")
    # 3 attempts per chapter, plus one title call after chapter 1.
    assert len(calls) == 3 * long_pacing.CHAPTERS + 1
    for chapter in script["chapters"]:
        assert len(chapter["scenes"]) == 4       # the fallback chapter


def test_a_long_chapter_is_bounded(monkeypatch):
    fake_llm(monkeypatch, 9)
    script = long_director.build_script("A test topic")
    for chapter in script["chapters"]:
        assert len(chapter["scenes"]) == long_pacing.MAX_SCENES_PER_CHAPTER
    assert script["chapters"][0]["scenes"][0]["show"]["t"] == "title"
    assert script["chapters"][-1]["scenes"][-1]["show"]["t"] == "end"


def test_every_chapter_stays_inside_the_range(monkeypatch):
    fake_llm(monkeypatch, 5)
    script = long_director.build_script("A test topic")
    assert len(script["chapters"]) == long_pacing.CHAPTERS
    for chapter in script["chapters"]:
        assert len(chapter["scenes"]) == 4
    assert script["chapters"][-1]["scenes"][-1]["show"]["t"] == "end"


def chapter_script() -> dict:
    """Five 4-scene chapters with the correct boundary cards."""
    chapters = [
        {"title": f"chapter {i + 1}", "scenes": [
            {"say": f"Line {i}-{j} about the long journey.",
             "show": {"t": "draw", "icons": ["book"], "labels": ["the story"]}}
            for j in range(4)]}
        for i in range(5)
    ]
    long_director.apply_chapter_boundaries(chapters, "A test topic")
    return {"title": "A test topic", "hook": "h", "tags": [], "chapters": chapters}


def assert_boundary_cards(chapters: list[dict]) -> None:
    assert chapters[0]["scenes"][0]["show"]["t"] == "title"
    for index, chapter in enumerate(chapters[1:], start=2):
        assert chapter["scenes"][0]["show"]["t"] == "big"
        assert chapter["scenes"][0]["show"]["n"] == index
    for index, chapter in enumerate(chapters[:-1], start=1):
        assert chapter["scenes"][-1]["show"]["t"] == "big"
        assert chapter["scenes"][-1]["show"]["n"] == index + 1
    assert chapters[-1]["scenes"][-1]["show"]["t"] == "end"
    assert all(sc["show"]["t"] != "end"
               for chapter in chapters[:-1] for sc in chapter["scenes"])


def test_part_numbers_follow_every_transition():
    chapters = chapter_script()["chapters"]
    assert [ch["scenes"][-1]["show"].get("n") for ch in chapters[:-1]] == [2, 3, 4, 5]
    assert [ch["scenes"][0]["show"].get("n") for ch in chapters[1:]] == [2, 3, 4, 5]
    # A closing card and the next chapter's opening card carry the same number.
    for left, right in zip(chapters[:-1], chapters[1:]):
        assert left["scenes"][-1]["show"]["n"] == right["scenes"][0]["show"]["n"]


def test_wrong_part_numbers_are_corrected_and_titles_kept():
    chapters = [
        {"title": f"chapter {i + 1}", "scenes": [
            {"say": f"Line {i}-{j}.", "show": {"t": "big", "n": 99,
                                                 "title": f"Chapter {i + 1}"}}
            for j in range(3)]}
        for i in range(5)
    ]
    long_director.apply_chapter_boundaries(chapters, "A test topic")
    assert [ch["scenes"][0]["show"]["n"] for ch in chapters[1:]] == [2, 3, 4, 5]
    assert [ch["scenes"][-1]["show"]["n"] for ch in chapters[:-1]] == [2, 3, 4, 5]
    assert chapters[1]["scenes"][0]["show"]["title"] == "Chapter 2"


def test_intermediate_end_card_becomes_the_next_part():
    chapters = chapter_script()["chapters"]
    chapters[0]["scenes"][3]["show"] = {"t": "end", "title": "Follow for more"}
    long_director.apply_chapter_boundaries(chapters, "A test topic")
    assert chapters[0]["scenes"][3]["show"]["t"] == "big"
    assert chapters[0]["scenes"][3]["show"]["n"] == 2


class TestVisualStagesKeepTheBoundaries:
    """The stages after build_script may only change interior scenes."""

    def test_visual_director_keeps_the_first_and_last_cards(self, monkeypatch):
        script = chapter_script()

        def chat(_prompt):
            return {"scenes": [{"say": f"Line {j}",
                                "show": {"t": "points", "title": "the point",
                                         "items": [{"text": "one"}]}}
                               for j in range(4)]}

        monkeypatch.setattr(long_director.llm, "chat_json", chat)
        long_director.direct_visuals(script, "A test topic")
        assert_boundary_cards(script["chapters"])
        # Interior scenes still get the director's plan and keep their narration.
        assert script["chapters"][0]["scenes"][1]["show"]["t"] == "points"
        assert script["chapters"][0]["scenes"][1]["say"] == "Line 0-1 about the long journey."

    def test_ensure_draw_never_converts_a_boundary_card(self):
        scenes = [{"say": "The ship left the port at dawn.",
                   "show": {"t": "big", "n": n, "title": "PART"}}
                  for n in range(1, 5)]
        scenes.append({"say": "The ship left the port at dawn.",
                       "show": {"t": "draw", "icons": ["ship"], "labels": ["ship"]}})
        script = {"chapters": [{"title": "c", "scenes": scenes}]}
        long_director.ensure_draw_scenes(script, "A test topic")
        assert [sc["show"]["t"] for sc in scenes] == ["big", "big", "big", "big", "draw"]

    def test_build_weekly_long_restores_boundaries_after_visual_stages(
            self, long_env, monkeypatch):
        from autopost import long_video, research

        script = chapter_script()
        monkeypatch.setattr(research, "pick_long_topic", lambda: "A test topic")
        from autopost.research_engine import models as re_models
        monkeypatch.setattr("autopost.research_engine.gather_research",
                            lambda topic, fmt: re_models.ResearchBrief(
                                topic=topic, fmt=fmt or "long", status="failed"))
        monkeypatch.setattr(long_video, "build_long_script", lambda topic, notes="", **kw: script)

        def bad_director(draft, _topic):
            for chapter in draft["chapters"]:
                chapter["scenes"][0]["show"] = {"t": "draw", "icons": ["book"],
                                                 "labels": ["x"]}
                chapter["scenes"][-1]["show"] = {"t": "draw", "icons": ["book"],
                                                  "labels": ["x"]}
            return draft

        monkeypatch.setattr(long_video, "_direct_long_visuals", bad_director)
        monkeypatch.setattr(long_video, "_ensure_long_draw_scenes", lambda s, t: s)
        monkeypatch.setattr(long_video, "voice_long", lambda vdir: None)

        def render(vdir, out_name=None, max_scenes=None):
            out = vdir / (out_name or "out.mp4")
            out.write_bytes(b"\x00" * 16)
            return out

        monkeypatch.setattr(long_video, "build_mp4", render)
        meta = long_video.build_weekly_long()
        saved = json.loads((long_video.VIDEOS / meta["slug"] / "script.json")
                           .read_text(encoding="utf-8"))
        chapters = saved["chapters"]
        assert [len(chapter["scenes"]) for chapter in chapters] == [4] * 5
        assert_boundary_cards(chapters)


@pytest.mark.parametrize("ci", range(5))
def test_english_fallback_fills_a_chapter(ci):
    # English-only policy: the Hindi fallback was removed; only the
    # English chapter fallback remains.
    chapter = long_director.fallback_chapter_scenes_en("A test topic", ci, 5)
    for chapter in (chapter,):
        assert len(chapter) == 4
        # Chapter 1 opens on the title card, chapters 2-5 on a PART card.
        assert chapter[0]["show"]["t"] == ("title" if ci == 0 else "big")
        # Only chapter 5 ends the video; the others hand over to the next part.
        assert chapter[-1]["show"]["t"] == ("end" if ci == 4 else "big")
        if ci != 4:
            assert all(sc["show"]["t"] != "end" for sc in chapter)
        # The PART cards carry the chapter's own place in the video.
        if ci > 0:
            assert chapter[0]["show"]["n"] == ci + 1        # PART 2 .. PART 5
        if ci < 4:
            assert chapter[-1]["show"]["n"] == ci + 2       # next part


def test_fallback_knows_its_place_in_a_shorter_plan():
    last = long_director.fallback_chapter_scenes_en("A test topic", 2, 3)
    assert last[-1]["show"]["t"] == "end"
    middle = long_director.fallback_chapter_scenes_en("A test topic", 1, 3)
    assert middle[0]["show"]["t"] == "big"
    assert middle[0]["show"]["n"] == 2
    assert middle[-1]["show"]["n"] == 3


class TestLlmChapterBoundaries:
    """Generated chapters get the same opening and closing cards."""

    def test_boundary_cards_of_all_five_chapters(self, monkeypatch):
        fake_llm(monkeypatch, 12)
        chapters = long_director.build_script("A test topic")["chapters"]
        assert chapters[0]["scenes"][0]["show"]["t"] == "title"
        for chapter in chapters[1:]:
            assert chapter["scenes"][0]["show"]["t"] == "big"
        for chapter in chapters[:-1]:
            assert chapter["scenes"][-1]["show"]["t"] == "big"
        assert chapters[-1]["scenes"][-1]["show"]["t"] == "end"
        # Only the last chapter has an end card at all.
        assert all(sc["show"]["t"] != "end"
                   for chapter in chapters[:-1] for sc in chapter["scenes"])
        # The card change never touches the narration.
        assert chapters[1]["scenes"][0]["say"] == "[NORMAL] Story line number 0 for this chapter."

    def test_intermediate_end_card_becomes_a_part_card(self, monkeypatch):
        def factory(_call: int) -> list[dict]:
            scenes = make_scenes(4)
            scenes[5]["show"] = {"t": "end"}
            scenes[-1]["show"] = {"t": "end"}
            return scenes

        fake_calls(monkeypatch, factory)
        chapters = long_director.build_script("A test topic")["chapters"]
        assert all(sc["show"]["t"] != "end"
                   for chapter in chapters[:-1] for sc in chapter["scenes"])
        for chapter in chapters[:-1]:
            assert chapter["scenes"][-1]["show"]["t"] == "big"

    def test_final_chapter_part_card_becomes_an_end_card(self, monkeypatch):
        def factory(_call: int) -> list[dict]:
            scenes = make_scenes(4)
            scenes[-1]["show"] = {"t": "big", "title": "the story continues"}
            return scenes

        fake_calls(monkeypatch, factory)
        chapters = long_director.build_script("A test topic")["chapters"]
        assert chapters[-1]["scenes"][-1]["show"]["t"] == "end"
        assert len(chapters[-1]["scenes"]) == long_pacing.MIN_SCENES_PER_CHAPTER
