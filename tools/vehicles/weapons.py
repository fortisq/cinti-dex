"""Hand weapons and a helmet of our own: after no real maker's design, without names or marks.

x right, y towards the muzzle, z up, metres. A weapon's origin is where the right fist closes; the left hand holds 0.255 m
further ahead and 0.045 m up, and the butt is 0.305 m behind (server/weapon_hold.py asks for that). The helmet's origin
is the head joint of a MakeHuman person.
"""
import math

from mathutils import Matrix, Vector

import parts
from parts import box, disc, lathe, loft, move, placed, side_profile, slab, top_profile, tube, turn

BORE = 0.060
SMALL = {"open": 0.22, "cavity": 0.018, "round": 0.0016, "floor": False}      # how far light is looked for, how wide an edge wears


def ring(wide, high, cut=0.35, y=0.0, x=0.0, z=0.0):
    """A block's outline with cut corners, across the barrel."""
    a, b = wide / 2, high / 2
    c = min(a, b) * cut
    return [(x + u, y, z + v) for u, v in ((-a + c, -b), (a - c, -b), (a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c))]


def bar(rows, z, x=0.0, cut=0.35):
    """A bar along the barrel through outlines (y, width, height[, up])."""
    return loft([ring(row[1], row[2], cut, row[0], x, z + (row[3] if len(row) > 3 else 0)) for row in rows])


def stem(path, sizes, cut=0.55):
    """A grip or a magazine: outlines (long, wide) square to a path in the middle plane."""
    rings = []
    for k, (y, z) in enumerate(path):
        before, after = path[max(k - 1, 0)], path[min(k + 1, len(path) - 1)]
        way = Vector((0, after[0] - before[0], after[1] - before[1])).normalized()
        ahead = Vector((0, -way.z, way.y))
        long, wide = sizes[min(k, len(sizes) - 1)]
        a, b = long / 2, wide / 2
        c = min(a, b) * cut
        rings.append([tuple(Vector((v, y, z)) + ahead * u) for u, v in ((-a, -b + c), (-a + c, -b), (a - c, -b), (a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c))])
    return loft(rings)


def rail(model, start, end, z, x=0.0, wide=0.021, pitch=0.0125):
    model.add("hull", box(wide * 0.72, end - start, 0.006, (x, (start + end) / 2, z - 0.001)), "gunmetal", 0.8, 0)
    count = int((end - start) / pitch)
    first = model.add("hull", bar([(-0.0036, wide, 0.0052), (0.0036, wide, 0.0052)], 0, cut=0.55), "gunmetal", 0.8, 0, far=False)
    model.parts[first]["shape"].transform(Matrix.Translation((x, start + pitch / 2, z + 0.0045)))
    for k in range(1, count):
        model.copy(first, move(0, k * pitch, 0))


def guard(model, back, front, low, z):
    """Trigger guard and trigger."""
    model.add("hull", tube([(0, back, z), (0, back + 0.006, low + 0.004), (0, back + 0.014, low), (0, front - 0.012, low), (0, front - 0.002, low + 0.006), (0, front, z)], 0.0028, 5), "gunmetal", 0.7, 0)
    model.add("hull", tube([(0, back + 0.030, z), (0, back + 0.031, z - 0.012), (0, back + 0.036, z - 0.022)], 0.0030, 5), "gunmetal", 0.6, 0, far=False)


def slots(model, y0, y1, x, z, count, out, wide=0.0065):
    """Long holes in a handguard, dark inside."""
    pitch = (y1 - y0) / count
    for k in range(count):
        a, b = y0 + pitch * (k + 0.14), y0 + pitch * (k + 0.86)
        model.groove((x, a, z), (x, b, z), wide=wide / 2, deep=0.0028)


def bolts(model, *spots, x=0.013, radius=0.0032):
    for y, z in spots:
        for side in (1, -1):
            model.bolts((side * x, y, z), (side * x, y, z), 1, (side, 0, 0), radius, 0.0007)


def optic(model, y, z, long, radius, bell=1.25):
    """A sight with a tube, on two rings."""
    model.add("hull", placed(lathe([(-long / 2, radius * 0.80), (-long / 2, radius * 1.10), (-long * 0.36, radius * 1.10), (-long * 0.26, radius * 0.86), (long * 0.12, radius * 0.86), (long * 0.26, radius * bell),
                                    (long / 2, radius * bell), (long / 2, radius * bell * 0.86), (long * 0.46, radius * bell * 0.84)], 16), move(0, y, z)), "dark", 1.0, 0)
    model.add("hull", placed(lathe([(long * 0.455, radius * bell * 0.86), (long * 0.462, 0.0)], 16), move(0, y, z)), "glass", 0.8, 0, far=False)
    model.add("hull", placed(lathe([(-long * 0.490, 0.0), (-long * 0.485, radius * 0.95)], 16), move(0, y, z)), "glass", 0.8, 0, far=False)
    for turned in (0, 90):
        knob = placed(disc(radius * 0.50, radius * 0.55, 10, 0.0012), move(0, y - long * 0.06, z) @ turn("Y", turned) @ move(0, 0, radius * 0.80))
        model.add("hull", knob, "dark", 0.6, 0, far=False)
    for at in (-0.17, 0.06):
        model.add("hull", bar([(-0.006, radius * 2.15, radius * 2.15), (0.006, radius * 2.15, radius * 2.15)], 0, cut=0.6), "gunmetal", 0.7, 0.0008)
        model.parts[-1]["shape"].transform(Matrix.Translation((0, y + long * at, z)))
    return z


def grip(model, top=(0.004, 0.026), low=(-0.022, -0.062), kind="paint"):
    a, b = Vector(top), Vector(low)
    path = [tuple(a), tuple(a.lerp(b, 0.30)), tuple(a.lerp(b, 0.62)), tuple(a.lerp(b, 0.92)), tuple(b)]
    model.add("hull", stem(path, [(0.050, 0.025), (0.043, 0.028), (0.042, 0.030), (0.046, 0.030), (0.042, 0.026)]), kind, 1.0, 0.0016)
    for k in range(5):
        spot = a.lerp(b, 0.26 + 0.12 * k)
        for side in (1, -1):
            model.groove((side * 0.0148, spot.x - 0.013, spot.y - 0.003), (side * 0.0148, spot.x + 0.013, spot.y + 0.003), wide=0.0012, deep=0.0009)


# -- the weapons ---------------------------------------------------------------------------------------

def rifle_west():
    """A rifle with a flat top, a sight, a straight stock that slides, a slightly bent magazine."""
    model = parts.Model("rifle")
    model.add("hull", side_profile([(-0.052, 0.046), (-0.052, 0.030), (-0.020, 0.018), (0.072, 0.018), (0.078, -0.020), (0.150, -0.026), (0.153, 0.046)], -0.0125, 0.0125), "gunmetal", 1.0, 0.0016)
    model.add("hull", bar([(-0.056, 0.026, 0.040), (-0.050, 0.030, 0.044), (0.150, 0.030, 0.044), (0.156, 0.032, 0.044)], BORE + 0.002, cut=0.5), "gunmetal", 1.0, 0.0008)
    model.add("hull", slab([(0.0152, 0.036, 0.050), (0.0152, 0.100, 0.050), (0.0152, 0.100, 0.066), (0.0152, 0.036, 0.066)], 0.0022, 0, 0.0008, (1, 0, 0)), "dark", 0.8, 0)
    model.add("hull", placed(lathe([(-0.012, 0.0), (-0.012, 0.0055), (0.010, 0.0060), (0.014, 0.0)], 8), move(0.0165, 0.012, 0.068) @ turn("Z", -22)), "gunmetal", 0.6, 0, far=False)
    model.add("hull", top_profile([(-0.028, -0.060), (0.028, -0.060), (0.024, -0.050), (0.008, -0.044), (-0.008, -0.044), (-0.024, -0.050)], 0.074, 0.081), "gunmetal", 0.7, 0.001, far=False)
    bolts(model, (-0.038, 0.036), (0.142, 0.034), (0.030, 0.026), (0.052, 0.026))
    model.groove((0.0128, -0.05, 0.0455), (0.0128, 0.150, 0.0455), wide=0.0007, deep=0.0010)
    model.groove((-0.0128, -0.05, 0.0455), (-0.0128, 0.150, 0.0455), wide=0.0007, deep=0.0010)
    for side in (1, -1):
        model.add("hull", placed(box(0.004, 0.020, 0.006), move(side * 0.0142, 0.002, 0.036) @ turn("X", 25)), "gunmetal", 0.5, 0.0008, far=False)
    # the handguard with its holes, the barrel, the muzzle
    model.add("hull", bar([(0.156, 0.044, 0.050), (0.160, 0.047, 0.053), (0.412, 0.045, 0.051), (0.418, 0.041, 0.047)], 0.056, cut=0.62), "paint", 1.1, 0.0010)
    for side in (1, -1):
        slots(model, 0.175, 0.405, side * 0.0232, 0.056, 5, (side, 0, 0))
        for z, x in ((0.072, 0.0165), (0.040, 0.0165)):
            slots(model, 0.175, 0.405, side * x, z, 5, (side, 0, 1 if z > 0.05 else -1), 0.0050)
    slots(model, 0.175, 0.405, 0, 0.0295, 5, (0, 0, -1))
    model.add("hull", placed(lathe([(0.40, 0.0098), (0.515, 0.0092), (0.517, 0.0112), (0.523, 0.0112), (0.525, 0.0102), (0.545, 0.0108), (0.580, 0.0108), (0.583, 0.0096), (0.583, 0.0055), (0.560, 0.0055), (0.560, 0.0)], 14), move(0, 0, BORE)), "gunmetal", 1.0, 0)
    for k in range(6):
        a = math.radians(60 * k + 30)
        x, z = math.sin(a) * 0.0108, BORE + math.cos(a) * 0.0108
        model.groove((x, 0.545, z), (x, 0.576, z), wide=0.0018, deep=0.0030)
    rail(model, -0.050, 0.412, 0.0850)
    # sights, a lamp with a laser at the front
    optic(model, 0.055, 0.1255, 0.105, 0.0165)
    model.add("hull", bar([(-0.030, 0.024, 0.014), (0.030, 0.024, 0.014)], 0.0975, cut=0.3), "gunmetal", 0.7, 0.0012)
    model.parts[-1]["shape"].transform(Matrix.Translation((0, 0.050, 0)))
    model.add("hull", box(0.030, 0.062, 0.026, (0.000, 0.345, 0.1045)), "paint", 0.9, 0.0030)
    for x in (-0.007, 0.008):
        model.add("hull", placed(lathe([(0.0, 0.0050), (0.004, 0.0050), (0.002, 0.0)], 8), move(x, 0.375, 0.106)), "glass", 0.5, 0, far=False)
    model.add("hull", box(0.020, 0.030, 0.008, (0, -0.032, 0.0945)), "dark", 0.6, 0.0015, far=False)
    model.add("hull", box(0.020, 0.028, 0.008, (0, 0.396, 0.0945)), "dark", 0.6, 0.0015, far=False)
    grip(model)
    guard(model, 0.018, 0.080, -0.010, 0.020)
    magazine = [(0.1145, 0.010), (0.1160, -0.030), (0.1200, -0.075), (0.1275, -0.120), (0.1385, -0.165)]
    model.add("hull", stem(magazine, [(0.062, 0.0215)], 0.25), "paint", 1.0, 0.0014)
    model.add("hull", stem([(0.1385, -0.162), (0.1420, -0.174)], [(0.068, 0.026)], 0.3), "paint", 0.7, 0.0014)
    for side in (1, -1):
        for off in (-0.016, 0.0, 0.016):
            model.groove(*[(side * 0.0110, y + off, z) for y, z in magazine[1:]], wide=0.0022, deep=0.0012)
    # the stock on its tube
    model.add("hull", placed(lathe([(-0.262, 0.0), (-0.262, 0.0140), (-0.066, 0.0145), (-0.066, 0.0185), (-0.054, 0.0185)], 12), move(0, 0, BORE)), "gunmetal", 0.8, 0)
    model.add("hull", side_profile([(-0.130, 0.078), (-0.150, 0.084), (-0.297, 0.084), (-0.297, -0.028), (-0.284, -0.030), (-0.230, 0.012), (-0.152, 0.030), (-0.130, 0.036)], -0.0190, 0.0190), "paint", 1.0, 0.0042, 2)
    model.add("hull", side_profile([(-0.296, 0.087), (-0.307, 0.082), (-0.309, 0.030), (-0.306, -0.028), (-0.296, -0.033)], -0.0205, 0.0205), "rubber", 0.8, 0.0030)
    for side in (1, -1):
        model.groove((side * 0.0192, -0.280, 0.010), (side * 0.0192, -0.205, 0.040), (side * 0.0192, -0.145, 0.046), wide=0.0016, deep=0.0014)
        model.groove((side * 0.0192, -0.285, 0.066), (side * 0.0192, -0.145, 0.066), wide=0.0016, deep=0.0014)
    model.facts.update(far_share={"hull": 1.0}, muzzle=[0.0, 0.585, BORE], bake=SMALL)
    return model


def rifle_east():
    """A rifle with a round cover, a gas tube over the barrel, a strongly bent magazine, wood in front and behind."""
    model = parts.Model("rifle")
    z = 0.056
    model.add("hull", side_profile([(-0.078, 0.058), (-0.078, 0.028), (-0.060, 0.022), (0.150, 0.022), (0.168, 0.030), (0.168, 0.060)], -0.0160, 0.0160), "gunmetal", 1.0, 0.0012)
    model.add("hull", loft([[(-0.0155, y, 0.058), (0.0155, y, 0.058), (0.0150, y, 0.058 + 0.013 * k), (0.0105, y, 0.058 + 0.0225 * k), (0.0, y, 0.058 + 0.0260 * k), (-0.0105, y, 0.058 + 0.0225 * k), (-0.0150, y, 0.058 + 0.013 * k)]
                            for y, k in ((-0.079, 0.72), (-0.070, 1.0), (0.146, 1.0))]), "gunmetal", 1.0, 0.0006)
    for y in (-0.030, 0.0, 0.030, 0.060, 0.090):
        model.weld((-0.0152, y, 0.068), (-0.0106, y, 0.0805), (0.0, y, 0.0842), (0.0106, y, 0.0805), (0.0152, y, 0.068), wide=0.0035, high=0.0014)
    model.add("hull", slab([(0.0156, 0.040, 0.0585), (0.0156, 0.112, 0.0585), (0.0145, 0.112, 0.0725), (0.0145, 0.040, 0.0725)], 0.0016, 0.0004, 0.0006, (1, 0, 0.1)), "dark", 0.8, 0)
    model.add("hull", tube([(0.014, 0.108, 0.066), (0.030, 0.110, 0.067), (0.036, 0.113, 0.068)], 0.0040, 7), "gunmetal", 0.7, 0)
    model.add("hull", slab([(0.0162, -0.022, 0.034), (0.0162, 0.060, 0.049), (0.0162, 0.060, 0.0565), (0.0162, -0.022, 0.043)], 0.0018, 0.0004, 0.0006, (1, 0, 0)), "gunmetal", 0.7, 0)
    bolts(model, (-0.066, 0.036), (-0.050, 0.046), (0.020, 0.030), (0.046, 0.030), (0.128, 0.034), (0.150, 0.046), x=0.0160, radius=0.0030)
    # the block with the rear sight, gas tube, wood around both, barrel
    model.add("hull", bar([(0.150, 0.029, 0.044), (0.196, 0.028, 0.044)], 0.064, cut=0.4), "gunmetal", 0.9, 0.0010)
    model.add("hull", placed(box(0.013, 0.052, 0.0035), move(0, 0.176, 0.0905) @ turn("X", -4)), "gunmetal", 0.7, 0.0006, far=False)
    model.add("hull", box(0.018, 0.005, 0.010, (0, 0.152, 0.094)), "gunmetal", 0.6, 0.0008, far=False)
    model.add("hull", bar([(0.196, 0.036, 0.032), (0.215, 0.044, 0.037), (0.285, 0.046, 0.038), (0.345, 0.041, 0.034), (0.352, 0.036, 0.030)], 0.0455, cut=0.60), "wood", 1.0, 0.0010)
    model.add("hull", bar([(0.200, 0.028, 0.022), (0.212, 0.032, 0.026), (0.318, 0.031, 0.025), (0.326, 0.026, 0.020)], 0.0795, cut=0.70), "wood", 1.0, 0.0010)
    for side in (1, -1):
        model.groove((side * 0.0232, 0.225, 0.046), (side * 0.0220, 0.330, 0.046), wide=0.0030, deep=0.0022)
        slots(model, 0.222, 0.312, side * 0.0155, 0.0785, 2, (side, 0, 0), 0.0060)
    model.add("hull", bar([(0.352, 0.038, 0.034), (0.366, 0.034, 0.032)], 0.047, cut=0.5), "gunmetal", 0.7, 0.0008)
    model.add("hull", placed(lathe([(0.320, 0.0078), (0.392, 0.0078)], 10, 0.3), move(0, 0, 0.0805)), "gunmetal", 0.8, 0)
    model.add("hull", side_profile([(0.384, 0.046), (0.414, 0.046), (0.410, 0.074), (0.396, 0.090), (0.384, 0.090)], -0.0105, 0.0105), "gunmetal", 0.8, 0.0020)
    model.add("hull", placed(lathe([(0.160, 0.0100), (0.380, 0.0095), (0.384, 0.0082), (0.536, 0.0078)], 12), move(0, 0, z)), "gunmetal", 1.0, 0)
    model.add("hull", tube([(0, 0.360, 0.038), (0, 0.520, 0.0405)], 0.0026, 6), "gunmetal", 0.6, 0, far=False)
    model.add("hull", bar([(0.482, 0.024, 0.026), (0.508, 0.024, 0.026)], z, cut=0.6), "gunmetal", 0.8, 0.0010)
    model.add("hull", side_profile([(0.484, 0.066), (0.506, 0.066), (0.501, 0.086), (0.489, 0.086)], -0.0060, 0.0060), "gunmetal", 0.7, 0.0010)
    for side in (1, -1):
        model.add("hull", tube([(side * 0.0070, 0.495, 0.084), (side * 0.0100, 0.495, 0.096), (side * 0.0070, 0.495, 0.106)], 0.0022, 5), "gunmetal", 0.5, 0, far=False)
    model.add("hull", tube([(0, 0.495, 0.084), (0, 0.495, 0.1015)], 0.0014, 5), "gunmetal", 0.4, 0, far=False)
    model.add("hull", placed(lathe([(0.530, 0.0115), (0.552, 0.0125), (0.556, 0.0108), (0.562, 0.0108), (0.566, 0.0125), (0.578, 0.0125), (0.582, 0.0108), (0.588, 0.0108), (0.592, 0.0125), (0.608, 0.0120), (0.608, 0.0055), (0.590, 0.0050), (0.590, 0.0)], 14), move(0, 0, z)), "gunmetal", 1.0, 0)
    grip(model, (0.002, 0.026), (-0.030, -0.062))
    guard(model, 0.020, 0.092, -0.008, 0.024)
    magazine = [(0.123, 0.024), (0.1240, -0.015), (0.1290, -0.055), (0.1400, -0.094), (0.1570, -0.130), (0.1700, -0.150)]
    model.add("hull", stem(magazine, [(0.060, 0.0240), (0.061, 0.0250), (0.062, 0.0255), (0.062, 0.0255), (0.061, 0.0255), (0.060, 0.0255)], 0.22), "bare", 1.0, 0.0012)
    model.add("hull", stem([(0.1690, -0.1485), (0.1740, -0.1560)], [(0.066, 0.0285)], 0.3), "bare", 0.7, 0.0012)
    for side in (1, -1):
        for off in (-0.018, -0.006, 0.006, 0.018):
            model.weld(*[(side * 0.0127, y + off * 0.93, w + off * 0.28) for y, w in magazine[1:5]], wide=0.0022, high=0.0012)
    model.add("hull", box(0.010, 0.006, 0.026, (0, 0.089, 0.008)), "gunmetal", 0.5, 0.0010, far=False)
    # the wooden stock with its steel plate
    model.add("hull", loft([ring(w, h, 0.62, y, 0, c) for y, w, h, c in ((-0.076, 0.029, 0.032, 0.043), (-0.095, 0.034, 0.040, 0.0405), (-0.160, 0.034, 0.055, 0.0340), (-0.235, 0.037, 0.085, 0.0250), (-0.300, 0.039, 0.112, 0.0190))]), "wood", 1.2, 0.0012)
    model.add("hull", loft([ring(w, h, 0.62, y, 0, 0.0190) for y, w, h in ((-0.299, 0.040, 0.114), (-0.305, 0.040, 0.114), (-0.307, 0.034, 0.108))]), "gunmetal", 0.7, 0)
    model.add("hull", tube([(-0.019, -0.225, 0.040), (-0.027, -0.225, 0.037), (-0.027, -0.255, 0.037), (-0.019, -0.255, 0.040)], 0.0020, 5), "gunmetal", 0.5, 0, far=False)
    model.facts.update(far_share={"hull": 1.0}, muzzle=[0.0, 0.610, z], bake=SMALL)
    return model


def machine_gun():
    """A light machine gun: belt from a box, heavy barrel, two folded legs."""
    model = parts.Model("machinegun")
    model.add("hull", side_profile([(-0.090, 0.072), (-0.090, 0.024), (-0.060, 0.016), (0.186, 0.012), (0.205, 0.022), (0.205, 0.078), (0.150, 0.082)], -0.0200, 0.0200), "gunmetal", 1.0, 0.0018)
    model.add("hull", loft([[(-0.0215, y, 0.076), (0.0215, y, 0.076), (0.0205, y, 0.076 + 0.018 * k), (0.0130, y, 0.076 + 0.024 * k), (-0.0130, y, 0.076 + 0.024 * k), (-0.0205, y, 0.076 + 0.018 * k)] for y, k in ((-0.070, 0.55), (-0.050, 1), (0.120, 1), (0.150, 0.7))]), "gunmetal", 1.0, 0.0010)
    rail(model, -0.045, 0.115, 0.1020)
    optic(model, 0.040, 0.1430, 0.120, 0.0175, 1.35)
    model.add("hull", box(0.024, 0.070, 0.014, (0, 0.035, 0.1150)), "gunmetal", 0.7, 0.0014)
    bolts(model, (-0.074, 0.040), (-0.030, 0.030), (0.020, 0.028), (0.170, 0.030), (0.110, 0.066), x=0.0202, radius=0.0036)
    model.add("hull", slab([(0.0202, -0.02, 0.040), (0.0202, 0.130, 0.040), (0.0202, 0.130, 0.054), (0.0202, -0.02, 0.054)], 0.0015, 0.0004, 0.001, (1, 0, 0)), "dark", 0.7, 0)
    model.add("hull", tube([(0.021, 0.100, 0.047), (0.038, 0.100, 0.047), (0.046, 0.104, 0.049)], 0.0050, 7), "gunmetal", 0.7, 0)
    # the box with the belt that runs up into the left side
    model.add("hull", placed(box(0.082, 0.112, 0.118, taper=0.94), move(-0.018, 0.096, -0.054)), "canvas", 1.2, 0.0060)
    model.add("hull", placed(box(0.086, 0.116, 0.020), move(-0.018, 0.096, 0.000)), "canvas", 0.8, 0.0030)
    for side in (-0.0600, 0.0240):
        model.groove((side, 0.050, -0.040), (side, 0.142, -0.040), wide=0.0020, deep=0.0014)
    path = [(-0.052, 0.006), (-0.058, 0.022), (-0.056, 0.040), (-0.047, 0.055), (-0.034, 0.066), (-0.022, 0.072)]
    spots = []
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        for k in range(2):
            spots.append((x0 + (x1 - x0) * k / 2, z0 + (z1 - z0) * k / 2))
    round_ = placed(lathe([(-0.024, 0.0), (-0.024, 0.0048), (0.012, 0.0046), (0.017, 0.0031), (0.022, 0.0030), (0.032, 0.0)], 7), move(spots[0][0], 0.092, spots[0][1]))
    first = model.add("hull", round_, "lamp", 0.7, 0)
    link = model.add("hull", box(0.0118, 0.014, 0.0085, (spots[0][0], 0.088, spots[0][1])), "gunmetal", 0.5, 0.0010, far=False)
    for x, z in spots[1:]:
        for number in (first, link):
            model.copy(number, move(x - spots[0][0], 0, z - spots[0][1]))
    # barrel, gas tube, handguard, carrying handle, muzzle
    model.add("hull", placed(lathe([(0.200, 0.0150), (0.235, 0.0150), (0.237, 0.0118), (0.440, 0.0112), (0.442, 0.0140), (0.462, 0.0140), (0.464, 0.0102), (0.610, 0.0098), (0.612, 0.0125), (0.620, 0.0125), (0.622, 0.0108),
                                    (0.672, 0.0120), (0.675, 0.0106), (0.675, 0.0060), (0.650, 0.0060), (0.650, 0.0)], 14), move(0, 0, 0.064)), "gunmetal", 1.1, 0)
    for k in range(5):
        a = math.radians(72 * k)
        x, z = math.sin(a) * 0.0114, 0.064 + math.cos(a) * 0.0114
        model.groove((x, 0.630, z), (x, 0.664, z), wide=0.0018, deep=0.0030)
    model.add("hull", placed(lathe([(0.200, 0.0095), (0.455, 0.0095), (0.462, 0.0060)], 10), move(0, 0, 0.034)), "gunmetal", 0.8, 0)
    model.add("hull", side_profile([(0.442, 0.024), (0.462, 0.024), (0.462, 0.072), (0.442, 0.072)], -0.0080, 0.0080), "gunmetal", 0.7, 0.0016)
    model.add("hull", loft([[(-0.024, y, 0.066 - e), (-0.0255, y, 0.044), (-0.019, y, 0.022 + e), (0.019, y, 0.022 + e), (0.0255, y, 0.044), (0.024, y, 0.066 - e)] for y, e in ((0.206, 0.003), (0.214, 0), (0.352, 0), (0.360, 0.003))]), "paint", 1.0, 0.0024)
    for side in (1, -1):
        slots(model, 0.222, 0.348, side * 0.0250, 0.050, 4, (side, 0, 0), 0.0070)
    model.add("hull", tube([(0.006, 0.250, 0.076), (0.012, 0.250, 0.108), (0.013, 0.262, 0.117), (0.013, 0.365, 0.117), (0.013, 0.372, 0.112)], 0.0050, 7), "gunmetal", 0.7, 0)
    model.add("hull", placed(lathe([(0.268, 0.0), (0.268, 0.0100), (0.360, 0.0100), (0.360, 0.0)], 10), move(0.013, 0, 0.117)), "paint", 0.8, 0)
    model.add("hull", side_profile([(0.585, 0.072), (0.605, 0.072), (0.600, 0.104), (0.592, 0.104)], -0.0035, 0.0035), "gunmetal", 0.5, 0.0008, far=False)
    for side in (1, -1):
        model.add("hull", tube([(side * 0.012, 0.450, 0.026), (side * 0.021, 0.400, 0.012), (side * 0.024, 0.235, 0.006)], 0.0048, 6), "gunmetal", 0.8, 0)
        model.add("hull", placed(box(0.010, 0.030, 0.014), move(side * 0.024, 0.222, 0.006)), "rubber", 0.5, 0.0020)
    grip(model)
    guard(model, 0.018, 0.078, -0.010, 0.016)
    model.add("hull", side_profile([(-0.088, 0.072), (-0.150, 0.078), (-0.296, 0.080), (-0.296, -0.036), (-0.270, -0.038), (-0.200, 0.004), (-0.110, 0.022), (-0.088, 0.024)], -0.0205, 0.0205), "paint", 1.1, 0.0045, 2)
    model.add("hull", side_profile([(-0.295, 0.083), (-0.307, 0.078), (-0.309, 0.020), (-0.306, -0.036), (-0.295, -0.041)], -0.0220, 0.0220), "rubber", 0.8, 0.0030)
    for side in (1, -1):
        model.groove((side * 0.0207, -0.275, -0.010), (side * 0.0207, -0.200, 0.028), (side * 0.0207, -0.110, 0.036), wide=0.0018, deep=0.0016)
    model.facts.update(far_share={"hull": 1.0}, muzzle=[0.0, 0.675, 0.064], bake=SMALL)
    return model


def pistol():
    model = parts.Model("pistol")
    z = 0.0600
    model.add("hull", bar([(-0.046, 0.0230, 0.026), (-0.043, 0.0265, 0.029), (0.136, 0.0265, 0.029), (0.143, 0.0225, 0.024)], z, cut=0.42), "gunmetal", 1.1, 0.0010)
    model.add("hull", placed(lathe([(0.136, 0.0076), (0.1455, 0.0076), (0.1455, 0.0050), (0.120, 0.0048), (0.120, 0.0)], 12), move(0, 0, z + 0.002)), "gunmetal", 0.8, 0)
    for side in (1, -1):
        for k in range(6):
            y = -0.038 + 0.0052 * k
            model.groove((side * 0.0134, y, 0.050), (side * 0.0134, y + 0.004, 0.070), wide=0.0010, deep=0.0011)
        for k in range(4):
            y = 0.105 + 0.0052 * k
            model.groove((side * 0.0134, y, 0.050), (side * 0.0134, y + 0.004, 0.070), wide=0.0010, deep=0.0011)
    model.add("hull", slab([(0.0095, 0.026, 0.0748), (0.0134, 0.026, 0.0660), (0.0134, 0.062, 0.0660), (0.0095, 0.062, 0.0748)], 0.0010, 0.0002, 0.0005, (1, 0, 0.6)), "dark", 0.8, 0)
    model.add("hull", side_profile([(-0.044, 0.046), (-0.050, 0.040), (-0.040, 0.026), (0.034, 0.024), (0.090, 0.032), (0.133, 0.033), (0.136, 0.046)], -0.0125, 0.0125), "paint", 1.0, 0.0016)
    for k in range(3):
        model.groove((-0.012, 0.100 + 0.010 * k, 0.0325), (0.012, 0.100 + 0.010 * k, 0.0325), wide=0.0020, deep=0.0016)
    a, b = Vector((-0.004, 0.034)), Vector((-0.028, -0.066))
    path = [tuple(a.lerp(b, k)) for k in (0, 0.3, 0.62, 0.94, 1.0)]
    model.add("hull", stem(path, [(0.052, 0.026), (0.047, 0.030), (0.048, 0.031), (0.052, 0.031), (0.048, 0.027)], 0.6), "paint", 1.2, 0.0016)
    for side in (1, -1):
        for k in range(9):
            spot = a.lerp(b, 0.24 + 0.075 * k)
            model.groove((side * 0.0152, spot.x - 0.016, spot.y - 0.004), (side * 0.0152, spot.x + 0.016, spot.y + 0.004), wide=0.0011, deep=0.0009)
    model.add("hull", stem([tuple(a.lerp(b, 0.99)), tuple(a.lerp(b, 1.07))], [(0.054, 0.031)], 0.5), "dark", 0.7, 0.0012)
    guard(model, 0.018, 0.070, 0.0005, 0.028)
    model.add("hull", box(0.018, 0.007, 0.006, (0, -0.036, 0.0770)), "dark", 0.6, 0.0010, far=False)
    model.add("hull", box(0.004, 0.008, 0.005, (0, 0.128, 0.0765)), "dark", 0.5, 0.0008, far=False)
    for side in (1, -1):
        model.add("hull", placed(box(0.003, 0.026, 0.0045), move(side * 0.0138, 0.006, 0.0420)), "gunmetal", 0.5, 0.0008, far=False)
    bolts(model, (-0.020, 0.036), (0.048, 0.037), (0.028, 0.036), x=0.0127, radius=0.0022)
    model.facts.update(far_share={"hull": 1.0}, muzzle=[0.0, 0.146, z + 0.002], bake={**SMALL, "round": 0.0010, "cavity": 0.010})
    return model


def launcher():
    """A tube that rests on the right shoulder, with a sight on the side of the face; its rocket looks out in front."""
    model = parts.Model("launcher")
    at = move(0.020, 0, 0.127)
    tube_ = [(-0.590, 0.040), (-0.592, 0.060), (-0.584, 0.062), (-0.500, 0.0480), (-0.488, 0.0480), (-0.486, 0.0505), (-0.470, 0.0505), (-0.468, 0.0455), (0.300, 0.0455), (0.302, 0.0490), (0.318, 0.0490), (0.320, 0.0455),
             (0.392, 0.0455), (0.394, 0.0530), (0.416, 0.0530), (0.420, 0.0500), (0.420, 0.0425), (0.360, 0.0420)]
    model.add("hull", placed(lathe(tube_, 22), at), "paint", 1.1, 0)
    model.add("hull", placed(lathe([(-0.560, 0.0), (-0.562, 0.030), (-0.591, 0.041)], 18), at), "dark", 0.5, 0)
    model.add("hull", placed(lathe([(0.355, 0.0415), (0.380, 0.0405), (0.405, 0.0330), (0.424, 0.0200), (0.432, 0.0090), (0.440, 0.0085), (0.442, 0.0)], 18), at), "wood", 0.9, 0)
    for y, wide in ((-0.250, 0.022), (0.120, 0.022)):
        model.add("hull", placed(lathe([(y - wide / 2, 0.0450), (y - wide / 2, 0.0480), (y + wide / 2, 0.0480), (y + wide / 2, 0.0450)], 22), at), "gunmetal", 0.8, 0)
    # the frame that carries grip, trigger and fore grip
    model.add("hull", side_profile([(-0.040, 0.092), (-0.040, 0.040), (-0.024, 0.022), (0.082, 0.022), (0.110, 0.050), (0.120, 0.092)], -0.0130, 0.0150), "paint", 1.0, 0.0024)
    grip(model)
    guard(model, 0.018, 0.084, -0.010, 0.024)
    model.add("hull", bar([(0.186, 0.034, 0.040), (0.196, 0.040, 0.044), (0.312, 0.040, 0.044), (0.322, 0.034, 0.040)], 0.0540, cut=0.6), "rubber", 1.0, 0.0012)
    for y in (0.206, 0.302):
        model.add("hull", box(0.022, 0.014, 0.024, (0.010, y, 0.0800)), "paint", 0.6, 0.0016)
    for k in range(8):
        for side in (1, -1):
            model.groove((side * 0.0202, 0.204 + 0.013 * k, 0.040), (side * 0.0202, 0.204 + 0.013 * k, 0.068), wide=0.0016, deep=0.0014)
    model.add("hull", loft([[(0.020 + 0.036 * math.sin(a), y, 0.127 - 0.0465 * math.cos(a) - drop * math.cos(a)) for a, drop in ((-0.95, 0), (-0.5, 0), (0, 0), (0.5, 0), (0.95, 0), (0.8, d), (0.4, d), (0, d), (-0.4, d), (-0.8, d))]
                            for y, d in ((-0.400, 0.004), (-0.385, 0.014), (-0.310, 0.014), (-0.295, 0.004))]), "rubber", 0.8, 0.0010)
    # the sight on its arm, towards the face
    model.add("hull", box(0.026, 0.030, 0.018, (-0.034, 0.075, 0.134)), "gunmetal", 0.7, 0.0016)
    with model.at(move(-0.062, 0.070, 0.150)):
        model.add("hull", bar([(-0.062, 0.030, 0.034), (-0.050, 0.038, 0.044), (0.050, 0.038, 0.044), (0.060, 0.034, 0.040)], 0, cut=0.45), "dark", 1.0, 0.0010)
        model.add("hull", placed(lathe([(-0.092, 0.0170), (-0.092, 0.0195), (-0.076, 0.0190), (-0.060, 0.0130)], 14), move(0, 0, 0)), "rubber", 0.7, 0)
        model.add("hull", placed(lathe([(-0.080, 0.0), (-0.081, 0.0175)], 12), move(0, 0, 0)), "glass", 0.5, 0, far=False)
        model.add("hull", placed(lathe([(0.055, 0.0165), (0.068, 0.0165), (0.068, 0.0145), (0.063, 0.0)], 14), move(0, 0, 0)), "glass", 0.7, 0)
        model.add("hull", placed(disc(0.008, 0.010, 10, 0.001), move(0, -0.01, 0.021)), "dark", 0.5, 0, far=False)
    for y, high in ((0.285, 0.040), (-0.090, 0.034)):
        model.add("hull", tube([(-0.006, y, 0.166), (-0.010, y, 0.166 + high), (0.006, y, 0.166 + high), (0.010, y, 0.166)], 0.0022, 5), "gunmetal", 0.5, 0, far=False)
    sling = [(0.064, 0.300, 0.112), (0.074, 0.180, 0.060), (0.078, 0.000, 0.020), (0.078, -0.200, 0.030), (0.072, -0.380, 0.075), (0.066, -0.476, 0.112)]
    rows = [[(x, y, z + 0.011), (x + 0.0015, y, z + 0.011), (x + 0.0015, y, z - 0.011), (x, y, z - 0.011)] for x, y, z in sling]
    model.add("hull", loft(rows), "canvas", 0.8, 0)
    model.facts.update(far_share={"hull": 1.0}, muzzle=[0.020, 0.445, 0.127], bake=SMALL)
    return model


def rocket():
    """What leaves the launcher: its fins have sprung out. The origin is its middle."""
    model = parts.Model("rocket")
    model.add("hull", lathe([(-0.300, 0.0), (-0.300, 0.0200), (-0.290, 0.0235), (-0.270, 0.0180), (-0.255, 0.0185), (0.010, 0.0185), (0.030, 0.0215), (0.075, 0.0405), (0.084, 0.0415), (0.170, 0.0415), (0.178, 0.0405), (0.242, 0.0250), (0.272, 0.0120), (0.276, 0.0088), (0.292, 0.0085), (0.294, 0.0)], 20), "paint", 1.2, 0)
    model.add("hull", lathe([(-0.301, 0.0), (-0.3015, 0.0175)], 14), "dark", 0.4, 0, far=False)
    for y in (-0.050, 0.084, 0.170):
        radius = 0.0190 if y < 0 else 0.0418
        model.add("hull", lathe([(y - 0.004, radius - 0.001), (y - 0.003, radius + 0.0012), (y + 0.003, radius + 0.0012), (y + 0.004, radius - 0.001)], 20), "gunmetal", 0.6, 0)
    fin = model.add("hull", side_profile([(-0.262, 0.016), (-0.282, 0.110), (-0.262, 0.112), (-0.205, 0.016)], -0.0010, 0.0010), "gunmetal", 0.8, 0)
    for k in range(1, 6):
        model.copy(fin, turn("Y", 60 * k))
    model.facts.update(far_share={"hull": 1.0}, bake=SMALL)
    return model


def helmet():
    """High over the ears, with rails, a mount in front and a chin strap; under a cloth cover."""
    model = parts.Model("helmet")
    middle, radius = Vector((0, -0.004, 0.047)), (0.1165, 0.1370, 0.1350)

    def rim(a):                                                        # how low the shell reaches: a = 0 in front, pi behind
        front, side, back = 0.084, 0.066, -0.018
        c = math.cos(a)
        return side + (front - side) * max(c, 0) ** 1.4 + (back - side) * max(-c, 0) ** 1.1

    def spot(a, up, shrink=0.0):
        """up: 0 at the rim, 1 on top."""
        x, y, z = (one - shrink for one in radius)
        low = math.asin(max(-1.0, min(1.0, (rim(a) - middle.z) / radius[2])))
        b = low + (math.pi / 2 - low) * up
        power = 0.92                                                   # a little squarer than an egg
        ring_ = max(math.cos(b), 0) ** power
        return middle + Vector((x * ring_ * math.sin(a), y * ring_ * math.cos(a) * (1.0 if math.cos(a) > 0 else 1.02), z * math.sin(b)))
    around, ups = 36, (0, 0.05, 0.16, 0.30, 0.46, 0.62, 0.78, 0.90, 0.985)
    angles = [2 * math.pi * k / around for k in range(around)]
    outer = [[tuple(spot(a, up)) for a in angles] for up in ups]
    inner = [[tuple(spot(a, up, 0.011)) for a in angles] for up in (0, 0.16, 0.40, 0.70, 0.985)]
    model.add("hull", loft(list(reversed(inner)) + outer), "canvas", 1.3, 0)
    model.add("hull", tube([spot(a, 0.004, 0.004) for a in angles], 0.0062, 6, closed=True), "rubber", 0.8, 0)
    # seams of the cover, patches to stick things on
    for a0 in (-0.42, 0.42):
        model.weld(*[tuple(spot(a0 * (1 - 0.35 * up), up)) for up in (0.05, 0.2, 0.4, 0.6, 0.8, 0.95)], wide=0.0022, high=0.0010)
        model.weld(*[tuple(spot(math.pi + a0 * (1 - 0.35 * up), up)) for up in (0.05, 0.2, 0.4, 0.6, 0.8, 0.95)], wide=0.0022, high=0.0010)
    for side in (1, -1):
        rows = [[tuple(spot(side * a, up, -0.0022)) for a in (0.62, 0.80, 0.98, 1.16)] for up in (0.44, 0.54, 0.64)]
        model.add("hull", parts.sheet(rows, 0.003), "paint", 0.8, 0, far=False)
        # the rail over the ear
        line = [spot(side * a, 0.10 + 0.05 * math.sin(k * 0.6), -0.0045) for k, a in enumerate((0.98, 1.20, 1.45, 1.70, 1.95, 2.15))]
        rows = [[tuple(point + Vector((0, 0, up))) for up in (0.010, 0.004, -0.004, -0.010)] for point in line]
        model.add("hull", parts.sheet(rows, 0.008), "dark", 0.9, 0.0010)
        model.groove(*[tuple(point) for point in line], wide=0.0022, deep=0.0020)
        for point in (line[0], line[-1]):
            model.bolts(tuple(point), tuple(point), 1, (side, 0, 0), 0.0040, 0.0012)
        # straps
        band = lambda path, wide: loft([[(x, y - wide / 2, z), (x + side * 0.0018, y - wide / 2, z), (x + side * 0.0018, y + wide / 2, z), (x, y + wide / 2, z)] for x, y, z in path])
        model.add("hull", band([(side * 0.100, 0.034, 0.074), (side * 0.0935, 0.040, 0.030), (side * 0.0840, 0.052, -0.020), (side * 0.0730, 0.066, -0.052)], 0.016), "rope", 0.7, 0)
        model.add("hull", band([(side * 0.098, -0.052, 0.040), (side * 0.0935, -0.022, 0.008), (side * 0.0840, 0.022, -0.026), (side * 0.0735, 0.060, -0.050)], 0.016), "rope", 0.7, 0)
        model.add("hull", box(0.007, 0.022, 0.018, (side * 0.0745, 0.064, -0.050)), "dark", 0.6, 0.0016, far=False)
    chin = [(-0.0735, 0.068, -0.054), (-0.058, 0.094, -0.078), (-0.030, 0.118, -0.090), (0.0, 0.126, -0.092), (0.030, 0.118, -0.090), (0.058, 0.094, -0.078), (0.0735, 0.068, -0.054)]
    model.add("hull", loft([[(x, y, z + 0.008), (x * 1.03, y + 0.002, z + 0.008), (x * 1.03, y + 0.002, z - 0.008), (x, y, z - 0.008)] for x, y, z in chin]), "rope", 0.8, 0)
    # the mount in front
    front = spot(0, 0.27)
    normal = Vector((0, 0.80, 0.42)).normalized()
    with model.at(Matrix.Translation(front) @ turn("X", math.degrees(math.asin(normal.z)))):
        model.add("hull", loft([[(-0.019, 0.000, -0.022), (0.019, 0.000, -0.022), (0.022, 0.000, 0.008), (0.012, 0.000, 0.024), (-0.012, 0.000, 0.024), (-0.022, 0.000, 0.008)],
                                [(-0.017, 0.007, -0.020), (0.017, 0.007, -0.020), (0.020, 0.007, 0.008), (0.011, 0.007, 0.022), (-0.011, 0.007, 0.022), (-0.020, 0.007, 0.008)]]), "dark", 0.8, 0.0012)
        model.add("hull", box(0.018, 0.004, 0.022, (0, 0.009, -0.004)), "gunmetal", 0.6, 0.0010, far=False)
    # a pouch behind
    with model.at(Matrix.Translation(spot(math.pi, 0.36)) @ turn("X", -28)):
        model.add("hull", box(0.080, 0.020, 0.044, (0, -0.005, 0)), "canvas", 0.9, 0.0060, 2)
        model.weld((-0.034, -0.0155, 0.006), (0.034, -0.0155, 0.006), wide=0.0020, high=0.0010)
    model.facts.update(far_share={"hull": 1.0}, bake={**SMALL, "open": 0.16})
    return model


DESIGNS = {"rifle-west": rifle_west, "rifle-east": rifle_east, "machine-gun": machine_gun, "pistol": pistol, "launcher": launcher, "rocket": rocket, "helmet": helmet}
