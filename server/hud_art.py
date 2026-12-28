"""The art of a game's screen: which look fits, which sign means what, and the finished files.

themes()                        every look, with the kind of games it is for
pick(template)                  the look for one game; the same game always gets the same
icon(theme, name)               which picture shows this plain word ("missile", "Main tank"), or None
icon_names(theme)               the plain words that have a picture
install(theme, spec, folder)    writes what one hud.json needs: theme.json, parts/, icons/, fonts/, CREDITS.txt

The pictures come from the owner's Synty INTERFACE packs (zips, only read) and from drawings in hud_data.
Without the packs everything is drawn here, so a game always gets a screen.
How the files are used by the host: HUD_API.md, section 3.
"""

from __future__ import annotations

import functools
import io
import json
import math
import os
import re
import threading
import zipfile
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw

import config
import hud_data

SCHEMA = "dex-hud-theme/1"
NEUTRAL = "neutral"
MOST_PIXELS = 512           # no picture that goes into a game is larger
ICON_PIXELS = 256
SLOT_WIDE = 88              # how wide the host draws an ability, in design pixels
RETICLE_WIDE = 48           # and the square of a reticle
_BIGGEST_FILE = 48 * 1024 * 1024
_BIGGEST_SIDE = 4096
_PAIRS = ("panel", "ability", "slot", "button")
_LOCK = threading.RLock()


class ArtError(ValueError):
    """Something is wrong with the art. The text is a plain sentence."""


# ---------------------------------------------------------------------------
# The packs on the disk
# ---------------------------------------------------------------------------

def _pack_zip(pack: str) -> Path | None:
    folder = Path(config.USB_ROOT) / "Synty" / hud_data.PACKS[pack][0]
    try:
        found = [p for p in folder.glob("*.zip")
                 if re.search(r"source_?(sprites|files)", p.name, re.I) and not re.search("unity|unreal", p.name, re.I)]
    except OSError:
        return None
    return max(found, key=lambda p: p.name.lower(), default=None)


@functools.lru_cache(maxsize=32)
def _listing(path: str, _changed: int) -> dict[str, str]:
    """File name -> member of the zip. Where a name is there twice, the first folder wins."""
    names: dict[str, str] = {}
    try:
        with zipfile.ZipFile(path) as box:
            for member in sorted(box.namelist()):
                if not member.endswith("/"):
                    names.setdefault(member.rsplit("/", 1)[-1], member)
                    names.setdefault("/".join(member.rsplit("/", 2)[-2:]), member)
    except (OSError, zipfile.BadZipFile):
        return {}
    return names


def _names(pack: str) -> dict[str, str]:
    path = _pack_zip(pack)
    try:
        return _listing(str(path), path.stat().st_mtime_ns) if path else {}
    except OSError:
        return {}


def _file_name(source: str) -> tuple[str, str]:
    """"mil:Map_Tank_01" -> ("mil", "ICON_MilitaryCombat_Map_Tank_01_Clean.png")"""
    pack, short = source.split(":", 1)
    if re.match(r"(ICON_SM|SPR|ICON_Map_HUD)_", short):
        return pack, short + ".png"
    return pack, hud_data.PACKS[pack][2].format(short) + ".png"


def _there(source: str) -> bool:
    if source.startswith("own:"):
        return source[4:] in _drawings()
    pack, name = _file_name(source)
    return name in _names(pack)


class _Shelf:
    """Keeps the zips open while one theme is made."""

    def __init__(self) -> None:
        self.boxes: dict[str, zipfile.ZipFile] = {}
        self.used: set[str] = set()

    def __enter__(self) -> "_Shelf":
        return self

    def __exit__(self, *_exc: object) -> None:
        for box in self.boxes.values():
            box.close()

    def read(self, pack: str, name: str) -> bytes:
        member = _names(pack).get(name)
        path = _pack_zip(pack)
        if path is None:
            raise ArtError(f"The art pack \"{hud_data.PACKS[pack][1]}\" is not on this computer.")
        if member is None:
            raise ArtError(f"The pack {hud_data.PACKS[pack][1]} has no file {name}.")
        try:
            if pack not in self.boxes:
                self.boxes[pack] = zipfile.ZipFile(path)
            if self.boxes[pack].getinfo(member).file_size > _BIGGEST_FILE:
                raise ArtError(f"{name} is too large to be a picture for a screen.")
            data = self.boxes[pack].read(member)
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise ArtError(f"{name} cannot be read from its pack.") from exc
        self.used.add(pack)
        return data

    def picture(self, source: str) -> Image.Image:
        if source.startswith("own:"):
            return _draw(source[4:])
        pack, name = _file_name(source)
        data = self.read(pack, name)
        try:
            with Image.open(io.BytesIO(data), formats=("PNG",)) as image:
                if max(image.size) > _BIGGEST_SIDE:
                    raise ArtError(f"{name} is too large to be a picture for a screen.")
                return image.convert("RGBA")
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ArtError(f"{name} is not a picture that can be read.") from exc


# ---------------------------------------------------------------------------
# Plain words
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _table() -> dict[str, dict]:
    table: dict[str, dict] = {}
    for line in hud_data.ICONS.strip().splitlines():
        name, white, painted, words = (part.strip() for part in line.split("|"))
        table[name] = {"white": white.split(), "painted": painted.split(),
                       "words": [word.strip() for word in words.split(",") if word.strip()]}
    return table


@functools.lru_cache(maxsize=1)
def _words() -> dict[str, str]:
    words: dict[str, str] = {}
    for name, row in _table().items():
        for word in [name, *row["words"]]:
            words.setdefault(_plain(word), name)
    return words


@functools.lru_cache(maxsize=1)
def _drawings() -> dict[str, str]:
    rows = (line.split("=", 1) for line in hud_data.DRAWN.strip().splitlines())
    return {name.strip(): steps.strip() for name, steps in rows} | {name: "" for name in _PLATES}


# Words that say nothing about the picture: "tank count", "missile icon", "current lap".
_EMPTY = frozenset(
    "a an the of for to in on at and or with your my our their its icon icons button bar bars count counter number amount total max maximum "
    "current remaining left active selected new next available indicator status state type kind small big large little mini main basic simple "
    "slot widget hud ui sign symbol label display mode menu ability skill unit units group player s".split())


# A "frost ring" is no ring and a "fire arrow" shows no way: with these, what it is made of tells more than its shape.
_ELEMENTS = frozenset("fire flame frost ice snow lightning thunder poison toxic acid blood water wind stone magic arcane mana healing heal".split())
_SHAPES = frozenset("bolt ball ring nova wave blast burst storm spell strike beam ray orb aura breath spike spikes lance touch circle surge attack "
                    "arrow arrows shot rain slash cloud shard shards".split())
_COMPOUND = re.compile(rf"({'|'.join(sorted(_ELEMENTS))})({'|'.join(sorted(_SHAPES))})")


def _plain(name: str) -> str:
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name or ""))
    return re.sub(r"[^a-z0-9]+", " ", name.lower().replace("'", "")).strip()


def _alike(word: str) -> Iterable[str]:
    """The word itself, then one of it instead of many, then the thing done."""
    yield word
    if word.endswith("ies") and len(word) > 4:
        yield word[:-3] + "y"
    if word.endswith("es") and len(word) > 4:
        yield word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        yield word[:-1]
    if word.endswith("ing") and len(word) > 6:
        yield word[:-3] + "e"
        yield word[:-3]
        if word[-4] == word[-5]:
            yield word[:-4]


def _look_up(text: str) -> str | None:
    words = _words()
    return next((words[form] for form in _alike(text) if form in words), None)


@functools.lru_cache(maxsize=4096)
def _meaning(name: str) -> str | None:
    """The row of the table that a plain word means. The last word says what a thing is: a "tank depot" is no tank."""
    text = _plain(name)[:80]
    found = _look_up(text)
    if found or not text:
        return found
    parts = text.split()
    telling = [part for part in parts if part not in _EMPTY and not part.isdigit()] or parts
    made = _COMPOUND.fullmatch(telling[-1])
    telling[-1:] = made.groups() if made else telling[-1:]
    if len(telling) > 1 and telling[-1] in _SHAPES and telling[-2] in _ELEMENTS:
        return _look_up(" ".join(telling[-2:])) or _look_up(telling[-2])
    for size in range(min(3, len(telling)), 0, -1):
        found = _look_up(" ".join(telling[-size:]))
        if found:
            return found
    return None


def _order(theme: dict, source: str, place: int, first: str) -> tuple[int, int]:
    """Own pack first, then the others as they are listed. A drawing that is listed first stays first."""
    pack = source.split(":", 1)[0]
    if source == first and pack == "own":
        return -1, 0
    return (theme["packs"].index(pack) if pack in theme["packs"] else 50 if pack != "own" else 99), place


def _best(theme: dict, row: list[str]) -> str | None:
    if not row:
        return None
    ranked = sorted(enumerate(row), key=lambda item: _order(theme, item[1], item[0], row[0]))
    return next((source for _place, source in ranked if _there(source)), None)


def _theme(theme: str) -> dict:
    return hud_data.THEMES.get(str(theme or "").strip().lower()) or hud_data.THEMES[NEUTRAL]


def _find(theme: str, name: str, *, thing: bool = False) -> tuple[str, bool] | None:
    """(picture, painted). `thing` = something in a bag: there a coloured picture is nicer, if the theme likes that."""
    look = _theme(theme)
    meaning = look.get("instead", {}).get(_plain(name)) or _meaning(str(name or ""))
    if meaning is None:
        return None
    row = _table()[meaning]
    white = _best(look, row["white"])
    if thing or not white:
        fitting = [source for source in row["painted"] if not white or source.split(":", 1)[0] in look["painted_items"]]
        painted = _best(look, fitting)
        if painted:
            return painted, True
    return (white, False) if white else None


def icon(theme: str, name: str) -> str | None:
    """Which picture shows this plain word in this look, as "pack:file" or "own:drawing". None: no picture means this."""
    found = _find(theme, name)
    return found[0] if found else None


def icon_names(theme: str) -> list[str]:
    """The plain words that have a picture, those from the theme's own pack first."""
    look = _theme(theme)
    names = [(name, icon(theme, name)) for name in _table()]
    home = look["packs"][0]
    return ([name for name, source in names if source and source.startswith(home + ":")]
            + [name for name, source in names if source and not source.startswith(home + ":")])


# ---------------------------------------------------------------------------
# Which look for which game
# ---------------------------------------------------------------------------

def _available(look: dict) -> bool:
    sources = [part.get(key, "") for part in look["parts"].values() for key in ("back", "frame", "art")]
    return all(_there(source) for source in sources if ":" in source and not source.startswith("own:"))


def themes() -> list[dict]:
    """Every look: id, name, what it is about, its colours and style, and whether its art is on this computer."""
    out = []
    for key, look in hud_data.THEMES.items():
        pack = look["packs"][0]
        out.append({"id": key, "name": look["name"], "about": look["about"], "colors": dict(look["colors"]), "style": dict(look["style"]),
                    "pack": "" if key == NEUTRAL else hud_data.PACKS[pack][1], "available": _available(look),
                    "parts": sorted(look["parts"]), "painted_items": bool(look["painted_items"])})
    return out


def _texts(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for part in value.values():
            yield from _texts(part)
    elif isinstance(value, (list, tuple)):
        for part in value:
            yield from _texts(part)


def _scores(template: Any) -> dict[str, float]:
    template = template if isinstance(template, dict) else {}

    def part(name: str) -> dict:
        value = template.get(name)
        return value if isinstance(value, dict) else {}
    idea, look, features = part("idea"), part("look"), part("features").get("items")
    names = [row.get("name") for row in features if isinstance(row, dict)] if isinstance(features, list) else []
    loud = " . ".join(_texts([idea.get("name"), idea.get("one_line"), idea.get("feels_like"), look.get("style"), names])).lower()
    rest = " . ".join(_texts([idea.get("pitch"), part("play"), part("world"), part("cast"), features, part("screen"), look.get("mood")])).lower()
    view = str(part("tech").get("perspective") or "")
    points = {}
    for key, theme in hud_data.THEMES.items():
        points[key] = 0.0
        for weight, pattern in theme["words"].items():
            finder = re.compile(rf"\b(?:{pattern})\b")
            said_loud = {found.group(0) for found in finder.finditer(loud)}
            said = {found.group(0) for found in finder.finditer(rest)} - said_loud
            points[key] += weight * (2 * min(len(said_loud), 3) + 0.5 * min(len(said), 4))
        points[key] += {("military-combat", "rts"): 2, ("sci-fi-menus", "rts"): 1, ("modern-menus", "side_scroller"): 2,
                        ("sci-fi-soldier", "first_person"): 1}.get((key, view), 0)
    return points


def pick(template: dict) -> str:
    """The look for a game, from the words of its template. Games that no pack fits get the clean one."""
    points = _scores(template)
    best = max(points, key=lambda key: points[key])     # with equal points the first in the list wins
    return best if points[best] >= 4 else NEUTRAL


# ---------------------------------------------------------------------------
# Drawing signs and plates
# ---------------------------------------------------------------------------

_PLATES = ("cut", "round", "circle")


def _draw(name: str, size: int = 256) -> Image.Image:
    """A white drawing on nothing. Drawn four times as large, so that its edges are smooth."""
    steps, big = _drawings().get(name), size * 4
    if steps is None:
        raise ArtError(f"There is no drawing called {name}.")
    alpha = Image.new("L", (big, big), 0)
    pen = ImageDraw.Draw(alpha)
    if name == "cut":
        low, high, cut = 8, big - 9, big * 0.16
        pen.polygon([(low + cut, low), (high, low), (high, high - cut), (high - cut, high), (low, high), (low, low + cut)], fill=255)
    elif name == "round":
        pen.rounded_rectangle((8, 8, big - 9, big - 9), radius=big * 0.19, fill=255)
    elif name == "circle":
        pen.ellipse((8, 8, big - 9, big - 9), fill=255)
    else:
        for step in steps.split("|"):
            _step(pen, step.strip(), big / 100)
    alpha = alpha.resize((size, size), Image.Resampling.BOX)
    white = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    white.putalpha(alpha)
    return white


def _step(pen: ImageDraw.ImageDraw, step: str, k: float) -> None:
    ink = 255
    if step.startswith("-"):
        ink, step = 0, step[1:]
    kind, *words = step.split()

    def disc(x: float, y: float, rx: float, ry: float) -> None:
        pen.ellipse(((x - rx) * k, (y - ry) * k, (x + rx) * k, (y + ry) * k), fill=ink)

    def points(texts: list[str]) -> list[tuple[float, float]]:
        return [(float(x) * k, float(y) * k) for x, y in (text.split(",") for text in texts)]
    if kind == "P":
        pen.polygon(points(words), fill=ink)
    elif kind == "L":
        wide, way = float(words[0]) * k, points(words[1:])
        pen.line(way, fill=ink, width=round(wide), joint="curve")
        if len(way) > 2 and way[0] == way[-1]:
            disc(way[0][0] / k, way[0][1] / k, wide / 2 / k, wide / 2 / k)
    else:
        numbers = [float(number) for number in words[0].split(",")]
        if kind == "C":
            disc(numbers[0], numbers[1], numbers[2], numbers[-1])
        elif kind == "A":
            x, y, radius, wide, start, end = numbers
            far = radius + wide / 2
            pen.arc(((x - far) * k, (y - far) * k, (x + far) * k, (y + far) * k), start, end, fill=ink, width=round(wide * k))
        elif kind == "S":
            x, y, count, inner, outer = numbers
            turns = [(math.pi * i / count, outer if i % 2 == 0 else inner) for i in range(int(count) * 2)]
            pen.polygon([((x + far * math.sin(t)) * k, (y - far * math.cos(t)) * k) for t, far in turns], fill=ink)
        elif kind == "Y":
            x, y, count, start, end, wide = numbers
            for i in range(int(count)):
                t = 2 * math.pi * i / count
                out, side = (math.sin(t), -math.cos(t)), (math.cos(t), math.sin(t))
                pen.polygon([((x + out[0] * far + side[0] * half) * k, (y + out[1] * far + side[1] * half) * k)
                             for far, half in ((start, -wide / 2), (start, wide / 2), (end, wide / 2.6), (end, -wide / 2.6))], fill=ink)
        else:
            raise ArtError(f"A drawing has an unknown step: {kind}.")


# ---------------------------------------------------------------------------
# Working on pictures
# ---------------------------------------------------------------------------

def _array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGBA"), dtype=np.float32)


def _image(pixels: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(np.rint(pixels), 0, 255).astype(np.uint8), "RGBA")


def _white(image: Image.Image) -> Image.Image:
    """Pure white where it is bright, nothing where a dark shade was: the host gives it its colour."""
    pixels = _array(image).copy()
    light = _light(pixels[..., :3]) / 255
    pixels[..., 3] *= np.where(light > 0.98, 1, light)
    pixels[..., :3] = 255
    return _image(pixels)


def _readable(image: Image.Image, plate: str) -> Image.Image:
    """A coloured thing on its plate: lighter on a dark one, darker on a light one, but only as much as it needs."""
    pixels = _array(image).copy()
    seen = pixels[..., 3] > 128
    ground = _light(np.array([int(plate[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32))
    level = float(np.median(_light(pixels[..., :3])[seen])) if seen.any() else 128.0
    wish = max(level, ground + 88) if ground < 128 else min(level, ground - 70)
    if abs(wish - level) > 1:
        power = math.log(max(wish, 2) / 255) / math.log(min(max(level, 2), 253) / 255)
        pixels[..., :3] = 255 * (pixels[..., :3] / 255) ** power
    return _image(pixels)


def _light(colours: np.ndarray) -> np.ndarray:
    return colours @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def _box(images: Iterable[Image.Image], least: int = 10) -> tuple[int, int, int, int]:
    """The smallest rectangle around everything that can be seen in any of the pictures."""
    boxes = [box for box in (im.getchannel("A").point(lambda a: 255 if a >= least else 0).getbbox() for im in images) if box]
    if not boxes:
        raise ArtError("A picture of the theme is empty.")
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _resize(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Smaller or larger, without dark or light seams where the picture ends."""
    if image.size == size:
        return image
    pixels = _array(image)
    solid = pixels[..., 3:] / 255
    bands = [Image.fromarray(band).resize(size, Image.Resampling.BOX if size[0] < image.width else Image.Resampling.BICUBIC)
             for band in (*np.moveaxis(pixels[..., :3] * solid, -1, 0), pixels[..., 3])]
    out = np.stack([np.asarray(band) for band in bands], axis=-1)
    seen = np.maximum(out[..., 3:], 0.01) / 255
    out[..., :3] = np.where(out[..., 3:] > 0.4, out[..., :3] / seen, 255 if pixels[..., :3].min() > 250 else 0)
    return _image(out)


def _fit(image: Image.Image, most: int) -> Image.Image:
    part = most / max(image.size)
    return image if part >= 1 else _resize(image, (max(1, round(image.width * part)), max(1, round(image.height * part))))


def _shrunk(alpha: np.ndarray, by: float) -> np.ndarray:
    """The same shape, its edge moved inwards by so many pixels, equally in all directions."""
    pad = int(math.ceil(by)) + 1
    wide = np.pad(alpha, pad)
    out = wide.copy()
    high, across = alpha.shape
    for i in range(48):
        dx, dy = by * math.cos(i * math.pi / 24), by * math.sin(i * math.pi / 24)
        out = np.minimum(out, np.roll(wide, (round(dy), round(dx)), axis=(0, 1)))
    return out[pad:pad + high, pad:pad + across]


def _filled(frame: Image.Image) -> Image.Image:
    """The back that belongs to a frame: everything inside its outer edge, a little smaller so that nothing looks out."""
    alpha = frame.getchannel("A").point(lambda a: 255 if a > 100 else 0)
    room = Image.new("L", (frame.width + 2, frame.height + 2), 0)
    room.paste(alpha, (1, 1))
    ImageDraw.floodfill(room, (0, 0), 128)
    inside = np.asarray(room, dtype=np.float32)[1:-1, 1:-1] != 128
    inwards = 0.008
    if inside.mean() < 0.5:     # a worn rim has gaps: then everything between its outermost pixels, less what would look out of the gaps
        inwards = 0.024
        seen = np.asarray(alpha) > 0
        inside = np.zeros_like(seen)
        for axis in (0, 1):
            inside |= np.maximum.accumulate(seen, axis) & np.flip(np.maximum.accumulate(np.flip(seen, axis), axis), axis)
    solid = _shrunk(inside.astype(np.float32) * 255, max(1.0, min(frame.size) * inwards))
    out = np.full((*solid.shape, 4), 255, dtype=np.float32)
    out[..., 3] = solid
    return _image(out)


def _outline(back: Image.Image, line: float) -> Image.Image:
    pixels = _array(back).copy()
    pixels[..., 3] -= _shrunk(pixels[..., 3], line)
    pixels[..., :3] = 255
    return _image(pixels)


def _grey(image: Image.Image) -> bool:
    """Without colour of its own: such art can take the colour of the theme."""
    pixels = _array(image)
    solid = pixels[pixels[..., 3] > 200][:, :3]
    return not len(solid) or float(np.percentile(np.ptp(solid, axis=1), 95)) < 16


# ---------------------------------------------------------------------------
# Measuring frames
# ---------------------------------------------------------------------------

def _smooth_run(pixels: np.ndarray, allowed: float) -> tuple[int, int]:
    """First and last column of the longest stretch in which every column looks like its neighbour. The shape (every fourth
    layer) must stay the same; the light on it may change a little. So no corner, notch or ornament is ever stretched."""
    change = np.abs(np.diff(pixels, axis=1)).max(axis=0)
    shape = change[:, 3::4].max(axis=1)
    light = np.delete(change, slice(3, None, 4), axis=1).max(axis=1)
    steps = np.maximum(shape * max(1.0, allowed / 12), light)
    best, start = (0, 0), None
    for place, step in enumerate([*steps, float("inf")]):
        if step <= allowed:
            start = place if start is None else start
        elif start is not None:
            if place - start > best[1] - best[0]:
                best = (start, place)
            start = None
    return best


def measure(images: list[Image.Image], allowed: float = 8, *, flat: bool = False) -> list[int]:
    """Nine-slice borders [left, top, right, bottom] in pixels, the same for all pictures that lie on each other.
    `allowed` = how much (0..255) two neighbouring lines may differ. `flat` = may be squeezed from top to bottom."""
    layers = []
    for image in images:
        pixels = _array(image).copy()
        pixels[..., :3] *= pixels[..., 3:] / 255        # the colour of what cannot be seen does not count
        layers.append(pixels)
    stack = np.concatenate(layers, axis=-1)
    high, wide = stack.shape[:2]
    (left, right), (top, bottom) = _smooth_run(stack, allowed), _smooth_run(np.swapaxes(stack, 0, 1), allowed)
    if flat and bottom - top < 4:
        return [left + 1, 0, wide - right, 0]
    if right - left < 4 or bottom - top < 4:
        raise ArtError("A frame has no part that can be stretched.")
    return [left + 1, top + 1, wide - right, high - bottom]


def _padding(back: Image.Image, frame: Image.Image, borders: list[int], scale: float, room: tuple[float, float]) -> list[int]:
    """Free space from the outer edge to the words [top, right, bottom, left] in design pixels: the measured rim and some air,
    more where a corner ornament or a cut corner would touch them."""
    solid = np.asarray(back.getchannel("A"), dtype=np.float32)
    rim = np.asarray(frame.getchannel("A"), dtype=np.float32)
    high, wide = solid.shape
    across, down = rim[(borders[1] + high - borders[3]) // 2], rim[:, (borders[0] + wide - borders[2]) // 2]

    def thick(line: np.ndarray) -> float:
        seen = np.nonzero(line[:len(line) // 2] > 60)[0]
        return (float(seen[-1]) + 1) * scale if len(seen) else 0.0
    sides = [thick(down) + room[0], thick(across[::-1]) + room[1], thick(down[::-1]) + room[0], thick(across) + room[1]]
    patch, need = max(2, round(5 / scale)), [max(sides[0], sides[2]), max(sides[1], sides[3])]
    for vertical, horizontal in ((0, 3), (0, 1), (2, 3), (2, 1)):
        for more in range(12):
            # Two pixels further in: letters never fill the very corner of their box.
            y, x = round((sides[vertical] + 2 + more * 1.5) / scale), round((sides[horizontal] + 2 + more * 1.5) / scale)
            rows = slice(y, y + patch) if vertical == 0 else slice(max(0, high - y - patch), high - y)
            columns = slice(x, x + patch) if horizontal == 3 else slice(max(0, wide - x - patch), wide - x)
            free, there = rim[rows, columns], solid[rows, columns]
            if free.size and free.max() < 60 and there.min() > 190:
                need[0], need[1] = max(need[0], sides[vertical] + more * 1.5), max(need[1], sides[horizontal] + more * 1.5)
                break
    return [round(need[0]), round(need[1])] * 2


# ---------------------------------------------------------------------------
# The parts of a theme
# ---------------------------------------------------------------------------

def _pair(shelf: _Shelf, part: dict) -> tuple[Image.Image, Image.Image]:
    """Back and rim on the same canvas, cut to what can be seen."""
    rim = part["frame"]
    if rim == "outline":
        back = _white(shelf.picture(part["back"]))
        frame = _outline(back, part.get("line", 6) * back.width / 256)
    else:
        frame = shelf.picture(rim)
        if max(frame.size) > MOST_PIXELS:
            frame = _fit(frame, MOST_PIXELS)
        back = shelf.picture(part["back"]) if part.get("back") else _filled(frame)
        if back.size != frame.size:
            back = _resize(back, frame.size)
        if not _grey(back):
            back = _white(back)
    box = _box([back, frame])
    return back.crop(box), frame.crop(box)


def _smaller(images: list[Image.Image], scale: float) -> tuple[list[Image.Image], float]:
    """Half as large while there is still more than one pixel for each of a 4K screen."""
    size = images[0].size
    while (scale < 0.36 or max(size) > MOST_PIXELS) and min(size) >= 128:
        size, scale = (math.ceil(size[0] / 2), math.ceil(size[1] / 2)), scale * 2
    return [_resize(image, size) for image in images], scale


def _parts(shelf: _Shelf, look: dict) -> dict[str, tuple[Image.Image, dict]]:
    """name -> (picture, its row in theme.json without the file name)"""
    out: dict[str, tuple[Image.Image, dict]] = {}
    for name, part in look["parts"].items():
        try:
            _part(shelf, name, part, out)
        except ArtError:
            if name in _PAIRS:          # without its frames a look is not that look; a missing arrow the host draws itself
                raise
    return out


def _part(shelf: _Shelf, name: str, part: dict, out: dict[str, tuple[Image.Image, dict]]) -> None:
    def add(name: str, image: Image.Image, **row: Any) -> None:
        out[name] = (image, {"size": list(image.size), **row})
    if name in _PAIRS:
        back, frame = _pair(shelf, part)
        if name == "ability":
            back, frame = (_fit(image, 208) for image in (back, frame))
            row: dict[str, Any] = {"slice": [0, 0, 0, 0], "scale": round(SLOT_WIDE / back.width, 4)}
        else:
            (back, frame), scale = _smaller([back, frame], part["scale"])
            borders = measure([back, frame], part.get("smooth", 8))
            row = {"slice": borders, "scale": round(scale, 4)}
        extra = {"padding": _padding(back, frame, row["slice"], row["scale"], part["room"])} if name == "panel" else {}
        add(name, back, **row, **extra, tint=True, opacity=part.get("opacity", 0.85))
        add(name + "_frame", frame, **row, tint=_grey(frame), opacity=0.95 if _grey(frame) else 1.0)
    elif name.startswith("reticle_"):
        image = shelf.picture(part["art"])
        image = image.crop(_box([image], 60))
        canvas = Image.new("RGBA", (RETICLE_WIDE * 4,) * 2, (255, 255, 255, 0))
        part_of = part["box"] * 4 / max(image.size)
        image = _resize(image, (max(1, round(image.width * part_of)), max(1, round(image.height * part_of))))
        canvas.paste(image, ((canvas.width - image.width) // 2, (canvas.height - image.height) // 2))
        add(name, canvas, tint=True, opacity=1.0)
    elif name in ("key", "header"):
        image = _white(shelf.picture(part["art"]))
        (image,), scale = _smaller([image.crop(_box([image]))], part["scale"])
        borders = measure([image], part.get("smooth", 8), flat=name == "header")
        add(name, image, slice=borders, scale=round(scale, 4), tint=True, opacity=1.0)
    else:
        image = _white(shelf.picture(part["art"]))
        add(name, _fit(image.crop(_box([image])), 128), tint=True, opacity=1.0)


@functools.lru_cache(maxsize=16)
def _frames(key: str, _stamp: tuple) -> tuple[dict[str, bytes], dict[str, dict], frozenset[str]]:
    """The files of a theme's parts, their rows in theme.json, and the packs they come from. Kept: a design has many rounds."""
    files, rows = {}, {}
    with _Shelf() as shelf:
        for name, (image, row) in _parts(shelf, hud_data.THEMES[key]).items():
            files[f"parts/{name}.png"] = _png(image)
            rows[name] = {"file": f"parts/{name}.png", **row}
        return files, rows, frozenset(shelf.used)


def _stamp() -> tuple:
    """Changes when a pack is added, taken away or exchanged."""
    return tuple((str(path), path.stat().st_mtime_ns) if path else None for path in map(_pack_zip, hud_data.PACKS))


# ---------------------------------------------------------------------------
# Installing
# ---------------------------------------------------------------------------

_MOST_ICONS = 400
_ICON_LISTS = ("icons",)


def _wanted(spec: Any) -> dict[str, bool]:
    """Every icon name in a hud.json -> whether it is only ever shown as a thing in a bag."""
    found: dict[str, bool] = {}

    def note(name: Any, thing: bool) -> None:
        if isinstance(name, str) and name.strip() and len(found) < _MOST_ICONS:
            found[name] = found.get(name, True) and thing

    def walk(value: Any, bag: bool, depth: int = 0) -> None:
        if depth > 24:
            return
        if isinstance(value, dict):
            bag = bag or value.get("type") in ("hotbar", "slots")
            for key, part in value.items():
                if key in ("icon", "price_icon"):
                    note(part, bag)
                elif key in _ICON_LISTS and isinstance(part, list):
                    for row in part:
                        if isinstance(row, str):
                            loose.append(row)
                        elif isinstance(row, (list, tuple)) and len(row) > 2:       # a sign on the map: x, y, name, tone
                            note(row[2], False)
                        else:
                            walk(row, bag, depth + 1)
                else:
                    walk(part, bag, depth + 1)
        elif isinstance(value, (list, tuple)):
            for part in value:
                walk(part, bag, depth + 1)
    loose: list[str] = []
    walk(spec, False)
    # The list at the top names what the code of the game shows later. With a bag on the screen those are things for it.
    has_bag = any(found.values())
    for name in loose:
        if name not in found:
            note(name, has_bag)
    return found


def _slug(text: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "icon"
    if base in {"con", "prn", "aux", "nul"} or re.fullmatch(r"(com|lpt)\d", base):
        base += "_"
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    taken.add(name)
    return name


def _png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def _write(path: Path, data: bytes) -> None:
    """All or nothing: a game that starts just now never reads half a picture."""
    try:
        if path.read_bytes() == data:
            return
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    loose = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        loose.write_bytes(data)
        os.replace(loose, path)
    finally:
        loose.unlink(missing_ok=True)


def _letters(shelf: _Shelf, look: dict) -> tuple[dict[str, str], dict[str, bytes], list[tuple[str, str]]]:
    """What theme.json says about letters, the files, and (title, licence file) for the credits."""
    rows: dict[str, str] = {}
    files: dict[str, bytes] = {}
    credits: list[tuple[str, str]] = []
    for role, key in zip(("regular", "bold"), look["fonts"]):
        pack, name, licence, title, owner = hud_data.FONTS[key]
        try:
            data, text = shelf.read(pack, name), shelf.read(pack, licence).decode("utf-8", "replace")
        except ArtError:
            continue
        if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true") or "SIL OPEN FONT LICENSE" not in text.upper():
            continue
        if owner:
            text = owner + "\n\n" + text[text.index("This Font Software"):]
        paper = f"fonts/OFL-{title.replace(' ', '-')}.txt"
        rows[role] = "fonts/" + name
        files["fonts/" + name] = data
        files[paper] = text.replace("\r\n", "\n").encode("utf-8")
        if (title, paper) not in credits:
            credits.append((title, paper))
    return rows, files, credits


def _credits(look: dict, packs: Iterable[str], fonts: list[tuple[str, str]], drawn: bool) -> str:
    lines = [f"The screen of this game: {look['name']}", ""]
    titles = sorted(hud_data.PACKS[pack][1] for pack in packs)
    if titles:
        lines += ["Art by Synty Studios (syntystore.com), changed in size and colour, from:", *(f"  INTERFACE - {title}" for title in titles),
                  "Used under the Synty Studios End User Licence Agreement: https://syntystore.com/pages/end-user-licence-agreement",
                  "It may be part of this game. It may not be taken out of the game and passed on or sold by itself.", ""]
    if fonts:
        lines += ["Letters under the SIL Open Font License 1.1:", *(f"  {title} (licence: {paper})" for title, paper in fonts), ""]
    if drawn:
        lines += ["Other plates and signs were drawn by DEX for this game.", ""]
    return "\n".join(lines)


def _earlier(folder: Path) -> set[str]:
    """The files an earlier install wrote here: only these may be taken away again."""
    try:
        old = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(old, dict) or old.get("schema") != SCHEMA or not isinstance(old.get("files"), list):
        return set()
    return {name for name in old["files"] if isinstance(name, str) and re.fullmatch(r"(icons|parts|fonts)/[A-Za-z0-9_.\-]+", name)}


def install(theme: str, spec: dict, target_dir: str | Path) -> dict:
    """Writes theme.json, CREDITS.txt, parts/, icons/ and fonts/ into `target_dir` (assets/hud of a game).

    Only the icons that `spec` (a hud.json) names, those of the pages the host makes itself, and the frames of the theme.
    The same input gives the same bytes.
    Returns {"theme", "name", "files", "icons", "painted", "missing", "from", "bytes", "notes"}.
    """
    folder = Path(target_dir)
    key = str(theme or "").strip().lower()
    notes: list[str] = []
    if key not in hud_data.THEMES:
        notes.append(f"There is no look called \"{theme}\". The clean one is used.")
        key = NEUTRAL
    look = hud_data.THEMES[key]
    files: dict[str, bytes] = {}
    chosen = spec.get("colors") if isinstance(spec, dict) else None
    plate = str(chosen.get("panel") or "") if isinstance(chosen, dict) else ""
    plate = plate if re.fullmatch(r"#[0-9a-fA-F]{6}", plate) else look["colors"]["panel"]
    with _LOCK, _Shelf() as shelf:
        framed, style = look, look["style"]
        try:
            pieces, rows, used = _frames(key, _stamp())
        except ArtError as exc:
            notes.append(f"{exc} So this screen gets plain frames instead of those of \"{look['name']}\".")
            framed = hud_data.THEMES[NEUTRAL]
            style = {**framed["style"], "caps": look["style"]["caps"]}
            pieces, rows, used = _frames(NEUTRAL, _stamp())
        files.update(pieces)
        icons: dict[str, Any] = {}
        painted, missing, origin, made = [], [], {}, {}
        taken: set[str] = set()
        wanted = _wanted(spec)
        wanted |= {name: False for name in hud_data.HOST_SIGNS if name not in wanted}
        # Coloured things only where all of them can be coloured: a mixture looks like a mistake.
        colourful = all((_find(key, name, thing=True) or ("", True))[1] for name, thing in wanted.items() if thing)
        for name, thing in wanted.items():
            found = _find(key, name, thing=thing and colourful)
            if found is None:
                missing.append(name)
                continue
            source, coloured = found
            if source not in made:
                try:
                    image = shelf.picture(source)
                    image = image if coloured else _white(image)
                    image = _fit(image.crop(_box([image])), ICON_PIXELS)
                    image = _readable(image, plate) if coloured else image
                except ArtError as exc:
                    notes.append(str(exc))
                    missing.append(name)
                    continue
                made[source] = f"icons/{_slug(name, taken)}.png"
                files[made[source]] = _png(image)
            origin[name] = source
            icons[name] = {"file": made[source], "tint": False} if coloured else made[source]
            if coloured:
                painted.append(name)
        used = used | {source.split(":", 1)[0] for source in made if not source.startswith("own:")}
        fonts, font_files, font_credits = _letters(shelf, look)
        files.update(font_files)
    drawn = any(source.startswith("own:") for source in made) or any(
        str(part.get(which, "")).startswith("own:") for part in framed["parts"].values() for which in ("back", "art"))
    table = {"schema": SCHEMA, "theme": key, "name": look["name"], "colors": look["colors"], "fonts": fonts, "style": style,
             "parts": rows, "icons": dict(sorted(icons.items())), "files": sorted(files)}
    before = _earlier(folder)
    for name, data in files.items():
        _write(folder / name, data)
    _write(folder / "CREDITS.txt", _credits(look, used, font_credits, drawn).encode("utf-8"))
    _write(folder / "theme.json", (json.dumps(table, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    for name in sorted(before - set(files)):
        try:
            (folder / name).unlink(missing_ok=True)
        except OSError:
            pass
    return {"theme": key, "name": look["name"], "files": sorted([*files, "CREDITS.txt", "theme.json"]), "icons": dict(sorted(icons.items())),
            "painted": sorted(painted), "missing": sorted(missing), "from": dict(sorted(origin.items())),
            "bytes": sum(map(len, files.values())), "notes": notes}
