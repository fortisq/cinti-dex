"""A modern battle tank after no real maker's design. See parts.py for the measures and the words."""
import math
import random

from mathutils import Matrix, Vector

import parts
from parts import bin_box, box, disc, flip_x, grille, handle, hatch, lathe, loft, move, placed, side_profile, slab, tiles, together, top_profile, tube, turn

DECK, GUARD = 1.42, 1.20                         # height of the deck and of the plates over the tracks
RING = (0.0, -0.15, DECK)                        # the middle of the turret ring
TRUNNION = (0.0, 1.22, 0.42)                     # where the gun turns, from the ring
WHEEL, WHEELS = 0.36, (2.05, 1.24, 0.43, -0.38, -1.19, -2.00)


def jerrycan(model, node, place):
    can = side_profile([(-0.085, 0.0), (0.085, 0.0), (0.085, 0.40), (0.04, 0.46), (-0.085, 0.46)], -0.17, 0.17)
    number = model.add(node, placed(can, place), "paint", 0.9, 0.018)
    grip = tube([(-0.10, -0.02, 0.45), (-0.10, -0.02, 0.50), (0.10, -0.02, 0.50), (0.10, -0.02, 0.45)], 0.012, 4)
    model.add(node, placed(grip, place), "paint", 0.4, 0, far=False)
    for a, b in (((-0.12, 0.09, 0.08), (0.12, 0.09, 0.36)), ((-0.12, 0.09, 0.36), (0.12, 0.09, 0.08))):
        model.groove(place @ Vector(a), place @ Vector(b), wide=0.016, deep=0.010)
    return number


def roll(model, node, place, long, radius, seed, straps=3):
    """A rolled tarpaulin with straps, a little uneven."""
    luck = random.Random(seed)
    shape = lathe([(-long / 2, radius * 0.45), (-long / 2 + 0.01, radius * 0.92)] +
                  [(-long / 2 + long * k / 10, radius * luck.uniform(0.92, 1.06)) for k in range(1, 10)] +
                  [(long / 2 - 0.01, radius * 0.92), (long / 2, radius * 0.45)], 12)
    for vert in shape.verts:
        vert.co.x += 0.10 * radius * math.sin(vert.co.y * 7 + seed)
        vert.co.z += 0.12 * radius * math.sin(vert.co.y * 5 + seed * 2) - (0.10 * radius if vert.co.z < -radius * 0.7 else 0)
        vert.co += Vector((luck.uniform(-1, 1), 0, luck.uniform(-1, 1))) * radius * 0.035
    model.add(node, placed(shape, place @ turn("Z", 90)), "canvas", 0.9, 0)
    for k in range(straps):
        x = long * ((k + 0.5) / straps - 0.5)
        ring = [(x, math.cos(a) * radius * 1.07, math.sin(a) * radius * 1.07) for a in (2 * math.pi * j / 10 for j in range(10))]
        model.add(node, placed(loft([[(px + off, py, pz) for px, py, pz in ring] for off in (-0.018, 0.018)], caps=False), place), "dark", 0.4, 0, far=False)


def bundle(model, node, place, size, seed):
    """Something soft under a net: a lumpy cushion."""
    import bmesh
    luck, shape = random.Random(seed), bmesh.new()
    bmesh.ops.create_grid(shape, x_segments=7, y_segments=5, size=0.5)
    bumps = [(luck.uniform(-0.4, 0.4), luck.uniform(-0.4, 0.4), luck.uniform(0.15, 0.30), luck.uniform(0.3, 0.7)) for _ in range(9)]
    for vert in shape.verts:
        x, y = vert.co.x, vert.co.y
        edge = max(0.0, 1 - max(abs(x), abs(y)) ** 4 * 16)
        high = 0.55 * edge ** 0.4 + sum(lift * math.exp(-((x - a) ** 2 + (y - b) ** 2) / wide ** 2) for a, b, wide, lift in bumps) * edge * 0.5
        vert.co = Vector((x * size[0], y * size[1], high * size[2]))
    model.add(node, placed(shape, place), "canvas", 0.9, 0)


GEAR = {"wheels": WHEELS, "radius": WHEEL, "x": 1.43, "wide": 0.56, "wheel_wide": 0.42, "idler": (2.98, 0.80, 0.27), "sprocket": (-2.95, 0.80, 0.27),
        "teeth": (0.325, 11), "rollers": (-1.75, 0.0, 1.75), "roller_z": 1.0}


def running_gear(model, gear=GEAR, torn=False):
    """Tracks and wheels on both sides. torn: the right track is off its wheels and lies on the ground in front."""
    radius, x, front, back = gear["radius"], gear["x"], gear["idler"], gear["sprocket"]
    ground = radius + 0.081
    circles = [front] + [(y, ground, radius) for y in gear["wheels"]] + [back] + [(y, gear["roller_z"], 0.09) for y in gear["rollers"]]
    first = {}
    if torn:
        lying, at, heading = [], Vector((x, gear["wheels"][0] + 0.25, 0.052)), 0.0
        for k in range(22):
            heading += 0.9 + 1.7 * math.sin(k * 0.35)
            at = at + Vector((math.sin(math.radians(heading)), math.cos(math.radians(heading)), 0)) * 0.172
            lying.append(move(*at) @ turn("Z", -heading))
        first["frames"], first["pitch"] = parts.track(model, "track_r", circles, gear["wide"], 0.172, x, more=lying,
                                                      keep=lambda point: point.z < 0.09 and gear["wheels"][-1] - 0.1 < point.y < gear["wheels"][0] + 0.3)
        first["numbers"] = list(range(len(model.parts) - 4, len(model.parts)))
        whole, _ = parts.smooth_path([(0, y, z) for y, z in parts.belt(circles, 0.030)], 0.172)
        left = [Matrix(((1, 0, 0, x), (0, -d.y, d.z, q.y), (0, -d.z, -d.y, q.z), (0, 0, 0, 1))) for q, d in whole]
    else:
        first["frames"], first["pitch"] = parts.track(model, "track_r", circles, gear["wide"], 0.172, x)
        first["numbers"] = list(range(len(model.parts) - 4, len(model.parts)))
        left = first["frames"]
    for number in first["numbers"]:
        for place in left:
            model.copy(number, flip_x() @ place @ first["frames"][0].inverted(), "track_l")
    belt = model.facts["belts"]["track_r"]
    model.facts["belts"]["track_l"] = {**belt, "x": (-belt["x"][1], -belt["x"][0]), "lying": []}
    model.facts["link_metres"] = round(first["pitch"], 4)
    here = Vector((x, gear["wheels"][0], ground))
    wheel = parts.road_wheel(model, "hull", here, radius, gear["wheel_wide"])
    for number, y in enumerate(gear["wheels"]):
        spin = move(0, y - here.y, 0) @ move(*here) @ turn("X", 37 * number) @ move(*-here)
        for part in wheel:
            if number:
                model.copy(part, spin if not (torn and number == 3) else move(1.35, -1.9, -here.z + 0.30) @ move(*here) @ turn("Y", 78) @ move(*-here))
            model.copy(part, flip_x() @ spin)
    for part in parts.toothed_wheel(model, "hull", (x, back[0], back[1]), gear["teeth"][0], gear["wheel_wide"], gear["teeth"][1]):
        model.copy(part, flip_x())
    rim = front[2] - 0.002
    idler = placed(lathe([(-0.18, rim - 0.07), (-0.18, rim), (0.18, rim), (0.18, rim - 0.05), (0.12, rim - 0.10), (0.16, 0.10), (0.18, 0.0)], 16), move(x, front[0], front[1]) @ turn("Z", -90))
    model.copy(model.add("hull", idler, "paint", 0.7, 0), flip_x())
    return first


def spare_links(model, node, first, places):
    """Links of the track carried along as armour."""
    back = first["frames"][0].inverted()
    for place in places:
        for number in first["numbers"]:
            model.copy(number, place @ back, node)


def skirts(model, missing=(), bent=()):
    edges = [2.86, 2.02, 1.12, 0.20, -0.72, -1.64, -2.52, -3.20]
    for side in (1, -1):
        for k, (front, back) in enumerate(zip(edges, edges[1:])):
            if (side, k) in missing:
                continue
            heavy = k < 3
            thick, x = (0.055 if heavy else 0.022), 1.742
            low = 0.76 if k else 0.84
            y0, y1 = back + 0.012, front - 0.012
            outline = [(y0, low), (y1 - (0.16 if k == 0 else 0), low - (0.0 if k else 0.0)), (y1, low + (0.20 if k == 0 else 0)), (y1, 1.205), (y0, 1.205)]
            plate = side_profile(outline, x, x + thick)
            lean = turn("Y", 0)
            if (side, k) in bent:
                lean = move(x, (y0 + y1) / 2, 1.2) @ turn("Y", -9) @ turn("Z", 4) @ move(-x, -(y0 + y1) / 2, -1.2)
            mirror = flip_x() if side < 0 else Matrix.Identity(4)
            model.add("hull", placed(plate, mirror @ lean), "paint", 1.0, 0.009)
            flap = side_profile([(y0 + 0.01, low - 0.14), (y1 - (0.24 if k == 0 else 0.01), low - 0.14), (y1 - (0.14 if k == 0 else 0.01), low + 0.02), (y0 + 0.01, low + 0.02)], x + 0.002, x + 0.014)
            model.add("hull", placed(flap, mirror @ lean), "rubber", 0.8, 0)
            face = side * (x + thick)
            for z in (1.165, low + 0.045):
                model.bolts((face, y0 + 0.06, z), (face, y1 - (0.24 if k == 0 else 0.06), z), 4 if heavy else 5, (side, 0, 0), 0.016 if heavy else 0.012, 0.010)
            if not heavy:
                model.groove((face, (y0 + y1) / 2, low + 0.10), (face, (y0 + y1) / 2, 1.12), wide=0.012)
            for y in ((y0 * 0.75 + y1 * 0.25), (y0 * 0.25 + y1 * 0.75)):
                model.add("hull", placed(box(0.05, 0.10, 0.035, (side * (x + 0.02), y, 1.222)), Matrix.Identity(4)), "paint", 0.5, 0.005, far=False)


def hull(model, first, wreck=False):
    tub = [(-3.30, 0.62), (-3.02, 0.46), (2.55, 0.46), (3.38, 0.84), (3.44, 0.93), (2.16, DECK), (-3.38, DECK), (-3.41, 1.0)]
    model.add("hull", side_profile(tub, -1.10, 1.10), "paint", 1.0, 0.018)
    model.weld((-1.08, 3.44, 0.935), (1.08, 3.44, 0.935), wide=0.02, high=0.009)
    model.weld((-1.08, 2.16, DECK), (1.08, 2.16, DECK), wide=0.018)
    for side in (1, -1):
        model.weld((side * 1.09, -3.3, DECK), (side * 1.09, 2.16, DECK), (side * 1.09, 3.44, 0.94))
    # the plates over the tracks; in front they bend down, and years of trees and walls have dented them
    model.own_both("hull", lambda: top_profile([(1.09, -3.42), (1.775, -3.42), (1.775, 2.74), (1.09, 2.74)], GUARD + 0.004, GUARD + 0.030), "paint", 1.0, 0.007)
    for side, hits in ((1, ((1.62, 3.20, 0.17, 0.045), (1.25, 2.95, 0.15, -0.014))), (-1, ((1.74, 3.34, 0.20, 0.060), (1.40, 3.05, 0.22, 0.020), (1.15, 3.42, 0.12, -0.020)))):
        def dented(x, y, z):
            deep = sum(size * math.exp(-((x - a) ** 2 + (y - b) ** 2) / wide ** 2) for a, b, wide, size in hits)
            return (side * x, y - deep * 0.6, z - deep)
        line = [(2.70, 1.232), (2.90, 1.226), (3.06, 1.206), (3.20, 1.160), (3.31, 1.096), (3.40, 1.010), (3.45, 0.915), (3.47, 0.830)]
        rows = [[dented(1.09 + 0.685 * k / 6, y, z) for k in range(7)] for y, z in line]
        model.add("hull", parts.sheet(rows, 0.026), "paint", 1.1, 0.005, least=60)
        rim = [row[-1] for row in rows] + [rows[-1][k] for k in range(5, -1, -1)]
        model.add("hull", tube([(x + (0.006 * side if k < len(rows) else 0), y, z - 0.012) for k, (x, y, z) in enumerate(rim)], 0.019, 6), "paint", 0.8, 0)
        for k in (2, 4):
            model.add("hull", tube([(x, y, z + 0.004) for x, y, z in (row[k] for row in rows[1:])], 0.012, 4), "paint", 0.6, 0, far=False)
        model.add("hull", loft([[(side * 1.095, 2.72, 1.21), (side * 1.095, 3.20, 1.13), (side * 1.095, 3.36, 0.90), (side * 1.095, 2.90, 0.98)],
                                [(side * 1.115, 2.72, 1.21), (side * 1.115, 3.20, 1.13), (side * 1.115, 3.36, 0.90), (side * 1.115, 2.90, 0.98)]]), "paint", 0.6, 0.004)
        model.bolts((side * 1.13, 2.78, 1.232), (side * 1.70, 2.78, 1.232), 5, (0, 0, 1), 0.012)
    model.own_both("hull", lambda: side_profile([(3.452, 0.85), (3.476, 0.85), (3.462, 0.66), (3.440, 0.66)], 1.12, 1.75), "rubber", 0.7, 0)
    model.own_both("hull", lambda: side_profile([(-3.41, 1.20), (-3.435, 1.20), (-3.49, 0.72), (-3.470, 0.72)], 1.12, 1.75), "rubber", 0.7, 0)
    for side in (1, -1):
        for y in (2.5, 1.5, 0.5, -0.5, -1.5, -2.5, -3.2):
            model.bolts((side * 1.765, y, GUARD + 0.03), (side * 1.765, y + 0.25, GUARD + 0.03), 2, (0, 0, 1), 0.010)
    # boxes on them: other lengths left and right
    top = 1.445
    for y0, y1, front in ((0.98, 2.12, 0.30), (-0.10, 0.95, 0), (-1.28, -0.13, 0), (-2.18, -1.31, 0), (-3.34, -2.21, 0)):
        bin_box(model, "hull", (1.13, y0, GUARD + 0.03), (1.70, y1, top), out=(1, 0, 0), front=front)
        for y in (y0 + 0.18, y1 - front - 0.18):
            model.groove((1.12, y, top), (1.69, y, top), wide=0.010)
    for y0, y1, front in ((1.36, 2.12, 0.30), (0.22, 1.33, 0), (-1.02, 0.19, 0), (-3.34, -2.36, 0)):
        bin_box(model, "hull", (-1.70, y0, GUARD + 0.03), (-1.13, y1, top), out=(-1, 0, 0), front=front)
        for y in (y0 + 0.16, y1 - front - 0.16):
            model.groove((-1.69, y, top), (-1.14, y, top), wide=0.010)
    model.add("hull", placed(disc(0.085, 0.022, 12, 0.006), move(1.42, -2.75, top)), "paint", 0.8, 0)            # fuel caps
    model.add("hull", placed(disc(0.085, 0.022, 12, 0.006), move(-1.42, -0.42, top)), "paint", 0.8, 0)
    # the exhaust: a hot box with slats on the left
    model.add("hull", box(0.60, 1.28, 0.20, (-1.415, -1.69, GUARD + 0.13)), "bare", 1.0, 0.018)
    model.add("hull", box(0.02, 0.98, 0.115, (-1.718, -1.69, GUARD + 0.135)), "dark", 0.3, 0, far=False)
    slat = model.add("hull", placed(box(0.05, 0.98, 0.008), move(-1.735, -1.69, GUARD + 0.095) @ turn("Y", 38)), "bare", 0.7, 0)
    for k in range(1, 4):
        model.copy(slat, move(0, 0, 0.028 * k))
    model.bolts((-1.16, -2.28, GUARD + 0.23), (-1.16, -1.10, GUARD + 0.23), 6, (0, 0, 1))
    model.bolts((-1.67, -2.28, GUARD + 0.23), (-1.67, -1.10, GUARD + 0.23), 6, (0, 0, 1))
    model.soot((-1.55, -1.69, GUARD + 0.16), 0.55, 1.0, (1.0, 0.75, 1.0))
    model.soot((-1.75, -2.55, GUARD + 0.05), 0.75, 0.75, (1.6, 0.55, 1.0))
    # the front plate: added armour, tow hooks, lamps, a cable
    def glacis(x, up, lift=0.0):
        y = 3.40 + (2.20 - 3.40) * up
        return Vector((x, y, 0.945 + (y - 3.40) * (DECK - 0.93) / (2.16 - 3.44) + lift))
    normal = (0, 0.36, 0.93)
    for number, piece in enumerate(tiles([glacis(1.04, 0.10), glacis(-1.04, 0.10), glacis(-1.04, 0.56), glacis(1.04, 0.56)], 4, 1, 0.03)):
        model.add("hull", slab(piece, 0.05, 0.004, 0.012, normal), "paint", 1.0, 0.009)
        a, b, c, d = (Vector(corner) for corner in piece)
        for u in (0.14, 0.86):
            for v in (0.16, 0.84):
                spot = parts.patch(piece, u, v) + Vector(normal) * 0.055
                model.bolts(spot, spot, 1, normal, 0.020, 0.012)
    model.own_both("hull", lambda: placed(together(box(0.06, 0.20, 0.16, (0, 0.06, 0)), box(0.17, 0.05, 0.20, (0, -0.02, 0))), move(0.78, 3.42, 0.80)), "paint", 0.7, 0.012)
    eye = tube([(0.78, 3.50 + math.cos(a) * 0.055, 0.79 + math.sin(a) * 0.055) for a in (2 * math.pi * k / 8 for k in range(8))], 0.018, 5, closed=True)
    model.both("hull", eye, "track", 0.4, 0, far=False)
    cable = [(-0.78, 3.46, 0.86), (-0.80, 3.36, 1.03), (-0.88, 3.00, 1.16), (-0.90, 2.72, 1.27), (-0.70, 2.52, 1.33), (-0.30, 2.50, 1.34),
             (0.05, 2.56, 1.32), (0.10, 2.62, 1.30)]
    model.add("hull", tube(spline(cable, 3), 0.017, 5), "rope", 0.8, 0)
    for side in (1, -1):
        with model.at(move(side * 1.44, 2.92, 1.235)):                                                     # lamps with their guard
            model.add("hull", box(0.24, 0.10, 0.05, (0, -0.02, 0.01)), "paint", 0.5, 0.008, far=False)
            model.add("hull", placed(lathe([(-0.10, 0.03), (-0.06, 0.075), (0.045, 0.08), (0.05, 0.074)], 12), move(-0.02, 0, 0.115)), "paint", 0.7, 0)
            model.add("hull", placed(lathe([(0.046, 0.072), (0.052, 0.05), (0.056, 0.0)], 12), move(-0.02, 0, 0.115)), "lamp", 0.5, 0, far=False)
            for x in (-0.13, 0.12):
                model.add("hull", tube([(x, -0.12, 0.0), (x, -0.10, 0.20), (x, 0.06, 0.22), (x, 0.14, 0.12), (x, 0.13, -0.02)], 0.011, 4), "paint", 0.4, 0, far=False)
    # the driver's place: a raised seat for the hatch at the right
    model.add("hull", side_profile([(1.70, DECK - 0.02), (2.62, 1.235), (2.40, 1.415), (2.30, 1.455), (1.70, 1.455)], 0.14, 0.86), "paint", 1.0, 0.014)
    model.weld((0.13, 1.70, DECK), (0.13, 2.16, DECK), (0.13, 2.62, 1.24), (0.87, 2.62, 1.24), (0.87, 2.16, DECK), (0.87, 1.70, DECK))
    if wreck:
        model.add("hull", placed(disc(0.235, 0.004, 20), move(0.50, 1.98, 1.456)), "dark", 0.4, 0, far=False)
        model.add("hull", placed(disc(0.245, 0.035, 20, 0.012, 0.018), move(0.22, 1.98, 1.50) @ turn("Y", -112) @ move(0.245, 0, 0)), "paint", 1.0, 0)
    else:
        model.add("hull", placed(disc(0.245, 0.035, 20, 0.012, 0.018), move(0.50, 1.98, 1.455)), "paint", 1.0, 0)
        handle(model, "hull", (0.52, 1.92, 1.50), 0.14)
    model.add("hull", box(0.12, 0.10, 0.045, (0.24, 1.86, 1.47)), "paint", 0.6, 0.008, far=False)
    for x, face in ((0.30, 24), (0.50, 0), (0.70, -24)):
        parts.periscope(model, "hull", move(x, 2.28 - abs(x - 0.5) * 0.25, 1.450) @ turn("Z", face), 0.17, 0.085)
    for x, y, wide, long in ((-0.55, 1.90, 0.70, 0.36), (1.42, 0.42, 0.34, 0.80), (-1.42, 0.12, 0.34, 0.0), (1.42, -1.75, 0.36, 0.60), (-1.42, -2.85, 0.36, 0.70), (1.42, 1.35, 0.36, 0.44)):
        if long:
            model.pad((x, y, DECK + 0.02), wide, long)
    for x, y, radius, much in ((1.42, -2.75, 0.30, 1.0), (-1.42, -0.42, 0.26, 0.8), (0.0, -1.70, 0.30, 0.9), (0.72, -1.66, 0.22, 0.8), (-0.35, -2.50, 0.34, 0.6), (0.9, -3.3, 0.25, 0.5)):
        model.oil((x, y, DECK + 0.02), radius, much)
    for y in WHEELS:
        for side in (1, -1):
            model.oil((side * 1.66, y, 0.42), 0.16, 0.9)
    model.facts["ring"] = [RING[0], RING[1], RING[2], 1.30]
    engine_deck(model, wreck)
    stern(model, wreck)
    if wreck:
        return
    tools(model, top)
    cable = [(-1.02, -3.34, 1.36), (-1.05, -3.20, 1.47), (-1.075, -2.6, 1.475), (-1.06, -1.9, 1.475), (-1.085, -1.2, 1.475), (-1.06, -0.5, 1.475), (-1.075, 0.3, 1.47), (-1.06, 1.0, 1.465), (-1.04, 1.45, 1.455)]
    model.add("hull", tube(spline(cable, 2), 0.018, 5), "rope", 0.9, 0)
    for y, z in ((-3.36, 1.33), (1.52, 1.455)):
        loop = [(-1.03 + math.cos(a) * 0.05, y + math.sin(a) * 0.075, z) for a in (2 * math.pi * k / 8 for k in range(8))]
        model.add("hull", tube(loop, 0.016, 4, closed=True), "track", 0.4, 0, far=False)
    for y in (-2.9, -2.2, -1.55, -0.8, 0.0, 0.8):
        model.add("hull", box(0.085, 0.045, 0.045, (-1.07, y, 1.462)), "paint", 0.4, 0.005, far=False)


def spline(points, steps):
    """A soft line through points (Catmull-Rom)."""
    points = [Vector(point) for point in points]
    made = []
    for k in range(len(points) - 1):
        a, b, c, d = points[max(0, k - 1)], points[k], points[k + 1], points[min(len(points) - 1, k + 2)]
        for j in range(steps):
            t = j / steps
            made.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return made + [points[-1]]


def engine_deck(model, wreck=False):
    model.add("hull", top_profile([(-1.02, -3.34), (1.02, -3.34), (1.02, -1.62), (0.86, -1.50), (-0.86, -1.50), (-1.02, -1.62)], DECK - 0.01, 1.452), "paint", 1.0, 0.009)
    top = 1.452
    for x in (-0.51, 0.51):
        if wreck and x > 0:                                    # the cover is gone: one looks into the burnt engine
            model.add("hull", box(0.86, 0.66, 0.006, (x, -2.92, top + 0.003)), "dark", 0.4, 0)
            for k, (dx, dy, wide, long, tall) in enumerate(((-0.2, 0.1, 0.34, 0.40, 0.05), (0.18, 0.12, 0.20, 0.26, 0.09), (0.15, -0.18, 0.40, 0.12, 0.06))):
                model.add("hull", placed(box(wide, long, tall), move(x + dx, -2.92 + dy, top + 0.02) @ turn("Z", 11 * k) @ turn("X", 6)), "bare", 0.6, 0.012)
            model.add("hull", placed(box(0.88, 0.68, 0.035), move(x + 0.75, -3.35, top + 0.09) @ turn("Z", 28) @ turn("Y", 24)), "paint", 0.8, 0.008)
        else:
            grille(model, "hull", (x, -2.92, top), 0.90, 0.70, 10)
        grille(model, "hull", (x, -2.14, top), 0.90, 0.42, 6)
        handle(model, "hull", (x, -2.47, top), 0.18)
        model.groove((x - 0.46, -2.53, top), (x + 0.46, -2.53, top))
        model.groove((x - 0.46, -1.86, top), (x + 0.46, -1.86, top))
        model.bolts((x - 0.42, -1.82, top), (x + 0.42, -1.82, top), 6, (0, 0, 1))
        model.bolts((x - 0.42, -2.49, top), (x + 0.42, -2.49, top), 2, (0, 0, 1))
    model.groove((0, -3.32, top), (0, -1.52, top), wide=0.010)
    model.add("hull", placed(disc(0.10, 0.03, 14, 0.008), move(0.0, -1.70, top)), "paint", 0.8, 0, far=False)
    model.add("hull", placed(disc(0.07, 0.03, 12, 0.008), move(0.72, -1.66, top)), "paint", 0.7, 0, far=False)
    for x in (-0.94, 0.94):
        for y in (-3.26, -1.72):
            model.add("hull", tube([(x, y - 0.05, top - 0.01), (x, y - 0.03, top + 0.055), (x, y + 0.03, top + 0.055), (x, y + 0.05, top - 0.01)], 0.012, 4), "paint", 0.4, 0, far=False)


def stern(model, wreck=False):
    y = -3.41
    for x in (-0.52, 0.52):                                                                                 # louvres for the hot air
        model.add("hull", box(0.86, 0.05, 0.30, (x, y - 0.015, 1.20)), "paint", 0.9, 0.008)
        model.add("hull", box(0.76, 0.012, 0.22, (x, y - 0.043, 1.20)), "dark", 0.3, 0, far=False)
        slat = model.add("hull", placed(box(0.76, 0.05, 0.008), move(x, y - 0.055, 1.115) @ turn("X", 38)), "paint", 0.6, 0)
        for k in range(1, 5):
            model.copy(slat, move(0, 0, 0.043 * k))
    model.soot((0.0, y - 0.05, 1.25), 0.55, 0.55, (0.5, 1.0, 1.0))
    model.add("hull", together(box(0.30, 0.16, 0.10, (0, y - 0.06, 0.86)), box(0.12, 0.20, 0.16, (0, y - 0.10, 0.86))), "paint", 0.6, 0.012)
    for side in (1, -1):
        model.add("hull", placed(together(box(0.06, 0.16, 0.16, (0, -0.05, 0)), box(0.17, 0.05, 0.20)), move(side * 0.80, y + 0.02, 0.86)), "paint", 0.6, 0.012)
        model.add("hull", box(0.16, 0.07, 0.10, (side * 1.46, y - 0.01, 1.335)), "paint", 0.5, 0.010, far=False)
        model.add("hull", box(0.12, 0.012, 0.05, (side * 1.46, y - 0.05, 1.335)), "lamp", 0.4, 0, far=False)
    # two racks with canisters
    for x in (-0.98, 0.98):
        if not wreck:
            jerrycan(model, "hull", move(x, y - 0.15, 0.92))
        model.add("hull", tube([(x - 0.20, y, 0.92), (x - 0.20, y - 0.25, 0.92), (x + 0.20, y - 0.25, 0.92), (x + 0.20, y, 0.92)], 0.012, 4), "paint", 0.4, 0, far=False)
        model.add("hull", tube([(x - 0.20, y, 1.16), (x - 0.20, y - 0.25, 1.16), (x + 0.20, y - 0.25, 1.16), (x + 0.20, y, 1.16)], 0.012, 4), "paint", 0.4, 0, far=False)
    model.bolts((-1.0, y, 1.37), (1.0, y, 1.37), 12, (0, -1, 0))


def tools(model, top):
    """A shovel, a pick and an iron bar on the right boxes."""
    model.add("hull", tube([(1.26, -1.2, top + 0.035), (1.26, -0.22, top + 0.035)], 0.019, 6), "wood", 0.7, 0, far=False)
    model.add("hull", slab([(1.17, -0.24, top + 0.03), (1.35, -0.24, top + 0.03), (1.34, 0.02, top + 0.03), (1.18, 0.02, top + 0.03)], 0.010, 0, 0.01, (0, 0, 1)), "gunmetal", 0.7, 0, far=False)
    model.add("hull", tube([(1.52, -1.26, top + 0.03), (1.52, 0.30, top + 0.03)], 0.014, 5), "gunmetal", 0.6, 0, far=False)
    model.add("hull", tube([(1.40, 0.10, top + 0.035), (1.40, 0.88, top + 0.035)], 0.018, 6), "wood", 0.7, 0, far=False)
    model.add("hull", placed(box(0.34, 0.05, 0.04, (1.40, 0.86, top + 0.04)), Matrix.Identity(4)), "gunmetal", 0.6, 0.010, far=False)
    for x, ys in ((1.26, (-1.05, -0.45)), (1.52, (-1.05, -0.2)), (1.40, (0.25, 0.70))):
        for y in ys:
            model.add("hull", box(0.07, 0.035, 0.05, (x, y, top + 0.022)), "paint", 0.4, 0.004, far=False)


# -- the turret --------------------------------------------------------------------------------------

ROOF = [(0.47, 1.16, 0.70), (1.00, 0.66, 0.74), (1.20, -0.22, 0.80), (1.10, -1.30, 0.80), (0.98, -2.12, 0.77)]
WIDE = [(0.50, 1.50, 0.30), (1.32, 0.84, 0.32), (1.48, -0.25, 0.34), (1.32, -1.38, 0.40), (1.10, -2.22, 0.44)]
FOOT = [(0.50, 1.28, 0.05), (1.08, 0.72, 0.05), (1.20, -0.30, 0.05), (1.08, -1.24, 0.12), (0.98, -2.14, 0.26)]


def whole(half):
    return [Vector(point) for point in half] + [Vector((-x, y, z)) for x, y, z in reversed(half)]


def turret(model, wreck=False):
    model.add("turret", placed(disc(1.14, 0.075, 32), move(0, 0, -0.02)), "paint", 0.4, 0)
    body = loft([whole(FOOT), whole(WIDE), whole(ROOF)])
    model.add("turret", body, "paint", 1.0, 0.016)
    line = whole(ROOF)
    model.weld(*[point + Vector((0, 0, 0.002)) for point in line + line[:1]], wide=0.018, high=0.008)
    for side in (1, -1):
        def at(row, k):
            return Vector((side * row[k][0], row[k][1], row[k][2]))
        # the cheeks: two added wedges each, with air between them and the wall
        lift = Vector((side * 0.62, 0.78, 0.0)).normalized()
        a0, a1, r0, r1, f0, f1 = at(WIDE, 0), at(WIDE, 1), at(ROOF, 0), at(ROOF, 1), at(FOOT, 0), at(FOOT, 1)
        for u0, u1 in ((0.02, 0.49), (0.51, 0.98)):
            def ring(u):
                nose, top, low = a0.lerp(a1, u), r0.lerp(r1, u), f0.lerp(f1, u)
                return [top + lift * 0.03 + Vector((0, 0, 0.004)), nose + lift * 0.33 + Vector((0, 0, 0.03)), low + lift * 0.05 + Vector((0, 0, 0.05)), nose + lift * 0.03]
            model.add("turret", loft([ring(u0), ring(u1)]), "paint", 1.0, 0.012)
            for u in (u0 + 0.07, u1 - 0.07):
                for v in (0.2, 0.8):
                    top, _, _, _ = ring(u)
                    spot = ring(u)[0].lerp(ring(u)[1], v)
                    out = (ring(u)[1] - ring(u)[0]).cross(Vector((side * 0.62, 0.78, 0)).cross(Vector((0, 0, 1)))) * 1.0
                    out = out if out.z > 0 else -out
                    model.bolts(spot, spot, 1, out, 0.022, 0.012)
        # the side: three plates
        s0, s1, t0, t1 = at(WIDE, 1), at(WIDE, 2), at(ROOF, 1), at(ROOF, 2)
        for piece in tiles([s0, s1, t1, t0], 2, 1, 0.025):
            model.add("turret", slab(piece, 0.045, 0.02, 0.010, (side, 0, 0.3)), "paint", 1.0, 0.009)
            for u, v in ((0.12, 0.15), (0.88, 0.15), (0.88, 0.85), (0.12, 0.85)):
                spot = parts.patch(piece, u, v) + Vector((side, 0.05, 0.4)).normalized() * 0.066
                model.bolts(spot, spot, 1, (side, 0.0, 0.5), 0.020, 0.010)
        # boxes at the back of the side
        with model.at(move(side * 1.29, -0.92, 0.30) @ turn("Z", side * -8)):
            bin_box(model, "turret", (-0.13, -0.52, 0.0), (0.13, 0.52, 0.42), out=(side, 0, 0), latches=2)
            model.weld((side * 0.135, -0.5, 0.2), (side * 0.135, 0.5, 0.2), wide=0.010)
        # smoke throwers
        tube_shape = lathe([(-0.10, 0.030), (-0.09, 0.040), (0.12, 0.040), (0.125, 0.046), (0.15, 0.046), (0.15, 0.034), (0.06, 0.034), (0.06, 0.0)], 10)
        aim, number = None, None
        model.add("turret", placed(box(0.12, 0.44, 0.10), move(side * 1.45, 0.22, 0.52) @ turn("Z", side * -8)), "paint", 0.6, 0.010, far=False)
        for row in range(2):
            for k in range(3):
                place = move(side * (1.50 + 0.05 * row), 0.36 - 0.15 * k, 0.50 + 0.115 * row) @ turn("Z", side * -(28 + 14 * k)) @ turn("X", 22)
                if number is None:
                    number, aim = model.add("turret", placed(tube_shape, place), "paint", 0.7, 0), place
                else:
                    model.copy(number, place @ aim.inverted())
    roof(model, wreck)
    basket(model, wreck)
    if wreck:                                                    # where it was hit
        at = Vector((1.36, 0.20, 0.55))
        out = Vector((0.93, 0.05, 0.36)).normalized()
        place = Matrix.Translation(at + out * 0.05) @ out.to_track_quat("Z", "Y").to_matrix().to_4x4()
        model.add("turret", placed(lathe([(-0.02, 0.15), (0.035, 0.105), (0.03, 0.070), (-0.01, 0.060), (-0.01, 0.0)], 11), place @ turn("X", 90)), "bare", 1.0, 0)
        model.add("turret", placed(disc(0.062, 0.006, 11), place), "dark", 0.4, 0)
        model.soot(at, 0.45, 1.0)


def roof(model, wreck=False):
    z = 0.80
    hatch(model, "turret", (0.56, -0.32, z - 0.012), 0.40, 0.085, periscopes=8, facing=0, opened=105 if wreck else 0)
    hatch(model, "turret", (-0.52, -0.36, z - 0.012), 0.36, 0.06, facing=8, opened=172 if wreck else 0)
    for x, y, face in ((-0.52, 0.14, 0), (-0.94, -0.10, 60)):
        parts.periscope(model, "turret", move(x, y, z - 0.03) @ turn("Z", face), 0.18, 0.11)
    # the commander's sight, on a post that turns
    with model.at(move(0.16, 0.42, z - 0.045)):
        model.add("turret", disc(0.17, 0.10, 16, 0.012), "paint", 0.8, 0)
        model.ring_of_bolts((0, 0, 0.10), (0, 0, 1), 0.145, 12, 0.009)
        with model.at(turn("Z", 14)):
            model.add("turret", side_profile([(-0.15, 0.10), (0.14, 0.10), (0.16, 0.20), (0.13, 0.40), (-0.10, 0.40), (-0.15, 0.32)], -0.14, 0.14), "paint", 1.0, 0.016)
            model.add("turret", slab([(0.10, 0.152, 0.185), (-0.10, 0.152, 0.185), (-0.10, 0.142, 0.345), (0.10, 0.142, 0.345)], 0.008, 0, 0, (0, 1, 0)), "glass", 0.8, 0, far=False)
            model.add("turret", slab([(0.125, -0.10, 0.402), (-0.125, -0.10, 0.402), (-0.125, 0.18, 0.402), (0.125, 0.18, 0.402)], 0.012, 0, 0, (0, 0, 1)), "paint", 0.6, 0.004, far=False)
    # the gunner's sight in its armoured box
    with model.at(move(0.72, 0.50, z - 0.07) @ turn("Z", -4)):
        model.add("turret", side_profile([(-0.26, 0.0), (0.20, 0.0), (0.23, 0.05), (0.23, 0.24), (0.10, 0.26), (-0.26, 0.17)], -0.20, 0.20), "paint", 1.0, 0.014)
        model.add("turret", slab([(0.14, 0.226, 0.075), (-0.14, 0.226, 0.075), (-0.14, 0.226, 0.215), (0.14, 0.226, 0.215)], 0.010, 0, 0, (0, 1, 0)), "glass", 0.8, 0, far=False)
        for side in (-1, 1):
            model.add("turret", placed(box(0.015, 0.15, 0.17, (side * 0.17, 0.30, 0.145)), Matrix.Identity(4)), "paint", 0.6, 0.004, far=False)
        model.bolts((-0.16, -0.2, 0.19), (0.16, -0.2, 0.19), 4, (0, 0, 1))
    # plates that blow out over the ammunition
    for x in (-0.47, 0.47):
        corners = [(x + a * 0.40, -1.60 + b * 0.36, z - (0.004 if b > 0 else 0.018)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        model.add("turret", slab(corners, 0.026, 0, 0.004, (0, 0, 1)), "paint", 1.0, 0.007)
        for a in (-1, 1):
            model.bolts((x + a * 0.36, -1.92, z + 0.010), (x + a * 0.36, -1.28, z + 0.022), 6, (0, 0, 1))
            model.bolts((x - 0.24, -1.60 + a * 0.32, z + 0.016), (x + 0.24, -1.60 + a * 0.32, z + 0.016), 4, (0, 0, 1))
        handle(model, "turret", (x, -1.60, z + 0.016), 0.16)
    model.add("turret", placed(disc(0.13, 0.05, 14, 0.012, 0.045), move(0.02, -0.92, z - 0.005)), "paint", 0.8, 0)
    model.weld((-0.10, -1.14, z), (0.95, -1.14, z))
    model.weld((-1.0, -1.14, z), (-0.10, -1.14, z), (-0.10, 0.1, z), (-0.40, 0.75, z - 0.05))
    # aerials, wind sensor, eyes to lift the turret
    for x, y, high in ((-0.84, -2.00, 0.35 if wreck else 2.1), (0.86, -2.02, 0.2 if wreck else 1.5)):
        model.add("turret", placed(disc(0.055, 0.12, 8, 0.02), move(x, y, z - 0.03)), "dark", 0.5, 0, far=False)
        model.add("turret", tube([(x, y, z + 0.08), (x, y - 0.03, z + high * 0.5), (x + 0.02, y - 0.12, z + high)], 0.0085, 4), "dark", 0.3, 0, far="keep")
    model.add("turret", tube([(0.0, -2.02, z - 0.03), (0.0, -2.02, z + 0.38)], 0.014, 5), "paint", 0.4, 0, far="keep")
    model.add("turret", placed(disc(0.04, 0.07, 8, 0.01), move(0.0, -2.02, z + 0.38)), "dark", 0.4, 0, far=False)
    for x, y in ((0.40, 0.94), (-0.40, 0.94), (1.0, -1.05), (-1.0, -1.05)):
        height = z - 0.09 if y > 0.5 else z - 0.01
        model.add("turret", tube([(x, y - 0.06, height), (x, y - 0.035, height + 0.07), (x, y + 0.035, height + 0.07), (x, y + 0.06, height)], 0.014, 4), "paint", 0.4, 0, far=False)
    if wreck:
        model.soot((0.56, -0.32, z), 0.75, 1.0)
        model.soot((-0.52, -0.36, z), 0.70, 1.0)
        return
    machine_gun(model, "turret", move(-0.52, 0.10, z + 0.05) @ turn("Z", 7))
    for x, y, wide, long, face in ((0.02, -0.38, 0.22, 0.95, 0), (-0.60, -0.92, 0.62, 0.30, 0), (0.55, -0.90, 0.66, 0.24, 0), (-0.96, -0.62, 0.24, 0.62, -6), (0.10, 0.82, 0.62, 0.32, 0),
                                   (-0.66, 0.50, 0.36, 0.40, 40), (0.99, 0.12, 0.20, 0.50, -10), (-0.47, -1.60, 0.52, 0.46, 0), (0.47, -1.60, 0.52, 0.46, 0)):
        model.pad((x, y, z), wide, long, face)
    # wires to the sights, a box with rounds, a rolled mat, a helmet somebody left there
    wire = [(0.16, 0.26, z - 0.02), (0.13, 0.05, z + 0.010), (0.10, -0.30, z + 0.012), (0.06, -0.72, z + 0.012), (0.03, -0.80, z + 0.010)]
    model.add("turret", tube(spline(wire, 2), 0.013, 4), "dark", 0.4, 0, far=False)
    model.add("turret", tube(spline([(0.60, 0.26, z), (0.42, 0.14, z + 0.012), (0.12, 0.02, z + 0.012)], 2), 0.011, 4), "dark", 0.4, 0, far=False)
    model.add("turret", placed(box(0.17, 0.30, 0.19), move(-0.93, -0.62, z + 0.07) @ turn("Z", 21)), "gunmetal", 0.8, 0.010)
    model.add("turret", placed(box(0.05, 0.12, 0.02), move(-0.93, -0.62, z + 0.175) @ turn("Z", 21)), "gunmetal", 0.4, 0, far=False)
    roll(model, "turret", move(0.62, -1.10, z + 0.075) @ turn("Z", 6), 0.62, 0.075, 4, 2)
    model.add("turret", placed(lathe([(0.0, 0.135), (0.03, 0.128), (0.10, 0.098), (0.145, 0.045), (0.155, 0.0)], 10), move(-0.14, -1.06, z + 0.0) @ turn("X", 90)), "canvas", 0.7, 0, far=False)


def machine_gun(model, node, place):
    """On a ring mount, with its box of rounds."""
    with model.at(place):
        model.add(node, tube([(0, 0, 0), (0, 0, 0.17)], 0.026, 6), "paint", 0.5, 0, far=False)
        with model.at(move(0, 0, 0.215) @ turn("X", 3)):
            model.add(node, side_profile([(-0.36, -0.035), (0.16, -0.05), (0.16, 0.055), (-0.30, 0.055), (-0.36, 0.03)], -0.042, 0.042), "gunmetal", 0.8, 0.007)
            model.add(node, lathe([(0.16, 0.034), (0.40, 0.034), (0.41, 0.017), (1.00, 0.014), (1.00, 0.022), (1.09, 0.022), (1.09, 0.0)], 8), "gunmetal", 0.7, 0)
            model.add(node, tube([(0.05, -0.36, 0.0), (0.05, -0.44, -0.01), (-0.05, -0.44, -0.01), (-0.05, -0.36, 0.0)], 0.012, 4), "gunmetal", 0.4, 0, far=False)
            model.add(node, box(0.16, 0.28, 0.19, (-0.135, -0.02, -0.04)), "paint", 0.8, 0.010, far=False)
            model.add(node, slab([(-0.215, -0.16, 0.057), (-0.055, -0.16, 0.057), (-0.055, 0.12, 0.057), (-0.215, 0.12, 0.057)], 0.010, 0, 0, (0, 0, 1)), "paint", 0.5, 0.003, far=False)
            model.add(node, slab([(0.20, 0.10, -0.12), (0.20, 0.10, 0.14), (0.06, 0.12, 0.14), (0.06, 0.12, -0.12)], 0.010, 0, 0, (0, 1, 0)), "paint", 0.6, 0.003, far=False)


def basket(model, wreck=False):
    """The frame behind the turret with what a crew carries along."""
    low, high, front, back, wide = 0.30, 0.68, -2.20, -2.62, 1.06
    for z in (low, (low + high) / 2, high):
        model.add("turret", tube([(-wide, front, z), (-wide - 0.02, back + 0.05, z), (-wide + 0.05, back, z), (wide - 0.05, back, z), (wide + 0.02, back + 0.05, z), (wide, front, z)],
                                 0.014, 5), "paint", 0.5, 0, far="keep")
    post = model.add("turret", tube([(-wide + 0.06, back, low), (-wide + 0.06, back, high)], 0.012, 4), "paint", 0.4, 0, far="keep")
    for k in range(1, 8):
        model.copy(post, move((2 * wide - 0.12) * k / 7, 0, 0))
    model.add("turret", top_profile([(-wide, back), (wide, back), (wide, front), (-wide, front)], low - 0.01, low), "paint", 0.4, 0)
    if wreck:
        bundle(model, "turret", move(-0.30, -2.41, low), (1.1, 0.34, 0.20), 9)
        return
    roll(model, "turret", move(-0.33, -2.41, low + 0.19) @ turn("Z", 1.5), 1.30, 0.165, 3)
    roll(model, "turret", move(-0.42, -2.36, low + 0.43) @ turn("Z", -2), 0.95, 0.10, 8, 2)
    bundle(model, "turret", move(0.55, -2.41, low), (0.46, 0.38, 0.42), 5)
    model.add("turret", box(0.26, 0.34, 0.24, (0.90, -2.40, low + 0.13)), "wood", 0.9, 0.006)
    model.add("turret", placed(box(0.24, 0.30, 0.16), move(0.89, -2.41, low + 0.335) @ turn("Z", 9)), "paint", 0.8, 0.010)


def gun(model):
    model.add("gun", side_profile([(-0.30, -0.25), (0.34, -0.24), (0.56, -0.12), (0.58, 0.12), (0.34, 0.25), (-0.30, 0.27)], -0.42, 0.42), "paint", 1.0, 0.030, 2)
    model.add("gun", side_profile([(0.52, -0.17), (0.74, -0.15), (0.74, 0.15), (0.52, 0.17)], -0.20, 0.20), "paint", 1.0, 0.030, 2)
    model.bolts((-0.34, 0.45, 0.185), (0.34, 0.45, 0.185), 5, (0, 0.55, 0.8), 0.018, 0.012)
    sleeve = [(0.70, 0.150), (0.92, 0.140), (0.93, 0.118)]
    for start, end, radius in ((0.93, 1.62, 0.118), (1.66, 2.36, 0.112)):
        sleeve += [(start + 0.01, radius), (end - 0.03, radius - 0.004), (end - 0.028, radius + 0.008), (end + 0.012, radius + 0.008), (end + 0.014, radius - 0.006)]
    sleeve += [(2.42, 0.108), (2.52, 0.152), (3.02, 0.152), (3.14, 0.104), (3.18, 0.100), (4.02, 0.094), (4.022, 0.103), (4.06, 0.103), (4.062, 0.092),
               (4.90, 0.086), (4.902, 0.098), (5.06, 0.098), (5.065, 0.090), (5.065, 0.062), (4.80, 0.060), (4.80, 0.0)]
    model.add("gun", lathe(sleeve, 16), "paint", 1.2, 0)
    model.add("gun", box(0.06, 0.12, 0.055, (0, 4.98, 0.115)), "paint", 0.5, 0.008, far=False)
    model.add("gun", placed(lathe([(0.45, 0.034), (0.66, 0.034), (0.66, 0.020), (0.56, 0.018), (0.56, 0.0)], 10), move(-0.29, 0, 0.03)), "gunmetal", 0.6, 0, far=False)
    model.soot((0, 5.06, 0), 0.26, 0.9)
    model.facts["muzzle"] = [0.0, 5.065, 0.0]                                                                  # from the trunnion


def build(wreck=False):
    model = parts.Model("wreck" if wreck else "tank")
    model.exact = "machine"
    first = running_gear(model, torn=wreck)
    if not wreck:
        hull(model, first)
        skirts(model, missing=((-1, 6),), bent=((1, 5),))
        spare_links(model, "hull", first, [move(-1.42, 0.36 + 0.180 * k, 1.499) for k in range(5)])
        with model.at(move(*RING)):
            turret(model)
            with model.at(move(*TRUNNION)):
                gun(model)
        model.pivots = {"turret": RING, "gun": tuple(Vector(RING) + Vector(TRUNNION))}
        return model
    # burnt out: the hull lies lower on broken springs, the turret was lifted by its ammunition and fell back askew
    model.facts.pop("muzzle", None)
    with model.at(move(0, 0, -0.10) @ turn("Y", 1.8)):
        hull(model, first, True)
        skirts(model, missing=((1, 1), (1, 3), (1, 4), (-1, 0), (-1, 3), (-1, 5), (-1, 6)), bent=((1, 2), (1, 5), (-1, 2)))
        with model.at(move(0.42, -0.62, DECK + 0.16) @ turn("Z", 27) @ turn("X", -6) @ turn("Y", 7)):
            turret(model, True)
            with model.at(move(*TRUNNION) @ turn("X", -5)):
                gun(model)
    model.facts.pop("muzzle", None)
    for x, y, face, tilt, wide, long in ((2.35, 0.9, 20, 4, 0.52, 0.88), (-2.6, 1.9, -35, 7, 0.52, 0.86), (-2.45, -2.6, 70, -5, 0.50, 0.84), (2.9, -3.4, 10, 9, 0.30, 0.40)):
        model.add("hull", placed(box(wide, long, 0.024), move(x, y, 0.05) @ turn("Z", face) @ turn("Y", tilt)), "paint", 0.8, 0.007)
    for y in (-2.0, 0.0, 1.8):
        model.soot((0, y, DECK), 1.1, 0.7)
    model.pivots = {}
    return model
