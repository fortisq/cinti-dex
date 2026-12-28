"""Other colours for the clothes and the hair of one person: a boy with a blue jumper becomes one with a green jumper.

The people of the packs wear one picture with hundreds of small squares of colour. Which squares are the jumper is
written in the model: the faces that hang on the bones of the chest and arms and are not skin. `paint` makes a copy of
the picture for this one person in which only those squares have another colour; light and dark in them stay. Skin,
eyes and everybody else are never touched. `can` says beforehand what can be done, and the adapter calls `dress`.
"""

from __future__ import annotations

import colorsys
import io
import re
from functools import lru_cache
from pathlib import Path

import cast_colour
import cast_files
import cast_picture
import flags

CLOTH = {"red": (178, 44, 42), "orange": (222, 120, 40), "yellow": (232, 186, 62), "green": (62, 134, 66), "blue": (56, 98, 172), "purple": (112, 66, 146),
         "pink": (222, 128, 160), "brown": (112, 74, 48), "black": (44, 44, 50), "white": (232, 230, 224), "grey": (134, 137, 142)}
HAIR = {"brown": (92, 58, 36), "black": (38, 32, 30), "blonde": (218, 178, 104), "red": (168, 74, 34), "grey": (164, 164, 168), "white": (226, 226, 224),
        "pink": (222, 128, 160), "blue": (56, 98, 172), "green": (62, 134, 66), "purple": (112, 66, 146)}
_HEAD, _HAND, _ARM, _BODY, _LEG = (re.compile(pattern) for pattern in (
    r"head|neck|jaw|eye|brow|hair|face", r"hand|finger|thumb|index|middle|ring|pinky", r"shoulder|clavicle|elbow|arm", r"spine|chest|breast", r"hip|pelvis|leg|thigh|calf|knee|skirt|dress"))
_WHERE = {"jumper": "top", "cardigan": "top", "shirt": "top", "jacket": "top", "vest": "body", "suit": "all", "dress": "all", "robe": "all", "bathrobe": "all", "uniform": "all",
          "overalls": "all", "cloak": "top", "trousers": "legs", "skirt": "legs", "shorts": "legs", "clothes": "all", "apron": "all"}
_OVER = ("vest", "jacket", "cardigan", "cloak")       # worn over a shirt: they are painted first
_WILD = ("blue", "green", "purple", "pink")           # hair nobody is born with
THING, FLOWER = "thing", "flower"      # no garment: the thing itself, or what blooms on a plant
LEAST = 0.3                   # so much of the part must wear the garment's colour, else it stays a patchwork
_NEAR = 26                    # squares this alike belong together: the light and the dark side of one jumper


def _parts(model) -> dict:
    """Which faces belong to the head, the hands, the arms ... , after the bone they hang on."""
    import numpy as np

    kinds = []
    for name in model.bones:
        kinds.append(next((number for number, pattern in enumerate((_HAND, _HEAD, _ARM, _BODY, _LEG)) if pattern.search(name)), 5))
    kinds = np.asarray([*kinds, 5])
    kind = kinds[model.bone]
    return {name: kind == number for number, name in enumerate(("hand", "head", "arm", "body", "leg"))}


def _is_skin(rgb) -> object:
    """Faces in a colour skin has; the hands say better which one it is, see _skin."""
    import numpy as np

    red, green, blue = (rgb[..., i].astype("i4") for i in range(3))
    return (red > 60) & (red > green + 8) & (green >= blue - 4) & (red - blue < 125) & (red - blue > 14) & (np.abs(red - 1.28 * green) < 48)


def _groups(rgb, area) -> list[tuple[float, tuple, object]]:
    """The colours of some faces, the largest first: (area, colour, which faces). Shades of one colour are one group."""
    import numpy as np

    left, out = np.ones(len(rgb), bool), []
    while left.any() and len(out) < 8:
        colours, back = np.unique(rgb[left], axis=0, return_inverse=True)
        weight = np.bincount(back.ravel(), area[left], len(colours))
        first = colours[int(weight.argmax())].astype("f4")
        near = left & _like(rgb, first)
        out.append((float(area[near].sum()), tuple(int(value) for value in first), near))
        left &= ~near
    return sorted(out, key=lambda row: -row[0])


def _like(rgb, colour) -> object:
    """The same dye in more or less light: near in colour, or the same hue and darker or lighter."""
    import numpy as np

    one, other = rgb.astype("f4"), np.asarray(colour, "f4")
    close = np.abs(one - other).max(-1) < _NEAR
    light, other_light = np.maximum(one.max(-1), 1.0), max(float(other.max()), 1.0)
    shape = np.abs(one / light[..., None] - other / other_light).max(-1)
    lively = (other.max() - other.min()) / other_light > 0.18
    return close | (shape < (0.09 if lively else 0.05)) & (light / other_light > 0.45) & (light / other_light < 1.9)


def _picture(pack_id: str, texture: str, talk: flags.Talk | None = None):
    """The picture in its own size, without marks of real countries: this one is worn afterwards."""
    from PIL import Image

    data, _ = flags.clean(pack_id, texture, cast_files._read_member(cast_files.open_pack(pack_id), texture), Path(texture).suffix, talk)
    with Image.open(io.BytesIO(data)) as opened:
        picture = opened.convert("RGB")
    picture.thumbnail((2048, 2048), Image.NEAREST)
    return picture


@lru_cache(maxsize=32)
def _read(pack_id: str, member: str, texture: str) -> tuple | None:
    """(mesh, its picture made small, colour of every face, area of every face, its part)."""
    import numpy as np

    model = cast_picture.mesh(pack_id, member)
    if model is None:
        return None
    try:
        picture = cast_colour._picture(pack_id, texture)
    except Exception:                                # noqa: BLE001 - a damaged picture cannot be painted, that is all
        return None
    rgb = cast_picture.colours(model, picture)
    across = np.cross(model.at[:, 1] - model.at[:, 0], model.at[:, 2] - model.at[:, 0])
    return model, picture, rgb, np.linalg.norm(across, axis=1) / 2, _parts(model)


def _skin(rgb, area, parts, at=None):
    """The skin of this one: what the hands are made of, when it can be skin; else whatever looks like skin. Who wears gloves
    has brown hair that looks like skin too: the face is in front, the hair is not (`at`: where the faces are)."""
    skin = _is_skin(rgb)
    hands = parts["hand"]
    if hands.any():
        for size, colour, _ in _groups(rgb[hands], area[hands])[:2]:
            import numpy as np

            if size > 0.3 * float(area[hands].sum()) and bool(_is_skin(np.asarray(colour, "u1")[None])[0]):
                return _like(rgb, colour) & skin
    head = parts["head"] & skin
    if at is not None and head.any():
        import numpy as np

        found = [(float(np.average(at[head][near][..., 1].mean(1), weights=area[head][near] + 1e-9)), colour) for size, colour, near in _groups(rgb[head], area[head]) if size > 0.12 * float(area[head].sum())]
        if len(found) > 1:
            face = min(found)[1]                     # who comes in looks to -y
            return skin & ~(head & ~_like(rgb, face))
    return skin


def _hair(read: tuple, skin) -> object | None:
    """The faces of the hair on a head, None when there is none to be seen."""
    import numpy as np

    model, _, rgb, area, parts = read
    top, there = model.at[..., 2].max(), parts["head"] & ~skin
    if not there.any():
        return None
    # Eyes and teeth are small and white, the hat sits on top: hair is the largest colour that people have.
    for size, found, near in _groups(rgb[there], area[there]):
        if cast_colour.name_of(*found) in _WILD or size < 0.1 * float(area[there].sum()):
            continue
        faces = np.flatnonzero(there)[near]
        if model.at[faces][..., 2].max() > top - 0.06 * (top - model.at[..., 2].min()):
            return faces
    return None


def _garment(what: str, colour: str, read: tuple) -> object | None:
    """The faces that shall have another colour, None when they cannot be told."""
    import numpy as np

    model, _, rgb, area, parts = read
    if what in (THING, FLOWER):                      # its largest colour that is no black edge; of a flower none of its leaves
        for size, found, near in _groups(rgb, area):
            name = cast_colour.name_of(*found)
            if name != "black" and size >= (0.1 if what == FLOWER else 0.25) * float(area.sum()) and not (what == FLOWER and name in ("green", "brown")):
                return np.flatnonzero(near)
        return None
    skin = _skin(rgb, area, parts)
    if not model.bones:                              # a piece of hair on its own: all of it that is not a ribbon
        size, _, near = _groups(rgb, area)[0]
        return np.flatnonzero(near) if what == "hair" else None
    if what == "hair":
        # Dark brown hair above gloved hands looks like skin; then the strap of an eye patch would be taken for the hair.
        better = _skin(rgb, area, parts, model.at)
        one = _hair(read, skin)
        if bool((better == skin).all()):
            return one
        two = _hair(read, better)
        if one is None or two is None:
            return two
        high = [float(np.average(model.at[faces][..., 2].mean(1), weights=area[faces] + 1e-9)) for faces in (one, two)]
        colour = rgb[two].astype("f4")
        lively = 1 - float(colour.min(-1).mean()) / max(float(colour.max(-1).mean()), 1.0)       # a helmet of grey steel is no hair
        return two if lively > 0.3 and (high[1] > high[0] or len(two) > 3 * len(one)) else one
    if what not in _WHERE:
        return None
    where = _WHERE[what]
    there = {"top": parts["body"] | parts["arm"], "body": parts["body"], "legs": parts["leg"], "all": parts["body"] | parts["arm"] | parts["leg"]}[where] & ~skin
    if not there.any():
        return None
    arms = parts["arm"] & ~skin
    if what in ("shirt", "jumper") and float(area[arms].sum()) > 0.25 * float(area[there].sum()):      # under a waistcoat its sleeves say which it is
        sleeve = _groups(rgb[arms], area[arms])[0][1]
        return np.flatnonzero(there & _like(rgb, sleeve))
    if what == "apron":                              # hangs in front from the chest down to the legs; the trousers and a dress do not
        deep = model.at[..., 1].mean(1)              # who comes in looks to -y
        middle = float(np.average(deep[there], weights=area[there] + 1e-9))
        for size, _, near in _groups(rgb[there], area[there]):
            faces = np.flatnonzero(there)[near]
            high, low, sleeve = (float(area[faces][parts[part][faces]].sum()) for part in ("body", "leg", "arm"))
            if size > 0.2 * float(area[there].sum()) and min(high, low) > 0.15 * size and sleeve < 0.1 * size and float(area[faces][deep[faces] > middle].sum()) < 0.35 * size:
                return faces
        return None
    whole = float(area[there].sum())
    size, _, near = _groups(rgb[there], area[there])[0]
    return np.flatnonzero(there)[near] if size >= LEAST * whole else None


def _spots(uv, wide: int, high: int):
    """The points of the picture some faces show: corners, middles of the sides and the middle."""
    import numpy as np

    a, b, c = uv[:, 0], uv[:, 1], uv[:, 2]
    points = np.concatenate([a, b, c, (a + b) / 2, (b + c) / 2, (a + c) / 2, (a + b + c) / 3])
    x = (points[:, 0] % 1.0 * wide).astype("i8") % wide
    y = ((1.0 - points[:, 1] % 1.0) * high).astype("i8") % high
    return x, y


def _field(pixels, x, y, near_to):
    """All of the squares the points lie in: grown from the points over pixels of the same dye."""
    import numpy as np

    high, wide = pixels.shape[:2]
    whole = np.zeros((high, wide), bool)
    edge = max(high, wide) // 8                      # a square of a palette is never wider than that
    top, left = max(int(y.min()) - edge, 0), max(int(x.min()) - edge, 0)
    part = pixels[top:int(y.max()) + edge, left:int(x.max()) + edge]
    mask = np.zeros(part.shape[:2], bool)
    mask[y - top, x - left] = True
    free = _like(part, near_to)
    mask &= free
    for _ in range(edge):
        grown = mask.copy()
        grown[1:] |= mask[:-1]
        grown[:-1] |= mask[1:]
        grown[:, 1:] |= mask[:, :-1]
        grown[:, :-1] |= mask[:, 1:]
        grown &= free
        if grown.sum() == mask.sum():
            break
        mask = grown
    whole[top:top + part.shape[0], left:left + part.shape[1]] = mask
    return whole


def _plan(read: tuple, wishes: tuple) -> list[tuple[str, str, object]]:
    """Which faces each wish is about; without those that cannot be told or whose squares the skin wears too."""
    import numpy as np

    model, _, rgb, area, parts = read
    out, taken, skin = [], np.zeros(len(rgb), bool), _skin(rgb, area, parts, model.at)
    cells = np.floor(model.uv.mean(1) % 1.0 * 128).astype("i8") @ np.asarray([1, 128])
    for what, colour in sorted(wishes, key=lambda wish: wish[0] not in _OVER):
        faces = _garment(what, colour, read) if colour in (HAIR if what == "hair" else CLOTH) else None
        if faces is None or taken[faces].any():
            continue
        if model.bones and what not in (THING, FLOWER) and np.isin(cells[faces], cells[skin]).mean() > 0.35:
            continue
        taken[faces] = True
        out.append((what, colour, faces))
        if what == "hair" and not model.bones:       # pink hair with green and yellow strands: not one of them stays
            groups = _groups(rgb, area)
            if cast_colour.name_of(*groups[0][1]) in _WILD:
                out += [(what, colour, np.flatnonzero(near)) for _, _, near in groups[1:]]
    return out


def plain(pack_id: str, member: str, texture: str | None, what: str) -> float:
    """0 to 1: how much of a garment has one colour. Of a striped jumper only every other stripe can be painted."""
    try:
        read = _read(pack_id, member, str(texture or ""))
        faces = _garment(what, "", read) if read else None
        if faces is None:
            return 0.0
        _, _, rgb, area, parts = read
        skin = _skin(rgb, area, parts)
        zone = parts["leg"] if _WHERE.get(what) == "legs" else parts["body"] if what == "vest" else parts["body"] | parts["arm"]
        if what in ("shirt", "jumper") and float(area[parts["arm"] & ~skin].sum()) > 0.25 * float(area[zone & ~skin].sum()):
            zone = parts["arm"]                      # what a waistcoat covers does not count
        there = zone & ~skin if read[0].bones and what != "hair" else area > 0
        mine = [face for face in faces if there[face]]
        return 1.0 if what == "hair" else min(float(area[mine].sum()) / max(float(area[there].sum()), 1e-9), 1.0)
    except Exception:                                # noqa: BLE001
        return 0.0


@lru_cache(maxsize=512)
def can(pack_id: str, member: str, texture: str | None, wishes: tuple) -> tuple:
    """Which of these wishes this model can be painted with."""
    if not texture or not wishes:
        return ()
    try:
        read = _read(pack_id, member, texture)
        return tuple(dict.fromkeys((what, colour) for what, colour, _ in _plan(read, wishes))) if read else ()
    except Exception:                                # noqa: BLE001 - then it keeps its own colours
        return ()


def _painted(pack_id: str, member: str, texture: str, wishes: tuple, talk: flags.Talk | None = None):
    """The picture with these wishes: (("jumper", "green"), ("hair", "grey"))."""
    import numpy as np
    from PIL import Image

    read = _read(pack_id, member, texture)
    plan = _plan(read, wishes) if read else []
    if not plan:
        return None
    model, _, rgb, _, _ = read
    picture = _picture(pack_id, texture, talk)
    before = np.asarray(picture)
    after = before.astype("f4").copy()
    for what, colour, faces in plan:
        usual = np.median(rgb[faces], 0)
        field = _field(before, *_spots(model.uv[faces], picture.width, picture.height), usual)
        light = before[field].astype("f4").max(-1) / max(float(usual.max()), 24.0)
        after[field] = np.clip(np.asarray((HAIR if what == "hair" else CLOTH)[colour], "f4") * np.clip(light, 0.45, 1.3)[:, None], 0, 255)
    return Image.fromarray(after.astype("u1"))


# The planets of the shelf come with a map of black sea and white land only; without colours they would wear the picture of the ships.
PLANET = "Planet_Land_Mask_01.png"
PLANETS = {"blue": ((44, 98, 170), (96, 150, 78)), "orange": ((150, 74, 44), (214, 146, 84)), "purple": ((70, 52, 116), (156, 120, 190)), "green": ((36, 96, 92), (126, 172, 92)),
           "red": ((112, 40, 34), (196, 96, 64)), "yellow": ((186, 132, 60), (232, 204, 140)), "grey": ((92, 94, 102), (164, 164, 168)), "white": ((120, 160, 196), (232, 238, 244)),
           "brown": ((96, 66, 48), (170, 130, 94)), "pink": ((160, 84, 120), (228, 172, 190)), "black": ((34, 34, 42), (88, 84, 92))}


def _planet(pack_id: str, texture: str, colour: str):
    import numpy as np
    from PIL import Image

    land = np.asarray(_picture(pack_id, texture).resize((1024, 1024))).astype("f4")[..., :1] / 255
    sea, coast = (np.asarray(each, "f4") for each in PLANETS.get(colour, PLANETS["blue"]))
    return Image.fromarray(np.clip(sea * (1 - land) + coast * land, 0, 255).astype("u1"))


def paint(pack_id: str, member: str, texture: str, wishes: tuple, talk: flags.Talk | None = None):
    """The picture this one wears instead; None when it cannot be done."""
    try:
        if texture.endswith(PLANET):
            return _planet(pack_id, texture, wishes[0][1])
        return _painted(pack_id, member, texture, tuple(tuple(wish) for wish in wishes), talk)
    except Exception:                                # noqa: BLE001
        return None


def dress(model: dict, asset: dict, assets_root: Path, textures: list[dict], talk: flags.Talk | None = None) -> None:
    """The adapter's part: whoever has "x-dye" gets a picture of his own, and his hair ("x-wears") keeps or gets its colour."""
    before, dex = str(model.get("texture") or ""), asset.get("dex") or {}
    if not before.startswith("textures/"):
        return
    name = re.sub(r"[^a-z0-9]+", "-", str(model["role"]).lower()).strip("-")
    wishes, member = asset.get("x-dye"), str(asset.get("x-dye-from") or "")
    picture = paint(str(dex.get("pack_id") or ""), str(dex.get("member_path") or ""), member, wishes, talk) if wishes and member else None
    if picture is not None:
        model["texture"] = _keep(picture, f"textures/dyed-{name}.png", before, assets_root, textures, dark=not any(wish[0] in (THING, FLOWER) for wish in wishes))
    for worn in (model.get("normalisation") or {}).get("gear") or []:
        piece = (asset.get("x-wears") or {}).get(worn.get("part"))
        if not piece:
            continue
        known = next((each["texture"] for each in model.get("materials") or [] if each["name"] == worn["material"]), before)
        colour = piece.get("dye")
        dyed = paint(piece["pack_id"], piece["member_path"], piece["texture"], (("hair", colour),), talk) if colour else None
        texture = _keep(dyed, f"textures/dyed-{name}-hair.png", known, assets_root, textures, dark=True) if dyed is not None else known
        if texture != known or known == before and model["texture"] != before:
            model["materials"] = [each for each in model.get("materials") or [] if each["name"] != worn["material"]] + [
                {"name": worn["material"], "texture": texture, "glass": False}]


def _keep(picture, name: str, like: str, assets_root: Path, textures: list[dict], *, dark: bool) -> str:
    """`dark`: hair and clothes in another colour do not shine at night in the old one, see night_lights."""
    picture.save(assets_root / name)
    own = next((texture for texture in textures if texture.get("asset_path") == like), None)
    if own:
        textures.append({**own, "asset_path": name, "asset_id": None, "role": "model", "stem": Path(name).stem, "holes": False, "dark": dark, "bytes": (assets_root / name).stat().st_size})
    return name
