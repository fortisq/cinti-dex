"""Give soldiers the helmet and the rifle that lie next to them in their pack.

Packs sell a soldier, his helmet and his rifle as separate models; without this a game
shows bald, unarmed men. The grip comes from an aiming clip: the rifle lies where that
clip puts the right hand and points at the left one.
"""

from __future__ import annotations

import re
from pathlib import Path

import glb

# The archive has no rifle movements. A drawn bow is held the same way: left arm forward,
# right hand at the cheek.
AIM_CLIP = (
    "Synty/ANIMATION - Bow Combat/ANIMATION_Bow_Combat_SourceFiles_v1.zip",
    "SourceFiles/Animations/Polygon/Neutral/Standing/Aim/A_POLY_BOW_Stand_Aiming_Drawn_Neut.fbx")
GRIP_METRES = 0.09  # from the wrist to the middle of the fist

_ARMED = re.compile(
    r"soldier|trooper|infantry|rifle|gunner|marine|sniper|commando|mercenar|swat|militia"
    r"|guerrilla|insurgent", re.IGNORECASE)
_RIFLE = re.compile(r"^s[mk]_wep_(\w+_)?(assault)?rifle(_assault|_laser|_plasma|_base)?_\d+$")
_HELMET = re.compile(r"^s[mk]_cha?r_attach_(\w+_)?helmet(_\w+)?_\d+$")
_OTHER = re.compile(
    r"gold|toy|hunting|sniper|barrel|body|stock|stack|flask|shellstrip|pilot|bombsuit|tank"
    r"|football|riot|sport|hair|visor|glass|goggle|face|broken|cat_")


def is_armed(role: str, asset: dict) -> bool:
    """Does this character carry a rifle? The cast may say so itself with `x-armed`."""
    if "x-armed" in asset:
        return bool(asset["x-armed"])
    return bool(_ARMED.search(f"{role} {asset.get('name') or ''} {_stem(asset)}"))


def choose(role: str, asset: dict, members: list[str]) -> dict[str, str]:
    """The pack's helmet and rifle that suit this soldier best; nothing without a rifle.

    Opponents get the second best, so the two sides do not look the same.
    """
    own = _words(_stem(asset))
    second = re.search(r"enemy|hostile|opponent", role) is not None

    def pick(pattern: re.Pattern) -> str | None:
        fits = []
        for member in members:
            stem = Path(member).stem.lower()
            words = _words(stem)
            if (not member.lower().endswith(".fbx") or not pattern.match(stem)
                    or _OTHER.search(stem)
                    or "female" in words and "female" not in own
                    or "male" in words and "female" in own):
                continue
            fits.append((-len(words & own), stem, member))
        fits.sort()
        best = [member for score, _, member in fits if score == fits[0][0]]
        return best[1 if second and len(best) > 1 else 0] if best else None

    rifle, helmet = pick(_RIFLE), pick(_HELMET)
    if not rifle:
        return {}
    return {"rifle": rifle, **({"helmet": helmet} if helmet else {})}


def equip(soldier: Path, gear: dict[str, dict], *, height: float, scale: float | None = None) -> list[dict]:
    """Hang the gear on the bones of a finished GLB character.

    Gear is {"helmet": {"model": GLB file, "texture": its picture or ""}, "rifle": ...}.
    `scale`: how much larger the person became than his pack has him; his hair and face grow with him.
    Returns what fitted as [{"part", "material", "texture"}].
    """
    document, binary = glb.read(soldier)
    worn = []

    def hang(part: str, bone: str, place) -> bytes:
        texture, material = gear[part]["texture"], 0
        materials = document.setdefault("materials", [{"name": "dex:body"}])
        if texture:
            material = len(materials)
            materials.append({"name": f"dex:{part} {texture}"})
        worn.append({"part": part, "texture": texture, "material": materials[material].get("name")})
        return glb.attach(document, binary, bone, *glb.read(gear[part]["model"]), place,
                          f"dex_{part}", material)

    names = {str(node.get("name") or "").lower(): str(node.get("name") or "")
             for node in document.get("nodes") or []}
    rest = glb.pose(document, binary)
    size = height / 1.8
    head = names.get("head")
    if "helmet" in gear and head:
        place = rest[head]
        # Someone whose head reaches higher than a bare one already wears something.
        if height - place[13] < 0.27 * size:
            stand = glb.matrix(translation=place[12:15], scale=(size,) * 3)
            binary = hang("helmet", head, glb.multiply(glb.inverse(place), stand))
    for part in ("hair", "face", "eyes", "brows", "hat"):     # sold beside the person, see cast_hair; not under a helmet
        if part in gear and head and not (part in ("hair", "hat") and any(item["part"] == "helmet" for item in worn)):
            place, grown = rest[head], scale or size
            x, y, z = gear[part].get("from") or (0.0, 0.0, 0.0)      # where the head is in the file of the piece, z up and looking to -y
            stand = glb.matrix(translation=[at - grown * off for at, off in zip(place[12:15], (x, z, -y))], scale=(grown,) * 3)
            binary = hang(part, head, glb.multiply(glb.inverse(place), stand))
    right, left = names.get("hand_r"), names.get("hand_l")
    if "hand" in gear and right:
        place = _in_the_fist(rest, right, _fingers(document, right), gear["hand"]["model"], size)
        if place:
            binary = hang("hand", right, glb.multiply(glb.inverse(rest[right]), place))
    if "rifle" in gear and right and left:
        aiming = glb.pose(document, binary, "attack")
        wrist, other = aiming[right][12:15], aiming[left][12:15]
        ahead = [b - a for a, b in zip(wrist, other)]
        reach = sum(value * value for value in ahead) ** 0.5
        if reach > 0.3 * size:  # else this is no aiming pose
            grip = [a + b / reach * GRIP_METRES * size for a, b in zip(wrist, ahead)]
            stand = glb.multiply(glb.matrix(translation=grip),
                                 glb.multiply(glb.looking(ahead), glb.matrix(scale=(size,) * 3)))
            binary = hang("rifle", right, glb.multiply(glb.inverse(aiming[right]), stand))
    if worn:
        glb.write(soldier, document, binary)
    return worn


def _fingers(document: dict, hand: str) -> tuple[str, str]:
    """The names of the first finger and thumb bone of this hand, "" without them. Every pack calls them
    differently ("middle_01_r", "Finger_01.001"), but they always hang on the hand."""
    nodes = document.get("nodes") or []
    below = next((list(node.get("children") or []) for node in nodes if node.get("name") == hand), [])
    finger, thumbs = "", []
    while below:                              # from the wrist outwards, so the first ones come first
        found = [str(nodes[index].get("name") or "") for index in below]
        thumbs += [name for name in found if "thumb" in name.lower()]
        for says, but in (("middle", "thumb"), ("finger", "index"), ("ring", "thumb"), ("index", "thumb")):
            finger = finger or next((name for name in found if says in name.lower() and but not in name.lower()), "")
        below = [child for index in below for child in nodes[index].get("children") or []]
    return finger, (thumbs[1:] or thumbs or [""])[0]


def _in_the_fist(rest: dict, hand: str, fingers: tuple[str, str], model: Path, size: float):
    """Where a sword stands that this hand holds: its grip in the fist, the blade out on the thumb's side.

    The artists put the origin of a weapon where it is held, and its long side along one axis.
    """
    finger, thumb = fingers
    if not finger or not thumb:
        return None
    wrist = rest[hand][12:15]
    ahead = _unit([b - a for a, b in zip(wrist, rest[finger][12:15])])
    side = [b - a for a, b in zip(wrist, rest[thumb][12:15])]
    along = sum(a * b for a, b in zip(side, ahead))
    out = _unit([a - along * b for a, b in zip(side, ahead)])
    if not ahead or not out:
        return None
    low, high = glb.bounds(glb.read(model)[0])
    spread = [b - a for a, b in zip(low, high)]
    long = max(range(3), key=lambda axis: spread[axis])
    flat = min(range(3), key=lambda axis: spread[axis])
    if long == flat:
        return None
    edge = 3 - long - flat
    sign = 1.0 if abs(high[long]) >= abs(low[long]) else -1.0      # the blade is the longer end
    columns: list[list[float]] = [[], [], []]
    columns[long] = [value * sign for value in out]
    columns[edge] = list(ahead)                                    # the edge cuts forwards
    a, b = columns[(flat + 1) % 3], columns[(flat + 2) % 3]
    columns[flat] = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    grip = [a + b * GRIP_METRES * size for a, b in zip(wrist, ahead)]
    # A staff or a spear is held near its middle, whatever its origin says.
    if low[long] < 0 < high[long] or spread[long] < 0.01:
        shift = [0.0, 0.0, 0.0]
    else:
        hold = low[long] + 0.12 * spread[long] if sign > 0 else high[long] - 0.12 * spread[long]
        shift = [-value * hold for value in columns[long]]
    return (*[v * size for v in columns[0]], 0.0, *[v * size for v in columns[1]], 0.0, *[v * size for v in columns[2]], 0.0,
            *[a + b * size for a, b in zip(grip, shift)], 1.0)


def _unit(way: list[float]) -> list[float]:
    length = sum(value * value for value in way) ** 0.5
    return [value / length for value in way] if length > 1e-6 else []


def _words(stem: str) -> set[str]:
    """What a file name says beyond its kind and number."""
    return {word for word in stem.split("_")
            if not word.isdigit() and word not in ("sk", "sm", "chr", "char", "wep", "attach")}


def _stem(asset: dict) -> str:
    return Path(str((asset.get("dex") or {}).get("member_path") or "")).stem.lower()
