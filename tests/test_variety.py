"""Variety guards for Shorts scripts and story parts."""
from autopost.shorts import director


def test_scene_sequence_extracts_ordered_scene_ids():
    script = {"chapters": [{"scenes": [
        {"scene": "locker", "say": "a"},
        {"scene": "note", "say": "b"},
        {"scene": "street", "say": "c"},
    ]}]}
    assert director.scene_sequence(script) == ["locker", "note", "street"]


def test_is_novel_scene_sequence_rejects_duplicates():
    seq = ["locker", "note", "street"]
    prev = [["locker", "note", "street"], ["class", "library"]]
    assert director.is_novel_scene_sequence(seq, prev) is False
    assert director.is_novel_scene_sequence(["class", "street", "laugh"], prev) is True


def test_build_script_accepts_variety_arguments_without_crash(monkeypatch):
    # Avoid network: force template fallback path by making LLM fail.
    monkeypatch.setattr("autopost.llm.chat_json", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no llm")))
    script = director.build_script(
        "A folded note", part_number=2, total_parts=4,
        previous_scene_sequences=[["locker", "note", "class"]],
    )
    assert "chapters" in script
    assert director.scene_sequence(script)
