"""What colour a model really is, and whether the template asked for another one.

A model wears a palette picture; which squares of it it uses is written in the file. `shares` reads
that and says "0.6 red, 0.2 black". The packs hold the same palette in other colours, so a red car
can often be had by painting the same car from the next picture (`best`). No Blender, only reading.
"""

from __future__ import annotations

import colorsys
import io
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import cast_files
import database
import fbx_size
from cast_words import phrase

# what people write -> the colour it counts as
_SAYS = {
    "red": "red crimson scarlet maroon ruby", "orange": "orange amber", "yellow": "yellow golden gold blonde",
    "green": "green olive emerald lime", "blue": "blue azure navy turquoise cyan teal", "purple": "purple violet lilac magenta",
    "pink": "pink rose", "brown": "brown chestnut tan beige sandy", "black": "black", "white": "white", "grey": "grey gray silver",
}
_COLOUR = {word: colour for colour, words in _SAYS.items() for word in words.split()}
# Near enough: whoever wants a yellow car is content with an orange one before a blue one.
_NEXT = {"red": ("orange", "pink"), "orange": ("red", "yellow", "brown"), "yellow": ("orange",), "purple": ("pink", "blue"),
         "pink": ("red", "purple"), "brown": ("orange",), "white": ("grey",), "grey": ("white",), "blue": (), "green": (), "black": ()}
_ELSEWHERE = re.compile(r" (?:with|and|full|filled|who|which|that|in|on|at|under|near|for|from|beside|of|to|holding|wearing|its|his|her) ")
_NO_PAINT = re.compile(r"\b(?:red|green|blue|white|black) (?:cross|flag|light|cape|cap|hat|hair|beard|eyes?|roof|door|side|army|team|zone|line)s?\b", re.I)
# What is only a part of the thing: "wooden hut, warm yellow windows" is no yellow hut. A lamp that is asked for as a yellow lamp is one.
_PARTS = re.compile(rf"\b(?:(?:{'|'.join(_COLOUR)})(?: and |, | )){{1,3}}(?:[\w-]+ ){{0,2}}?(windows?|flames?|lights?|lamps?|lanterns?|spots?|stripes?|edges?|cloth|trims?|wheels?|signs?|"
                    r"boots|collar|comb|feet|beak|glow|shimmer|smoke|shutters?|curtains?|letters?|numbers?|ears?|mane|nose|paws?|scarf|ribbon|masks?|tail)\b", re.I)
ENOUGH = 0.22                # this share of a model in a colour, and people call it by that colour
_DRAWS = 2400                # triangles looked at


def _said(text: str) -> list[str]:
    first = _ELSEWHERE.split(phrase(_NO_PAINT.sub(" ", text)), maxsplit=1)[0]
    return [_COLOUR[word] for word in first.split() if word in _COLOUR]


_ONLY = rf"(?:(?:pale|dark|light|bright|deep) )?(?:{'|'.join(_COLOUR)})"
_IN_ONE = re.compile(rf"^((?:[\w-]+ ){{1,4}})in ({_ONLY}(?: and {_ONLY})?)(?=$| with\b|[,.;])", re.I)       # "a slot machine in red and gold"
_AS_A = re.compile(r"\b(?:piece|strip|bit) of ((?:[\w-]+ )?)(?:cloth|fabric) as an? ([\w-]+)", re.I)        # "piece of red cloth as a scarf"


def asked(item: dict) -> tuple[str, ...]:
    """The colours the template gives the thing itself: "a dark red sports car", not "a car with red lights"."""
    found: list[str] = []
    own = phrase(str(item.get("name") or item.get("role") or ""))
    for key in ("name", "english", "look", "about"):         # its own English words say more than a translation word by word
        if key == "about" and re.search(r"\b(?:wooden|made of wood|stone)\b", str(item.get("look") or ""), re.I):
            break                                            # "a wooden chest" that is "the gold you hunt for" is made of wood
        text = _IN_ONE.sub(lambda hit: f"{hit[2].replace(' and ', ' ')} {hit[1]}", _AS_A.sub(r"\1\2", str(item.get(key) or "").strip()))
        text = _PARTS.sub(lambda hit: hit[0] if phrase(hit[1]) in own else " ", text)
        for sentence in re.split(r"[.;:,]", text)[:1 if key == "about" else 3]:
            found += _said(sentence)
        if found:
            break
    return tuple(dict.fromkeys(found))[:2]


def name_of(red: int, green: int, blue: int) -> str:
    hue, light, strong = colorsys.rgb_to_hls(red / 255, green / 255, blue / 255)
    hue, value = hue * 360, max(red, green, blue) / 255
    vivid = (max(red, green, blue) - min(red, green, blue)) / 255
    if value < 0.2:
        return "black"
    if vivid < 0.10 or strong < 0.12:
        return "white" if value > 0.75 else "grey" if value > 0.27 else "black"
    if hue < 14 or hue >= 342:
        return "red" if value < 0.8 or vivid > 0.35 else "pink"
    if hue < 48:
        return "orange" if value > 0.75 and vivid > 0.55 else "brown" if value < 0.8 or vivid < 0.4 else "orange"
    if hue < 68:
        return "yellow" if value > 0.6 else "brown"
    if hue < 168:
        return "green"
    if hue < 258:
        return "blue"
    return "purple" if hue < 305 else "pink"


@lru_cache(maxsize=128)
def _painted(pack_id: str, member: str) -> tuple[tuple[float, float, float], ...]:
    """(weight, u, v) of the model's faces; empty when the file does not say."""
    pack = cast_files.open_pack(pack_id)
    if pack is None or member not in pack.members:
        return ()
    data = cast_files._read_member(pack, member)
    if not data.startswith(fbx_size.MAGIC):
        return ()
    reader, out = fbx_size._Reader(data), []
    for top in reader.nodes(len(fbx_size.MAGIC) + 6, len(data)):
        if top.name != b"Objects":
            continue
        for item in reader.children(top):
            if item.name == b"Geometry" and item.values[2] == b"Mesh":
                out += _faces(reader, item)
    step = max(len(out) // _DRAWS, 1)
    return tuple(sorted(out, reverse=True)[:_DRAWS] if step > 1 else out)


def _faces(reader, geometry) -> list[tuple[float, float, float]]:
    points = corners = uvs = order = None
    for child in reader.children(geometry):
        if child.name == b"Vertices":
            points = reader.numbers(child.values[0])
        elif child.name == b"PolygonVertexIndex":
            corners = reader.numbers(child.values[0])
        elif child.name == b"LayerElementUV" and uvs is None:
            for each in reader.children(child):
                if each.name == b"UV":
                    uvs = reader.numbers(each.values[0])
                elif each.name == b"UVIndex":
                    order = reader.numbers(each.values[0])
    if not points or not corners or not uvs:
        return []
    out, face = [], []
    for at, corner in enumerate(corners):
        face.append((at, corner if corner >= 0 else -corner - 1))
        if corner >= 0:
            continue
        places = [points[3 * index:3 * index + 3] for _, index in face]
        flat = [order[place] if order and place < len(order) else place for place, _ in face]
        size = 0.0
        for a, b in zip(places[1:], places[2:]):
            one = [a[i] - places[0][i] for i in range(3)]
            two = [b[i] - places[0][i] for i in range(3)]
            size += 0.5 * ((one[1] * two[2] - one[2] * two[1]) ** 2 + (one[2] * two[0] - one[0] * two[2]) ** 2
                           + (one[0] * two[1] - one[1] * two[0]) ** 2) ** 0.5
        spots = [(uvs[2 * index], uvs[2 * index + 1]) for index in flat if 0 <= 2 * index + 1 < len(uvs)]
        if spots:
            out.append((size, sum(u for u, _ in spots) / len(spots), sum(v for _, v in spots) / len(spots)))
        face = []
    return out


@lru_cache(maxsize=48)
def _picture(pack_id: str, texture: str):
    from PIL import Image

    pack = cast_files.open_pack(pack_id)
    with Image.open(io.BytesIO(cast_files._read_member(pack, texture))) as picture:
        return picture.convert("RGB").resize((min(picture.width, 1024), min(picture.height, 1024)), Image.NEAREST)


def _kept_path() -> Path:
    return Path(database.DB_PATH).with_name("cast_colours.json")


def _kept() -> dict:
    """What was found out for earlier games: {"pack|file|picture": {"red": 0.6, ...}}."""
    if not _known:
        _known[""] = {}
        try:
            _known.update({key: row for key, row in json.loads(_kept_path().read_text(encoding="utf-8")).items() if isinstance(row, dict)})
        except (OSError, ValueError, AttributeError):
            pass
    return _known


def keep() -> None:
    """Write down what was found out, so that no later game opens the same pictures again. Without a place for it nothing is lost but time."""
    path = _kept_path()
    if not _fresh or not Path(database.DB_PATH).exists():
        return
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        rows = {}
    try:
        fresh = path.with_name(f"{path.name}.{os.getpid()}.new")
        fresh.write_text(json.dumps({**rows, **_fresh}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(fresh, path)
        _fresh.clear()
    except OSError:
        pass


_known: dict[str, dict] = {}
_fresh: dict[str, dict] = {}


def shares(pack_id: str, member: str, texture: str) -> dict[str, float]:
    """How much of the model has which colour; empty when it cannot be told."""
    key = f"{pack_id}|{member}|{texture}"
    found = _kept().get(key)
    if found is None:
        found = {name: round(share, 4) for name, share in _shares(pack_id, member, texture).items()}
        if found:
            _known[key] = _fresh[key] = found
    return dict(found)


def _shares(pack_id: str, member: str, texture: str) -> dict[str, float]:
    try:
        faces, picture = _painted(pack_id, member), _picture(pack_id, texture)
    except Exception:                                # noqa: BLE001 - a damaged file has no colour, that is all
        return {}
    out: dict[str, float] = {}
    whole = sum(weight for weight, _, _ in faces)
    for weight, u, v in faces if whole > 0 else ():
        spot = (int(u % 1.0 * picture.width) % picture.width, int((1.0 - v % 1.0) * picture.height) % picture.height)
        name = name_of(*picture.getpixel(spot))
        out[name] = out.get(name, 0.0) + weight / whole
    return out


def fits(found: dict[str, float], wanted: tuple[str, ...]) -> float:
    """0 to 1: how much of it is in the colours that were asked for."""
    return max((found.get(colour, 0.0) + 0.4 * sum(found.get(other, 0.0) for other in _NEXT[colour]) for colour in wanted), default=0.0)


def main(found: dict[str, float]) -> str:
    """What people would call it: a car with black tyres and grey windows is still a blue car."""
    bright = {name: share for name, share in found.items() if name not in ("black", "grey", "white")}
    best = max(bright, key=lambda name: bright[name], default="")
    if best and bright[best] >= 0.18:
        return best
    return max(found, key=lambda name: found[name], default="")


def _series(texture: str) -> str:
    return re.sub(r"(?:_?\d+)?(?:_[A-Za-z])?$", "", texture.rsplit("/", 1)[-1].rsplit(".", 1)[0])


def other_pictures(pack_id: str, texture: str) -> list[str]:
    """The same palette in other colours: "Texture_01_B" beside "Texture_01_A"."""
    pack = cast_files.open_pack(pack_id)
    if pack is None or not texture or len(_series(texture)) < 6:
        return []
    own = [member for member in pack.members if member.lower().endswith(".png") and member != texture
           and _series(member) == _series(texture) and not cast_files._NOT_COLOUR.search(member.rsplit("/", 1)[-1])]
    return sorted(own, key=lambda member: (len(member), member))[:10]


def best(pack_id: str, member: str, texture: str, wanted: tuple[str, ...]) -> tuple[float, str]:
    """The picture that paints this model most like the wish, and how well it does."""
    choice = (fits(shares(pack_id, member, texture), wanted), texture)
    if choice[0] < 0.45:
        for other in other_pictures(pack_id, texture):
            found = (fits(shares(pack_id, member, other), wanted), other)
            if found[0] > choice[0] + 0.08:
                choice = found
    return choice

