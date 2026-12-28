"""Read the true size, bones and texture names of a binary FBX file without opening Blender.

Models in the asset library are drawn at real scale, so the file itself knows how tall a
tank is. Only the parts of the format needed for that are read: the scene units, the
mesh points, the transform of every mesh and which part hangs under which.
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from array import array
from typing import Iterator, NamedTuple

MAGIC = b"Kaydara FBX Binary  \x00"

_Matrix = tuple[tuple[float, float, float, float], ...]      # three rows of four
_IDENTITY: _Matrix = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0))
_NUMBERS = {b"C": "<B", b"B": "<B", b"Y": "<h", b"I": "<i", b"F": "<f", b"D": "<d", b"L": "<q"}
_ROTATION_ORDERS = ("xyz", "xzy", "yzx", "yxz", "zxy", "zyx")


class FbxFacts(NamedTuple):
    width: float                 # metres, left to right
    depth: float                 # metres, front to back
    height: float                # metres
    bones: frozenset[str]
    textures: tuple[str, ...]    # file names the artist linked
    points: int = 0              # of all its meshes; tells two models of the same size apart


class _Node(NamedTuple):
    name: bytes
    values: list
    start: int
    end: int


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.header = "<QQQB" if struct.unpack_from("<I", data, 23)[0] >= 7500 else "<IIIB"
        self.header_size = struct.calcsize(self.header)

    def nodes(self, start: int, end: int) -> Iterator[_Node]:
        while start < end:
            after, count, length, name_size = struct.unpack_from(self.header, self.data, start)
            if after == 0:
                return
            at = start + self.header_size
            name = self.data[at:at + name_size]
            values_at = at + name_size
            yield _Node(name, self._values(values_at, count), values_at + length, after)
            start = after

    def children(self, node: _Node) -> Iterator[_Node]:
        return self.nodes(node.start, node.end)

    def _values(self, at: int, count: int) -> list:
        out = []
        for _ in range(count):
            kind = self.data[at:at + 1]
            at += 1
            if kind in _NUMBERS:
                out.append(struct.unpack_from(_NUMBERS[kind], self.data, at)[0])
                at += struct.calcsize(_NUMBERS[kind])
            elif kind in (b"S", b"R"):
                size = struct.unpack_from("<I", self.data, at)[0]
                out.append(self.data[at + 4:at + 4 + size])
                at += 4 + size
            elif kind in (b"f", b"d", b"l", b"i", b"b"):
                _, packed, size = struct.unpack_from("<III", self.data, at)
                out.append((kind, packed, at + 12, size))       # unpacked only when needed
                at += 12 + size
            else:
                raise ValueError("not a readable FBX file")
        return out

    def numbers(self, value: tuple) -> array:
        kind, packed, at, size = value
        raw = self.data[at:at + size]
        out = array(kind.decode(), zlib.decompress(raw) if packed else raw)
        if sys.byteorder == "big":
            out.byteswap()
        return out


def _times(a: _Matrix, b: _Matrix) -> _Matrix:
    return tuple(tuple(
        a[r][0] * b[0][c] + a[r][1] * b[1][c] + a[r][2] * b[2][c] + (a[r][3] if c == 3 else 0.0)
        for c in range(4)) for r in range(3))


def _move(v, sign: float = 1.0) -> _Matrix:
    return ((1.0, 0.0, 0.0, sign * v[0]), (0.0, 1.0, 0.0, sign * v[1]), (0.0, 0.0, 1.0, sign * v[2]))


def _stretch(v) -> _Matrix:
    return ((v[0], 0.0, 0.0, 0.0), (0.0, v[1], 0.0, 0.0), (0.0, 0.0, v[2], 0.0))


def _turn(degrees, order: str = "xyz") -> _Matrix:
    out = _IDENTITY
    for axis in order:                     # the first axis of the order is applied first
        angle = math.radians(degrees["xyz".index(axis)])
        c, s = math.cos(angle), math.sin(angle)
        out = _times({
            "x": ((1.0, 0.0, 0.0, 0.0), (0.0, c, -s, 0.0), (0.0, s, c, 0.0)),
            "y": ((c, 0.0, s, 0.0), (0.0, 1.0, 0.0, 0.0), (-s, 0.0, c, 0.0)),
            "z": ((c, -s, 0.0, 0.0), (s, c, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0)),
        }[axis], out)
    return out


def _turn_back(degrees) -> _Matrix:
    m = _turn(degrees)
    return tuple((m[0][r], m[1][r], m[2][r], 0.0) for r in range(3))


def _placement(settings: dict[bytes, list]) -> tuple[_Matrix, _Matrix]:
    """Where a part sits under its parent, and the extra shift of only its own mesh."""
    def vector(name: bytes, default: float = 0.0) -> list:
        return (settings.get(name) or [default] * 3)[:3]

    order = _ROTATION_ORDERS[int((settings.get(b"RotationOrder") or [0])[0]) % 6]
    pivot, scale_pivot = vector(b"RotationPivot"), vector(b"ScalingPivot")
    out = _IDENTITY
    for step in (
            _move(vector(b"Lcl Translation")), _move(vector(b"RotationOffset")), _move(pivot),
            _turn(vector(b"PreRotation")), _turn(vector(b"Lcl Rotation"), order),
            _turn_back(vector(b"PostRotation")), _move(pivot, -1.0),
            _move(vector(b"ScalingOffset")), _move(scale_pivot),
            _stretch(vector(b"Lcl Scaling", 1.0)), _move(scale_pivot, -1.0)):
        out = _times(out, step)
    own = _times(_times(_move(vector(b"GeometricTranslation")),
                        _turn(vector(b"GeometricRotation"))),
                 _stretch(vector(b"GeometricScaling", 1.0)))
    return out, own


def _settings(reader: _Reader, node: _Node) -> dict[bytes, list]:
    for child in reader.children(node):
        if child.name == b"Properties70":
            return {row.values[0]: row.values[4:] for row in reader.children(child) if row.values}
    return {}


def _plain(value: bytes) -> str:
    return value.split(b"\x00", 1)[0].decode("utf-8", "replace")


def read(data: bytes) -> FbxFacts | None:
    """Size, bones and texture names; None when the file is not a binary FBX with a mesh."""
    if not data.startswith(MAGIC):
        return None
    try:
        return _read(_Reader(data))
    except (struct.error, zlib.error, ValueError, IndexError, TypeError, RecursionError):
        return None


def _read(reader: _Reader) -> FbxFacts | None:
    unit, up = 1.0, 1
    boxes: dict[int, tuple] = {}
    models: dict[int, tuple[_Matrix, _Matrix]] = {}
    bones, textures = set(), {}
    parents: dict[int, int] = {}
    owners: list[tuple[int, int]] = []
    count = 0
    for top in reader.nodes(len(MAGIC) + 6, len(reader.data)):
        if top.name == b"GlobalSettings":
            settings = _settings(reader, top)
            unit = float((settings.get(b"UnitScaleFactor") or [1.0])[0])
            up = int((settings.get(b"UpAxis") or [1])[0])
        elif top.name == b"Objects":
            for item in reader.children(top):
                if item.name == b"Geometry" and item.values[2] == b"Mesh":
                    for child in reader.children(item):
                        if child.name == b"Vertices":
                            points = reader.numbers(child.values[0])
                            count += len(points) // 3
                            if len(points) >= 3:
                                axes = [points[axis::3] for axis in range(3)]
                                boxes[item.values[0]] = tuple((min(a), max(a)) for a in axes)
                            break
                elif item.name == b"Model":
                    models[item.values[0]] = _placement(_settings(reader, item))
                    if item.values[2] in (b"LimbNode", b"Root", b"Null"):
                        bones.add(_plain(item.values[1]))
                elif item.name == b"Texture":
                    for child in reader.children(item):
                        if child.name in (b"RelativeFilename", b"FileName") and child.values[0]:
                            name = _plain(child.values[0]).replace("\\", "/").rsplit("/", 1)[-1]
                            textures[name] = True
        elif top.name == b"Connections":
            for link in reader.children(top):
                if link.values[0] == b"OO":
                    child, parent = link.values[1:3]
                    if child in boxes:
                        owners.append((child, parent))
                    elif child in models and parent in models:
                        parents[child] = parent
    low, high = [math.inf] * 3, [-math.inf] * 3
    for box_id, model_id in owners:
        if model_id not in models:
            continue
        world, own = models[model_id]
        world = _times(world, own)
        above, seen = parents.get(model_id), {model_id}
        while above is not None and above not in seen:
            seen.add(above)
            world = _times(models[above][0], world)
            above = parents.get(above)
        for corner in range(8):
            point = [boxes[box_id][axis][corner >> axis & 1] for axis in range(3)]
            for axis in range(3):
                row = world[axis]
                value = row[0] * point[0] + row[1] * point[1] + row[2] * point[2] + row[3]
                low[axis] = min(low[axis], value)
                high[axis] = max(high[axis], value)
    if low[0] == math.inf:
        return None
    size = [(high[axis] - low[axis]) * unit / 100.0 for axis in range(3)]
    front = 1 if up == 2 else 2
    return FbxFacts(round(size[0], 3), round(size[front], 3), round(size[up], 3),
                    frozenset(bones), tuple(textures), count)
