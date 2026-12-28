"""Walls of stones laid without mortar, for fields and compounds from the desert to the north. Every stone is a real one.

A piece is 3 m long along x and stands on z = 0; a corner has two arms of 1.5 m. "turret" is the snow on it, as in village.py.
The yard walls are taller than a man, of rough blocks as thick as the wall, with an uneven top: how a compound in the desert is
closed off. They come whole, worn down, broken through, as a low rest, as a corner and with a gate.
"""
import math
import random

import bmesh

import parts
from parts import box, move, placed, tube, turn
from village import clipped, drift, rough, steps

BAKE = {"open": 1.2, "cavity": 0.10, "round": 0.012, "floor": True}
HIGH, HALF = 1.15, 0.27


def stone(luck, wide, deep, high):
    """A block with broken corners: the hull around fourteen points."""
    shape = bmesh.new()
    for u in (-1, 1):
        for v in (-1, 1):
            for w in (-1, 1):
                much = [luck.uniform(0.70, 0.98) for _ in range(3)]
                shape.verts.new((u * wide / 2 * much[0], v * deep / 2 * much[1], w * high / 2 * much[2]))
    for axis in range(3):
        for side in (-1, 1):
            spot = [luck.uniform(-0.18, 0.18) * size for size in (wide, deep, high)]
            spot[axis] = side * (wide, deep, high)[axis] / 2 * luck.uniform(0.94, 1.04)
            shape.verts.new(spot)
    made = bmesh.ops.convex_hull(shape, input=shape.verts)
    inside = [thing for thing in made["geom_interior"] + made["geom_unused"] if isinstance(thing, bmesh.types.BMVert)]
    bmesh.ops.delete(shape, geom=list(set(inside)), context="VERTS")
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    return shape


def laid(model, long, seed, top=lambda x: HIGH, start=None, caps=True):
    """Courses of stones on both faces, a dark core, flat stones on top. top(x): how high it still stands."""
    luck = random.Random(seed)
    start = -long / 2 if start is None else start
    end, level = start + long, -0.10
    while level < HIGH - 0.05:
        course = luck.uniform(0.15, 0.24)
        half = HALF - 0.075 * max(0, level) / HIGH
        for side in (-1, 1):
            x = start - luck.uniform(0, 0.02)
            while x < end - 0.07:
                wide = min(luck.uniform(0.20, 0.46), end - x)
                wide = end - x if end - x - wide < 0.14 else wide
                middle, deep = x + wide / 2, luck.uniform(0.23, 0.30)
                x += wide
                if level + course * 0.6 > top(middle):
                    continue
                spot = move(middle, side * (half - deep / 2 + luck.uniform(-0.015, 0.020)), level + course / 2) @ turn("Z", luck.uniform(-5, 5)) @ turn("Y", luck.uniform(-4, 4)) @ turn("X", luck.uniform(-5, 5))
                model.add("hull", placed(stone(luck, wide * 1.05, deep, course * 1.10), spot), "track", 1.0, 0, block=((wide * 0.97, deep, course * 0.97), spot))
        level += course * 0.97
    steps = max(1, round(long / 0.3))
    for k in range(steps):
        x = start + long * (k + 0.5) / steps
        high = min(top(x - 0.1), top(x + 0.1), HIGH) - 0.12
        if high > 0.12:
            model.add("hull", box(long / steps, HALF * 1.05, high + 0.1, (x, 0, high / 2 - 0.05)), "track", 0.25, 0)
    x = start
    while caps and x < end - 0.08:
        wide = min(luck.uniform(0.26, 0.48), end - x)
        wide = end - x if end - x - wide < 0.16 else wide
        middle, high = x + wide / 2, luck.uniform(0.09, 0.14)
        x += wide
        if top(middle) < HIGH - 0.03:
            continue
        spot = move(middle, luck.uniform(-0.02, 0.02), HIGH + high / 2 - 0.01) @ turn("Z", luck.uniform(-6, 6)) @ turn("Y", luck.uniform(-4, 4))
        deep = 2 * HALF + luck.uniform(-0.10, 0.04)
        model.add("hull", placed(stone(luck, wide * 1.04, deep, high), spot), "track", 1.1, 0, block=((wide * 1.04, deep, high), spot))
        size, upon = (wide * 1.06, deep * 0.90, 0.11), spot @ move(0, 0, high / 2 + 0.030)
        model.add("turret", placed(stone(luck, *size), upon), "canvas", 0.4, 0, block=(size, upon))


def strewn(model, spots, seed, count):
    """Stones that fell down: (x, y, radius)."""
    luck = random.Random(seed)
    for _ in range(count):
        x, y, wide = luck.choice(spots)
        away, angle, size = wide * luck.random() ** 0.6, luck.uniform(0, 6.3), luck.uniform(0.14, 0.34)
        spot = move(x + away * math.cos(angle), y + away * math.sin(angle), size * 0.22 + 0.25 * max(0, 0.6 - away / wide)) @ turn("Z", luck.uniform(0, 360)) @ turn("X", luck.uniform(-30, 30)) @ turn("Y", luck.uniform(-30, 30))
        model.add("hull", placed(stone(luck, size * 1.3, size, size * 0.7), spot), "track", 0.9, 0, far=False, block=((size * 1.3, size, size * 0.7), spot) if size > 0.20 else None)


TALL, THICK = 1.95, 0.40


def block(luck, wide, deep, high, least=0.82):
    """A block of mud brick or roughly cut stone: edges worn round, faces uneven."""
    shape = bmesh.new()
    for u in (-1, 1):
        for v in (-1, 1):
            for w in (-1, 1):
                much = [luck.uniform(least, 0.99) for _ in range(3)]
                shape.verts.new((u * wide / 2 * much[0], v * deep / 2 * much[1], w * high / 2 * much[2]))
    for axis, sides in ((0, (-1, 1)), (1, (-1, 1)), (2, (1,))):
        for side in sides:
            for _ in range(2 if axis == 1 else 1):
                spot = [luck.uniform(-0.28, 0.28) * size for size in (wide, deep, high)]
                spot[axis] = side * (wide, deep, high)[axis] / 2 * luck.uniform(0.97, 1.05)
                shape.verts.new(spot)
    made = bmesh.ops.convex_hull(shape, input=shape.verts)
    inside = [thing for thing in made["geom_interior"] + made["geom_unused"] if isinstance(thing, bmesh.types.BMVert)]
    bmesh.ops.delete(shape, geom=list(set(inside)), context="VERTS")
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    return shape


def built(model, start, end, seed, top, bottom=-0.12, whole=(True, True)):
    """Courses of blocks from start to end along x. top(x): how high it stands there; the last blocks lie loose and uneven."""
    luck, level, number = random.Random(seed), bottom, 0
    ledge = []                                                                # (x, z, width) of what lies uppermost
    while level < TALL - 0.08:
        course = luck.uniform(0.160, 0.215)
        x, number = start, number + 1
        first = True
        while x < end - 0.06:
            wide = min(luck.uniform(0.24, 0.46) * (0.55 if first and number % 2 else 1), end - x)
            wide = end - x if end - x - wide < 0.17 else wide
            middle, first = x + wide / 2, False
            x += wide
            if level + course * 0.75 > min(top(middle - wide * 0.42), top(middle), top(middle + wide * 0.42)):
                continue
            loose = 1.0 if level + course * 1.6 > top(middle) else 0.0
            deep = THICK + luck.uniform(-0.055, 0.035)
            spot = move(middle + luck.uniform(-0.01, 0.01), luck.uniform(-0.018, 0.018) * (1 + 2 * loose), level + course / 2) @ turn("Z", luck.uniform(-2.2, 2.2) * (1 + 3 * loose)) @ turn("Y", luck.uniform(-1.6, 1.6) * (1 + loose)) @ turn("X", luck.uniform(-2, 2))
            model.add("hull", placed(block(luck, wide * 1.015, deep, course * 1.04), spot), "track", 1.0, 0, block=((wide * 1.015, deep, course * 1.04), spot))
            if loose:
                ledge.append((middle, level + course, wide, spot, course))
        level += course
    steps_ = max(1, round((end - start) / 0.25))
    for k in range(steps_):                                                    # mortar between the blocks
        x = start + (end - start) * (k + 0.5) / steps_
        high = min(top(x - 0.12), top(x + 0.12), TALL) - 0.20
        if high > 0.1:
            model.add("hull", box((end - start) / steps_ + 0.002, THICK * 0.66, high + 0.1, (x + (0.03 if k == 0 else -0.03 if k == steps_ - 1 else 0), 0, high / 2 - 0.05)), "track", 0.25, 0)
    return ledge


def tumbled(model, spots, seed, count):
    """Blocks and lumps of them that fell down: (x, y, radius)."""
    luck = random.Random(seed)
    for number in range(count):
        x, y, wide = luck.choice(spots)
        away, angle, size = wide * 1.25 * luck.random() ** 0.75, luck.uniform(0, 6.3), 0.09 + 0.27 * luck.random() ** 1.7
        spot = move(x + away * math.cos(angle), y + away * math.sin(angle), size * 0.20 + 0.22 * max(0, 0.55 - away / wide)) @ turn("Z", luck.uniform(0, 360)) @ turn("X", luck.uniform(-26, 26)) @ turn("Y", luck.uniform(-26, 26))
        sides = (size * 1.2, size * 0.95, size * 0.66) if size > 0.20 else (size * 1.25, size * 0.95, size * 0.62)
        lump = block(luck, *sides, 0.60) if size > 0.20 else stone(luck, *sides)
        model.add("hull", placed(lump, spot), "track", 0.9, 0, far=False, block=(sides, spot) if size > 0.17 else None)


def heap(model, middle, wide, long, high, seed):
    """Dust and crumbs under what fell."""
    x0, y0 = middle
    tall = lambda x, y: high * math.exp(-(((x - x0) / wide) ** 2 + ((y - y0) / long) ** 2)) * (1 + 0.8 * rough(x, y, seed, 0.6)) + 0.04 * rough(x, y, seed + 1, 0.25) - 0.045
    shape = clipped(steps(x0 - 2.2 * wide, x0 + 2.2 * wide, 0.19), steps(y0 - 2.0 * long, y0 + 2.0 * long, 0.19), tall, lambda x, y, layer: (x, y, tall(x, y) - 0.01), "border", 0.3)
    if len(shape.faces):
        model.facts.setdefault("rubble", []).append(model.add("hull", shape, "track", 0.8, 0, far="less"))


def yard(shape="straight", seed=1):
    model = parts.Model("yard-wall")
    model.exact = True
    ragged = lambda x, s=seed: 0.16 * rough(x, 1, s, 0.75) + 0.10 * rough(x, 2, s, 0.28)
    if shape == "corner":
        built(model, -THICK / 2, 1.5, seed, lambda x: TALL + ragged(x) - 0.10 * max(0, x - 0.6))
        with model.at(turn("Z", 90)):
            built(model, THICK / 2 + 0.01, 1.5, seed + 1, lambda x: TALL + ragged(x, seed + 1) - 0.36 * max(0, x - 0.4))
        tumbled(model, [(0.7, 0.6, 0.35), (0.9, -0.5, 0.3)], seed, 9)
    elif shape == "gate":
        for a, b, s in ((-1.5, -0.72, seed), (0.72, 1.5, seed + 3)):
            built(model, a, b, s, lambda x, s=s: TALL + 0.12 + 0.6 * ragged(x, s))
        for k, z in enumerate((2.06, 2.075)):                                  # two beams over the way, blocks on them
            model.add("hull", placed(box(2.15, 0.16, 0.15), move(0.02 * k, -0.10 + 0.20 * k, z) @ turn("X", 3 - 5 * k) @ turn("Y", 0.6)), "wood", 1.0, 0.012)
        luck = random.Random(seed)
        x = -0.98
        while x < 0.95:
            wide = luck.uniform(0.30, 0.50)
            if luck.random() < 0.86:
                shape_, spot = block(luck, wide, THICK - 0.03, 0.19), move(x + wide / 2, 0, 2.245) @ turn("Z", luck.uniform(-4, 4)) @ turn("Y", luck.uniform(-3, 3))
                model.add("hull", placed(shape_, spot), "track", 1.0, 0, block=((wide, THICK - 0.03, 0.19), spot))
            x += wide
        for side, angle in ((-1, 74), (1, -16)):                               # two leaves of planks, one open
            with model.at(move(side * 0.70, 0.04, 0.06) @ turn("Z", angle if side < 0 else angle)):
                for k in range(4):
                    model.add("hull", box(0.158, 0.028, luck.uniform(1.80, 1.86), (-side * (0.085 + 0.165 * k), 0, 0.94)), "wood", 1.0, 0.004)
                for z in (0.35, 1.52):
                    model.add("hull", box(0.64, 0.030, 0.10, (-side * 0.335, 0.029, z)), "wood", 0.8, 0.004)
                model.add("hull", placed(box(1.24, 0.026, 0.09), move(-side * 0.335, 0.029, 0.935) @ turn("Y", 62 * side)), "wood", 0.7, 0.004, far=False)
                for z in (0.35, 1.52):
                    model.add("hull", box(0.34, 0.010, 0.035, (-side * 0.17, 0.049, z)), "dark", 0.4, 0, far=False)
        tumbled(model, [(-1.2, 0.5, 0.3), (1.2, -0.45, 0.35)], seed, 6)
    else:
        if shape == "worn":
            top = lambda x: TALL + 0.05 - 0.52 * max(0, x + 0.7) + 0.9 * ragged(x)
            spots, many = [(0.9, 0.6, 0.6), (1.1, -0.5, 0.5)], 26
        elif shape == "breach":
            top = lambda x: TALL + 0.05 + 0.8 * ragged(x) - 1.75 * math.exp(-(abs(x - 0.15) / 0.80) ** 3.2)
            spots, many = [(0.15, 0.70, 0.75), (0.2, -0.60, 0.70), (0.1, 0.05, 0.45)], 70
            heap(model, (0.15, 0.10), 0.80, 0.80, 0.34, seed + 9)
            with model.at(move(0.45, 0.85, 0.16) @ turn("Z", 24) @ turn("X", 7)):
                model.add("hull", placed(tube([(-1.25, 0, 0), (-0.2, 0.03, 0.02), (1.15, 0, 0)], 0.065, 8), turn("Y", -5)), "wood", 1.0, 0, far="less")
        elif shape == "low":
            top = lambda x: 0.46 + 0.34 * rough(x, 4, seed, 0.9) + 0.18 * rough(x, 5, seed, 0.3)
            spots, many = [(-0.8, 0.5, 0.5), (0.6, -0.55, 0.6), (1.1, 0.4, 0.4)], 34
        else:
            top = lambda x: TALL + 1.1 * ragged(x)
            spots, many = [(-0.9, 0.5, 0.35), (0.9, -0.5, 0.3)], 11
        built(model, -1.5, 1.5, seed, top)
        tumbled(model, spots, seed, many)
    model.facts.update(bake={**BAKE, "open": 1.6, "round": 0.045}, boards=[], names={"hull": "wall"})
    return model


def piece(shape="straight", seed=1):
    model = parts.Model("stone-wall")
    model.exact = True
    if shape == "corner":
        laid(model, 1.5 - HALF, seed, start=HALF)
        with model.at(turn("Z", 90)):
            laid(model, 1.5 + HALF, seed + 1, start=-HALF)
        lines = [((0, -HALF), (1.5, -HALF)), ((1.5, HALF), (HALF, HALF)), ((HALF, HALF), (HALF, 1.5)), ((-HALF, 1.5), (-HALF, -HALF))]
    else:
        if shape == "breach":
            laid(model, 3.0, seed, lambda x: HIGH + 0.2 - 1.15 * math.exp(-((x - 0.1) / 0.72) ** 4) - 0.12 * abs(rough(x, 1, seed, 0.3)))
            strewn(model, [(0.1, -0.75, 0.75), (0.1, 0.75, 0.85), (0.1, 0.1, 0.4)], seed, 46)
        elif shape == "end":
            laid(model, 3.0, seed, lambda x: HIGH + 0.1 - 1.25 * max(0, (x + 0.35) / 1.85) ** 1.2 + 0.10 * rough(x, 2, seed, 0.3))
            strewn(model, [(1.2, -0.5, 0.6), (1.35, 0.5, 0.6), (1.5, 0, 0.5)], seed, 26)
        else:
            laid(model, 3.0, seed)
        lines = [((-1.5, -HALF), (1.5, -HALF)), ((1.5, HALF), (-1.5, HALF))]
    for number, (a, b) in enumerate(lines):
        drift(model, [a, b], seed + 50 + number, 0.20, 0.55, ends="same")
    model.facts.update(bake=BAKE, boards=[], far_share={"hull": 0.85, "turret": 0.15}, names={"hull": "wall", "turret": "snow"})
    return model


DESIGNS = {"straight": lambda: piece(seed=1), "second": lambda: piece(seed=7), "breach": lambda: piece("breach", 3), "end": lambda: piece("end", 4), "corner": lambda: piece("corner", 5),
           "yard": lambda: yard(seed=21), "yard-second": lambda: yard(seed=27), "yard-worn": lambda: yard("worn", 23), "yard-breach": lambda: yard("breach", 24), "yard-low": lambda: yard("low", 25),
           "yard-corner": lambda: yard("corner", 26), "yard-gate": lambda: yard("gate", 29)}
