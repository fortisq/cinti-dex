"""The pictures of a tree: a sheet of twigs in four lights, and bark. Made from the twig photos
EZ-Tree brings along (MIT) and the ambientCG bark in it (CC0); painted ones are drawn here."""

from __future__ import annotations

import io
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SHEET = 1024
CELL = SHEET // 2
FINEST = 0.034  # the thinnest twig with rime, as a part of its picture
EDGE = 10  # pixels of nothing around each twig, so that no smaller copy shows its neighbour

# The colour of a leaf in the light, sRGB. A new season is one line here.
LEAVES = {
    "summer": (84, 103, 47), "spring": (108, 124, 56), "deep": (66, 90, 42), "olive": (104, 112, 62),
    "birch": (100, 118, 56), "pine": (76, 88, 52), "spruce": (60, 72, 46),
    "orange": (184, 98, 34), "red": (150, 52, 34), "gold": (204, 156, 44), "rust": (140, 82, 40),
    "brown": (106, 82, 62), "withered": (124, 110, 92), "straw": (206, 172, 92), "dark": (52, 61, 38), "dusty": (148, 142, 102), "palm": (92, 116, 50),
    "bare": (104, 90, 76), "frost": (204, 216, 232),
}
# Autumn as a photograph has it, for trees that are meant to look real. Painted ones keep the strong colours. A realistic game
# calms whatever is stronger than this by itself, but not always in time: one tree in a wood then shone like a signal.
AUTUMN = {"gold": (182, 150, 84), "orange": (166, 108, 66), "red": (136, 70, 54), "rust": (130, 90, 60)}
# How bright the four twigs of a sheet are: deep in the crown, half way, outside, in the sun.
LIGHTS = ((0.60, 0.64, 0.66), (0.80, 0.82, 0.80), (1.0, 1.0, 1.0), (1.14, 1.10, 0.92))
# Bark by what it looks like: (ambientCG number, colour, how much of its own colour stays).
BARKS = {
    "rough": ("Bark001", (112, 100, 86), 0.35), "furrowed": ("Bark002", (118, 104, 88), 0.5),
    "smooth": ("Bark003", (116, 108, 96), 0.4), "pine": ("Bark004", (132, 98, 74), 0.6),
    "dark": ("Bark014", (92, 76, 64), 0.5), "young": ("Bark007", (128, 120, 98), 0.6),
    "dead": ("Bark012", (142, 134, 122), 0.15), "grey": ("Bark012", (120, 112, 100), 0.35),
}


def _light(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def _spread(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Colour under the holes too: a leaf then has no pale or black rim at any distance."""
    seen = rgb * alpha[..., None]
    known, weight = seen.copy(), alpha.copy()
    size = rgb.shape[0]
    while size > 2:
        size //= 4
        down = lambda layer: np.asarray(Image.fromarray(layer.astype(np.float32)).resize((size, size), Image.BOX)  # noqa: E731
                                        .resize(rgb.shape[1::-1], Image.BILINEAR))
        colour = np.stack([down(seen[..., c]) for c in range(3)], -1)
        cover = down(alpha)
        open_ = np.clip(1.0 - weight, 0, 1)
        gain = open_ * np.minimum(1.0, cover * 8.0) / np.maximum(cover, 1e-5)
        known += colour * gain[..., None]
        weight += cover * gain
    return known / np.maximum(weight, 1e-4)[..., None]


@lru_cache(maxsize=None)
def twig(folder: str, name: str) -> tuple[np.ndarray, float, float]:
    """A twig cut to its size: (picture 0..1 with alpha, width by height, where its stem is)."""
    picture = Image.open(Path(folder) / "leaves" / f"{name}.png").convert("RGBA")
    solid = np.asarray(picture)[..., 3] > 40
    rows, columns = np.where(solid.any(1))[0], np.where(solid.any(0))[0]
    left, right, top, bottom = columns[0], columns[-1] + 1, rows[0], rows[-1] + 1
    foot = np.where(solid[bottom - 24:bottom].any(0))[0].mean()
    cut = picture.crop((left, top, right, bottom))
    inner = CELL - 2 * EDGE
    return (np.asarray(cut.resize((inner, inner), Image.LANCZOS), np.float32) / 255,
            (right - left) / (bottom - top), (foot - left) / (right - left))


def _branch(rgb: np.ndarray, alpha: np.ndarray, wide: float, stem: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """A whole branch full of small twigs in the place of one large twig. A tree seen from far away
    has few cards, and each of them is larger than a man: one twig on it has leaves like dinner plates."""
    luck, big = np.random.default_rng(seed + 90), 2
    side = alpha.shape[0]
    one = Image.fromarray((np.clip(np.dstack([rgb, alpha]), 0, 1) * 255).astype(np.uint8), "RGBA")
    room = side * big
    rows = np.linspace(0, 1, 6)
    bend = luck.uniform(-0.05, 0.05)
    whole = Image.new("RGBA", (room, room), (0, 0, 0, 0))
    wood = tuple(int(v) for v in np.clip(np.median(rgb[alpha > 0.5], 0) * 255 * 0.45, 0, 255))
    middle = lambda up: np.array([0.5 + bend * math.sin(up * 3.0), 1.0 - 0.80 * up])  # noqa: E731
    draw = ImageDraw.Draw(whole)
    for low, high in zip(rows, rows[1:]):
        draw.line([tuple(middle(low) * room), tuple(middle(high) * room)], fill=(*wood, 255), width=round(room * 0.012 * (1.15 - low)))
    many = 15
    for number in range(many):
        up = 0.04 + 0.96 * number / (many - 1)
        last = number == many - 1
        # Longest in the lower middle, short at the tip, and never beyond the picture.
        tall = 0.19 if last else (0.40 - 0.17 * up) * luck.uniform(0.88, 1.10)
        lean = 0.0 if last else (-1) ** number * luck.uniform(0.75, 1.30) * (1.05 - 0.45 * up)
        foot = middle(up)
        high = round(tall * room)
        small = one.resize((max(2, round(high * wide)), high), Image.LANCZOS)
        tone = luck.uniform(0.80, 1.14)
        small = Image.merge("RGBA", [layer.point(lambda v, tone=tone: min(255, int(v * tone))) for layer in small.split()[:3]] + [small.split()[3]])
        square = Image.new("RGBA", (high * 2, high * 2), (0, 0, 0, 0))
        square.paste(small, (round(high - stem * small.width), 0))  # its foot in the middle
        square = square.rotate(-math.degrees(lean), Image.BICUBIC)
        layer = Image.new("RGBA", (room, room), (0, 0, 0, 0))
        layer.paste(square, (round(foot[0] * room - high), round(foot[1] * room - high)))
        whole = Image.alpha_composite(whole, layer)
    done = np.asarray(whole.resize((side, side), Image.LANCZOS), np.float32) / 255
    return done[..., :3], done[..., 3]


def leaf_sheet(folder: str, name: str, season: str, snow: float = 0.0, branch: bool = False) -> tuple[Image.Image, float, float]:
    """Four times the same twig, from the shade to the sun: (sheet, width by height, stem).
    `branch`: four branches full of small twigs instead."""
    if name == "twigs":
        return twig_sheet()
    if name.startswith("painted"):
        return painted_sheet(name, season, snow)
    source, wide, stem = twig(folder, name)
    rgb, alpha = source[..., :3], source[..., 3]
    light = _light(rgb)
    leaf = alpha > 0.5
    usual = float(np.median(light[leaf]))
    own = rgb / np.maximum(light[..., None], 0.02)
    own = own / np.median(own[leaf], 0)
    colour = np.array(AUTUMN.get(season) or LEAVES[season]) / 255
    detail = np.clip(light / usual, 0.25, 1.9) ** 0.85
    base = colour * detail[..., None] * np.clip(own, 0.5, 1.7) ** 0.45
    sheet = np.zeros((SHEET, SHEET, 4), np.float32)
    for number, bright in enumerate(LIGHTS):
        side, cover = base * np.array(bright), alpha
        if branch:
            side, cover = _branch(side, alpha, wide, stem, number)
        if snow:
            side = _snowed(side, cover, snow * (0.35, 0.75, 1.0, 1.2)[number], number)
        whole = np.zeros((CELL, CELL, 4), np.float32)
        whole[EDGE:-EDGE, EDGE:-EDGE, :3], whole[EDGE:-EDGE, EDGE:-EDGE, 3] = side, cover
        whole[..., :3] = _spread(whole[..., :3], whole[..., 3])
        y, x = divmod(number, 2)
        sheet[y * CELL:(y + 1) * CELL, x * CELL:(x + 1) * CELL] = whole
    done = Image.fromarray((np.clip(sheet, 0, 1) * 255).astype(np.uint8), "RGBA")
    return (done, 0.95, 0.5) if branch else (done, wide, stem)


def _snowed(rgb: np.ndarray, alpha: np.ndarray, much: float, seed: int) -> np.ndarray:
    """Snow lies on the upper side of every needle and leaf, in lumps."""
    above = np.zeros_like(alpha)
    for step in (3, 6, 10, 15):
        above += np.roll(alpha, step, 0) / 4
    rim = np.clip(1.25 - above, 0, 1)
    rough = np.random.default_rng(seed + 5).random((40, 40)).astype(np.float32)
    lumps = np.asarray(Image.fromarray(rough).resize(alpha.shape[::-1], Image.BICUBIC))
    white = np.clip(much * (0.55 * rim + 1.25 * lumps) - 0.18, 0, 0.96)[..., None]
    shade = 0.86 + 0.14 * np.clip(_light(rgb)[..., None] * 3, 0, 1)
    return rgb * (1 - white) + np.array([0.80, 0.84, 0.90]) * shade * white


def painted_sheet(name: str, season: str, snow: float) -> tuple[Image.Image, float, float]:
    """A calm bunch of plain leaves in a few flat tones, as a brush would set them."""
    needles = name.endswith("needles")
    colour = np.array(LEAVES[season], float)
    sheet = Image.new("RGBA", (SHEET, SHEET))
    big = 2
    for number, bright in enumerate(LIGHTS):
        luck = np.random.default_rng(31 + number)
        cell = Image.new("RGBA", (CELL * big, CELL * big), tuple(int(v) for v in np.clip(colour * bright, 0, 255)) + (0,))
        draw = ImageDraw.Draw(cell)
        inner = (CELL - 2 * EDGE) * big
        count = 46 if needles else 40
        for step in range(count):
            part = step / (count - 1)
            up = 0.10 + 0.72 * part + luck.uniform(-0.03, 0.03)
            side = (-1) ** step
            out = (0.40 * math.sin(math.pi * min(1.0, 0.18 + 0.82 * (1 - part))) + 0.05) * luck.uniform(0.15, 0.95)
            x, y = 0.5 + side * out, 1.0 - up
            lean = side * (0.35 + 1.0 * (1 - part)) * luck.uniform(0.6, 1.2)
            long, broad = (0.21, 0.034) if needles else (0.20, 0.085)
            long, broad = long * luck.uniform(0.8, 1.15), broad * luck.uniform(0.85, 1.15)
            tone = luck.choice([0.80, 0.92, 1.0, 1.12], p=[0.25, 0.3, 0.3, 0.15])
            fill = np.clip(colour * bright * tone, 0, 255)
            if snow and luck.random() < snow * (0.3, 0.55, 0.75, 0.9)[number]:
                fill = np.array([222, 230, 240]) * (0.86 + 0.05 * number)
            ahead, across = np.array([math.sin(lean), -math.cos(lean)]), np.array([math.cos(lean), math.sin(lean)])
            line = [(0, 0), (0.25, 0.8), (0.5, 1.0), (0.78, 0.62), (1, 0), (0.78, -0.62), (0.5, -1.0), (0.25, -0.8)]
            points = [(np.array([x, y]) + ahead * (a - 0.35) * long + across * b * broad) * inner + EDGE * big for a, b in line]
            draw.polygon([tuple(point) for point in points], fill=(*(int(v) for v in fill), 255))
        done = np.asarray(cell.resize((CELL, CELL), Image.LANCZOS), np.float32) / 255
        rgb = _spread(done[..., :3], done[..., 3])
        whole = np.dstack([rgb, done[..., 3]])
        y, x = divmod(number, 2)
        sheet.paste(Image.fromarray((np.clip(whole, 0, 1) * 255).astype(np.uint8), "RGBA"), (x * CELL, y * CELL))
    return sheet, 0.95, 0.5


def twig_sheet() -> tuple[Image.Image, float, float]:
    """Twigs with rime on them, white before dark ones. (Twigs without rime are shapes, see
    shape.sprays.) Few and thick: a card is thirty pixels wide on the screen, and whatever is finer
    than one of them runs together there, the twigs with the holes between them, to grey paper."""
    big = 3
    sheet = Image.new("RGBA", (SHEET, SHEET))
    for number, bright in enumerate(LIGHTS):
        luck = np.random.default_rng(71 + number)
        # Before snow a tree in hoarfrost is nearly as white as the snow. Darker, it looks like ash.
        wood = np.array([112, 111, 115], float) * (0.76 + 0.10 * number)
        rime = np.array([216, 223, 232], float) + np.array([10, 9, 7]) * number
        inner, off = (CELL - 2 * EDGE) * big, EDGE * big

        def twigs(ways: tuple, long: float) -> list:
            lines = []

            def grow(at, way, long, level):
                steps = (7, 4, 3)[level]
                for step in range(steps):
                    way += luck.normal(0, 0.13) - 0.05 * way * (level == 0)
                    next_ = at + np.array([math.sin(way), -math.cos(way)]) * long / steps
                    lines.append((at, next_, FINEST * ((1.45, 1.15, 1.0)[level] - 0.25 * step / steps)))
                    at = next_
                    if level < 2 and step < steps - 1:
                        hand = (-1) ** step if level == 0 else luck.choice([-1, 1])
                        grow(at, way + hand * luck.uniform(0.65, 1.05), long * luck.uniform(0.42, 0.60) * (1 - 0.07 * step), level + 1)
            for way in ways:
                grow(np.array([0.5, 1.0]), way + luck.uniform(-0.05, 0.05), long, 0)
            # However it grew, it fills its cell and nothing is cut off; its foot stays where it is.
            ends = np.array([end for a, b, _ in lines for end in (a, b)]) - [0.5, 1.0]
            room = np.array([0.47 / np.abs(ends[:, 0]).max(), 0.96 / -ends[:, 1].min()])
            return [((a - [0.5, 1.0]) * room + [0.5, 1.0], (b - [0.5, 1.0]) * room + [0.5, 1.0], thick) for a, b, thick in lines]

        cell = Image.new("RGBA", (CELL * big, CELL * big), (*(int(v) for v in wood), 0))
        draw = ImageDraw.Draw(cell)

        def line(a, b, wide, tone):
            draw.line([tuple(a), tuple(b)], fill=(*(int(v) for v in np.clip(tone, 0, 246)), 255), width=round(wide))
            for end in (a, b):
                draw.ellipse([*(end - wide / 2), *(end + wide / 2)], fill=(*(int(v) for v in np.clip(tone, 0, 246)), 255))
        for a, b, thick in twigs((-0.42, 0.40), 0.72):
            line(a * inner + off, b * inner + off, thick * inner * 0.8, (wood + 0.45 * (rime - wood)) * sum(bright) / 3 * luck.uniform(0.85, 1.1))
        # The rime sits on the upper side, dark wood looks out below it.
        front = [(a * inner + off, b * inner + off, thick * inner) for a, b, thick in twigs((0.0,), 0.80)]
        for foot, tip, wide in front:
            line(foot + [0, wide * 0.30], tip + [0, wide * 0.30], wide * 0.8, wood * 0.8)
        for foot, tip, wide in front:
            line(foot - [0, wide * 0.14], tip - [0, wide * 0.14], wide * 0.82, rime)
            for _ in range(26):
                # It is made of needles, no two of them alike.
                spot = foot + (tip - foot) * luck.random() + luck.normal(0, wide * 0.20, 2) - [0, wide * 0.18]
                line(spot, spot + luck.normal(0, wide * 0.16, 2), wide * luck.uniform(0.10, 0.26), rime * luck.uniform(0.72, 1.14))
        done = np.asarray(cell.resize((CELL, CELL), Image.LANCZOS), np.float32) / 255
        whole = np.dstack([_spread(done[..., :3], done[..., 3]), done[..., 3]])
        whole[[*range(EDGE // 2), *range(CELL - EDGE // 2, CELL)], :, 3] = 0
        whole[:, [*range(EDGE // 2), *range(CELL - EDGE // 2, CELL)], 3] = 0
        y, x = divmod(number, 2)
        sheet.paste(Image.fromarray((np.clip(whole, 0, 1) * 255).astype(np.uint8), "RGBA"), (x * CELL, y * CELL))
    return sheet, 0.95, 0.5


FRONDS = 4  # strips of the sheet: in the shade, half way, in the sun, dry


def frond_sheet(season: str, painted: bool) -> Image.Image:
    """Half a palm frond four times: its rib at the upper edge, the leaflets hanging from it."""
    big, tall = 3, SHEET // FRONDS
    sheet = Image.new("RGBA", (SHEET, SHEET))
    for number, bright in enumerate((LIGHTS[0], LIGHTS[2], LIGHTS[3], (1.0, 1.0, 1.0))):
        luck = np.random.default_rng(17 + number)
        colour = np.array(LEAVES["straw"] if number == 3 else LEAVES[season], float) * (0.72 if number == 3 else 1.0) * np.array(bright)
        strip = Image.new("RGBA", (SHEET * big, tall * big), (*(int(v) for v in np.clip(colour, 0, 255)), 0))
        draw = ImageDraw.Draw(strip)
        size = np.array([SHEET * big, (tall - EDGE) * big])
        count = 34 if painted else 62
        for step in range(count):
            part = step / (count - 1)
            along = 0.10 + 0.86 * part + luck.uniform(-0.004, 0.004)
            long = 0.92 * min(1.0, 0.30 + 2.6 * part) * (1 - part ** 3 * 0.72) * luck.uniform(0.86, 1.04)
            lean = (0.10 + 0.10 * part) * luck.uniform(0.75, 1.2)  # how far the tip runs ahead
            broad = (0.0125 if painted else 0.0066) * luck.uniform(0.85, 1.15) * (1 - 0.35 * part)
            tone = np.clip(colour * luck.choice([0.78, 0.92, 1.0, 1.12]), 0, 255)
            foot, tip = np.array([along, 0.0]), np.array([min(along + lean * long, 0.995), long])
            middle = foot + (tip - foot) * 0.45 + np.array([0.006, 0.0])
            side = np.array([broad, 0.0])
            corners = [foot - side * 0.6, middle - side, tip, middle + side, foot + side * 0.6]
            draw.polygon([tuple(corner * size) for corner in corners], fill=(*(int(v) for v in tone), 255))
            if not painted:  # the fold in the middle of each leaflet
                draw.line([tuple(foot * size), tuple(middle * size), tuple(tip * size)], fill=(*(int(v) for v in np.clip(tone * 1.22, 0, 255)), 255), width=big)
        rib = np.clip(np.array([150, 142, 84]) * np.array(bright) * (0.8 if number == 3 else 1.0), 0, 255)
        draw.polygon([(0, 0), (SHEET * big, 0), (SHEET * big * 0.99, big), (0, 15 * big)], fill=(*(int(v) for v in rib), 255))
        done = np.asarray(strip.resize((SHEET, tall), Image.LANCZOS), np.float32) / 255
        seen, cover = done[..., :3] * done[..., 3:], done[..., 3]
        blur = lambda layer: np.asarray(Image.fromarray((np.clip(layer, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9)), np.float32) / 255  # noqa: E731
        around = np.stack([blur(seen[..., c]) for c in range(3)], -1) / np.maximum(blur(cover), 0.02)[..., None]
        rgb = np.where(cover[..., None] > 0.5, done[..., :3], np.where(blur(cover)[..., None] > 0.03, around, done[..., :3]))
        whole = np.dstack([rgb, cover])
        sheet.paste(Image.fromarray((np.clip(whole, 0, 1) * 255).astype(np.uint8), "RGBA"), (0, number * tall))
    return sheet


def _bark_photo(folder: str, number: str, part: str, size: tuple[int, int]) -> np.ndarray:
    path = Path(folder) / "bark" / f"{number}_1K-JPG" / f"{number}_1K-JPG_{part}.jpg"
    return np.asarray(Image.open(path).convert("RGB").resize(size, Image.LANCZOS), np.float32) / 255


def bark(folder: str, name: str, painted: bool = False) -> tuple[Image.Image, Image.Image, float]:
    """(colour, bumps, height by width of one tile)."""
    if name == "birch":
        return _birch(folder, painted)
    if name == "rimed":
        return _rimed(folder, painted)
    if name == "palm":
        return _palm(folder, painted)
    number, colour, own = BARKS[name]
    photo = Image.open(Path(folder) / "bark" / f"{number}_1K-JPG" / f"{number}_1K-JPG_Color.jpg")
    tall = photo.height / photo.width
    size = (512, int(512 * tall))
    rgb = _bark_photo(folder, number, "Color", size)
    light = _light(rgb)
    grey = np.array(colour) / 255 * np.clip(light / light.mean(), 0.2, 2.0)[..., None]
    tinted = rgb * (np.array(colour) / 255 / rgb.mean((0, 1)))
    done = grey * (1 - own) + tinted * own
    if painted:
        done = _calm(done)
    bumps = _bark_photo(folder, number, "NormalGL", size)
    return _picture(done), _picture(bumps), tall


def _calm(rgb: np.ndarray) -> np.ndarray:
    """Photo to brush: large quiet patches with the light and dark of the photo."""
    picture = _picture(rgb)
    for _ in range(3):
        picture = picture.filter(ImageFilter.MedianFilter(13))
    calm = np.asarray(picture, np.float32) / 255
    middle = calm.mean((0, 1))
    return middle + (np.round((calm - middle) * 14) / 14) * 0.9


def _birch(folder: str, painted: bool) -> tuple[Image.Image, Image.Image, float]:
    """White bark with its dark marks on the left half, thin brown twigs on the right."""
    size = (512, 1024)
    photo = _bark_photo(folder, "Bark007", "Color", size)
    light = _light(photo)
    white = np.array([0.80, 0.78, 0.73]) * (1 + 0.55 * (light / light.mean() - 1))[..., None]
    luck = np.random.default_rng(9)
    marks = Image.new("L", size, 0)
    draw = ImageDraw.Draw(marks)
    for _ in range(260):
        x, y = luck.integers(0, size[0]), luck.integers(0, size[1])
        long, thick = int(luck.gamma(2.0, 16)) + 8, int(luck.integers(1, 4))
        for dx in (0, -size[0]):
            draw.ellipse((x + dx, y, x + dx + long, y + thick), fill=int(luck.integers(110, 230)))
    for _ in range(7):  # where a twig fell off: a dark brow
        x, y, wide = luck.integers(0, size[0]), luck.integers(30, size[1] - 60), luck.integers(40, 95)
        for dx in (0, -size[0]):
            draw.polygon([(x + dx, y + 26), (x + dx + wide // 2, y), (x + dx + wide, y + 26), (x + dx + wide // 2, y + 13)], fill=235)
    dark = np.asarray(marks.filter(ImageFilter.GaussianBlur(1.1)), np.float32)[..., None] / 255
    trunk = white * (1 - dark) + np.array([0.17, 0.14, 0.12]) * dark
    brown = _bark_photo(folder, "Bark003", "Color", size)
    twigs = np.array([0.30, 0.23, 0.18]) * np.clip(_light(brown) / _light(brown).mean(), 0.4, 1.6)[..., None]
    if painted:
        trunk, twigs = _calm(trunk) * 0.75 + trunk * 0.25, _calm(twigs)
    done, bumps = np.concatenate([trunk, twigs], 1), np.concatenate(
        [_bark_photo(folder, number, "NormalGL", size) for number in ("Bark007", "Bark003")], 1)
    # One tile is as wide as one half.
    return _picture(done).resize((1024, 1024), Image.LANCZOS), _picture(bumps).resize((512, 512), Image.LANCZOS), 2.0


def _rimed(folder: str, painted: bool) -> tuple[Image.Image, Image.Image, float]:
    """Dark bark with a little rime on the left half, twigs white with it on the right."""
    size, luck = (512, 1024), np.random.default_rng(3)
    grain = _light(_bark_photo(folder, "Bark001", "Color", size))
    grain = np.clip(grain / grain.mean(), 0.3, 1.9)[..., None]
    halves = []
    for wood, much in (((0.27, 0.245, 0.225), 0.30), ((0.25, 0.23, 0.22), 0.86)):
        rough = Image.fromarray(luck.random((90, 45)).astype(np.float32)).resize(size, Image.BICUBIC)
        white = np.clip((np.asarray(rough) - 1 + much) * 2.6 + 0.25 * (grain[..., 0] - 1), 0, 0.94)[..., None]
        halves.append(np.array(wood) * grain * (1 - white) + np.array([0.84, 0.88, 0.93]) * (0.8 + 0.2 * grain) * white)
    done = np.concatenate(halves, 1)
    if painted:
        done = _calm(done)
    bumps = np.concatenate([_bark_photo(folder, "Bark001", "NormalGL", size)] * 2, 1)
    return _picture(done).resize((1024, 1024), Image.LANCZOS), _picture(bumps).resize((512, 512), Image.LANCZOS), 2.0


def _palm(folder: str, painted: bool) -> tuple[Image.Image, Image.Image, float]:
    """The scars of old fronds, row above row, each a scale with a torn upper edge."""
    size = 512
    grain = _light(_bark_photo(folder, "Bark012", "Color", (size, size)))
    grain = np.clip(grain / grain.mean(), 0.45, 1.6)
    rows, wide, big = 8, 5, 2
    height = np.zeros((size, size))
    up = 1 - (np.arange(size) + 0.5) / size
    for row in range(rows + 1, -2, -1):  # an older one below stands before the younger one above it
        for at in range(-1, wide + 1):
            twin = np.random.default_rng((row % rows) * 31 + at % wide)  # the picture goes on around the trunk
            middle, foot = (at + 0.5 + 0.5 * (row % rows % 2)) / wide, row / rows
            left, right = 0.47 + twin.uniform(-0.05, 0.05), 0.47 + twin.uniform(-0.05, 0.05)
            line = [(0, -0.55), (right, 0.15), (right * 0.72, 0.62 + twin.uniform(-0.08, 0.08)), (0.1, 0.74 + twin.uniform(-0.08, 0.06)),
                    (-left * 0.72, 0.62 + twin.uniform(-0.08, 0.08)), (-left, 0.15)]
            scar = Image.new("L", (size * big, size * big))
            ImageDraw.Draw(scar).polygon([((middle + a / wide) * size * big, (1 - foot - b / rows) * size * big) for a, b in line], fill=255)
            scar = np.asarray(scar.resize((size, size), Image.BILINEAR), np.float32) / 255
            soft = np.asarray(Image.fromarray((scar * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)), np.float32) / 255
            rise = np.clip(0.42 + ((up - foot) * rows + 0.55) * 0.42, 0, 1)[:, None] * np.clip(soft * 1.5 - 0.35, 0.12, 1)
            height = height * (1 - scar) + rise * scar
    height = height * (0.86 + 0.14 * grain)
    done = np.array([0.50, 0.42, 0.33]) * (0.26 + 1.05 * height[..., None]) * (0.7 + 0.3 * grain[..., None])
    slope_y, slope_x = np.gradient(height * 14)
    normal = np.dstack([-slope_x, slope_y, np.ones_like(height)])
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    if painted:
        done = _calm(done)
    return _picture(done), _picture(normal * 0.5 + 0.5), 1.0


def _picture(rgb: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB")


def packed(picture: Image.Image, kind: str) -> bytes:
    out = io.BytesIO()
    if kind == "jpg":
        picture.convert("RGB").save(out, "JPEG", quality=86, optimize=True)
    else:
        picture.save(out, "PNG", optimize=True)
    return out.getvalue()


# -- plain colours for low-poly trees -----------------------------------------------------------

SHADES = 8


def palette(leaf: tuple, wood: tuple, snow: bool) -> Image.Image:
    """Two rows of flat colours: leaves from shade to sun, wood from shade to sun."""
    picture = Image.new("RGB", (SHADES * 16, 32))
    draw = ImageDraw.Draw(picture)
    for shade in range(SHADES):
        part = shade / (SHADES - 1)
        for row, colour in enumerate((leaf, wood)):
            bright = 0.66 + 0.50 * part
            rgb = np.array(colour) * bright * np.array([0.96 + 0.08 * part, 1.0, 1.04 - 0.16 * part])
            if snow and row == 0 and shade >= 5:  # shape.SNOW
                rgb = np.array([226, 233, 242]) * (0.92 + 0.04 * (shade - 5))
            draw.rectangle((shade * 16, row * 16, shade * 16 + 15, row * 16 + 15),
                           fill=tuple(int(v) for v in np.clip(rgb, 0, 255)))
    return picture
