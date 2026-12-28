"""Advertising signs get a picture of their own.

On a billboard of the packs the artists left the face to the game maker: it shows the whole
palette of the pack, hundreds of coloured squares. The import finds such faces, large and flat
with nearly all of the palette on them, and gives them a poster drawn here, lit by itself.
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import glb

PREFIX = "dex:poster"
WHOLE = 0.16                 # a triangle over this much of the palette (0 to 1) shows the palette, not a colour
LEAST = 0.05                 # and it is this much of the model's surface
SIDE = (512, 288)
VERSION = 1

_TYPES = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}


def _numbers(document: dict, binary: bytes, index: int):
    import numpy as np

    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[accessor["type"]]
    kind = np.dtype(_TYPES[accessor["componentType"]])
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    step = view.get("byteStride") or kind.itemsize * width
    raw = np.frombuffer(binary, np.uint8, count=step * (accessor["count"] - 1) + kind.itemsize * width, offset=start)
    lines = np.lib.stride_tricks.as_strided(raw, (accessor["count"], kind.itemsize * width), (step, 1))
    return np.ascontiguousarray(lines).view(kind).reshape(accessor["count"], width)


def _add(document: dict, binary: bytearray, numbers, kind: str, target: int, **more) -> int:
    binary += b"\0" * (-len(binary) % 4)
    data = numbers.tobytes()
    document["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target})
    binary += data
    document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5125 if target == 34963 else 5126,
                                  "count": len(numbers), "type": kind, **more})
    return len(document["accessors"]) - 1


def put_up(path: Path, first: int = 0) -> list[str]:
    """Moves the faces that show a whole palette onto materials of their own, inside the GLB file.

    Returns their names ("dex:poster-2"); [] when the model has none, and then it is not touched.
    """
    import numpy as np

    document, binary = glb.read(path)
    done = {index for index, each in enumerate(document.get("materials") or []) if str(each.get("name") or "").startswith(PREFIX)}
    work, whole = [], 0.0
    for mesh in document.get("meshes") or []:
        for primitive in mesh["primitives"]:
            marks = primitive.get("attributes") or {}
            if primitive.get("material") in done:
                continue
            if primitive.get("mode", 4) != 4 or "TEXCOORD_0" not in marks or "indices" not in primitive or "JOINTS_0" in marks:
                continue
            uv, at = _numbers(document, binary, marks["TEXCOORD_0"]), _numbers(document, binary, marks["POSITION"]).astype("f8")
            face = _numbers(document, binary, primitive["indices"]).reshape(-1, 3).astype("i8")
            if not len(face) or uv.dtype != np.dtype("<f4"):
                continue
            corners, spots = at[face], uv[face]
            across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            area = np.linalg.norm(across, axis=1) / 2
            low, high = spots.min(1), spots.max(1)
            spread = np.prod(high - low, axis=1)
            whole += float(area.sum())
            work.append((mesh, primitive, uv, face, across, area, spread, (low > -0.02).all(1) & (high < 1.02).all(1)))
    if whole <= 0:
        return []
    # On a palette model nearly every face sits on one colour. Bricks and planks repeat, they are no palette.
    plain = sum(float(area[spread < 0.002].sum()) for *_, area, spread, _ in work) / whole
    names: list[str] = []
    if plain < 0.12:
        return []
    more = bytearray(binary)
    for mesh, primitive, uv, face, across, area, spread, inside in work:
        found = (spread > WHOLE) & inside & (area > 1e-9)
        if float(area[found].sum()) < LEAST * whole:
            continue
        # Every flat side is one sign: front and back get a poster each.
        ways = np.round(across[found] / (2 * area[found][:, None]), 1)
        sides = [(way, np.flatnonzero(found)[(ways == way).all(1)]) for way in np.unique(ways, axis=0)]
        spots, taken = uv.copy(), np.zeros(len(face), bool)
        for _, some in sides:
            if float(area[some].sum()) < LEAST * whole / 2:
                continue
            points = np.unique(face[some])
            low, high = spots[points].min(0), spots[points].max(0)
            spots[points] = (spots[points] - low) / np.maximum(high - low, 1e-6)
            names.append(f"{PREFIX}-{(first + len(names)) % len(MOTIFS)}")
            material = next((index for index, each in enumerate(document.setdefault("materials", [])) if each.get("name") == names[-1]), None)
            if material is None:
                material = len(document["materials"])
                document["materials"].append({"name": names[-1]})
            index = _add(document, more, face[some].astype("<u4").reshape(-1, 1), "SCALAR", 34963)
            mesh["primitives"].append({**primitive, "indices": index, "material": material, "_poster": True})
            taken[some] = True
        if not taken.any():
            continue
        coordinates = _add(document, more, spots.astype("<f4"), "VEC2", 34962)
        for each in mesh["primitives"]:
            if each.pop("_poster", False):
                each["attributes"] = {**each["attributes"], "TEXCOORD_0": coordinates}
        primitive["indices"] = _add(document, more, face[~taken].astype("<u4").reshape(-1, 1), "SCALAR", 34963)
        if taken.all():
            mesh["primitives"].remove(primitive)
    if names:
        document["buffers"][0]["byteLength"] = len(more)
        glb.write(path, document, bytes(more))
    return names


# ---------------------------------------------------------------------------
# The posters: big plain shapes, no letters
# ---------------------------------------------------------------------------


def _sunset(draw, wide, high):
    for line in range(high):
        part = line / high
        draw.line((0, line, wide, line), fill=(int(255 - 40 * part), int(150 - 70 * part), int(90 + 60 * part)))
    draw.ellipse((wide * 0.36, high * 0.22, wide * 0.64, high * 0.72), fill=(255, 224, 130))
    draw.rectangle((0, high * 0.68, wide, high), fill=(46, 66, 110))
    for number in range(4):
        draw.rectangle((wide * (0.38 + 0.02 * number), high * (0.72 + 0.06 * number), wide * (0.62 - 0.02 * number), high * (0.735 + 0.06 * number)),
                       fill=(255, 200, 120))
    for x, lean in ((0.14, 1), (0.88, -1)):
        draw.line((wide * x, high, wide * (x + 0.03 * lean), high * 0.34), fill=(28, 40, 60), width=9)
        for turn in range(7):
            angle = math.pi * (0.05 + turn / 6.5)
            draw.line((wide * (x + 0.03 * lean), high * 0.34, wide * (x + 0.03 * lean) + math.cos(angle) * 70, high * 0.34 - math.sin(angle) * 34 + 14),
                      fill=(28, 40, 60), width=7)


def _drink(draw, wide, high):
    draw.rectangle((0, 0, wide, high), fill=(208, 52, 60))
    for number in range(9):
        draw.pieslice((wide * 0.5 - 420, high * 0.5 - 420, wide * 0.5 + 420, high * 0.5 + 420), number * 40, number * 40 + 20, fill=(226, 78, 76))
    draw.polygon([(wide * 0.42, high * 0.30), (wide * 0.58, high * 0.30), (wide * 0.555, high * 0.92), (wide * 0.445, high * 0.92)], fill=(250, 246, 236))
    draw.polygon([(wide * 0.428, high * 0.42), (wide * 0.572, high * 0.42), (wide * 0.555, high * 0.88), (wide * 0.445, high * 0.88)], fill=(250, 176, 60))
    draw.line((wide * 0.52, high * 0.36, wide * 0.60, high * 0.08), fill=(70, 160, 190), width=10)
    for x, y in ((0.46, 0.5), (0.52, 0.56), (0.48, 0.66)):
        draw.rectangle((wide * x, high * y, wide * x + 22, high * y + 22), fill=(255, 226, 160))


def _mountain(draw, wide, high):
    draw.rectangle((0, 0, wide, high), fill=(118, 190, 220))
    draw.ellipse((wide * 0.74, high * 0.12, wide * 0.86, high * 0.34), fill=(255, 240, 190))
    for left, top, right, colour in ((-0.1, 0.30, 0.62, (74, 104, 140)), (0.34, 0.16, 1.06, (52, 78, 116))):
        middle = (left + right) / 2
        draw.polygon([(wide * left, high), (wide * middle, high * top), (wide * right, high)], fill=colour)
        draw.polygon([(wide * (middle - 0.07), high * (top + 0.17)), (wide * middle, high * top), (wide * (middle + 0.07), high * (top + 0.17)),
                      (wide * (middle + 0.02), high * (top + 0.13)), (wide * (middle - 0.02), high * (top + 0.18))], fill=(244, 248, 252))
    draw.rectangle((0, high * 0.86, wide, high), fill=(70, 130, 84))


def _note(draw, wide, high):
    draw.rectangle((0, 0, wide, high), fill=(58, 40, 112))
    for number, colour in enumerate(((240, 92, 150), (250, 170, 80), (90, 200, 210))):
        size = high * (0.92 - 0.24 * number)
        draw.ellipse((wide * 0.5 - size, high * 0.5 - size, wide * 0.5 + size, high * 0.5 + size), outline=colour, width=12)
    for x in (0.44, 0.56):
        draw.ellipse((wide * x - 30, high * 0.62, wide * x + 14, high * 0.78), fill=(255, 255, 255))
        draw.rectangle((wide * x + 5, high * 0.28, wide * x + 14, high * 0.70), fill=(255, 255, 255))
    draw.polygon([(wide * 0.44 + 5, high * 0.28), (wide * 0.56 + 14, high * 0.22), (wide * 0.56 + 14, high * 0.34), (wide * 0.44 + 5, high * 0.40)], fill=(255, 255, 255))


MOTIFS = (_sunset, _drink, _mountain, _note)


def picture(number: int, bright: float = 1.0) -> bytes:
    from PIL import Image, ImageDraw

    small = Image.new("RGB", SIDE)
    MOTIFS[number % len(MOTIFS)](ImageDraw.Draw(small), *SIDE)
    if bright != 1.0:
        small = small.point(lambda value: int(value * bright))
    out = io.BytesIO()
    small.save(out, "PNG", optimize=True)
    return out.getvalue()


def find(path: Path) -> list[str]:
    """`put_up` for the import: an odd file keeps its faces, and two signs do not show the same poster."""
    try:
        return put_up(path, sum(path.stem.encode()))
    except (glb.GlbError, LookupError, ValueError, TypeError, ImportError):
        return []


def dress(model: dict, assets_root: Path, textures: list[dict]) -> None:
    """Writes the posters an imported model shows and names them in its materials."""
    for name in dict.fromkeys((model.get("normalisation") or {}).get("posters") or []):
        number = int(name.rsplit("-", 1)[1])
        texture = f"textures/dex_poster_{number}.png"
        if all(item["asset_path"] != texture for item in textures):
            glow = f"textures/dex_poster_{number}-glow.png"
            (assets_root / texture).write_bytes(picture(number))
            (assets_root / glow).write_bytes(picture(number, 0.55))
            textures.append({"asset_path": texture, "role": "model", "asset_id": None, "stem": f"dex_poster_{number}", "source": "drawn by DEX",
                             "pack_id": "", "holes": False, "glow": glow, "bytes": (assets_root / texture).stat().st_size})
        model["materials"] = [*(model.get("materials") or []), {"name": name, "texture": texture, "glass": False}]
