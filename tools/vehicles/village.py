"""A village of eastern Europe of our own: houses with sheet-metal roofs, sheds, fences, poles, an apartment block, ruins.

x right, y to the front, z up, metres, the ground is z = 0. The node "hull" is the building, "turret" the snow that lies on
it (vehicles.py names them "house" and "snow" in the file, and leaves the snow out of the paints without snow).
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector, noise

import parts
from parts import box, disc, lathe, loft, move, placed, tube, turn

BAKE = {"open": 4.5, "cavity": 0.32, "round": 0.03, "floor": True}


def rough(x, y, seed, size=1.0):
    """-1 .. 1, soft and always the same."""
    spot = Vector((x / size, y / size, seed * 7.3))
    return 0.65 * noise.noise(spot) + 0.35 * noise.noise(spot * 2.7 + Vector((5, 3, 1)))


def cells(us, vs, keep, place, under=True):
    """A plate of cells between two layers; cells that are not kept leave holes with proper rims. place(u, v, layer)."""
    shape, verts, below = bmesh.new(), {}, []

    def vert(i, j, layer):
        if (i, j, layer) not in verts:
            verts[i, j, layer] = shape.verts.new(place(us[i], vs[j], layer))
        return verts[i, j, layer]
    have = {(i, j) for i in range(len(us) - 1) for j in range(len(vs) - 1) if keep((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2)}
    for i, j in have:
        shape.faces.new([vert(i, j, 0), vert(i + 1, j, 0), vert(i + 1, j + 1, 0), vert(i, j + 1, 0)])
        below.append(shape.faces.new([vert(i, j, 1), vert(i, j + 1, 1), vert(i + 1, j + 1, 1), vert(i + 1, j, 1)]))
        for (di, dj), (a, b) in (((0, -1), ((0, 0), (1, 0))), ((1, 0), ((1, 0), (1, 1))), ((0, 1), ((1, 1), (0, 1))), ((-1, 0), ((0, 1), (0, 0)))):
            if (i + di, j + dj) not in have:
                shape.faces.new([vert(i + a[0], j + a[1], 1), vert(i + b[0], j + b[1], 1), vert(i + b[0], j + b[1], 0), vert(i + a[0], j + a[1], 0)])
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    if not under:                                                         # nobody sees it
        bmesh.ops.delete(shape, geom=below, context="FACES_ONLY")
    return shape


def clipped(us, vs, field, place, rim="all", least=0.10):
    """Like cells, but cut where field(u, v) falls below 0, so the outline is a smooth line. Pieces much smaller than the largest go.
    rim "all": a plate with an underside; "border": only the edges of the whole field get a side (snow thins out by itself)."""
    value = [[field(u, v) for v in vs] for u in us]
    spots, faces = {}, []

    def spot(a, b=None):
        key = a if b is None else (min(a, b), max(a, b))
        if key not in spots:
            if b is None:
                spots[key] = (us[a[0]], vs[a[1]])
            else:
                (i, j), (k, m) = key
                part = value[i][j] / (value[i][j] - value[k][m])
                spots[key] = (us[i] + (us[k] - us[i]) * part, vs[j] + (vs[m] - vs[j]) * part)
        return key
    for i in range(len(us) - 1):
        for j in range(len(vs) - 1):
            a, b, c, d = (i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)
            whole = all(value[x][y] > 0 for x, y in (a, b, c, d))
            for corners in ((a, b, c, d),) if whole else ((a, b, c), (a, c, d)) if (i + j) % 2 else ((a, b, d), (b, c, d)):
                line = []
                for one, two in zip(corners, corners[1:] + corners[:1]):
                    f, g = value[one[0]][one[1]], value[two[0]][two[1]]
                    if f > 0:
                        line.append(spot(one))
                    if (f > 0) != (g > 0):
                        line.append(spot(one, two))
                if len(line) > 2:
                    faces.append(line)
    home = {key: key for key in spots}

    def root(key):
        while home[key] != key:
            home[key] = home[home[key]]
            key = home[key]
        return key
    for line in faces:
        for key in line[1:]:
            home[root(key)] = root(line[0])
    size = {}
    for line in faces:
        rows = [spots[key] for key in line]
        size[root(line[0])] = size.get(root(line[0]), 0) + abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(rows, rows[1:] + rows[:1])))
    faces = [line for line in faces if size[root(line[0])] >= least * max(size.values())]
    shape, made = bmesh.new(), {}

    def vert(key, layer):
        if (key, layer) not in made:
            made[key, layer] = shape.verts.new(place(*spots[key], layer))
        return made[key, layer]
    edges = {}
    for line in faces:
        shape.faces.new([vert(key, 0) for key in line])
        for one, two in zip(line, line[1:] + line[:1]):
            edges[(one, two)] = edges.get((one, two), 0) + 1
        if rim == "all":
            shape.faces.new([vert(key, 1) for key in reversed(line)])
    on_border = lambda key: spots[key][0] in (us[0], us[-1]) or spots[key][1] in (vs[0], vs[-1])
    for one, two in edges:
        if (two, one) not in edges and (rim == "all" or (on_border(one) and on_border(two))):
            shape.faces.new([vert(two, 0), vert(one, 0), vert(one, 1), vert(two, 1)])
    a, b, c = (Vector(place(u, v, 0)) for u, v in ((us[0], vs[0]), (us[-1], vs[0]), (us[0], vs[-1])))
    if (b - a).cross(c - a).dot(a - Vector(place(us[0], vs[0], 1))) < 0:          # layer 0 is the outer one
        bmesh.ops.reverse_faces(shape, faces=shape.faces)
    return shape


def flat(shape):
    bmesh.ops.dissolve_degenerate(shape, dist=1e-3, edges=shape.edges)            # one tiny edge can stop the next step altogether
    bmesh.ops.dissolve_limit(shape, angle_limit=0.004, verts=shape.verts, edges=shape.edges)
    return shape


def steps(start, end, size):
    count = max(1, round((end - start) / size))
    return [start + (end - start) * k / count for k in range(count + 1)]


def wall(a, b, height, thick, openings=(), top=None, bottom=0.0, trim=0.0):
    """From a to b (the outside is on the right hand); openings (middle, width, sill, height); top(u): where it broke off;
    trim: so much shorter at both ends, where it meets another wall."""
    a, b = Vector(a), Vector(b)
    long, way = (b - a).length, (b - a).normalized()
    out = Vector((way.y, -way.x))
    us, vs = {trim, long - trim}, {bottom, height}
    for middle, wide, sill, high in openings:
        us |= {middle - wide / 2, middle + wide / 2}
        vs |= {sill, sill + high}
    if top:
        us |= set(steps(trim, long - trim, 0.24))
        vs |= set(steps(bottom, height, 0.17))
    us, vs = ([value for k, value in enumerate(line) if not k or value - line[k - 1] > 1e-4] for line in (sorted(us), sorted(vs)))

    def keep(u, v):
        return not any(abs(u - middle) < wide / 2 and sill < v < sill + high for middle, wide, sill, high in openings) and (not top or v < top(u))

    def place(u, v, layer):
        spot = a + way * u - out * (thick * layer)
        return spot.x, spot.y, v
    return flat(cells(us, vs, keep, place))


def on_wall(a, b, u, z):
    """The place of a window: x along the wall (to the right, seen from outside), y out of it."""
    a, b = Vector(a), Vector(b)
    way = (b - a).normalized()
    out, spot = Vector((way.y, -way.x)), a + way * u
    return Matrix(((-way.x, out.x, 0, spot.x), (-way.y, out.y, 0, spot.y), (0, 0, 1, z), (0, 0, 0, 1)))


def snow(model, corners, thick=0.14, cover=0.55, seed=1, size=1.7, hang=0.0, cell=0.24, keep=None):
    """Snow in patches on a sloping plate: corners (left low, right low, right high, left high). More of it lies low and at the ridge."""
    wide = (Vector(corners[1]) - Vector(corners[0])).length
    long = (Vector(corners[3]) - Vector(corners[0])).length
    out = (Vector(corners[1]) - Vector(corners[0])).cross(Vector(corners[3]) - Vector(corners[0])).normalized()
    out = out if out.z > 0 else -out
    us, vs = steps(0, 1, cell / wide), steps(0, 1, cell / long)

    def much(u, v):
        if keep and not keep(u, v):
            return -0.35
        low, ridge = math.exp(-(v * long / 0.75) ** 2), math.exp(-((1 - v) * long / 0.45) ** 2)
        return rough(u * wide, v * long * 0.8, seed, size) + 0.22 * rough(u * wide, v * long, seed + 5, 0.55) + (cover - 0.5) * 1.7 + 0.75 * low * (1 if hang else 0.4) + 0.35 * ridge

    def place(u, v, layer):
        spot = parts.patch(corners, u, v)
        lies = max(0.0, much(u, v))
        high, first = min(1.0, lies * 2.1), min(1.0, lies / 0.12)
        high = high * high * (3 - 2 * high)                         # it thins out, it does not end like paper; the paint goes on beyond it
        cover_ = 0.056 * first * (2 - first)                        # but where it lies it covers the seams of the roof
        edge = 1.0 if 0.001 < u < 0.999 else 0.55
        over = (spot - parts.patch(corners, u, min(1, v + 0.01))).normalized() * hang + Vector((0, 0, -hang * 0.5)) if hang and v < 0.001 and high > 0.3 else Vector((0, 0, 0))
        if layer:
            return spot + out * 0.004
        return spot + out * (-0.004 + cover_ + (thick - 0.05) * high * edge * (0.95 + 0.55 * rough(u * wide, v * long, seed + 3, 0.6))) + over
    shape = clipped(us, vs, much, place, "border", 0.012)
    if len(shape.faces):
        model.add("turret", shape, "canvas", 0.42, 0)


def drift(model, points, seed, high=0.30, wide=0.95, gaps=(), ends="round"):
    """Snow the wind has blown against walls that go from point to point (the last one the same as the first: all the way round).
    It does not end in a rim: it gets so low that the bumps of the ground swallow it, here sooner, there later.
    gaps: (number of the wall, metres along it, half of the gap). ends: "round", or "same" for pieces that stand in a row."""
    points = [Vector(point) for point in points]
    ways = [(b - a).normalized() for a, b in zip(points, points[1:])]
    closed, line = (points[0] - points[-1]).length < 1e-3, []            # (foot, which way is out, how much of the snow, how much of the bumps)
    for number, (a, b, way) in enumerate(zip(points, points[1:], ways)):
        out, long = Vector((way.y, -way.x)), (b - a).length
        mine, free = [gap[1:] for gap in gaps if gap[0] == number], (not closed and number == 0, not closed and number == len(ways) - 1)
        for u in steps(0, long, 0.30):
            much = 0.18 if any(abs(u - middle) < half for middle, half in mine) else 1.0
            near = min(u if free[0] else 9.0, long - u if free[1] else 9.0)
            line.append((a + way * u, out, much if ends == "same" else much * min(1.0, near / 0.7), min(1.0, near / 0.5) if ends == "same" else 1.0))
        if number < len(ways) - 1 or closed:
            after = Vector((ways[(number + 1) % len(ways)].y, -ways[(number + 1) % len(ways)].x))
            if way.x * after.x + way.y * after.y > 0.1:                      # round an outer corner
                line += [(b, (out * (1 - t) + after * t).normalized(), 1.0, 1.0) for t in (0.25, 0.5, 0.75)]
    if closed:
        line.append(line[0])

    def place(k, v, layer):
        foot, out, much, wild = line[round(k)]
        x, y = foot
        tall = high * (0.65 + 0.7 * rough(x, y, seed, 1.3) * wild) * much
        spot = foot + out * (v * wide * (0.95 + (0.6 * rough(x, y, seed + 3, 0.9) + 0.35 * rough(x, y, seed + 4, 0.35)) * wild) - 0.02)
        bumps = 0.030 * (1 - v) + (0.045 * rough(spot.x, spot.y, seed + 1, 0.5) + 0.030 * rough(spot.x, spot.y, seed + 2, 0.22) * v) * min(1, 4 * v) * wild
        return spot.x, spot.y, -0.09 if layer else max(0.0, tall) * (1 - v) ** 1.7 + bumps * max(much, 0.4) + 0.012 * v - 0.075 * v ** 4 - 0.07 * (1 - min(1.0, much / 0.18))
    model.add("turret", cells(range(len(line)), (0, 0.18, 0.40, 0.60, 0.76, 0.89, 1.0), lambda u, v: True, place, under=False), "canvas", 0.35, 0)


def pane(wide, high, at):
    """One flat face that looks to +y: glass, or the dark behind it."""
    x, y, z = at
    shape = bmesh.new()
    shape.faces.new([shape.verts.new((x + u * wide / 2, y, z + v * high / 2)) for u, v in ((1, -1), (-1, -1), (-1, 1), (1, 1))])
    return shape


def again(model, numbers, first, new):
    for number in numbers:
        model.copy(number, new @ first.inverted())


GLASS = (0, 2, 5, 3, 6, 1, 4, 7, 0, 2, 1)                             # which glass the next window gets: 0, 1, 4, 5 sky, 2 and 6 curtains, 3 and 7 dark


def glazing(model, place, wide, high, bars, which):
    """The glass of one window, as large as its opening. Every kind is drawn once for each size, all windows of that kind share it.
    bars: (from, to, lower, upper) in metres from the middle of the lower edge: the frame, also painted on the glass behind it, for far away."""
    which, kept = GLASS[which % len(GLASS)], model.facts.setdefault("glass", [])
    known = next((one for one in kept if one["kind"] == which and one["size"] == [wide, high]), None)
    if known:
        return model.copy(known["part"], place @ Matrix(known["place"]).inverted())
    along = place.to_3x3() @ Vector((1, 0, 0))
    turned = max(along, key=abs) < 0
    rows = [[a / wide + 0.5, b / wide + 0.5, low / high, top / high] for a, b, low, top in ((-wide / 2, 0.07 - wide / 2, 0, high), (wide / 2 - 0.07, wide / 2, 0, high), (-wide / 2, wide / 2, 0, 0.07), (-wide / 2, wide / 2, high - 0.07, high), *bars)]
    with model.at(place):
        number = model.add("hull", pane(wide, high, (0, -0.109, high / 2)), "glass", 0.9, 0)
    kept.append({"part": number, "kind": which, "size": [wide, high], "place": [list(row) for row in place], "bars": [[1 - b, 1 - a, low, top] if turned else [a, b, low, top] for a, b, low, top in rows]})


def window(model, place, wide, high, shutters=True, broken=False, askew=0.0, sill="wood"):
    """In an opening whose lower edge has its middle at `place`."""
    start = len(model.parts)
    with model.at(place):
        for x in (-wide / 2 + 0.035, wide / 2 - 0.035):
            model.add("hull", box(0.07, 0.07, high, (x, -0.10, high / 2)), "rope", 0.8, 0.008, far=broken)
        for z in (0.035, high - 0.035, high * 0.70):
            model.add("hull", box(wide - 0.14, 0.06, 0.07 if z != high * 0.70 else 0.045, (0, -0.10, z)), "rope", 0.8, 0, far=broken)
        model.add("hull", box(0.05, 0.055, high * 0.70 - 0.05, (0, -0.10, high * 0.35)), "rope", 0.8, 0, far=broken)
        model.add("hull", pane(wide - 0.02, high - 0.02, (0, -0.26, high / 2)), "dark", 0.3, 0)
        for x in (-wide / 2 - 0.06, wide / 2 + 0.06):                          # boards around the hole
            model.add("hull", box(0.12, 0.035, high + 0.22, (x, 0.012, high / 2)), "rope", 0.8, 0.008)
        model.add("hull", box(wide + 0.30, 0.045, 0.13, (0, 0.016, high + 0.075)), "rope", 0.8, 0.008)
        model.add("hull", box(wide + 0.28, 0.16, 0.05, (0, 0.03, -0.028)), sill, 0.8, 0.010)
        if shutters:
            half = wide / 2
            for side in (1, -1):
                tilt = turn("Y", askew if side > 0 else 0)
                spot = move(side * (half + 0.13 + half / 2), 0.045, high) @ tilt
                model.add("hull", placed(box(half, 0.035, high + 0.06, (0, 0, -high / 2)), spot), "wood", 1.0, 0.008)
                for z in (-0.22, -high + 0.22):
                    model.add("hull", placed(box(half - 0.04, 0.03, 0.10, (0, 0.03, z)), spot), "wood", 0.7, 0.006, far=False)
        model.add("turret", loft([[(-wide / 2 - 0.13, 0.108, 0.0), (wide / 2 + 0.13, 0.108, 0.0), (wide / 2 + 0.13, -0.03, 0.0), (-wide / 2 - 0.13, -0.03, 0.0)],
                                  [(-wide / 2 - 0.10, 0.085, 0.055), (wide / 2 + 0.08, 0.085, 0.045), (wide / 2 + 0.10, -0.03, 0.085), (-wide / 2 - 0.11, -0.03, 0.075)]]), "canvas", 0.4, 0, far=False)
    return range(start, len(model.parts))


def door(model, place, wide, high, opened=0.0):
    with model.at(place):
        for x in (-wide / 2 - 0.05, wide / 2 + 0.05):
            model.add("hull", box(0.12, 0.05, high + 0.12, (x, 0.012, high / 2 + 0.06)), "rope", 0.8, 0.008)
        model.add("hull", box(wide + 0.32, 0.06, 0.14, (0, 0.016, high + 0.09)), "rope", 0.8, 0.008)
        with model.at(move(-wide / 2, -0.12, 0) @ turn("Z", -opened)):
            model.facts["boards"].append(model.add("hull", box(wide, 0.05, high, (wide / 2, 0, high / 2)), "wood", 1.1, 0.008))
            for z in (0.35, high * 0.52, high - 0.30):
                model.add("hull", box(wide - 0.10, 0.03, 0.12, (wide / 2, 0.035, z)), "wood", 0.8, 0.006, far=False)
            model.add("hull", tube([(wide - 0.12, 0.03, high * 0.48), (wide - 0.12, 0.09, high * 0.48), (wide - 0.24, 0.09, high * 0.48)], 0.012, 5), "dark", 0.4, 0, far=False)
        model.add("hull", box(wide, 0.01, high, (0, -0.34, high / 2)), "dark", 0.3, 0)


def roof(model, corners, thick=0.07, keep=None, seams=0.62, kind="gunmetal", torn=0.22):
    """One side of a roof: corners (left low, right low, right high, left high)."""
    wide, long = (Vector(corners[1]) - Vector(corners[0])).length, (Vector(corners[3]) - Vector(corners[0])).length
    out = (Vector(corners[1]) - Vector(corners[0])).cross(Vector(corners[3]) - Vector(corners[0])).normalized()
    out = out if out.z > 0 else -out
    place = lambda u, v, layer: parts.patch(corners, u, v) + out * (thick * (1 - layer))
    shape = clipped(steps(0, 1, torn / wide), steps(0, 1, torn / long), keep, place) if keep else cells((0, 1), (0, 1), lambda u, v: True, place)
    model.add("hull", flat(shape), kind, 1.25, 0 if keep else 0.012, far="less" if keep else True)
    seam = None
    for k in range(1, int(wide / seams) + (1 if wide % seams > 0.2 else 0)):          # standing seams, real ones: they throw shadows
        u = k * seams / wide
        runs, start = [], None
        for v in steps(0, 1, torn / long) + [2]:
            here = v <= 1 and (not keep or min(keep(u - 0.03 / wide, v), keep(u + 0.03 / wide, v)) > 0)
            if here and start is None:
                start = v
            if not here and start is not None:
                runs.append((start, min(v, 1)))
                start = None
        for v0, v1 in runs:
            if (v1 - v0) * long < 0.3:
                continue
            p, q = (parts.patch(corners, u, v) + out * (thick + 0.018) for v in (v0, v1))
            model.groove(p - out * 0.018, q - out * 0.018, wide=0.024, deep=0.0)              # hidden under the seam; from far away it is the seam
            if seam and not keep:
                model.copy(seam[0], Matrix.Translation(p - seam[1]))
            else:
                across = (Vector(corners[1]) - Vector(corners[0])).normalized() * 0.016
                up = out * 0.024
                number = model.add("hull", loft([[p - across - up, p + across - up, p + across * 0.6 + up, p - across * 0.6 + up], [q - across - up, q + across - up, q + across * 0.6 + up, q - across * 0.6 + up]]), kind, 0.9, 0, far=False)
                seam = (number, p)


def chimney(model, x, y, low, high, wide=0.62):
    model.add("hull", box(wide, wide, high - low, (x, y, (low + high) / 2)), "bare", 1.0, 0.012, partly=True)
    model.add("hull", box(wide + 0.14, wide + 0.14, 0.12, (x, y, high - 0.06)), "bare", 0.8, 0.012)
    model.add("hull", box(wide - 0.22, wide - 0.22, 0.02, (x, y, high + 0.012)), "dark", 0.4, 0, far=False)
    model.soot((x, y, high + 0.05), 0.55, 0.9)
    lid = loft([[(x + u * r, y + v * r, z) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for r, z in ((wide / 2 + 0.02, high + 0.26), (wide / 2 - 0.05, high + 0.33))])
    model.add("hull", lid, "gunmetal", 0.6, 0, far=False)
    for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        model.add("hull", box(0.03, 0.03, 0.27, (x + u * (wide / 2 - 0.08), y + v * (wide / 2 - 0.08), high + 0.13)), "dark", 0.3, 0, far=False)
    model.add("turret", loft([[(x + u * r, y + v * r, z) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for r, z in ((wide / 2 + 0.01, high + 0.335), (wide / 2 - 0.02, high + 0.42), (wide / 2 - 0.14, high + 0.47))]), "canvas", 0.4, 0)


def debris(model, spots, seed, planks=10, bricks=60, sheets=4):
    """What fell down: bricks and lumps as copies, planks, bent roof sheets."""
    luck, before = random.Random(seed), len(model.parts)
    spots = [(*spot, 0.0)[:4] for spot in spots]

    def ground(spot, x, y):
        return spot[3](x, y) if callable(spot[3]) else spot[3]
    first = []
    for k in range(6):
        x, y, wide, _ = spots[k % len(spots)]
        shape = box(0.25, 0.12, 0.09) if k < 3 else parts.bevel(box(0.36 - 0.05 * (k % 2), 0.28, 0.17 + 0.03 * k % 0.09), 0.07) or box(0.3, 0.3, 0.2)
        spot = move(x + wide * (0.75 + 0.1 * (k % 3)) * math.cos(1.05 * k + 0.4), y + wide * (0.75 + 0.1 * (k % 3)) * math.sin(1.05 * k + 0.4), 0.12 + ground(spots[k % len(spots)], x, y)) @ turn("Z", 47 * k)
        first.append((model.add("hull", placed(shape, spot), "bare" if k < 3 else "paint", 1.6, 0, far=False), spot))
    for _ in range(bricks):
        x, y, wide, _ = here = luck.choice(spots)
        away, angle = wide * luck.random() ** 0.7, luck.uniform(0, 6.3)
        level = ground(here, x + away * math.cos(angle), y + away * math.sin(angle))
        big = luck.random() < 0.35
        size = luck.uniform(0.7, 2.0) if big else luck.uniform(0.9, 1.2)
        number, start = first[luck.randrange(3) + (3 if big else 0)]
        model.copy(number, move(x + away * math.cos(angle), y + away * math.sin(angle), level + 0.03 + (0.34 if wide < 2.5 else 0.10) * max(0, 1 - away / wide) * luck.random())
                   @ turn("Z", luck.uniform(0, 360)) @ turn("X", luck.uniform(-35, 35)) @ turn("Y", luck.uniform(-30, 30)) @ Matrix.Scale(size, 4) @ start.inverted())
    for k in range(planks):
        x, y, wide, _ = here = luck.choice(spots)
        x, y = x + luck.uniform(-wide, wide) * 0.75, y + luck.uniform(-wide, wide) * 0.75
        level = ground(here, x, y)
        spot = move(x, y, level + luck.uniform(0.05, 0.35)) @ turn("Z", luck.uniform(0, 180)) @ turn("Y", luck.uniform(-14, 14))
        model.add("hull", placed(box(luck.uniform(1.2, 3.4), luck.choice((0.10, 0.16)), luck.choice((0.04, 0.12))), spot), "wood", 0.7, 0.006, far=k % 3 == 0)
    for k in range(sheets):
        x, y, wide, _ = here = luck.choice(spots)
        x, y = x + luck.uniform(-wide, wide) * 0.75, y + luck.uniform(-wide, wide) * 0.75
        level = ground(here, x, y)
        spot = move(x, y, level + luck.uniform(0.10, 0.30)) @ turn("Z", luck.uniform(0, 180)) @ turn("X", luck.uniform(-16, 16))
        a, b, bend = luck.uniform(0.6, 1.3), luck.uniform(1.0, 2.1), luck.uniform(0.05, 0.22)
        model.add("hull", placed(parts.sheet([[(a * u, b * v, bend * (u * u * 4 - v * u * 3)) for u in (-0.5, -0.17, 0.17, 0.5)] for v in (-0.5, 0, 0.5)], 0.02), spot), "gunmetal", 0.8, 0, far="less")
    model.facts.setdefault("loose", []).extend(range(before, len(model.parts)))


# -- houses ----------------------------------------------------------------------------------------------

def house(long=11.0, deep=7.2, high=2.95, rise=3.1, seed=1, hit=None, porch=-1.6, cover=0.56, vents=(2.2,), smoke=(-1.4, 0.8)):
    """hit = (x, side, radius): where a shell came through the roof."""
    model = parts.Model("house")
    model.exact = True
    model.facts["boards"] = []
    x0, x1, y0, y1, base = -long / 2, long / 2, -deep / 2, deep / 2, 0.42
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    luck = random.Random(seed)
    top_z = base + high

    def near(x, y):                                                       # 0 far from the shell hole .. 1 in it, ragged
        if not hit:
            return 0.0
        away = math.hypot(x - hit[0], (y - hit[1] * deep * 0.32) * 0.9)
        return max(0.0, min(1.0, 1.45 - away / hit[2] + 0.42 * rough(x, y, seed, 0.7)))
    model.add("hull", loft([[(x * 1.0 + math.copysign(0.07, x), y + math.copysign(0.07, y), z) for x, y in corners] for z in (-0.35, base)]), "track", 0.8, 0.015)
    # walls with their holes; windows are copies of the first one
    front = [(long / 2 - porch, 0.95, base + 0.02, 2.00)]
    for u in (0.145, 0.61, 0.86) if long > 9 else (0.18, 0.80):
        spot = long * (1 - u)
        if abs(spot - front[0][0]) > 1.9:
            front.append((spot, 1.05, base + 0.85, 1.30))
    back = [(long * u, 1.05, base + 0.85, 1.30) for u in ((0.14, 0.38, 0.62, 0.86) if long > 9 else (0.25, 0.72))]
    ends = [(deep * u, 1.05, base + 0.85, 1.30) for u in (0.28, 0.72)]
    first = None
    for number, (a, b, holes) in enumerate(((corners[0], corners[1], back), (corners[1], corners[2], ends), (corners[2], corners[3], front), (corners[3], corners[0], ends[:1] if long > 9 else ends))):
        way = (Vector(b) - Vector(a)).normalized()

        def broken(u, a=a, way=way):
            spot = Vector(a) + way * u
            return top_z + 0.5 - 2.9 * max(0, near(spot.x, spot.y) - 0.15) + 0.25 * rough(u, number, seed + 2, 0.5)
        ruined = hit and max(near(*(Vector(a) + way * u)) for u in steps(0, (Vector(b) - Vector(a)).length, 0.5)) > 0.2
        model.add("hull", wall(a, b, top_z, 0.32, holes, broken if ruined else None, base - 0.02, 0.32 * (number % 2)), "paint", 1.1, 0, far="less" if ruined else True)
        for middle, wide, sill, tall in holes:
            place = on_wall(a, b, middle, sill)
            spot = place.translation
            if near(spot.x, spot.y) > 0.45:
                continue
            if tall < 1.6 and near(spot.x, spot.y) <= 0.05:
                glazing(model, place, wide, tall, ((-0.025, 0.025, 0, tall * 0.70), (-wide / 2, wide / 2, tall * 0.70 - 0.0225, tall * 0.70 + 0.0225)), len(model.copies) + seed)
            if tall > 1.6:
                door(model, place, wide, tall, 0 if not hit else 55)
            elif near(spot.x, spot.y) > 0.05:
                window(model, place, wide, tall, broken=True, askew=24)
            elif first is None:
                first = (window(model, place, wide, tall), place)
            else:
                again(model, first[0], first[1], place)
    # gables of boards, the roof on top
    over, side_over = 0.48, 0.42
    slope = rise / (deep / 2)
    for x, face in ((x1, 1), (x0, -1)):
        if near(x, 0) < 0.5:
            points = [(x - face * 0.10, y0 - 0.02, top_z), (x - face * 0.10, y1 + 0.02, top_z), (x - face * 0.10, 0, top_z + rise)]
            model.facts["boards"].append(model.add("hull", loft([points, [(x + face * 0.04, *rest) for _, *rest in points]]), "wood", 1.1, 0))
            with model.at(Matrix(((0, face, 0, x + face * 0.04), (-face, 0, 0, 0), (0, 0, 1, top_z + rise * 0.30), (0, 0, 0, 1)))):
                model.add("hull", box(0.62, 0.03, 0.72, (0, 0.012, 0.36)), "rope", 0.8, 0.008, far=False)
                model.add("hull", box(0.46, 0.02, 0.56, (0, 0.022, 0.36)), "glass", 0.8, 0, far=False)
                model.add("hull", box(0.035, 0.02, 0.56, (0, 0.034, 0.36)), "rope", 0.4, 0, far=False)
    for face in (1, -1):
        low_y, low_z = face * (deep / 2 + over), top_z - over * slope + 0.10
        slab = [(x0 - side_over, low_y, low_z), (x1 + side_over, low_y, low_z), (x1 + side_over, 0, top_z + rise + 0.10), (x0 - side_over, 0, top_z + rise + 0.10)]
        spot = lambda u, v, slab=slab: parts.patch(slab, u, v)
        whole = not hit or max(near(spot(u, v).x, spot(u, v).y) for u in steps(0, 1, 0.05) for v in steps(0, 1, 0.1)) < 0.3
        open_ = None if whole else (lambda u, v, spot=spot: 0.32 - near(spot(u, v).x, spot(u, v).y))
        roof(model, slab, keep=open_)
        lift = Vector((0, face * slope, 1)).normalized() * 0.075
        snow(model, [Vector(point) + lift for point in slab], seed=seed * 3 + face, cover=cover + (0.06 if face < 0 else -0.05), hang=0.07,
             keep=None if whole else (lambda u, v, spot=spot: near(spot(u, v).x, spot(u, v).y) < 0.22))
        for x in (x0 - side_over + 0.02, x1 + side_over - 0.02):                        # boards along the gable
            if near(x, face * deep / 4) < 0.3:
                a, b = Vector((x, low_y, low_z - 0.02)), Vector((x, 0, top_z + rise + 0.08))
                model.add("hull", loft([[a + Vector((-0.02, 0, -0.16)), a + Vector((0.02, 0, -0.16)), a + Vector((0.02, 0, 0.04)), a + Vector((-0.02, 0, 0.04))],
                                        [b + Vector((-0.02, 0, -0.16)), b + Vector((0.02, 0, -0.16)), b + Vector((0.02, 0, 0.04)), b + Vector((-0.02, 0, 0.04))]]), "rope", 0.8, 0)
        if whole:
            y = low_y + face * 0.05
            model.add("hull", tube([(x0 - side_over, y, low_z - 0.02), (x1 + side_over, y, low_z - 0.06)], 0.055, 7), "gunmetal", 0.7, 0)
            x = x1 - 0.10
            model.add("hull", tube([(x, y, low_z - 0.06), (x, y - face * 0.10, low_z - 0.30), (x, face * (deep / 2 + 0.10), low_z - 0.62), (x, face * (deep / 2 + 0.10), 0.30), (x, face * (deep / 2 + 0.24), 0.14)], 0.045, 7), "gunmetal", 0.7, 0)
        for x in vents if face == 1 or len(vents) > 1 else ():                          # a little gabled hatch in the roof
            if near(x, face * deep * 0.2) > 0.1:
                continue
            y = face * deep * 0.24
            z = top_z + rise - abs(y) * slope + 0.10
            with model.at(move(x, y, z) @ turn("Z", 0 if face > 0 else 180)):
                model.add("hull", loft([[(-0.42, 0.55, -0.45), (0.42, 0.55, -0.45), (0.42, 0.55, 0.28), (0, 0.55, 0.62), (-0.42, 0.55, 0.28)], [(-0.42, -0.75, -0.45), (0.42, -0.75, -0.45), (0.42, -0.75, 0.28), (0, -0.75, 0.62), (-0.42, -0.75, 0.28)]]), "wood", 0.8, 0)
                model.add("hull", box(0.50, 0.03, 0.46, (0, 0.555, 0.06)), "dark", 0.5, 0, far=False)
                for k in range(5):
                    model.add("hull", placed(box(0.50, 0.02, 0.07), move(0, 0.575, -0.12 + 0.09 * k) @ turn("X", 32)), "rope", 0.4, 0, far=False)
                for turned in (1, -1):
                    plate = [(turned * 0.58, 0.70, 0.17), (turned * 0.58, -0.78, 0.17), (0, -0.78, 0.68), (0, 0.70, 0.68)]
                    model.add("hull", cells((0, 1), (0, 1), lambda u, v: True, lambda u, v, layer: parts.patch(plate, u, v) + Vector((0, 0, 0.035 * (1 - layer)))), "gunmetal", 0.8, 0)
                    snow(model, [Vector(point) + Vector((0, 0, 0.036)) for point in plate], thick=0.10, cover=0.80, seed=seed + 11 + turned, size=0.8, cell=0.19)
    ends_ = [x for x in steps(x0 - side_over, x1 + side_over, 0.3) if near(x, 0) < 0.3]
    runs, start = [], None
    for a, b in zip(ends_, ends_[1:] + [1e9]):
        start = a if start is None else start
        if b - a > 0.5:
            runs.append((start, a))
            start = None
    for a, b in runs:
        if b - a > 0.6:
            model.add("hull", loft([[(x, -0.20, top_z + rise - 0.02), (x, 0, top_z + rise + 0.215), (x, 0.20, top_z + rise - 0.02), (x, 0, top_z + rise + 0.17)] for x in (a, b)]), "gunmetal", 0.8, 0)
    if smoke and near(*smoke) < 0.4:
        chimney(model, smoke[0], smoke[1], top_z + rise * 0.35, top_z + rise + 0.75)
    if hit:                                                                              # inside: floor, a wall, rafters, burnt
        model.add("hull", box(long - 0.7, deep - 0.7, 0.06, (0, 0, base + 0.02)), "wood", 0.6, 0)
        for x in steps(x0 + 0.5, x1 - 0.5, 1.05):
            for face in (1, -1):
                far_ = 1.0
                for k in range(12):
                    if near(x, face * deep / 2 * (1 - k / 12)) > 0.62 + 0.25 * luck.random():
                        far_ = k / 12
                        break
                if far_ > 0.12:
                    a = Vector((x, face * deep / 2, top_z + 0.02))
                    b = a.lerp(Vector((x, 0, top_z + rise - 0.03)), far_)
                    model.add("hull", loft([[p + Vector(o) for o in ((-0.05, 0, -0.14), (0.05, 0, -0.14), (0.05, 0, 0.02), (-0.05, 0, 0.02))] for p in (a, b)]), "wood", 0.5, 0, far=False)
        model.add("hull", wall((hit[0] + 1.6, y0 + 0.3), (hit[0] + 1.6, y1 - 0.3), top_z, 0.14, [(deep * 0.45, 0.9, base, 2.0)], lambda u: top_z - 1.2 + 1.1 * rough(u, 3, seed, 1.0), base), "paint", 0.7, 0, far="less")
        spot = (hit[0], hit[1] * deep * 0.32)
        debris(model, [(spot[0], hit[1] * (deep / 2 + 0.9), 1.9), (spot[0], hit[1] * (deep / 2 + 0.5), 1.2)], seed, 9, 90, 4)
        with model.at(move(0, 0, base)):
            debris(model, [(spot[0], hit[1] * deep * 0.22, 1.5)], seed + 1, 7, 45, 2)
        model.soot((spot[0], spot[1], top_z + 0.6), hit[2] * 1.05, 0.95)
        model.soot((spot[0], hit[1] * deep / 2, base + 2.2), hit[2] * 0.55, 0.6)
    # steps and a small roof before the door
    if porch is not None and not (hit and near(porch, y1) > 0.1):
        for k in range(3):
            model.add("hull", box(1.7, 0.36 * (k + 1), 0.14, (porch, y1 + 0.07 + 0.18 * (k + 1), 0.07 + 0.14 * (2 - k))), "track", 0.8, 0.012)
        for side in (1, -1):
            model.add("hull", box(0.11, 0.11, 2.35, (porch + side * 0.92, y1 + 1.10, 1.17)), "wood", 0.8, 0.010)
            model.add("hull", placed(box(0.07, 0.07, 1.0), move(porch + side * 0.92, y1 + 0.72, 2.05) @ turn("X", 48)), "wood", 0.5, 0, far=False)
        plate = [(porch + 1.22, y1 + 1.42, 2.36), (porch - 1.22, y1 + 1.42, 2.36), (porch - 1.22, y1 - 0.02, 2.98), (porch + 1.22, y1 - 0.02, 2.98)]
        roof(model, plate, 0.05)
        snow(model, [Vector(point) + Vector((0, 0.02, 0.055)) for point in plate], thick=0.17, cover=0.86, seed=seed + 5, size=1.1, hang=0.05)
        model.add("hull", box(2.40, 0.04, 0.15, (porch, y1 + 1.41, 2.31)), "rope", 0.7, 0.006)
    gaps = [(2, long / 2 - porch, 1.1)] if porch is not None else []
    if hit:
        gaps.append((2, x1 - hit[0], 2.6) if hit[1] > 0 else (0, hit[0] - x0, 2.6))
    drift(model, [Vector(point) * (1 + 0.08 / Vector(point).length) for point in (*corners, corners[0])], seed, gaps=gaps)
    model.facts.update(bake=BAKE, far_share={"hull": 0.72, "turret": 0.28}, names={"hull": "house", "turret": "snow"})
    return model


def shed():
    """Planks, a door that hangs, a lean-to roof."""
    model = parts.Model("shed")
    model.exact = True
    model.facts["boards"] = []
    a, b, low, high = 1.9, 1.45, 2.05, 2.65
    corners = [(-a, -b), (a, -b), (a, b), (-a, b)]
    for number, (p, q) in enumerate(zip(corners, corners[1:] + corners[:1])):
        long = (Vector(q) - Vector(p)).length
        top = {0: low, 2: high}.get(number)
        slope = (lambda u, long=long, up=number == 1: (low + (high - low) * (u / long if up else 1 - u / long)))
        holes = [(long * 0.62, 0.95, 0.02, 1.90)] if number == 2 else [(long * 0.5, 0.6, 1.05, 0.55)] if number == 3 else []
        if top:
            model.facts["boards"].append(model.add("hull", wall(p, q, top, 0.05, holes), "wood", 1.0, 0))
        else:
            shape = wall(p, q, low, 0.05, holes, trim=0.05)
            for vert in shape.verts:
                if vert.co.z > low - 0.01:
                    vert.co.z = slope((Vector((vert.co.x, vert.co.y)) - Vector(p)).length)
            model.facts["boards"].append(model.add("hull", shape, "wood", 1.0, 0))
        for middle, wide, sill, tall in holes:
            place = on_wall(p, q, middle, sill)
            if tall > 1:
                with model.at(place @ move(-wide / 2, 0.03, 0) @ turn("Z", 24)):
                    model.facts["boards"].append(model.add("hull", box(wide, 0.04, tall, (wide / 2, 0, tall / 2)), "wood", 1.0, 0.006))
                    for z in (0.3, tall - 0.3):
                        model.add("hull", box(wide - 0.06, 0.03, 0.11, (wide / 2, 0.03, z)), "wood", 0.7, 0.005, far=False)
            with model.at(place):
                model.add("hull", box(wide + 0.02, 0.01, tall + 0.02, (0, -0.35, tall / 2)), "dark", 0.3, 0)
    for x in (-a, a):
        for y, z in ((-b, low), (b, high)):
            model.add("hull", box(0.10, 0.10, z, (x * 0.985, y * 0.98, z / 2)), "wood", 0.6, 0.008)
    plate = [(-a - 0.30, -b - 0.35, low - 0.02), (a + 0.30, -b - 0.35, low - 0.02), (a + 0.30, b + 0.35, high + 0.14), (-a - 0.30, b + 0.35, high + 0.14)]
    roof(model, plate, 0.05, kind="rubber", seams=0.9)
    snow(model, [Vector(point) + Vector((0, 0, 0.055)) for point in plate], thick=0.16, cover=0.72, seed=4, size=1.3, hang=0.05)
    drift(model, [*corners, corners[0]], 20, 0.26, 0.7, gaps=[(2, 1.45, 0.7)])
    luck = random.Random(3)                                                    # firewood along one side
    top = move(-a - 0.30, -0.9 + 0.155 * 4, 0.09 + 0.132 * 4)                  # the one that is drawn lies on top, in the light
    log = model.add("hull", placed(lathe([(-0.20, 0.0), (-0.20, 0.075), (0.20, 0.075), (0.20, 0.0)], 7), top @ turn("Z", 90)), "wood", 1.6, 0)
    for row in range(5):
        for k in range(12 - row % 2):
            if (row, k) != (4, 4):
                model.copy(log, move(luck.uniform(-0.04, 0.04), 0.155 * (k - 4) + 0.077 * (row % 2), 0.132 * (row - 4)), far=row > 2)
    model.facts["loose"] = [log]
    model.facts.update(bake={**BAKE, "open": 2.5}, far_share={"hull": 0.75, "turret": 0.25}, names={"hull": "house", "turret": "snow"})
    return model


def fence(pickets=False, broken=False):
    """One panel along x: planks side by side (3 m, 1.9 high) or pickets (3 m, 1.05 high)."""
    model = parts.Model("fence")
    model.exact = "thin"
    model.facts["boards"] = []
    luck = random.Random(5 + pickets + 2 * broken)
    long, high = 3.0, 1.05 if pickets else 1.90
    for x in (-long / 2 + 0.055, long / 2 - 0.055) if not broken else (-long / 2 + 0.055,):
        model.add("hull", box(0.10, 0.10, high + 0.05, (x, -0.06, (high + 0.05) / 2)), "wood", 0.8, 0.008)
    lean = turn("X", -14) if broken else Matrix.Identity(4)
    with model.at(lean):
        for z in (high * 0.22, high * 0.80):
            model.add("hull", box(long if not broken else long * 0.72, 0.045, 0.09, (0 if not broken else -long * 0.14, -0.035, z)), "wood", 0.7, 0.006)
        pitch, wide = (0.135, 0.075) if pickets else (0.150, 0.140)
        for k in range(int(long / pitch)):
            x = -long / 2 + pitch * (k + 0.5)
            if broken and (luck.random() < 0.30 or x > 0.75):
                continue
            tall = high * luck.uniform(0.965, 1.02) * (luck.uniform(0.45, 0.9) if broken and luck.random() < 0.25 else 1)
            tip = 0.07 if pickets else 0.0
            shape = loft([[(x - wide / 2, y, 0.05), (x + wide / 2, y, 0.05), (x + wide / 2, y, tall - tip), (x, y, tall + (0.002 if not pickets else 0)), (x - wide / 2, y, tall - tip)] for y in (-0.012, 0.010)])
            model.add("hull", placed(shape, move(x, 0, 0) @ turn("Y", luck.uniform(-1.4, 1.4)) @ move(-x, 0, 0)), "wood", 1.0, 0, far=True)
            if not pickets and not broken and luck.random() < 0.85:
                model.add("turret", loft([[(x - wide / 2, y, tall) for y in (-0.03, 0.03)] + [(x + wide / 2, y, tall) for y in (0.03, -0.03)], [(x - wide / 2 + 0.01, y, tall + 0.045) for y in (-0.012, 0.012)] + [(x + wide / 2 - 0.01, y, tall + 0.05) for y in (0.012, -0.012)]]), "canvas", 0.3, 0, far=False)
    if broken:
        for k in range(6):
            model.add("hull", placed(box(wide, 0.022, high * luck.uniform(0.6, 1)), move(luck.uniform(0.2, 1.5), luck.uniform(0.1, 1.1), 0.04 + 0.02 * k) @ turn("Z", luck.uniform(0, 180)) @ turn("X", 90)), "wood", 0.9, 0)
    for face in (1, -1):
        p, q = ((long / 2, 0.01), (-long / 2, 0.01)) if face > 0 else ((-long / 2, -0.03), (long / 2, -0.03))
        drift(model, [p, q], 31 + face, 0.24, 0.55, ends="same")
    model.facts.update(bake={**BAKE, "open": 1.2, "cavity": 0.12, "round": 0.012}, far_share={"hull": 0.8, "turret": 0.2}, names={"hull": "fence", "turret": "snow"})
    return model


def pole(broken=False):
    """A wooden power pole on a concrete foot, with cross arm, insulators, a lamp."""
    model = parts.Model("pole")
    model.exact = "round"                                           # a line of poles is many: round wood may lose corners
    model.facts["boards"] = []
    high = 8.2
    cut = 3.1 if broken else high

    def upper():
        for z in (high - 0.45,):
            model.add("hull", box(1.9, 0.11, 0.13, (0, 0.13, z)), "wood", 0.9, 0.008)
            for side in (1, -1):
                model.add("hull", tube([(side * 0.72, 0.16, z - 0.05), (0, 0.13, z - 0.75)], 0.018, 5), "dark", 0.5, 0, far=False)
        first = None
        for x in (-0.82, -0.40, 0.40, 0.82):
            if first is None:
                first = [model.add("hull", placed(lathe([(0.0, 0.012), (0.10, 0.012), (0.10, 0.040), (0.14, 0.050), (0.15, 0.032), (0.18, 0.044), (0.22, 0.036), (0.24, 0.0)], 9), move(x, 0.13, high - 0.39) @ turn("X", 90)), "lamp", 0.7, 0)]
                start = x
            else:
                again(model, first, move(start, 0, 0), move(x, 0, 0))
        model.add("hull", tube([(0, 0.10, high - 1.6), (0, 0.75, high - 1.35), (0, 1.10, high - 1.36)], 0.025, 6), "dark", 0.6, 0)
        model.add("hull", placed(lathe([(0.0, 0.0), (0.0, 0.06), (0.10, 0.20), (0.13, 0.20), (0.14, 0.0)], 12), move(0, 1.12, high - 1.33) @ turn("X", -90)), "gunmetal", 0.8, 0)
    trunk = lambda z0, z1: placed(lathe([(z0, 0.0), (z0, 0.135 - 0.0055 * z0)] + [(z0 + (z1 - z0) * k / 4, 0.135 - 0.0055 * (z0 + (z1 - z0) * k / 4)) for k in range(1, 5)] + [(z1 + 0.02, 0.0)], 11), turn("X", 90))
    model.add("hull", trunk(0.0, cut), "wood", 1.0, 0)
    model.add("hull", box(0.24, 0.20, 1.9, (0, -0.22, 0.75)), "track", 0.8, 0.02)
    for z in (0.45, 1.35):
        model.add("hull", placed(lathe([(z, 0.21), (z + 0.06, 0.21)], 10), move(0, -0.08, 0) @ turn("X", 90)), "dark", 0.4, 0, far=False)
    if broken:
        place = move(0.10, 0.05, cut - 0.06) @ turn("Z", 25) @ turn("X", -125) @ move(0, 0, -cut)
        with model.at(place):
            model.add("hull", trunk(cut, high), "wood", 1.0, 0)
            upper()
        for k in range(6):
            a = k * 1.05
            model.add("hull", loft([[(0.085 * math.cos(a + o), 0.085 * math.sin(a + o), cut - 0.05) for o in (0, 0.5, 1.0)], [(0.07 * math.cos(a + o * 0.4), 0.07 * math.sin(a + o * 0.4), cut + 0.12 + 0.10 * (k % 3)) for o in (0, 0.5, 1.0)]]), "wood", 0.5, 0, far=False)
        model.pivots = {}
    else:
        upper()
        for x in (-0.55, 0.05, 0.60):
            model.add("turret", loft([[(x - 0.25, 0.08, high - 0.386), (x + 0.24, 0.08, high - 0.386), (x + 0.24, 0.18, high - 0.386), (x - 0.25, 0.18, high - 0.386)], [(x - 0.20, 0.10, high - 0.33), (x + 0.18, 0.10, high - 0.34), (x + 0.18, 0.16, high - 0.34), (x - 0.20, 0.16, high - 0.33)]]), "canvas", 0.3, 0, far=False)
    def foot(x, y):                                                 # a little snow against its foot, more behind it than in front
        away, behind = math.hypot(x, y + 0.10), 0.5 + 0.5 * math.cos(math.atan2(y + 0.10, x) - 0.6)
        return (0.13 + 0.13 * behind) * math.exp(-(away / (0.22 + 0.30 * behind)) ** 1.4) + 0.05 * rough(x, y, 8, 0.35) + 0.03 * rough(x, y, 9, 0.17) - 0.040
    mound = clipped(steps(-0.75, 1.0, 0.125), steps(-0.85, 0.75, 0.125), foot, lambda x, y, layer: (x, y, foot(x, y) - 0.016), "border", 0.9)
    model.add("turret", mound, "canvas", 0.5, 0)
    model.facts.update(bake={**BAKE, "open": 1.6, "cavity": 0.10, "round": 0.010}, far_share={"hull": 0.85, "turret": 0.15}, names={"hull": "pole", "turret": "snow"})
    return model


# -- the apartment block ---------------------------------------------------------------------------------

PANELS = {0: (1.75, 1.45, 0.85), 1: (1.15, 1.45, 0.85), 2: (2.05, 2.15, 0.12), 3: (1.75, 1.45, 0.85)}     # width, height, sill of the opening


def block(ruin=False, bays=12, floors=5):
    """Five floors of concrete panels; ruin: one end has come down."""
    model = parts.Model("block")
    model.exact = True
    model.facts["boards"] = []
    luck = random.Random(12)
    bay, tall, deep, base = 3.2, 2.80, 11.6, 0.9
    long = bay * bays
    x0, y1 = -long / 2, deep / 2

    def stands(b, f):
        """Does this piece of the house still stand? A slope from the middle to the right end, broken in steps."""
        if not ruin:
            return True
        return f < floors - max(0, (b - bays * 0.46) * 1.08 + 1.3 * rough(b, f * 0.4, 6, 1.6))

    def panel(place, sort):
        """One panel with a window (0 wide, 1 narrow, 2 balcony, 3 burnt out)."""
        start = len(model.parts)
        w, h, sill = PANELS[sort]
        with model.at(place):
            shape = wall((bay / 2, 0), (-bay / 2, 0), tall, 0.24, [(bay / 2, w, sill, h)])
            model.add("hull", shape, "paint", 1.0, 0)
            for x in (-bay / 2 + 0.012, bay / 2 - 0.012):
                model.groove((x, 0.0, 0.02), (x, 0.0, tall - 0.02), wide=0.022, deep=0.02)
            model.groove((-bay / 2, 0.0, 0.012), (bay / 2, 0.0, 0.012), wide=0.022, deep=0.02)
            if sort == 3:
                model.soot((0, 0.05, sill + h + 0.15), 1.05, 1.0, (0.9, 1, 0.75))
                model.add("hull", pane(w, h, (0, -0.22, sill + h / 2)), "dark", 0.4, 0)
                for x in (-w / 2 + 0.04, w * 0.12):
                    model.add("hull", placed(box(0.06, 0.05, h * 0.9), move(x, -0.10, sill + h / 2) @ turn("Y", 4 if x > 0 else 0)), "wood", 0.5, 0, far=False)
            else:
                for x in (-w / 2 + 0.035, w / 2 - 0.035, -w * 0.12):
                    model.add("hull", box(0.07, 0.06, h, (x, -0.10, sill + h / 2)), "rope", 0.7, 0, far=False)
                for z in (sill + 0.035, sill + h - 0.035):
                    model.add("hull", box(w - 0.14, 0.055, 0.07, (0, -0.10, z)), "rope", 0.7, 0, far=False)
                model.add("hull", box(w + 0.16, 0.18, 0.035, (0, 0.05, sill - 0.02)), "gunmetal", 0.5, 0, far=False)
            if sort == 2:
                model.add("hull", box(2.75, 1.05, 0.13, (0, 0.52, 0.03)), "track", 0.8, 0.012)
                model.add("hull", box(2.75, 0.05, 0.92, (0, 1.02, 0.58)), "rubber", 0.9, 0.006)
                for x in (-1.35, 1.35):
                    model.add("hull", box(0.05, 0.98, 0.92, (x, 0.52, 0.58)), "rubber", 0.8, 0.006, far=False)
                model.add("turret", loft([[(-1.36, 1.055, 1.04), (1.36, 1.055, 1.04), (1.36, 0.985, 1.04), (-1.36, 0.985, 1.04)], [(-1.33, 1.04, 1.11), (1.30, 1.04, 1.10), (1.30, 1.0, 1.10), (-1.33, 1.0, 1.11)]]), "canvas", 0.3, 0, far=False)
            else:
                model.add("turret", loft([[(-w / 2 - 0.07, 0.13, sill), (w / 2 + 0.07, 0.13, sill), (w / 2 + 0.07, -0.05, sill), (-w / 2 - 0.07, -0.05, sill)], [(-w / 2 - 0.03, 0.10, sill + 0.05), (w / 2 + 0.02, 0.10, sill + 0.04), (w / 2 + 0.04, -0.05, sill + 0.08), (-w / 2 - 0.05, -0.05, sill + 0.07)]]), "canvas", 0.3, 0, far=False)
        return range(start, len(model.parts))
    made = {}
    model.add("hull", box(long, deep, base + 0.3, (0, 0, (base - 0.3) / 2)), "track", 0.7, 0.02)
    for f in sorted(range(floors), key=lambda f: abs(f - 2)):                   # the panels that are drawn hang in the middle, free of shadows
        for b in range(bays):
            if not stands(b, f):
                continue
            for face in (-1, 1):
                place = move(x0 + bay * (b + 0.5), face * deep / 2, base + tall * f) @ turn("Z", 0 if face > 0 else 180)
                sort = 2 if (b % 4 in (1, 2)) and f > 0 and face > 0 else 1 if b % 3 == 1 else 0
                if (ruin and (not stands(b + 1, f) or not stands(b, f + 1) or luck.random() < 0.34)) or luck.random() < 0.02:
                    sort = 3
                if sort != 3:
                    w, h, sill = PANELS[sort]
                    glazing(model, place @ move(0, 0, sill), w, h, ((-w * 0.12 - 0.035, -w * 0.12 + 0.035, 0, h),), b * 5 + f * 3 + (4 if face > 0 else 0) + b * f % 3)
                if sort in made:
                    again(model, made[sort][0], made[sort][1], place)
                else:
                    made[sort] = (panel(place, sort), place)
    # ends: closed panels; where it broke, floors and inner walls show
    plain, room = None, (deep - 0.48) / 3
    for f in range(floors):
        for y in (-room, 0, room):
            for x, turned in ((x0, 90), (-x0, -90)):
                if (x > 0 and not stands(bays - 1, f)):
                    continue
                place = move(x, y, base + tall * f) @ turn("Z", turned)
                if plain is None:
                    with model.at(place):
                        number = model.add("hull", box(room, 0.24, tall, (0, -0.12, tall / 2)), "paint", 1.2, 0)
                        model.groove((-room / 2 + 0.012, 0, 0), (-room / 2 + 0.012, 0, tall), wide=0.022, deep=0.02)
                        model.groove((-room / 2, 0, 0.012), (room / 2, 0, 0.012), wide=0.022, deep=0.02)
                    plain = (number, place)
                else:
                    model.copy(plain[0], place @ plain[1].inverted())
    if ruin:
        slab = inner = None
        for f in range(floors + 1):
            for b in range(bays):
                below = f == 0 or stands(b, f - 1)
                if not below or (stands(b, f) and stands(b + 1, f) and stands(b, f + 1) and f < floors):
                    continue
                ragged = lambda u, v, b=b, f=f: 1 if b + 1 < bays and stands(b + 1, max(f - 1, 0)) else 0.72 + 0.30 * rough(u * 6, b * 3 + f, 9, 1.0) - v
                z = base + tall * f
                spot = [(x0 + bay * b, -deep / 2 + 0.2, z), (x0 + bay * b, deep / 2 - 0.2, z), (x0 + bay * (b + 1), deep / 2 - 0.2, z), (x0 + bay * (b + 1), -deep / 2 + 0.2, z)]
                model.add("hull", flat(clipped(steps(0, 1, 0.045), steps(0, 1, 0.12), ragged, lambda u, v, layer, spot=spot: parts.patch(spot, u, v) + Vector((0, 0, -0.18 * layer)))), "track", 0.6, 0, far="less")
                for k in range(6):                                             # iron that sticks out
                    y = luck.uniform(-deep / 2 + 0.5, deep / 2 - 0.5)
                    x = x0 + bay * (b + 0.85)
                    if not (b + 1 < bays and stands(b + 1, max(f - 1, 0))):
                        model.add("hull", tube([(x - 0.4, y, z - 0.09), (x + 0.25, y + luck.uniform(-0.1, 0.1), z - 0.10), (x + luck.uniform(0.4, 0.9), y + luck.uniform(-0.3, 0.3), z - luck.uniform(0.1, 0.6))], 0.014, 4), "dark", 0.3, 0, far=False)
        for f in range(floors):
            for b in range(1, bays + 1):
                if stands(b - 1, f) and not (b < bays and stands(b, f)):
                    x = x0 + bay * b - 0.12
                    top = base + tall * (f + 1) - 0.18
                    for y in (-deep * 0.29, deep * 0.29):
                        shape = wall((x, y - deep * 0.21), (x, y + deep * 0.21), top, 0.14, [(1.6, 0.9, base + tall * f, 2.05)], lambda u, f=f, y=y: top + 0.4 - 1.5 * max(0, rough(u, f + y, 15, 1.4)), base + tall * f)
                        model.add("hull", shape, "bare" if luck.random() < 0.4 else "paint", 0.7, 0, far="less")
        def mound(x, y):
            return 2.7 * math.exp(-((x - long * 0.41) / 5.2) ** 2 - (y / 5.4) ** 2) * (1 + 0.6 * rough(x, y, 21, 2.2)) - 0.14
        heap = clipped(steps(long * 0.05, long * 0.74, 0.85), steps(-10, 10, 0.85), mound, lambda x, y, layer: (x, y, mound(x, y) - 0.02 - 0.2 * layer), "border")
        model.facts["rubble"] = [model.add("hull", heap, "track", 0.9, 0, far="less")]
        end = [(x0 + bay * (b + 0.5), y, 3.0, lambda x, y: max(0, mound(x, y))) for b in range(bays) if not stands(b, 0) for y in (-4.4, 0.2, 4.6)] or [(long * 0.41, 0, 4.0, mound)]
        on_top = [(x0 + bay * (b + 0.5), y, 1.3, base + tall * f) for f in range(1, floors) for b in range(bays) if stands(b, f - 1) and not stands(b, f) for y in (-3.6, 0, 3.6)]
        debris(model, end * 2 + on_top, 77, 26, 330, 7)
        luck2 = random.Random(8)
        for k in range(16):                                                    # whole panels that slid down
            x, y, *_ = luck2.choice(end)
            x, y = x + luck2.uniform(-1.4, 1.4), y + luck2.uniform(-1.6, 1.6)
            place = move(x, y, max(0, mound(x, y)) + luck2.uniform(0.1, 0.6)) @ turn("Z", luck2.uniform(0, 180)) @ turn("X", luck2.uniform(18, 74))
            wide, up = luck2.uniform(1.0, 2.6), luck2.uniform(0.9, 2.3)
            ragged = lambda u, v, k=k: 0.47 + 0.22 * rough(u * 5, v * 5, k, 1.0) - math.hypot(u - 0.5, v - 0.5)
            model.add("hull", placed(flat(clipped(steps(0, 1, 0.11), steps(0, 1, 0.11), ragged, lambda u, v, layer, w=wide, h=up: Vector(((u - 0.5) * w, -0.2 * layer, (v - 0.5) * h)))), place), "paint" if k % 2 else "track", 0.6, 0, far="less")
    # the flat roof and all that stands on it
    top = base + tall * floors
    gone = next((b for b in range(bays) if not stands(b, floors - 1)), bays)
    right = x0 + bay * gone
    if not ruin:
        model.add("hull", box(long, deep, 0.2, (0, 0, top + 0.1)), "rubber", 0.72, 0)                    # its edge is one strip of 38 m: with more it spans the whole picture and the walls get less
    else:
        model.add("hull", flat(clipped(steps(0, 1, 0.03), steps(0, 1, 0.05), lambda u, v: 0.93 + 0.09 * rough(v * 9, 2, 5, 1.0) - u, lambda u, v, layer: Vector((x0 + u * (right - x0), (v - 0.5) * deep, top + 0.2 * (1 - layer))))), "rubber", 1.1, 0, far="less")
    import flatroof                                                 # it uses the tools of this file
    flatroof.furnish(model, x0, right, deep, top, bay, ruin)
    # doors: one for every four bays, with a slab over it
    entrance = None
    for b in range(0, bays, 4):
        if not stands(b, 0) or not stands(b, 1):
            continue
        place = move(x0 + bay * (b + 0.5), deep / 2, 0)
        if entrance is None:
            start = len(model.parts)
            with model.at(place):
                model.add("hull", box(2.3, 0.10, 2.35, (0, 0.04, 1.17)), "track", 0.8, 0.01)
                model.add("hull", box(1.5, 0.06, 2.10, (0, 0.10, 1.05)), "wood", 1.0, 0.008)
                model.add("hull", box(3.0, 1.7, 0.16, (0, 0.85, 2.62)), "track", 0.8, 0.015)
                for x in (-1.35, 1.35):
                    model.add("hull", box(0.22, 1.5, 2.55, (x, 0.80, 1.27)), "bare", 0.8, 0.01)
                model.add("hull", box(2.6, 1.6, 0.16, (0, 0.8, 0.06)), "track", 0.6, 0.012)
                snow(model, [(-1.5, 1.7, 2.705), (1.5, 1.7, 2.705), (1.5, 0.05, 2.705), (-1.5, 0.05, 2.705)], thick=0.18, cover=0.85, seed=3, size=1.0, cell=0.3)
            entrance = (range(start, len(model.parts)), place)
        else:
            again(model, entrance[0], entrance[1], place)
    if ruin:
        drift(model, [(right, y1), (x0, y1), (x0, -y1), (right, -y1)], 40, 0.40, 1.3)
    else:
        drift(model, [(x0, -y1), (-x0, -y1), (-x0, y1), (x0, y1), (x0, -y1)], 40, 0.40, 1.3)
    model.facts.update(bake={**BAKE, "open": 6.0}, far_share={"hull": 0.88, "turret": 0.12}, names={"hull": "house", "turret": "snow"})
    return model


DESIGNS = {
    "house-long": lambda: house(),
    "house-small": lambda: house(7.6, 6.4, 2.75, 3.0, seed=5, porch=0.2, cover=0.52, vents=(), smoke=(1.7, -0.7)),
    "house-shelled": lambda: house(seed=2, hit=(2.7, 1, 2.9), porch=-3.0, vents=(-1.2,), smoke=(-3.2, 0.7)),
    "shed": shed, "fence-planks": lambda: fence(), "fence-planks-broken": lambda: fence(broken=True), "fence-pickets": lambda: fence(True),
    "pole": pole, "pole-broken": lambda: pole(True), "block": block, "block-ruin": lambda: block(True),
}
