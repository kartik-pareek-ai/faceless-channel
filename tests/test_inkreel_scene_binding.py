from unittest.mock import patch

from autopost import shorts
from autopost.shorts import director as shorts_director
from autopost import edge_voice


def test_inkreel_prompt_lists_scene_catalogue():
    prompt = shorts_director.INKREEL_PROMPT
    for sid in ("locker", "note", "class", "library", "street"):
        assert sid in prompt
    assert "romantic school love story" in prompt


def test_build_script_preserves_valid_scene_ids():
    def fake(prompt):
        return {
            "title": "A love story",
            "hook": "h",
            "tags": ["romance"],
            "scenes": [
                {"scene": "locker", "say": "He opened his locker and a note fell out."},
                {"scene": "note", "say": "She had written I know with a smile."},
                {"scene": "bogus", "say": "They met in the hallway after class."},
                {"scene": "street", "say": "Next morning he ran to catch up with her."},
            ],
        }
    with patch.object(shorts_director.llm, "chat_json", side_effect=fake):
        script = shorts_director.build_script("A topic")
    from autopost import inkreel_render
    scenes = script["chapters"][0]["scenes"]
    assert scenes[0]["scene"] == "locker"
    assert scenes[1]["scene"] == "note"
    assert scenes[2]["scene"] in inkreel_render.ROMANTIC_SCENES
    assert scenes[3]["scene"] == "street"


def test_voice_emotion_variation():
    _, _, r1, p1 = edge_voice._emotion_and_rate("[EXCITED] She said yes!")
    _, _, r2, p2 = edge_voice._emotion_and_rate("[SAD] He walked away alone.")
    assert r1 != r2
    assert p1 != p2


def test_voice_strips_emotion_tag_from_text():
    emotion, clean, rate, pitch = edge_voice._emotion_and_rate("[EXCITED] She smiled.")
    assert emotion == "excited"
    assert "[EXCITED]" not in clean
    assert "She smiled." in clean


def test_kokoro_speed_varies_by_mood():
    from autopost import kokoro_voice
    assert kokoro_voice.speed_for("excited") > kokoro_voice.speed_for("normal")
    assert kokoro_voice.speed_for("sad") < kokoro_voice.speed_for("normal")
    assert 0.9 <= kokoro_voice.speed_for("excited") <= 1.05
