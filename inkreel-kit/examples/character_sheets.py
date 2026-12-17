"""Renders the character sheets and cutouts in assets/characters/ (see scripts/make_character_assets.sh).
Each scene is one full frame: a labelled 2x3 sheet on paper, or the same poses on green for keying."""
TITLE = "Character sheets"
for i, sid in enumerate(["sheet_girl", "sheet_boy", "cut_girl", "cut_boy"]):
    start_scene(sid, "one sheet per scene")
    wait(3.0)
