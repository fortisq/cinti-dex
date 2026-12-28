"""Look inside a Synty pack: is the model there, what colours it, how big is it, can it move.

The packs are zip files on the asset drive and are only ever read. Every pack has a
MaterialList text file that says which texture each model uses; the model file itself
knows its size and bones. Both are remembered, so a pack is opened once.
"""

from __future__ import annotations

import re
import struct
import zipfile
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import config
import fbx_size


def pack_name(pack_id: str) -> str:
    """"Synty/POLYGON - War Pack/POLYGON_War_SourceFiles_v4.zip" -> "War Pack"."""
    parts = pack_id.split("/")
    return parts[1].removeprefix("POLYGON - ") if len(parts) > 2 else parts[0]


class Pack(NamedTuple):
    path: Path
    members: dict[str, zipfile.ZipInfo]
    pictures: dict[str, str]                     # plain texture name -> member
    painted: dict[str, tuple[str, ...]]          # model name -> texture names in the pack's list
    main: str | None                             # the colour texture most models use


class Facts(NamedTuple):
    """What the file itself says about a model."""
    texture: str | None          # its main colour texture, a member of the same pack
    clean: bool                  # that one texture is enough for the whole model
    size: tuple[float, float, float]     # metres: width, depth, height as the file says
    bones: frozenset[str]
    points: int = 0


def same_shape(one: Facts, other: Facts) -> bool:
    """Whether two files hold the same model, whatever they are called."""
    return bool(one.points) and one.points == other.points and all(
        abs(a - b) <= 0.02 * max(a, b) for a, b in zip(sorted(one.size), sorted(other.size)))


def there(pack_id: str, member: str) -> bool:
    """Whether this file can be read from its pack right now."""
    pack = open_pack(pack_id)
    return pack is not None and member in pack.members


_SAME_WORD = {"veh": "vehicle", "vehicles": "vehicle", "chr": "character",
              "characters": "character", "wep": "weapon", "weapons": "weapon"}
_FILLER = {"polygon", "poly", "texture", "textures", "tex", "mat", "material"}
_NOT_COLOUR = re.compile(r"normal|nrml|emiss|emmis|mask|metal|smooth|rough|alpha|height|_ao", re.I)
# Slots that need no texture of their own: windows, glows, engine defaults.
_NO_TEXTURE = re.compile(r"glass|^fx|_fx|default|sprites|hidden|window", re.I)


def _picture_name(text: str) -> str:
    """One spelling for "PolygonWar_Texture_01.png" and the material "PolygonWar_Mat_01"."""
    text = re.sub(r"\.(png|tga|psd|jpe?g|tif)$", "", text.strip(), flags=re.IGNORECASE)
    words = re.findall(r"[a-z]+|\d+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower())
    return "".join(_SAME_WORD.get(word, word) for word in words if word not in _FILLER)


def _model_name(stem: str) -> str:
    return re.sub(r"^(SK|SM)_", "", stem, flags=re.IGNORECASE).lower()


def _read_painted(text: str) -> dict[str, tuple[str, ...]]:
    """Which textures each model uses, from the MaterialList file every pack has."""
    painted: dict[str, list[str]] = {}
    model = None
    for line in text.splitlines():
        label, _, value = line.strip().partition(":")
        value = value.strip()
        if label == "Prefab Name":
            model = painted.setdefault(_model_name(value), [])
        elif label == "Slot" and model is not None:
            inside = re.search(r"\(([^()]*)\)\s*$", value)
            material = value[:inside.start()].strip() if inside else value
            named = inside.group(1).strip() if inside else ""     # "Signs 1" is a picture, "No texture" matches none
            if not _NO_TEXTURE.search(material):
                model.append(f"{named}|{material}")
    return {name: tuple(slots) for name, slots in painted.items()}


def _main_picture(pictures: dict[str, str], used: Counter, unnamed: int = 0) -> str | None:
    """The pack's own colour texture. `unnamed` uses of it went by a name no picture has: the pack
    calls it "PolygonHorrorMansion_01_A" in its list and PolygonHorror_Texture_01_A.png on disk."""
    if used and used.most_common(1)[0][1] >= unnamed:
        return used.most_common(1)[0][0]
    good = [member for member in pictures.values()
            if re.search(r"(poly|texture|dungeon|character)[^/]*_01(_[ab])?\.png$", member, re.I)]
    return min(good, key=lambda member: (
        not re.search(r"(poly|dungeon)[^/]*$", member, re.I), "/fx/" in member.lower() or "vehicle" in member.lower(),
        not re.search(r"_a\.png$", member, re.I), len(member.rsplit("/", 1)[-1]), member), default=None)


def open_pack(pack_id: str) -> Pack | None:
    """The pack's contents, or None when the archive cannot be reached right now."""
    try:
        return _open_pack(str(Path(config.USB_ROOT) / pack_id))
    except (OSError, zipfile.BadZipFile):
        return None


@lru_cache(maxsize=64)
def _open_pack(path: str) -> Pack:
    painted: dict[str, tuple[str, ...]] = {}
    with zipfile.ZipFile(path) as archive:
        members = {info.filename: info for info in archive.infolist()}
        for member in members:
            if re.search(r"materiallist[^/]*\.txt$", member, re.IGNORECASE):
                painted.update(_read_painted(archive.read(member).decode("utf-8", "replace")))
    pictures: dict[str, str] = {}
    for member in sorted(members, key=len):
        if member.lower().endswith(".png") and not _NOT_COLOUR.search(member.rsplit("/", 1)[-1]):
            pictures.setdefault(_picture_name(member.rsplit("/", 1)[-1]), member)
    uses = Counter(slot for slots in painted.values() for slot in slots)
    used: Counter = Counter()
    for slot, count in uses.items():
        if found := _find_picture(pictures, slot):
            used[found] += count
    unnamed = max((count for slot, count in uses.items()
                   if "poly" in slot.lower() and not _find_picture(pictures, slot)), default=0)
    return Pack(Path(path), members, pictures, painted, _main_picture(pictures, used, unnamed))


def _find_picture(pictures: dict[str, str], slot: str) -> str | None:
    """The texture of a "texture|material" slot, by either name; else the one picture whose name ends like it: "Cards_Spades_01" is playingCards_Spades.png."""
    names = [_picture_name(part) for part in slot.split("|") if part]
    if found := next((pictures[name] for name in names if name in pictures), None):
        return found
    for name in (re.sub(r"0*1$", "", name) for name in names):
        alike = {picture for known, picture in pictures.items() if known.endswith(name)} if len(name) > 7 else ()
        if len(alike) == 1:
            return alike.pop()
    return None


def _read_member(pack: Pack, member: str) -> bytes:
    """One file out of the zip, without reading the whole table of contents again."""
    info = pack.members[member]
    with pack.path.open("rb") as handle:
        handle.seek(info.header_offset)
        header = handle.read(30)
        name_size, extra_size = struct.unpack("<HH", header[26:30])
        handle.seek(name_size + extra_size, 1)
        raw = handle.read(info.compress_size)
    if info.compress_type == zipfile.ZIP_DEFLATED:
        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    elif info.compress_type != zipfile.ZIP_STORED:
        raise zipfile.BadZipFile(f"unsupported compression in {pack.path.name}")
    if zlib.crc32(raw) != info.CRC:
        raise zipfile.BadZipFile(f"{member} is damaged")
    return raw


def read_facts(pack_id: str, member: str) -> Facts | None:
    """What the model file says, or None when it cannot be read from its pack."""
    try:
        return _read_facts(str(Path(config.USB_ROOT) / pack_id), member)
    except (OSError, KeyError, ValueError, struct.error, zlib.error, zipfile.BadZipFile):
        return None


@lru_cache(maxsize=1024)
def _read_facts(path: str, member: str) -> Facts:
    pack = _open_pack(path)
    measured = fbx_size.read(_read_member(pack, member))
    if measured is None:
        raise ValueError(f"{member} is not a readable model")
    stem = _model_name(member.rsplit("/", 1)[-1].rsplit(".", 1)[0])
    slots = pack.painted.get(stem) or [
        name for name in measured.textures if not _NOT_COLOUR.search(name)]
    found: Counter = Counter()
    for slot in slots:
        picture = _find_picture(pack.pictures, slot)
        if picture is None and re.search(r"poly|_a\b", slot, re.IGNORECASE):
            picture = pack.main           # the pack's own texture under an older name
        found[picture] += 1
    texture, uses = next(((name, count) for name, count in found.most_common() if name),
                         (pack.main, 0))
    # Repeating bricks and bark are laid on by a shader, so one texture is not enough there.
    clean = bool(texture) and uses >= 0.8 * sum(found.values()) > 0 and not re.search(
        r"brick|plaster|triplanar|noise|gradient|planks|wall_|roof_", texture, re.IGNORECASE)
    return Facts(texture, clean, measured[:3], measured.bones, measured.points)


# Metres; only used when the file cannot be measured.
_USUAL_HEIGHT = {"character": 1.8, "vehicle": 2.5, "building": 5.0, "prop": 1.0, "nature": 3.0}
# These packs hold many files that were exported a hundred times too small (a 9 m tree
# measures 9 cm). In them, anything whose longest side is under this many metres is one.
_SHRUNK_PACKS = {"City Pack", "Dungeon Pack", "Heist Pack", "Pirate Pack", "Samurai Pack",
                 "War Pack"}
_SHRUNK_BELOW = {"character": 0.3, "vehicle": 0.6, "building": 0.6, "prop": 0.06, "nature": 0.3}


def can_move(facts: Facts) -> bool:
    """Whether the animation clips fit this skeleton (the converter's core bones)."""
    bones = {bone.lower() for bone in facts.bones}
    return all(bones.intersection(names) for names in (
        ("hips", "pelvis"), ("spine_01",), ("shoulder_l", "upperarm_l"),
        ("shoulder_r", "upperarm_r"), ("elbow_l", "lowerarm_l"), ("elbow_r", "lowerarm_r"),
        ("upperleg_l", "thigh_l"), ("upperleg_r", "thigh_r"), ("lowerleg_l", "calf_l"),
        ("lowerleg_r", "calf_r")))


def real_size(pack_id: str, kind: str, facts: Facts) -> tuple[float, ...]:
    """Width, depth and height in metres, also when the pack was exported too small."""
    shrunk = pack_name(pack_id) in _SHRUNK_PACKS and max(facts.size) < _SHRUNK_BELOW[kind]
    return tuple(side * (100 if shrunk else 1) for side in facts.size)


def real_height(pack_id: str, kind: str, facts: Facts | None) -> float:
    if facts is None or not max(facts.size):
        return _USUAL_HEIGHT[kind]
    return round(max(real_size(pack_id, kind, facts)[2], 0.01), 2)
