"""Builds a vehicle in Blender (no window, no graphics card) and writes everything paint.py and vehicles.py need.

  blender -b --factory-startup -t 6 -P shape_in_blender.py -- <design> <folder> <picture side> <far triangles> [quick | unlit]
<folder> gets shape.npz (nodes, far nodes, the unfolded surface), marks.json and light.npz (occlusion near and far, edges).
"""
import importlib
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parts  # noqa: E402

design, folder, side, far_most = sys.argv[sys.argv.index("--") + 1:][:4]
unlit = "unlit" in sys.argv                                                          # no light at all: only to look at shapes and pictures
quick = unlit or "quick" in sys.argv
folder, side, far_most = Path(folder), int(side), int(far_most)
folder.mkdir(parents=True, exist_ok=True)
started = time.time()


def say(*text):
    print(f"SHAPE {time.time() - started:6.1f} s", *text, flush=True)


def active(thing):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = thing
    thing.select_set(True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
module, _, variant = design.partition(":")
module = importlib.import_module(module)
model = module.DESIGNS[variant]() if hasattr(module, "DESIGNS") else module.build(**({"wreck": True} if variant == "wreck" else {}))
baked = {"open": 1.6, "cavity": 0.14, "round": 0.018, "floor": True, **model.facts.get("bake", {})}
say(f"{len(model.parts)} parts, {len(model.copies)} copies")

# -- one mesh of all parts that have their own place in the picture ----------------------------------

whole = bmesh.new()
layer = whole.faces.layers.int.new("part")
for number, part in enumerate(model.parts):
    spots = {vert: whole.verts.new(vert.co) for vert in part["shape"].verts}
    for face in part["shape"].faces:
        try:
            whole.faces.new([spots[vert] for vert in face.verts])[layer] = number
        except ValueError:
            pass
    part["shape"].free()
bmesh.ops.dissolve_degenerate(whole, dist=1e-5, edges=whole.edges)
for face in whole.faces:
    face.smooth = True
for edge in whole.edges:
    edge.smooth = len(edge.link_faces) == 2 and edge.calc_face_angle(3.0) < math.radians(50)
bmesh.ops.triangulate(whole, faces=[face for face in whole.faces if len(face.verts) > 4])
mesh = bpy.data.meshes.new("whole")
whole.to_mesh(mesh)
whole.free()
thing = bpy.data.objects.new("whole", mesh)
scene.collection.objects.link(thing)
active(thing)
even = thing.modifiers.new("even", "WEIGHTED_NORMAL")
even.keep_sharp, even.weight, even.mode = True, 60, "FACE_AREA"
bpy.ops.object.modifier_apply(modifier="even")

part_of = np.empty(len(mesh.polygons), np.int32)
mesh.attributes["part"].data.foreach_get("value", part_of)
places = np.empty(len(mesh.vertices) * 3, np.float32)
mesh.vertices.foreach_get("co", places)
places = places.reshape(-1, 3)

# -- what can be seen gets more of the picture -------------------------------------------------------

copies_of = {}
for copy in model.copies:
    copies_of.setdefault(copy["of"], []).append(copy)
faces = [tuple(face.vertices) for face in mesh.polygons]
every, spots = [tuple(point) for point in places.tolist()], list(faces)
faces_of = {}
for number, part in enumerate(part_of):
    faces_of.setdefault(int(part), []).append(number)
for part, rows in copies_of.items():
    used = sorted({vert for face in faces_of.get(part, []) for vert in faces[face]})
    where = {vert: k for k, vert in enumerate(used)}
    for copy in rows:
        start = len(every)
        every += [tuple(copy["matrix"] @ Vector(places[vert])) for vert in used]
        spots += [tuple(start + where[vert] for vert in faces[face]) for face in faces_of.get(part, [])]
tree = BVHTree.FromPolygons(every, spots, all_triangles=False)
rays = [Vector((math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b))) for b in (0.15, 0.7, 1.2) for a in (2 * math.pi * (k + b) / 6 for k in range(6))]
seen = np.zeros(len(faces), np.float32)
for number, face in enumerate(mesh.polygons):
    middle, look = Vector(face.center), [ray for ray in rays if ray.dot(face.normal) > 0.08]
    from_ = [middle] + ([middle.lerp(Vector(places[vert]), 0.8) for vert in faces[number]] if model.parts[part_of[number]]["partly"] else [])
    seen[number] = max(sum(tree.ray_cast(start + Vector(face.normal) * 0.004, ray)[0] is None for ray in look) / 9 for start in from_)
say("looked at from outside")

# -- unfolding ---------------------------------------------------------------------------------------

mesh.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(58), island_margin=0.0, area_weight=0.0, correct_aspect=False, scale_to_bounds=False)
bpy.ops.object.mode_set(mode="OBJECT")
uv = np.empty(len(mesh.loops) * 2, np.float32)
mesh.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)
loops_of = [np.arange(face.loop_start, face.loop_start + face.loop_total) for face in mesh.polygons]
home = list(range(len(faces)))


def root(k):
    while home[k] != k:
        home[k] = home[home[k]]
        k = home[k]
    return k


sides = {}
for number, face in enumerate(mesh.polygons):
    corners = loops_of[number]
    for k, corner in enumerate(corners):
        other = corners[(k + 1) % len(corners)]
        a, b = mesh.loops[corner].vertex_index, mesh.loops[other].vertex_index
        ua, ub = tuple(np.round(uv[corner], 5)), tuple(np.round(uv[other], 5))
        key = ((a, ua), (b, ub)) if a < b else ((b, ub), (a, ua))
        if key in sides:
            home[root(number)] = root(sides[key])
        else:
            sides[key] = number
island = np.array([root(k) for k in range(len(faces))])
flat = np.array([abs(sum(uv[loops[k]][0] * uv[loops[(k + 1) % len(loops)]][1] - uv[loops[(k + 1) % len(loops)]][0] * uv[loops[k]][1] for k in range(len(loops)))) / 2 for loops in loops_of])
area = np.array([face.area for face in mesh.polygons])
weight = np.array([model.parts[part]["weight"] for part in part_of]) * np.clip(0.28 + 1.3 * seen, 0.28, 1.0)
for one in np.unique(island):
    members = np.flatnonzero(island == one)
    size = area[members].sum()
    wanted = (weight[members] * area[members]).sum() / max(size, 1e-9)
    scale = wanted * math.sqrt(size / max(flat[members].sum(), 1e-12))
    corners = np.concatenate([loops_of[k] for k in members])
    uv[corners] *= scale * 0.05
mesh.uv_layers.active.data.foreach_set("uv", uv.ravel())
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, rotate_method="AXIS_ALIGNED", scale=True, merge_overlap=False, margin_method="FRACTION",
                        margin=2.2 / side, shape_method="CONCAVE" if not quick else "AABB")
bpy.ops.object.mode_set(mode="OBJECT")
flat_uv = np.empty(len(mesh.loops) * 2, np.float32)
mesh.uv_layers.active.data.foreach_get("uv", flat_uv)
uv = flat_uv.reshape(-1, 2)
say(f"unfolded into {len(np.unique(island))} islands, {uv.min():.3f} to {uv.max():.3f}")

# -- triangles with everything they need -------------------------------------------------------------

mesh.calc_tangents(uvmap="UVMap")
mesh.calc_loop_triangles()
count = len(mesh.loop_triangles)
tri_loops, tri_face = np.empty(count * 3, np.int32), np.empty(count, np.int32)
mesh.loop_triangles.foreach_get("loops", tri_loops)
mesh.loop_triangles.foreach_get("polygon_index", tri_face)
corner_vert = np.empty(len(mesh.loops), np.int32)
mesh.loops.foreach_get("vertex_index", corner_vert)
normal, tangent, sign = (np.empty(len(mesh.loops) * width, np.float32) for width in (3, 3, 1))
mesh.loops.foreach_get("normal", normal)
mesh.loops.foreach_get("tangent", tangent)
mesh.loops.foreach_get("bitangent_sign", sign)
rows = np.concatenate([places[corner_vert], normal.reshape(-1, 3), tangent.reshape(-1, 3), sign[:, None], uv], axis=1)[tri_loops].reshape(count, 3, 12)
tri_part = part_of[tri_face]
nodes = {name: [] for name in parts.NODES}


def put(name, triangles, matrix=None):
    triangles = triangles.copy()
    if matrix is not None:
        turned = np.array(matrix, np.float32)
        triangles[..., :3] = triangles[..., :3] @ turned[:3, :3].T + turned[:3, 3]
        for start in (3, 6):
            triangles[..., start:start + 3] = triangles[..., start:start + 3] @ turned[:3, :3].T
        if np.linalg.det(turned[:3, :3]) < 0:
            triangles[..., 9] *= -1
            triangles = triangles[:, ::-1]
    nodes[name].append(triangles)


members_of = {part: np.flatnonzero(tri_part == part) for part in range(len(model.parts))}
for part, facts in enumerate(model.parts):
    if facts["far"] != "only":
        put(facts["node"], rows[members_of[part]])
for copy in model.copies:
    if copy["far"] != "only":
        put(copy["node"], rows[members_of[copy["of"]]], copy["matrix"])


def to_file(triangles, pivot):
    """x right, y forward, z up -> the glTF axes: x left, y up, z forward; corners that are the same only once."""
    flat = triangles.reshape(-1, 12).copy()
    flat[:, :3] -= np.array(pivot, np.float32)
    for start in (0, 3, 6):
        flat[:, start:start + 3] = np.stack([-flat[:, start], flat[:, start + 2], flat[:, start + 1]], axis=1)
    flat[:, 11] = 1 - flat[:, 11]
    single, back = np.unique(np.round(flat, 5), axis=0, return_inverse=True)
    return single.astype(np.float32), back.reshape(-1).astype(np.uint32)


saved, total = {}, 0
for name, groups in nodes.items():
    if groups:
        triangles = np.concatenate(groups)
        total += len(triangles)
        saved[f"near_{name}_vertex"], saved[f"near_{name}_index"] = to_file(triangles, model.pivots.get(name, (0, 0, 0)))
        say(f"{name}: {len(triangles)} triangles")
say(f"together {total} triangles, picture for {count} of them")

# -- the simple shape for a distance -----------------------------------------------------------------


def simple(name, most):
    triangles = np.concatenate([rows[members_of[part]] for part, facts in enumerate(model.parts) if facts["far"] and facts["node"] == name] +
                               [transformed(copy) for copy in model.copies if copy["far"] and copy["node"] == name])
    return fewer(triangles, np.round(triangles[..., :3].reshape(-1, 3), 4), most)


def fewer(triangles, key, most):
    """Simpler by moving corners together; corners with the same key are one corner."""
    _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
    single = triangles[..., :3].reshape(-1, 3)[first]
    small = bpy.data.meshes.new("far")
    corners = back.reshape(-1, 3)
    good = (corners[:, 0] != corners[:, 1]) & (corners[:, 1] != corners[:, 2]) & (corners[:, 0] != corners[:, 2])
    small.from_pydata(single.tolist(), [], corners[good].tolist())
    small.uv_layers.new(name="UVMap").data.foreach_set("uv", triangles[good][..., 10:12].reshape(-1).astype(np.float32))
    thing = bpy.data.objects.new("far", small)
    scene.collection.objects.link(thing)
    active(thing)
    if len(small.polygons) > most:
        less = thing.modifiers.new("less", "DECIMATE")
        less.ratio, less.use_collapse_triangulate = most / len(small.polygons), True
        bpy.ops.object.modifier_apply(modifier="less")
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    small = thing.data
    small.calc_loop_triangles()
    loops = np.array([triangle.loops for triangle in small.loop_triangles]).reshape(-1)
    where = np.array([small.vertices[small.loops[loop].vertex_index].co for loop in loops], np.float32)
    out = np.array([small.corner_normals[loop].vector for loop in loops], np.float32)
    spread = np.array([small.uv_layers.active.data[loop].uv for loop in loops], np.float32)
    bpy.data.objects.remove(thing, do_unlink=True)
    made = np.zeros((len(loops), 12), np.float32)
    made[:, :3], made[:, 3:6], made[:, 10:12] = where, out, spread
    return made.reshape(-1, 3, 12)


def transformed(copy):
    before = nodes[copy["node"]]
    nodes[copy["node"]] = []
    put(copy["node"], rows[members_of[copy["of"]]], copy["matrix"])
    made, nodes[copy["node"]] = nodes[copy["node"]][0], before
    return made


def flat_faces(part):
    """The part before its edges were broken; every face takes its picture from the same face of the finished part."""
    shape, near, made = model.parts[part]["plain"], rows[members_of[part]].astype(np.float64), []
    if shape is None or not len(near):
        return near.astype(np.float32)
    bmesh.ops.triangulate(shape, faces=shape.faces)
    out = np.cross(near[:, 1, :3] - near[:, 0, :3], near[:, 2, :3] - near[:, 0, :3])
    size = np.linalg.norm(out, axis=1)
    out /= np.maximum(size, 1e-12)[:, None]
    for face in shape.faces:
        normal, spots = np.array(face.normal), np.array([vert.co for vert in face.verts])
        same = np.flatnonzero((out @ normal > 0.9995) & (np.abs((near[:, 0, :3] - spots[0]) @ normal) < 2e-3))
        if not len(same):
            return near.astype(np.float32)
        like = near[same[size[same].argmax()]]
        steps = np.linalg.lstsq((like[1:, :3] - like[0, :3]).T, (spots - like[0, :3]).T, rcond=None)[0].T
        row = np.zeros((3, 12))
        row[:, :3], row[:, 3:6], row[:, 10:12] = spots, normal, like[0, 10:12] + steps @ (like[1:, 10:12] - like[0, 10:12])
        made.append(row)
    return np.array(made, np.float32)


JOINT = 0.945                                                      # so much of its place a stone fills: without joints a wall is too light


def boxed(part):
    """A stone or a bag among many, far away: a plain box, each side with the picture of the side it stands for. A stack of
    these stays closed; the same stack with corners taken away was a heap of splinters."""
    near, frame = rows[members_of[part]].astype(np.float64), np.array(model.parts[part]["block"])
    middle, axes = frame[:3, 3], frame[:3, :3]
    out = np.cross(near[:, 1, :3] - near[:, 0, :3], near[:, 2, :3] - near[:, 0, :3])
    size = np.maximum(np.linalg.norm(out, axis=1), 1e-12)
    within = (near[..., :3] - middle) @ np.linalg.inv(axes).T        # -1 .. 1 along each side of the box
    facing = (out / size[:, None]) @ (axes / np.linalg.norm(axes, axis=0))
    reach = np.array([[np.average(within[own].mean(axis=1)[:, axis], weights=size[own]) if own.any() else side
                       for side in (-1, 1) for own in [facing[:, axis] * side > 0.55]] for axis in range(3)])
    reach[2] = (-1.0, 1.0)                                           # course lies on course, and nobody looks in between
    full = model.parts[part]["kind"] == importlib.import_module("parts").KINDS.index("rope") or model.name == "sandbags"        # a bag has a belly
    levels, soft = ((-1, 0, 1), 0.8) if full else ((-1, 1), 0.25)

    def corner(x, y, level):
        """Where this corner of the box is: x, y = 0 or 1. Bags press on each other; between stones the dark joint stays."""
        tight = 1.01 if full else JOINT
        return np.array([(-tight, tight)[x] * (1 - 0.07 * full * abs(level)), reach[1][y] * (1 - 0.30 * full * abs(level)), level * tight])

    made, look = [], np.array([[(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v] for u in (0, 0.25, 0.5, 0.75, 1) for v in (0, 0.5, 1)])
    for axis, number in ((0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)):
        side, flat = (-1, 1)[number], [k for k in range(3) if k != axis]
        own = np.flatnonzero((facing[:, axis] * side > 0.45) & ((facing[:, 2] > -0.3) | (axis == 2) | (not full)))      # not the dark underside
        if not len(own):
            continue
        ends_ = [slope(near, within, size, (facing[:, 0] * side > 0.08) & (within.mean(axis=1)[:, 0] * side > 0.7) & (facing[:, 2] * up > 0.10), side) for up in (-1, 1)] if full and axis == 0 else None
        own = one_piece(near, own, size)
        heavy = np.repeat(np.sqrt(size[own]), 3)[:, None]
        spots, picture = within[own].reshape(-1, 3)[:, flat], near[own].reshape(-1, 12)[:, 10:12]
        matrix = np.linalg.lstsq(np.c_[spots, np.ones(len(spots))] * heavy, picture * heavy, rcond=None)[0]
        centre = np.average(within[own].mean(axis=1)[:, flat], axis=0, weights=size[own])
        if axis == 2:
            fours = [[(0, 0, side), (1, 0, side), (1, 1, side), (0, 1, side)]]
        else:
            ends = [(number, 0), (number, 1)] if axis == 0 else [(0, number), (1, number)]
            fours = [[(*ends[0], low), (*ends[1], low), (*ends[1], high), (*ends[0], high)] for low, high in zip(levels, levels[1:])]
        whole = np.array([corner(*one) for four in fours for one in four])[:, flat]
        for share_ in (1.0, 0.92, 0.85, 0.77, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1):
            places = np.c_[centre + (whole - (whole.min(axis=0) + whole.max(axis=0)) / 2) * share_, np.ones(len(whole))] @ matrix
            if all(covers(near[own][..., 10:12], look @ places[k:k + 4]) for k in range(0, len(whole), 4)):
                break
        for k, four in enumerate(fours):
            if ends_ and ends_[k] is not None:                       # the end of a bag is two slopes; each half shows the real one
                places[k * 4:k * 4 + 4] = [ends_[k][int(one[1])][int(one[2] == 0)] for one in four]
            row = np.zeros((4, 12))
            for n, one in enumerate(four):
                lean = np.array([(-1, 1)[one[0]], (-1, 1)[one[1]], one[2]]) * (soft if full else 0.25)
                lean[axis] = side
                lean = (axes / np.linalg.norm(axes, axis=0)) @ lean
                row[n, :3], row[n, 3:6], row[n, 10:12] = middle + axes @ corner(*one), lean / np.linalg.norm(lean), places[k * 4 + n]
            way = np.cross(row[1, :3] - row[0, :3], row[2, :3] - row[0, :3]) @ axes[:, axis] * side
            made += [row[[0, 1, 2]], row[[0, 2, 3]]] if way > 0 else [row[[0, 2, 1]], row[[0, 3, 2]]]
    return np.array(made, np.float32)


def slope(near, within, size, chosen, side):
    """The largest face of four corners among these triangles: its places in the picture, [left, right][inner, outer]."""
    own = np.flatnonzero(chosen)
    for one in own[np.argsort(-size[own])]:
        keys = [tuple(spot) for spot in np.round(near[one][:, 10:12] * 8192).astype(int)]
        for two in own[np.argsort(-size[own])]:
            more = [k for k, spot in enumerate(np.round(near[two][:, 10:12] * 8192).astype(int)) if tuple(spot) not in keys]
            if two != one and len(more) == 1:
                spots = np.concatenate([within[one], within[two][more]])
                places = np.concatenate([near[one][:, 10:12], near[two][more, 10:12]])
                order = np.argsort(spots[:, 0] * side)               # the first two lie farther in
                left_right = [sorted(pair, key=lambda k: spots[k, 1]) for pair in (order[:2], order[2:])]
                return [[places[left_right[out][across]] for out in (0, 1)] for across in (0, 1)]
    return None


def one_piece(near, own, size):
    """Of these triangles the ones that lie together in the picture, the largest piece of it."""
    keys = np.round(near[own][..., 10:12] * 8192).astype(np.int64)
    names = np.unique((keys[..., 0] << 20) + keys[..., 1], return_inverse=True)[1].reshape(-1, 3)
    group = np.arange(len(own))
    for _ in range(len(own)):
        least = np.full(names.max() + 1, len(own))
        np.minimum.at(least, names.reshape(-1), np.repeat(group, 3))
        new = least[names].min(axis=1)
        if (new == group).all():
            break
        group = new
    return own[group == np.bincount(group, weights=size[own]).argmax()]


def covers(pieces, spots):
    """Does every one of these spots of the picture lie on one of the triangles?"""
    a, b, c = pieces[:, 0], pieces[:, 1] - pieces[:, 0], pieces[:, 2] - pieces[:, 0]
    size = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
    size = np.where(np.abs(size) < 1e-14, 1e-14, size)
    away = spots[:, None] - a[None]
    v, w = (away[..., 0] * c[:, 1] - away[..., 1] * c[:, 0]) / size, (b[:, 0] * away[..., 1] - b[:, 1] * away[..., 0]) / size
    return ((v >= -0.02) & (w >= -0.02) & (v + w <= 1.02)).any(axis=1).all()


def moved(triangles, matrix):
    before, nodes["hull"] = nodes["hull"], []
    put("hull", triangles, matrix)
    made, nodes["hull"] = nodes["hull"][0], before
    return made


def outside(triangles, floor=0.0, plain=None):
    """Which of these triangles can be seen from around and above? Behind walls nothing is needed far away.
    plain: which ones belong to boxes in a stack; what one sees of those through a joint does not count."""
    spots = triangles[..., :3].reshape(-1, 3)
    tree = BVHTree.FromPolygons(spots.tolist(), np.arange(len(spots)).reshape(-1, 3).tolist(), all_triangles=True)
    rays = [Vector((math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b))) for b, many in ((0.05, 12), (0.35, 12), (0.8, 8), (1.3, 4)) for a in (2 * math.pi * (k + b) / many for k in range(many))]
    seen = np.zeros(len(triangles), bool)
    for number, three in enumerate(triangles[..., :3].astype(np.float64)):
        out = np.cross(three[1] - three[0], three[2] - three[0])
        size = np.linalg.norm(out)
        if size < 1e-8 or three[:, 2].max() < floor:
            continue
        out = Vector(out / size)
        block = plain is not None and plain[number]
        look = [ray for ray in rays if ray.dot(out) > 0.05 and not (block and ray.z < 0.2)]
        seen[number] = any(tree.ray_cast(Vector(np.array(part) @ three) + out * 0.004, ray)[0] is None for part in (PLACES[:1] if block else PLACES) for ray in look)
    return seen


PLACES = ((0.34, 0.33, 0.33), (0.9, 0.05, 0.05), (0.05, 0.9, 0.05), (0.05, 0.05, 0.9), (0.48, 0.48, 0.04), (0.04, 0.48, 0.48), (0.48, 0.04, 0.48),
          (0.497, 0.497, 0.006), (0.006, 0.497, 0.497), (0.497, 0.006, 0.497), (0.988, 0.006, 0.006), (0.006, 0.988, 0.006), (0.006, 0.006, 0.988))      # a narrow ledge of a large face


def soft_owner(groups):
    return np.concatenate([np.full(len(group), 100000 + number) for number, group in enumerate(groups)])


def lighter(hard, part, loose, owner, most):
    """Whole parts, those with the most triangles for their surface first, go from "every corner" to "may lose corners"."""
    area = np.linalg.norm(np.cross(hard[:, 1, :3] - hard[:, 0, :3], hard[:, 2, :3] - hard[:, 0, :3]), axis=1) / 2
    names, back, counts = np.unique(part, return_inverse=True, return_counts=True)
    dense = counts / np.maximum(np.bincount(back, weights=area), 1e-6)
    for keep in (0.35, 0.25, 0.18, 0.13, 0.10):                      # how much of the small things may be left, so that the large plates keep their corners
        left, soft = len(hard), np.zeros(len(names), bool)
        for number in np.argsort(-dense):
            if left + (len(loose) + len(hard) - left) * keep <= most:
                break
            soft[number], left = True, left - counts[number]
        if left > most * 0.3:
            break
    return hard[~soft[back]], np.concatenate([loose, hard[soft[back]]]), np.concatenate([owner, part[soft[back]]])


def blanket(near, most):
    """Snow far away: one whole skin that loses corners. Its picture lies in many small pieces, and a skin cut along all of them comes
    apart into flakes; so every triangle left takes the picture of the snow beneath its middle, smaller where the piece ends."""
    made = fewer(near, np.round(near[..., :3].reshape(-1, 3), 3), most)
    fine, covered = 1024, np.zeros((1024, 1024), bool)
    for three in near[..., 10:12].astype(np.float64) * fine:
        low, high = np.floor(three.min(0)).astype(int).clip(0, fine - 1), np.ceil(three.max(0)).astype(int).clip(0, fine - 1)
        x, y = np.meshgrid(np.arange(low[0], high[0] + 1), np.arange(low[1], high[1] + 1))
        a, b, c = three
        size = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(size) > 1e-9:
            v = ((x + 0.5 - a[0]) * (c[1] - a[1]) - (y + 0.5 - a[1]) * (c[0] - a[0])) / size
            w = ((b[0] - a[0]) * (y + 0.5 - a[1]) - (b[1] - a[1]) * (x + 0.5 - a[0])) / size
            covered[y, x] |= (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1.000001)
    tree = BVHTree.FromPolygons(near[..., :3].reshape(-1, 3).tolist(), np.arange(len(near) * 3).reshape(-1, 3).tolist(), all_triangles=True)
    look = np.array([(u, v, 1 - u - v) for u, v in ((1, 0), (0, 1), (0, 0), (0.5, 0.5), (0.5, 0), (0, 0.5), (1 / 3, 1 / 3))])
    shrunk = 0
    for three in made:
        middle = three[:, :3].astype(np.float64).mean(axis=0)
        spot, _, number, _ = tree.find_nearest(Vector(middle))
        like = near[number].astype(np.float64)
        sides = (like[1:, :3] - like[0, :3]).T
        flat = lambda way: np.linalg.lstsq(sides, way.T, rcond=None)[0].T @ (like[1:, 10:12] - like[0, 10:12])
        centre, steps = like[0, 10:12] + flat(np.array(spot)[None] - like[0, :3])[0], flat(three[:, :3].astype(np.float64) - middle)
        for size in (1.0, 0.7, 0.5, 0.35, 0.25, 0.15, 0.08, 0.04):
            places = centre + steps * size
            x, y = np.floor(look @ places * fine).astype(int).clip(0, fine - 1).T
            if covered[y, x].all():
                break
        shrunk += size < 1
        three[:, 10:12] = places
    say(f"snow in one skin: {len(near)} -> {len(made)} triangles, {shrunk} with a smaller picture")
    return made


def exact(name, most):
    """For buildings: walls, windows, boxes keep every corner where it is, so the picture lies on them as on the near shape.
    Only what fell down, broke off or snowed may lose corners, and never across a seam of the picture."""
    flat, groups, soft, kept, plain = {}, [], [], [], []
    for part, matrix, far_ in [(part, None, facts["far"]) for part, facts in enumerate(model.parts) if facts["node"] == name] + [(copy["of"], copy["matrix"], copy["far"]) for copy in model.copies if copy["node"] == name]:
        if far_ in ("keep", "only"):
            kept.append(moved(rows[members_of[part]], matrix))
        elif far_ and len(members_of[part]):
            flat[part] = flat[part] if part in flat else boxed(part) if far_ == "block" else flat_faces(part)
            groups.append(moved(flat[part], matrix))
            plain.append(np.full(len(groups[-1]), far_ == "block"))
            soft.append(np.full(len(groups[-1]), len(groups) if far_ == "less" or far_ != "block" and model.exact == "round" or name == "turret" and model.exact != "machine" else 0))      # snow is white anywhere
    if not groups:                                                   # wire: only what was made for far away
        return np.concatenate(kept)
    triangles, soft, most = np.concatenate(groups), np.concatenate(soft), most - sum(map(len, kept))
    plain = np.concatenate(plain)
    seen = outside(triangles, plain=plain)
    if name == "turret" and model.exact != "machine":
        whole = triangles[seen & ~plain]
        return np.concatenate([blanket(whole, max(most, 90)) if len(whole) else whole, triangles[seen & plain], *kept])
    if model.exact == "thin":                                       # boards: their narrow edges are nothing from far away
        sides = np.linalg.norm(triangles[:, [1, 2, 0], :3] - triangles[..., :3], axis=2).max(axis=1)
        seen &= np.linalg.norm(np.cross(triangles[:, 1, :3] - triangles[:, 0, :3], triangles[:, 2, :3] - triangles[:, 0, :3]), axis=1) / np.maximum(sides, 1e-6) > 0.045
    hard, loose, owner = triangles[seen & (soft == 0)], triangles[seen & (soft > 0)], soft[seen & (soft > 0)]
    if model.exact == "machine" and len(hard) > most:               # small things give way first: their edge is a pixel or less
        hard, loose, owner = lighter(hard, soft_owner(groups)[seen & (soft == 0)], loose, owner, most)
    left = max(most - len(hard), len(loose) // 12, 12)
    say(f"far {name}: {len(hard)} exact triangles, {len(loose)} that may lose corners -> {min(left, len(loose))}, {int((~seen).sum())} hidden ones dropped")
    if len(loose) > left:
        key = np.concatenate([np.repeat(owner, 3)[:, None], np.round(loose[..., :3].reshape(-1, 3), 4), np.round(loose[..., 10:12].reshape(-1, 2), 5)], axis=1)
        loose = fewer(loose, key, left)
    return np.concatenate([hard, loose, *kept])


def belt(line, body):
    """A plain band instead of a hundred links. It shows the picture of one link again and again, as large as on the link."""
    pads = rows[members_of[line["part"]]].astype(np.float64)
    out = np.cross(pads[:, 1, :3] - pads[:, 0, :3], pads[:, 2, :3] - pads[:, 0, :3])
    size = np.linalg.norm(out, axis=1)
    out /= np.maximum(size, 1e-12)[:, None]

    def like(chosen, axes):
        """(lowest, highest place, matrix to the picture) of the largest flat face among these, along two axes of the link"""
        main = pads[np.flatnonzero(chosen)[size[chosen].argmax()]]
        flat = pads[chosen & (np.abs((pads[:, 0, :3] - main[0, :3]) @ np.cross(main[1, :3] - main[0, :3], main[2, :3] - main[0, :3])) < 1e-5)]
        spots = main[:, axes]
        matrix = np.linalg.lstsq(np.c_[spots, np.ones(3)], main[:, 10:12], rcond=None)[0]
        return flat[..., axes].reshape(-1, 2).min(axis=0), flat[..., axes].reshape(-1, 2).max(axis=0), matrix

    under, upper, flank = like(out[:, 2] < -0.9, [0, 1]), like(out[:, 2] > 0.9, [0, 1]), like(np.abs(out[:, 0]) > 0.9, [1, 2])
    pitch, made = float(under[1][1] - under[0][1]), []

    def face(corners, across, along, picture, toward):
        low, high, matrix = picture
        spots = np.array([[low[0] + (high[0] - low[0]) * u, low[1] + (high[1] - low[1]) * v, 1] for u, v in zip(across, along)]) @ matrix
        rows4 = [(*corner, *toward, 0, 0, 0, 1, *spot) for corner, spot in zip(corners, spots)]
        turned = (Vector(corners[1]) - Vector(corners[0])).cross(Vector(corners[2]) - Vector(corners[0])).dot(toward) > 0
        made.extend([[rows4[m] for m in three] for three in (((0, 1, 2), (0, 2, 3)) if turned else ((0, 2, 1), (0, 3, 2)))])

    outer, inner, (left, right) = np.array(line["outer"], float), np.array(line["inner"], float), line["x"]
    for k in range(len(outer)):
        j = (k + 1) % len(outer)
        steps = max(1, math.ceil(np.linalg.norm(outer[j] - outer[k]) / (pitch * 1.5)))
        for step in range(steps):
            a, b, c, d = (line_[k] + (line_[j] - line_[k]) * (step + more) / steps for line_, more in ((outer, 0), (outer, 1), (inner, 0), (inner, 1)))
            toward = Vector((0, -(b[1] - a[1]), b[0] - a[0])).normalized()
            for one, two, side in ((a, b, 1), (c, d, -1)):
                face([(left, *one), (right, *one), (right, *two), (left, *two)], (0, 1, 1, 0), (0, 0, 1, 1), under, toward * side)
            for x, side in ((left, -1), (right, 1)):
                face([(x, *a), (x, *b), (x, *d), (x, *c)], (0, 1, 1, 0), (0, 0, 1, 1), flank, Vector((side, 0, 0)))
    # what lies on the ground beside the wheels: its upper side and its two flanks, link for link
    lying = [np.array(place) @ np.array([[side * (right - left) / 2, end * pitch / 2, line["top"], 1] for side in (-1, 1) for end in (-1, 1)]).T for place in line.get("lying", ())]
    for number, spots in enumerate(lying):
        a, b, c, d = (Vector(spot) for spot in spots.T[:, :3])      # left back, left front, right back, right front
        if number:
            a, c = (Vector(spot) for spot in lying[number - 1].T[(1, 3), :3])       # no gap between two links
        face([a, c, d, b], (0, 1, 1, 0), (0, 0, 1, 1), upper, Vector((0, 0, 1)))
        for one, two in ((a, b), (c, d)):
            low = Vector((0, 0, line["top"] * 1.7))
            out = (two - one).cross(Vector((0, 0, 1))).normalized() * (-1 if one is a else 1)
            face([one, two, two - low, one - low], (0, 1, 1, 0), (1, 1, 0, 0), flank, out)
    made = np.array(made, np.float32)
    return made[outside(np.concatenate([made, body]))[:len(made)]]


share, far_of = model.facts.get("far_share") or {"hull": 0.50, "turret": 0.36, "gun": 0.05}, {}
for name, part in share.items():
    if nodes[name]:
        far_of[name] = (exact if model.exact else simple)(name, int(far_most * part))
        saved[f"far_{name}_vertex"], saved[f"far_{name}_index"] = to_file(far_of[name], model.pivots.get(name, (0, 0, 0)))
for name, line in model.facts.get("belts", {}).items():
    saved[f"far_{name}_vertex"], saved[f"far_{name}_index"] = to_file(belt(line, np.concatenate(list(far_of.values()))), (0, 0, 0))
say("far shape:", sum(len(value) // 3 for key, value in saved.items() if key.startswith("far_") and key.endswith("_index")), "triangles")

# -- the surface as it lies in the picture, for paint.py ---------------------------------------------

tri_flat = np.abs(np.cross(rows[:, 1, 10:12] - rows[:, 0, 10:12], rows[:, 2, 10:12] - rows[:, 0, 10:12])) / 2
tri_area = np.linalg.norm(np.cross(rows[:, 1, :3] - rows[:, 0, :3], rows[:, 2, :3] - rows[:, 0, :3]), axis=1) / 2
_, names = np.unique(island, return_inverse=True)
saved |= {"skin_uv": rows[..., 10:12], "skin_place": rows[..., :3], "skin_normal": rows[..., 3:6], "skin_part": tri_part, "skin_island": names[tri_face].astype(np.int32),
          "skin_metres": np.sqrt(tri_area / np.maximum(tri_flat, 1e-12)).astype(np.float32), "part_kind": np.array([part["kind"] for part in model.parts], np.int32),
          "part_node": np.array([parts.NODES.index(part["node"]) for part in model.parts], np.int32)}
np.savez(folder / "shape.npz", **saved)
(folder / "marks.json").write_text(json.dumps({**model.marks, "facts": {**{k: v for k, v in model.facts.items() if k != "belts"}}, "pivots": {k: list(v) for k, v in model.pivots.items()},
                                               "triangles": total, "nodes": [name for name in parts.NODES if nodes[name]]}), encoding="utf-8")

# -- light: how open every place is, and where the edges are -----------------------------------------
if unlit:
    np.savez(folder / "light.npz", **{key: np.ones((side, side), np.float16) for key in ("open", "cavity", "edge")})
    say("done, without light")
    sys.exit()

scene.render.engine = "CYCLES"
scene.cycles.device, scene.render.threads_mode, scene.render.threads = "CPU", "FIXED", 6
scene.cycles.use_denoising = False
scene.render.bake.margin, scene.render.bake.use_clear = 0, False
world = bpy.data.worlds.new("world")
scene.world = world
pieces = {}
for name in parts.NODES:
    mine = np.flatnonzero(np.isin(tri_part, [part for part, facts in enumerate(model.parts) if facts["node"] == name]))
    if not len(mine):
        continue
    piece = bpy.data.meshes.new(name)
    piece.from_pydata(rows[mine][..., :3].reshape(-1, 3).tolist(), [], np.arange(len(mine) * 3).reshape(-1, 3).tolist())
    piece.uv_layers.new(name="UVMap").data.foreach_set("uv", rows[mine][..., 10:12].reshape(-1).astype(np.float32))
    welded = bmesh.new()
    welded.from_mesh(piece)
    bmesh.ops.remove_doubles(welded, verts=welded.verts, dist=1e-5)
    welded.to_mesh(piece)
    welded.free()
    pieces[name] = bpy.data.objects.new(name, piece)
    scene.collection.objects.link(pieces[name])
    others = [transformed(copy) for copy in model.copies if copy["node"] == name]
    if others:
        others = np.concatenate(others)
        extra = bpy.data.meshes.new(name + "_copies")
        extra.from_pydata(others[..., :3].reshape(-1, 3).tolist(), [], np.arange(len(others) * 3).reshape(-1, 3).tolist())
        pieces[name + "_copies"] = bpy.data.objects.new(name + "_copies", extra)
        scene.collection.objects.link(pieces[name + "_copies"])
bpy.data.objects.remove(bpy.data.objects["whole"], do_unlink=True)
bpy.ops.mesh.primitive_plane_add(size=160)
floor = bpy.context.active_object
material = bpy.data.materials.new("skin")
material.use_nodes = True
tree_ = material.node_tree
picture_node = tree_.nodes.new("ShaderNodeTexImage")
tree_.nodes.active = picture_node
round_, plain, dot, glow = (tree_.nodes.new(kind) for kind in ("ShaderNodeBevel", "ShaderNodeNewGeometry", "ShaderNodeVectorMath", "ShaderNodeEmission"))
round_.samples, dot.operation = 8, "DOT_PRODUCT"
round_.inputs["Radius"].default_value = baked["round"]
tree_.links.new(round_.outputs["Normal"], dot.inputs[0])
tree_.links.new(plain.outputs["True Normal"], dot.inputs[1])
tree_.links.new(dot.outputs["Value"], glow.inputs["Color"])
tree_.links.new(glow.outputs["Emission"], tree_.nodes["Material Output"].inputs["Surface"])
for name, piece in pieces.items():
    piece.data.materials.append(material)
light = {}


def calm(grid):
    """Every texel with its eight neighbours, as far as they belong to the surface (the others are -1): nine times the light samples for nothing."""
    there = np.pad((grid >= 0).astype(np.float32), 1)
    total, value = np.zeros_like(grid), np.pad(np.maximum(grid, 0), 1)
    count = np.zeros_like(grid)
    for y in range(3):
        for x in range(3):
            cut_ = slice(y, y + grid.shape[0]), slice(x, x + grid.shape[1])
            total, count = total + value[cut_], count + there[cut_]
    return np.where(grid >= 0, total / np.maximum(count, 1), 1.0)


def bake(key, kind, samples, distance, groups):
    image = bpy.data.images.new(key, side, side, alpha=False, float_buffer=True, is_data=True)
    image.pixels.foreach_set(np.full(side * side * 4, -1.0, np.float32))
    picture_node.image = image
    world.light_settings.distance = distance
    scene.cycles.samples = samples
    for names, shown in groups:
        for name, piece in pieces.items():
            piece.hide_render = name.replace("_copies", "") not in shown
        floor.hide_render = "floor" not in shown
        for name in names:
            if name in pieces:
                active(pieces[name])
                bpy.ops.object.bake(type=kind)
    data = np.empty(side * side * 4, np.float32)
    image.pixels.foreach_get(data)
    grid = data.reshape(side, side, 4)[::-1, :, 0].copy()
    light[key] = (calm(grid) if kind == "AO" else np.where(grid < 0, 1.0, grid)).astype(np.float16)
    say(f"baked {key}: mean {light[key].mean():.3f}")


low, high = tuple(name for name in parts.NODES if name not in ("turret", "gun")), ("turret", "gun")
alone = [(low, (*low, "floor") if baked["floor"] else low), (high, high)]
bake("open", "AO", 12 if quick else 32, baked["open"], alone)
bake("cavity", "AO", 12 if quick else 24, baked["cavity"], alone)
bake("edge", "EMIT", 4 if quick else 10, 1.0, alone)
np.savez(folder / "light.npz", **light)
say("done")
