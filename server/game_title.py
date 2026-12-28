"""The first minute of a finished game: its name as lettering, and the picture that stands there while it loads.

    prepare(bevy_dir, project)      assets/title/: name.png, picture.jpg, title.json; drawn anew only when something changed
    lettering(name, theme, colours) the name of the game drawn in the manner of its look: stencilled, painted, gilded, carved...
    split(name)                     on which lines a name stands, so that it is as large as it can be

The host (title.rs) shows both. It draws the name in plain letters as before when there is no name.png, so nothing here can keep
a game from being built. Everything is made on this computer from the letters that lie in the packs of the look (hud_data.FONTS,
SIL Open Font License); nothing is downloaded and no picture is bought.

Pictures of the owner: one that is called "logo", "title" or "name" is the name itself and is used instead of our lettering. Any
other picture somebody brought along may show a game that is not theirs, so only pictures DEX has drawn stand behind the loading.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import game_face

FOLDER = "assets/title"
NAME, PICTURE, SHEET = "name.png", "picture.jpg", "title.json"
RECIPE = 2                      # raise it when the drawing changes: every game then gets new lettering
ROOM = (940, 300)               # design pixels (the screen is 1920 x 1080 of them) that the name may take
LARGEST, SMALLEST = 196, 44     # size of its letters
SHARP = 1.5                     # pixels of the file for one design pixel: sharp on a screen a good deal larger than 1080 lines
PICTURE_SIZE = (1920, 1080)
_NAME_WORDS = re.compile(r"(?i)\b(?:logos?|titles?|titelbild|title screen|lettering|word ?marks?|schriftz(?:ug|üge)|name of the game|game name)\b")
_BY_OWNER = "yours-"            # studio_chat: how the file of a picture begins that somebody brought along

# How letters are made, by look. small_caps: the first letter of a word is larger; lean: how far they lean to the right;
# worn: how much of the paint is gone; rough: how uneven the edges are; deep: how thick the letters are; relief: how round;
# glow: how much light they give off; cut: "stencil" bridges or one "slice" through all of them; rim: a light line at the edge.
MANNERS: dict[str, dict[str, Any]] = {
    "stamped": {"cut": "stencil", "worn": .22, "deep": 7, "relief": .35, "rim": .5, "outline": 5, "track": .03,
                "face": ("text+", "text", "line+")},
    "sliced": {"cut": "slice", "glow": .55, "relief": .12, "rim": .35, "outline": 4, "track": .05, "face": ("text+", "text", "accent+")},
    "lit": {"glow": .8, "relief": .10, "rim": .6, "outline": 4, "track": .06, "face": ("text+", "text+", "accent"), "horizon": .5},
    "painted": {"worn": .62, "rough": .5, "deep": 4, "outline": 5, "track": .02, "face": ("text", "text", "accent")},
    "gilded": {"small_caps": .80, "deep": 9, "relief": .85, "rim": .55, "outline": 5, "track": .02, "face": ("text", "accent", "line"),
               "horizon": .35},
    "fine": {"small_caps": .80, "glow": .35, "deep": 4, "relief": .55, "rim": .7, "outline": 4, "track": .035,
             "face": ("text+", "text", "line+")},
    "carved": {"deep": 10, "relief": .45, "rim": .35, "outline": 9, "track": .02, "face": ("panel+", "panel+", "panel"),
               "edge": "text", "side": "accent"},
    "forged": {"small_caps": .80, "worn": .30, "rough": .22, "deep": 8, "relief": .95, "rim": .3, "outline": 5, "track": .02,
               "face": ("text+", "line+", "line")},
    "scratched": {"small_caps": .82, "worn": .45, "rough": .4, "scratches": 1.0, "glow": .3, "outline": 4, "track": .04,
                  "face": ("text+", "text", "muted")},
    "printed": {"lean": .16, "deep": 13, "outline": 9, "track": .01, "face": ("text+", "text+", "text"), "side": "accent", "relief": .08},
    "plain": {"deep": 3, "relief": .10, "outline": 4, "track": .01, "face": ("text+", "text+", "text")},
}
BY_LOOK = {"military-combat": "stamped", "sci-fi-soldier": "sliced", "sci-fi-menus": "lit", "apocalypse": "painted",
           "fantasy-warrior": "gilded", "fantasy-menus": "fine", "fantasy-screens": "carved", "dark-fantasy": "forged",
           "dark-fantasy-menus": "scratched", "modern-menus": "printed", "neutral": "plain"}


class TitleError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Letters
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def _font_file(theme: str) -> bytes:
    """The strongest letters of a look."""
    import hud_art
    import hud_data

    with hud_art._LOCK, hud_art._Shelf() as shelf:
        for key in reversed(hud_art._theme(theme)["fonts"]):
            pack, name, *_rest = hud_data.FONTS[key]
            try:
                return shelf.read(pack, name)
            except hud_art.ArtError:
                continue
    raise TitleError("the letters of this look are not on this computer")


@lru_cache(maxsize=64)
def _font(data: bytes, size: int) -> Any:
    from PIL import ImageFont

    return ImageFont.truetype(io.BytesIO(data), size, layout_engine=ImageFont.Layout.BASIC)


def _knows(data: bytes, letters: Iterable[str]) -> bool:
    """The font has a picture of its own for every letter; what it does not have it shows as an empty box."""
    font = _font(data, 64)

    def seen(letter: str) -> tuple:
        mask = font.getmask(letter)
        return mask.size, bytes(mask)
    boxes = {seen("\U000f1234"), seen("\uffff")}
    return all(letter.isspace() or seen(letter) not in boxes for letter in set(letters))


def _pieces(line: str, size: float, small: float) -> list[tuple[str, float]]:
    """Every letter of a line with its size: with small capitals the first one of a word is larger."""
    if not small:
        return [(letter, size) for letter in line]
    out, first, all_small = [], True, line == line.lower()
    for letter in line:
        large = letter.isdigit() or first and letter.isalpha() and (all_small or letter.isupper())      # "of" stays small
        out.append((letter.upper() if len(letter.upper()) == 1 else letter, size if large else size * small))
        first = not letter.isalpha() and (first or letter.isspace() or letter in "-:&/")
    return out


def _run(data: bytes, line: str, size: float, manner: dict) -> tuple[list[tuple[str, float, float]], float]:
    """[(letter, its size, where it begins)], how wide the line is."""
    at, out, before = 0.0, [], None
    pieces = _pieces(line, size, float(manner.get("small_caps") or 0))
    for letter, large in pieces:
        font = _font(data, max(4, round(large)))
        wide = font.getlength(letter)
        if before and before[1] == large:                       # letters like A and V stand closer
            at += font.getlength(before[0] + letter) - font.getlength(before[0]) - wide
        out.append((letter, large, at))
        at += wide * (.82 if letter == " " else 1) + size * float(manner.get("track") or 0)
        before = (letter, large)
    return out, max(1.0, at - size * float(manner.get("track") or 0))


def _ways(words: list[str], most: int = 3) -> Iterable[list[str]]:
    """Every way to part a name into lines."""
    if len(words) > 9:              # nobody reads that on a title; keep the number of ways small
        words = [*words[:8], " ".join(words[8:])]
    count = len(words)
    for cuts in range(1 << (count - 1)):
        lines, now = [], [words[0]]
        for number in range(1, count):
            if cuts >> (number - 1) & 1:
                lines.append(" ".join(now))
                now = []
            now.append(words[number])
        lines.append(" ".join(now))
        if len(lines) <= most:
            yield lines


def split(name: str, data: bytes, manner: dict) -> list[tuple[str, float]]:
    """[(line, size of its letters)]: all lines are about as wide, and the smallest letters are as large as they can be."""
    words = name.split()
    if not words:
        raise TitleError("the game has no name")
    best: tuple[float, list[tuple[str, float]]] | None = None
    for lines in _ways(words):
        widths = [_run(data, line, 100, manner)[1] for line in lines]
        for wide in (ROOM[0], 860, 780, 700, 620, 540):
            sizes = [min(LARGEST if len(lines) == 1 else LARGEST * .92, 100 * wide / width) for width in widths]
            # Not one line three times as large as the other.
            sizes = [min(size, 1.55 * min(sizes)) for size in sizes]
            high = sum(sizes) * .74 + (len(lines) - 1) * .22 * min(sizes)
            if high > ROOM[1]:
                sizes = [size * ROOM[1] / high for size in sizes]
            uneven = 1 - min(size * width for size, width in zip(sizes, widths)) / max(size * width for size, width in zip(sizes, widths))
            letters = sum(len(line) for line in lines)
            mean = sum(size * len(line) for size, line in zip(sizes, lines)) / letters
            score = (min(sizes) + mean) / 2 * (1.0, .86, .72)[len(lines) - 1] * (1 - .35 * uneven)
            if best is None or score > best[0] + .01:
                best = (score, [(line, round(size, 1)) for line, size in zip(lines, sizes)])
    assert best is not None
    return best[1]


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def _rgb(text: str) -> tuple[float, float, float]:
    return tuple(int(text[at:at + 2], 16) / 255 for at in (1, 3, 5))        # type: ignore[return-value]


def _tone(colours: dict, name: str) -> Any:
    """"accent", or "accent+" for a lighter one."""
    import numpy as np

    colour = np.array(_rgb(colours[name.rstrip("+")]))
    return colour * .5 + .5 if name.endswith("+") else colour


def _blur(field: Any, radius: float) -> Any:
    """Softens a field of 0..1. Large radii are done on a smaller copy: nobody can tell, and it is many times as fast."""
    import numpy as np
    from PIL import Image, ImageFilter

    image = Image.fromarray((np.clip(field, 0, 1) * 65535).astype(np.uint16)).convert("F")
    less = max(1, int(radius // 6))
    small = image.resize((max(1, image.width // less), max(1, image.height // less)), Image.Resampling.BOX) if less > 1 else image
    pixels = np.asarray(small, dtype=np.float32) / 65535
    kernel_radius = radius / less
    out = _soft(_soft(pixels, kernel_radius, 0), kernel_radius, 1)
    if less > 1:
        out = np.asarray(Image.fromarray(out).resize(image.size, Image.Resampling.BICUBIC), dtype=np.float32)
    return np.clip(out, 0, 1)


def _soft(field: Any, radius: float, axis: int) -> Any:
    import numpy as np

    reach = max(1, math.ceil(radius * 2.5))
    weights = np.exp(-.5 * (np.arange(-reach, reach + 1) / max(radius, .3)) ** 2)
    weights /= weights.sum()
    room = [(0, 0), (0, 0)]
    room[axis] = (reach, reach)
    padded = np.pad(field, room)
    out = np.zeros_like(field)
    for number, weight in enumerate(weights):
        cut = slice(number, number + field.shape[axis])
        out += weight * (padded[cut] if axis == 0 else padded[:, cut])
    return out


def _shifted(field: Any, right: int, down: int) -> Any:
    import numpy as np

    out = np.zeros_like(field)
    high, wide = field.shape
    if abs(right) < wide and abs(down) < high:
        out[max(0, down):high + min(0, down), max(0, right):wide + min(0, right)] = \
            field[max(0, -down):high - max(0, down), max(0, -right):wide - max(0, right)]
    return out


def _thick(mask: Any, right: float, down: float) -> Any:
    """The side of letters that stand out of the picture: everything between them and their copy a little further on."""
    import numpy as np

    steps = max(1, round(max(abs(right), abs(down))))
    out, done = mask, 0
    while done < steps:
        more = min(done + 1, steps - done)
        out = np.maximum(out, _shifted(out, round(right * more / steps), round(down * more / steps)))
        done += more
    return out


def _wider(mask: Any, by: float) -> Any:
    """The same shape with a round border of so many pixels."""
    import numpy as np

    if by <= 0:
        return mask
    return np.maximum(mask, np.clip((_blur(mask, by * .62) - .035) / .055, 0, 1))


def _clouds(shape: tuple[int, int], size: float, dice: Any) -> Any:
    """Soft random spots of about this size, 0..1."""
    import numpy as np
    from PIL import Image

    high, wide = shape
    small = dice.random((max(2, round(high / size) + 2), max(2, round(wide / size) + 2)), dtype=np.float32)
    return np.clip(np.asarray(Image.fromarray(small).resize((wide, high), Image.Resampling.BICUBIC)), 0, 1)


def _written(data: bytes, rows: list[tuple[str, float]], manner: dict, scale: float, room: int) -> tuple[Any, list[tuple[float, float]]]:
    """The letters as one field of 0..1, and from where to where each line reaches down the picture."""
    import numpy as np
    from PIL import Image, ImageDraw

    runs = []
    for line, size in rows:
        run, wide = _run(data, line, size * scale, manner)
        tops, ends = [], []
        for letter, large, _ in run:
            if not letter.isspace():
                box = _font(data, max(4, round(large))).getbbox(letter, anchor="ls")
                tops.append(-box[1])
                ends.append(box[3])
        capital = -_font(data, max(4, round(size * scale))).getbbox("H", anchor="ls")[1]
        runs.append((run, wide, capital, max(tops, default=capital), max(ends, default=0), size * scale))
    lean = float(manner.get("lean") or 0)
    widest = max(wide for _, wide, *_ in runs)
    y, lines = float(room), []
    for number, (_, _, capital, over, _, size) in enumerate(runs):
        if number:
            before = runs[number - 1]
            # Room for the dots of an Ä under the tail of a g, and never less than a little.
            y += max(.17 * min(size, before[5]), before[4] + (over - capital) + .06 * size)
        else:
            y += over - capital
        lines.append((y, y + capital))
        y += capital
    high = math.ceil(y + runs[-1][4] + room)
    wide = math.ceil(widest + lean * high + 2 * room)
    paper = Image.new("L", (wide, high), 0)
    pen = ImageDraw.Draw(paper)
    for (run, long, _, _, _, size), (top, base) in zip(runs, lines):
        # Lines that are nearly as wide are made as wide: that is what makes a sign out of two lines.
        spread = (widest - long) / max(1, len(run) - 1) if long > widest * .86 else 0.0
        for number, (letter, large, at) in enumerate(run):
            pen.text((room + at + spread * number, base), letter, font=_font(data, max(4, round(large))), fill=255, anchor="ls")
        if manner.get("cut") == "stencil":
            for number, (letter, large, at) in enumerate(run):
                if letter in "ABDOPQR04689ÄÖÅ@":
                    box = _font(data, max(4, round(large))).getbbox(letter, anchor="ls")
                    middle, half = room + at + spread * number + (box[0] + box[2]) / 2, .022 * large
                    pen.rectangle((middle - half, top - .02 * size, middle + half, base + .03 * size), fill=0)
        if manner.get("cut") == "slice":
            middle = top + .56 * (base - top)
            pen.rectangle((0, middle, wide, middle + max(2, .030 * size)), fill=0)
    if lean:
        paper = paper.transform(paper.size, Image.Transform.AFFINE, (1, lean, -lean * (high - room), 0, 1, 0), Image.Resampling.BICUBIC)
    return np.asarray(paper, dtype=np.float32) / 255, lines


def lettering(name: str, theme: str, colours: dict[str, str]) -> tuple[Any, dict]:
    """(the picture with clear ground, {"size": design pixels, "ink": where the letters themselves stand in it, "lines": [..]})."""
    import numpy as np
    from PIL import Image

    import hud_art

    look = hud_art._theme(theme)
    colours = {**look["colors"], **{key: value for key, value in (colours or {}).items() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(value))}}
    manner = MANNERS[BY_LOOK.get(theme, "plain")]
    data = _font_file(theme)
    text = " ".join(name.split())
    if look["style"]["caps"]:
        text = text.upper()
    if not _knows(data, text + (text.upper() if manner.get("small_caps") else "")):
        raise TitleError(f"the letters of this look cannot write \"{name}\"")
    rows = split(text, data, manner)
    finer = 1.5                                         # drawn so much larger than the file: smooth edges
    scale = SHARP * finer
    room = round(34 * scale)
    mask, lines = _written(data, rows, manner, scale, room)
    high, wide = mask.shape
    dice = np.random.default_rng(int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big"))
    size = max(size for _, size in rows) * scale
    if rough := float(manner.get("rough") or 0):
        # Paint by hand and old iron have no straight edge.
        uneven = .6 * _clouds(mask.shape, size * .035, dice) + .4 * _clouds(mask.shape, size * .012, dice) - .5
        mask = np.clip((_blur(mask, size * .012) - .5 + uneven * rough * .55) * 7 + .5, 0, 1)
    whole = mask
    if worn := float(manner.get("worn") or 0):
        where = _clouds(mask.shape, size * .55, dice)
        chips = .55 * _clouds(mask.shape, size * .045, dice) + .45 * _clouds(mask.shape, size * .014, dice)
        gone = np.clip((chips - (1.02 - .42 * worn * (.45 + where))) * 16, 0, 1)
        mask = mask * (1 - gone * .92)
    if scratches := float(manner.get("scratches") or 0):
        lines_of = _clouds((max(2, high // 2), wide), 3.0, dice)
        streaks = np.asarray(Image.fromarray(lines_of).transform((wide, high), Image.Transform.AFFINE, (.05, .5, 0, .012, .5, 0), Image.Resampling.BILINEAR))
        mask = mask * (1 - scratches * .75 * np.clip((streaks - .70) * 9, 0, 1))

    # The face: three colours from the top of every line to its foot.
    down = np.zeros((high, 1), dtype=np.float32)
    rows_of = np.arange(high, dtype=np.float32)
    for number, (top, base) in enumerate(lines):
        begin = 0 if number == 0 else (lines[number - 1][1] + top) / 2
        part = rows_of >= begin
        down[part, 0] = np.clip((rows_of[part] - top) / max(1, base - top), 0, 1)
    above, middle, below = (_tone(colours, tone) for tone in manner["face"])
    split_at = float(manner.get("horizon") or .5)
    first = np.clip(down / split_at, 0, 1)[..., None]
    second = np.clip((down - split_at) / (1 - split_at), 0, 1)[..., None]
    face = above * (1 - first) + middle * first
    face = np.broadcast_to(face * (1 - second) + below * second, (high, wide, 3)).copy()
    if manner.get("horizon"):       # polished metal and lit glass show the horizon
        shine = np.exp(-((down - split_at) / .045) ** 2)[..., None]
        face = face + (1 - face) * shine * .55
    if relief := float(manner.get("relief") or 0):
        height = sum(weight * _blur(whole, size * radius) for weight, radius in ((.5, .010), (.3, .022), (.2, .045)))
        slope_y, slope_x = np.gradient(height * size * .16)
        light = np.clip(-(.45 * slope_x + .89 * slope_y) / np.sqrt(1 + slope_x ** 2 + slope_y ** 2), -1, 1)[..., None]
        face = np.where(light > 0, face + (1.06 - face) * light * relief, face * (1 + light * relief * .85))
    if worn:
        face = face * (.86 + .28 * _clouds(mask.shape, size * .3, dice)[..., None])
    if rim := float(manner.get("rim") or 0):
        inner = np.clip((_blur(whole, size * .008) - .62) * 5, 0, 1)
        edge = (whole * (1 - inner) * np.clip(1.15 - down, .15, 1))[..., None]
        face = face + (1 - face) * edge * rim
    face = np.clip(face, 0, 1)

    # Behind it: the side, a dark border that keeps it readable on every ground, light and shade.
    dark = np.minimum(_tone(colours, "panel"), _tone(colours, "text")) * .35
    edge_colour = _tone(colours, manner["edge"]) * .8 if manner.get("edge") else dark
    deep = float(manner.get("deep") or 0) * scale * size / (LARGEST * scale)
    side = _thick(whole, deep * (-.35 if manner.get("lean") else .28), deep) if deep else whole
    border = _wider(side, float(manner.get("outline") or 0) * scale * (.55 + .45 * size / (LARGEST * scale)))
    side_colour = _tone(colours, manner["side"]) * .82 if manner.get("side") else edge_colour * 1.0 + .10 * _tone(colours, "accent")
    out = np.zeros((high, wide, 4), dtype=np.float32)

    def lay(colour: Any, cover: Any) -> None:
        cover = cover[..., None]
        out[..., :3] = colour * cover + out[..., :3] * (1 - cover)
        out[..., 3:] = cover + out[..., 3:] * (1 - cover)
    lay(np.zeros(3), _blur(_shifted(border, 0, round(5 * scale)), 9 * scale) * .62)
    if glow := float(manner.get("glow") or 0):
        lay(_tone(colours, "accent"), np.clip(_blur(whole, 11 * scale) * .75 + _blur(whole, 4 * scale) * .35, 0, 1) * glow)
    lay(edge_colour, border * (.94 if not glow else .80))
    if deep:
        shade = np.broadcast_to(side_colour * (1.05 - .35 * down[..., None]), (high, wide, 3))
        lay(np.clip(shade, 0, 1), side)
    lay(face, mask)

    alpha = np.maximum(out[..., 3:], 1e-6)
    straight = np.concatenate([np.clip(out[..., :3] / alpha, 0, 1), np.clip(out[..., 3:], 0, 1)], axis=2)
    whole_picture = Image.fromarray((straight * 255 + .5).astype(np.uint8), "RGBA")
    picture = hud_art._resize(whole_picture, (round(wide / finer), round(high / finer)))
    box = _ink(np.asarray(picture.getchannel("A")), 6)
    ink = _ink(np.asarray(Image.fromarray((whole * 255).astype(np.uint8)).resize(picture.size)), 90)
    picture = picture.crop(box)
    place = [(ink[0] - box[0]) / SHARP, (ink[1] - box[1]) / SHARP, (ink[2] - ink[0]) / SHARP, (ink[3] - ink[1]) / SHARP]
    return picture, {"size": [round(part / SHARP, 1) for part in picture.size], "ink": [round(part, 1) for part in place],
                     "lines": [line for line, _ in rows], "letters": round(min(size for _, size in rows), 1), "manner": BY_LOOK.get(theme, "plain")}


def _ink(alpha: Any, least: int) -> tuple[int, int, int, int]:
    import numpy as np

    across, down = np.nonzero((alpha >= least).any(axis=0))[0], np.nonzero((alpha >= least).any(axis=1))[0]
    if not len(across) or not len(down):
        raise TitleError("nothing was drawn")
    return int(across[0]), int(down[0]), int(across[-1]) + 1, int(down[-1]) + 1


# ---------------------------------------------------------------------------
# A picture of the name that the owner has
# ---------------------------------------------------------------------------

def freed(picture: Any) -> Any | None:
    """The name without the paper it stands on; None when it stands on a photo and cannot be cut out."""
    import numpy as np
    from PIL import Image, ImageDraw

    picture = picture.convert("RGBA")
    picture.thumbnail((2400, 1400))
    pixels = np.asarray(picture, dtype=np.float32) / 255
    alpha = pixels[..., 3]
    if (alpha < .5).mean() < .05:                       # it has no clear ground of its own
        rim = np.concatenate([pixels[0, :, :3], pixels[-1, :, :3], pixels[:, 0, :3], pixels[:, -1, :3]])
        paper = np.median(rim, axis=0)
        if (np.abs(rim - paper).max(axis=1) < .07).mean() < .92:
            return None
        away = np.abs(pixels[..., :3] - paper).max(axis=2)
        # Only what is connected with the edge is paper: the white inside a letter O is, the white of an eye is not much.
        near = Image.fromarray(((away < .10) * 255).astype(np.uint8))
        frame = Image.new("L", (near.width + 2, near.height + 2), 255)
        frame.paste(near, (1, 1))
        ImageDraw.floodfill(frame, (0, 0), 128)
        outside = np.asarray(frame.crop((1, 1, near.width + 1, near.height + 1))) == 128
        reach = _blur(outside.astype(np.float32), 1.2)
        alpha = np.where(outside | (reach > .02), np.clip(away / .35, 0, 1), 1.0)
        colour = np.where(alpha[..., None] > .02, (pixels[..., :3] - paper * (1 - alpha[..., None])) / np.maximum(alpha[..., None], .02), pixels[..., :3])
        pixels = np.concatenate([np.clip(colour, 0, 1), alpha[..., None]], axis=2)
        picture = Image.fromarray((pixels * 255 + .5).astype(np.uint8), "RGBA")
    try:
        picture = picture.crop(_ink(np.asarray(picture.getchannel("A")), 24))
    except TitleError:
        return None
    if min(picture.size) < 24 or picture.width * 3 < picture.height * 2:
        return None                                     # a sign in a square, no name
    fit = min(ROOM[0] * SHARP / picture.width, ROOM[1] * SHARP / picture.height, 1.0 if max(picture.size) > 900 else 2.0)
    return picture.resize((max(1, round(picture.width * fit)), max(1, round(picture.height * fit))), Image.Resampling.LANCZOS)


def _shaded(picture: Any) -> Any:
    """A soft dark around it, so that dark letters can be read on a dark ground and light ones on a light one."""
    import numpy as np
    from PIL import Image

    room = round(26 * SHARP)
    wide = Image.new("RGBA", (picture.width + 2 * room, picture.height + 2 * room), (0, 0, 0, 0))
    wide.paste(picture, (room, room))
    pixels = np.asarray(wide, dtype=np.float32) / 255
    seen = pixels[..., 3] > .5
    bright = float((pixels[..., :3] @ np.array([.2126, .7152, .0722]))[seen].mean()) if seen.any() else 1.0
    shade = np.clip(_blur(pixels[..., 3], 8 * SHARP) * 1.1, 0, 1) * (.72 if bright > .32 else .85)
    ground = Image.new("RGBA", wide.size, (0, 0, 0, 255) if bright > .32 else (246, 242, 232, 255))
    ground.putalpha(Image.fromarray((shade * 255).astype(np.uint8)))
    ground.alpha_composite(wide)
    return ground


# ---------------------------------------------------------------------------
# The picture behind the loading
# ---------------------------------------------------------------------------

def _covering(picture: Any, size: tuple[int, int] = PICTURE_SIZE) -> Any:
    from PIL import Image

    picture = picture.convert("RGB")
    fit = max(size[0] / picture.width, size[1] / picture.height)
    large = picture.resize((max(size[0], round(picture.width * fit)), max(size[1], round(picture.height * fit))), Image.Resampling.LANCZOS)
    left, top = (large.width - size[0]) // 2, (large.height - size[1]) * 2 // 5
    return large.crop((left, top, left + size[0], top + size[1]))


def calm(theme: str, colours: dict[str, str], sign: Any, name: str) -> Any:
    """Without a picture: hills in the colours of the game, one behind the other, and over them the sun (or the moon) with its sign."""
    import colorsys

    import numpy as np
    from PIL import Image

    import hud_art

    look = hud_art._theme(theme)["colors"]
    colours = {**look, **{key: value for key, value in (colours or {}).items() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(value))}}
    day = sum(_rgb(colours["panel"])) > 1.8             # a look with light plates has a morning, the others an evening

    def shade(of: str, level: float, much: float = 1.0) -> Any:
        hue, _, strong = colorsys.rgb_to_hls(*_rgb(colours[of]))
        return np.array(colorsys.hls_to_rgb(hue, level, min(.62, max(.16, strong)) * much), dtype=np.float32)
    wide, high = PICTURE_SIZE
    dice = np.random.default_rng(int.from_bytes(hashlib.sha256(name.encode()).digest()[4:8], "big"))
    down = np.linspace(0, 1, high, dtype=np.float32)[:, None, None]
    land = "good" if day else "accent"
    if day:
        top, low, glow = shade("accent", .70, .55), shade("accent", .90, .9), shade("warn", .93)
    else:
        top, low, glow = shade("accent", .20), shade("accent", .60, .75), shade("accent", .84, .8)
    part = np.clip(down / .72, 0, 1) ** 1.1
    out = np.broadcast_to(top * (1 - part) + low * part, (high, wide, 3)).copy()
    x, y = np.meshgrid(np.arange(wide, dtype=np.float32), np.arange(high, dtype=np.float32))
    at, disc = (wide * .72, high * .36), high * .235
    away = np.hypot(x - at[0], y - at[1])
    out += (glow - out) * (np.exp(-(np.clip(away - disc, 0, None) / (high * .20)) ** 1.4) * .62)[..., None]
    inside = np.clip(disc - away + .5, 0, 1)
    face = glow * (1.02 - .10 * np.clip((y - at[1]) / disc * .5 + .5, 0, 1))[..., None]
    out += (face - out) * (inside * .96)[..., None]
    if sign is not None:
        side = disc * 1.22
        fit = side / max(sign.size)
        figure = sign.convert("RGBA").resize((max(1, round(sign.width * fit)), max(1, round(sign.height * fit))), Image.Resampling.LANCZOS)
        field = np.zeros((high, wide), dtype=np.float32)
        left, above = round(at[0] - figure.width / 2), round(at[1] - figure.height / 2)
        field[above:above + figure.height, left:left + figure.width] = np.asarray(figure.getchannel("A"), dtype=np.float32) / 255
        ink = shade("accent", .40, .9) if day else shade("accent", .25, .9)
        out += (ink - out) * (field * .92)[..., None]
    out *= (1.0 + .06 * (_clouds((high, wide), 260, dice) - .5))[..., None]
    for number, base in enumerate((.70, .77, .85, .94)):
        ridge = np.zeros(wide, dtype=np.float32)
        for size, tall in ((900, .13), (330, .045), (110, .010)):
            points = dice.random(wide // size + 4, dtype=np.float32)
            ridge += tall * np.interp(np.arange(wide) / size, np.arange(len(points)), points) * (1 - .14 * number)
        soft = np.hanning(161)
        ridge = np.convolve(np.pad(ridge, 80, mode="edge"), soft / soft.sum(), mode="valid")[:wide]
        line = (base - ridge) * high
        cover = np.clip(y - line[None, :], 0, 1)
        colour = shade(land, (.58 if day else .45) - .085 * number, .9)
        mist = np.exp(-np.clip(y - line[None, :], 0, None) / (high * .13)) * (.34 - .06 * number)
        ground = colour + (low - colour) * mist[..., None]
        out += (ground - out) * cover[..., None]
    out += (dice.random((high, wide, 1), dtype=np.float32) - .5) * .012        # no steps in the soft colours
    return Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8), "RGB")


def _quiet_below(picture: Any, side: float = .42) -> Any:
    """A little darker where the name, the tip and the line stand; the rest of the picture stays as it is."""
    import numpy as np
    from PIL import Image

    pixels = np.asarray(picture, dtype=np.float32) / 255
    high, wide = pixels.shape[:2]
    down, across = np.linspace(0, 1, high)[:, None], np.linspace(0, 1, wide)[None, :]
    dark = .62 * np.clip((down - .66) / .34, 0, 1) ** 1.3 + side * np.clip(1 - across / .72, 0, 1) ** 1.2
    return Image.fromarray((np.clip(pixels * (1 - np.clip(dark, 0, .80))[..., None], 0, 1) * 255 + .5).astype(np.uint8), "RGB")


# ---------------------------------------------------------------------------
# Which pictures there are
# ---------------------------------------------------------------------------

LIST = "docs/pictures/pictures.json"        # autobuild: [{"file", "title", "yours"}], the one that was liked most first


def pictures(project: dict) -> tuple[Path | None, Path | None]:
    """(the picture for the loading, the picture of the name): None where there is none."""
    directory = Path(project["directory"])
    try:
        rows = json.loads((directory / LIST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    rows = [row for row in rows if isinstance(row, dict) and row.get("file")] if isinstance(rows, list) else []
    known = [((directory / LIST).parent / Path(str(row["file"])).name, str(row.get("title") or ""), bool(row.get("yours"))) for row in rows]
    first = game_face._liked(project)
    if first and first not in [path for path, *_ in known]:
        known.append((first, "", first.name.startswith(_BY_OWNER)))
    known = [row for row in known if row[0].is_file()]
    name = next((path for path, title, yours in known if yours and _NAME_WORDS.search(title)), None)
    return next((path for path, _, yours in known if not yours), None), name


# ---------------------------------------------------------------------------
# Before the compiler
# ---------------------------------------------------------------------------

def shown_name(project: dict, screen: dict) -> str:
    """The name as it stands on the title: the owner may have written it there in another way than on the file."""
    page = game_face._part(game_face._part(screen, "screens"), "main_menu")
    return game_face._line(page.get("title"), 80) or game_face.card(project)["name"]


def prepare(bevy_dir: str | Path, project: dict) -> dict:
    """Writes assets/title. A game never fails over it: "problem" says why something is not there, and the host has a plain way."""
    from PIL import Image

    import hud_art

    folder = Path(bevy_dir) / FOLDER
    screen = game_face._json(Path(bevy_dir) / "assets" / "hud" / "hud.json")
    theme = str(screen.get("theme") or "") or hud_art.pick(game_face._part(game_face._part(project, "blueprint"), "x-game-template"))
    colours, name, maker = game_face._part(screen, "colors"), shown_name(project, screen), game_face.card(project)["maker"]
    behind, own = pictures(project)
    seen = [hashlib.sha256(path.read_bytes()).hexdigest() if path else "" for path in (behind, own)]
    mark = hashlib.sha256(json.dumps([RECIPE, name, maker, theme, colours, seen], sort_keys=True).encode()).hexdigest()
    old = game_face._json(folder / SHEET)
    if old.get("made_of") == mark and all((folder / str(old.get(key))).is_file() for key in ("name_file", "picture_file") if old.get(key)):
        return old
    done: dict[str, Any] = {"name": name, "maker": maker}
    problems = []
    try:
        letters, facts = None, {}
        if own:
            with Image.open(own) as image:
                letters = freed(image)
            if letters:
                letters, inner = _shaded(letters), letters.size
                edge = 26
                facts = {"size": [round(part / SHARP, 1) for part in letters.size], "manner": "their own",
                         "ink": [edge, edge, round(inner[0] / SHARP, 1), round(inner[1] / SHARP, 1)]}
        if not letters:
            letters, facts = lettering(name, theme, colours)
        out = io.BytesIO()
        letters.save(out, "PNG", optimize=True)
        game_face._put(folder / NAME, out.getvalue())
        done |= {"name_file": NAME, **facts}
    except Exception as exc:  # noqa: BLE001 - the host writes the name in plain letters then
        problems.append(f"the lettering: {type(exc).__name__}: {exc}")
        (folder / NAME).unlink(missing_ok=True)
    try:
        scene = None
        if behind:
            try:
                with Image.open(behind) as image:
                    scene = _covering(image)
            except (OSError, ValueError):
                scene = None
        done["liked"] = scene is not None
        if scene is None:
            with hud_art._LOCK, hud_art._Shelf() as shelf:
                sign = hud_art._white(shelf.picture(game_face._sign(theme, project)))
            scene = calm(theme, colours, sign.crop(hud_art._box([sign])), name)
        scene = _quiet_below(scene, .42 if done["liked"] else .16)
        out = io.BytesIO()
        scene.save(out, "JPEG", quality=90, optimize=True)
        game_face._put(folder / PICTURE, out.getvalue())
        done |= {"picture_file": PICTURE, "ground": "#" + "".join(f"{part:02x}" for part in scene.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)))}
    except Exception as exc:  # noqa: BLE001 - the host has a plain ground
        problems.append(f"the picture: {type(exc).__name__}: {exc}")
        (folder / PICTURE).unlink(missing_ok=True)
    done |= {"made_of": "" if problems else mark, **({"problem": "; ".join(problems)} if problems else {})}
    game_face._put(folder / SHEET, (json.dumps(done, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return done
