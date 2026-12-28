"""A military truck on six wheels with its engine in front, after no real maker's design: with a canvas cover, or open.

Every wheel is a node of its own, so that a game can turn it and steer with the front ones. See parts.py for the words.
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector

import parts
from parts import box, flip_x, handle, lathe, loft, move, placed, sheet, side_profile, slab, together, tube, turn
from tank import jerrycan, roll

RADIUS, WIDE, TRACK = 0.60, 0.37, 0.99                                # of a wheel; how far its middle is from the middle of the truck
AXLES = {"f": 2.42, "m": -1.42, "r": -2.78}
FRAME, FLOOR = 0.98, 1.36                                              # upper side of the frame, floor of the bed
BED = (-3.88, -0.40)                                                   # its back and its front
HALF = 1.24
SIDE = 0.64                                                             # how high the walls of the bed are


def wheel(model, node, at, detail=True):
    """A tyre with lugs, a deep steel rim, hub and nuts; the outer side is +x. Returns the parts."""
    r, w = RADIUS, WIDE
    place = move(*at) @ turn("Z", -90)
    tyre = lathe([(-w * 0.36, r * 0.60), (-w * 0.46, r * 0.68), (-w * 0.50, r * 0.80), (-w * 0.47, r * 0.92), (-w * 0.40, r * 0.955), (0, r * 0.968),
                  (w * 0.40, r * 0.955), (w * 0.47, r * 0.92), (w * 0.50, r * 0.80), (w * 0.46, r * 0.68), (w * 0.36, r * 0.60)], 24, lids=False)
    numbers = [model.add(node, placed(tyre, place), "rubber", 1.0, 0)]
    lugs = []
    for k in range(20):                                                  # coarse blocks, left and right in turn
        for side in (-1, 1):
            a = 360 * (k + (0.5 if side > 0 else 0)) / 20
            lug = loft([[(side * w * 0.03, -0.036, r * 0.93), (side * w * 0.46, -0.050, r * 0.90), (side * w * 0.46, 0.030, r * 0.90), (side * w * 0.03, 0.030, r * 0.93)],
                        [(side * w * 0.04, -0.026, r * 1.0), (side * w * 0.43, -0.040, r * 0.985), (side * w * 0.43, 0.018, r * 0.985), (side * w * 0.04, 0.020, r * 1.0)]])
            lugs.append(placed(lug, turn("X", a)))
    numbers.append(model.add(node, placed(together(*lugs), move(*at)), "rubber", 0.9, 0, far=False))
    dish = lathe([(w * 0.36, r * 0.60), (w * 0.40, r * 0.625), (w * 0.42, r * 0.60), (w * 0.30, r * 0.555), (w * 0.10, r * 0.53), (w * 0.02, r * 0.44), (w * 0.05, r * 0.36),
                  (w * 0.24, r * 0.27), (w * 0.27, r * 0.19), (w * 0.50, r * 0.165), (w * 0.53, r * 0.13), (w * 0.53, 0.0)], 20, lids=False)
    numbers.append(model.add(node, placed(dish, place), "paint", 1.0, 0))
    numbers.append(model.add(node, placed(lathe([(-w * 0.30, 0.0), (-w * 0.36, r * 0.60)], 12, lids=False), place), "dark", 0.3, 0, far="less"))
    x, y, z = at
    model.ring_of_bolts((x + w * 0.255, y, z), (1, 0, 0), r * 0.225, 10, 0.019, 0.020)
    model.ring_of_bolts((x + w * 0.03, y, z), (1, 0, 0), r * 0.485, 8, 0.013, 0.010)
    model.ring_of_bolts((x + w * 0.53, y, z), (1, 0, 0), r * 0.10, 6, 0.010, 0.008)
    return numbers


def wheels(model):
    first = Vector((TRACK, AXLES["f"], RADIUS))
    numbers = wheel(model, "wheel_fr", first)
    for number, (row, y) in enumerate(AXLES.items()):
        for side in ("r", "l"):
            node = f"wheel_{row}{side}"
            here = Vector((TRACK if side == "r" else -TRACK, y, RADIUS))
            model.pivots[node] = tuple(here)
            if node == "wheel_fr":
                continue
            spin = turn("X", 47 * number + (20 if side == "l" else 0))
            place = move(*here) @ (flip_x() if side == "l" else Matrix.Identity(4)) @ spin @ move(*-first)
            for part in numbers:
                model.copy(part, place, node)
    return numbers, first


def underneath(model):
    for side in (1, -1):
        model.add("hull", side_profile([(-3.80, 0.80), (3.10, 0.80), (3.38, 0.86), (3.38, FRAME), (-3.80, FRAME)], side * 0.44 - 0.04, side * 0.44 + 0.04), "paint", 0.6, 0.008)
    for y in (-3.70, -2.1, -0.45, 1.3, 3.20):
        model.add("hull", box(0.82, 0.10, 0.12, (0, y, 0.90)), "paint", 0.4, 0, far=False)
    for row, y in AXLES.items():
        model.add("hull", placed(lathe([(-TRACK + 0.12, 0.075), (-0.30, 0.080), (-0.20, 0.19), (0.02, 0.215), (0.20, 0.19), (0.30, 0.080), (TRACK - 0.12, 0.075)], 12), move(0, y, RADIUS) @ turn("Z", -90)), "paint", 0.6, 0)
        for side in (1, -1):
            if row == "f":
                for k in range(4):
                    model.add("hull", box(0.09, 1.30 - 0.26 * k, 0.022, (side * 0.56, y, 0.70 + 0.026 * k)), "dark", 0.4, 0, far=False)
            else:
                model.add("hull", box(0.10, 0.16, 0.28, (side * 0.56, y, 0.80)), "dark", 0.4, 0.006, far=False)
        if row != "f":
            model.add("hull", placed(lathe([(-0.16, 0.0), (-0.16, 0.10), (0.16, 0.10), (0.16, 0.0)], 8), move(0, y + 0.25, RADIUS + 0.05)), "dark", 0.3, 0, far=False)
    for side in (1, -1):                                                   # the springs of the two rear axles, thickest in the middle
        for k in range(5):
            model.add("hull", box(0.10, 1.50 - 0.24 * k, 0.026, (side * 0.56, (AXLES["m"] + AXLES["r"]) / 2, 0.74 + 0.030 * k)), "dark", 0.4, 0, far=False)
    model.add("hull", tube([(0, 1.6, 0.86), (0.02, 0.5, 0.80), (0, AXLES["m"] + 0.40, 0.68)], 0.045, 7), "dark", 0.3, 0, far=False)
    model.add("hull", box(0.62, 1.20, 0.42, (0, 2.0, 0.92)), "dark", 0.3, 0.02, far=False)                   # engine and gears from below
    # fuel on the right, air bottles and the exhaust on the left
    tank_ = placed(lathe([(-0.52, 0.0), (-0.52, 0.225), (-0.50, 0.245), (0.50, 0.245), (0.52, 0.225), (0.52, 0.0)], 18), move(0.86, 0.38, 0.86))
    model.add("hull", tank_, "paint", 0.9, 0)
    for y in (0.08, 0.68):
        model.add("hull", placed(lathe([(-0.025, 0.252), (0.025, 0.252)], 18), move(0.86, y, 0.86)), "dark", 0.5, 0, far=False)
    model.add("hull", placed(lathe([(0, 0.05), (0.04, 0.05), (0.04, 0.0)], 10), move(0.86, 0.55, 1.09) @ turn("X", 90)), "gunmetal", 0.4, 0, far=False)
    for z in (0.72, 0.98):
        model.add("hull", placed(lathe([(-0.44, 0.0), (-0.42, 0.10), (0.42, 0.10), (0.44, 0.0)], 10), move(-0.92, 0.36, z)), "paint", 0.7, 0)
    parts.bin_box(model, "hull", (0.68, -0.98, 0.66), (1.16, -0.30, 1.16), out=(1, 0, 0), weight=0.9)
    model.add("hull", tube([(-0.55, 1.45, 0.80), (-0.86, 1.05, 0.70), (-0.90, -0.10, 0.70), (-1.02, -0.36, 0.70)], 0.045, 7), "gunmetal", 0.5, 0, far=False)
    model.add("hull", placed(lathe([(-0.30, 0.05), (-0.27, 0.105), (0.27, 0.105), (0.30, 0.05)], 12), move(-0.90, -0.50, 0.72)), "gunmetal", 0.6, 0, far=False)


def nose(model):
    """Bonnet, grille, wings, lamps, bumper."""
    def section(y, wide, high, low=1.10):
        return [(wide, y, low), (wide, y, high - 0.26), (wide - 0.05, y, high - 0.11), (wide - 0.20, y, high - 0.03), (0, y, high),
                (-wide + 0.20, y, high - 0.03), (-wide + 0.05, y, high - 0.11), (-wide, y, high - 0.26), (-wide, y, low)]
    model.add("hull", loft([section(1.52, 0.74, 1.95), section(2.35, 0.68, 1.90), section(3.02, 0.60, 1.81), section(3.09, 0.57, 1.76)]), "paint", 1.0, 0.010)
    model.groove((0, 1.54, 1.952), (0, 3.02, 1.815), wide=0.012)
    for side in (1, -1):
        for k in range(8):                                                 # louvres
            y = 1.82 + 0.105 * k
            x = 0.735 - 0.065 * (y - 1.52) / 0.83 - 0.004
            model.add("hull", placed(box(0.030, 0.012, 0.26), move(side * (x + 0.004), y, 1.42) @ turn("Z", side * -38)), "paint", 0.6, 0, far=False)
        model.groove((side * 0.742, 1.56, 1.66), (side * 0.605, 3.0, 1.54), wide=0.012)
        for y in (1.75, 2.75):
            handle(model, "hull", (side * (0.745 - 0.09 * (y - 1.52)), y, 1.60), 0.10, (side, 0, 0), (0, 1, 0), 0.03, 0.007)
    y = 3.095
    model.add("hull", box(1.00, 0.012, 0.52, (0, y + 0.004, 1.42)), "dark", 0.5, 0)
    frame = together(box(1.12, 0.045, 0.055, (0, y + 0.014, 1.70)), box(1.12, 0.045, 0.055, (0, y + 0.014, 1.14)), box(0.055, 0.045, 0.505, (0.53, y + 0.014, 1.42)), box(0.055, 0.045, 0.505, (-0.53, y + 0.014, 1.42)))
    model.add("hull", frame, "paint", 0.9, 0.006)
    for k in range(9):
        model.add("hull", box(0.034, 0.026, 0.515, ((k - 4) * 0.108, y + 0.018, 1.42)), "paint", 0.7, 0, far="less")
    for side in (1, -1):                                                   # wings over the front wheels
        line = [(1.50, 0.98), (1.56, 1.26), (1.76, 1.375), (2.92, 1.36), (3.16, 1.27), (3.23, 1.05)]
        rows = [[(side * x, a, b - (0.012 if x > 1.1 else 0)) for a, b in line] for x in (0.56, 0.90, 1.19, 1.23)]
        model.add("hull", sheet(rows, 0.022), "paint", 1.0, 0.004)
        model.add("hull", side_profile([(1.50, 1.0), (1.56, 1.25), (1.76, 1.355), (2.92, 1.34), (3.14, 1.25), (3.20, 1.05), (2.95, 1.05), (2.85, 1.19), (1.90, 1.21), (1.72, 1.12)], side * 0.60 - 0.01, side * 0.60 + 0.01), "paint", 0.6, 0, far="less")
        lamp = move(side * 0.88, 3.185, 1.17)
        model.add("hull", placed(lathe([(-0.10, 0.06), (-0.06, 0.115), (0.02, 0.125), (0.035, 0.115)], 16), lamp), "paint", 0.7, 0)
        model.add("hull", placed(lathe([(0.022, 0.112), (0.045, 0.06), (0.050, 0.0)], 16), lamp), "lamp", 1.2, 0)
        for x in (-0.055, 0.055):
            model.add("hull", tube([(side * 0.88 + x, 3.20, 1.03), (side * 0.88 + x, 3.27, 1.08), (side * 0.88 + x, 3.27, 1.26), (side * 0.88 + x, 3.20, 1.31)], 0.007, 4), "paint", 0.4, 0, far=False)
        model.add("hull", placed(lathe([(0, 0.035), (0.05, 0.035), (0.065, 0.0)], 10), move(side * 1.08, 3.10, 1.33) @ turn("X", 60)), "lamp", 0.6, 0, far=False)
        model.add("hull", tube([(side * 0.36, 3.46, 0.88), (side * 0.36, 3.58, 0.90), (side * 0.36, 3.60, 0.98), (side * 0.36, 3.50, 1.0)], 0.020, 6), "gunmetal", 0.5, 0, far=False)
    model.add("hull", loft([[(-1.20, 3.36, 0.76), (1.20, 3.36, 0.76), (1.20, 3.36, 1.0), (-1.20, 3.36, 1.0)], [(-1.12, 3.50, 0.78), (1.12, 3.50, 0.78), (1.12, 3.50, 0.98), (-1.12, 3.50, 0.98)]]), "paint", 1.0, 0.012)
    model.bolts((-1.0, 3.50, 0.88), (-0.55, 3.50, 0.88), 3, (0, 1, 0), 0.018)
    model.bolts((0.55, 3.50, 0.88), (1.0, 3.50, 0.88), 3, (0, 1, 0), 0.018)


def cab(model):
    back, front, belt, top = 0.18, 1.56, 1.92, 2.62
    side_ = [(back, 1.06), (1.50, 1.06), (front, 1.22), (front, belt), (1.36, 2.50), (1.27, 2.585), (1.05, top), (0.45, top), (back + 0.03, 2.55), (back, 2.45)]
    model.add("hull", side_profile(side_, -1.02, 1.02), "paint", 1.0, 0.035, 2)
    lean = Vector((0, 0.58, 0.20)).normalized()                          # the way the windscreen looks
    def screen(x, up):
        return Vector((x, front + (1.36 - front) * up, belt + (2.50 - belt) * up))
    for side in (1, -1):
        a, b = (0.055, 0.90) if side > 0 else (-0.90, -0.055)
        corners = [screen(a, 0.12), screen(b, 0.12), screen(b, 0.88), screen(a, 0.88)]
        model.add("hull", slab(corners, 0.006, 0.003, 0, lean), "glass", 1.2, 0)
        for (p, q) in zip(corners, corners[1:] + corners[:1]):
            model.add("hull", tube([p + lean * 0.006, q + lean * 0.006], 0.013, 4), "rubber", 0.4, 0, far=False)
        model.add("hull", tube([screen(side * 0.40, 0.08) + lean * 0.03, screen(side * 0.62, 0.66) + lean * 0.022], 0.007, 4), "dark", 0.3, 0, far=False)      # wiper
        out = side * 1.022
        glass = [(out, 0.48, 1.98), (out, 1.30, 1.98), (out, 1.18, 2.43), (out, 0.48, 2.43)]
        model.add("hull", slab(glass, 0.006, 0.002, 0, (side, 0, 0)), "glass", 1.1, 0)
        for p, q in zip(glass, glass[1:] + glass[:1]):
            model.add("hull", tube([p, q], 0.012, 4), "rubber", 0.4, 0, far=False)
        for path in (((out, 0.36, 1.10), (out, 0.36, 2.50)), ((out, 0.36, 2.50), (out, 1.24, 2.50)), ((out, 1.24, 2.50), (out, 1.44, 1.94)), ((out, 1.44, 1.94), (out, 1.44, 1.10)), ((out, 0.36, 1.10), (out, 1.44, 1.10))):
            model.groove(*path, wide=0.014, deep=0.012)
        model.groove((out, 0.46, 1.86), (out, 1.40, 1.86), wide=0.020, deep=-0.006)
        handle(model, "hull", (out, 0.52, 1.72), 0.13, (side, 0, 0), (0, 1, 0), 0.035, 0.009)
        for z in (1.25, 1.80):
            model.add("hull", box(0.03, 0.05, 0.10, (side * 1.035, 1.47, z)), "paint", 0.4, 0.004, far=False)
        for z, off in ((0.62, 0.02), (0.88, 0.0)):                          # steps
            model.add("hull", box(0.24, 0.50, 0.03, (side * (1.02 + off), 1.04, z)), "paint", 0.7, 0.004)
        for y in (0.82, 1.26):
            model.add("hull", box(0.02, 0.03, 0.50, (side * 1.03, y, 0.84)), "paint", 0.3, 0, far=False)
        arm = [(side * 1.02, 1.42, 2.20), (side * 1.30, 1.56, 2.24), (side * 1.30, 1.56, 1.86), (side * 1.02, 1.48, 1.84)]
        model.add("hull", tube(arm, 0.010, 4), "dark", 0.3, 0, far=False)
        model.add("hull", placed(box(0.17, 0.03, 0.30), move(side * 1.31, 1.555, 2.05) @ turn("Z", side * -14)), "dark", 0.6, 0.008, far="less")
        model.add("hull", placed(box(0.145, 0.004, 0.265), move(side * 1.31, 1.538, 2.05) @ turn("Z", side * -14)), "glass", 0.5, 0, far=False)
    model.add("hull", slab([(-0.42, back - 0.001, 2.08), (0.42, back - 0.001, 2.08), (0.42, back - 0.001, 2.40), (-0.42, back - 0.001, 2.40)], 0.006, 0.002, 0, (0, -1, 0)), "glass", 0.6, 0, far=False)
    for path in (((-0.95, 0.44, top), (-0.95, 1.05, top)), ((0.95, 0.44, top), (0.95, 1.05, top)), ((-0.35, 0.60, top), (0.35, 0.60, top)), ((-0.35, 1.0, top), (0.35, 1.0, top)), ((-0.35, 0.60, top), (-0.35, 1.0, top)), ((0.35, 0.60, top), (0.35, 1.0, top))):
        model.groove(*path, wide=0.014, deep=0.010)
    for x in (-0.62, -0.31, 0.0, 0.31, 0.62):                              # small lamps over the windscreen
        if abs(x) != 0.31:
            model.add("hull", placed(lathe([(0, 0.032), (0.04, 0.030), (0.05, 0.0)], 9), move(x, 1.24, 2.585) @ turn("X", 18)), "lamp", 0.4, 0, far=False)
    model.add("hull", tube([(-0.92, 0.32, 2.58), (-0.94, 0.30, 3.05), (-0.90, 0.24, 3.75)], 0.009, 4), "dark", 0.3, 0, far="keep")
    # air filter with its pipe at the corner of the cab
    model.add("hull", tube([(1.13, 1.62, 1.40), (1.13, 1.62, 2.62)], 0.050, 9), "paint", 0.7, 0)
    model.add("hull", placed(lathe([(2.60, 0.09), (2.62, 0.115), (2.74, 0.115), (2.80, 0.0)], 12), move(1.13, 1.62, 0) @ turn("X", 90)), "paint", 0.7, 0)


def spare(model, numbers, first):
    """The spare wheel stands behind the cab."""
    place = move(-0.28, -0.12, 1.66) @ turn("Z", -90) @ move(*-first)
    for number in numbers:
        model.copy(number, place, "hull")
    model.add("hull", box(1.5, 0.10, 0.08, (0, -0.12, 1.02)), "paint", 0.5, 0.008, far="less")
    for x in (-0.95, 0.40):
        model.add("hull", tube([(x, -0.12, 1.0), (x, -0.12, 2.20)], 0.022, 5), "paint", 0.4, 0, far=False)
    model.add("hull", tube([(-0.95, -0.12, 2.20), (0.40, -0.12, 2.20)], 0.022, 5), "paint", 0.4, 0, far=False)
    jerrycan(model, "hull", move(0.62, -0.10, 1.04) @ turn("Z", 90))
    jerrycan(model, "hull", move(0.86, -0.10, 1.04) @ turn("Z", 90))


def bed(model, inside):
    back, front = BED
    long, middle = front - back, (front + back) / 2
    for y in [back + 0.12 + (long - 0.24) * k / 5 for k in range(6)]:
        model.add("hull", box(2 * HALF - 0.10, 0.08, 0.13, (0, y, FLOOR - 0.14)), "paint", 0.5, 0, far=False)
    for side in (1, -1):
        model.add("hull", box(0.09, long - 0.05, 0.30, (side * 0.44, middle, FLOOR - 0.22)), "paint", 0.4, 0.006, far=False)
    if inside:
        for k in range(9):
            wide = (2 * HALF - 0.10) / 9
            model.add("hull", box(wide - 0.012, long - 0.05, 0.035, (-HALF + 0.05 + wide * (k + 0.5), middle, FLOOR - 0.030)), "wood", 0.8, 0.003, far="less")
        model.add("hull", box(2 * HALF - 0.08, long - 0.04, 0.02, (0, middle, FLOOR - 0.060)), "dark", 0.3, 0)
    else:
        model.add("hull", box(2 * HALF - 0.08, long - 0.04, 0.06, (0, middle, FLOOR - 0.04)), "wood", 0.4, 0.004)
    model.add("hull", box(2 * HALF + 0.02, 0.05, 0.15, (0, back - 0.015, FLOOR - 0.05)), "paint", 0.6, 0.006)
    count = 4
    for side in (1, -1):                                                   # drop sides, ribs outside
        x = side * (HALF - 0.012)
        for k in range(2):
            y0, y1 = back + 0.03 + long / 2 * k, back + long / 2 * (k + 1) - 0.03
            model.add("hull", box(0.032, y1 - y0, SIDE, (x, (y0 + y1) / 2, FLOOR + SIDE / 2)), "paint", 1.0, 0.004)
            for z in (0.045, SIDE / 2, SIDE - 0.03):
                model.add("hull", box(0.035, y1 - y0 - 0.02, 0.045, (side * (HALF + 0.018), (y0 + y1) / 2, FLOOR + z)), "paint", 0.7, 0.006, far="less")
            for j in range(count):
                y = y0 + 0.08 + (y1 - y0 - 0.16) * j / (count - 1)
                model.add("hull", box(0.040, 0.055, SIDE - 0.02, (side * (HALF + 0.022), y, FLOOR + SIDE / 2)), "paint", 0.6, 0.006, far="less")
                model.bolts((side * (HALF + 0.043), y, FLOOR + 0.10), (side * (HALF + 0.043), y, FLOOR + SIDE - 0.12), 3, (side, 0, 0), 0.011)
            for y in (y0 + 0.02, y1 - 0.02):
                model.add("hull", box(0.05, 0.045, 0.10, (side * (HALF + 0.03), y, FLOOR + SIDE - 0.10)), "gunmetal", 0.4, 0.004, far=False)
    model.add("hull", box(2 * HALF - 0.06, 0.035, SIDE + 0.12, (0, front - 0.02, FLOOR + SIDE / 2 + 0.06)), "paint", 0.9, 0.005)
    tail = back + 0.015
    model.add("hull", box(2 * HALF - 0.07, 0.035, SIDE, (0, tail, FLOOR + SIDE / 2)), "paint", 1.0, 0.005)
    for z in (0.045, SIDE - 0.035):
        model.add("hull", box(2 * HALF - 0.12, 0.035, 0.045, (0, tail - 0.030, FLOOR + z)), "paint", 0.6, 0.006, far="less")
    for k in range(5):
        x = (k - 2) * 0.55
        model.add("hull", box(0.055, 0.040, SIDE - 0.04, (x, tail - 0.034, FLOOR + SIDE / 2)), "paint", 0.6, 0.006, far="less")
        model.bolts((x, tail - 0.055, FLOOR + 0.12), (x, tail - 0.055, FLOOR + SIDE - 0.14), 2, (0, -1, 0), 0.012)
    for side in (1, -1):
        model.add("hull", tube([(side * 1.16, tail - 0.05, FLOOR + SIDE - 0.05), (side * 1.20, tail - 0.075, FLOOR + 0.30), (side * 1.18, tail - 0.05, FLOOR + 0.02)], 0.010, 4), "gunmetal", 0.3, 0, far=False)
        model.add("hull", box(0.22, 0.06, 0.12, (side * 0.92, back - 0.02, 1.02)), "dark", 0.4, 0.008, far=False)
        model.add("hull", box(0.13, 0.012, 0.075, (side * 0.93, back - 0.055, 1.02)), "lamp", 0.5, 0, far=False)
        model.add("hull", tube([(side * 0.30, back - 0.02, 1.02), (side * 0.30, back - 0.02, 0.62), (side * 0.70, back - 0.02, 0.62), (side * 0.70, back - 0.02, 1.02)], 0.018, 5), "paint", 0.4, 0, far=False)
        flap = sheet([[(side * 0.78, AXLES["r"] - 0.74, 1.18), (side * 0.78, AXLES["r"] - 0.78, 0.42)], [(side * 1.20, AXLES["r"] - 0.74, 1.18), (side * 1.20, AXLES["r"] - 0.78, 0.42)]], 0.012)
        model.add("hull", flap, "rubber", 0.6, 0)
        for y in (AXLES["m"] + 0.66, AXLES["r"] - 0.70):                   # splash guards on brackets
            model.add("hull", box(0.42, 0.03, 0.05, (side * 1.0, y, 1.18)), "paint", 0.3, 0, far=False)
    model.add("hull", box(0.16, 0.14, 0.16, (0, back - 0.05, 0.90)), "gunmetal", 0.5, 0.02, far=False)
    # tools on the left side below the bed
    parts.bin_box(model, "hull", (-1.18, -0.98 + 0.02, 0.80), (-0.74, -0.42, 1.16), out=(-1, 0, 0), weight=0.8)


def hoop_line(y, sag=0.0, wide=0.0):
    """The line of the canvas across the truck at y, from the left lower edge over the roof to the right lower edge."""
    low, high = FLOOR + SIDE * 0.62, FLOOR + 1.72
    half = HALF + 0.055 + wide
    return [(-half, y, low), (-half + 0.004, y, low + 0.55), (-half + 0.015 - sag * 0.8, y, high - 0.38), (-half + 0.10 - sag * 0.4, y, high - 0.13), (-half + 0.34, y, high - 0.02 - sag * 0.6), (-0.42, y, high + 0.035 - sag),
            (0, y, high + 0.050 - sag), (0.42, y, high + 0.035 - sag), (half - 0.34, y, high - 0.02 - sag * 0.6), (half - 0.10 + sag * 0.4, y, high - 0.13), (half - 0.015 + sag * 0.8, y, high - 0.38), (half - 0.004, y, low + 0.55), (half, y, low)]


def canvas(model):
    """A cover over five hoops: it sags between them, hangs over the side walls and is tied down."""
    back, front = BED[0] + 0.02, BED[1] - 0.01
    luck, rows, hoops = random.Random(8), [], 5
    for k in range((hoops - 1) * 4 + 1):
        part = k / ((hoops - 1) * 4)
        y, between = back + (front - back) * part, math.sin(math.pi * (k % 4) / 4)
        ring = hoop_line(y, 0.055 * between, 0.0)
        row = []
        for j, (x, y_, z) in enumerate(ring):
            fold = 0.016 * math.sin(k * 2.4 + j * 1.3) * (1 if j not in (0, 12) else 1.6) + luck.uniform(-0.006, 0.006)
            row.append((x + math.copysign(fold, x) * (abs(x) > 0.9), y_, z + (fold if abs(x) <= 0.9 else 0) + (0.030 * math.sin(k * 1.7) if j in (0, 12) else 0)))
        rows.append(row)
    model.add("hull", sheet(rows, 0.016), "canvas", 1.0, 0, far="less")
    # closed in front, half open behind: a flap rolled up under the roof
    for y, side in ((front - 0.005, 1), (back + 0.03, -1)):
        line = hoop_line(y)
        shape = bmesh.new()
        if side > 0:
            shape.faces.new([shape.verts.new((x * 0.985, y, z - 0.01)) for x, _, z in line])
            model.add("hull", shape, "canvas", 0.5, 0)
        else:
            low, high = FLOOR + SIDE * 0.95, FLOOR + 1.72
            for part in (-1, 1):                                            # two curtains, gathered to the sides
                rows = []
                for u in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
                    x0 = part * (HALF + 0.035 - 0.60 * u)
                    rows.append([(x0 + part * 0.05 * math.sin(v * 5 + u * 3) - part * 0.18 * (1 - v) * u * -1, y + 0.02 + 0.045 * math.sin(u * 15 + v * 1.5), low + (high - 0.14 - low) * v - (0.27 * (1 - u) ** 3 if v == 1 else 0)) for v in (0.0, 0.3, 0.6, 1.0)])
                model.add("hull", sheet(rows, 0.012), "canvas", 0.8, 0, far="less")
            model.add("hull", placed(box(2 * HALF - 0.1, 0.01, 1.35), move(0, back + 0.42, FLOOR + 0.98)), "dark", 0.3, 0)
    roll(model, "hull", move(0, back - 0.02, FLOOR + 1.58), 2.1, 0.075, 3, 4)
    for side in (1, -1):                                                   # ropes from the edge to hooks on the bed
        for k in range(9):
            y = back + 0.15 + (front - back - 0.30) * k / 8
            low = FLOOR + SIDE * 0.62
            model.add("hull", tube([(side * (HALF + 0.066), y, low + 0.05), (side * (HALF + 0.070), y + 0.10, FLOOR + 0.10)], 0.006, 3), "dark", 0.2, 0, far=False)


def hoops(model):
    """The open truck: benches along the sides, bare hoops folded away, a few things in the bed."""
    back, front = BED
    for side in (1, -1):
        for k in range(3):
            model.add("hull", box(0.115, front - back - 0.30, 0.030, (side * (HALF - 0.12 - 0.135 * k), (back + front) / 2, FLOOR + 0.46)), "wood", 1.0, 0.004, far="less")
        for k in range(5):
            y = back + 0.25 + (front - back - 0.5) * k / 4
            model.add("hull", tube([(side * (HALF - 0.45), y, FLOOR), (side * (HALF - 0.45), y, FLOOR + 0.44), (side * (HALF - 0.05), y, FLOOR + 0.44)], 0.016, 4), "paint", 0.4, 0, far=False)
        for z in (SIDE + 0.16, SIDE + 0.34):                               # a rail above the wall
            model.add("hull", box(0.028, front - back - 0.08, 0.085, (side * (HALF - 0.012), (back + front) / 2, FLOOR + z)), "wood", 1.0, 0.004)
        for k in range(5):
            y = back + 0.08 + (front - back - 0.16) * k / 4
            model.add("hull", box(0.022, 0.06, SIDE + 0.42, (side * (HALF - 0.038), y, FLOOR + (SIDE + 0.42) / 2)), "paint", 0.5, 0.004, far="less")
    roll(model, "hull", move(0, front - 0.20, FLOOR + 0.15), 1.9, 0.13, 5, 4)
    from tank import bundle
    bundle(model, "hull", move(-0.35, front - 0.85, FLOOR) @ turn("Z", 12), (0.9, 0.7, 0.42), 4)
    luck = random.Random(6)
    for x, y, z, a in ((0.42, -1.05, 0, 4), (0.40, -1.62, 0, -7), (0.44, -1.32, 0.31, 12)):   # crates
        with model.at(move(x, y, FLOOR + z) @ turn("Z", a)):
            model.add("hull", box(0.78, 0.40, 0.30, (0, 0, 0.15)), "wood", 1.0, 0.006)
            for u in (-0.30, 0.30):
                model.add("hull", box(0.06, 0.43, 0.32, (u, 0, 0.155)), "wood", 0.6, 0.004, far=False)
            for v in (-1, 1):
                model.groove((-0.38, v * 0.201, 0.15), (0.38, v * 0.201, 0.15), wide=0.010)
            handle(model, "hull", (0.395, 0, 0.18), 0.14, (1, 0, 0), (0, 1, 0), 0.03, 0.009)
    jerrycan(model, "hull", move(-0.62, -3.55, FLOOR) @ turn("Z", 8))
    jerrycan(model, "hull", move(-0.60, -3.33, FLOOR) @ turn("Z", -3))


def truck(cover=True):
    model = parts.Model("truck")
    model.exact = "machine"
    numbers, first = wheels(model)
    underneath(model)
    nose(model)
    cab(model)
    spare(model, numbers, first)
    bed(model, not cover)
    if cover:
        canvas(model)
    else:
        hoops(model)
    share = {f"wheel_{row}{side}": 0.036 for row in AXLES for side in "rl"}
    model.facts.update(far_share={"hull": 1 - sum(share.values()), **share}, bake={"open": 1.6, "cavity": 0.14, "round": 0.018, "floor": True})
    return model


DESIGNS = {"canvas": lambda: truck(), "open": lambda: truck(False)}
