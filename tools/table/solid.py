"""Shapes for the finished pieces of the table package: turned on a lathe, sawn out with a round edge, modelled like clay.
Only numbers (numpy); the result is written as one GLB file whose meshes and materials have plain names.

Lengths are metres, up is +Y. `grain`: how many metres one picture of the wood covers; its lines run along u."""
from __future__ import annotations

import json
import math
import struct

import numpy as np

TAU = math.tau


class Piece:
    """Triangles, each with what it is made of."""

    def __init__(self):
        self.parts = {}  # surface: list of (corners [n,3,3], uv [n,3,2], normals [n,3,3])

    def add(self, surface, corners, uv, crease=38.0, normals=None):
        corners, uv = np.asarray(corners, float), np.asarray(uv, float)
        size = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
        keep = size > 1e-13
        corners, uv = corners[keep], uv[keep]
        normals = soften(corners, crease) if normals is None else np.asarray(normals, float)[keep]
        self.parts.setdefault(surface, []).append((corners, uv, normals))
        return self

    def join(self, other, turn=np.eye(3), at=(0, 0, 0), size=1.0, as_=None):
        turn, at = np.asarray(turn, float), np.asarray(at, float)
        for surface, list_ in other.parts.items():
            for corners, uv, normals in list_:
                self.parts.setdefault((as_ or {}).get(surface, surface), []).append((corners * size @ turn.T + at, uv, normals @ turn.T))
        return self

    def whole(self):
        return {surface: tuple(np.concatenate([one[n] for one in list_]) for n in range(3)) for surface, list_ in self.parts.items()}

    def box(self):
        points = np.concatenate([one[0].reshape(-1, 3) for list_ in self.parts.values() for one in list_])
        return points.min(0), points.max(0)


def soften(corners, crease):
    """The normal of every corner: the mean of the faces around it that bend by less than `crease` degrees."""
    face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    flat = face / np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-18)
    keys = np.round(corners.reshape(-1, 3) / 2e-6).astype(np.int64)
    _, which = np.unique(keys, axis=0, return_inverse=True)
    which = which.reshape(-1)
    order = np.argsort(which, kind="stable")
    out = np.zeros((len(which), 3))
    limit = math.cos(math.radians(crease))
    # How wide the corner of a face is there: large faces do not pull more than small ones.
    a = corners[:, [1, 2, 0]] - corners
    b = corners[:, [2, 0, 1]] - corners
    wide = np.arccos(np.clip((a * b).sum(2) / np.maximum(np.linalg.norm(a, axis=2) * np.linalg.norm(b, axis=2), 1e-18), -1, 1)).reshape(-1)
    start = 0
    ids = which[order]
    ends = np.append(np.nonzero(np.diff(ids))[0] + 1, len(ids))
    for end in ends:
        group = order[start:end]
        n = flat[group // 3]
        near = (n @ n.T) >= limit
        out[group] = near @ (n * wide[group, None])
        start = end
    out = out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-18)
    return out.reshape(-1, 3, 3)


def grid(points, uv, closed=False):
    """Rows of points become triangles. [rows, columns, 3]"""
    a, b, c, d = points[:-1, :-1], points[:-1, 1:], points[1:, 1:], points[1:, :-1]
    ua, ub, uc, ud = uv[:-1, :-1], uv[:-1, 1:], uv[1:, 1:], uv[1:, :-1]
    corners = np.concatenate([np.stack([a, b, c], 2).reshape(-1, 3, 3), np.stack([a, c, d], 2).reshape(-1, 3, 3)])
    maps = np.concatenate([np.stack([ua, ub, uc], 2).reshape(-1, 3, 2), np.stack([ua, uc, ud], 2).reshape(-1, 3, 2)])
    return corners, maps


def lathe(piece, surface, profile, sides=48, grain=0.10, crease=32.0, flat=False, warp=None, part=(0.0, 1.0), start=0.0):
    """`profile`: (radius, up) from the bottom to the top, the outside to the right of the way. `flat`: the wood lies like a
    slice of a plank; else its lines run upwards. `warp(angle, radius, up)` bends it. `part`: only this piece of the round."""
    profile = np.array(profile, float)
    n = max(2, round(sides * (part[1] - part[0])))
    angle = np.linspace(part[0], part[1], n + 1) * TAU + start
    r, y = np.repeat(profile[:, :1], n + 1, 1), np.repeat(profile[:, 1:], n + 1, 1)
    if warp:
        r, y = warp(angle[None, :], r, y)
    points = np.stack([np.cos(angle) * r, y, -np.sin(angle) * r], 2)
    if flat:
        uv = np.stack([points[..., 0], points[..., 2]], 2) / grain
    else:
        around = max(1.0, round(TAU * profile[:, 0].max() / grain))
        uv = np.stack([y / grain, np.repeat((angle / TAU * around)[None, :], len(profile), 0)], 2)
    if part == (0.0, 1.0):
        points[:, -1] = points[:, 0]
    return piece.add(surface, *grid(points, uv), crease=crease)


def ears(outline):
    """A polygon as triangles."""
    points = [np.array(p, float) for p in outline]
    area = sum(points[n - 1][0] * points[n][1] - points[n][0] * points[n - 1][1] for n in range(len(points)))
    left = list(range(len(points))) if area > 0 else list(range(len(points)))[::-1]
    cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    out = []
    while len(left) > 3:
        for n in range(len(left)):
            i, j, k = left[n - 1], left[n], left[(n + 1) % len(left)]
            a, b, c = points[i], points[j], points[k]
            if cross(a, b, c) <= 1e-16:
                continue
            if any(min(cross(a, b, points[m]), cross(b, c, points[m]), cross(c, a, points[m])) > -1e-16 for m in left if m not in (i, j, k)):
                continue
            out.append((i, j, k))
            left.pop(n)
            break
        else:
            left.pop(0)
    out.append(tuple(left))
    return out


def inwards(outline, by):
    """The outline moved towards its inside."""
    p = np.array(outline, float)
    area = (np.roll(p, 1, 0)[:, 0] * p[:, 1] - p[:, 0] * np.roll(p, 1, 0)[:, 1]).sum()
    way = np.roll(p, -1, 0) - p
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-15)
    side = np.stack([-way[:, 1], way[:, 0]], 1) * (1 if area > 0 else -1)
    both = side + np.roll(side, 1, 0)
    both /= np.maximum(np.linalg.norm(both, axis=1, keepdims=True), 1e-9)
    return p + both * (by / np.clip((both * side).sum(1), 0.45, 1))[:, None]


def sawn(piece, surface, outline, thick, edge=0.0008, steps=2, grain=0.10, crease=40.0, sides=None):
    """An outline (x, y) sawn out of a board `thick` metres deep in z, its middle at z 0, with round edges."""
    outline = np.array(outline, float)
    if (np.roll(outline, 1, 0)[:, 0] * outline[:, 1] - outline[:, 0] * np.roll(outline, 1, 0)[:, 1]).sum() < 0:
        outline = outline[::-1]
    turns = [math.pi / 2 * step / steps for step in range(steps + 1)]
    front = [(inwards(outline, edge * (1 - math.cos(a))), thick / 2 - edge * (1 - math.sin(a))) for a in turns]
    ring = [(p, -z) for p, z in front[::-1]] + front
    points = np.stack([np.concatenate([np.column_stack([p, np.full(len(p), z)]), [[*p[0], z]]]) for p, z in ring])
    long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.roll(outline, -1, 0) - outline, axis=1))])
    uv = np.stack([np.repeat(long[None], len(points), 0), points[..., 2]], 2) / grain
    piece.add(sides or surface, *grid(points, uv), crease=crease)
    top = front[-1][0]
    cut = ears(top)
    for z, turned in ((thick / 2, False), (-thick / 2, True)):
        tri = np.array([[top[i] for i in (one[::-1] if turned else one)] for one in cut])
        piece.add(surface, np.concatenate([tri, np.full(tri.shape[:2] + (1,), z)], 2), tri / grain, crease=crease)
    return piece


def block(piece, surface, low, high, edge=0.004, grain=0.6, crease=50.0, along=0):
    """A bar with broken edges. `along`: the axis its wood runs along."""
    low, high = np.array(low, float), np.array(high, float)
    edge = min(edge, (high - low).min() * 0.45)
    middle, half = (low + high) / 2, (high - low) / 2
    corners, maps = [], []
    axes = [(0, 1, 2), (1, 2, 0), (2, 0, 1)]
    inner = half - edge

    def put(points):
        points = np.array(points)
        n = np.cross(points[1] - points[0], points[2] - points[0])
        if n @ points.mean(0) < 0:
            points = points[::-1]
            n = -n
        main = int(np.argmax(np.abs(n)))
        u = along if along != main else (along + 1) % 3
        v = 3 - main - u
        at = np.stack([points[:, u], points[:, v]], 1) / grain
        for k in range(1, len(points) - 1):
            corners.append(points[[0, k, k + 1]])
            maps.append(at[[0, k, k + 1]])
    for a, b, c in axes:
        for s in (-1, 1):
            q = []
            for t, w in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = np.zeros(3)
                p[a], p[b], p[c] = s * half[a], t * inner[b], w * inner[c]
                q.append(p)
            put(q)
        for t in (-1, 1):
            for w in (-1, 1):
                q = []
                for s, (kb, kc) in ((-1, (half, inner)), (1, (half, inner)), (1, (inner, half)), (-1, (inner, half))):
                    p = np.zeros(3)
                    p[a], p[b], p[c] = s * inner[a], t * kb[b], w * kc[c]
                    q.append(p)
                put(q)
    for s in (-1, 1):
        for t in (-1, 1):
            for w in (-1, 1):
                sign = np.array([s, t, w])
                put([sign * np.where(np.arange(3) == k, half, inner) for k in range(3)])
    corners = np.array(corners) + middle
    return piece.add(surface, corners, np.array(maps) + 0.37 * middle[(along + 1) % 3] / grain, crease=crease)


# -- like clay ---------------------------------------------------------------
def blend(a, b, soft):
    """Two shapes that flow into each other."""
    h = np.clip(0.5 + 0.5 * (b - a) / soft, 0, 1)
    return b + (a - b) * h - soft * h * (1 - h)


def ball(p, at, size, turn=0.0):
    """An egg: its middle, its three half sizes, turned in the plane of x and y."""
    d = p - np.array(at, float)
    c, s = math.cos(turn), math.sin(turn)
    d = np.stack([d[..., 0] * c + d[..., 1] * s, -d[..., 0] * s + d[..., 1] * c, d[..., 2]], -1)
    size = np.array(size, float)
    k = np.linalg.norm(d / size, axis=-1)
    return (k - 1) * size.min() * np.maximum(k, 0.2) / np.maximum(np.linalg.norm(d / size ** 2, axis=-1) * size.min(), 1e-9)


def limb(p, a, b, ra, rb, flat=1.0):
    """A round bar from a to b that gets thinner; `flat` presses it in z."""
    a, b = (np.array((*one, 0.0)[:3], float) for one in (a, b))
    q = p * np.array([1, 1, 1 / flat])
    ab = b - a
    t = np.clip(((q - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(q - a - t[..., None] * ab, axis=-1) - (ra + (rb - ra) * t)


def clay(piece, surface, shape, low, high, cell, grain=0.10, crease=None):
    """The skin of a shape given as a distance: one point in each cell that the skin crosses, moved onto it."""
    low, high = np.array(low, float), np.array(high, float)
    count = np.ceil((high - low) / cell).astype(int) + 1
    axes = [low[k] + np.arange(count[k]) * cell for k in range(3)]
    space = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
    value = shape(space)
    inside = value < 0
    corners = np.stack([inside[i:count[0] - 1 + i, j:count[1] - 1 + j, k:count[2] - 1 + k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], -1)
    skin = corners.any(-1) & ~corners.all(-1)
    number = np.full(skin.shape, -1)
    number[skin] = np.arange(skin.sum())
    at = low + (np.argwhere(skin) + 0.5) * cell

    def slope(points):
        h = cell * 0.4
        g = np.stack([shape(points + h * e) - shape(points - h * e) for e in np.eye(3)], -1)
        return g / np.maximum(np.linalg.norm(g, axis=-1, keepdims=True), 1e-12)
    first = at.copy()
    for _ in range(6):
        at = at - slope(at) * np.clip(shape(at), -cell, cell)[:, None] * 0.8
    at = np.clip(at, first - cell * 0.9, first + cell * 0.9)
    normal = slope(at)
    faces = []
    for axis in range(3):
        b, c = (axis + 1) % 3, (axis + 2) % 3
        one, two = [slice(None)] * 3, [slice(None)] * 3
        one[axis], two[axis] = slice(0, -1), slice(1, None)
        crossing = inside[tuple(one)] != inside[tuple(two)]
        cells = np.argwhere(crossing)
        cells = cells[(cells[:, b] > 0) & (cells[:, c] > 0) & (cells[:, b] < count[b] - 1) & (cells[:, c] < count[c] - 1)]
        out = inside[tuple(cells.T)]
        quad = []
        for db, dc in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            q = cells.copy()
            q[:, b] += db
            q[:, c] += dc
            quad.append(number[tuple(q.T)])
        quad = np.stack(quad, 1)
        quad[~out] = quad[~out][:, ::-1]
        quad = quad[(quad >= 0).all(1)]
        faces += [quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]]
    faces = np.concatenate(faces)
    tri = at[faces]
    uv = np.stack([tri[..., 1], tri[..., 0] + tri[..., 2] * 0.35], -1) / grain
    return piece.add(surface, tri, uv, crease=crease or 38.0, normals=None if crease else normal[faces])


# -- the file ----------------------------------------------------------------
def write(path, pieces, tangents=True):
    """One GLB: a mesh for each piece, a primitive for each surface."""
    blob, views, accessors, meshes, nodes, names = bytearray(), [], [], [], [], []

    def store(data, kind, target, extra=None):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, "target": target})
        blob.extend(data.tobytes())
        code = {np.dtype("float32"): 5126, np.dtype("uint32"): 5125, np.dtype("uint16"): 5123}[data.dtype]
        accessors.append({"bufferView": len(views) - 1, "componentType": code, "count": len(data), "type": kind, **(extra or {})})
        return len(accessors) - 1
    total = 0
    for name, piece in pieces.items():
        primitives = []
        for surface, (corners, uv, normals) in piece.whole().items():
            if surface not in names:
                names.append(surface)
            flat = np.concatenate([corners.reshape(-1, 3), normals.reshape(-1, 3), uv.reshape(-1, 2)], 1)
            keys = np.round(flat / np.array([1e-6] * 3 + [2e-3] * 3 + [1e-4] * 2)).astype(np.int64)
            _, first, which = np.unique(keys, axis=0, return_index=True, return_inverse=True)
            which = which.reshape(-1)
            points = flat[first]
            index = which.reshape(-1, 3)
            index = index[(index[:, 0] != index[:, 1]) & (index[:, 1] != index[:, 2]) & (index[:, 0] != index[:, 2])]
            at, n, t = points[:, :3], points[:, 3:6], points[:, 6:]
            n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            attributes = {"POSITION": store(at.astype("float32"), "VEC3", 34962, {"min": [float(v) for v in at.astype("float32").min(0)], "max": [float(v) for v in at.astype("float32").max(0)]}),
                          "NORMAL": store(n.astype("float32"), "VEC3", 34962)}
            if tangents:
                attributes["TEXCOORD_0"] = store(t.astype("float32"), "VEC2", 34962)
                e1, e2 = at[index[:, 1]] - at[index[:, 0]], at[index[:, 2]] - at[index[:, 0]]
                d1, d2 = t[index[:, 1]] - t[index[:, 0]], t[index[:, 2]] - t[index[:, 0]]
                det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
                det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
                along, across = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det, (e2 * d1[:, :1] - e1 * d2[:, :1]) / det
                size = np.linalg.norm(np.cross(e1, e2), axis=1, keepdims=True)
                sums = [np.zeros_like(at), np.zeros_like(at)]
                for total_, way in zip(sums, (along, across)):
                    way = way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12) * size
                    for corner in range(3):
                        np.add.at(total_, index[:, corner], way)
                tan = sums[0] - n * (n * sums[0]).sum(1, keepdims=True)
                long = np.linalg.norm(tan, axis=1, keepdims=True)
                spare = np.cross(n, np.where(np.abs(n[:, :1]) > 0.8, [[0, 1.0, 0]], [[1.0, 0, 0]]))
                tan = np.where(long > 1e-12, tan / np.maximum(long, 1e-12), spare)
                sign = np.where((np.cross(n, tan) * sums[1]).sum(1) < 0, -1.0, 1.0)
                attributes["TANGENT"] = store(np.column_stack([tan, sign]).astype("float32"), "VEC4", 34962)
            else:
                attributes["TEXCOORD_0"] = store(t.astype("float32"), "VEC2", 34962)
            kind = "uint16" if len(at) < 65535 else "uint32"
            total += len(index)
            primitives.append({"attributes": attributes, "indices": store(index.reshape(-1).astype(kind), "SCALAR", 34963), "material": names.index(surface)})
        meshes.append({"name": name, "primitives": primitives})
        nodes.append({"name": name, "mesh": len(meshes) - 1})
    while len(blob) % 4:
        blob.append(0)
    head = {"asset": {"version": "2.0", "generator": "DEX table package"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
            "materials": [{"name": name} for name in names], "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(head, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as file:
        file.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob)))
        file.write(struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    return total
