"""Icon selection, fallback behaviour and generated-icon stroke validation."""
from __future__ import annotations

from autopost import icon_bot, sketch


def test_icons_for_keeps_known_names_only():
    assert sketch.icons_for("x", ["ship", "not_an_icon"]) == ["ship"]
    assert sketch.icons_for("x", ["not_an_icon", "also_nope"]) == []


def test_icons_for_uses_keywords_from_text():
    found = sketch.icons_for("the ship left the port")
    assert found
    assert all(name in sketch.ICONS for name in found)


def test_icons_for_respects_limit():
    found = sketch.icons_for("ship port train money", limit=2)
    assert len(found) == 2
    assert len(set(found)) == 2


def test_validate_strokes_accepts_a_valid_icon():
    strokes = [
        [[10, 10], [50, 5], [90, 10]],
        [[10, 80], [90, 80]],
        [[20, 20], [20, 80]],
    ]
    cleaned = icon_bot.validate_strokes(strokes)
    assert cleaned == [
        [[10.0, 10.0], [50.0, 5.0], [90.0, 10.0]],
        [[10.0, 80.0], [90.0, 80.0]],
        [[20.0, 20.0], [20.0, 80.0]],
    ]


def test_validate_strokes_rejects_bad_input():
    assert icon_bot.validate_strokes(None) is None
    assert icon_bot.validate_strokes("nope") is None
    # too few strokes
    assert icon_bot.validate_strokes([[[0, 0], [1, 1]], [[2, 2], [3, 3]]]) is None
    # point outside the 0..105 box
    assert icon_bot.validate_strokes([[[0, 0], [200, 200]], [[1, 1], [2, 2]], [[3, 3], [4, 4]]]) is None
    # not a number
    assert icon_bot.validate_strokes([[[0, "x"], [1, 1]], [[1, 1], [2, 2]], [[3, 3], [4, 4]]]) is None


def test_valid_name_rules():
    assert icon_bot._valid_name("steam_roller")
    assert not icon_bot._valid_name("Steam Roller")
    assert not icon_bot._valid_name("")
