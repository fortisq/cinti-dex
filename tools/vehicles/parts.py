"""Building parts of military vehicles in Blender: plates with bevels, turned parts, tubes, grilles, wheels, tracks.

Measures are metres; x is to the right of the vehicle, y forward, z up, the ground is z = 0. A part belongs to a node
("hull", "turret", "gun", "track_l", "track_r"), is made of a kind (paint, rubber, steel ...) and has a share of the
picture: weight 1 is full sharpness, less for what nobody sees. Copies of a part use its place in the picture again.
Bolts, weld seams and grooves are only noted here; paint.py draws them into the normal map.
"""
import math
from contextlib import contextmanager

import bmesh
from mathutils import Matrix, Vector

KINDS = ("paint", "rubber", "track", "canvas", "glass", "dark", "wood", "gunmetal", "rope", "lamp", "bare")
NODES = ("hull", "turret", "gun", "track_l", "track_r", "wheel_fr", "wheel_fl", "wheel_mr", "wheel_ml", "wheel_rr", "wheel_rl")      # f, m, r: front, middle, rear axle


def turn(axis, degrees):
    return Matrix.Rotation(math.radians(degrees), 4, axis)


def move(x, y, z):
    return Matrix.Translation(Vector((x, y, z)))


def flip_x():
    return Matrix.Scale(-1, 4, Vector((1, 0, 0)))


# -- shapes ------------------------------------------------------------------------------------------

def loft(rings, caps=True):
    """Rings with the same number of points, one above the other."""
    shape = bmesh.new()
    rows = [[shape.verts.new(point) for point in ring] for ring in rings]
    count = len(rows[0])
    for low, high in zip(rows, rows[1:]):
        for k in range(count):
            corners = [low[k], low[(k + 1) % count], high[(k + 1) % count], high[k]]
            corners = [one for number, one in enumerate(corners) if one not in corners[:number]]
            if len(corners) > 2:
                shape.faces.new(corners)
    if caps:
        shape.faces.new(list(reversed(rows[0])))
        shape.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    return shape


def box(x, y, z, at=(0, 0, 0), taper=1.0):
    """A box around `at`; taper < 1 makes its top smaller."""
    ring = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    return placed(loft([[(a * x, b * y, -z / 2) for a, b in ring], [(a * x * taper, b * y * taper, z / 2) for a, b in ring]]), move(*at))


def side_profile(points, left, right):
    """A polygon seen from the side (y, z), as wide as from x = left to right."""
    return loft([[(left, y, z) for y, z in points], [(right, y, z) for y, z in points]])


def top_profile(points, low, high):
    """A polygon seen from above (x, y), from z = low to high."""
    return loft([[(x, y, low) for x, y in points], [(x, y, high) for x, y in points]])


def lathe(profile, sides=16, start=0.0, lids=True):
    """Turned part around the y axis: profile = [(y, radius)]; radius 0 closes it to a point. Without lids both ends stay open,
    and the surface looks to the left of the way the profile goes: from the rim to the hub it looks along +y."""
    shape, rows = bmesh.new(), []
    for y, radius in profile:
        if radius <= 1e-6:
            rows.append([shape.verts.new((0, y, 0))] * sides)
        else:
            rows.append([shape.verts.new((radius * math.cos(start + 2 * math.pi * k / sides), y, radius * math.sin(start + 2 * math.pi * k / sides)))
                         for k in range(sides)])
    for low, high in zip(rows, rows[1:]):
        for k in range(sides):
            corners = []
            for one in (low[k], low[(k + 1) % sides], high[(k + 1) % sides], high[k]):
                if one not in corners:
                    corners.append(one)
            if len(corners) > 2:
                shape.faces.new(corners)
    for row, back in ((rows[0], True), (rows[-1], False)):
        if lids and row[0] is not row[1]:
            shape.faces.new(list(reversed(row)) if back else row)
    if lids:
        bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    else:
        bmesh.ops.reverse_faces(shape, faces=shape.faces)
    return shape


def disc(radius, height, sides=16, edge=0.0, dome=0.0, start=0.0):
    """A lid lying on z = 0; edge = its bevel, dome = how much its middle stands higher."""
    profile = [(0.0, radius), (height - edge, radius)] + ([(height, radius - edge)] if edge else [])
    if dome:
        profile += [(height + dome * 0.75, radius * 0.5), (height + dome, 0.0)]
    return placed(lathe(profile, sides, start), turn("X", 90))


def tube(path, radius, sides=6, closed=False):
    """A pipe along points."""
    points = [Vector(point) for point in path]
    shape, rows, side = bmesh.new(), [], None
    for k, point in enumerate(points):
        ahead = points[(k + 1) % len(points)] - point if k + 1 < len(points) or closed else point - points[k - 1]
        behind = point - points[k - 1] if k or closed else ahead
        along = (ahead.normalized() + behind.normalized())
        along = along.normalized() if along.length > 1e-6 else ahead.normalized()
        if side is None:
            side = along.orthogonal().normalized()
        side = (side - along * side.dot(along)).normalized()
        other = along.cross(side)
        wide = radius / max(0.5, along.dot(ahead.normalized()))
        rows.append([shape.verts.new(point + (side * math.cos(a) + other * math.sin(a)) * wide)
                     for a in (2 * math.pi * j / sides for j in range(sides))])
    for low, high in list(zip(rows, rows[1:])) + ([(rows[-1], rows[0])] if closed else []):
        for k in range(sides):
            shape.faces.new([low[k], low[(k + 1) % sides], high[(k + 1) % sides], high[k]])
    if not closed:
        shape.faces.new(list(reversed(rows[0])))
        shape.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    return shape


def slab(corners, thick, gap=0.0, shrink=0.0, out=None):
    """A plate on a surface, `gap` away from it. Four corners counter-clockwise seen from outside, or in any order with `out`."""
    corners = [Vector(corner) for corner in corners]
    if out is not None and (corners[2] - corners[0]).cross(corners[3] - corners[1]).dot(Vector(out)) < 0:
        corners.reverse()
    out = (corners[2] - corners[0]).cross(corners[3] - corners[1]).normalized()
    middle = sum(corners, Vector()) / len(corners)
    low = [corner + out * gap for corner in corners]
    high = [corner + (middle - corner).normalized() * shrink + out * (gap + thick) for corner in corners]
    return loft([low, high])


def patch(corners, u, v):
    a, b, c, d = (Vector(corner) for corner in corners)
    return a.lerp(b, u).lerp(d.lerp(c, u), v)


def tiles(corners, across, up, between):
    """A four-cornered surface cut into pieces with a gap in between."""
    wide = (Vector(corners[1]) - Vector(corners[0])).length
    high = (Vector(corners[3]) - Vector(corners[0])).length
    a, b = between / 2 / wide, between / 2 / high
    for k in range(across):
        for j in range(up):
            u0, u1, v0, v1 = k / across + a, (k + 1) / across - a, j / up + b, (j + 1) / up - b
            yield [patch(corners, u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]


def sheet(rows, thick):
    """A thin plate through a grid of points (rows of points), with its underside and its rim."""
    shape = bmesh.new()
    grid = [[Vector(point) for point in row] for row in rows]
    out = []
    for i, row in enumerate(grid):
        out.append([])
        for j, point in enumerate(row):
            along = grid[min(i + 1, len(grid) - 1)][j] - grid[max(i - 1, 0)][j]
            side = row[min(j + 1, len(row) - 1)] - row[max(j - 1, 0)]
            out[-1].append(side.cross(along).normalized())
    if out[0][0].z < 0:
        out = [[-one for one in row] for row in out]
    top = [[shape.verts.new(point) for point in row] for row in grid]
    low = [[shape.verts.new(point - one * thick) for point, one in zip(row, normals)] for row, normals in zip(grid, out)]
    for layer in (top, low):
        for a, b in zip(layer, layer[1:]):
            for j in range(len(a) - 1):
                shape.faces.new([a[j], a[j + 1], b[j + 1], b[j]])
    rim = [(0, j) for j in range(len(grid[0]))] + [(i, len(grid[0]) - 1) for i in range(1, len(grid))]
    rim += [(len(grid) - 1, j) for j in range(len(grid[0]) - 2, -1, -1)] + [(i, 0) for i in range(len(grid) - 2, 0, -1)]
    for (i, j), (k, m) in zip(rim, rim[1:] + rim[:1]):
        shape.faces.new([top[i][j], top[k][m], low[k][m], low[i][j]])
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    return shape


def placed(shape, matrix):
    bmesh.ops.transform(shape, matrix=matrix, verts=shape.verts)
    if matrix.determinant() < 0:
        bmesh.ops.reverse_faces(shape, faces=shape.faces)
    return shape


def together(*shapes):
    whole = bmesh.new()
    for shape in shapes:
        spots = {vert: whole.verts.new(vert.co) for vert in shape.verts}
        for face in shape.faces:
            whole.faces.new([spots[vert] for vert in face.verts])
        shape.free()
    return whole


def bevel(shape, width, steps=1, least=25):
    edges = [edge for edge in shape.edges if len(edge.link_faces) == 2 and edge.calc_face_angle(0) > math.radians(least)]
    if edges and width:
        bmesh.ops.bevel(shape, geom=edges, offset=width, offset_type="OFFSET", segments=steps, profile=0.5, affect="EDGES", clamp_overlap=True)
    return shape


# -- the vehicle -------------------------------------------------------------------------------------

class Model:
    def __init__(self, name):
        self.name, self.parts, self.copies, self.marks, self.pivots = name, [], [], {"bolts": [], "welds": [], "grooves": [], "soot": [], "oil": [], "pads": []}, {}
        self.facts, self.base = {}, Matrix.Identity(4)
        self.exact = False                                          # buildings: the far shape is made of the flat faces themselves

    @contextmanager
    def at(self, matrix):
        """Inside, all places are measured from here."""
        before, self.base = self.base, self.base @ matrix
        yield
        self.base = before

    def add(self, node, shape, kind="paint", weight=1.0, edge=0.008, steps=1, least=25, far=True, block=None, partly=False):
        """The number of the new part. far=False: too small to be seen from far away; "less": may be made simpler there;
        "keep": thin, but seen against the sky (an aerial): stays there as it is; "only": not in the near shape at all.
        block=(size, place): a stone or a bag among many; from far away it is a plain box of that size (far is not asked then).
        partly=True: a piece of it is hidden, like a chimney under the roof; it gets as much picture as its best seen place needs."""
        plain = placed(shape.copy(), self.base) if self.exact and edge and far is True else None
        bevel(shape, edge, steps, least)
        placed(shape, self.base)
        assert node in NODES and kind in KINDS, (node, kind)
        self.parts.append({"node": node, "shape": shape, "kind": KINDS.index(kind), "weight": weight, "far": "block" if block else far, "plain": plain,
                           "partly": partly,
                           "block": [list(row) for row in self.base @ block[1] @ Matrix.Diagonal((*(side / 2 for side in block[0]), 1))] if block else None})
        return len(self.parts) - 1

    def copy(self, part, matrix, node=None, far=None):
        """The same part once more, elsewhere; it uses the same place in the picture."""
        self.copies.append({"of": part, "matrix": self.base @ matrix @ self.base.inverted(), "node": node or self.parts[part]["node"],
                            "far": self.parts[part]["far"] if far is None else far})

    def both(self, node, shape, *rest, **more):
        """A part and its mirror image on the left side."""
        number = self.add(node, shape, *rest, **more)
        self.copy(number, flip_x())
        return number

    def own_both(self, node, make, *rest, **more):
        """Left and right each with its own place in the picture: large parts, so that dirt is not mirrored."""
        self.add(node, make(), *rest, **more)
        self.add(node, placed(make(), flip_x()), *rest, **more)

    # marks: only drawn, no triangles

    def bolts(self, start, end, count, out, radius=0.014, high=0.008):
        start, end, out = self.base @ Vector(start), self.base @ Vector(end), self.base.to_3x3() @ Vector(out)
        for k in range(count):
            at = start.lerp(end, k / max(1, count - 1)) if count > 1 else start
            self.marks["bolts"].append([*at, *Vector(out).normalized(), radius, high])

    def ring_of_bolts(self, at, out, ring, count, radius=0.012, high=0.007):
        at, out = self.base @ Vector(at), (self.base.to_3x3() @ Vector(out)).normalized()
        side = out.orthogonal().normalized()
        for k in range(count):
            angle = 2 * math.pi * k / count
            spot = at + (side * math.cos(angle) + out.cross(side) * math.sin(angle)) * ring
            self.marks["bolts"].append([*spot, *out, radius, high])

    def weld(self, *path, wide=0.014, high=0.006):
        for a, b in zip(path, path[1:]):
            self.marks["welds"].append([*(self.base @ Vector(a)), *(self.base @ Vector(b)), wide, high])

    def groove(self, *path, wide=0.007, deep=0.008):
        for a, b in zip(path, path[1:]):
            self.marks["grooves"].append([*(self.base @ Vector(a)), *(self.base @ Vector(b)), wide, deep])

    def soot(self, at, radius, strength=1.0, stretch=(1, 1, 1)):
        self.marks["soot"].append([*(self.base @ Vector(at)), radius, strength, *stretch])


    def oil(self, at, radius, strength=1.0):
        self.marks["oil"].append([*(self.base @ Vector(at)), radius, strength])

    def pad(self, at, wide, long, degrees=0.0):
        """A rough patch to walk on, on a surface that looks up."""
        angle = math.radians(degrees)
        self.marks["pads"].append([*(self.base @ Vector(at)), wide / 2, long / 2, math.cos(angle), math.sin(angle)])


# -- parts that many vehicles have -------------------------------------------------------------------

def grille(model, node, at, wide, long, slats, high=0.045, across=True, tilt=32, weight=0.9):
    """A frame with a dark hole in it and slanted slats over the hole. `at` = the middle on the surface."""
    x, y, z = at
    rim = 0.045
    model.add(node, box(wide - rim, long - rim, 0.006, (x, y, z + 0.004)), "dark", 0.3, 0, far=False)
    frame = together(box(wide, rim, high, (x, y + long / 2 - rim / 2, z + high / 2)), box(wide, rim, high, (x, y - long / 2 + rim / 2, z + high / 2)),
                     box(rim, long - 2 * rim, high, (x + wide / 2 - rim / 2, y, z + high / 2)),
                     box(rim, long - 2 * rim, high, (x - wide / 2 + rim / 2, y, z + high / 2)))
    model.add(node, frame, "paint", weight, 0.006)
    length, room = (wide, long) if across else (long, wide)
    step = (room - 2 * rim) / slats
    slat = None
    for k in range(slats):
        off = -room / 2 + rim + step * (k + 0.5)
        place = move(x, y + off, z + high * 0.62) if across else move(x + off, y, z + high * 0.62) @ turn("Z", 90)
        if slat is None:
            slat, first = model.add(node, placed(box(length - 2 * rim, step * 0.86, 0.008), place @ turn("X", tilt)), "paint", weight, 0), place @ turn("X", tilt)
        else:
            model.copy(slat, place @ turn("X", tilt) @ first.inverted())
    for a in (-1, 1):
        model.bolts((x + a * (wide / 2 - rim / 2), y - long / 2 + 0.03, z + high), (x + a * (wide / 2 - rim / 2), y + long / 2 - 0.03, z + high), 5, (0, 0, 1), 0.010)


def handle(model, node, at, wide, out=(0, 0, 1), along=(1, 0, 0), high=0.045, radius=0.008):
    at, out, along = Vector(at), Vector(out).normalized(), Vector(along).normalized()
    a, b = at - along * wide / 2, at + along * wide / 2
    return model.add(node, tube([a, a + out * high, b + out * high, b], radius, 4), "paint", 0.5, 0, far=False)


def hatch(model, node, at, radius, high=0.05, periscopes=0, facing=0.0, lid=True, sides=20, opened=0.0):
    """A ring with a domed lid, its hinge behind and a handle, and periscopes around it. opened = degrees the lid stands up."""
    x, y, z = at
    if opened:
        model.add(node, placed(disc(radius * 0.76, 0.004, sides), move(x, y, z + high + 0.001)), "dark", 0.4, 0, far=False)
        hinge = move(x, y, z + high + 0.02) @ turn("Z", facing) @ move(0, -radius * 0.82, 0)
        with model.at(hinge @ turn("X", opened)):
            model.add(node, placed(disc(radius * 0.80, 0.035, sides, 0.012, 0.022), move(0, radius * 0.82, 0)), "paint", 1.0, 0)
        lid = False
    model.add(node, placed(disc(radius, high, sides, 0.012), move(x, y, z)), "paint", 1.0, 0)
    model.weld(*[(x + math.cos(a) * radius, y + math.sin(a) * radius, z) for a in (2 * math.pi * k / 16 for k in range(17))])
    if lid:
        model.add(node, placed(disc(radius * 0.80, 0.035, sides, 0.012, 0.022), move(x, y, z + high)), "paint", 1.0, 0)
        back = move(x, y, z + high) @ turn("Z", facing)
        for side in (-1, 1):
            model.add(node, placed(box(0.05, 0.16, 0.045, (side * radius * 0.36, -radius * 0.86, 0.022)), back), "paint", 0.8, 0.006, far=False)
        spot = back @ Vector((0, radius * 0.38, 0.045))
        handle(model, node, spot, 0.16, along=(math.cos(math.radians(facing)), math.sin(math.radians(facing)), 0))
        model.ring_of_bolts((x, y, z + high + 0.03), (0, 0, 1), radius * 0.68, 10, 0.011)
    for k in range(periscopes):
        angle = facing + 360 * k / periscopes
        periscope(model, node, move(x, y, z) @ turn("Z", angle) @ move(0, radius + 0.035, 0), 0.15, high + 0.055)


def periscope(model, node, place, wide=0.16, high=0.1):
    """A small prism block with glass at its front (+y)."""
    body = side_profile([(-0.055, 0), (0.05, 0), (0.05, high * 0.45), (0.042, high), (-0.02, high), (-0.055, high * 0.7)], -wide / 2, wide / 2)
    model.add(node, placed(body, place), "paint", 0.8, 0.006, far=False)
    glass = slab([(wide * 0.38, 0.051, high * 0.40), (-wide * 0.38, 0.051, high * 0.40), (-wide * 0.38, 0.045, high * 0.88), (wide * 0.38, 0.045, high * 0.88)], 0.004)
    model.add(node, placed(glass, place), "glass", 0.6, 0, far=False)


def bin_box(model, node, low, high, lid=True, latches=2, out=(1, 0, 0), front=0.0, weight=1.0):
    """A stowage box between two corners, with a lid that stands over, hinges and latches on its outer side."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    cover = 0.028 if lid else 0.0
    body = side_profile([(y0, z0), (y1, z0), (y1, z0 + (z1 - z0) * 0.35), (y1 - front, z1 - cover), (y0, z1 - cover)], x0, x1)
    model.add(node, body, "paint", weight, 0.012)
    if lid:
        model.add(node, top_profile([(x0 - 0.01, y0 - 0.008), (x1 + 0.01, y0 - 0.008), (x1 + 0.01, y1 - front + 0.004), (x0 - 0.01, y1 - front + 0.004)],
                                    z1 - cover + 0.002, z1), "paint", weight, 0.007)
        model.groove((x0 + 0.03, y0 + 0.05, z1), (x1 - 0.03, y0 + 0.05, z1))
        model.groove((x0 + 0.03, y1 - front - 0.05, z1), (x1 - 0.03, y1 - front - 0.05, z1))
    side = x1 if out[0] > 0 else x0
    for k in range(latches):
        y = y0 + (y1 - front - y0) * (k + 0.5) / latches
        model.add(node, box(0.018, 0.045, 0.075, (side + 0.009 * (1 if out[0] > 0 else -1), y, z1 - cover - 0.025)), "paint", 0.5, 0.004, far=False)


def road_wheel(model, node, at, radius, wide, spokes=0):
    """Two discs with rubber tyres and a hub; the outer side is +x."""
    tyre = lathe([(-wide / 2, radius * 0.86), (-wide / 2, radius - 0.012), (-wide / 2 + 0.012, radius), (-wide * 0.10, radius), (-wide * 0.08, radius * 0.9),
                  (wide * 0.08, radius * 0.9), (wide * 0.10, radius), (wide / 2 - 0.012, radius), (wide / 2, radius - 0.012), (wide / 2, radius * 0.86)], 18)
    dish = lathe([(wide / 2 - 0.012, radius * 0.86), (wide / 2 - 0.004, radius * 0.80), (wide / 2 - 0.085, radius * 0.70), (wide / 2 - 0.10, radius * 0.42),
                  (wide / 2 - 0.03, radius * 0.34), (wide / 2 + 0.012, radius * 0.30), (wide / 2 + 0.030, radius * 0.24), (wide / 2 + 0.030, 0.0)], 18)
    place = move(*at) @ turn("Z", -90)
    rubber = model.add(node, placed(tyre, place), "rubber", 0.75, 0)
    steel = model.add(node, placed(dish, place), "paint", 0.9, 0)
    x, y, z = at
    model.ring_of_bolts((x + wide / 2 - 0.09, y, z), (1, 0, 0), radius * 0.56, 10, 0.016, 0.012)
    model.ring_of_bolts((x + wide / 2 + 0.028, y, z), (1, 0, 0), radius * 0.17, 6, 0.011, 0.008)
    return rubber, steel


def toothed_wheel(model, node, at, radius, wide, teeth):
    """The driving wheel: two rings of teeth and a hub."""
    shapes = []
    for side in (-1, 1):
        ring = []
        for k in range(teeth * 4):
            angle = 2 * math.pi * k / (teeth * 4)
            ring.append((angle, radius * (1.0 if k % 4 in (1, 2) else 0.87)))
        x = side * wide * 0.32
        shapes.append(loft([[(x + off, math.cos(a) * r, math.sin(a) * r) for a, r in ring] for off in (-0.022, 0.022)]))
    drum = placed(lathe([(-wide * 0.36, radius * 0.55), (wide * 0.32, radius * 0.62), (wide * 0.36, radius * 0.58), (wide * 0.36, radius * 0.40), (wide * 0.46, radius * 0.34),
                         (wide * 0.46, 0.0)], 16), turn("Z", -90))
    x, y, z = at
    model.ring_of_bolts((x + wide * 0.36, y, z), (1, 0, 0), radius * 0.49, 12, 0.013, 0.010)
    return [model.add(node, placed(together(*shapes), move(*at)), "track", 0.6, 0), model.add(node, placed(drum, move(*at)), "paint", 0.8, 0)]


def smooth_path(points, step):
    """A closed line through points -> places at an equal distance: (point, direction)."""
    points = [Vector(point) for point in points]
    lengths = [(points[(k + 1) % len(points)] - points[k]).length for k in range(len(points))]
    whole = sum(lengths)
    count = round(whole / step)
    made, k, gone = [], 0, 0.0
    for number in range(count):
        want = whole * number / count
        while gone + lengths[k] < want:
            gone, k = gone + lengths[k], k + 1
        a, b = points[k], points[(k + 1) % len(points)]
        made.append((a.lerp(b, (want - gone) / lengths[k]), (b - a).normalized()))
    return made, whole / count


def track(model, node, wheels, wide, link, x, thick=0.060, keep=None, more=()):
    """Single links around circles [(y, z, radius)] given in the order front, bottom from front to back, back, top from back to front.
    For a torn track: keep = which places of the belt still have a link, more = places of links that lie elsewhere."""
    line = belt(wheels, thick / 2)
    places, pitch = smooth_path([(0, y, z) for y, z in line], link)
    body = side_profile([(-pitch * 0.38, -thick / 2), (pitch * 0.38, -thick / 2), (pitch * 0.46, 0), (pitch * 0.38, thick / 2), (-pitch * 0.38, thick / 2), (-pitch * 0.46, 0)],
                        -wide / 2, wide / 2)
    pads = [box(wide * 0.42, pitch * 0.56, 0.022, (side * wide * 0.235, 0, -thick / 2 - 0.010), 1.0) for side in (-1, 1)]
    horn = loft([[(-0.035, -0.045, thick / 2), (0.035, -0.045, thick / 2), (0.035, 0.045, thick / 2), (-0.035, 0.045, thick / 2)],
                 [(-0.016, -0.02, thick / 2 + 0.075), (0.016, -0.02, thick / 2 + 0.075), (0.016, 0.02, thick / 2 + 0.075), (-0.016, 0.02, thick / 2 + 0.075)]])
    for pad in pads:                                      # nobody sees where a pad lies on its link
        bmesh.ops.delete(pad, geom=[face for face in pad.faces if face.normal.z > 0.9], context="FACES_ONLY")
    ends = [box(0.045, pitch * 0.66, thick * 1.25, ((1 if x > 0 else -1) * (wide / 2 + 0.012), 0, 0))]

    def frame(point, back):
        along = -back                                     # the belt runs backwards at the bottom: there a link's top looks up
        up = Vector((0, -along.z, along.y))
        return Matrix(((1, 0, 0, x), (0, along.y, up.y, point.y), (0, along.z, up.z, point.z), (0, 0, 0, 1)))
    frames = [frame(point, along) for point, along in places if keep is None or keep(point)] + list(more)
    first = frames[0]
    numbers = [model.add(node, placed(shape, first), kind, weight, 0, far=far) for shape, kind, weight, far in (
        (body, "track", 1.6, True), (together(*pads), "rubber", 1.3, True), (horn, "track", 0.8, False), (ends[0], "track", 0.9, False))]
    back = first.inverted()
    for place in frames[1:]:
        for number in numbers:
            model.copy(number, place @ back, node)
    coarse = belt(wheels, 0.0, 3)
    model.facts.setdefault("belts", {})[node] = {"outer": belt(wheels, thick + 0.02, 3), "inner": coarse, "x": (x - wide / 2, x + wide / 2), "part": numbers[0],
                                                "lying": [[list(row) for row in place] for place in more], "top": thick / 2}
    return frames, pitch


def belt(wheels, off, steps=7):
    """The outer line of a belt around circles, as a closed list of (y, z)."""
    line, count = [], len(wheels)
    touch = []
    for k in range(count):
        (y0, z0, r0), (y1, z1, r1) = wheels[k], wheels[(k + 1) % count]
        r0, r1 = r0 + off, r1 + off
        along = Vector((y1 - y0, z1 - z0))
        long = along.length
        along = along / long
        out = Vector((-along.y, along.x))                 # outside, when the belt runs backwards at the bottom
        lean = (r0 - r1) / long
        out = (out * math.sqrt(max(0.0, 1 - lean * lean)) + along * lean)
        touch.append((Vector((y0, z0)) + out * r0, Vector((y1, z1)) + out * r1, out))
    for k in range(count):
        middle, radius = Vector(wheels[k][:2]), wheels[k][2] + off
        before, after = touch[k - 1][2], touch[k][2]
        a, b = math.atan2(before.y, before.x), math.atan2(after.y, after.x)
        swing = (b - a + math.pi) % (2 * math.pi) - math.pi
        parts = max(1, round(abs(swing) / (math.pi / 2) * steps))
        for j in range(parts + 1):
            angle = a + swing * j / parts
            line.append(tuple(middle + Vector((math.cos(angle), math.sin(angle))) * radius))
    clean = [line[0]]
    for point in line[1:]:
        if (Vector(point) - Vector(clean[-1])).length > 1e-4:
            clean.append(point)
    return clean
