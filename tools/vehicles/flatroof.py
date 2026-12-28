"""What stands and lies on the flat roof of an apartment block: a rim with a sheet-metal cap, stair houses with a door,
concrete vents, thin pipes, aerials with their cable; and in winter snow as the wind leaves it: heaped behind whatever
stands in its way, blown thin elsewhere, trodden from door to door.

Used by village.block(). The roof lies at `top`; x0 .. right and +-deep / 2 are its outer edges.
"""
import math

import bmesh
from mathutils import Vector

from parts import box, lathe, loft, move, placed, tube, turn
from village import again, clipped, rough, steps

WIND = Vector((0.80, -0.60))                                          # the way the wind blows: snow lies behind things on this side
RIM = 0.60                                                             # how high the rim stands above the roof


def heap(model, corners, z, high=0.15, seed=1, cell=0.32, weight=0.5, round_=0.22):
    """A cushion of snow on a level thing: (x0, y0, x1, y1), thin and uneven at its edges."""
    x0, y0, x1, y1 = corners
    us, vs = ([low, low + 0.05, *steps(low + 0.16, up - 0.16, cell), up - 0.05, up] for low, up in ((x0, x1), (y0, y1)))

    def tall(x, y):
        rim = min(x - x0, x1 - x, y - y0, y1 - y)
        return high * (0.75 + 0.6 * rough(x, y, seed, 0.9)) * (1 - math.exp(-(rim + 0.015) / round_)) + 0.02 * rough(x, y, seed + 1, 0.3)
    shape = clipped(us, vs, tall, lambda x, y, layer: (x, y, z + (-0.02 if layer else tall(x, y))), "border", 0.02)
    if len(shape.faces):
        model.add("turret", shape, "canvas", weight, 0)


def stair_house(model, seed):
    """Its middle on x = 0, y = 0, the door looks to -y."""
    wide, long, high = 3.1, 2.9, 2.35
    model.add("hull", box(wide, long, high, (0, 0, high / 2)), "paint", 1.0, 0.015)
    for x in (-wide / 2 + 0.01, wide / 2 - 0.01):
        model.groove((x, -long / 2, 0), (x, -long / 2, high), wide=0.02, deep=0.012)
    model.add("hull", box(wide + 0.44, long + 0.44, 0.17, (0, 0, high + 0.085)), "track", 0.9, 0.015)
    door = -long / 2
    model.add("hull", box(1.02, 0.03, 2.02, (-0.35, door - 0.008, 1.09)), "dark", 0.4, 0)
    for x in (-0.90, 0.20):
        model.add("hull", box(0.07, 0.10, 2.08, (x, door - 0.02, 1.10)), "wood", 0.5, 0, far=False)
    model.add("hull", box(1.17, 0.10, 0.07, (-0.35, door - 0.02, 2.14)), "wood", 0.5, 0, far=False)
    model.add("hull", placed(box(0.98, 0.04, 1.98, (0.49, 0, 0.99)), move(-0.85, door - 0.05, 0.08) @ turn("Z", -62)), "gunmetal", 0.9, 0.006)
    model.add("hull", box(1.25, 0.55, 0.10, (-0.35, door - 0.27, 0.05)), "track", 0.5, 0.01, far=False)
    model.add("hull", box(0.62, 0.03, 0.42, (1.05, door - 0.004, 1.55)), "dark", 0.4, 0)                # an opening with slats
    for k in range(4):
        model.add("hull", placed(box(0.62, 0.05, 0.02), move(1.05, door - 0.02, 1.40 + 0.10 * k) @ turn("X", 32)), "gunmetal", 0.3, 0, far=False)
    side = wide / 2 + 0.10
    for y in (0.30, 0.72):                                                    # iron rungs up to its roof
        model.add("hull", tube([(side, y, 0.25), (side, y, high + 0.30)], 0.018, 4), "dark", 0.4, 0, far=False)
    for k in range(8):
        model.add("hull", tube([(side, 0.30, 0.45 + 0.29 * k), (side, 0.72, 0.45 + 0.29 * k)], 0.012, 3), "dark", 0.3, 0, far=False)
    model.soot((-0.35, door - 0.05, 2.25), 0.55, 0.35, (1, 1, 0.8))
    heap(model, (-wide / 2 - 0.20, -long / 2 - 0.20, wide / 2 + 0.20, long / 2 + 0.20), high + 0.17, 0.20, seed, 0.45)


def shaft(model, sort, seed):
    """Where the air of the kitchens comes out: a box, a dark gap, a slab on short feet."""
    wide, long, high = (1.75, 0.80, 0.85) if sort == "track" else (1.25, 0.62, 1.05)
    model.add("hull", box(wide, long, high, (0, 0, high / 2)), sort, 0.9, 0.012)
    model.add("hull", box(wide - 0.10, long - 0.10, 0.20, (0, 0, high + 0.09)), "dark", 0.3, 0)
    for x in (-1, 0, 1):
        model.add("hull", box(0.13, long - 0.02, 0.20, (x * (wide / 2 - 0.09), 0, high + 0.09)), sort, 0.3, 0, far=False)
    model.add("hull", box(wide + 0.26, long + 0.26, 0.09, (0, 0, high + 0.235)), "track", 0.8, 0.012)
    model.soot((0, 0, high + 0.12), 0.62, 0.75, (1.4, 1, 0.8))
    heap(model, (-wide / 2 - 0.11, -long / 2 - 0.11, wide / 2 + 0.11, long / 2 + 0.11), high + 0.28, 0.13, seed, 0.3)


def pipe(model):
    model.add("hull", tube([(0, 0, 0), (0, 0, 0.78)], 0.055, 7), "gunmetal", 0.7, 0, far="keep")
    model.add("hull", placed(lathe([(0.84, 0.13), (0.85, 0.135), (0.94, 0.0)], 8), turn("X", 90)), "gunmetal", 0.5, 0, far=False)
    model.add("hull", box(0.30, 0.30, 0.06, (0, 0, 0.03)), "track", 0.3, 0, far=False)


def aerial(model, high=2.7):
    """A television aerial on a thin mast, held by three wires."""
    model.add("hull", tube([(0, 0, 0), (0, 0, high)], 0.024, 4), "dark", 0.4, 0, far="keep")
    for z, long, rods in ((high - 0.12, 1.25, 6), (high - 0.75, 0.75, 4)):
        model.add("hull", tube([(-long * 0.35, 0, z), (long * 0.65, 0, z)], 0.013, 3), "dark", 0.3, 0, far="keep")
        for k in range(rods):
            x, half = -long * 0.33 + long * 0.95 * k / (rods - 1), 0.36 - 0.035 * k
            model.add("hull", tube([(x, -half, z + 0.015), (x, half, z + 0.015)], 0.007, 3), "dark", 0.2, 0, far="keep" if k % 2 == 0 else False)
    for k in range(3):
        a = 2.1 * k + 0.5
        model.add("hull", tube([(0, 0, high * 0.62), (1.0 * math.cos(a), 1.0 * math.sin(a), 0)], 0.005, 3), "dark", 0.2, 0, far=False)
    model.add("hull", box(0.34, 0.34, 0.12, (0, 0, 0.06)), "track", 0.3, 0.01, far=False)


def rim(model, a, b, z, seed):
    """The low wall around the roof, with its cap of sheet metal and the snow that stayed on it."""
    a, b = Vector(a), Vector(b)
    long, middle = (b - a).length, (a + b) / 2
    along = abs(b.x - a.x) > abs(b.y - a.y)
    size = lambda wide: (long, wide) if along else (wide, long)
    model.add("hull", box(*size(0.24), RIM + 0.20, (*middle, z + RIM / 2 - 0.10)), "track", 0.8, 0.012)
    model.add("hull", box(*size(0.36), 0.035, (*middle, z + RIM + (0.018 if along else 0.026))), "gunmetal", 0.8, 0)

    def tall(u, v):
        return 0.10 * (0.55 + 1.1 * rough(u, seed, seed, 1.5) + 0.5 * rough(u, v, seed + 2, 0.45)) * (1 - (2 * v) ** 4 * 0.8)
    way = (b - a).normalized()
    side = Vector((-way.y, way.x))
    where = lambda u, v, layer: (*(a + way * u + side * (v * 0.32)), z + RIM + 0.035 + (-0.02 if layer else max(0.0, tall(u, v))))
    shape = clipped(steps(0.05, long - 0.05, 0.36), (-0.5, -0.32, 0.0, 0.32, 0.5), lambda u, v: tall(u, v) - 0.012, where, "border", 0.0)
    if len(shape.faces):
        model.add("turret", shape, "canvas", 0.4, 0)


def away_from(x, y, line):
    """How far a place is from a way of straight pieces."""
    least = 1e9
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        long = (bx - ax) ** 2 + (by - ay) ** 2
        part = min(1.0, max(0.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / long)) if long else 0
        least = min(least, math.hypot(x - ax - part * (bx - ax), y - ay - part * (by - ay)))
    return least


def furnish(model, x0, right, deep, top, bay, ruin):
    """Everything on the roof. In a ruin the right side is broken off: nothing stands or lies close to it."""
    z, edge = top + 0.20, right - (1.7 if ruin else 0.0)
    back, front = -deep / 2, deep / 2
    rim(model, (x0, back + 0.13), (right - (0.6 if ruin else 0), back + 0.13), z, 61)
    rim(model, (x0, front - 0.13), (right - (0.6 if ruin else 0), front - 0.13), z, 62)
    for x in (x0 + 0.13, right - 0.13) if not ruin else (x0 + 0.13,):
        rim(model, (x, back + 0.25), (x, front - 0.25), z, 63)
    solid, made = [], {}                                                     # solid: (x, y, half its size along x, along y)

    def put(name, build, x, y, degrees, half):
        if x + half[0] > edge:
            return False
        place = move(x, y, z) @ turn("Z", degrees)
        if name in made:
            again(model, *made[name], place)
        else:
            start = len(model.parts)
            with model.at(place):
                build()
            made[name] = (range(start, len(model.parts)), place)
        if half[0] > 0.2:
            solid.append((x, y, *half))
        return True
    doors, ways = [], []
    for k, turned in zip(range(int((right - x0) / bay / 4 + 0.99)), (0, 0, 0, 0)):
        x = x0 + bay * (4 * k + 0.85) + 0.5
        if put("stairs", lambda: stair_house(model, 71), x, 2.55, turned, (1.55, 1.45)):
            doors.append((x - 0.35, 0.65))
    for k in range(int((right - x0) / bay)):
        x = x0 + bay * k + 0.4
        if k % 4 == 2:
            put("shaft", lambda: shaft(model, "track", 81), x + 0.5, -0.55, 0, (0.88, 0.40))
        if k % 4 == 3:
            put("brick", lambda: shaft(model, "bare", 82), x + 1.3, 1.9, 90, (0.31, 0.63))
        if k % 4 == 1:
            put("shaft", lambda: shaft(model, "track", 81), x + 2.0, -3.15, 180, (0.88, 0.40))
        for dx, dy in {0: ((2.2, -3.4), (2.6, -3.1)), 2: ((2.1, 3.5),), 3: ((0.2, -2.6), (0.55, -2.75))}.get(k % 4, ()):
            put("pipe", lambda: pipe(model), x + dx, dy, 0, (0.1, 0.1))
    for k, (part, y, turned) in enumerate(((0.10, -4.4, 20), (0.36, 4.3, -35), (0.57, -4.2, 64), (0.90, 1.0, 150))):
        put("aerial", lambda: aerial(model), x0 + (right - x0) * part, y, turned, (0.15, 0.15))
    for one, two in zip(doors, doors[1:] + [(min(edge - 1.2, doors[-1][0] + 7.5), -1.9)] if doors else []):
        middle = (one[0] + two[0]) / 2
        ways.append([one, (one[0] + 0.3, -1.6), (middle, -1.85 + 0.6 * rough(middle, 1, 4)), (two[0] - 0.4, -1.7), two])
    if doors:
        x, y = doors[0]
        ways.append([(x + 0.3, -1.6), (x - 0.8, -3.4), (x0 + 3.9, -4.1)])
        sag = [(x + 0.55 + (x0 + (right - x0) * 0.10 - x - 0.55) * t, 1.1 + (-4.4 - 1.1) * t, z + 2.45 + (1.75 - 2.45) * t - 1.5 * t * (1 - t)) for t in (k / 7 for k in range(8))]
        model.add("hull", tube(sag, 0.011, 3), "dark", 0.3, 0, far=False)
    model.facts["trodden"] = [[[round(x, 3), round(y, 3)] for x, y in way] for way in ways]
    model.facts["roof"] = round(z, 3)

    def tall(x, y):
        """Snow above the roof in metres; below 0 the wind has swept it."""
        high = 0.050 + 0.170 * rough(x, y, 31, 4.2) + 0.085 * rough(x, y, 32, 1.3)
        for off, blown, along in ((x - x0 - 0.25, -WIND.x, y), (right - 0.25 - x, WIND.x, y), (y - back - 0.25, -WIND.y, x), (front - 0.25 - y, WIND.y, x)):
            if ruin and blown == WIND.x:
                continue
            much = 0.16 + 0.34 * max(0.0, blown)
            high += much * math.exp(-(max(0.0, off) / (0.45 + 0.5 * max(0.0, blown))) ** 1.2) * (0.95 + 0.7 * rough(along, blown * 9, 33, 2.4))
        for cx, cy, hx, hy in solid:
            dx, dy = max(0.0, abs(x - cx) - hx), max(0.0, abs(y - cy) - hy)
            off, way = math.hypot(dx, dy), Vector((x - cx, y - cy))
            if off < 3.2:
                behind = min(1.0, max(0.0, 0.5 + 0.5 * way.normalized().dot(WIND))) if way.length > 0.01 else 0.5
                big = min(1.0, 0.45 + hx * 0.4)
                high += big * (0.46 * behind ** 2 * math.exp(-off / 0.95) - 0.17 * (1 - behind) ** 1.5 * math.exp(-off / 0.40))
        for way in ways:
            q = away_from(x, y, way)
            if q < 1.0:
                press = 1 - min(1.0, max(0.0, (q - 0.20) / 0.32))
                high = high * (1 - 0.8 * press) + 0.012 * press + 0.05 * math.exp(-((q - 0.62) / 0.17) ** 2)
        return high
    wide = [x0 + 0.24, x0 + 0.42, *steps(x0 + 0.75, edge - 0.65, 0.42), edge - 0.42, edge - 0.24]
    long = [back + 0.24, back + 0.42, *steps(back + 0.75, front - 0.75, 0.42), front - 0.42, front - 0.24]
    if ruin:                                                                  # towards the broken side it runs out unevenly
        still = tall
        tall = lambda x, y: still(x, y) - 0.5 * max(0.0, (x - edge + 1.4 + 0.9 * rough(y, 3, 35, 1.6)) / 1.4)
    shape = clipped(wide, long, tall, lambda x, y, layer: (x, y, z + (-0.02 if layer else max(0.0, tall(x, y)) - 0.004)), "border", 0.004)
    bmesh.ops.triangulate(shape, faces=shape.faces)
    model.add("turret", shape, "canvas", 0.62, 0)
