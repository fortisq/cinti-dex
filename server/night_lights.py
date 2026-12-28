"""What shines in the dark: lit windows, lamps, headlights, signs.

Most Synty packs have, beside each colour picture, a second one of the same layout that is
black except where the artist wants light. `picture_of` finds it, `add` puts it beside the
imported colour pictures; the host (actors.rs) lets it shine when the sky gets dark. No
picture, no pack, no light: then everything is as before.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Iterable
from pathlib import Path

import cast_files
from cast_words import singular

SIDE = 1024                  # pixels; a few flat squares need no more
MOST_BRIGHT = 70             # of 255 on average; a picture brighter than this is no picture of lamps
_SHINES = re.compile(r"emm?iss?i(?:on|ve)|emmisive|emmision", re.IGNORECASE)
_FILLER = {"polygon", "poly", "texture", "tex", "mat", "material", "alt", "source", "file", "pack", "background"}


def _parts(stem: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", _SHINES.sub(" ", stem))
    return re.findall(r"[a-z]+|\d+", text.lower())


def _key(member: str, pack: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """What a picture is for ("land vehicle") and its number and letter, without the pack's own name."""
    own = {singular(word) for word in _parts(pack)} | {"".join(_parts(pack))}
    own |= {"".join(pair) for pair in zip(_parts(pack), _parts(pack)[1:])}
    words, numbers = set(), []
    for part in _parts(member.rsplit("/", 1)[-1].rsplit(".", 1)[0]):
        if part.isdigit() or len(part) == 1:
            numbers.append(part.lstrip("0") or "0")
        elif singular(part) not in own | _FILLER:
            words.add({"veh": "vehicle", "char": "character", "chr": "character"}.get(part, singular(part)))
    return frozenset(words), tuple(numbers)


def picture_of(members: Iterable[str], texture: str, pack: str) -> str | None:
    """The light picture that belongs to a colour picture of a pack: same layout, same number if there is one."""
    words, numbers = _key(texture, pack)
    found = []
    for member in members:
        name = member.rsplit("/", 1)[-1]
        if not _SHINES.search(name) or "mask" in name.lower() or not name.lower().endswith(".png"):
            continue
        for_what, own = _key(member, pack)
        nameless = not {part for part in _parts(name.rsplit(".", 1)[0]) if len(part) > 1} - _FILLER
        if nameless and "/" in member:       # "Leaves/emissive.png" is for leaves, not for rocks
            for_what = _key(member.rsplit("/", 2)[-2], pack)[0]
        if for_what == words:
            alike = next((i for i, (a, b) in enumerate(zip(numbers, own)) if a != b), min(len(numbers), len(own)))
            # "PolygonShops_Texture_01_Emissive" before a nameless "Emissive_01" in the pack of the shops.
            found.append((-alike, nameless, len(name), member))
    return min(found)[3] if found else None


def _small(data: bytes) -> bytes | None:
    from PIL import Image

    with Image.open(io.BytesIO(data)) as picture:
        picture = picture.convert("RGB")
        light = picture.convert("L").resize((64, 64), Image.BOX)
        if picture.getbbox() is None or sum(light.tobytes()) / 4096 > MOST_BRIGHT:
            return None
        if max(picture.size) > SIDE:
            picture = picture.resize((SIDE, SIDE), Image.BOX)
        out = io.BytesIO()
        picture.save(out, "PNG", optimize=True)
        return out.getvalue()


def add(textures: list[dict], assets_root: Path, *, read: Callable[[str, str], bytes] | None = None) -> None:
    """Writes the light picture of every imported colour picture beside it and notes it as "glow"."""
    for texture in textures:
        # The file name as the artist wrote it: "PolygonCity" is two words, "polygoncity" one.
        pack_id, name = texture.get("pack_id"), str(texture.get("source") or "").rsplit(":", 1)[-1]
        if not pack_id or not name or texture.get("dark") or str(texture.get("role") or "").startswith("ground"):
            continue
        try:
            pack = cast_files.open_pack(pack_id)
            member = pack and picture_of(pack.members, name, cast_files.pack_name(pack_id))
            data = member and _small(read(pack_id, member) if read else cast_files._read_member(pack, member))
        except (OSError, ValueError, KeyError, ImportError):
            continue                                       # a game without lit windows is still a game
        if data:
            path = Path(texture["asset_path"])
            texture["glow"] = path.with_name(f"{path.stem}-glow.png").as_posix()
            (assets_root / texture["glow"]).write_bytes(data)
