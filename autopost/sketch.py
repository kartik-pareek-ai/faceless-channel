"""Hand-drawn pencil icons, built from plain lines.

Every icon is a list of strokes in a 0..100 box (y grows down). ``draw`` scales a
stroke to the box, wobbles it a little, and shows it as far as ``progress`` says,
so a frame at 12-15 fps looks like a hand is drawing it.

Nothing here is a bitmap: no downloads, no model, no key. The same code runs on
a laptop and on a GitHub runner.
"""

from __future__ import annotations

import math
import random

INK = (28, 34, 52)
RED = (176, 46, 38)


# --------------------------------------------------------------------- helpers
def _arc(cx, cy, rx, ry, a0, a1, n=18) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _circle(cx, cy, r, n=34) -> list[tuple[float, float]]:
    return _arc(cx, cy, r, r, 0, 360, n)


def _rect(x0, y0, x1, y1) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _poly(*pts) -> list[tuple[float, float]]:
    return list(pts) + [pts[0]] if len(pts) > 1 else list(pts)


def _wave(x0, x1, y, amp=3.0, n=14) -> list[tuple[float, float]]:
    return [(x0 + (x1 - x0) * i / n, y + amp * math.sin(i * 1.6)) for i in range(n + 1)]


def _stick(cx, top, h, arm="down", leg="stand", head_r=None):
    """Ek stick-figure insaan (gol chehra, dandi badan) 0..100 box me.

    arm: down | up | wave | dance | point | hold
    leg: stand | run | walk | dance
    """
    hr = head_r if head_r is not None else h * 0.11
    hy = top + hr                      # head centre
    neck = hy + hr
    hip = neck + h * 0.42
    foot = top + h
    # chehra: aankhon ke dot + smile (drawing me jaan aati hai)
    out = [_circle(cx, hy, hr, 22),
           _circle(cx - hr * 0.38, hy - hr * 0.12, hr * 0.13, 8),
           _circle(cx + hr * 0.38, hy - hr * 0.12, hr * 0.13, 8),
           _arc(cx, hy + hr * 0.08, hr * 0.48, hr * 0.42, 35, 145, 10),
           [(cx, neck), (cx, hip)]]
    spread = h * 0.30
    if arm == "up":
        out += [[(cx, neck + h * 0.08), (cx - spread, neck - h * 0.10)],
                [(cx, neck + h * 0.08), (cx + spread, neck - h * 0.10)]]
    elif arm == "wave":
        out += [[(cx, neck + h * 0.08), (cx - spread * 0.9, neck + h * 0.16)],
                [(cx, neck + h * 0.04), (cx + spread, neck - h * 0.16)]]
    elif arm == "dance":
        out.append([(cx, neck + h * 0.06), (cx - spread * 1.1, neck - h * 0.04),
                    (cx - spread * 1.25, neck - h * 0.20)])
        out.append([(cx, neck + h * 0.06), (cx + spread * 1.1, neck + h * 0.02),
                    (cx + spread * 1.3, neck - h * 0.12)])
    elif arm == "point":
        out += [[(cx, neck + h * 0.08), (cx - spread * 0.8, neck + h * 0.18)],
                [(cx, neck + h * 0.08), (cx + spread * 1.15, neck + h * 0.02)]]
    elif arm == "hold":
        out += [[(cx, neck + h * 0.08), (cx - spread * 0.55, neck + h * 0.24)],
                [(cx, neck + h * 0.08), (cx + spread * 0.55, neck + h * 0.24)]]
    else:
        out += [[(cx, neck + h * 0.08), (cx - spread * 0.8, neck + h * 0.26)],
                [(cx, neck + h * 0.08), (cx + spread * 0.8, neck + h * 0.26)]]
    if leg == "run":
        out.append([(cx, hip), (cx - spread * 0.75, hip + h * 0.16), (cx - spread * 0.95, foot)])
        out.append([(cx, hip), (cx + spread * 0.55, hip + h * 0.20), (cx + spread * 1.05, foot - h * 0.04)])
    elif leg == "walk":
        out.append([(cx, hip), (cx - spread * 0.6, hip + h * 0.20), (cx - spread * 0.75, foot)])
        out.append([(cx, hip), (cx + spread * 0.7, hip + h * 0.14), (cx + spread * 0.9, foot)])
    elif leg == "dance":
        out.append([(cx, hip), (cx - spread * 0.9, hip + h * 0.18), (cx - spread * 1.1, foot)])
        out.append([(cx, hip), (cx + spread * 0.9, hip + h * 0.10), (cx + spread * 1.25, foot - h * 0.06)])
    else:
        out.append([(cx, hip), (cx - spread * 0.55, foot)])
        out.append([(cx, hip), (cx + spread * 0.55, foot)])
    return out


def _flower(cx, cy, r=4.5):
    """Chhota phool: beech gol, 5 pankhudiyan."""
    out = [_circle(cx, cy, r * 0.45, 10)]
    for a in (90, 162, 234, 306, 18):
        px = cx + r * math.cos(math.radians(a))
        py = cy - r * math.sin(math.radians(a))
        out.append(_circle(px, py, r * 0.55, 8))
    return out


def _music_note(cx, cy, s=1.0):
    return [_circle(cx, cy, 4.5 * s, 12),
            [(cx + 4.5 * s, cy), (cx + 4.5 * s, cy - 14 * s), (cx + 10 * s, cy - 12 * s)]]


def _crowd_icon():
    """Bheed: peeche chhote sir, saamne 3 bade stick log."""
    out = []
    for cx in (18, 38, 62, 82):                     # back row: sir + kandhe
        out += [_circle(cx, 30, 6, 14), [(cx - 8, 44), (cx, 40), (cx + 8, 44)]]
    out += _stick(24, 46, 42, "wave")
    out += _stick(50, 42, 48, "up")
    out += _stick(76, 46, 42, "wave")
    out.append([(6, 92), (94, 92)])
    return out


def _flock_icon():
    """Pakshiyon ka jhund: har pakshi do pankh ki lakeerein."""
    out = []
    for (cx, cy, s) in ((22, 34, 11), (48, 24, 13), (74, 36, 11), (34, 52, 9), (64, 56, 9), (50, 44, 8)):
        out.append([(cx - s, cy), (cx - s * 0.3, cy - s * 0.45), (cx, cy + s * 0.1),
                    (cx + s * 0.3, cy - s * 0.45), (cx + s, cy)])
    return out



def _steam_loco(track: bool = False):
    """Side-view steam engine: lambi boiler, oonchi chimney, bade dhuwe ke gol,
    spoke wale bade pahije, rod, cylinder aur aage wala cowcatcher (train jaisi pehchan)."""
    out = []
    # dhuwa: chimney ke upar bade gol aur peeche chhote gol ki lakeer
    out += [_circle(70, 9, 6.5, 18), _circle(57, 5, 4.5, 16), _circle(82, 12, 4, 14)]
    out += [_arc(63, 12, 5, 3.5, 180, 360, 10)]
    # boiler: lambi gol body, aage (right) gol smokebox muh
    out += [[(26, 40), (79, 40)], [(26, 62), (79, 62)], [(26, 40), (26, 62)]]
    out += [_arc(79, 51, 6, 11, -85, 85, 14)]
    out += [_arc(37, 51, 2.2, 11, -80, 80, 8), _arc(52, 51, 2.2, 11, -80, 80, 8),
            _arc(66, 51, 2.2, 11, -80, 80, 8)]
    # oonchi phailti hui chimney + kinara
    out += [[(65, 40), (67, 20), (73, 20), (75, 40)], [(70, 20), (70, 40)]]
    out += [_arc(70, 19, 8, 3.2, 180, 360, 12), [(62, 19), (78, 19)]]
    # steam dome (bada gol) aur chhota dome, ghanti/whistle
    out += [_arc(45, 40, 8, 9, 180, 360, 14), [(37, 40), (53, 40)]]
    out += [_arc(31, 40, 4.5, 5.5, 180, 360, 10)]
    out += [[(57, 40), (57, 30)], _arc(57, 29, 3.2, 3, 180, 360, 8), [(60, 40), (60, 32)]]
    # haath pakadne wali rail boiler par
    out += [[(28, 45), (78, 45)], [(34, 45), (34, 40)], [(62, 45), (62, 40)]]
    # cab (peeche left): oonchi, chhat ki kinari, badi khidki, neeche khula hissa
    out += [[(6, 26), (25, 26), (25, 66), (8, 66)], [(3, 26), (28, 26)], [(6, 26), (6, 66)]]
    out += [_rect(10, 32, 21, 45), [(6, 54), (25, 54)]]
    # footplate poori lambai me aur aage buffer beam
    out += [[(4, 62), (84, 62), (84, 66), (4, 66)]]
    out += [[(84, 58), (84, 72)], _circle(86.5, 61, 2.2, 8), _circle(86.5, 70, 2.2, 8)]
    # headlamp aage upar
    out += [_rect(79, 29, 86, 38), [(82.5, 29), (82.5, 38)]]
    # cylinder aur piston rod aage neeche
    out += [_rect(66, 68, 80, 75), [(66, 71.5), (56, 75)]]
    # cowcatcher: aage neeche tikkon wala jaal
    out += [[(80, 70), (97, 88), (84, 88), (80, 70)]]
    out += [[(84, 74), (94, 86)], [(88, 80), (91, 86)], [(80, 80), (86, 88)]]
    # bade pahije spoke ke saath + chhota aage wala pahiya
    for cx, cy, r in ((32, 79, 12.5), (56, 79, 12.5)):
        out += [_circle(cx, cy, r, 24), _circle(cx, cy, 3.2, 10)]
        for ang in (0, 45, 90, 135):
            a = math.radians(ang)
            dx, dy = r * 0.92 * math.cos(a), r * 0.92 * math.sin(a)
            out.append([(cx - dx, cy - dy), (cx + dx, cy + dy)])
    out += [_circle(76, 84, 7, 18), _circle(76, 84, 2.4, 8),
            [(69.5, 84), (82.5, 84)], [(76, 77.5), (76, 90.5)]]
    # side rod pahijon ko jodti hui
    out += [[(20, 75), (44, 75)], [(44, 75), (68, 72)], [(32, 79), (20, 75)], [(56, 79), (68, 72)]]
    # sidhi (steps) cab ke neeche
    out += [[(10, 66), (10, 82)], [(10, 74), (18, 74)], [(18, 66), (18, 82)]]
    if track:
        out += [[(2, 93), (98, 93)], [(2, 97.5), (98, 97.5)]]
        for x in range(6, 98, 8):
            out.append([(x, 91), (x, 99)])
    return out


# --------------------------------------------------------------------- icons
ICONS: dict[str, list[list[tuple[float, float]]]] = {
    "ship": [
        # bada jahaz: poora box, keel, mast, 2 bade pal, jhanda, leharen
        [(8, 66), (92, 66), (80, 82), (52, 90), (20, 82), (8, 66)],
        [(14, 72), (86, 72)],
        [(50, 66), (50, 4)],
        [(53, 9), (94, 48), (53, 50)],
        [(47, 22), (16, 54), (47, 54)],
        [(40, 66), (40, 50)],
        [(50, 4), (62, 7), (50, 11)],
        _wave(8, 92, 97, 2.2),
    ],
    "anchor": [
        _circle(50, 14, 8),
        [(50, 22), (50, 82)],
        [(30, 34), (70, 34)],
        _arc(50, 52, 28, 30, 20, 160, 20),
        [(22, 70), (18, 80), (28, 80)],
        [(78, 70), (82, 80), (72, 80)],
    ],
    "coin": [
        _circle(50, 50, 34),
        _circle(50, 50, 26, 28),
        [(50, 30), (50, 70)],
        [(40, 38), (60, 38)],
        [(40, 62), (60, 62)],
    ],
    "money": [
        _rect(10, 32, 90, 72),
        _rect(18, 39, 82, 65),
        _circle(50, 52, 9),
        [(24, 44), (34, 44)],
        [(66, 60), (76, 60)],
    ],
    "temple": [
        [(16, 86), (84, 86)],
        [(24, 86), (24, 74), (76, 74), (76, 86)],
        [(32, 74), (38, 46), (50, 22), (62, 46), (68, 74)],
        _circle(50, 15, 6),
        [(44, 86), (44, 78), (56, 78), (56, 86)],
    ],
    "palace": [
        [(10, 86), (90, 86)],
        [(18, 86), (18, 66), (82, 66), (82, 86)],
        _arc(50, 66, 22, 26, 180, 360, 20),
        [(50, 38), (50, 26)],
        _circle(50, 24, 4),
        [(24, 66), (24, 40), (34, 40), (34, 66)],
        [(66, 66), (66, 40), (76, 40), (76, 66)],
    ],
    "mountain": [
        [(6, 86), (32, 38), (48, 62), (64, 26), (94, 86)],
        [(24, 52), (32, 60), (40, 52)],
        [(56, 40), (64, 48), (72, 40)],
    ],
    "tree": [
        [(46, 88), (48, 54)],
        [(54, 88), (52, 54)],
        [(48, 62), (36, 52)],
        [(52, 62), (64, 52)],
        _arc(32, 42, 14, 12, 0, 360, 18),
        _arc(68, 42, 14, 12, 0, 360, 18),
        _arc(50, 32, 16, 14, 0, 360, 18),
        _arc(50, 48, 20, 12, 200, 340, 10),
    ],
    "leaf": [
        [(22, 80), (30, 58), (44, 38), (62, 26), (78, 20)],
        [(22, 80), (32, 76), (48, 64), (64, 46), (78, 20)],
        [(22, 80), (78, 20)],
        [(38, 64), (48, 58)],
        [(50, 52), (60, 46)],
    ],
    "elephant": [
        [(30, 34), (50, 26), (68, 32), (72, 48), (64, 62), (44, 64), (30, 52), (30, 34)],
        [(72, 34), (84, 38), (86, 54), (78, 62)],
        [(86, 40), (74, 44), (76, 58), (86, 56)],
        [(84, 60), (88, 72), (84, 80), (76, 78)],
        [(80, 62), (94, 58), (96, 60)],
        [(34, 62), (32, 76), (36, 84), (42, 84), (42, 70)],
        [(52, 64), (52, 78), (56, 86), (62, 86), (60, 70)],
        [(30, 44), (20, 50), (18, 54)],
    ],
    "camel": [
        [(22, 50), (30, 40), (40, 46), (50, 40), (60, 46), (68, 42), (74, 50)],
        [(74, 50), (80, 34), (88, 30)],
        [(88, 30), (94, 34), (90, 40), (82, 38)],
        [(30, 50), (28, 70), (26, 84)],
        [(36, 52), (36, 72), (38, 84)],
        [(56, 50), (58, 72), (60, 84)],
        [(64, 50), (68, 72), (68, 84)],
        [(20, 46), (12, 56)],
    ],
    "lamp": [
        _arc(50, 56, 22, 14, 0, 180, 16),
        [(28, 56), (72, 56)],
        [(50, 52), (44, 40), (50, 26), (56, 40), (50, 52)],
        _wave(34, 66, 78, 1.6, 8),
    ],
    "scroll": [
        [(20, 24), (80, 24), (80, 78), (20, 78), (20, 24)],
        _circle(20, 24, 5, 14),
        _circle(80, 24, 5, 14),
        [(30, 40), (70, 40)],
        [(30, 52), (66, 52)],
        [(30, 64), (58, 64)],
    ],
    "crown": [
        [(16, 72), (16, 38), (32, 54), (50, 26), (68, 54), (84, 38), (84, 72), (16, 72)],
        _circle(50, 20, 4),
        _circle(16, 34, 3),
        _circle(84, 34, 3),
    ],
    "sword": [
        [(50, 10), (56, 24), (54, 64), (50, 70), (46, 64), (44, 24), (50, 10)],
        [(30, 70), (70, 70)],
        [(50, 70), (50, 88)],
        _circle(50, 90, 4),
    ],
    "flag": [
        [(24, 12), (24, 88)],
        [(24, 16), (54, 12), (84, 20), (54, 30), (24, 26)],
        _wave(12, 88, 94, 1.6, 8),
    ],
    "train": _steam_loco(track=True),
    "loco": _steam_loco(track=False),
    "plane": [
        [(8, 56), (60, 44), (86, 34), (92, 38), (66, 52), (60, 62), (40, 66), (22, 62)],
        [(48, 46), (34, 22), (40, 18), (60, 40)],
        [(34, 66), (24, 84), (32, 86), (48, 68)],
    ],
    "phone": [
        [(34, 12), (66, 12), (66, 88), (34, 88), (34, 12)],
        [(40, 22), (60, 22), (60, 74), (40, 74), (40, 22)],
        [(46, 81), (54, 81)],
    ],
    "rocket": [
        [(50, 8), (62, 34), (62, 66), (38, 66), (38, 34), (50, 8)],
        [(38, 52), (24, 66), (24, 74), (38, 66)],
        [(62, 52), (76, 66), (76, 74), (62, 66)],
        _circle(50, 32, 7),
        [(44, 70), (46, 86), (50, 78), (54, 86), (56, 70)],
    ],
    "planet": [
        _circle(46, 44, 22),
        _arc(46, 48, 34, 10, 170, 370, 20),
        _circle(78, 26, 6, 16),
    ],
    "hourglass": [
        [(32, 12), (68, 12), (50, 48), (32, 12)],
        [(32, 88), (68, 88), (50, 48), (32, 88)],
        [(28, 8), (72, 8)],
        [(28, 92), (72, 92)],
    ],
    "book": [
        [(24, 22), (48, 30), (72, 22), (72, 78), (48, 86), (24, 78), (24, 22)],
        [(48, 30), (48, 86)],
        [(30, 36), (42, 40)],
        [(54, 40), (66, 36)],
    ],
    "amphora": [
        [(40, 16), (60, 16), (60, 26), (40, 26), (40, 16)],
        [(40, 26), (30, 40), (26, 58), (36, 78), (50, 84), (64, 78), (74, 58), (70, 40), (60, 26)],
        _arc(26, 40, 10, 10, 90, 270, 10),
        _arc(74, 40, 10, 10, 270, 90, 10),
        _wave(34, 66, 56, 1.6, 8),
    ],
    "gem": [
        [(28, 36), (72, 36), (50, 84), (28, 36)],
        [(20, 36), (28, 20), (72, 20), (80, 36), (20, 36)],
        [(28, 36), (50, 84), (72, 36)],
        [(50, 20), (50, 36)],
    ],
    "wheat": [
        [(50, 88), (50, 26)],
        [(50, 40), (38, 32)],
        [(50, 40), (62, 32)],
        [(50, 52), (38, 44)],
        [(50, 52), (62, 44)],
        [(50, 64), (38, 56)],
        [(50, 64), (62, 56)],
        [(50, 26), (44, 16)],
        [(50, 26), (56, 16)],
    ],
    "sun": [
        _circle(50, 50, 18),
        [(50, 12), (50, 22)],
        [(50, 78), (50, 88)],
        [(12, 50), (22, 50)],
        [(78, 50), (88, 50)],
        [(22, 22), (29, 29)],
        [(71, 71), (78, 78)],
        [(78, 22), (71, 29)],
        [(29, 71), (22, 78)],
    ],
    "city": [
        [(6, 88), (94, 88)],
        [(10, 88), (10, 56), (28, 56), (28, 88)],
        [(34, 88), (34, 38), (54, 38), (54, 88)],
        [(60, 88), (60, 62), (78, 62), (78, 88)],
        [(84, 88), (84, 48), (92, 48), (92, 88)],
        [(38, 48), (44, 48)],
        [(16, 64), (22, 64)],
        [(66, 70), (72, 70)],
    ],
    "well": [
        [(20, 86), (80, 86)],
        [(24, 86), (24, 58), (76, 58), (76, 86)],
        [(16, 58), (50, 32), (84, 58)],
        [(50, 32), (50, 46)],
        _rect(42, 60, 58, 74),
    ],
    "bridge": [
        [(4, 56), (96, 56)],
        [(4, 64), (96, 64)],
        _arc(50, 64, 30, 22, 180, 360, 20),
        [(16, 64), (16, 88)],
        [(50, 64), (50, 88)],
        [(84, 64), (84, 88)],
        [(12, 56), (12, 34)],
        [(88, 56), (88, 34)],
        [(12, 44), (88, 44)],
    ],
    "lighthouse": [
        [(38, 88), (46, 30), (58, 30), (62, 88), (38, 88)],
        [(44, 30), (44, 18), (60, 18), (60, 30)],
        [(44, 18), (60, 18)],
        [(52, 8), (52, 18)],
        [(30, 26), (44, 14)],
        [(78, 26), (60, 14)],
        _wave(14, 90, 94, 2.0),
    ],
    "person": [
        _circle(50, 22, 12),
        [(50, 34), (50, 62)],
        [(22, 42), (50, 38), (78, 42)],
        [(50, 62), (32, 88)],
        [(50, 62), (68, 88)],
    ],
    "factory": [
        [(10, 88), (10, 52), (34, 64), (34, 52), (58, 64), (58, 88), (10, 88)],
        [(66, 88), (66, 40), (78, 40), (78, 88)],
        _wave(68, 76, 32, 2.0, 4),
        [(88, 88), (88, 56), (94, 56), (94, 88)],
    ],
    "port": [
        [(10, 86), (90, 86)],
        [(20, 86), (20, 30), (62, 30)],
        [(20, 30), (44, 16)],
        [(58, 30), (58, 48)],
        [(52, 48), (64, 48), (64, 58), (52, 58), (52, 48)],
        _wave(8, 92, 94, 1.8, 10),
    ],
    "sail": [
        [(30, 88), (30, 24)],
        [(32, 28), (70, 60), (32, 62)],
        [(8, 88), (92, 88)],
    ],
    "fire": [
        [(50, 88), (30, 62), (38, 48), (44, 60), (50, 30), (58, 50), (66, 40), (70, 64), (50, 88)],
        [(46, 78), (50, 62), (56, 78)],
    ],
    "star": [
        [(50, 12), (60, 40), (88, 42), (66, 60), (74, 86), (50, 70), (26, 86), (34, 60), (12, 42), (40, 40), (50, 12)],
    ],
    "compass": [
        _circle(50, 50, 32),
        [(50, 18), (50, 26)],
        [(50, 74), (50, 82)],
        [(18, 50), (26, 50)],
        [(74, 50), (82, 50)],
        [(50, 50), (66, 30), (54, 54), (34, 70), (46, 46), (50, 50)],
    ],
    "jar": [
        [(38, 20), (62, 20), (62, 32), (66, 60), (60, 82), (40, 82), (34, 60), (38, 32), (38, 20)],
        _arc(50, 20, 12, 4, 0, 360, 12),
        _wave(40, 60, 48, 1.4, 6),
    ],
    # ----- naya: stick-figure log, bheed, action dikhaane wale drishya -----
    "person_wave": _stick(50, 12, 76, "wave"),
    "person_run": _stick(50, 16, 70, "point", "run"),
    "person_dance": _stick(50, 14, 74, "dance", "dance"),
    "person_point": _stick(50, 14, 74, "point"),
    "crowd": _crowd_icon(),
    "cheering": _stick(32, 22, 58, "up") + _stick(64, 26, 52, "wave")
    + _flower(48, 16, 5) + _flower(16, 30, 4) + _flower(84, 28, 4),
    "dancing": _stick(30, 16, 72, "dance", "dance") + _stick(66, 20, 64, "dance", "dance")
    + _music_note(48, 18, 1.0) + _music_note(84, 12, 0.8),
    "singing": _stick(50, 16, 72, "hold") + _music_note(28, 22, 1.1) + _music_note(72, 18, 1.1)
    + _music_note(50, 10, 0.9),
    "flock": _flock_icon(),
    "bird": [
        _circle(46, 54, 10, 18),
        [(54, 50), (66, 54), (54, 58)],                 # chonch
        [(44, 52), (30, 38), (36, 32), (44, 46)],        # pankh upar
        [(50, 62), (50, 72)],
        [(50, 72), (42, 80)],
        [(50, 72), (58, 80)],
        _wave(10, 90, 92, 1.8, 10),                     # zameen/lehar
    ],
    "horse": [
        [(24, 46), (42, 40), (58, 46), (60, 60), (40, 64), (26, 58), (24, 46)],
        [(58, 46), (68, 34), (78, 30)],
        [(78, 30), (84, 36), (76, 42), (68, 40)],
        [(70, 36), (74, 30), (80, 28)],
        [(26, 48), (16, 60), (18, 68)],                 # poonchh
        [(30, 60), (28, 76), (26, 84)],
        [(38, 62), (38, 78), (40, 86)],
        [(52, 60), (54, 78), (56, 86)],
        [(58, 56), (62, 78), (64, 86)],
        [(44, 44), (52, 34)],                           # ayaal
    ],
    "lion": [
        [(28, 52), (44, 46), (60, 52), (60, 68), (44, 74), (28, 68), (28, 52)],
        _circle(70, 56, 15, 22),
        [(70, 41), (64, 34), (72, 32)],                 # kaan
        [(70, 71), (70, 80), (64, 86)],
        [(40, 70), (38, 84), (36, 88)],
        [(60, 70), (60, 84), (62, 88)],
        [(28, 56), (14, 64), (16, 78)],                 # poonchh
    ],
    "snake": [
        _arc(46, 78, 34, 12, 0, 40, 12),
        [(40, 70), (46, 58), (54, 50)],
        [(54, 50), (58, 38), (62, 26)],
        _circle(66, 22, 8, 14),
        [(72, 20), (80, 17)],
        [(80, 17), (84, 13), (80, 20)],
    ],
    "fish": [
        [(18, 50), (45, 34), (70, 34), (84, 50), (70, 66), (45, 66), (18, 50)],
        [(18, 50), (8, 36), (10, 64), (18, 50)],
        _arc(45, 50, 12, 14, 120, 240, 10),
        _circle(72, 44, 2.5, 8),
    ],
    "bottle": [
        [(40, 10), (60, 10), (60, 18), (40, 18), (40, 10)],
        [(40, 18), (40, 26), (32, 36), (32, 82), (42, 90), (58, 90), (68, 82), (68, 36), (60, 26), (60, 18)],
        [(32, 52), (68, 52), (68, 68), (32, 68), (32, 52)],
        _wave(38, 62, 60, 1.3, 6),
    ],
    "bag": [
        [(28, 22), (72, 22), (72, 84), (28, 84), (28, 22)],
        _arc(50, 22, 13, 11, 180, 360, 12),
        [(28, 36), (72, 36)],
        _rect(40, 48, 60, 66),
    ],
    "camera": [
        _rect(16, 36, 84, 76),
        _circle(50, 56, 13, 20), _circle(50, 56, 7, 14),
        [(36, 36), (42, 24), (58, 24), (64, 36)],
        [(20, 28), (30, 28), (30, 36)],
    ],
    "radio": [
        _rect(12, 40, 88, 80),
        _circle(34, 62, 10, 16),
        _circle(66, 58, 5, 12),
        [(70, 40), (88, 16)],
        *_music_note(24, 26, 0.9),
    ],
    "cycle": [
        _circle(26, 68, 14, 20),
        _circle(74, 68, 14, 20),
        [(26, 68), (44, 50), (74, 68)],
        [(44, 50), (50, 44), (66, 44), (74, 68)],
        [(44, 50), (48, 68)],
        [(66, 44), (70, 40), (76, 40)],
        [(36, 40), (50, 40)],
        [(26, 68), (74, 68)],
    ],
}


# __AUTO_ICONS_START__
AUTO_ICONS: dict = {
    'broken_plane_desert': [[(10.0, 60.0), (30.0, 55.0), (45.0, 45.0), (50.0, 40.0)], [(50.0, 40.0), (70.0, 45.0), (85.0, 50.0), (90.0, 55.0)], [(45.0, 45.0), (35.0, 38.0), (30.0, 35.0), (25.0, 32.0), (20.0, 30.0)], [(50.0, 40.0), (40.0, 45.0), (30.0, 48.0), (25.0, 49.0), (20.0, 50.0)], [(55.0, 38.0), (65.0, 35.0), (70.0, 33.0), (75.0, 35.0), (80.0, 38.0)], [(55.0, 42.0), (65.0, 45.0), (70.0, 48.0), (75.0, 50.0), (80.0, 52.0)], [(15.0, 70.0), (20.0, 68.0), (25.0, 70.0), (30.0, 68.0), (35.0, 70.0)], [(55.0, 70.0), (60.0, 68.0), (65.0, 70.0), (70.0, 68.0), (75.0, 70.0)], [(0.0, 80.0), (100.0, 80.0)]],
    'cargo_ship': [[(10.0, 80.0), (30.0, 90.0), (70.0, 90.0), (90.0, 80.0)], [(10.0, 60.0), (90.0, 60.0)], [(10.0, 80.0), (10.0, 60.0)], [(90.0, 80.0), (90.0, 60.0)], [(70.0, 60.0), (70.0, 40.0), (80.0, 40.0), (80.0, 60.0)], [(75.0, 40.0), (75.0, 30.0)], [(75.0, 30.0), (85.0, 35.0), (75.0, 40.0)]],
    'trader_stick_figure': [[(40.0, 30.0), (50.0, 20.0), (60.0, 30.0), (70.0, 40.0), (60.0, 50.0), (50.0, 60.0), (40.0, 50.0), (30.0, 40.0), (40.0, 30.0)], [(48.0, 38.0), (49.0, 38.0)], [(45.0, 45.0), (50.0, 48.0), (55.0, 45.0)], [(50.0, 60.0), (50.0, 80.0)], [(50.0, 80.0), (40.0, 95.0)], [(50.0, 80.0), (60.0, 95.0)], [(50.0, 70.0), (30.0, 70.0)], [(50.0, 70.0), (70.0, 50.0)]],
}
# __AUTO_ICONS_END__

for _n, _s in AUTO_ICONS.items():
    ICONS.setdefault(_n, _s)

# Words that put a drawing on screen. Longest match wins, so "sailing ship"
# beats "ship". Keep it lowercase.
KEYWORDS: dict[str, str] = {
    "ship": "ship", "ships": "ship", "boat": "ship", "sail": "sail", "sailing": "ship",
    "voyage": "ship", "sea": "ship", "ocean": "ship", "harbour": "anchor", "harbor": "anchor",
    "port": "port", "dock": "port", "anchor": "anchor", "cargo": "port", "trade": "port",
    "export": "port", "import": "port", "trader": "port", "merchant": "port",
    "coin": "coin", "coins": "coin", "money": "money", "rupee": "money", "rupees": "money",
    "currency": "money", "price": "money", "pricey": "money", "cost": "money",
    "tax": "money", "bank": "money", "salary": "money", "wage": "money", "rich": "money",
    "temple": "temple", "shrine": "temple", "mandir": "temple", "stupa": "temple",
    "monastery": "temple", "worship": "temple", "god": "temple", "deity": "temple",
    "palace": "palace", "fort": "palace", "mahal": "palace", "court": "palace",
    "king": "crown", "queen": "crown", "empire": "crown", "dynasty": "crown",
    "ruled": "crown", "ruler": "crown", "throne": "crown", "emperor": "crown",
    "rule": "crown", "reign": "crown",
    "mountain": "mountain", "mountains": "mountain", "hill": "mountain", "himalaya": "mountain",
    "himalayas": "mountain", "peak": "mountain", "climb": "mountain", "pass": "mountain",
    "tree": "tree", "forest": "tree", "jungle": "tree", "wood": "tree", "timber": "tree",
    "leaf": "leaf", "crop": "wheat", "farming": "wheat", "farm": "wheat", "harvest": "wheat",
    "wheat": "wheat", "rice": "wheat", "grain": "wheat", "farmer": "wheat", "food": "wheat",
    "spice": "jar", "spices": "jar", "pepper": "jar", "pot": "amphora", "clay": "amphora",
    "oil": "amphora", "wine": "amphora", "jug": "jar", "storage": "jar",
    "elephant": "elephant", "elephants": "elephant", "army": "sword", "war": "sword",
    "battle": "sword", "fight": "sword", "attack": "sword", "invasion": "sword",
    "sword": "sword", "soldier": "sword", "killed": "sword", "conquest": "sword",
    "flag": "flag", "freedom": "flag", "independence": "flag", "nation": "flag",
    "country": "flag", "republic": "flag", "protest": "flag", "movement": "flag",
    "train": "train", "railway": "train", "steam": "train",
    "rail": "loco", "engine": "loco",
    "track": "train", "locomotive": "train", "station": "train",
    "plane": "plane", "airport": "plane", "flight": "plane", "air": "plane",
    "flew": "plane", "pilot": "plane", "airline": "plane",
    "phone": "phone", "mobile": "phone", "smartphone": "phone", "app": "phone",
    "internet": "phone", "digital": "phone", "online": "phone", "upi": "phone",
    "rocket": "rocket", "space": "rocket", "launch": "rocket", "satellite": "rocket",
    "moon": "rocket", "mars": "planet", "planet": "planet", "star": "star",
    "stars": "star", "universe": "planet", "orbit": "planet",
    "time": "hourglass", "year": "hourglass", "years": "hourglass", "century": "hourglass",
    "centuries": "hourglass", "old": "hourglass", "ancient": "scroll", "history": "scroll",
    "record": "scroll", "written": "scroll", "book": "book", "text": "book",
    "script": "scroll", "document": "scroll", "story": "book", "learn": "book",
    "school": "book", "student": "book", "teacher": "book", "study": "book",
    "lamp": "lamp", "light": "lamp", "diya": "lamp", "festival": "lamp",
    "evening": "lamp", "temple lamp": "lamp",
    "diamond": "gem", "gem": "gem", "jewel": "gem", "gold": "gem", "silver": "gem",
    "pearl": "gem", "ivory": "gem", "cotton": "leaf", "cloth": "leaf", "textile": "leaf",
    "sun": "sun", "heat": "sun", "summer": "sun", "monsoon": "sun", "rain": "sun",
    "river": "bridge", "water": "well", "well": "well", "canal": "bridge", "dam": "bridge",
    "bridge": "bridge", "crossing": "bridge", "city": "city", "town": "city",
    "village": "city", "capital": "city", "urban": "city",
    "lighthouse": "lighthouse", "tower": "lighthouse", "signal": "lighthouse",
    "factory": "factory", "mill": "factory", "industry": "factory", "machine": "factory",
    "work": "person", "worker": "person", "man": "person",
    "woman": "person", "child": "person", "family": "person", "life": "person",
    "who": "person", "person": "person", "leader": "person", "freedom fighter": "flag",
    "fire": "fire", "burnt": "fire", "destroyed": "fire", "war fire": "fire",
    "compass": "compass", "route": "compass", "direction": "compass", "journey": "compass",
    "explore": "compass", "explorer": "compass", "travel": "compass",
    "camel": "camel", "desert": "camel", "sand": "camel", "caravan": "camel",
    # naya: stick log, bheed, action, jaanwar, roz ki cheezein
    "dancing": "dancing", "dance": "dancing", "nach": "dancing",
    "singing": "singing", "song": "singing", "sang": "singing", "gaan": "singing",
    "cheering": "cheering", "cheer": "cheering", "applause": "cheering",
    "clapping": "cheering", "waved": "person_wave", "wave": "person_wave",
    "running": "person_run", "ran": "person_run", "walked": "person_point",
    "crowd": "crowd", "people": "crowd", "public": "crowd", "audience": "crowd",
    "gathered": "crowd", "thousands": "crowd", "villagers": "crowd", "protesters": "crowd",
    "flock": "flock", "birds": "flock", "bird": "bird",
    "horse": "horse", "horses": "horse", "cavalry": "horse",
    "lion": "lion", "tiger": "lion", "animal": "lion", "animals": "lion",
    "snake": "snake", "cobra": "snake", "fish": "fish", "shark": "fish",
    "bottle": "bottle", "bottles": "bottle",
    "bag": "bag", "bags": "bag", "backpack": "bag", "suitcase": "bag",
    "camera": "camera", "photo": "camera", "photograph": "camera",
    "radio": "radio", "television": "radio",
    "bicycle": "cycle", "cycle": "cycle",
    "celebrated": "cheering", "celebration": "cheering", "festival crowd": "crowd",
}


def icons_for(text: str, given=None, limit: int = 2) -> list[str]:
    """Pick at most ``limit`` icons: the ones the script asked for, else keywords."""
    out: list[str] = []
    for name in (given or []):
        key = str(name or "").strip().lower().replace(" ", "_")
        if key in ICONS and key not in out:
            out.append(key)
    if len(out) < limit:
        low = f" {str(text or '').lower()} "
        hits: list[tuple[int, str]] = []
        for word, icon in KEYWORDS.items():
            pos = low.find(f" {word} ")
            if pos >= 0 and icon not in out:
                hits.append((pos, icon))
        for _, icon in sorted(hits):
            if len(out) >= limit:
                break
            if icon not in out:
                out.append(icon)
    return out[:limit]


# --------------------------------------------------------------------- drawing
def _smooth_prog(p: float) -> float:
    # ease-in-out: pen shuru aur aakhir me halka dheela, beech me tez.
    # 30 fps par ye ekdum smooth lagta hai, jump nahi.
    p = max(0.0, min(1.0, float(p)))
    return p * p * (3 - 2 * p)


def _stretch(stroke, box, rng) -> list[tuple[float, float]]:
    x0, y0, x1, y1 = box
    sx, sy = (x1 - x0) / 100.0, (y1 - y0) / 100.0
    wob = 1.1  # a hand never lands on the exact line
    return [(x0 + px * sx + rng.uniform(-wob, wob), y0 + py * sy + rng.uniform(-wob, wob))
            for px, py in stroke]


def length_of(stroke) -> float:
    return sum(math.dist(a, b) for a, b in zip(stroke, stroke[1:]))


def draw(layer, name: str, box, progress: float = 1.0, rng: random.Random | None = None,
         color=INK, width: int = 7, label_ink=RED) -> float:
    """Draw one icon into ``box`` as far as ``progress`` (0..1). Returns 0..1."""
    strokes = ICONS.get(name)
    if not strokes:
        return 0.0
    strokes = [s for s in strokes if s and all(len(pt) == 2 for pt in s)]
    rng = rng or random.Random(7)
    prog = _smooth_prog(float(progress))
    scaled = [_stretch(s, box, rng) for s in strokes if s]
    total = sum(length_of(s) for s in scaled) or 1.0
    want = total * prog
    drawn = 0.0
    # pencil shading: halki cross-hatch lines jo progress ke saath bhar jaati hain
    # (rang nahi, sirf graphite shading - owner ki maang)
    if prog > 0.35:
        shade_layer = None
        try:
            from PIL import ImageDraw as _ID

            bx0 = min(p[0] for s in scaled for p in s)
            bx1 = max(p[0] for s in scaled for p in s)
            by0 = min(p[1] for s in scaled for p in s)
            by1 = max(p[1] for s in scaled for p in s)
        except Exception:  # noqa: BLE001
            bx0 = bx1 = by0 = by1 = 0.0
        if bx1 > bx0 and by1 > by0:
            shade_layer = (bx0, by0, bx1, by1)
        if shade_layer:
            sx0, sy0, sx1, sy1 = shade_layer
            sstep = 26
            rows = []
            yy = sy0 + 8
            while yy < sy1:
                rows.append(yy)
                yy += sstep
            shown = int(len(rows) * max(0.0, (prog - 0.35) / 0.65))
            for r_i in range(shown):
                yy = rows[r_i]
                layer.line([(sx0 + ((r_i * 7) % 20), yy), (sx1 - ((r_i * 11) % 20), yy + 10)],
                           fill=(*color, 42), width=2)
    for line in scaled:
        if drawn >= want:
            break
        part = [line[0]]
        for a, b in zip(line, line[1:]):
            seg = math.dist(a, b)
            if drawn + seg >= want:
                # aakhri hisse ko bhi chhota sa tukda bana kar dikhao (partial tick)
                left = want - drawn
                if left > 0.5 and seg > 0:
                    t = left / seg
                    part.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                drawn = want
                break
            drawn += seg
            part.append(b)
        if len(part) > 1:
            layer.line(part, fill=(*color, 236), width=width, joint="curve")
            layer.line([(x + 1.6, y + 1.4) for x, y in part], fill=(*color, 58), width=max(1, width // 3))
    return min(1.0, drawn / total)
