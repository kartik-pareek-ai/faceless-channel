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


# --------------------------------------------------------------------- icons
ICONS: dict[str, list[list[tuple[float, float]]]] = {
    "ship": [
        [(8, 60), (92, 60), (78, 78), (50, 88), (22, 78), (8, 60)],
        [(50, 60), (50, 12)],
        [(53, 18), (86, 56), (53, 56)],
        [(47, 30), (24, 56), (47, 56)],
        _wave(10, 90, 95, 2.2),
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
    "train": [
        [(14, 50), (14, 76), (84, 76), (84, 50)],
        [(20, 50), (20, 36), (44, 36), (44, 50)],
        [(66, 50), (66, 28), (76, 28), (76, 50)],
        _circle(28, 82, 7),
        _circle(56, 82, 7),
        _circle(76, 82, 7),
        [(6, 92), (94, 92)],
    ],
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
}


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
    "train": "train", "rail": "train", "railway": "train", "steam": "train",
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
    "village": "city", "capital": "city", "urban": "city", "crowd": "city",
    "lighthouse": "lighthouse", "tower": "lighthouse", "signal": "lighthouse",
    "factory": "factory", "mill": "factory", "industry": "factory", "machine": "factory",
    "work": "person", "worker": "person", "people": "person", "man": "person",
    "woman": "person", "child": "person", "family": "person", "life": "person",
    "who": "person", "person": "person", "leader": "person", "freedom fighter": "flag",
    "fire": "fire", "burnt": "fire", "destroyed": "fire", "war fire": "fire",
    "compass": "compass", "route": "compass", "direction": "compass", "journey": "compass",
    "explore": "compass", "explorer": "compass", "travel": "compass",
    "camel": "camel", "desert": "camel", "sand": "camel", "caravan": "camel",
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
    rng = rng or random.Random(7)
    prog = max(0.0, min(1.0, float(progress)))
    # ease-out, so the pencil starts quick and settles: reads smoother at 12 fps
    prog = 1 - (1 - prog) ** 1.8
    scaled = [_stretch(s, box, rng) for s in strokes]
    total = sum(length_of(s) for s in scaled) or 1.0
    want = total * prog
    drawn = 0.0
    for line in scaled:
        if drawn >= want:
            break
        part = [line[0]]
        for a, b in zip(line, line[1:]):
            drawn += math.dist(a, b)
            part.append(b)
            if drawn >= want:
                break
        if len(part) > 1:
            layer.line(part, fill=(*color, 236), width=width, joint="curve")
            layer.line([(x + 1.6, y + 1.4) for x, y in part], fill=(*color, 58), width=max(1, width // 3))
    return min(1.0, drawn / total)
