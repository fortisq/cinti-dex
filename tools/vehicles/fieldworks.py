"""Field works: trenches out of pieces that fit together, sandbag walls, anti-tank obstacles, coils of wire.

x right, y to the front, z up, metres. The ground of a game is flat and nobody digs it open, so a trench is built the way
soldiers do it where the water stands high: its floor lies on the ground and the earth is thrown up on both sides. All
joints have the same section, so every piece fits every other one:

  straight, bags   4 m, from (0, -2) to (0, 2)        bend   from (0, -2) an eighth of a turn to the left
  junction         from (0, -2) to (0, 2) and out to the right at (2, 0)         end   closed, from (0, -2)
  dugout           4 m, the way leads through under a roof of logs with earth on it

"turret" is the snow on it, left out of the paints without snow. How the soil looks is in soil.py.
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector

import parts
from fieldstone import stone
from parts import box, lathe, loft, move, placed, tube, turn
from village import again, clipped, rough, steps

BAKE = {"open": 1.8, "cavity": 0.12, "round": 0.014, "floor": True}
HALF = 0.66                                                            # half the width of the floor
SECTION = ((0.0, 0.0), (0.045, 0.27), (0.10, 0.60), (0.17, 0.88), (0.25, 1.01), (0.36, 1.08), (0.50, 1.11), (0.64, 1.08), (0.80, 1.00), (0.97, 0.88), (1.15, 0.74), (1.34, 0.59),
           (1.54, 0.44), (1.74, 0.30), (1.95, 0.175), (2.17, 0.075), (2.38, 0.01), (2.56, -0.07))     # distance from the foot of the wall, height
SEAM = tuple(0.035 * math.sin(3.1 * k + 0.7) * (0.3 if k < 4 else 1) for k in range(len(SECTION)))     # at every joint the same unevenness


def height(off):
    if off <= 0:
        return 0.0
    for (a, low), (b, high) in zip(SECTION, SECTION[1:]):
        if off <= b:
            return low + (high - low) * (off - a) / (b - a)
    return SECTION[-1][1]


def upward(shape):
    if sum(face.normal.z * face.calc_area() for face in shape.faces) < 0:
        bmesh.ops.reverse_faces(shape, faces=shape.faces)
    return shape


def surface(rows):
    """A sheet through rows of points."""
    shape = bmesh.new()
    grid = [[shape.verts.new(point) for point in row] for row in rows]
    for one, two in zip(grid, grid[1:]):
        for k in range(len(one) - 1):
            shape.faces.new([one[k], one[k + 1], two[k + 1], two[k]])
    shape.normal_update()
    return upward(shape)


class Way:
    """The middle line of a piece: at(s) -> (place, direction), s in metres; at both ends the section is that of the joint."""

    def __init__(self, long, bend=0.0, start=-2.0):
        self.long, self.bend, self.start = long, bend, start

    def at(self, s):
        if not self.bend:
            return Vector((0, self.start + s)), Vector((0, 1))
        radius = self.long / self.bend
        a = s / radius
        return Vector((-radius * (1 - math.cos(a)), self.start + radius * math.sin(a))), Vector((-math.sin(a), math.cos(a)))

    def calm(self, s):
        """0 at a joint, 1 half a metre away from it."""
        near = min(s, self.long - s) / 0.55
        return min(1.0, max(0.0, near)) ** 1.5


def bank(model, way, side, seed, closed=None, high=1.0):
    """The wall and the thrown-up earth on one side (side = 1: right)."""
    rows = []
    for s in steps(0, way.long, 0.20):
        place, ahead = way.at(s)
        out, calm = Vector((ahead.y, -ahead.x)) * side, way.calm(s)
        rows.append([uneven(place + out * (HALF + off), out, off, k, calm, seed, high) for k, (off, _) in enumerate(SECTION)])
    cut(model, rows[0], (way.at(0)[1] * -1).to_3d())
    cut(model, rows[-1], way.at(way.long)[1].to_3d())
    return model.add("hull", surface(rows), "track", 1.0, 0, far="less")


def cut(model, row, out):
    """The earth as one sees it where a piece ends and no other goes on; between two pieces nobody does."""
    shape = bmesh.new()
    high, low = [[shape.verts.new((x, y, z if top else -0.09)) for x, y, z in row] for top in (True, False)]
    for k in range(len(row) - 1):
        shape.faces.new([high[k], high[k + 1], low[k + 1], low[k]])
    shape.normal_update()
    if sum((face.normal * face.calc_area() for face in shape.faces), Vector()).dot(out) < 0:
        bmesh.ops.reverse_faces(shape, faces=shape.faces)
    model.add("hull", shape, "track", 0.45, 0)


def uneven(spot, out, off, k, calm, seed, high=1.0):
    """A point of the section, moved by chance where no joint is near."""
    rise = height(off) * (1 + (high - 1) * calm)
    wild = 0.20 * rough(spot.x, spot.y, seed, 1.1) + 0.12 * rough(spot.x, spot.y, seed + 1, 0.42) + 0.045 * rough(spot.x, spot.y, seed + 4, 0.21)
    share = min(1.0, off / 0.45)
    wall = 0.075 * rough(spot.x + rise, spot.y, seed + 2, 0.55) + 0.030 * rough(spot.x, spot.y + rise * 2, seed + 3, 0.2)
    move_ = wall * (1 - share) * calm if k else 0.05 * rough(spot.x, spot.y, seed + 2, 0.6) * calm
    lift = (wild * calm + SEAM[k] * (1 - calm)) * share
    if off > 1.5:                                                       # where it runs out: tongues of earth
        move_ += 0.55 * rough(spot.x, spot.y, seed + 5, 0.75) * calm * min(1.0, (off - 1.5) / 0.6)
        lift *= max(0.35, 1 - (off - 1.5) * 0.8)
    high = rise + lift
    return (*(spot + out * move_), min(high, -0.05) if k == len(SECTION) - 1 else high)      # the rim lies under the ground everywhere


def floor(model, spots, seed):
    """Trodden ground between the walls. spots: rows of points (x, y)."""
    number = model.add("hull", surface([[(x, y, 0.022 + 0.022 * rough(x, y, seed, 0.7)) for x, y in row] for row in spots]), "track", 0.9, 0, far="less")
    model.facts.setdefault("floor", []).append(number)
    return number


def floor_of(model, way, seed):
    rows = []
    for s in steps(0, way.long, 0.5):
        place, ahead = way.at(s)
        out = Vector((ahead.y, -ahead.x))
        rows.append([tuple(place + out * x) for x in (-HALF - 0.05, -0.33, 0.0, 0.33, HALF + 0.05)])
    floor(model, rows, seed)


def duckboards(model, way, seed, start=0.10, stop=None, gaps=()):
    """Short planks across two runners, some askew, some gone."""
    luck, made = random.Random(seed), []
    stop = way.long - 0.05 if stop is None else stop
    for number, s in enumerate(steps(start, stop, 0.155)):
        if number in gaps or luck.random() < 0.05:
            continue
        place, ahead = way.at(s)
        spot = Matrix.Translation((*place, 0.075)) @ turn("Z", math.degrees(math.atan2(ahead.y, ahead.x)) - 90 + luck.uniform(-3, 3)) @ move(luck.uniform(-0.025, 0.025), 0, luck.uniform(-0.004, 0.006)) @ turn("Y", luck.uniform(-1.6, 1.6))
        if len(made) < 5:
            with model.at(spot):
                made.append((model.add("hull", box(luck.uniform(0.80, 0.90), 0.118, 0.026), "wood", 1.0, 0.004, far=False), spot))
        else:
            again(model, [made[number % 5][0]], made[number % 5][1], spot @ (turn("Z", 180) if number % 2 else Matrix.Identity(4)))
    for x in (-0.27, 0.27):
        line = [way.at(start - 0.05 + (stop + 0.1 - start) * k / (8 if way.bend else 1)) for k in range(9 if way.bend else 2)]
        for (a, one), (b, two) in zip(line, line[1:]):
            a, b = a + Vector((one.y, -one.x)) * x, b + Vector((two.y, -two.x)) * x
            middle, along = (a + b) / 2, b - a
            model.add("hull", placed(box(0.07, along.length, 0.045), Matrix.Translation((*middle, 0.04)) @ turn("Z", math.degrees(math.atan2(along.y, along.x)) - 90)), "wood", 0.4, 0, far=False)


def revetment(model, way, side, seed, start, stop, boards=5):
    """Boards behind posts hold the wall up."""
    luck, lean = random.Random(seed), math.degrees(math.atan2(0.20, 1.0))
    posts = steps(start + 0.12, stop - 0.12, 0.92)
    for s in posts:
        place, ahead = way.at(s)
        heading = turn("Z", math.degrees(math.atan2(ahead.y, ahead.x)) - 90)
        spot = Matrix.Translation((*place, 0)) @ heading @ move(side * (HALF - 0.035), 0, 0) @ turn("Y", side * (lean + luck.uniform(-2, 2))) @ turn("X", luck.uniform(-2, 2))
        high = luck.uniform(1.16, 1.36)
        model.add("hull", placed(lathe([(-0.02, 0.055), (high * 0.5, luck.uniform(0.046, 0.056)), (high, 0.048), (high + 0.012, 0.0)], 7), spot @ turn("X", 90)), "wood", 0.9, 0, far="less")
    for k in range(boards):
        z = 0.13 + 0.200 * k
        for a, b in ((start, (start + stop) / 2), ((start + stop) / 2, stop)):
            if luck.random() < 0.06:
                continue
            (p, one), (q, two) = way.at(a + luck.uniform(0, 0.05)), way.at(b - luck.uniform(0, 0.05))
            p, q = p + Vector((one.y, -one.x)) * side * (HALF + 0.035 + 0.20 * z), q + Vector((two.y, -two.x)) * side * (HALF + 0.035 + 0.20 * z)
            middle, along = (p + q) / 2, q - p
            spot = Matrix.Translation((*middle, z)) @ turn("Z", math.degrees(math.atan2(along.y, along.x)) - 90) @ turn("Y", side * lean) @ turn("X", luck.uniform(-1.0, 1.0))
            model.add("hull", placed(box(0.026, along.length, luck.uniform(0.165, 0.190)), spot), "wood", 1.0, 0.004, far="less")


def lump(luck, fine=1):
    """A clod of earth, 0.12 m wide."""
    shape, seed = bmesh.new(), luck.randrange(900)
    bmesh.ops.create_icosphere(shape, subdivisions=fine, radius=0.06)
    for vert in shape.verts:
        x, y, z = vert.co / 0.06
        vert.co *= 1 + 0.75 * rough(x + z, y - z, seed, 0.9) + luck.uniform(-0.10, 0.10)
        vert.co.z *= 0.72
    return shape


def crumbs(model, spots, ground, seed, count=16):
    """What rolled farther than the rest, so that the bank does not end in a line."""
    luck, kept = random.Random(seed), []
    for _ in range(count):
        x, y, around = luck.choice(spots)
        a, away = luck.uniform(0, 6.3), around * luck.random()
        kept.append((x + away * math.cos(a), y + away * math.sin(a), luck.uniform(0.03, 0.10), luck.uniform(0, 360), luck.uniform(-20, 20)))
    return [one for one in kept if ground(one[0], one[1]) < 0.25]


def clods(model, spots, seed, count):
    """Lumps of earth and stones on the banks: (x, y, how far around it)."""
    luck, kept = random.Random(seed), []
    for number in range(count):
        x, y, around = luck.choice(spots)
        a, away = luck.uniform(0, 6.3), around * luck.random() ** 0.7
        x, y, size = x + away * math.cos(a), y + away * math.sin(a), luck.uniform(0.04, 0.13) * (1.9 if number < 5 else 1)
        kept.append((x, y, size, luck.uniform(0, 360), luck.uniform(-25, 25)))
    return kept


def strew(model, kept, ground, seed):
    luck, made = random.Random(seed), []
    for number, (x, y, size, heading, lean) in enumerate(kept):
        spot = move(x, y, ground(x, y) + size * 0.05) @ turn("Z", heading) @ turn("X", lean) @ Matrix.Scale(size / 0.10, 4)
        if len(made) < 9:
            with model.at(spot):
                made.append((model.add("hull", lump(luck, 2 if number < 5 else 1), "track", 0.8, 0, far=False), spot))
                model.facts.setdefault("loose", []).append(made[-1][0])
        else:
            again(model, [made[5 + number % 4][0]], made[5 + number % 4][1], spot)


def straight_ground(x, y):
    return max(0.0, height(abs(x) - HALF))


# -- sandbags --------------------------------------------------------------------------------------------

def bag(luck, long=0.60, wide=0.35, high=0.165):
    """A filled bag: flat seams at both ends, a full belly, pressed by its neighbours."""
    rows, seed = [], luck.randrange(9000)
    skew, fat = luck.uniform(-0.02, 0.02), luck.uniform(0.94, 1.06)
    for t in (-1.0, -0.86, -0.42, 0.42, 0.86, 1.0):
        full = max(0.0, 1 - abs(t) ** 3.4) ** 0.55
        w, h = wide / 2 * (0.84 + 0.16 * full), high / 2 * (0.13 + 0.87 * full) * fat
        ring = []
        for k in range(8):
            a = 2 * math.pi * (k + 0.5) / 8
            c, s = math.cos(a), math.sin(a)
            y, z = w * math.copysign(abs(c) ** 0.75, c), h * math.copysign(abs(s) ** 0.80, s)
            bump = 1 + 0.13 * rough(t * 2.2, a, seed % 97, 0.8)
            ring.append((t * long / 2 + 0.012 * rough(a, t, seed % 89, 0.7), y * bump + skew * t, z * (1 + 0.10 * rough(a + 3, t * 2, seed % 83, 0.9)) - 0.012 * t * t))
        rows.append(ring)
    return loft(rows)


def put_bag(model, luck, size, spot, weight=1.0):
    """A bag at its place; the paint gets to know which way it lies."""
    number = model.add("hull", placed(bag(luck, *size), spot), "rope", weight, 0, block=(size, spot))
    frame = Matrix.Diagonal((2 / size[0], 2 / size[1], 2 / size[2], 1)) @ (model.base @ spot).inverted()
    model.facts.setdefault("bags", []).append([number, *(round(value, 5) for row in list(frame)[:3] for value in row)])
    return number


def line_of(radius=None, turn_=0.0, long=3.0):
    """(place, heading) at s metres along a wall: straight along x, or an arc whose middle bulges to the front (+y)."""
    if not radius:
        return lambda s: (Vector((s - long / 2, 0)), 0.0)

    def at(s):
        a = (s - long / 2) / radius
        return Vector((radius * math.sin(a), radius * (math.cos(a) - 1))), -math.degrees(a)
    return at


def bags(model, at, long, seed, courses=7, top=None, closed=False, base=0.0, thick=2):
    """Courses of bags, lengthwise and crosswise in turn, the uppermost one bag thick. top(s): how many courses still stand there."""
    luck, rise, uppermost = random.Random(seed), 0.142, []
    for course in range(courses):
        z = base + 0.080 + rise * course
        last, cross = course == courses - 1, course % 2 == 0 and course < courses - 1 and thick > 1
        pitch = 0.335 if cross else 0.555
        many = max(1, round(long / pitch))
        pitch = long / many
        rows = (0.0,) if cross or last or thick < 2 else (-0.165 + 0.012 * course, 0.165 - 0.012 * course)
        half = 0 if cross else 0.5 * (course // 2 % 2)
        for row in rows:
            spots = [(k + 0.5 + half) * pitch for k in range(many - (1 if half else 0))] + ([0.25 * pitch, long - 0.25 * pitch] if half and not closed else [])
            for s in spots:
                if top and course >= top(s):
                    continue
                short = half and not closed and (s < pitch * 0.4 or s > long - pitch * 0.4)
                place, heading = at(s)
                spot = Matrix.Translation((*place, z)) @ turn("Z", heading) @ move(0, row + luck.uniform(-0.018, 0.018), luck.uniform(-0.008, 0.008)) @ turn("Z", (90 if cross else 0) + luck.uniform(-5, 5) + (180 if luck.random() < 0.5 else 0)) @ turn("X", luck.uniform(-4, 4)) @ turn("Y", luck.uniform(-2.5, 2.5))
                size = (0.66 - 0.035 * course if cross else pitch * (0.56 if short else 1.06), (pitch * 1.07 if cross else 0.36), 0.168)
                number = put_bag(model, luck, size, spot)
                if last or (top and course + 1 >= top(s)):
                    uppermost.append((spot, size))
                if luck.random() < 0.06:
                    model.facts.setdefault("torn", []).append(number)
    for spot, (l, w, h) in uppermost:                                      # snow on what lies on top
        size, upon = (l * 0.96, w * 0.86, 0.085), spot @ move(0, 0, h / 2 + 0.012)
        model.add("turret", placed(bag(luck, *size), upon), "canvas", 0.6, 0, block=(size, upon))


def sandbags(shape="straight"):
    model = parts.Model("sandbags")
    model.exact = True
    if shape == "straight":
        bags(model, line_of(), 3.0, 11)
    elif shape == "curved":
        long = math.radians(76) * 2.7
        bags(model, line_of(2.7, long=long), long, 12)
    elif shape == "low":
        bags(model, line_of(), 3.0, 13, courses=4)
    elif shape == "broken":
        bags(model, line_of(), 3.0, 14, top=lambda s: 7.4 - 6.4 * math.exp(-((s - 1.75) / 0.62) ** 2) - 0.8 * rough(s, 1, 4, 0.6))
        luck = random.Random(4)
        for k in range(9):
            x, y = luck.uniform(-0.45, 1.0), luck.choice((-1, 1)) * luck.uniform(0.42, 0.95)
            put_bag(model, luck, (0.60, 0.36, 0.15), move(x, y, 0.075 + (0.10 if k > 6 else 0)) @ turn("Z", luck.uniform(0, 180)) @ turn("Y", luck.uniform(-9, 9)) @ turn("X", luck.uniform(-12, 12)))
    else:                                                                  # a round position with a way in at the back and a dip for the gun
        radius = 1.55
        long = math.radians(286) * radius
        at = lambda s: (Vector((radius * math.sin((s - long / 2) / radius), radius * math.cos((s - long / 2) / radius))), -math.degrees((s - long / 2) / radius))
        bags(model, at, long, 15, courses=6, top=lambda s: 6 - 2.2 * math.exp(-((s - long / 2) / 0.42) ** 4))
    model.facts.update(bake=BAKE, boards=[], far_share={"hull": 0.86, "turret": 0.14}, names={"hull": "sandbags", "turret": "snow"})
    return model


# -- the trench ------------------------------------------------------------------------------------------

def quadrant(model, sx, sy, seed, reach=1.34):
    """The corner of ground between two ways that meet: one leaves towards sx * x, the other towards sy * y."""
    lines = [off for off, _ in SECTION if off <= reach]
    bow = 0.42

    def off(a, b):
        if a >= bow or b >= bow:
            return min(a, b)
        return bow - math.hypot(bow - a, bow - b)
    rows = []
    for a in lines:
        row = []
        for b in lines:
            away, calm = off(a, b), min(1.0, (reach - max(a, b)) / 0.45)
            spot = Vector((sx * (HALF + a), sy * (HALF + b)))
            k = min(range(len(SECTION)), key=lambda number: abs(SECTION[number][0] - away))
            wild = 0.16 * rough(spot.x, spot.y, seed, 1.1) + 0.10 * rough(spot.x, spot.y, seed + 1, 0.42) + 0.04 * rough(spot.x, spot.y, seed + 4, 0.21)
            share = min(1.0, max(0.0, away) / 0.45)
            row.append((spot.x, spot.y, height(away) + (wild * calm + SEAM[k] * (1 - calm)) * share))
        rows.append(row)
    cut(model, rows[-1], Vector((sx, 0, 0)))
    cut(model, [row[-1] for row in rows], Vector((0, sy, 0)))
    model.add("hull", surface(rows), "track", 1.0, 0, far="less")


def dugout_roof(model, seed):
    """Logs across the trench on beams and posts, a layer of earth on them, bags along the edges."""
    luck, low, high = random.Random(seed), 1.72, 1.92
    long = 2.9
    made = []
    for side in (-1, 1):                                                   # posts and the beam on them
        for y in (-long / 2 + 0.12, -0.48, 0.48, long / 2 - 0.12):
            model.add("hull", placed(lathe([(0.0, 0.085), (low - 0.02, 0.080)], 9), move(side * 0.70, y, 0) @ turn("X", 90)), "wood", 0.8, 0, far="less")
        model.add("hull", placed(lathe([(-long / 2 - 0.05, 0.0), (-long / 2 - 0.05, 0.10), (long / 2 + 0.05, 0.095), (long / 2 + 0.05, 0.0)], 9), move(side * 0.70, 0, low + 0.06)), "wood", 0.8, 0, far="less")
        for k in range(4):                                                 # the walls between crest and roof: short logs
            z = 1.05 + 0.185 * k
            model.add("hull", placed(lathe([(-long / 2 + 0.02, 0.0), (-long / 2 + 0.02, 0.095), (long / 2 - 0.02, 0.090), (long / 2 - 0.02, 0.0)], 8), move(side * 0.90, 0, z)), "wood", 0.8, 0, far="less")
    count = 14
    for k in range(count):
        y, thick = -long / 2 + long * (k + 0.5) / count, luck.uniform(0.098, 0.112)
        half = luck.uniform(1.42, 1.62)
        spot = move(luck.uniform(-0.05, 0.05), y, high + 0.02 + thick / 2) @ turn("Z", 90 + luck.uniform(-1, 1))
        if k in (0, 1, 2, count - 3, count - 2, count - 1) or not made:
            model.add("hull", placed(lathe([(-half, 0.0), (-half, thick), (0, thick * 0.97), (half, thick * 0.92), (half, 0.0)], 10), spot), "wood", 1.0, 0, far="less")
    def over(x, y):
        """The heap of earth on the logs and down to the banks."""
        a, b = abs(x) / 2.75, abs(y) / (long / 2 - 0.12)
        top = 0.34 * (1 - b ** 5) * (1 - min(1, abs(x) / 1.6) ** 4) + high + 0.10
        fall = high + 0.18 - max(0.0, abs(x) - 1.35) * 1.45
        z = top if abs(x) < 1.35 else min(top, fall)
        return z + (0.10 * rough(x, y, seed, 0.9) + 0.05 * rough(x, y, seed + 1, 0.33)) * (1 - 0.5 * b ** 3)
    rows = []
    for x in steps(-2.75, 2.75, 0.24):
        rows.append([(x, y, over(x, y) if abs(y) < long / 2 - 0.05 else over(x, y) - 0.30) for y in (-long / 2 - 0.02, *steps(-long / 2 + 0.10, long / 2 - 0.10, 0.27), long / 2 + 0.02)])
    model.add("hull", surface(rows), "track", 1.0, 0, far="less")
    for end in (-1, 1):                                                    # earth fills it up beside both ways in, a post and boards hold it
        y = end * (long / 2 - 0.13)
        for side in (-1, 1):
            shape, xs = bmesh.new(), steps(0.84, 2.72, 0.235)
            grid = [[shape.verts.new((side * x, y + end * (0.07 * rough(x, t * 1.6, seed + 11, 0.45) - 0.22 * t), low_ + (max(low_ + 0.02, over(side * x, y) + 0.02 if x > 1.35 else high + 0.04) - low_) * t)) for t in (0.0, 0.34, 0.67, 1.0)]
                    for x in xs for low_ in (straight_ground(x, 0) - 0.16,)]
            for one, two in zip(grid, grid[1:]):
                for k in range(3):
                    shape.faces.new([one[k], two[k], two[k + 1], one[k + 1]])
            shape.normal_update()
            if sum(face.normal.y * face.calc_area() for face in shape.faces) * end < 0:
                bmesh.ops.reverse_faces(shape, faces=shape.faces)
            model.add("hull", shape, "track", 0.7, 0, far="less")
    for end in (-1, 1):                                                    # bags hold the earth back above both ways in
        for course, (many, z) in enumerate(((5, high + 0.27), (4, high + 0.41))):
            for k in range(many):
                x = (k - (many - 1) / 2) * 0.56 + luck.uniform(-0.02, 0.02)
                spot = move(x, end * (long / 2 - 0.13 - 0.05 * course), z) @ turn("Z", luck.uniform(-5, 5)) @ turn("X", luck.uniform(-5, 5))
                put_bag(model, luck, (0.59, 0.36, 0.165), spot)
                if course or k in (0, many - 1):
                    model.add("turret", placed(bag(luck, 0.56, 0.31, 0.08), spot @ move(0, 0, 0.095)), "canvas", 0.5, 0)
        for k in range(7):                                                  # and beside them, down the slope
            side = 1 if k % 2 else -1
            x, z = side * (1.62 + 0.30 * (k // 2)), 1.80 - 0.42 * (k // 2)
            put_bag(model, luck, (0.58, 0.35, 0.16), move(x, end * (long / 2 - 0.10), z) @ turn("Y", side * 38) @ turn("Z", luck.uniform(-8, 8)), 0.8)
        model.add("hull", box(1.62, 0.16, 0.17, (0, end * (long / 2 + 0.02), high - 0.07)), "wood", 0.9, 0.012, far="less")
    model.add("hull", tube([(0.75, -0.35, high + 0.20), (0.75, -0.35, high + 0.86)], 0.055, 8), "gunmetal", 0.8, 0, far="keep")          # the stove
    model.add("hull", placed(lathe([(high + 0.92, 0.12), (high + 0.93, 0.125), (high + 1.00, 0.0)], 9), move(0.75, -0.35, 0) @ turn("X", 90)), "gunmetal", 0.5, 0, far=False)

    def white(x, y):
        b = min(1.0, (long / 2 - abs(y)) / 0.35)
        return 0.13 * min(1, max(0, b)) * (0.55 + 1.1 * rough(x, y, seed + 7, 0.9)) - 0.10 * max(0, abs(x) - 1.5) + 0.02 * rough(x, y, seed + 8, 0.3)
    shape = clipped(steps(-2.3, 2.3, 0.21), steps(-long / 2 + 0.12, long / 2 - 0.12, 0.21), white, lambda x, y, layer: (x, y, over(x, y) + (-0.05 if layer else max(0.0, white(x, y)) - 0.005)), "border", 0.02)
    if len(shape.faces):
        model.add("turret", shape, "canvas", 0.7, 0)


def trench(shape="straight"):
    model = parts.Model("trench")
    model.exact = True
    ground = straight_ground
    spots = [(side * 1.5, y, 0.95) for side in (-1, 1) for y in (-1.1, 0, 1.1)]
    joins = [[0, -2, 180], [0, 2, 0]]                                     # x, y, which way the next piece goes on (0 = +y, 90 = -x)
    if shape in ("straight", "bags", "dugout"):
        way = Way(4.0)
        bank(model, way, 1, 21 if shape == "straight" else 24)
        bank(model, way, -1, 31 if shape == "straight" else 34)
        floor_of(model, way, 3)
        if shape == "straight":
            duckboards(model, way, 5, gaps=(9, 17))
            revetment(model, way, 1, 6, 0.55, 3.35)
        elif shape == "bags":
            duckboards(model, way, 7, stop=2.2, gaps=(3,))
            revetment(model, way, -1, 8, 0.3, 1.9, 4)
            line = lambda s: (Vector((HALF + 0.52 + 0.04 * rough(s, 2, 2, 0.8), 1.72 - s)), -90.0)
            bags(model, line, 3.44, 16, courses=3, base=1.00, thick=1, top=lambda s: 3 - 2.4 * math.exp(-((s - 1.2) / 0.33) ** 4) - 2.0 * math.exp(-((s - 2.7) / 0.30) ** 4))
        else:
            dugout_roof(model, 41)
            spots = [(side * 2.2, y, 0.7) for side in (-1, 1) for y in (-1.5, 1.5)]
    elif shape == "bend":
        way = Way(math.radians(45) * 3.6, math.radians(45))
        bank(model, way, 1, 22)
        bank(model, way, -1, 32)
        floor_of(model, way, 4)
        duckboards(model, way, 9, gaps=(6, 7))
        end, ahead = way.at(way.long)
        joins = [[0, -2, 180], [round(end.x, 4), round(end.y, 4), 45]]
        middle = Vector((-3.6, -2.0))
        ground = lambda x, y: max(0.0, height(abs((Vector((x, y)) - middle).length - 3.6) - HALF))
        spots = [(1.3, -1.0, 0.8), (0.9, 0.5, 0.8), (-1.9, -0.6, 0.5), (-2.1, -1.4, 0.4)]
    elif shape == "junction":
        way = Way(4.0)
        bank(model, way, -1, 33)
        for sy in (-1, 1):
            quadrant(model, 1, sy, 51 + sy)
        floor_of(model, way, 5)
        floor(model, [[(x, y) for y in (-HALF - 0.05, -0.33, 0, 0.33, HALF + 0.05)] for x in (HALF, 1.0, 1.5, 2.0)], 6)
        duckboards(model, way, 12, gaps=(12, 13))
        revetment(model, way, -1, 13, 0.9, 3.1)
        joins.append([2, 0, -90])
        ground = lambda x, y: max(0.0, height((min(x, abs(y)) if x > 0 else -x) - HALF))
        spots = [(-1.5, -1, 0.9), (-1.5, 1, 0.9), (1.5, 1.5, 0.45), (1.5, -1.5, 0.45)]
    else:                                                                    # end: the walls close in a half circle
        way = Way(1.6)
        rows, bow = [], []
        for s in steps(0, 1.6, 0.25):
            bow.append((Vector((0, -2.0 + s)), Vector((1, 0)), min(1.0, s / 0.55)))
        for k in range(1, 12):
            a = math.pi * k / 12
            bow.append((Vector((0, -0.4)), Vector((math.cos(a), math.sin(a))), 1.0))
        for s in steps(0, 1.6, 0.25):
            bow.append((Vector((0, -0.4 - s)), Vector((-1, 0)), min(1.0, (1.6 - s) / 0.55)))
        for middle, out, calm in bow:
            rows.append([uneven(middle + out * (HALF + off), out, off, k, calm, 23) for k, (off, _) in enumerate(SECTION)])
        model.add("hull", surface(rows), "track", 1.0, 0, far="less")
        cut(model, rows[0], Vector((0, -1, 0)))
        cut(model, rows[-1], Vector((0, -1, 0)))
        floor(model, [[(x, y) for x in (-HALF - 0.05, -0.33, 0, 0.33, HALF + 0.05)] for y in (-2.0, -1.5, -1.0, -0.5, 0.0, 0.30)], 7)
        duckboards(model, way, 14, stop=1.35)
        joins = [[0, -2, 180]]
        with model.at(move(0.12, 0.10, 0.02) @ turn("Z", 6) @ turn("X", -17)):             # the way out
            for x in (-0.21, 0.21):
                model.add("hull", box(0.05, 0.045, 1.55, (x, 0, 0.77)), "wood", 0.8, 0.005, far="less")
            for k in range(5):
                model.add("hull", box(0.46, 0.035, 0.055, (0, -0.03, 0.24 + 0.29 * k)), "wood", 0.7, 0.004, far="less")
        ground = lambda x, y: max(0.0, height((abs(x) if y < -0.4 else math.hypot(x, y + 0.4)) - HALF))
        spots = [(-1.5, -1.1, 0.7), (1.5, -1.1, 0.7), (0, 1.1, 0.8), (1.1, 0.6, 0.6), (-1.1, 0.6, 0.6)]
    wide = [(x * 1.75 if abs(x) > 1 else x, y * (1.75 if abs(x) <= 1 else 1), around) for x, y, around in spots]
    strew(model, [one for one in clods(model, spots, 61, 26) if ground(one[0], one[1]) > 0.05] + crumbs(model, wide, ground, 63), ground, 62)
    model.facts.update(bake=BAKE, boards=[], far_share={"hull": 0.94, "turret": 0.06}, names={"hull": "trench", "turret": "snow"}, joins=joins)
    return model


# -- obstacles --------------------------------------------------------------------------------------------

def beam(long, wide=0.16, thick=0.016):
    """An angle iron along y."""
    ring = [(0, 0), (wide, 0), (wide, thick), (thick, thick), (thick, wide), (0, wide)]
    return loft([[(x, y, z) for x, z in ring] for y in (-long / 2, long / 2)])


def hedgehog():
    """Three crossed beams of steel: whichever way a tank pushes it, it stands."""
    model = parts.Model("hedgehog")
    model.exact = "machine"
    upright = Vector((1, 1, 1)).normalized().rotation_difference(Vector((0, 0, 1))).to_matrix().to_4x4()
    long = 2.25
    place = move(0.04, -0.03, long / 2 * 0.577 - 0.03) @ turn("Z", 20) @ upright
    ways = (Matrix.Identity(4), Matrix(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 0), (0, 0, 0, 1))), Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    for k, way in enumerate(ways):
        with model.at(place @ way @ move(0.006 * k, 0, 0.004 * k)):
            model.add("hull", beam(long), "bare", 1.0, 0.004)
            for y in (-0.075, 0.075):
                model.bolts((0.12, y * 1.6, 0.0), (0.05, y * 1.6, 0.0), 2, (0, 0, -1), 0.016, 0.012)
            model.weld((0.0, 0.0, 0.17), (0.0, 0.17, 0.0), wide=0.02, high=0.008)
    with model.at(place):
        for way in ways:                                                 # plates in the corners
            shape = bmesh.new()
            shape.faces.new([shape.verts.new(point) for point in ((0.018, 0.018, 0.02), (0.30, 0.018, 0.02), (0.018, 0.30, 0.02))])
            low = placed(shape.copy(), move(0, 0, 0.014))
            corners = [[tuple(vert.co) for vert in one.verts] for one in (shape, low)]
            shape.free(), low.free()
            model.add("hull", placed(loft(corners), way), "bare", 0.8, 0, far=False)

    def heap(x, y):
        return 0.10 * math.exp(-((x * x + y * y) / 0.30)) + 0.05 * rough(x, y, 3, 0.5) - 0.035
    model.add("turret", clipped(steps(-1.0, 1.0, 0.14), steps(-1.0, 1.0, 0.14), heap, lambda x, y, layer: (x, y, heap(x, y) - 0.01), "border", 0.3), "canvas", 0.5, 0)
    model.facts.update(bake={**BAKE, "open": 1.0}, boards=[], far_share={"hull": 0.9, "turret": 0.1}, names={"hull": "hedgehog", "turret": "snow"})
    return model


def tooth(model, seed, at=(0, 0), turned=0.0):
    luck = random.Random(seed)
    with model.at(move(*at, 0) @ turn("Z", turned) @ turn("X", luck.uniform(-2, 2)) @ turn("Y", luck.uniform(-2, 2))):
        low, high = 0.56, 0.17
        ring = lambda half, z: [(x * half * luck.uniform(0.97, 1.02), y * half * luck.uniform(0.97, 1.02), z) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        model.add("hull", loft([ring(low + 0.06, -0.10), ring(low + 0.05, 0.17)]), "paint", 0.9, 0.020, 2)
        model.add("hull", loft([ring(low - 0.02, 0.15), ring((low + high) / 2, 0.60), ring(high, 1.02)]), "paint", 1.0, 0.024, 2)
        model.add("hull", tube([(-0.075, 0, 1.00), (-0.07, 0, 1.09), (-0.03, 0, 1.13), (0.03, 0, 1.13), (0.07, 0, 1.09), (0.075, 0, 1.00)], 0.011, 5), "bare", 0.4, 0, far=False)
        model.add("turret", placed(bag(luck, 0.33, 0.33, 0.10), move(0, 0, 1.045)), "canvas", 0.6, 0)
        for x, y, s in ((-low, 0, 90), (low, 0, 90), (0, -low, 0), (0, low, 0)):
            model.add("turret", placed(bag(luck, 0.95, 0.10, 0.07), move(x * 1.0, y * 1.0, 0.19) @ turn("Z", s)), "canvas", 0.5, 0)


def teeth(row=False):
    model = parts.Model("teeth")
    model.exact = True
    if row:
        for k, (x, y) in enumerate(((-2.25, 0.5), (-0.75, -0.5), (0.75, 0.5), (2.25, -0.5))):
            tooth(model, 5 + k, (x, y), 7 * (-1) ** k)
    else:
        tooth(model, 5)
    model.facts.update(bake=BAKE, boards=[], far_share={"hull": 0.85, "turret": 0.15}, names={"hull": "tooth", "turret": "snow"})
    return model


# -- wire ------------------------------------------------------------------------------------------------

def coil(luck, long, radius, sides, turns, points, thick, wave=0.14):
    """One wire in loops along x, drawn apart so that the loops cross each other."""
    path = []
    for k in range(turns * points + 1):
        a = 2 * math.pi * k / points
        x = -long / 2 + long * k / (turns * points)
        r = radius * (1 + 0.05 * math.sin(a * 0.37 + 1) + 0.03 * math.sin(a * 0.71))
        path.append((x + wave * math.sin(a * 1.5 + 0.4) * min(1, (long / 2 - abs(x)) * 4), r * math.sin(a), max(0.012, radius * 0.985 - r * math.cos(a) * (1.0 if math.cos(a) < 0 else 0.97))))
    return tube(path, thick, sides), path


def wire(rows=1):
    """Coils of barbed wire, 4 m, on iron stakes."""
    model = parts.Model("wire")
    model.exact = "round"
    luck, long, radius, turns = random.Random(3), 4.0, 0.46, 19
    shape, path = coil(luck, long, radius, 3, turns, 15, 0.0062)
    barbs = bmesh.new()
    for k in range(2, len(path) - 2, 2):
        a, b = Vector(path[k]), Vector(path[k + 1])
        along = (b - a).normalized()
        side = along.orthogonal().normalized()
        across = along.cross(side)
        middle, size = a.lerp(b, 0.5), 0.030
        for one, two in ((side, across), (across, -side)):
            spots = [middle + one * size + along * 0.006, middle + one * size - along * 0.004, middle - one * size - along * 0.010, middle - one * size + along * 0.002]
            face = [barbs.verts.new(spot) for spot in spots]
            barbs.faces.new(face)
            barbs.faces.new([barbs.verts.new(spot + two * 0.001) for spot in reversed(spots)])
    places = [move(0, 0, 0)] if rows == 1 else [move(0, -0.47, 0), move(0.07, 0.47, 0) @ turn("Z", 180), move(-0.04, 0.0, 0.80) @ turn("Z", 180)]
    with model.at(places[0]):
        numbers = [model.add("hull", shape, "bare", 1.0, 0, far=False), model.add("hull", barbs, "bare", 1.0, 0, far=False),
                   model.add("hull", coil(luck, long, radius, 3, turns // 2, 9, 0.013, 0.20)[0], "bare", 0.5, 0, far="only")]
    for place in places[1:]:
        again(model, numbers, places[0], place)
    stakes = ((-1.96, 0.0), (0.02, 0.06), (1.96, -0.03))
    high = 1.05 if rows == 1 else 1.55
    for k, (x, y) in enumerate(stakes):
        spot = move(x, y, 0) @ turn("Z", 40 * k) @ turn("X", 3 - 3 * k)
        model.add("hull", placed(beam(high, 0.038, 0.006), spot @ move(0, 0, high / 2) @ turn("X", 90)), "bare", 0.8, 0, far="keep")
    for z in (0.62, 1.0) if rows == 1 else (1.0, 1.5):                      # two wires from stake to stake
        line = [(x + 0.02, y, z + 0.02 * k) for k, (x, y) in enumerate(stakes)]
        full = []
        for a, b in zip(line, line[1:]):
            full += [tuple(Vector(a).lerp(Vector(b), t) - Vector((0, 0, 0.16 * t * (1 - t)))) for t in (0, 0.25, 0.5, 0.75)]
        model.add("hull", tube([*full, line[-1]], 0.006, 3), "bare", 0.6, 0, far="keep")
    if rows == 1:
        lies = [(-1.7, 0.1), (0.4, -0.1), (1.2, 0.15)]
    else:
        lies = [(-1.5, 0.3), (0.2, -0.4), (1.3, 0.2), (-0.4, 0.4)]

    def heap(x, y):                                                        # snow drifts into the coils
        return max(0.09 * math.exp(-(((x - a) / 0.55) ** 2 + ((y - b) / 0.30) ** 2)) for a, b in lies) + 0.045 * rough(x, y, 9, 0.5) - 0.030
    model.add("turret", clipped(steps(-2.0, 2.0, 0.17), steps(-0.8, 0.8, 0.16), heap, lambda x, y, layer: (x, y, heap(x, y) - 0.008), "border", 0.05), "canvas", 0.5, 0)
    model.facts.update(bake={**BAKE, "open": 0.8, "cavity": 0.03}, boards=[], far_share={"hull": 0.92, "turret": 0.08}, names={"hull": "wire", "turret": "snow"})
    return model


DESIGNS = {
    "bags-straight": lambda: sandbags(), "bags-curved": lambda: sandbags("curved"), "bags-low": lambda: sandbags("low"), "bags-broken": lambda: sandbags("broken"), "bags-nest": lambda: sandbags("nest"),
    "trench-straight": lambda: trench(), "trench-bags": lambda: trench("bags"), "trench-bend": lambda: trench("bend"), "trench-junction": lambda: trench("junction"),
    "trench-end": lambda: trench("end"), "trench-dugout": lambda: trench("dugout"),
    "hedgehog": hedgehog, "tooth": lambda: teeth(), "teeth": lambda: teeth(True), "wire": lambda: wire(), "wire-triple": lambda: wire(3),
}
