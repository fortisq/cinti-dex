"""Finished GLB model files: read them, pose them, and join one to a bone of another.

Blender does the heavy work once per model; these small corrections need no second
Blender run. Matrices are sixteen numbers in glTF order, column after column.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
_WIDTH = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class GlbError(ValueError):
    pass


def read(path: Path) -> tuple[dict, bytes]:
    """The JSON part and the binary part of a GLB file."""
    data = Path(path).read_bytes()
    if data[:4] != b"glTF" or data[16:20] != b"JSON":
        raise GlbError(f"{Path(path).name} is not a GLB file")
    end = 20 + int.from_bytes(data[12:16], "little")
    document = json.loads(data[20:end].decode("utf-8"))
    size = int.from_bytes(data[end:end + 4], "little")
    return document, data[end + 8:end + 8 + size]


def write(path: Path, document: dict, binary: bytes) -> None:
    text = json.dumps(document, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    chunks = len(text).to_bytes(4, "little") + b"JSON" + text
    if binary:
        binary += b"\0" * (-len(binary) % 4)
        chunks += len(binary).to_bytes(4, "little") + b"BIN\0" + binary
    Path(path).write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(chunks)) + chunks)


# -- matrices ----------------------------------------------------------------

def multiply(a, b) -> tuple[float, ...]:
    return tuple(sum(a[row + 4 * k] * b[k + 4 * column] for k in range(4))
                 for column in range(4) for row in range(4))


def matrix(translation=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0, 1.0),
           scale=(1.0, 1.0, 1.0)) -> tuple[float, ...]:
    x, y, z, w = rotation
    turn = ((1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)),
            (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)),
            (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)))
    columns = [(*(value * scale[i] for value in turn[i]), 0.0) for i in range(3)]
    return (*columns[0], *columns[1], *columns[2], *translation, 1.0)


def inverse(m) -> tuple[float, ...]:
    """The inverse of a matrix that only moves, turns and scales."""
    (a, b, c), (d, e, f), (g, h, i) = m[0:3], m[4:7], m[8:11]
    size = a * (e * i - f * h) - d * (b * i - c * h) + g * (b * f - c * e)
    if abs(size) < 1e-18:
        raise GlbError("a bone is squashed flat")
    turn = [(e * i - f * h) / size, (c * h - b * i) / size, (b * f - c * e) / size,
            (f * g - d * i) / size, (a * i - c * g) / size, (c * d - a * f) / size,
            (d * h - e * g) / size, (b * g - a * h) / size, (a * e - b * d) / size]
    move = [-sum(turn[row + 3 * k] * m[12 + k] for k in range(3)) for row in range(3)]
    return (*turn[0:3], 0.0, *turn[3:6], 0.0, *turn[6:9], 0.0, *move, 1.0)


def looking(direction) -> tuple[float, ...]:
    """Turns +Z towards a direction, keeping +Y as upright as it can be."""
    length = math.sqrt(sum(value * value for value in direction)) or 1.0
    z = [value / length for value in direction]
    side = math.hypot(z[0], z[2]) or 1.0
    x = [z[2] / side, 0.0, -z[0] / side]
    y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
    return (*x, 0.0, *y, 0.0, *z, 0.0, 0.0, 0.0, 0.0, 1.0)


# -- skeletons ---------------------------------------------------------------

def rows(document: dict, binary: bytes, index: int) -> list[tuple[float, ...]]:
    accessor = document["accessors"][index]
    if accessor["componentType"] != 5126:
        raise GlbError("only animations in floating point numbers can be read")
    view = document["bufferViews"][accessor["bufferView"]]
    width = _WIDTH[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    step = view.get("byteStride") or 4 * width
    return [struct.unpack_from(f"<{width}f", binary, start + step * row)
            for row in range(accessor["count"])]


def pose(document: dict, binary: bytes, clip: str | None = None,
         part: float = 0.5) -> dict[str, tuple[float, ...]]:
    """Where every named node is in the model: at rest, or at a part of a clip."""
    nodes = document.get("nodes") or []
    local = [{"translation": node.get("translation") or (0.0, 0.0, 0.0),
              "rotation": node.get("rotation") or (0.0, 0.0, 0.0, 1.0),
              "scale": node.get("scale") or (1.0, 1.0, 1.0)} for node in nodes]
    if clip is not None:
        animation = next((item for item in document.get("animations") or []
                          if item.get("name") == clip), None)
        if animation is None:
            raise GlbError(f"there is no clip {clip}")
        for channel in animation["channels"]:
            target, sampler = channel["target"], animation["samplers"][channel["sampler"]]
            if target.get("path") in ("translation", "rotation", "scale"):
                values = rows(document, binary, sampler["output"])
                local[target["node"]][target["path"]] = values[int((len(values) - 1) * part)]
    places: dict[str, tuple[float, ...]] = {}
    roots = {index for scene in document.get("scenes") or [] for index in scene.get("nodes") or []}
    waiting = [(index, IDENTITY) for index in sorted(roots)]
    while waiting:
        index, above = waiting.pop()
        node = nodes[index]
        place = multiply(above, node.get("matrix") or matrix(**local[index]))
        places.setdefault(str(node.get("name") or index), place)
        waiting += [(child, place) for child in node.get("children") or []]
    return places


def bounds(document: dict) -> tuple[list[float], list[float]]:
    """The box around all meshes of a model."""
    places = pose(document, b"")
    low, high = [math.inf] * 3, [-math.inf] * 3
    for index, node in enumerate(document.get("nodes") or []):
        if "mesh" not in node:
            continue
        place = places[str(node.get("name") or index)]
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            box = document["accessors"][primitive["attributes"]["POSITION"]]
            for corner in range(8):
                point = [(box["max"] if corner >> axis & 1 else box["min"])[axis] for axis in range(3)]
                for axis in range(3):
                    value = place[12 + axis] + sum(place[4 * k + axis] * point[k] for k in range(3))
                    low[axis], high[axis] = min(low[axis], value), max(high[axis], value)
    if low[0] > high[0]:
        raise GlbError("the model has no meshes")
    return low, high


def attach(document: dict, binary: bytes, bone: str, other: dict, other_binary: bytes,
           place, name: str, material: int | None = 0) -> bytes:
    """Hang all meshes of another model on a bone; they wear the given material, or with None
    the materials and pictures they bring.

    Changes the document and returns the new binary part.
    """
    parent = next((node for node in document["nodes"] if node.get("name") == bone), None)
    if parent is None:
        raise GlbError(f"there is no bone {bone}")
    binary += b"\0" * (-len(binary) % 4)
    first_view, first_accessor = len(document["bufferViews"]), len(document["accessors"])
    document["bufferViews"] += [
        {**view, "buffer": 0, "byteOffset": view.get("byteOffset", 0) + len(binary)}
        for view in other["bufferViews"]]
    document["accessors"] += [
        {**accessor, "bufferView": accessor["bufferView"] + first_view}
        for accessor in other["accessors"]]
    brought = _bring_materials(document, other, first_view) if material is None else 0
    places = pose(other, other_binary)
    for index, node in enumerate(other["nodes"]):
        if "mesh" not in node:
            continue
        primitives = [{
            "attributes": {key: value + first_accessor
                           for key, value in primitive["attributes"].items() if not key.startswith(("JOINTS_", "WEIGHTS_"))},      # it hangs on one bone
            **({"indices": primitive["indices"] + first_accessor} if "indices" in primitive else {}),
            **({"material": brought + primitive["material"]} if material is None and "material" in primitive
               else {"material": material or 0} if document.get("materials") else {}),
        } for primitive in other["meshes"][node["mesh"]]["primitives"]]
        document["meshes"].append({"name": name, "primitives": primitives})
        document["nodes"].append({
            "name": name, "mesh": len(document["meshes"]) - 1,
            "matrix": list(multiply(place, places[str(node.get("name") or index)]))})
        parent.setdefault("children", []).append(len(document["nodes"]) - 1)
    binary += other_binary
    document["buffers"] = [{"byteLength": len(binary)}]
    return binary


def _bring_materials(document: dict, other: dict, first_view: int) -> int:
    """Copy the materials of another model with their pictures; the number of the first one."""
    first = {key: len(document.setdefault(key, [])) for key in ("materials", "textures", "images", "samplers")}

    def moved(value):
        """Every "index" in a material is the number of a texture."""
        if isinstance(value, dict):
            return {key: inner + first["textures"] if key == "index" else moved(inner) for key, inner in value.items()}
        return value

    document["images"] += [{**image, **({"bufferView": image["bufferView"] + first_view} if "bufferView" in image else {})}
                           for image in other.get("images") or []]
    document["samplers"] += other.get("samplers") or []
    document["textures"] += [{**texture, **{key: texture[key] + first[many] for key, many in
                                            (("source", "images"), ("sampler", "samplers")) if key in texture}}
                             for texture in other.get("textures") or []]
    document["materials"] += [moved(material) for material in other.get("materials") or []]
    for key in ("samplers", "images", "textures", "materials"):
        if not document[key]:
            del document[key]                          # an empty list is not allowed in the file
    return first["materials"]
