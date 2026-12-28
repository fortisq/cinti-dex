"""An infantry carrier on tracks with a small gun turret, after no real maker's design. Its parts are those of the tank."""
from mathutils import Matrix, Vector

import parts
import tank
from parts import bin_box, box, disc, flip_x, grille, handle, hatch, lathe, loft, move, placed, side_profile, slab, tiles, together, top_profile, tube, turn
from tank import bundle, jerrycan, roll, spline

DECK, GUARD = 1.74, 1.06
RING = (0.10, 0.05, DECK)
TRUNNION = (0.0, 0.66, 0.30)
GEAR = {"wheels": (1.95, 1.18, 0.41, -0.36, -1.13, -1.90), "radius": 0.31, "x": 1.22, "wide": 0.40, "wheel_wide": 0.32, "idler": (-2.62, 0.72, 0.23), "sprocket": (2.66, 0.74, 0.24),
        "teeth": (0.285, 11), "rollers": (-1.6, 0.0, 1.6), "roller_z": 0.86}


def running_gear(model):
    """As on the tank, but driven in front: the belt starts at the sprocket."""
    gear = {**GEAR, "idler": GEAR["sprocket"], "sprocket": GEAR["idler"]}
    return tank.running_gear(model, gear)


def hull(model):
    tub = [(-3.12, 0.60), (-2.90, 0.42), (2.35, 0.42), (3.22, 0.82), (3.26, 0.92), (2.9, GUARD + 0.02), (-3.16, GUARD + 0.02)]
    model.add("hull", side_profile(tub, -0.98, 0.98), "paint", 0.8, 0.014)
    # the upper hull: walls lean inwards, the front is one long slope
    low = [(-1.46, -3.18), (1.46, -3.18), (1.46, 2.74), (0.98, 3.24), (-0.98, 3.24), (-1.46, 2.74)]
    high = [(-1.24, -3.10), (1.24, -3.10), (1.24, 1.42), (0.95, 1.46), (-0.95, 1.46), (-1.24, 1.42)]
    model.add("hull", loft([[(x, y, GUARD if k < 3 or k == 5 else 0.95) for k, (x, y) in enumerate(low)], [(x, y, DECK) for x, y in high]]), "paint", 1.0, 0.016)
    model.weld(*[(x, y, DECK) for x, y in high + high[:1]], wide=0.016, high=0.007)
    model.weld(*[(x, y, GUARD if k < 3 or k == 5 else 0.95) for k, (x, y) in enumerate(low)], wide=0.016, high=0.007)
    model.own_both("hull", lambda: together(top_profile([(1.0, -3.22), (1.52, -3.22), (1.52, 2.60), (1.0, 2.60)], GUARD - 0.03, GUARD - 0.010),
                                            loft([[(0.99, y, z), (1.52, y, z), (1.52, y - 0.004, z - 0.02), (0.99, y - 0.004, z - 0.02)] for y, z in ((2.60, 1.05), (2.90, 1.02), (3.10, 0.93), (3.20, 0.78))])),
                   "paint", 0.9, 0.005)
    model.own_both("hull", lambda: side_profile([(3.192, 0.80), (3.210, 0.80), (3.195, 0.52), (3.180, 0.52)], 1.01, 1.50), "rubber", 0.6, 0)
    model.own_both("hull", lambda: side_profile([(-3.20, 1.03), (-3.225, 1.03), (-3.27, 0.52), (-3.255, 0.52)], 1.01, 1.50), "rubber", 0.6, 0)
    # added armour on the walls
    def wall(side, y, up):
        return Vector((side * (1.46 + (1.24 - 1.46) * up), y, GUARD + (DECK - GUARD) * up))
    for side in (1, -1):
        out = Vector((side, 0, 0.32)).normalized()
        for number, piece in enumerate(tiles([wall(side, -2.98, 0.10), wall(side, 1.52, 0.10), wall(side, 1.36, 0.92), wall(side, -2.98, 0.92)], 6, 1, 0.03)):
            model.add("hull", slab(piece, 0.055, 0.012, 0.012, out), "paint", 1.0, 0.010)
            for u in (0.10, 0.90):
                for v in (0.14, 0.86):
                    spot = parts.patch(piece, u, v) + out * 0.068
                    model.bolts(spot, spot, 1, out, 0.018, 0.010)
    # skirts
    edges = [2.62, 1.66, 0.70, -0.26, -1.22, -2.18, -3.10]
    for side in (1, -1):
        for k, (ahead, behind) in enumerate(zip(edges, edges[1:])):
            y0, y1 = behind + 0.010, ahead - 0.010
            plate = side_profile([(y0, 0.60), (y1 - (0.14 if not k else 0), 0.60), (y1, 0.60 + (0.18 if not k else 0)), (y1, GUARD - 0.02), (y0, GUARD - 0.02)], 1.50, 1.522)
            bent = move(1.5, y0, GUARD) @ turn("Y", -7 if (side, k) in ((-1, 3), (1, 5)) else 0) @ move(-1.5, -y0, -GUARD)
            model.add("hull", placed(plate, (flip_x() if side < 0 else Matrix.Identity(4)) @ bent), "paint", 1.0, 0.007)
            flap = side_profile([(y0 + 0.01, 0.46), (y1 - (0.2 if not k else 0.01), 0.46), (y1 - (0.12 if not k else 0.01), 0.62), (y0 + 0.01, 0.62)], 1.503, 1.513)
            model.add("hull", placed(flap, (flip_x() if side < 0 else Matrix.Identity(4)) @ bent), "rubber", 0.7, 0)
            model.bolts((side * 1.523, y0 + 0.07, GUARD - 0.07), (side * 1.523, y1 - 0.07, GUARD - 0.07), 5, (side, 0, 0), 0.012)
            model.bolts((side * 1.523, y0 + 0.07, 0.65), (side * 1.523, y1 - (0.2 if not k else 0.07), 0.65), 4, (side, 0, 0), 0.012)
            model.groove((side * 1.523, (y0 + y1) / 2, 0.70), (side * 1.523, (y0 + y1) / 2, GUARD - 0.12), wide=0.010)
    model.facts["ring"] = [*RING, 1.0]
    front(model)
    back(model)
    roof(model)


def front(model):
    def slope(x, up, lift=0.0):
        return Vector((x, 3.24 + (1.46 - 3.24) * up, 0.95 + (DECK - 0.95) * up + lift))
    normal = Vector((0, 0.79, 1.78)).normalized()
    # the plate folded up against the front (for swimming), left; engine cover with its louvres, right
    model.add("hull", slab([slope(0.94, 0.10), slope(-0.94, 0.10), slope(-0.94, 0.40), slope(0.94, 0.40)], 0.035, 0.015, 0.008, normal), "paint", 1.0, 0.010)
    for x in (-0.70, 0.0, 0.70):
        spot = slope(x, 0.42)
        model.add("hull", box(0.10, 0.07, 0.05, spot + normal * 0.02), "paint", 0.5, 0.006, far=False)
        spot = slope(x, 0.25) + normal * 0.05
        model.groove(spot + Vector((0, 0.20, -0.09)), spot + Vector((0, -0.20, 0.09)), wide=0.02, deep=0.006)
    model.add("hull", slab([slope(0.88, 0.47), slope(0.02, 0.47), slope(0.02, 0.93), slope(0.88, 0.93)], 0.025, 0.004, 0.006, normal), "paint", 1.0, 0.008)
    place = Matrix.Translation(slope(0.45, 0.72) + normal * 0.029) @ turn("X", -23.9)
    with model.at(place):
        grille(model, "hull", (0, 0, 0), 0.62, 0.46, 7)
        for x in (-0.38, 0.38):
            model.bolts((x, -0.36, 0), (x, 0.36, 0), 5, (0, 0, 1), 0.012)
    # the driver
    with model.at(Matrix.Translation(slope(-0.48, 0.86)) @ turn("X", -10)):
        model.add("hull", placed(top_profile([(-0.34, -0.34), (0.34, -0.34), (0.34, 0.22), (0.22, 0.36), (-0.22, 0.36), (-0.34, 0.22)], -0.10, 0.055), Matrix.Identity(4)), "paint", 1.0, 0.016)
        model.add("hull", placed(disc(0.235, 0.035, 18, 0.012, 0.02), move(0, -0.06, 0.055)), "paint", 1.0, 0)
        handle(model, "hull", (0, -0.10, 0.10), 0.14)
        for x, face in ((-0.20, 26), (0.0, 0), (0.20, -26)):
            parts.periscope(model, "hull", move(x, 0.25 - abs(x) * 0.25, 0.05) @ turn("Z", face), 0.15, 0.085)
    for side in (1, -1):
        with model.at(Matrix.Translation(Vector((side * 1.22, 2.84, 1.02)))):
            model.add("hull", box(0.24, 0.12, 0.06, (0, -0.02, 0.02)), "paint", 0.5, 0.008, far=False)
            model.add("hull", placed(lathe([(-0.09, 0.03), (-0.05, 0.068), (0.045, 0.072), (0.05, 0.066)], 12), move(-0.04, 0, 0.115)), "paint", 0.7, 0)
            model.add("hull", placed(lathe([(0.046, 0.064), (0.052, 0.045), (0.056, 0.0)], 12), move(-0.04, 0, 0.115)), "lamp", 0.5, 0, far=False)
            for x in (-0.14, 0.12):
                model.add("hull", tube([(x, -0.12, 0.0), (x, -0.10, 0.19), (x, 0.06, 0.21), (x, 0.13, 0.12), (x, 0.12, -0.02)], 0.010, 4), "paint", 0.4, 0, far=False)
        model.add("hull", placed(together(box(0.05, 0.18, 0.14, (0, 0.05, 0)), box(0.15, 0.05, 0.18, (0, -0.02, 0))), move(side * 0.72, 3.24, 0.80)), "paint", 0.6, 0.010)
    cable = [(0.72, 3.32, 0.84), (0.80, 3.20, 1.01), (0.90, 2.80, 1.16), (0.40, 2.62, 1.26), (-0.30, 2.66, 1.24), (-0.86, 2.74, 1.18), (-0.80, 3.18, 1.02), (-0.72, 3.32, 0.84)]
    model.add("hull", tube(spline(cable, 3), 0.015, 5), "rope", 0.8, 0)


def back(model):
    y = -3.17
    model.add("hull", slab([(0.78, y, 0.58), (-0.78, y, 0.58), (-0.78, y + 0.06, 1.66), (0.78, y + 0.06, 1.66)], 0.05, 0.0, 0.01, (0, -1, 0)), "paint", 1.0, 0.012)          # the ramp
    model.add("hull", slab([(0.30, y - 0.05, 0.74), (-0.30, y - 0.05, 0.74), (-0.30, y + 0.0, 1.56), (0.30, y + 0.0, 1.56)], 0.025, 0.004, 0.006, (0, -1, 0)), "paint", 1.0, 0.010)
    for z in (0.90, 1.40):
        model.add("hull", box(0.10, 0.05, 0.07, (0.34, y - 0.075, z)), "paint", 0.5, 0.006, far=False)
    handle(model, "hull", (-0.20, y - 0.075, 1.15), 0.16, (0, -1, 0), (0, 0, 1))
    model.add("hull", tube([(-0.6, y - 0.05, 0.62), (0.6, y - 0.05, 0.62)], 0.03, 6), "paint", 0.4, 0, far=False)
    for side in (1, -1):
        model.bolts((side * 0.72, y - 0.05, 0.70), (side * 0.72, y + 0.0, 1.58), 6, (0, -1, 0), 0.014)
        bin_box(model, "hull", (min(side * 0.86, side * 1.36), y - 0.26, 1.10), (max(side * 0.86, side * 1.36), y + 0.02, 1.62), out=(side, 0, 0), latches=1)
        model.add("hull", box(0.14, 0.05, 0.08, (side * 1.25, y - 0.03, 1.00)), "lamp", 0.4, 0.006, far=False)
        jerrycan(model, "hull", move(side * 1.12, y - 0.13, 0.60))


def roof(model):
    z = DECK
    model.oil((0.45, 2.0, 1.5), 0.30, 0.6)
    # the exhaust at the right behind the engine
    model.add("hull", box(0.34, 0.62, 0.16, (1.02, 0.95, z + 0.06)), "bare", 0.9, 0.016)
    model.add("hull", box(0.012, 0.50, 0.09, (1.195, 0.95, z + 0.07)), "dark", 0.3, 0, far=False)
    model.soot((1.10, 0.90, z + 0.08), 0.42, 1.0)
    model.soot((1.35, 0.25, z - 0.15), 0.60, 0.8, (1.4, 0.6, 1.0))
    # two long hatches over the soldiers, glass blocks along the sides
    for side in (1, -1):
        x = side * 0.44
        model.add("hull", slab([(x + 0.36, -2.72, z), (x - 0.36, -2.72, z), (x - 0.36, -1.36, z), (x + 0.36, -1.36, z)], 0.035, 0.003, 0.006, (0, 0, 1)), "paint", 1.0, 0.010)
        model.bolts((x - 0.30, -2.62, z + 0.038), (x - 0.30, -1.46, z + 0.038), 6, (0, 0, 1), 0.011)
        model.bolts((x + 0.30, -2.62, z + 0.038), (x + 0.30, -1.46, z + 0.038), 6, (0, 0, 1), 0.011)
        for y in (-2.40, -1.70):
            model.add("hull", box(0.12, 0.16, 0.05, (side * 0.83, y, z + 0.025)), "paint", 0.5, 0.008, far=False)
        handle(model, "hull", (x, -2.04, z + 0.038), 0.20, along=(0, 1, 0))
        model.pad((x, -2.36, z + 0.038), 0.50, 0.44)
        model.pad((x, -1.70, z + 0.038), 0.50, 0.36)
        for y in (-2.62, -2.02, -1.42):
            parts.periscope(model, "hull", move(side * 1.10, y, z - 0.01) @ turn("Z", -90 * side), 0.17, 0.10)
    model.groove((0, -3.05, z), (0, -1.2, z), wide=0.010)
    model.pad((-0.62, 1.12, z), 0.50, 0.34)
    bin_box(model, "hull", (-1.20, -0.98, z), (-0.92, 0.72, z + 0.20), out=(-1, 0, 0))
    roll(model, "hull", move(0.10, -2.98, z + 0.10), 1.55, 0.105, 4)
    bundle(model, "hull", move(-0.93, -2.92, z), (0.40, 0.32, 0.30), 6)
    model.add("hull", box(0.42, 0.24, 0.20, (1.0, -1.02, z + 0.10)), "wood", 0.9, 0.006)
    jerrycan(model, "hull", move(1.03, -0.68, z) @ turn("Z", 90))
    jerrycan(model, "hull", move(1.03, -0.47, z) @ turn("Z", 90))
    model.add("hull", tube([(0.80, -0.36, z + 0.20), (1.22, -0.36, z + 0.20), (1.22, -1.18, z + 0.20), (0.80, -1.18, z + 0.20)], 0.012, 4, closed=True), "paint", 0.4, 0, far=False)
    for x, y in ((0.80, -0.36), (1.22, -0.36), (1.22, -1.18), (0.80, -1.18)):
        model.add("hull", tube([(x, y, z), (x, y, z + 0.20)], 0.010, 4), "paint", 0.3, 0, far=False)
    for x, y in ((-1.12, 1.30), (1.12, 1.30), (-1.12, -3.0), (1.12, -3.0)):
        model.add("hull", tube([(x, y - 0.05, z - 0.01), (x, y - 0.03, z + 0.06), (x, y + 0.03, z + 0.06), (x, y + 0.05, z - 0.01)], 0.012, 4), "paint", 0.4, 0, far=False)
    model.add("hull", placed(disc(0.045, 0.10, 8, 0.015), move(-1.12, 0.95, z)), "dark", 0.4, 0, far=False)
    model.add("hull", tube([(-1.12, 0.95, z + 0.1), (-1.12, 0.90, z + 0.9), (-1.10, 0.80, z + 1.7)], 0.0085, 4), "dark", 0.3, 0, far="keep")


def turret(model):
    model.add("turret", placed(disc(0.86, 0.07, 28), move(0, 0, -0.02)), "paint", 0.4, 0)
    foot = [(0.34, 0.86, 0.05), (0.80, 0.42, 0.05), (0.92, -0.35, 0.05), (0.62, -1.02, 0.05)]
    wide = [(0.32, 1.02, 0.20), (0.90, 0.48, 0.20), (1.02, -0.36, 0.22), (0.70, -1.14, 0.22)]
    top = [(0.26, 0.60, 0.50), (0.66, 0.26, 0.54), (0.74, -0.38, 0.56), (0.52, -0.94, 0.56)]
    model.add("turret", loft([tank.whole(row) for row in (foot, wide, top)]), "paint", 1.0, 0.014)
    line = tank.whole(top)
    model.weld(*[point + Vector((0, 0, 0.002)) for point in line + line[:1]], wide=0.014, high=0.006)
    for side in (1, -1):
        at = lambda row, k: Vector((side * row[k][0], row[k][1], row[k][2]))
        for k, across in ((0, 1), (1, 2)):
            for piece in tiles([at(wide, k), at(wide, k + 1), at(top, k + 1), at(top, k)], across, 1, 0.02):
                out = Vector((side * 0.8, 0.6 if k == 0 else 0.0, 0.5)).normalized()
                model.add("turret", slab(piece, 0.040, 0.012, 0.008, out), "paint", 1.0, 0.008)
                for u, v in ((0.14, 0.16), (0.86, 0.16), (0.86, 0.84), (0.14, 0.84)):
                    spot = parts.patch(piece, u, v)
                    middle = (Vector(piece[2]) - Vector(piece[0])).cross(Vector(piece[3]) - Vector(piece[1])).normalized()
                    middle = middle if middle.dot(out) > 0 else -middle
                    model.bolts(spot + middle * 0.052, spot + middle * 0.052, 1, middle, 0.016, 0.009)
        throwers = lathe([(-0.09, 0.028), (-0.08, 0.036), (0.11, 0.036), (0.13, 0.041), (0.13, 0.030), (0.05, 0.030), (0.05, 0.0)], 9)
        number = aim = None
        for k in range(4):
            place = move(side * (0.60 + 0.11 * k), 0.80 - 0.115 * k, 0.43) @ turn("Z", side * -(12 + 13 * k)) @ turn("X", 24)
            if number is None:
                number, aim = model.add("turret", placed(throwers, place), "paint", 0.7, 0), place
            else:
                model.copy(number, place @ aim.inverted())
    z = 0.555
    hatch(model, "turret", (0.34, -0.36, z - 0.012), 0.29, 0.06, periscopes=6)
    hatch(model, "turret", (-0.34, -0.40, z - 0.012), 0.27, 0.045, facing=6)
    parts.periscope(model, "turret", move(-0.34, 0.0, z - 0.03), 0.17, 0.10)
    with model.at(move(-0.30, 0.24, z - 0.05) @ turn("Z", 3)):                                              # the gunner's sight
        model.add("turret", side_profile([(-0.18, 0.0), (0.16, 0.0), (0.18, 0.05), (0.18, 0.21), (0.08, 0.23), (-0.18, 0.15)], -0.15, 0.15), "paint", 1.0, 0.012)
        model.add("turret", slab([(0.11, 0.178, 0.07), (-0.11, 0.178, 0.07), (-0.11, 0.178, 0.19), (0.11, 0.178, 0.19)], 0.008, 0, 0, (0, 1, 0)), "glass", 0.8, 0, far=False)
    with model.at(move(0.36, 0.14, z - 0.03) @ turn("Z", -20)):                                             # the commander's, on a post
        model.add("turret", disc(0.12, 0.09, 14, 0.010), "paint", 0.7, 0)
        model.add("turret", side_profile([(-0.11, 0.09), (0.10, 0.09), (0.12, 0.17), (0.10, 0.32), (-0.08, 0.32), (-0.11, 0.26)], -0.105, 0.105), "paint", 0.9, 0.012)
        model.add("turret", slab([(0.075, 0.113, 0.155), (-0.075, 0.113, 0.155), (-0.075, 0.106, 0.275), (0.075, 0.106, 0.275)], 0.007, 0, 0, (0, 1, 0)), "glass", 0.7, 0, far=False)
    # two rockets in a box on the left wall
    with model.at(move(-1.13, -0.12, 0.42) @ turn("X", 4)):
        model.add("turret", box(0.24, 1.18, 0.40), "paint", 1.0, 0.018)
        for height in (-0.095, 0.095):
            model.add("turret", placed(lathe([(0.58, 0.080), (0.610, 0.080), (0.610, 0.068), (0.600, 0.0)], 12), move(0, 0, height)), "dark", 0.5, 0)
            model.add("turret", placed(lathe([(-0.60, 0.0), (-0.602, 0.068), (-0.612, 0.075), (-0.58, 0.078)], 12), move(0, 0, height)), "dark", 0.4, 0, far=False)
        model.bolts((-0.121, -0.5, 0.15), (-0.121, 0.5, 0.15), 6, (-1, 0, 0), 0.012)
        model.groove((-0.121, -0.55, 0.0), (-0.121, 0.55, 0.0), wide=0.012)
        model.add("turret", box(0.16, 0.30, 0.12, (0.16, -0.1, -0.02)), "paint", 0.5, 0.010, far=False)
    # a rack behind with bags
    for height in (0.10, 0.30, 0.50):
        model.add("turret", tube([(-0.62, -1.06, height), (-0.66, -1.40, height), (0.66, -1.40, height), (0.62, -1.06, height)], 0.012, 5), "paint", 0.4, 0, far=height > 0.4)
    post = model.add("turret", tube([(-0.62, -1.40, 0.10), (-0.62, -1.40, 0.50)], 0.010, 4), "paint", 0.4, 0, far=False)
    for k in range(1, 6):
        model.copy(post, move(1.24 * k / 5, 0, 0))
    model.add("turret", top_profile([(-0.64, -1.39), (0.64, -1.39), (0.60, -1.04), (-0.60, -1.04)], 0.09, 0.10), "paint", 0.4, 0)
    roll(model, "turret", move(-0.18, -1.24, 0.24), 0.80, 0.125, 11, 2)
    bundle(model, "turret", move(0.40, -1.24, 0.10), (0.38, 0.30, 0.40), 12)
    model.add("turret", box(0.16, 0.28, 0.18, (-0.02, -0.72, z + 0.08)), "gunmetal", 0.8, 0.010)
    model.pad((0.0, -0.10, z), 0.22, 0.60)
    model.pad((0.0, 0.42, z - 0.03), 0.34, 0.18)
    model.add("turret", placed(disc(0.045, 0.10, 8, 0.015), move(0.48, -0.84, z - 0.02)), "dark", 0.4, 0, far=False)
    model.add("turret", tube([(0.48, -0.84, z + 0.08), (0.48, -0.88, z + 0.9), (0.50, -0.98, z + 1.7)], 0.0085, 4), "dark", 0.3, 0, far="keep")


def gun(model):
    """A 30 mm gun: slim, with a brake at its muzzle."""
    model.add("gun", side_profile([(-0.22, -0.13), (0.24, -0.13), (0.40, -0.07), (0.40, 0.08), (0.24, 0.15), (-0.22, 0.17)], -0.23, 0.23), "paint", 1.0, 0.018, 2)
    barrel = [(0.38, 0.085), (0.56, 0.080), (0.58, 0.060), (1.10, 0.054), (1.12, 0.062), (1.18, 0.062), (1.20, 0.040), (2.56, 0.034), (2.57, 0.052), (2.63, 0.054), (2.635, 0.040),
              (2.66, 0.040), (2.665, 0.054), (2.76, 0.052), (2.765, 0.022), (2.60, 0.020), (2.60, 0.0)]
    model.add("gun", lathe(barrel, 12), "gunmetal", 1.2, 0)
    for k in range(6):
        model.groove((-0.05, 0.62 + 0.08 * k, 0.058), (0.05, 0.62 + 0.08 * k, 0.058), wide=0.012, deep=0.006)
    model.add("gun", placed(lathe([(0.36, 0.030), (0.62, 0.028), (0.62, 0.015), (0.52, 0.0)], 8), move(0.15, 0, 0.02)), "gunmetal", 0.6, 0, far=False)
    model.soot((0, 2.76, 0), 0.20, 0.9)
    model.facts["muzzle"] = [0.0, 2.765, 0.0]


def build(wreck=False):
    model = parts.Model("carrier")
    model.exact = "machine"
    running_gear(model)
    hull(model)
    with model.at(move(*RING)):
        turret(model)
        with model.at(move(*TRUNNION)):
            gun(model)
    model.pivots = {"turret": RING, "gun": tuple(Vector(RING) + Vector(TRUNNION))}
    model.facts["far_share"] = {"hull": 0.54, "turret": 0.30, "gun": 0.04}
    return model
