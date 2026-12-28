"""make_kit.py <folder for the files>: the finished pieces of the table package, real.glb with fine edges for realistic games
and simple.glb with few, broad ones. All of it is drawn here: chessmen after the usual pattern, draughtsmen, counters, a die,
a chip, and a table, a stool, a lamp, a wall and a window for games that have none.

Pieces are made for a field of five centimetres, stand on y 0 and look towards -Z, away from whoever plays them first."""
from __future__ import annotations

import math
import sys

import numpy as np

from pen import curve
from solid import TAU, Piece, ball, blend, block, clay, grid, lathe, limb, sawn, write

REAL = True
MM = 0.001


def mm(points):
    return [(x * MM, y * MM) for x, y in points]


def pick(fine, broad):
    return fine if REAL else broad


def bead(r, low, high, out):
    """A round ring on a stem: from (r, low) out to `out` and back to (r, high)."""
    middle, half = (low + high) / 2, (high - low) / 2
    count = pick(8, 3)
    return [(r + (out - r) * math.sin(math.pi * n / count) ** pick(0.55, 0.45), middle - half * math.cos(math.pi * n / count)) for n in range(count + 1)]


def bow(*points):
    return curve(*points, steps=pick(9, 4))


def foot(wide, high):
    """The foot all chessmen share: a plinth, a hollow, a swelling. Ends at the stem."""
    w = wide
    return [(0, 0), (w * 0.93, 0), (w, 0.6), (w, 3.0), *bow((w, 3.0), ("c", (w, 4.6), (w * 0.95, 5.0), (w * 0.90, 5.2)))[1:], (w * 0.86, 5.4), (w * 0.86, 6.0),
            *bow((w * 0.86, 6.0), ("c", (w * 0.88, 9.0), (w * 0.70, high * 0.80), (w * 0.50, high)))[1:]]


def turned(profile, **more):
    return lathe(Piece(), "side", mm(profile), sides=pick(48, 14), grain=0.11, crease=pick(30.0, 40.0), **more)


def king():
    p = turned(foot(16.5, 14) + bow((8.2, 14), ("c", (6.4, 24), (5.6, 34), (5.6, 46)))[1:] + [(6.6, 47.0)] + bead(6.6, 47.0, 50.4, 10.6) + [(6.4, 50.8)] + bead(6.4, 50.8, 53.0, 8.6)
               + bow((5.8, 53.4), ("c", (6.2, 60), (8.6, 66), (10.2, 72.6)))[0:] + [(10.2, 73.4), (9.4, 74.0)] + bow((9.4, 74.0), ("c", (8.4, 77.0), (4.4, 77.8), (2.6, 78.6)))[1:] + [(2.6, 79.2), (0, 79.2)])
    arm = lambda a: [(math.cos(a) * x - math.sin(a) * y, math.sin(a) * x + math.cos(a) * y) for x, y in ((1.0, -0.95), (4.3, -1.9), (4.3, 1.9), (1.0, 0.95))]
    cross = [q for n in range(4) for q in arm(n * math.pi / 2)]
    shape = sawn(Piece(), "side", mm([(x, y + 83.6) for x, y in cross]), 2.8 * MM, 0.5 * MM, pick(3, 1), 0.11)
    return p.join(shape)


def queen():
    cuts = 9

    def crown(angle, r, y):
        near = np.clip((y / MM - 63.0) / 5.0, 0, 1)
        wave = np.abs(np.sin(angle * cuts / 2)) ** 0.8
        return r * (1 + 0.03 * near * wave), y - near * (1 - wave) * 3.0 * MM * np.where(r > 6.8 * MM, 1, 0)
    p = turned(foot(16.0, 13.5) + bow((8.0, 13.5), ("c", (6.0, 23), (5.2, 32), (5.2, 41)))[1:] + [(6.2, 42)] + bead(6.2, 42, 45.2, 10.0) + [(6.0, 45.6)] + bead(6.0, 45.6, 47.6, 8.2))
    p.join(lathe(Piece(), "side", mm(bow((5.4, 47.6), ("c", (5.6, 55), (7.0, 61), (10.4, 68.0))) + [(9.4, 68.2), (7.4, 66.0), (6.6, 65.8)] + bow((6.6, 65.8), ("c", (6.0, 69.0), (3.4, 70.8), (1.9, 71.4)))[1:]),
                 sides=pick(72, 18), grain=0.11, crease=pick(34.0, 40.0), warp=crown))
    return p.join(turned([(1.9, 71.2)] + [(3.3 * math.sin(a), 74.6 - 3.3 * math.cos(a)) for a in np.linspace(0.62, math.pi, pick(11, 6))]))


def bishop():
    def slot(angle, r, y):
        # The cut in the mitre: a slanting groove on one side.
        x = np.cos(angle) * r / MM
        across = (y / MM - 53.6) * 0.80 - (x - 3.0) * 0.60
        deep = np.exp(-(across / 0.75) ** 2) * np.clip((x - 0.2) / 1.5, 0, 1)
        return r - deep * 2.3 * MM * np.clip(r / (4 * MM), 0, 1), y
    p = turned(foot(14.5, 12.5) + bow((7.2, 12.5), ("c", (5.4, 21), (4.6, 28), (4.6, 35.4)))[1:] + [(5.6, 36.2)] + bead(5.6, 36.2, 39.0, 9.2) + [(5.2, 39.4)] + bead(5.2, 39.4, 41.2, 7.4))
    count = pick(44, 9)
    egg = []
    for n in range(count + 1):
        t = n / count
        egg.append((4.3 + 0 * t if n == 0 else max(1.5, 7.3 * math.sin(math.pi * min(1, 0.20 + 0.80 * t) ** 1.18) ** 0.86), 41.2 + 19.6 * t))
    p.join(lathe(Piece(), "side", mm(egg), sides=pick(64, 14), grain=0.11, crease=pick(60.0, 40.0), warp=slot if REAL else None))
    return p.join(turned([(1.5, 60.4)] + [(2.6 * math.sin(a), 63.2 - 2.6 * math.cos(a)) for a in np.linspace(0.62, math.pi, pick(10, 5))]))


def rook():
    p = turned(foot(15.0, 12.0) + bow((8.8, 12), ("c", (7.4, 18), (7.0, 25), (7.2, 33.0)))[1:] + bead(7.4, 33.6, 36.2, 10.4) + bow((7.6, 36.4), ("c", (8.0, 39), (9.2, 40.2), (10.6, 41.4)))
               + [(11.0, 42.0), (11.0, 45.4), (7.8, 45.4), (7.8, 42.4), (0, 42.0)])
    teeth = 6
    for n in range(teeth):
        a, wide = n / teeth, 0.70 / teeth
        tooth = lathe(Piece(), "side", mm([(7.8, 45.3), (11.0, 45.3), (11.0, 49.4), (10.5, 49.9), (8.3, 49.9), (7.8, 49.4), (7.8, 45.3)]), sides=pick(72, 24), grain=0.11, crease=40, part=(a, a + wide))
        for end in (a, a + wide):
            c, s = math.cos(end * TAU), -math.sin(end * TAU)
            ring = [np.array([c * r, y, s * r]) * MM for r, y in ((7.8, 45.3), (11.0, 45.3), (11.0, 49.4), (10.5, 49.9), (8.3, 49.9), (7.8, 49.4))]
            if end != a:
                ring = ring[::-1]
            tri = [[ring[0], ring[k + 1], ring[k]] for k in range(1, 5)]
            tooth.add("side", tri, [[(q[1] / 0.11, (q[0] + q[2]) / 0.11) for q in one] for one in tri])
        p.join(tooth)
    return p


def pawn():
    return turned(foot(13.0, 11.0) + bow((6.5, 11), ("c", (4.8, 18), (4.2, 23), (4.2, 28.2)))[1:] + [(5.0, 29.0)] + bead(5.0, 29.0, 31.4, 8.2) + [(4.4, 31.8)]
                  + [(7.3 * math.sin(a), 38.7 - 7.3 * math.cos(a)) for a in np.linspace(0.62, math.pi, pick(16, 7))])


def knight():
    """The head of a horse, modelled: neck, jaw, muzzle, ears and mane flow into each other. Looks towards -Z."""
    p = turned(foot(15.0, 11.0)[:-1] + [(9.6, 11.0), (9.6, 12.4), (0, 12.6)])

    def head(q):
        q = q / MM
        z = np.abs(q[..., 2])
        q = np.stack([q[..., 0], q[..., 1], z], -1)
        # x: forwards, y: up. The neck rises from behind and bends over.
        d = limb(q, (0.6, 12), (-2.6, 27), 8.6, 7.0, 0.80)
        d = blend(d, limb(q, (-2.6, 26), (-0.4, 42), 7.4, 5.4, 0.76), 4.0)
        d = blend(d, limb(q, (0.6, 14), (4.6, 23), 6.6, 4.2, 0.86), 4.0)
        d = blend(d, ball(q, (2.4, 42.6, 0), (6.9, 5.7, 4.5), -0.62), 2.6)  # the cheek
        d = blend(d, limb(q, (3.0, 44.6), (12.2, 35.6), 4.7, 2.9, 0.92), 2.4)  # the nose
        d = blend(d, ball(q, (12.6, 34.6, 0), (3.2, 2.9, 2.9), -0.7), 1.4)
        d = blend(d, ball(q, (1.8, 49.0, 0), (4.4, 2.4, 3.3), -0.5), 2.0)  # the forehead
        # Ears, upright and a little apart.
        ear = limb(q, (-0.9, 50.0, 2.1), (0.7, 57.6, 2.6), 1.75, 0.45)
        d = blend(d, ear, 0.9)
        # The mane: a ridge along the back with locks.
        ridge = np.stack([limb(q, a, b, r, s, 0.42) for a, b, r, s in (((-1.6, 51.6), (-6.6, 45.0), 1.7, 2.5), ((-6.6, 45.0), (-9.2, 35.0), 2.5, 2.6), ((-9.2, 35.0), (-9.6, 22.0), 2.6, 2.2))]).min(0) - (0.0 if REAL else 0.7)
        if REAL:
            ridge = ridge + 0.42 * np.sin(q[..., 1] * 1.62 + q[..., 0] * 0.9)
        d = blend(d, ridge, 1.3)
        if REAL:
            mouth = limb(q, (15.0, 32.4), (8.4, 36.8), 0.42, 0.30, 12.0)
            d = np.maximum(d, -mouth)
            d = np.maximum(d, -ball(q, (14.0, 36.2, 2.5), (0.75, 0.55, 0.8), -0.6))
            eye = ball(q, (4.9, 46.0, 3.75), (1.25, 1.0, 0.95), -0.5)
            d = np.maximum(d, -ball(q, (4.9, 46.0, 4.3), (1.9, 1.35, 1.0), -0.5))
            d = np.minimum(d, eye)
            d = np.maximum(d, -limb(q, (-0.2, 51.6, 3.1), (0.9, 56.4, 3.2), 0.75, 0.1))
        else:
            d = np.minimum(d, ball(q, (4.9, 45.8, 3.9), (1.5, 1.3, 1.0), -0.5))
        # It stands flat on its foot.
        return np.maximum(d, 12.2 - q[..., 1]) * MM
    body = clay(Piece(), "side", head, np.array([-14, 11, -11]) * MM, np.array([18, 60, 11]) * MM, pick(0.62, 1.25) * MM, 0.11)
    # Forwards is -Z.
    return p.join(body, turn=[[0, 0, 1], [0, 1, 0], [-1, 0, 0]])


def ribbed(angle, r, y, count=60, deep=0.45):
    """The milled edge of a draughtsman."""
    rim = np.clip((r / MM - 18.6) / 0.6, 0, 1) * np.clip((y / MM % 9.4 - 1.2) / 0.5, 0, 1) * np.clip((8.0 - y / MM % 9.4) / 0.5, 0, 1)
    return r - rim * deep * MM * (0.5 - 0.5 * np.cos(angle * count)), y


def disc(low=0.0):
    w = 19.5
    top = [(w, low + 1.4), (w, low + 7.8), *bow((w, low + 7.8), ("c", (w, low + 9.0), (w - 0.9, low + 9.5), (w - 2.0, low + 9.5)))[1:], (15.4, low + 9.5)]
    top += bow((15.4, low + 9.5), ("c", (14.9, low + 8.4), (14.1, low + 8.2), (13.6, low + 8.5)))[1:]
    top += [(12.4, low + 8.9), (11.4, low + 8.5), (9.0, low + 8.1)] if REAL else [(12.0, low + 8.0)]
    if REAL:
        top += [(8.6, low + 8.6), (7.8, low + 8.9), (7.0, low + 8.6), (6.6, low + 8.1)]
    top += [(0, low + 7.9)]
    side = [(0, low), (w - 1.4, low), (w - 0.4, low + 0.5), (w, low + 1.4)]
    if REAL:
        rows = np.linspace(low + 1.4, low + 7.8, 7)
        side += [(w, y) for y in rows[1:-1]]
    return lathe(Piece(), "side", mm(side + top), sides=pick(120, 20), grain=0.13, crease=pick(34.0, 40.0), flat=True, warp=ribbed if REAL else None)


def man():
    return disc()


def crowned():
    """Two men on each other, and a crown of brass let into the upper one, so that one knows a king from afar."""
    p = disc()
    p.join(disc(), at=(0, 7.0 * MM, 0))
    outline = [(-7.6, -4.6), (7.6, -4.6), (8.9, 3.6), (4.6, 0.4), (0, 6.4), (-4.6, 0.4), (-8.9, 3.6)]
    crown = sawn(Piece(), "brass", mm(outline), 1.9 * MM, 0.4 * MM, pick(3, 1), 0.1)
    flat = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    p.join(crown, turn=flat, at=(0, 15.6 * MM, 0))
    for x, y in ((8.9, 4.4), (0, 7.4), (-8.9, 4.4)):
        r = 1.45
        p.join(lathe(Piece(), "brass", mm([(r * math.sin(a), 15.5 - r * math.cos(a)) for a in np.linspace(0, math.pi, pick(9, 5))]), sides=pick(16, 8)), at=(x * MM, 0.2 * MM, -y * MM))
    return p


def stone():
    points = [(17 * math.sin(a) ** 0.86 if 0 < a < math.pi else 0.0, 4.25 - 4.25 * math.copysign(abs(math.cos(a)) ** 0.92, math.cos(a))) for a in np.linspace(0, math.pi, pick(22, 9))]
    return lathe(Piece(), "side", mm(points), sides=pick(48, 16), grain=0.13, crease=60, flat=True)


def cross():
    w, r = 5.0, 19.0
    outline = []
    for n in range(4):
        a = n * math.pi / 2 + math.pi / 4
        c, s = math.cos(a), math.sin(a)
        for x, y in ((w / 2, -w / 2), (r - 1.4, -w / 2), (r, -w / 2 + 1.4), (r, w / 2 - 1.4), (r - 1.4, w / 2)):
            outline.append((c * x - s * y, s * x + c * y))
    piece = sawn(Piece(), "side", mm(outline), 6.6 * MM, 1.6 * MM, pick(4, 1), 0.13, crease=pick(50, 30))
    return Piece().join(piece, turn=[[1, 0, 0], [0, 0, 1], [0, -1, 0]], at=(0, 3.3 * MM, 0))


def ring():
    count = pick(14, 6)
    points = [(15.4 + 3.6 * math.cos(a), 3.5 + 3.5 * math.sin(a)) for a in np.linspace(-math.pi / 2, math.pi * 1.5, count * 2 + 1)]
    return lathe(Piece(), "side", mm(points), sides=pick(64, 18), grain=0.13, crease=pick(60, 40), flat=True)


def meeple():
    half = curve((0, 26), ("c", (3.4, 26), (5.0, 23.8), (4.6, 20.6)), ("c", (4.5, 19.0), (4.9, 18.2), (6.6, 17.6)), ("c", (9.6, 16.6), (12.8, 15.4), (13.0, 13.0)), ("c", (13.0, 10.8), (9.6, 10.6), (6.8, 10.6)),
                 ("c", (7.4, 7.4), (9.6, 3.6), (10.6, 1.6)), ("c", (11.0, 0.5), (10.6, 0), (9.6, 0)), (4.6, 0), ("c", (3.6, 0.2), (2.8, 5.4), (0, 5.6)), steps=pick(8, 3))
    outline = half + [(-x, y) for x, y in half[::-1][1:-1]]
    return sawn(Piece(), "side", mm(outline), 10.0 * MM, 1.3 * MM, pick(4, 1), 0.13, crease=pick(44, 30))


def cube():
    p = block(Piece(), "side", np.array([-21.5, 0, -21.5]) * MM, np.array([21.5, 20, 21.5]) * MM, pick(1.6, 3.0) * MM, 0.13)
    return block(p, "side", np.array([-15, 19.2, -15]) * MM, np.array([15, 21.4, 15]) * MM, pick(0.9, 1.6) * MM, 0.13)


def peg():
    w = 12.5
    return turned([(0, 0), (w * 0.94, 0), (w, 0.8), (w, 2.6)] + bow((w, 2.6), ("c", (w, 5.6), (5.4, 9), (4.4, 20.6)))[1:]
                  + [(7.6 * math.sin(a), 28.4 - 7.6 * math.cos(a)) for a in np.linspace(0.62, math.pi, pick(16, 7))])


def tile():
    """Flat and square: what stands on it is laid over it by the game, see `signs.png`."""
    r, w, high = 4.2, 18.5, 8.0
    corners = [(x * (w - r) + r * math.cos(a), y * (w - r) + r * math.sin(a)) for x, y, turn in ((1, 1, 0), (-1, 1, 1), (-1, -1, 2), (1, -1, 3))
               for a in np.linspace(turn * math.pi / 2, (turn + 1) * math.pi / 2, pick(9, 4))]
    flat = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    return Piece().join(sawn(Piece(), "side", mm(corners), high * MM, pick(1.0, 1.5) * MM, pick(4, 1), 0.13, crease=pick(44, 30)), turn=flat, at=(0, high / 2 * MM, 0))


# -- die and chip --------------------------------------------------------------
SPOTS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)], 4: [(-1, -1), (-1, 1), (1, -1), (1, 1)], 5: [(-1, -1), (-1, 1), (0, 0), (1, -1), (1, 1)],
         6: [(-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 0), (1, 1)]}


def blank():
    """A die that shows nobody what was rolled."""
    return die(False)


def die(eyes=True):
    """1 looks up, 6 down, 2 to +Z, 5 to -Z, 3 to +X, 4 to -X. The eyes are hollows, filled dark."""
    p, h, rounded = Piece(), 8.8, 2.4
    n = pick(22, 6)
    side = np.linspace(-1, 1, n + 1)
    side = np.sign(side) * np.abs(side) ** pick(0.8, 0.7) * h
    a, b = np.meshgrid(side, side, indexing="ij")
    ways = {1: ((1, 0, 0), (0, 0, -1)), 6: ((1, 0, 0), (0, 0, 1)), 2: ((1, 0, 0), (0, 1, 0)), 5: ((-1, 0, 0), (0, 1, 0)), 3: ((0, 0, -1), (0, 1, 0)), 4: ((0, 0, 1), (0, 1, 0))}
    for number, (u, v) in ways.items():
        u, v = np.array(u, float), np.array(v, float)
        out = np.cross(u, v)
        flat = a[..., None] * u + b[..., None] * v + h * out
        inner = np.clip(flat, -(h - rounded), h - rounded)
        way = flat - inner
        # A dice of a casino has sharp edges, one for the family round ones.
        points = inner + way / np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9) * rounded
        corners, maps = grid(points * MM, np.stack([a, b], -1) * MM / 0.05)
        p.add("bone", corners, maps, crease=pick(50, 34))
        size = 2.3 if number == 1 else 1.75
        eye = lathe(Piece(), "pip", mm([(size, 0.0), (size * 0.98, 0.07), (size * 0.8, 0.05), (0, 0.015)]), sides=pick(24, 10), crease=60)
        for x, y in SPOTS[number] if eyes else ():
            p.join(eye, turn=np.stack([u, out, np.cross(u, out)], 1), at=((x * u + y * v) * 4.3 + out * h) * MM)
    return p


def chip():
    """Eight marks on the edge that go over it, a ring on the face, a pale middle with a star."""
    p, r, high = Piece(), 19.5, 3.3
    marks = 8
    edge = [(13.6, 0.0), (r - 0.7, 0.0), (r - 0.2, 0.25), (r, 0.7), (r, high - 0.7), (r - 0.2, high - 0.25), (r - 0.7, high), (13.6, high)]
    for n in range(marks):
        for surface, a, b in (("mark", 0.0, 0.32), ("side", 0.32, 1.0)):
            lathe(p, surface, mm(edge), sides=pick(112, 32), grain=0.13, crease=pick(50, 34), flat=True, part=((n + a) / marks, (n + b) / marks))
    for up in (True, False):
        face = [(13.6, high), (13.2, high - 0.22), (12.6, high - 0.22)]
        plain = [(12.6, high - 0.22), (11.6, high - 0.22), (11.2, high - 0.10), (0, high - 0.10)]
        for surface, line in (("mark", face), ("side", plain[:3]), ("mark", plain[2:])):
            line = line if up else [(x, high - y) for x, y in line[::-1]]
            lathe(p, surface, mm(line), sides=pick(56, 16), grain=0.13, crease=30, flat=True)
        outline = [(math.sin(TAU * k / 16) * (8.4 if k % 2 == 0 else 4.4), math.cos(TAU * k / 16) * (8.4 if k % 2 == 0 else 4.4)) for k in range(16)]
        star = sawn(Piece(), "side", mm(outline), 0.36 * MM, 0.06 * MM, 1, 0.13)
        p.join(star, turn=[[1, 0, 0], [0, 0, 1], [0, -1, 0]], at=(0, (high - 0.10 if up else 0.10) * MM, 0))
    return p


# -- furniture -------------------------------------------------------------------
def leg(outline, thick, surface="table", grain=0.7):
    return sawn(Piece(), surface, outline, thick, pick(0.007, 0.010), pick(4, 1), grain, crease=pick(50, 34))


def table():
    """A round table on a turned column with four curved feet, 1.24 metres wide."""
    sides = pick(96, 24)
    r = 0.62
    top = [(0, 0.712), (r - 0.075, 0.712)]
    top += [(r - 0.075, 0.700), (r - 0.055, 0.700), (r - 0.055, 0.716)] if REAL else []
    top += curve((r - 0.050, 0.716), ("c", (r - 0.030, 0.716), (r - 0.022, 0.722), (r - 0.016, 0.728)), steps=pick(7, 2)) + [(r - 0.008, 0.729)]
    top += curve((r - 0.008, 0.729), ("c", (r + 0.002, 0.732), (r + 0.002, 0.746), (r - 0.009, 0.748)), steps=pick(8, 3))[1:]
    top += [(r - 0.020, 0.750)]
    p = lathe(Piece(), "table", top, sides=sides, grain=0.9, crease=30, flat=True)
    if REAL:
        # The top is a field of planks inside a rim.
        lathe(p, "table", [(r - 0.020, 0.750), (r - 0.085, 0.750), (r - 0.0865, 0.7492), (r - 0.088, 0.750)], sides=sides, grain=0.55, crease=30)
        lathe(p, "table", [(r - 0.088, 0.750), (0.0, 0.750)], sides=sides, grain=0.9, crease=30, flat=True)
    else:
        lathe(p, "table", [(r - 0.020, 0.750), (0.0, 0.750)], sides=sides, grain=0.9, crease=30, flat=True)
    c = lambda *points: curve(*points, steps=pick(8, 3))
    column = [(0.0, 0.10), (0.050, 0.10)] + c((0.050, 0.10), ("c", (0.075, 0.12), (0.078, 0.20), (0.075, 0.25)))[1:] + [(0.060, 0.262)] + c((0.060, 0.262), ("c", (0.074, 0.268), (0.074, 0.284), (0.060, 0.290)))[1:]
    column += c((0.052, 0.292), ("c", (0.095, 0.34), (0.080, 0.44), (0.048, 0.54))) + [(0.045, 0.56)] + c((0.045, 0.56), ("c", (0.062, 0.566), (0.062, 0.584), (0.046, 0.590)))[1:]
    column += c((0.046, 0.590), ("c", (0.050, 0.64), (0.075, 0.67), (0.15, 0.700))) + [(0.17, 0.704), (0.17, 0.714)]
    lathe(p, "table", column, sides=pick(48, 12), grain=0.5, crease=pick(34, 40))
    foot_ = c((0.03, 0.25), ("c", (0.13, 0.25), (0.20, 0.17), (0.30, 0.075)), ("c", (0.34, 0.040), (0.38, 0.034), (0.415, 0.044)), ("c", (0.44, 0.040), (0.44, 0.004), (0.41, 0.0)), ("c", (0.36, -0.002), (0.31, 0.006), (0.27, 0.036)),
              ("c", (0.20, 0.100), (0.13, 0.135), (0.03, 0.125)))
    for n in range(4):
        a = math.pi / 4 + n * math.pi / 2
        p.join(leg(foot_, 0.052), turn=[[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    return p


def stool():
    """A round seat with a cushion on four turned legs."""
    p = lathe(Piece(), "table", [(0, 0.385), (0.150, 0.385), (0.168, 0.392), (0.175, 0.404), (0.175, 0.414), (0.165, 0.422), (0.10, 0.422)], sides=pick(56, 16), grain=0.6, crease=34, flat=True)
    lathe(p, "felt", [(0.150, 0.418)] + curve((0.158, 0.421), ("c", (0.172, 0.428), (0.170, 0.446), (0.140, 0.452)), ("c", (0.09, 0.458), (0.04, 0.459), (0.0, 0.459)), steps=pick(8, 3)), sides=pick(56, 16), grain=0.25, crease=70, flat=True)
    if REAL:
        for n in range(28):
            a = TAU * n / 28
            nail = lathe(Piece(), "brass", [(0.0042, 0.0)] + [(0.0042 * math.cos(b), 0.003 * math.sin(b)) for b in np.linspace(0.3, math.pi / 2, 4)], sides=8, crease=60)
            c, s = math.cos(a), math.sin(a)
            p.join(nail, turn=[[s, c, 0], [0, 0, 1], [c, -s, 0]], at=(c * 0.1665, 0.426, -s * 0.1665))
    long = 0.40
    profile = [(0.0, 0.0), (0.010, 0.0), (0.012, 0.01)] + curve((0.012, 0.01), ("c", (0.013, 0.06), (0.019, 0.10), (0.0185, 0.15)), steps=pick(6, 2))[1:] + [(0.014, 0.158), (0.019, 0.166), (0.014, 0.174)]
    profile += curve((0.014, 0.174), ("c", (0.022, 0.23), (0.021, 0.30), (0.016, long)), steps=pick(6, 2))[1:]
    for n in range(4):
        a = math.pi / 4 + n * math.pi / 2
        lean = 0.17
        out = np.array([math.cos(a), 0, math.sin(a)])
        up = np.array([-out[0] * math.sin(lean), math.cos(lean), -out[2] * math.sin(lean)])
        side = np.cross(up, out)
        side /= np.linalg.norm(side)
        p.join(lathe(Piece(), "table", profile, sides=pick(20, 8), grain=0.4, crease=36), turn=np.stack([np.cross(up, side), up, side], 1), at=out * 0.19)
        # The rungs between the legs.
        b = a + math.pi / 2
        high = 0.155 + 0.03 * (n % 2)
        reach = 0.19 - math.sin(lean) * high
        one, other = out * reach, np.array([math.cos(b), 0, math.sin(b)]) * reach
        way = (other - one) / np.linalg.norm(other - one)
        far = np.linalg.norm(other - one)
        rung = lathe(Piece(), "table", [(0.007, 0), (0.0115, far * 0.5), (0.007, far)], sides=pick(14, 6), grain=0.4, crease=60)
        third = np.cross(way, [0, 1, 0])
        p.join(rung, turn=np.stack([np.cross(way, third), way, third], 1), at=one + np.array([0, high, 0]))
    return p


def lamp():
    """A hanging lamp: enamel outside, white inside, a rim and a cap of brass. Its rim is at 0."""
    s = pick(64, 18)
    c = lambda *points: curve(*points, steps=pick(12, 4))
    outer = c((0.205, 0.004), ("c", (0.198, 0.060), (0.150, 0.118), (0.075, 0.150)), ("c", (0.055, 0.158), (0.046, 0.170), (0.044, 0.196)))
    p = lathe(Piece(), "enamel", outer, sides=s, crease=50)
    inner = [(x - 0.004, y - 0.003) for x, y in outer[:-pick(6, 2)]]
    lathe(p, "shade", inner[::-1], sides=s, crease=60)
    lathe(p, "brass", [(0.200, 0.004), (0.200, -0.002), (0.204, -0.005), (0.209, -0.002), (0.209, 0.005), (0.205, 0.008), (0.200, 0.004)], sides=s, crease=50)
    lathe(p, "brass", [(0.047, 0.190), (0.050, 0.194), (0.050, 0.204), (0.044, 0.210), (0.026, 0.216), (0.020, 0.226), (0.020, 0.250), (0.013, 0.262), (0.006, 0.268), (0.003, 0.270)], sides=pick(32, 12), crease=34)
    lathe(p, "cord", [(0.0032, 0.262), (0.0032, 1.6)], sides=pick(10, 6), crease=70)
    lathe(p, "bulb", [(0.034 * math.sin(a) * (1.0 if a < 1.9 else 0.86), 0.062 - 0.040 * math.cos(a)) for a in np.linspace(0, 2.7, pick(14, 7))], sides=pick(24, 10), crease=70)
    return lathe(p, "brass", [(0.0155, 0.096), (0.017, 0.100), (0.017, 0.150)], sides=pick(20, 8), crease=40)


HIGH, WIDE = 2.62, 1.0


def sheet(piece, surface, x0, y0, x1, y1, z, grain, turn=False):
    """A flat piece of wall that looks into the room."""
    a, b, c, d = (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)
    uv = lambda q: (q[1] / grain, q[0] / grain) if turn else (q[0] / grain, -q[1] / grain)
    return piece.add(surface, [[a, b, c], [a, c, d]], [[uv(a), uv(b), uv(c)], [uv(a), uv(c), uv(d)]])


def strip(piece, surface, profile, x0, x1, grain=0.7):
    """A moulding from x0 to x1: `profile` is (out of the wall, up), from below to above."""
    long = 0.0
    for (za, ya), (zb, yb) in zip(profile, profile[1:]):
        step = math.hypot(zb - za, yb - ya)
        a, b, c, d = (x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)
        ua, ub = (x0 / grain, long / grain), (x1 / grain, long / grain)
        uc, ud = (x1 / grain, (long + step) / grain), (x0 / grain, (long + step) / grain)
        piece.add(surface, [[a, b, c], [a, c, d]], [[ua, ub, uc], [ua, uc, ud]])
        long += step
    return piece


def frame(piece, surface, x0, y0, x1, y1, profile, grain=0.7):
    """A moulding around an opening, mitred. `profile`: (from the edge inwards, out of the wall)."""
    corners = [(x0, y0, 1, 1), (x1, y0, -1, 1), (x1, y1, -1, -1), (x0, y1, 1, -1)]
    for n in range(4):
        (ax, ay, asx, asy), (bx, by, bsx, bsy) = corners[n], corners[(n + 1) % 4]
        across = 0.0
        for (ia, za), (ib, zb) in zip(profile, profile[1:]):
            step = math.hypot(ib - ia, zb - za)
            q = [(ax + asx * ia, ay + asy * ia, za), (bx + bsx * ia, by + bsy * ia, za), (bx + bsx * ib, by + bsy * ib, zb), (ax + asx * ib, ay + asy * ib, zb)]
            along = 0 if ay == by else 1
            uv = [(q[0][along] / grain, across / grain), (q[1][along] / grain, across / grain), (q[2][along] / grain, (across + step) / grain), (q[3][along] / grain, (across + step) / grain)]
            piece.add(surface, [[q[0], q[1], q[2]], [q[0], q[2], q[3]]], [[uv[0], uv[1], uv[2]], [uv[0], uv[2], uv[3]]])
            across += step
    return piece


def lower(p):
    """The panelling below, and what runs along above."""
    x0, x1 = -WIDE / 2, WIDE / 2
    strip(p, "panel", [(0.0, 0.0), (0.030, 0.0), (0.030, 0.105), (0.024, 0.118), (0.016, 0.125), (0.016, 0.130)], x0, x1)
    sheet(p, "panel", x0, 0.130, x0 + 0.055, 0.86, 0.016, 0.7, True)
    sheet(p, "panel", x1 - 0.055, 0.130, x1, 0.86, 0.016, 0.7, True)
    sheet(p, "panel", x0 + 0.055, 0.130, x1 - 0.055, 0.19, 0.016, 0.7)
    sheet(p, "panel", x0 + 0.055, 0.80, x1 - 0.055, 0.86, 0.016, 0.7)
    frame(p, "panel", x0 + 0.055, 0.19, x1 - 0.055, 0.80, [(0, 0.016), (0.006, 0.022), (0.014, 0.020), (0.022, 0.006), (0.034, 0.004), (0.075, 0.013)] if REAL else [(0, 0.016), (0.02, 0.0), (0.06, 0.012)])
    inner = 0.075 if REAL else 0.06
    sheet(p, "panel", x0 + 0.055 + inner, 0.19 + inner, x1 - 0.055 - inner, 0.80 - inner, 0.013 if REAL else 0.012, 0.7, True)
    strip(p, "panel", [(0.016, 0.86), (0.022, 0.866), (0.030, 0.884), (0.046, 0.892), (0.046, 0.912), (0.036, 0.918), (0.0, 0.918)] if REAL else [(0.016, 0.86), (0.045, 0.88), (0.045, 0.912), (0.0, 0.918)], x0, x1)
    strip(p, "panel", [(0.0, HIGH - 0.10), (0.012, HIGH - 0.098), (0.016, HIGH - 0.075), (0.050, HIGH - 0.030), (0.060, HIGH - 0.022), (0.060, HIGH)] if REAL else [(0.0, HIGH - 0.09), (0.05, HIGH - 0.02), (0.05, HIGH)], x0, x1)
    return p


def wall():
    p = lower(Piece())
    return sheet(p, "paper", -WIDE / 2, 0.918, WIDE / 2, HIGH - 0.098, 0.0, 1.0)


def window():
    p = lower(Piece())
    x, y0, y1 = 0.36, 1.06, 2.20
    for a, b, c, d in ((-0.5, 0.918, -x, HIGH - 0.09), (x, 0.918, 0.5, HIGH - 0.09), (-x, 0.918, x, y0), (-x, y1, x, HIGH - 0.09)):
        sheet(p, "paper", a, b, c, d, 0.0, 1.0)
    frame(p, "panel", -x - 0.045, y0 - 0.045, x + 0.045, y1 + 0.045, [(0, 0.0), (0, 0.018), (0.010, 0.024), (0.030, 0.022), (0.045, 0.012), (0.045, -0.085)])
    sheet(p, "sky", -x, y0, x, y1, -0.10, 1.0)
    # Two wings with bars.
    for side in (-1, 1):
        a, b = sorted((side * 0.004, side * (x - 0.002)))
        frame(p, "panel", a, y0 + 0.002, b, y1 - 0.002, [(0, -0.085), (0, -0.050), (0.030, -0.050), (0.036, -0.060), (0.036, -0.10)])
        for at in (0.36, 0.68):
            y = y0 + (y1 - y0) * at
            block(p, "panel", (a + 0.030, y - 0.008, -0.095), (b - 0.030, y + 0.008, -0.056), 0.003, 0.7)
    block(p, "panel", (-x - 0.07, y0 - 0.075, -0.02), (x + 0.07, y0 - 0.045, 0.075), 0.006, 0.7)
    # A curtain to each side, hung in folds on a rod.
    folds, rows = pick(64, 18), pick(14, 6)
    for side in (-1, 1):
        t = np.linspace(0, 1, folds + 1)
        points = []
        for row in range(rows + 1):
            v = row / rows
            y = y1 + 0.10 - v * (y1 + 0.10 - 0.96)
            tight = 1 - 0.42 * math.exp(-((v - 0.60) / 0.16) ** 2)
            wide = 0.22 * tight
            out = 0.072 + np.sin(t * TAU * 4.5 + 0.6 * v) * 0.024 * (0.7 + 0.3 * v) * tight
            points.append(np.stack([side * (0.475 - (1 - t) * wide if side > 0 else 0.475 - (1 - t) * wide), np.full_like(t, y), out], 1))
        points = np.array(points)
        if side < 0:
            points = points[:, ::-1]
        uv = np.stack([np.repeat(t[None] * 0.5, rows + 1, 0), points[..., 1]], 2) / 0.25
        corners, maps = grid(points[::-1], uv[::-1])
        p.add("felt", corners, maps, crease=pick(70, 30))
    rod = lathe(Piece(), "brass", [(0.0, -0.50), (0.010, -0.50), (0.010, 0.50), (0.0, 0.50)], sides=pick(16, 8), crease=50)
    return p.join(rod, turn=[[0, 1, 0], [-1, 0, 0], [0, 0, 1]], at=(0, y1 + 0.115, 0.072))


LIST = {"king": king, "queen": queen, "bishop": bishop, "knight": knight, "rook": rook, "pawn": pawn, "man": man, "crowned": crowned, "stone": stone, "cross": cross, "ring": ring,
        "meeple": meeple, "block": cube, "peg": peg, "tile": tile, "die": die, "blank": blank, "chip": chip, "table": table, "stool": stool, "lamp": lamp, "wall": wall, "window": window}


def main():
    global REAL
    for name in ("real", "simple"):
        REAL = name == "real"
        pieces = {}
        for key, make in LIST.items():
            pieces[key] = make()
            low, high = pieces[key].box()
            print(f"{name:7}{key:9}", sum(len(one[0]) for one in pieces[key].whole().values()), "triangles", np.round(low * 1000, 1), np.round(high * 1000, 1))
        print(name, write(f"{sys.argv[1]}/{name}.glb", pieces), "triangles")


if __name__ == "__main__":
    main()
