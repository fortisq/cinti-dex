"""No real country, no real army and no offending sign comes into a game by itself.

The packs bring the flags of real countries, marks of real armies on their vehicles, and a few signs
that are forbidden or hurt people. `flag_data.json` lists them, found by looking at every picture.
A flag gets a cloth of its own on the same model, in the colour of its side with a simple sign; in a
picture many models share, only the spot with the mark is painted over. When the owner names a country
in the talk, that country's flag flies. Signs that offend and the red cross never stay.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import cast_colour
import cast_data
import cast_files
import cast_languages
import glb
from cast_words import phrase

PREFIX = "dex:flag"
VERSION = 3
DATA = json.loads(Path(__file__).with_name("flag_data.json").read_text(encoding="utf-8"))
NEVER = frozenset(DATA["never"])
OFFENDS = ("hate", "red cross")

OWN, FOE = "#2c5a92", "#a0322c"
OTHERS = ("#c79a3a", "#4c7a4a", "#6a4f86")
CLOTHS = {"red": FOE, "orange": "#c06a2a", "yellow": "#c79a3a", "green": "#4c7a4a", "blue": OWN, "purple": "#6a4f86", "pink": "#c27a94",
          "brown": "#7a5a3c", "black": "#26272b", "white": "#dcd8c9", "grey": "#7b7f84"}
_LIGHT, _DARK = (236, 231, 217), (52, 54, 60)
_COUNTRIES = {name: re.compile(rf"(?<![\w.])(?:{row['says']})(?!\w)", re.IGNORECASE) for name, row in DATA["countries"].items()}
_AGAINST = re.compile(r"\b(?:against|versus|vs|fight\w*|attack\w*|defeat\w*|invad\w*|enem\w+|hostile|opposing)\b", re.IGNORECASE)
_NOT = re.compile(r"\b(?:no|not|never|without|avoid|instead of)\b", re.IGNORECASE)
# "All words are in German", "text language: French", "it is like Russia but made up", "I am from Canada":
# a language, a likeness and the home of the owner bring no flag into a game.
_TONGUES = re.compile(r"(?:german|french|italian|spanish|russian|polish|dutch|japanese|chinese|swedish|danish|finnish|norwegian|hungarian|ukrainian|romanian|irish)$", re.IGNORECASE)
_SPEAKS = re.compile(r"\b(?:languages?|text|words?|voices?|subtitles?|lettering|menus?|translat\w+)\b.*(?:\b(?:in|into|and|or|is|are|only)|[:=(,])\W*$"
                     r"|\b(?:speaks?|spoken|says?|reads?|in|into)\s*$", re.IGNORECASE)
_ALONE = re.compile(r"\s*(?:$|[.,;:!?)/&]|(?:and|or|only|too|as|with|for|language|texts?|words?|voices?|speech|letters?|spoken|not|please|by)\b)", re.IGNORECASE)
_LIKE = re.compile(r"\b(?:like|similar to|reminds? \w+ of|reminiscent of)\s+(?:\w+\s+)?$", re.IGNORECASE)
_AFTER = re.compile(r"\b(?:inspired by|based on|modell?ed on)\s+(?:\w+\s+)?$", re.IGNORECASE)
_INVENTED = re.compile(r"\b(?:made[- ]up|invented|fictional|fictitious|imaginary|not (?:a )?real)\b", re.IGNORECASE)
_HOME = re.compile(r"\b(?:i|we)(?:\s+(?:am|are|come|live|was born|grew up)|'m|'re)\s+(?:(?:from|in|a|an)\s+)?$", re.IGNORECASE)


class Banner(NamedTuple):
    """What one flag shows."""
    colour: str
    sign: str                    # shield, diamond, ring or skull
    country: str = ""
    art: tuple[str, str] = ("", "")      # (pack, member) of a picture its own pack has for it

    @property
    def name(self) -> str:
        return f"{PREFIX}-{self.country.replace(' ', '-') or self.colour.strip('#') + '-' + self.sign}"


def _entry(rows: list[dict], pack: str, name: str) -> dict | None:
    return next((row for row in rows if row["pack"] == pack and re.fullmatch(row["name"], name, re.IGNORECASE)), None)


def flag_of(asset: dict) -> dict | None:
    """The line of the list when this model is a flag."""
    dex = asset.get("dex") or {}
    return _entry(DATA["flags"], cast_files.pack_name(str(dex.get("pack_id") or "")), Path(str(dex.get("member_path") or "")).stem)


# ---------------------------------------------------------------------------
# What the talk said
# ---------------------------------------------------------------------------


def _said(value) -> list[str]:
    if isinstance(value, dict):
        return [line for key, part in value.items() if key not in ("limits", "asset", "updated_at") for line in _said(part)]
    if isinstance(value, list):
        return [line for part in value for line in _said(part)]
    return re.split(r"(?<=[.!?;])\s+|\n", value) if isinstance(value, str) else []


def _named_in(text: str) -> list[tuple[str, int]]:
    found = []
    for name, says in _COUNTRIES.items():
        for match in says.finditer(text):
            before, alone = text[:match.start()], _ALONE.match(text[match.end():])
            if not (_NOT.search(before[-28:]) or _LIKE.search(before) or _AFTER.search(before) and _INVENTED.search(text)
                    or alone and (_HOME.search(before) or _TONGUES.match(match.group()) and _SPEAKS.search(before))):
                found.append((name, match.start()))
                break
    return sorted(found, key=lambda row: row[1])


class Talk:
    """Which countries the owner named, and what each flag of the game shows."""

    def __init__(self, document: dict, models: list[dict] | None = None) -> None:
        try:
            template = cast_languages.in_english((document or {}).get("x-game-template") or {})
        except (AttributeError, LookupError, TypeError, ValueError):
            template = {}
        self.items = {str(item.get("role") or ""): item for item in ((template.get("cast") or {}).get("items") or []) if isinstance(item, dict)}
        sides: dict[bool, list[str]] = {False: [], True: []}
        for line in _said(template):
            for country, at in _named_in(line):
                sides[bool(_AGAINST.search(line[:at]))].append(country)
        for role, item in self.items.items():
            for country in self._of(item):
                sides[self.is_foe(role)].insert(0, country)
        self.named = frozenset(sides[False] + sides[True])
        # A country both sides are said to be is the player's; the others get none by guessing.
        self.own = next(iter(sides[False]), "")
        self.foe = next((country for country in sides[True] if country != self.own), "")
        self.banners: dict[str, Banner] = {}
        seen: dict[str, int] = {}
        for asset in models or []:
            row = flag_of(asset)
            if row:
                role = str(asset.get("x-role") or "")
                base = str(asset.get("x-looks-of") or role)
                turn = seen[base] = seen.get(base, -1) + 1
                self.banners[str(asset.get("id") or role)] = self._banner(row, asset, base, turn)

    @staticmethod
    def _of(item: dict) -> list[str]:
        return [name for name, _ in _named_in(" ".join(str(item.get(key) or "") for key in ("name", "about", "look")))]

    def is_foe(self, role: str) -> bool:
        item = self.items.get(role) or {}
        about = " ".join(str(item.get("about") or "").split()[:6])
        return bool(cast_data.ENEMY.search(phrase(f"{role} {item.get('name') or ''} {about}")))

    def _banner(self, row: dict, asset: dict, role: str, turn: int) -> Banner:
        """The first look of a flag is the side it belongs to, the second one the other side."""
        item = self.items.get(role) or {}
        side = self.is_foe(role) if turn == 0 else not self.is_foe(role)
        country = (self._of(item)[turn:turn + 1] or [""])[0] if self._of(item) else (self.foe if side else self.own) if turn < 2 else ""
        colour, sign = (FOE if side else OWN, "diamond" if side else "shield") if turn < 2 else (OTHERS[(turn - 2) % len(OTHERS)], "ring")
        if country:                                     # the colour and the sign are for a shelf that does not have its picture
            return Banner(colour, sign, country)
        asked = cast_colour.asked({key: re.sub(r"\b(?:flag|banner)s?\b", "cloth", str(item.get(key) or ""), flags=re.I) for key in ("name", "look")})
        if turn < len(asked):
            colour = CLOTHS[asked[turn]]
        if row.get("sign"):
            colour, sign = "#26272b" if colour in (OWN, FOE) and not side else colour, row["sign"]
        art = row.get("art") or {}
        kind = "other" if turn > 1 else "foe" if side else "own"
        if art and not asked:
            pack_id = str((asset.get("dex") or {}).get("pack_id") or "")
            member = _member(pack_id, art[kind])
            if member:
                return Banner(colour, f"{sign}-{kind}", "", (pack_id, member))
        return Banner(colour, sign)

    def patch(self) -> str:
        """Badges show a country only where one alone was named: nobody can say who wears which."""
        return next(iter(self.named)) if len(self.named) == 1 else ""


def _member(pack_id: str, stem: str) -> str:
    pack = cast_files.open_pack(pack_id)
    return next((name for name in (pack.members if pack else ()) if Path(name).stem.lower() == stem.lower()
                 and name.lower().endswith((".png", ".tga", ".jpg")) and "__macosx" not in name.lower()), "")


# ---------------------------------------------------------------------------
# A cloth of its own on the model
# ---------------------------------------------------------------------------


def put_on(path: Path, row: dict, banner: Banner) -> dict | None:
    """Moves the cloth of a flag onto a material of its own, inside the GLB file.

    Returns {"name", "wide", "turn"}: how the picture must lie so that it hangs upright and nothing on
    it is stretched. None when the model has no cloth, and then it is not touched.
    """
    import numpy as np

    from posters import WHOLE, _add, _numbers

    document, binary = glb.read(path)
    places = glb.pose(document, binary)
    more, taken, along, down = bytearray(binary), [], np.zeros(3), np.zeros(3)
    lengths = np.zeros(2)
    for index, node in enumerate(document.get("nodes") or []):
        if "mesh" not in node:
            continue
        mesh = document["meshes"][node["mesh"]]
        if row.get("part") and row["part"] not in f"{node.get('name')} {mesh.get('name')}".lower():
            continue
        place = np.array(places.get(str(node.get("name") or index), glb.IDENTITY)).reshape(4, 4).T[:3, :3]
        for primitive in list(mesh["primitives"]):
            marks = primitive.get("attributes") or {}
            if primitive.get("mode", 4) != 4 or "TEXCOORD_0" not in marks or "indices" not in primitive or "JOINTS_0" in marks:
                continue
            uv, at = _numbers(document, binary, marks["TEXCOORD_0"]), _numbers(document, binary, marks["POSITION"]).astype("f8") @ place.T
            face = _numbers(document, binary, primitive["indices"]).reshape(-1, 3).astype("i8")
            if not len(face) or uv.dtype != np.dtype("<f4"):
                continue
            spots, corners = uv[face].astype("f8"), at[face]
            u, v = spots[:, 1] - spots[:, 0], spots[:, 2] - spots[:, 0]
            turned = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            cloth = np.abs(turned) > 1e-6
            if row.get("whole"):
                cloth &= np.prod(spots.max(1) - spots.min(1), axis=1) > WHOLE
            if row.get("box"):
                left, top, right, bottom = row["box"]
                middle = spots.mean(1)
                cloth &= (middle[:, 0] > left) & (middle[:, 0] < right) & (middle[:, 1] > top) & (middle[:, 1] < bottom)
            if not cloth.any():
                continue
            points = np.unique(face[cloth])
            low, high = uv[points].min(0), uv[points].max(0)
            size = np.maximum(high - low, 1e-6)
            spread = uv.copy()
            spread[points] = (uv[points] - low) / size
            # How the cloth lies in the model: metres along the picture, and which way is down on it.
            a, b = corners[cloth, 1] - corners[cloth, 0], corners[cloth, 2] - corners[cloth, 0]
            area = np.linalg.norm(np.cross(a, b), axis=1)
            u, v, turned = u[cloth], v[cloth], turned[cloth][:, None]
            over = (a * v[:, 1:] - b * u[:, 1:]) / turned * size[0]
            under = (b * u[:, :1] - a * v[:, :1]) / turned * size[1]
            here, there = (over * area[:, None]).sum(0), (under * area[:, None]).sum(0)
            size_of = [float((np.linalg.norm(way, axis=1) * area).sum()) for way in (over, under)]
            if _uneven(np.linalg.norm(over, axis=1), area) or _uneven(np.linalg.norm(under, axis=1), area):
                # Its picture was pulled long at one end, where the cloth had only one colour: measured on the cloth itself.
                here, there = _straight(at[points], here, there)
                spots = np.stack([at[points] @ here, at[points] @ there], axis=1)
                size = np.maximum(spots.max(0) - spots.min(0), 1e-6)
                spread[points] = (spots - spots.min(0)) / size
                size_of = [float(value) * float(area.sum()) for value in size]
            lengths += size_of
            along, down = along + here, down + there
            material = next((number for number, each in enumerate(document.setdefault("materials", [])) if each.get("name") == banner.name), None)
            if material is None:
                material = len(document["materials"])
                document["materials"].append({"name": banner.name, "doubleSided": True})
            coordinates = _add(document, more, spread.astype("<f4"), "VEC2", 34962)
            indices = _add(document, more, face[cloth].astype("<u4").reshape(-1, 1), "SCALAR", 34963)
            mesh["primitives"].append({**primitive, "indices": indices, "material": material,
                                       "attributes": {**marks, "TEXCOORD_0": coordinates}})
            if cloth.all():
                mesh["primitives"].remove(primitive)
            else:
                primitive["indices"] = _add(document, more, face[~cloth].astype("<u4").reshape(-1, 1), "SCALAR", 34963)
            taken.append(material)
    if not taken:
        return None
    document["buffers"][0]["byteLength"] = len(more)
    glb.write(path, document, bytes(more))
    # Up is +Y. The picture is drawn upright and then turned by so many quarters, against the clock.
    if abs(along[1]) > abs(down[1]):
        turn = 3 if along[1] > 0 else 1
    else:
        turn = 2 if down[1] > 0 else 0
    return {"name": banner.name, "wide": round(float(np.clip(lengths[0] / max(lengths[1], 1e-9), 0.2, 5.0)), 2), "turn": turn}


def _straight(points, here, there):
    """Two directions on a cloth that hangs: to its side and straight down. Where it lies flat, what its picture says."""
    import numpy as np

    normal = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][2]
    down = np.array([0.0, -1.0, 0.0]) + normal * normal[1]
    if np.linalg.norm(down) < 0.3:
        down = there - normal * float(there @ normal)
    down = down / max(float(np.linalg.norm(down)), 1e-9)
    side = np.cross(down, normal)
    return side * (1 if float(side @ here) >= 0 else -1), down


def _uneven(metres, area) -> bool:
    """Is the picture stretched in one part of the cloth and not in another?"""
    middle = float((metres * area).sum() / max(area.sum(), 1e-9))
    return float((abs(metres - middle) * area).sum() / max(area.sum(), 1e-9)) > 0.3 * middle


def _paint(colour: str) -> tuple[int, int, int]:
    return tuple(int(colour[at:at + 2], 16) for at in (1, 3, 5))


def _sign(draw, sign: str, wide: int, high: int, ink, ground, size: float = 0.30) -> None:
    x, y, r = wide / 2, high / 2, min(wide, high) * size
    if sign == "shield":
        def outline(r):
            side = [(x + r * 0.86, y - r), (x + r * 0.86, y + r * 0.12), (x + r * 0.60, y + r * 0.66), (x, y + r * 1.12)]
            return side + [(2 * x - a, b) for a, b in reversed(side)]
        draw.polygon(outline(r), fill=ink)
        for step in (-0.52, 0.02):
            draw.polygon([(x - r * 0.52, y + r * (step + 0.42)), (x, y + r * step), (x + r * 0.52, y + r * (step + 0.42)),
                          (x + r * 0.52, y + r * (step + 0.68)), (x, y + r * (step + 0.26)), (x - r * 0.52, y + r * (step + 0.68))], fill=ground)
    elif sign == "diamond":
        for part, colour in ((1.12, ink), (0.70, ground), (0.36, ink)):
            draw.polygon([(x, y - r * part), (x + r * part, y), (x, y + r * part), (x - r * part, y)], fill=colour)
    elif sign == "ring":
        for part, colour in ((1.0, ink), (0.64, ground)):
            draw.ellipse((x - r * part, y - r * part, x + r * part, y + r * part), fill=colour)
    elif sign == "skull":
        for lean in (-1, 1):
            draw.line((x - r * 1.25 * lean, y + r * 0.35, x + r * 1.25 * lean, y + r * 1.15), fill=ink, width=max(int(r * 0.24), 2))
        draw.ellipse((x - r * 0.8, y - r * 1.1, x + r * 0.8, y + r * 0.42), fill=ink)
        draw.rectangle((x - r * 0.44, y + r * 0.1, x + r * 0.44, y + r * 0.72), fill=ink)
        for lean in (-1, 1):
            draw.ellipse((x + r * (0.34 * lean - 0.23), y - r * 0.52, x + r * (0.34 * lean + 0.23), y - r * 0.04), fill=ground)
            draw.line((x + r * 0.16 * lean, y + r * 0.40, x + r * 0.16 * lean, y + r * 0.72), fill=ground, width=max(int(r * 0.07), 1))
        draw.polygon([(x, y), (x - r * 0.12, y + r * 0.22), (x + r * 0.12, y + r * 0.22)], fill=ground)


def _national(country: str, wide: int, high: int):
    """The flag of a country the owner named, wide and flat; None when its picture is not on the shelf."""
    from PIL import Image, ImageDraw

    row = DATA["countries"][country]
    out = Image.new("RGB", (wide, high), _paint((row.get("cross") or row.get("disc") or ["#808080"])[0]))
    draw = ImageDraw.Draw(out)
    if row.get("crop"):
        pack, stem, box = row["crop"]
        pack_id = _pack_id(pack)
        member = pack_id and _member(pack_id, stem)
        if not member:
            return None
        with Image.open(io.BytesIO(cast_files._read_member(cast_files.open_pack(pack_id), member))) as whole:
            part = whole.convert("RGB").crop(tuple(int(round(value * side)) for value, side in zip(box, whole.size * 2)))
        return (part.transpose(Image.ROTATE_90) if row.get("lies") else part).resize((wide, high), Image.LANCZOS)
    for number, colour in enumerate(row.get("rows") or []):
        draw.rectangle((0, high * number / len(row["rows"]), wide, high), fill=_paint(colour))
    for number, colour in enumerate(row.get("columns") or []):
        draw.rectangle((wide * number / len(row["columns"]), 0, wide, high), fill=_paint(colour))
    if row.get("disc"):
        r = high * 0.30
        draw.ellipse((wide / 2 - r, high / 2 - r, wide / 2 + r, high / 2 + r), fill=_paint(row["disc"][1]))
    for colour, thick in zip((row.get("cross") or [])[1:], (0.20, 0.10) if len(row.get("cross") or []) > 2 else (0.18,)):
        draw.rectangle((0, high * (0.5 - thick / 2), wide, high * (0.5 + thick / 2)), fill=_paint(colour))
        draw.rectangle((wide * 0.36 - high * thick / 2, 0, wide * 0.36 + high * thick / 2, high), fill=_paint(colour))
    return out


@lru_cache(maxsize=32)
def _pack_id(pack: str) -> str:
    """Where a pack lies, by its short name."""
    import asset_import

    folder = Path(asset_import.USB_ROOT) / "Synty" / f"POLYGON - {pack}"
    found = sorted(folder.glob("*[Ss]ource*.zip")) if folder.is_dir() else []
    return found[-1].relative_to(asset_import.USB_ROOT).as_posix() if found else ""


def _woven(picture, seed: int = 7):
    """Soft folds, a hem and the threads: a cloth, not a coloured board."""
    import numpy as np
    from PIL import Image

    wide, high = picture.size
    rows, columns = np.mgrid[0:high, 0:wide].astype("f4")
    draw = np.random.default_rng(seed)
    light = 1.0 + 0.045 * np.sin(columns / wide * 11.0 + 1.6 * np.sin(rows / high * 2.2)) + 0.03 * np.sin((columns / wide * 23.0) + rows / high * 1.7)
    light += draw.normal(0.0, 0.014, (high, wide)) + 0.012 * ((rows.astype(int) % 3 == 0) ^ (columns.astype(int) % 3 == 0))
    edge = np.minimum(np.minimum(rows, high - 1 - rows), np.minimum(columns, wide - 1 - columns))
    light *= np.where(edge < min(wide, high) * 0.022, 0.84, 1.0)
    return Image.fromarray(np.clip(np.asarray(picture.convert("RGB"), "f4") * light[..., None], 0, 255).astype("u1"))


def picture(banner: Banner, wide: float = 1.5, turn: int = 0, side: int = 512) -> bytes:
    """The cloth as a PNG, `wide` times as wide as high once it hangs, turned as the model needs it."""
    from PIL import Image, ImageDraw

    size = (side, max(int(side / wide), 64)) if wide >= 1 else (max(int(side * wide), 64), side)
    upright = size[::-1] if turn % 2 else size
    made = None
    if banner.country:
        # A flag that hangs down long lies on its side, as real ones do.
        hangs = upright[1] > upright[0] * 1.2
        made = _national(banner.country, *(upright[::-1] if hangs else upright))
        made = made.transpose(Image.ROTATE_270) if made and hangs else made
        banner = banner if made or banner.colour else Banner(OWN, "shield")
    elif banner.art[1]:
        pack = cast_files.open_pack(banner.art[0])
        with Image.open(io.BytesIO(cast_files._read_member(pack, banner.art[1]))) as whole:
            whole = whole.convert("RGB")
            made = Image.new("RGB", upright, whole.getpixel((whole.width // 2, 2)))
            most = min(upright)
            made.paste(whole.crop((0, 0, whole.width, int(whole.height * 0.97))).resize((most, most), Image.LANCZOS),
                       ((upright[0] - most) // 2, (upright[1] - most) // 2))
    if made is None:
        ground = _paint(banner.colour)
        ink = _DARK if sum(ground) > 480 else _LIGHT
        big = Image.new("RGB", (upright[0] * 2, upright[1] * 2), ground)
        _sign(ImageDraw.Draw(big), banner.sign.split("-")[0], *big.size, ink, ground)
        made = big.resize(upright, Image.LANCZOS)
    made = _woven(made)
    made = made.transpose({1: Image.ROTATE_90, 2: Image.ROTATE_180, 3: Image.ROTATE_270}[turn]) if turn else made
    out = io.BytesIO()
    made.save(out, "PNG", optimize=True)
    return out.getvalue()


def dress(model: dict, banner: Banner | None, assets_root: Path, textures: list[dict]) -> None:
    """Writes the cloth an imported flag shows and names it in its materials."""
    worn = (model.get("normalisation") or {}).get("flag")
    if not worn or not banner:
        return
    data = picture(banner, worn["wide"], worn["turn"])
    texture = f"textures/dex_flag_{hashlib.sha256(data).hexdigest()[:8]}.png"
    if all(item["asset_path"] != texture for item in textures):
        (assets_root / texture).write_bytes(data)
        textures.append({"asset_path": texture, "role": "model", "asset_id": None, "stem": Path(texture).stem, "source": "drawn by DEX",
                         "pack_id": "", "holes": False, "bytes": len(data)})
    model["materials"] = [*(model.get("materials") or []), {"name": worn["name"], "texture": texture, "glass": False}]


# ---------------------------------------------------------------------------
# Marks in pictures many models share
# ---------------------------------------------------------------------------


def marks_of(pack_id: str, member: str, talk: Talk | None = None) -> list[dict]:
    """What has to go from one picture of a pack."""
    pack, name = cast_files.pack_name(pack_id or ""), Path(member or "").stem
    named = talk.named if talk else frozenset()
    return [mark for row in DATA["pictures"] if row["pack"] == pack and re.fullmatch(row["name"], name, re.IGNORECASE)
            for mark in row["marks"]
            if mark["is"] in OFFENDS or not (mark["is"] in named or (mark["is"] == "army" and named))
            or (mark["as"] == "patch" and talk and not talk.patch())]


def clean(pack_id: str, member: str, data: bytes, suffix: str, talk: Talk | None = None) -> tuple[bytes, str]:
    """A picture of a pack without the marks of real countries and without offending signs."""
    marks = marks_of(pack_id, member, talk)
    if not marks:
        return data, suffix
    import numpy as np
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as whole:
            whole.load()
            picture = whole.convert("RGBA" if "A" in whole.getbands() else "RGB")
    except OSError:
        return data, suffix
    boxes = [_pixels(mark["box"], picture.size) for mark in marks]
    pixels = np.asarray(picture).copy()
    for mark, box in zip(marks, boxes):
        left, top, right, bottom = box
        if mark["as"] == "gone":
            pixels[top:bottom, left:right] = _beside(pixels, box, boxes)
        else:
            alone = talk.patch() if talk and mark["as"] == "patch" and mark["is"] not in OFFENDS else ""
            pixels[top:bottom, left:right, :3] = np.asarray(_instead(mark["as"], right - left, bottom - top, alone))
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, "PNG", compress_level=2)
    return out.getvalue(), ".png"


def _pixels(box, size) -> tuple[int, int, int, int]:
    return tuple(min(max(int(round(value * side)), 0), side) for value, side in zip(box, size * 2))


def _instead(kind: str, wide: int, high: int, country: str = ""):
    from PIL import Image, ImageDraw

    ground = {"aid": (58, 128, 78), "paper": (176, 166, 143), "paint": (62, 84, 112), "patch": (74, 80, 74)}.get(kind, (92, 98, 106))
    made = Image.new("RGB", (wide, high), ground)
    draw = ImageDraw.Draw(made)
    if kind == "aid":
        x, y, r = wide / 2, high / 2, min(wide, high) * 0.32
        for a, b in ((r, r * 0.34), (r * 0.34, r)):
            draw.rectangle((x - a, y - b, x + a, y + b), fill=_LIGHT)
    elif country:
        made = _national(country, wide, high) or made
    elif kind in ("patch", "cloth"):
        _sign(draw, "diamond", wide, high, _LIGHT, ground, 0.28)
    return made


def _beside(pixels, box, taken):
    """The paint that lies next to a mark, laid over it: the piece whose rim fits the rim of the hole best."""
    import numpy as np

    left, top, right, bottom = box
    wide, high = right - left, bottom - top
    full_high, full_wide = pixels.shape[:2]
    rim = 3

    def edge(x: int, y: int):
        part = pixels[y - rim:y + high + rim, x - rim:x + wide + rim, :3].astype("i4")
        return np.concatenate([part[:rim].reshape(-1, 3), part[-rim:].reshape(-1, 3),
                               part[rim:-rim, :rim].reshape(-1, 3), part[rim:-rim, -rim:].reshape(-1, 3)])

    def free(x: int, y: int) -> bool:
        return (rim <= x < full_wide - wide - rim and rim <= y < full_high - high - rim
                and not any(x < b[2] and x + wide > b[0] and y < b[3] and y + high > b[1] for b in taken))

    def odd(x: int, y: int, known) -> float:
        """How much of a piece has colours the rim does not have: a number or a sign stands there."""
        part = pixels[y:y + high, x:x + wide, :3].reshape(-1, 3)[::37].astype("i4")
        near = np.abs(part[:, None] - known[None]).max(2).min(1)
        return float((near > 14).mean())

    best = None
    if left >= rim and top >= rim and right + rim < full_wide and bottom + rim < full_high:
        here = edge(left, top)
        known = np.unique(here // 6, axis=0)[:300] * 6 + 3
        for steps in (1.03, 1.3, 1.7, 2.2, 3.0):
            for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
                at = left + int(x * wide * steps), top + int(y * high * steps)
                if free(*at):
                    off = float(np.abs(edge(*at) - here).mean())
                    if best and off >= best[0]:
                        continue
                    off += 300 * odd(*at, known)
                    if best is None or off < best[0]:
                        best = off, at
    if best and best[0] < 16:
        x, y = best[1]
        return pixels[y:y + high, x:x + wide].copy()
    # Nothing beside it fits: each line goes on from its two ends.
    a = pixels[top:bottom, max(left - 2, 0)].astype("f4")[:, None]
    b = pixels[top:bottom, min(right + 1, full_wide - 1)].astype("f4")[:, None]
    part = (np.arange(wide, dtype="f4") >= wide / 2)[None, :, None]
    return np.where(part, b, a).astype(pixels.dtype)


def words(talk: Talk) -> str:
    """One plain sentence for the owner about the flags of the game; empty when it has none."""
    if not talk.banners:
        return ""
    countries = sorted({banner.country for banner in talk.banners.values() if banner.country})
    if countries:
        return ""
    return "The flags in the game show made-up signs, no real country. Name a country in the chat when you want its flag."
