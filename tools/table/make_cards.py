"""make_cards.py <folder for the sheets> <font for the corners>: draws both decks of the table package, classic.png for
realistic games and simple.png for the others.

Everything on these cards is drawn by the code below: the suits, twelve court cards, joker, back and an empty card with a
frame. The simple deck has larger corners, clearer colours, broader lines and fewer small things. The corners are set in LT Museum Bold (SIL Open Font License), which is only used here and not shipped.
The sheet has 14 columns and 4 rows, see `Look::faces`.
"""
from __future__ import annotations

import math
import sys

from PIL import Image, ImageChops, ImageOps

from pen import Sheet, both, curve, mirror, move, ring

W, H, CELL = 100.0, 140.0, (400, 560)
FINE = 12
PAPER = (250, 247, 239, 255)
INK = (24, 24, 34, 255)
RED, BLACK = (186, 24, 34, 255), (22, 22, 30, 255)
GOLD, PALE_GOLD, SKIN, WHITE = (222, 164, 58, 255), (243, 212, 134, 255), (247, 222, 192, 255), (252, 250, 244, 255)
NAVY, BLUE, WINE, GREEN = (28, 50, 98, 255), (58, 104, 164, 255), (150, 22, 36, 255), (26, 92, 78, 255)
FONT = ""
EASY = False  # the simple deck


# -- the four suits, one unit high, their middle at 0 -----------------------
def heart():
    return [(0.0335 * 0.93 * 16 * math.sin(t) ** 3, -0.0335 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) - 0.075)
            for t in (math.tau * n / (18 if EASY else 90) for n in range(18 if EASY else 90))]


def diamond():
    q = curve((0, -0.56), ("q", (0.13, -0.22), (0.40, 0)), ("q", (0.13, 0.22), (0, 0.56)), ("q", (-0.13, 0.22), (-0.40, 0)), ("q", (-0.13, -0.22), (0, -0.56)))
    return q[:-1]


def stem():
    return curve((0.035, 0.08), ("c", (0.05, 0.30), (0.10, 0.44), (0.22, 0.50)), (-0.22, 0.50), ("c", (-0.10, 0.44), (-0.05, 0.30), (-0.035, 0.08)))


def pip(sheet, suit, x, y, size, colour=None, turn=0.0):
    colour = colour or (RED if suit in (1, 2) else BLACK)
    parts = []
    if suit == 0:
        round_ = 9 if EASY else 48
        parts = [ring(0, -0.25, 0.225, count=round_), ring(-0.245, 0.085, 0.225, count=round_), ring(0.245, 0.085, 0.225, count=round_), [(-0.12, -0.12), (0.12, -0.12), (0.13, 0.16), (-0.13, 0.16)], stem()]
    elif suit == 1:
        parts = [diamond()]
    elif suit == 2:
        parts = [move(heart(), 0, 0.02)]
    else:
        parts = [[(px * 0.98, -py * 0.92 - 0.10) for px, py in heart()], stem()]
    for part in parts:
        sheet.fill(move(part, x, y, size, turn), colour)


# -- number cards ------------------------------------------------------------
LEFT, RIGHT, UP, DOWN = 30.5, 69.5, 27.0, 113.0
THIRD = (DOWN - UP) / 3
SPOTS = {
    2: [(50, UP), (50, DOWN)],
    3: [(50, UP), (50, 70), (50, DOWN)],
    4: [(x, y) for x in (LEFT, RIGHT) for y in (UP, DOWN)],
    5: [(x, y) for x in (LEFT, RIGHT) for y in (UP, DOWN)] + [(50, 70)],
    6: [(x, y) for x in (LEFT, RIGHT) for y in (UP, 70, DOWN)],
    7: [(x, y) for x in (LEFT, RIGHT) for y in (UP, 70, DOWN)] + [(50, 48.5)],
    8: [(x, y) for x in (LEFT, RIGHT) for y in (UP, 70, DOWN)] + [(50, 48.5), (50, 91.5)],
    9: [(x, UP + THIRD * n) for x in (LEFT, RIGHT) for n in range(4)] + [(50, 70)],
    10: [(x, UP + THIRD * n) for x in (LEFT, RIGHT) for n in range(4)] + [(50, UP + THIRD * 0.5), (50, DOWN - THIRD * 0.5)],
}
NAMES = {1: "A", 11: "J", 12: "Q", 13: "K"}


def corners(sheet, suit, rank):
    colour = RED if suit in (1, 2) else BLACK
    for upside in (False, True):
        part = Sheet(W, H, FINE)
        if EASY:
            part.text(13.2, 15.8, NAMES.get(rank, str(rank)), FONT, 28.0, colour, wide=19.0)
            pip(part, suit, 13.2, 36.4, 14.5)
        else:
            part.text(10.3, 13.2, NAMES.get(rank, str(rank)), FONT, 20.5, colour, wide=13.0)
            pip(part, suit, 10.3, 29.0, 11.0)
        sheet.put(part.turned() if upside else part)


def number(suit, rank):
    sheet = Sheet(W, H, FINE, PAPER)
    corners(sheet, suit, rank)
    for x, y in SPOTS[rank]:
        if EASY:
            # Nearer together, so that the large corners stand free.
            x, y = 50 + (x - 50) * 0.84, 70 + (y - 70) * 1.02
        pip(sheet, suit, x, y, 19.5 if EASY else 21.5, turn=math.pi if y > 70.5 else 0.0)
    return sheet


def ace(suit):
    sheet = Sheet(W, H, FINE, PAPER)
    corners(sheet, suit, 1)
    colour = RED if suit in (1, 2) else BLACK
    if EASY:
        pip(sheet, suit, 50, 70, 62.0, colour)
        light = tuple(round(c + (255 - c) * 0.24) for c in colour[:3]) + (255,)
        part = Sheet(W, H, FINE)
        pip(part, suit, 50, 70, 62.0, light)
        sheet.within([(0, 0), (50, 0), (50, H), (0, H)], lambda on: on.put(part))
        return sheet
    # A fine wreath around the large sign: leaves on a ring, and a thin double line.
    r = 30.0
    for n in range(28):
        turn = math.tau * n / 28
        leaf = curve((0, 0), ("q", (1.7, -2.6), (0, -5.6)), ("q", (-1.7, -2.6), (0, 0)))
        for side in (-0.95, 0.95):
            sheet.fill(move(leaf, 50 + math.cos(turn) * r, 70 + math.sin(turn) * r, 1.0, turn + math.pi / 2 + side), GOLD)
    sheet.line(ring(50, 70, r, count=160), colour, 0.42, True)
    sheet.line(ring(50, 70, r - 6.2, count=160), GOLD, 0.35, True)
    sheet.line(ring(50, 70, r + 6.2, count=160), GOLD, 0.35, True)
    pip(sheet, suit, 50, 70, 33.0, colour)
    small = Sheet(W, H, FINE)
    pip(small, suit, 50, 74.0 if suit == 3 else 70, 8.5, PAPER)
    if suit == 3:
        pip(small, suit, 50, 74.0, 5.4, GOLD)
    else:
        pip(small, suit, 50, 70, 5.4, GOLD)
    sheet.put(small)
    return sheet


# -- the courts --------------------------------------------------------------
# Upper halves: drawn from the back to the front, then turned for the lower half.
COURTS = [  # main cloth, second cloth, trimming, hair of king, queen, jack
    (GREEN, WINE, GOLD, (112, 74, 44, 255), (150, 86, 40, 255), (66, 46, 38, 255)),
    (WINE, BLUE, GOLD, (176, 160, 140, 255), (222, 170, 82, 255), (196, 128, 56, 255)),
    (WINE, NAVY, GOLD, (222, 176, 96, 255), (232, 188, 104, 255), (222, 176, 96, 255)),
    (NAVY, WINE, GOLD, (74, 62, 60, 255), (54, 42, 44, 255), (112, 74, 44, 255)),
]
BOX = (18.6, 11.0, 81.4, 129.0)
LINE = 0.62
# The light behind the figures of the simple deck, for each suit.
BEHIND = [(206, 232, 214, 255), (252, 226, 178, 255), (252, 214, 206, 255), (206, 220, 244, 255)]


def robe(sheet, main, second, trim, suit, wide=0.0):
    """Shoulders with a pattern, a broad seam in the middle and sleeves."""
    body = both(curve((50, 46.5), (43.5, 47.5), ("c", (36, 50), (25 - wide, 49.6), (19 - wide, 54.6)), ("c", (16 - wide, 58), (14.6, 64), (14.6, 72)), (50, 72)))
    sheet.fill(body, main)

    def weave(on):
        # Small lozenges with a point in each.
        if EASY:
            for row in range(5):
                for column in range(12):
                    x, y = 14 + column * 7.6 + (row % 2) * 3.8, 48 + row * 6.2
                    on.fill([(x, y - 2.5), (x + 1.9, y), (x, y + 2.5), (x - 1.9, y)], trim)
            return
        for row in range(9):
            for column in range(20):
                x, y = 15 + column * 4.4 + (row % 2) * 2.2, 46 + row * 3.1
                on.shape([(x, y - 2.0), (x + 1.45, y), (x, y + 2.0), (x - 1.45, y)], (0, 0, 0, 0), trim, 0.24)
                on.dot(x, y, 0.42, PALE_GOLD)
    sheet.within(body, weave)
    # Folds of the sleeves.
    for side in (lambda path: path, mirror):
        sleeve = side(curve((33.5, 50.0), ("c", (29.5, 56), (28.5, 63), (29.5, 72)), (14.6, 72), ("c", (14.6, 64), (16, 58), (19, 54.6)), ("c", (23, 51.2), (29, 50.6), (33.5, 50.0))))
        sheet.fill(sleeve, second)
        for n in range(1 if EASY else 0, 5, 2 if EASY else 1):
            x = 18.5 + n * 2.6
            sheet.line(side(curve((x + 1.8, 56.0 - n * 1.0), ("q", (x - 0.4, 64), (x + 0.2, 72)))), trim, 0.9 if EASY else 0.34)
        sheet.line(sleeve, INK, LINE, True)
    sheet.line(body, INK, LINE, True)
    seam = both(curve((50, 48), (45.6, 48), (44.6, 72), (50, 72)))
    sheet.shape(seam, trim, INK, LINE)
    for n in range(4):
        y = 52.6 + n * 5.6
        sheet.shape([(50, y - 2.3), (51.9, y), (50, y + 2.3), (48.1, y)], second if n % 2 else main, INK, 0.36)
        for x in (46.6, 53.4):
            sheet.dot(x, y + 2.8, 0.55, WHITE, INK, 0.2)


def ermine(sheet, trim, deep=5.6):
    collar = both(curve((50, 53.4 + deep * 0.5), ("c", (45, 53 + deep * 0.5), (39, 52 + deep * 0.3), (35.5, 49.6)), ("c", (38, 46.2), (42, 45), (44.5, 44.4)), ("c", (45.5, 47.5), (48, 49.2), (50, 49.4))))
    sheet.shape(collar, WHITE, INK, LINE)
    for x, y in ((39.4, 49.0), (42.6, 51.3), (46.4, 53.2), (43.0, 47.7), (47.0, 50.6)):
        for px in (x, 100 - x):
            sheet.fill(move(curve((0, -0.9), ("q", (0.5, 0.2), (0.75, 1.1)), (0, 0.6), (-0.75, 1.1), ("q", (-0.5, 0.2), (0, -0.9))), px, y), INK)


def face(sheet, brows, lips, soft=False, look=0.35):
    """A calm face, seen from the front, that looks a little aside."""
    jaw = 0.0 if soft else 0.9
    sheet.shape(both(curve((50, 47.6), (46.6, 47.4), ("c", (46.4, 44.4), (45.6, 43.4), (44.6, 42.0)), (50, 42))), SKIN, INK, LINE * 0.8)
    head = both(curve((50, 23.6), ("c", (44.2, 23.6), (41.3, 26.8), (41.3, 31.6)), ("c", (41.3, 36.6), (42.4 - jaw * 0.4, 39.6 + jaw * 0.4), (45.6 - jaw, 43.0)), ("c", (47.2, 44.7), (48.8, 45.3), (50, 45.3))))
    sheet.shape(head, SKIN, INK, LINE * 0.85)
    for side in (-1, 1):
        x = 50 + side * 4.05
        eye = curve((x - 2.0, 33.0), ("q", (x, 31.0), (x + 2.0, 33.0)), ("q", (x, 34.5), (x - 2.0, 33.0)))
        sheet.fill(eye, WHITE)
        sheet.dot(x + look, 32.75, 0.98, (52, 66, 88, 255))
        sheet.dot(x + look, 32.75, 0.46, INK)
        sheet.line(curve((x - 2.15, 33.1), ("q", (x, 30.7), (x + 2.15, 33.1))), INK, 0.55)
        sheet.line(curve((x - 1.3, 34.2), ("q", (x, 34.7), (x + 1.3, 34.2))), INK, 0.2)
        if soft:
            sheet.line([(x + side * 2.05, 33.0), (x + side * 2.9, 32.3)], INK, 0.35)
        sheet.line(curve((x - side * 1.9, 29.6), ("q", (x + side * 0.4, 28.1), (x + side * 2.7, 29.5))), brows, 0.8 if not soft else 0.5)
        sheet.within(head, lambda on, x=x, side=side: on.dot(x + side * 1.0, 36.6, 1.9, (236, 168, 146, 90)))
    sheet.line(curve((50.6, 30.6), ("q", (50.9, 34.4), (51.5, 36.4)), ("q", (50.9, 37.4), (49.6, 37.1))), INK, 0.38)
    lip = curve((47.7, 40.4), ("q", (49.2, 39.4), (50, 39.9)), ("q", (50.8, 39.4), (52.3, 40.4)), ("q", (50, 42.0), (47.7, 40.4)))
    sheet.fill(lip, lips)
    sheet.line(curve((47.4, 40.35), ("q", (50, 40.75), (52.6, 40.35))), INK, 0.3)


def crown(sheet, trim, main, second, tall, points):
    """A band with stones and points with pearls, and the cloth of the cap inside."""
    base, top = 25.4, 25.4 - tall
    cap = both(curve((50, top + 2.2), ("c", (44, top + 2.0), (39.6, top + 4.5), (40.6, base - 1.5)), (50, base - 0.5)))
    sheet.shape(cap, main, INK, LINE * 0.7)
    half = points // 2
    path, pearls = [(38.6, base - 0.8)], []
    span = 13.4
    for n in range(-half, half + 1):
        x = 50 + n * span / half * (1.02 if abs(n) == half else 0.98)
        high = top + (abs(n) / half) ** 2 * 2.6
        path.append((x, high))
        pearls.append((x, high))
        if n < half:
            path.append((50 + (n + 0.5) * span / half * 0.92, base - 3.4))
    path += [(61.4, base - 0.8)]
    path += curve((61.4, base - 0.8), ("q", (50, base + 1.6), (38.6, base - 0.8)))[1:]
    sheet.shape(path, trim, INK, LINE * 0.85)
    band = curve((38.6, base - 1.2), ("q", (50, base + 1.2), (61.4, base - 1.2)), (61.2, base + 1.4), ("q", (50, base + 3.8), (38.8, base + 1.4)))
    sheet.shape(band, PALE_GOLD, INK, LINE * 0.75)
    for n, x in enumerate((42.2, 46.0, 50, 54.0, 57.8)):
        y = base + 1.25 - abs(x - 50) * 0.055 - 0.05
        if n % 2 == 0:
            sheet.shape([(x, y - 1.15), (x + 1.1, y), (x, y + 1.15), (x - 1.1, y)], second, INK, 0.26)
        else:
            sheet.dot(x, y, 0.62, WHITE, INK, 0.24)
    for x, y in pearls:
        sheet.dot(x, y - 0.5, 1.12, WHITE, INK, 0.36)


def curls(sheet, colour, side, longer=0.0):
    """Hair to the shoulders that rolls up at its end."""
    turn = (lambda path: path) if side < 0 else mirror
    lock = turn(curve((43.4, 24.6), ("c", (37.6, 26), (37.2, 33), (37.4, 38)), ("c", (37.4, 42), (36.4, 44.4), (33.6, 45.6 + longer)), ("c", (35.5, 48.8 + longer), (40.5, 48.6 + longer), (42.0, 44.6)), ("c", (42.4, 40), (41.0, 35), (42.0, 29.8))))
    sheet.shape(lock, colour, INK, LINE * 0.85)
    dark = tuple(round(c * 0.62) for c in colour[:3]) + (255,)
    for n in range(3):
        sheet.line(turn(curve((41.8 - n * 1.25, 28.4 + n * 0.4), ("c", (39.6 - n * 0.7, 33), (40.6 - n * 0.8, 40), (39.8 - n * 1.5, 45.2 + longer - n * 0.5)))), dark, 0.36)


def hand(sheet, x, y, turn=0.0, flip=1):
    """A closed hand around something upright."""
    palm = curve((-2.6, 2.4), ("c", (-3.3, 0.6), (-3.2, -1.6), (-2.0, -2.5)), ("c", (-0.6, -3.2), (1.6, -3.0), (2.7, -2.0)), ("c", (3.4, 0), (3.1, 1.8), (2.3, 2.9)), ("q", (0, 3.8), (-2.6, 2.4)))
    put = lambda path: move([(px * flip, py) for px, py in path], x, y, 1.12, turn)
    sheet.shape(put(palm), SKIN, INK, LINE * 0.8)
    for n in range(3):
        sheet.line(put(curve((-2.6, -1.0 + n * 1.3), ("q", (-0.6, -1.5 + n * 1.3), (1.0, -0.9 + n * 1.3)))), INK, 0.36)


def cuff(sheet, x, y, turn, colour, trim):
    sheet.shape(move([(-3.6, 2.4), (3.6, 2.4), (4.6, 7.2), (-4.6, 7.2)], x, y, 1.0, turn), colour, INK, LINE * 0.8)
    sheet.shape(move([(-3.9, 2.2), (3.9, 2.2), (4.1, 4.0), (-4.1, 4.0)], x, y, 1.0, turn), WHITE, INK, LINE * 0.7)
    for n in (-2.2, 0, 2.2):
        sheet.dot(*move([(n, 5.6)], x, y, 1.0, turn)[0], 0.52, trim)


def sword(sheet, x, trim):
    blade = [(x - 1.25, 52), (x - 1.25, 18.5), (x, 14.4), (x + 1.25, 18.5), (x + 1.25, 52)]
    sheet.shape(blade, (206, 212, 220, 255), INK, LINE * 0.75)
    sheet.line([(x, 17.5), (x, 51)], (120, 130, 146, 255), 0.4)
    guard = curve((x - 6.2, 50.4), ("q", (x, 53.6), (x + 6.2, 50.4)), (x + 6.4, 52.6), ("q", (x, 56.2), (x - 6.4, 52.6)))
    sheet.shape(guard, trim, INK, LINE * 0.75)
    for side in (-1, 1):
        sheet.dot(x + side * 6.4, 51.5, 1.3, trim, INK, 0.4)
    sheet.dot(x, 66.4, 2.0, trim, INK, 0.5)


def flower(sheet, x, suit, trim):
    sheet.line(curve((x, 60), ("q", (x + 1.6, 46), (x - 0.4, 33))), GREEN, 1.1)
    for side, y in ((-1, 46.5), (1, 41.5)):
        sheet.shape(move(curve((0, 0), ("q", (3.4, -3.4), (7.0, -2.2)), ("q", (4.0, 1.2), (0, 0))), x + 0.6, y, 0.8, 0 if side > 0 else math.pi * 0.94), GREEN, INK, 0.36)
    red = suit in (1, 2)
    petal = (205, 48, 56, 255) if red else (238, 226, 238, 255)
    for ring_number, (count, far, size) in enumerate(((6, 3.1, 2.7), (5, 1.6, 1.9))):
        for n in range(count):
            a = math.tau * n / count + ring_number * 0.5
            sheet.dot(x - 0.4 + math.cos(a) * far, 29.5 + math.sin(a) * far, size, petal, INK, 0.36)
    sheet.dot(x - 0.4, 29.5, 1.5, trim, INK, 0.36)


def staff(sheet, x, suit, trim, second):
    sheet.shape([(x - 0.9, 70), (x - 0.9, 25), (x + 0.9, 25), (x + 0.9, 70)], (126, 80, 44, 255), INK, LINE * 0.7)
    head = curve((x - 0.9, 34), ("c", (x - 8.5, 32.5), (x - 9, 22), (x - 6.4, 18.6)), ("c", (x - 5.4, 22.4), (x - 3.4, 24), (x - 0.9, 24.6)))
    sheet.shape(head, (206, 212, 220, 255), INK, LINE * 0.75)
    sheet.shape([(x + 0.9, 25.6), (x + 6.4, 28.0), (x + 0.9, 31.0)], (206, 212, 220, 255), INK, LINE * 0.75)
    sheet.shape([(x - 1.6, 25), (x, 13.6), (x + 1.6, 25)], (206, 212, 220, 255), INK, LINE * 0.75)
    sheet.shape(curve((x - 1.5, 36), (x + 1.5, 36), ("q", (x + 4.4, 41), (x + 2.4, 45)), ("q", (x, 41.5), (x - 2.4, 45)), ("q", (x - 4.4, 41), (x - 1.5, 36))), second, INK, 0.42)


def upper(suit, rank):
    main, second, trim, *hairs = COURTS[suit]
    hair = hairs[13 - rank]
    sheet = Sheet(W, H, FINE)
    if rank == 13:
        robe(sheet, main, second, trim, suit, 1.0)
        curls(sheet, hair, -1, -0.4)
        curls(sheet, hair, 1, -0.4)
        ermine(sheet, trim)
        face(sheet, hair, (170, 74, 66, 255), look=-0.35)
        # Beard and moustache, in long waves.
        beard = both(curve((50, 41.7), ("c", (47.6, 41.6), (46.8, 41.4), (46.0, 40.2)), ("c", (44.4, 39.6), (42.6, 37.0), (41.6, 33.4)), ("c", (39.8, 40), (41.0, 46.5), (44.6, 50.2)), ("c", (46.8, 52.8), (48.6, 54.2), (50, 57.0))))
        sheet.shape(beard, hair, INK, LINE * 0.8)
        dark = tuple(round(c * 0.62) for c in hair[:3]) + (255,)
        for n in range(4):
            line = curve((42.4 + n * 1.9, 39.6 + n * 1.0), ("c", (42.6 + n * 1.8, 44), (46.0 + n * 1.0, 47), (46.4 + n * 1.05, 50.6 + n * 1.2)))
            sheet.line(line, dark, 0.38)
            sheet.line(mirror(line), dark, 0.38)
        for turn in (lambda path: path, mirror):
            sheet.shape(turn(curve((50, 38.5), ("c", (47.6, 37.6), (45.4, 38.6), (43.4, 40.8)), ("c", (45.6, 41.4), (48.6, 41.2), (50, 39.8)))), hair, INK, LINE * 0.7)
        sheet.fill(curve((48.3, 41.0), ("q", (50, 40.5), (51.7, 41.0)), ("q", (50, 42.6), (48.3, 41.0))), (170, 74, 66, 255))
        crown(sheet, trim, main if suit != 2 else NAVY, second, 12.4, 5)
        sword(sheet, 25.4, trim)
        cuff(sheet, 25.4, 60.0, 0.0, main, trim)
        hand(sheet, 25.4, 59.6)
    elif rank == 12:
        long = both(curve((50, 22), ("c", (40, 21), (36.6, 28), (36.4, 36)), ("c", (36.2, 43), (33.0, 47), (34.2, 53.5)), ("c", (39.5, 56.5), (44, 52), (44.6, 46)), (50, 46)))
        sheet.shape(long, hair, INK, LINE * 0.85)
        robe(sheet, main, second, trim, suit)
        dark = tuple(round(c * 0.62) for c in hair[:3]) + (255,)
        for turn in (lambda path: path, mirror):
            lock = turn(curve((42.6, 27), ("c", (37.4, 30), (38.2, 38), (37.4, 43)), ("c", (36.8, 48), (34.0, 51), (36.4, 56)), ("c", (40.6, 56.4), (42.6, 52), (42.4, 47)), ("c", (42.6, 41), (40.8, 34), (42.8, 29))))
            sheet.shape(lock, hair, INK, LINE * 0.8)
            for n in range(3):
                sheet.line(turn(curve((41.8 - n * 1.1, 30 + n * 0.6), ("c", (38.8 - n * 0.4, 38), (41.2 - n * 0.9, 45), (38.6 - n * 0.6, 54 - n * 0.8)))), dark, 0.34)
        # Bare shoulders in a broad collar, a chain with a stone.
        neck = both(curve((50, 55.5), ("c", (46, 55), (42.8, 52), (41.8, 48.2)), ("c", (44, 47.6), (45.6, 46.6), (46.2, 44.8)), (50, 44.8)))
        sheet.shape(neck, SKIN, INK, LINE * 0.75)
        frill = both(curve((50, 58.8), ("c", (44.6, 58.4), (40, 54.4), (38.6, 48.4)), (41.8, 47.6), ("c", (42.8, 51.8), (46, 55.0), (50, 55.4))))
        sheet.shape(frill, WHITE, INK, LINE * 0.75)
        for n in range(4):
            a = 0.35 + n * 0.34
            for turn in (lambda path: path, mirror):
                sheet.line(turn([(50 - math.sin(a) * 8.4, 46.8 + math.cos(a) * 8.9), (50 - math.sin(a) * 11.0, 46.6 + math.cos(a) * 12.0)]), INK, 0.3)
        sheet.line(curve((45.0, 48.4), ("q", (50, 54.6), (55.0, 48.4))), trim, 0.6)
        sheet.shape([(50, 50.4), (51.5, 52.3), (50, 54.4), (48.5, 52.3)], second, INK, 0.36)
        face(sheet, dark, (196, 42, 52, 255), soft=True, look=0.35)
        fringe = both(curve((50, 27.2), ("c", (46, 27.4), (43, 29.2), (41.8, 33.4)), ("c", (39.8, 28), (43, 22.6), (50, 22.6))))
        sheet.shape(fringe, hair, INK, LINE * 0.75)
        for x in (41.0, 59.0):
            sheet.dot(x, 37.8, 0.95, trim, INK, 0.3)
        crown(sheet, trim, second, main, 9.6, 7)
        flower(sheet, 75.0, suit, trim)
        cuff(sheet, 75.0, 59.4, 0.0, main, trim)
        hand(sheet, 75.0, 59.0, 0.0, -1)
    else:
        robe(sheet, second, main, trim, suit)
        curls(sheet, hair, -1, -1.8)
        curls(sheet, hair, 1, -1.8)
        collar = both(curve((50, 54.4), (44.0, 56.6), (40.2, 48.4), ("q", (44, 46.4), (45.6, 44.8)), (50, 48.2)))
        sheet.shape(collar, WHITE, INK, LINE * 0.8)
        sheet.line([(50, 48.6), (50, 54.4)], INK, 0.4)
        face(sheet, hair, (188, 78, 70, 255), look=0.35)
        # A flat cap with a band and a long feather.
        cap = curve((38.6, 27.4), ("c", (35.4, 22.6), (37.4, 16.6), (45, 15.6)), ("c", (53, 13.8), (63.6, 16.6), (64.0, 22.4)), ("c", (64.0, 25.2), (62.6, 26.8), (61.4, 27.4)), ("q", (50, 24.2), (38.6, 27.4)))
        plume = curve((41.4, 23.6), ("c", (33, 21), (29.4, 16), (31.0, 12.6)), ("c", (36, 11.6), (43, 14.0), (46.4, 20.4)))
        sheet.shape(cap, main, INK, LINE * 0.9)
        sheet.within(cap, lambda on: [on.line(curve((44 + n * 4.6, 26), ("q", (43.4 + n * 4.8, 20), (47 + n * 3.4, 14))), trim, 0.34) for n in range(4)])
        sheet.shape(curve((38.4, 25.6), ("q", (50, 22.6), (61.6, 25.6)), (61.4, 28.4), ("q", (50, 25.4), (38.6, 28.4))), trim, INK, LINE * 0.75)
        sheet.shape(plume, WHITE, INK, LINE * 0.75)
        sheet.line(curve((43.6, 22.4), ("q", (36, 18), (32.0, 13.4))), INK, 0.3)
        for n in range(5):
            x, y = 42.0 - n * 2.0, 21.6 - n * 1.55
            sheet.line([(x, y), (x + 1.0, y - 3.0 + n * 0.2)], (150, 150, 160, 255), 0.26)
        sheet.dot(43.6, 23.8, 1.4, second, INK, 0.4)
        staff(sheet, 24.6, suit, trim, second)
        cuff(sheet, 24.6, 60.2, 0.0, second, trim)
        hand(sheet, 24.6, 59.8)
    return sheet


def court(suit, rank):
    sheet = Sheet(W, H, FINE, PAPER)
    x0, y0, x1, y1 = BOX
    half = upper(suit, rank)
    # Every other suit looks to the other side; in the simple deck the large corner needs the left one.
    if rank != 12 if EASY else (suit + rank) % 2:
        half.image = ImageOps.mirror(half.image)
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sheet.fill(box, BEHIND[suit] if EASY else (253, 251, 246, 255))
    upper_box = [(x0, y0), (x1, y0), (x1, 70), (x0, 70)]
    sheet.within(upper_box, lambda on: on.put(half))
    sheet.within([(x0, 70), (x1, 70), (x1, y1), (x0, y1)], lambda on: on.put(half.turned()))
    main, second, trim, *_ = COURTS[suit]
    # The sash that joins both halves.
    sheet.shape([(x0, 67.0), (x1, 67.0), (x1, 73.0), (x0, 73.0)], trim, INK, LINE)
    for n in range(12):
        x = x0 + (n + 0.5) * (x1 - x0) / 12
        sheet.shape([(x, 67.9), (x + 2.1, 70), (x, 72.1), (x - 2.1, 70)], main if n % 2 else second, INK, 0.3)
    # The sign stands on the side where nothing is held: the queen has her flower at the other hand.
    side = 25.8 if ((suit + rank) % 2 == 1) != (rank == 12) else 74.2
    if not EASY:
        pip(sheet, suit, side, 18.8, 10.5)
        pip(sheet, suit, 100 - side, 121.2, 10.5, turn=math.pi)
    sheet.line(box, INK, 0.9 if EASY else 0.5, True)
    if not EASY:
        sheet.line([(x0 - 1.1, y0 - 1.1), (x1 + 1.1, y0 - 1.1), (x1 + 1.1, y1 + 1.1), (x0 - 1.1, y1 + 1.1)], trim, 0.34, True)
    # The large corners of the simple deck need a place of their own.
    cover = Sheet(W, H, FINE)
    for upside in (False, True):
        part = Sheet(W, H, FINE)
        if EASY:
            part.fill([(0, 0), (24.4, 0), (24.4, 45.6), (0, 45.6)], PAPER)
            part.line([(x0, 45.6), (24.4, 45.6), (24.4, y0)], INK, 0.9)
        cover.put(part.turned() if upside else part)
    sheet.put(cover)
    corners(sheet, suit, rank)
    return sheet


def joker(red):
    sheet = Sheet(W, H, FINE, PAPER)
    one, other = (WINE, NAVY) if red else (INK, (150, 150, 156, 255))
    trim = GOLD if red else (208, 208, 212, 255)
    ink = INK
    for upside in (False, True):
        part = Sheet(W, H, FINE)
        for n, sign in enumerate("JOKER"):
            part.text(10.8 if EASY else 9.6, 12.0 + n * (12.4 if EASY else 10.6), sign, FONT, 16.0 if EASY else 12.6, RED if red else BLACK)
        sheet.put(part.turned() if upside else part)
    # A wheel of thin rays behind the head.
    for n in range(48):
        a = math.tau * n / 48
        sheet.line([(50 + math.cos(a) * 24, 70 + math.sin(a) * 24), (50 + math.cos(a) * (33 if n % 2 else 36), 70 + math.sin(a) * (33 if n % 2 else 36))], trim, 0.45)
    fool = Sheet(W, H, FINE)
    d = 36.0
    up = lambda path: [(x, y + d) for x, y in path]
    collar = []
    for n in range(8):
        a, b = math.pi * n / 8, math.pi * (n + 0.5) / 8
        collar += [(50 - math.cos(a) * 11, 45 + d + math.sin(a) * 6), (50 - math.cos(b) * 23, 47 + d + math.sin(b) * 16)]
    collar.append((61, 45 + d))
    fool.shape(collar, one, ink, LINE)
    for n in range(8):
        b = math.pi * (n + 0.5) / 8
        fool.dot(50 - math.cos(b) * 23, 47 + d + math.sin(b) * 16, 1.9, trim, ink, 0.45)
        if n % 2:
            a, c = math.pi * n / 8, math.pi * (n + 1) / 8
            fool.shape([(50 - math.cos(a) * 11, 45 + d + math.sin(a) * 6), (50 - math.cos(b) * 23, 47 + d + math.sin(b) * 16), (50 - math.cos(c) * 11, 45 + d + math.sin(c) * 6)], other, ink, LINE)
            fool.dot(50 - math.cos(b) * 23, 47 + d + math.sin(b) * 16, 1.9, trim, ink, 0.45)
    head = Sheet(W, H, FINE)
    face(head, ink, (196, 42, 52, 255) if red else (90, 90, 96, 255), look=0.7)
    head.line(curve((45.4, 39.4), ("q", (50, 44.4), (54.6, 39.4))), ink, 0.6)
    fool.image.alpha_composite(ImageChops.offset(head.image, 0, round(d * FINE)))
    # The cap has three horns with bells.
    left = up(curve((50, 28.4), ("q", (44, 27), (41.0, 31.6)), ("c", (39.6, 26), (34, 22), (24.6, 30.4)), ("c", (25.4, 16), (40, 8.6), (50, 21.4))))
    middle = up(both(curve((50, 4.6), ("c", (45.6, 11), (42.6, 18), (43.6, 27.2)), ("q", (46.6, 26.8), (50, 28.4)))))
    fool.shape(left, one, ink, LINE)
    fool.shape(mirror(left), other, ink, LINE)
    fool.shape(middle, trim, ink, LINE)
    for x, y in ((24.4, 31.8), (75.6, 31.8), (50, 3.6)):
        fool.dot(x, y + d, 2.6, trim, ink, 0.55)
        fool.line([(x, y + d + 0.4), (x, y + d + 2.2)], ink, 0.5)
    sheet.put(fool)
    return sheet


# -- the back -----------------------------------------------------------------
def easy_back(deep=(38, 92, 126, 255), light=(70, 142, 170, 255), third=(246, 196, 92, 255)):
    sheet = Sheet(W, H, FINE, PAPER)
    x0, y0, x1, y1 = 6.4, 6.4, W - 6.4, H - 6.4
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sheet.fill(box, deep)

    def net(on):
        wide, high = 14.53, 15.9
        for row in range(-5, 5):
            for column in range(-4, 4):
                x, y = 50 + (column + 0.5) * wide, 70 + (row + 0.5) * high
                on.fill([(x, y - high / 2), (x + wide / 2, y), (x, y)], light)
                on.fill([(x, y + high / 2), (x - wide / 2, y), (x, y)], light)
                on.fill([(x, y - high * 0.16), (x + wide * 0.16, y), (x, y + high * 0.16), (x - wide * 0.16, y)], third)
    sheet.within(box, net)
    for size, colour in ((30, PAPER), (26.6, deep)):
        sheet.fill([(50, 70 - size * 1.18), (50 + size, 70), (50, 70 + size * 1.18), (50 - size, 70)], colour)
    for n in range(8):
        a, b, c = (math.tau * (n + k) / 8 for k in (0, 0.5, -0.5))
        far = 17.5 if n % 2 == 0 else 11.5
        tip = (50 + math.sin(a) * far, 70 - math.cos(a) * far)
        for side, colour in ((b, third), (c, (214, 150, 52, 255))):
            sheet.fill([(50, 70), (50 + math.sin(side) * 6.0, 70 - math.cos(side) * 6.0), tip], colour)
    return sheet


def back(deep=(118, 20, 34, 255), light=(238, 222, 196, 255)):
    """A woven ornament that looks the same from both ends, inside a white edge."""
    sheet = Sheet(W, H, FINE, PAPER)
    x0, y0, x1, y1 = 5.4, 5.4, W - 5.4, H - 5.4
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sheet.fill(box, deep)

    def net(on):
        step = 8.92
        for row in range(-1, 18):
            for column in range(-1, 12):
                x, y = 50 + (column - 5) * step, 70 + (row - 8) * step
                on.line(ring(x, y, step * 0.72, count=40), light, 0.36, True)
        for row in range(-1, 18):
            for column in range(-1, 12):
                x, y = 50 + (column - 5) * step, 70 + (row - 8) * step
                for n in range(4):
                    a = math.pi / 4 + n * math.pi / 2
                    on.fill(move(curve((0, 0), ("q", (0.85, -1.4), (0, -2.9)), ("q", (-0.85, -1.4), (0, 0))), x, y, 1.0, a), light)
                on.dot(x + step / 2, y + step / 2, 0.62, light)
    sheet.within(box, net)
    for inset, width in ((0.0, 0.7), (1.7, 0.36)):
        sheet.line([(x0 + inset, y0 + inset), (x1 - inset, y0 + inset), (x1 - inset, y1 - inset), (x0 + inset, y1 - inset)], light, width, True)
    # The medal in the middle: a star of sixteen petals.
    sheet.dot(50, 70, 21.5, deep, light, 0.9)
    sheet.line(ring(50, 70, 19.6, count=120), light, 0.34, True)
    for layer, (count, far, size) in enumerate(((16, 18.6, 1.0), (8, 12.6, 1.12))):
        for n in range(count):
            a = math.tau * n / count
            petal = curve((0, 0), ("q", (far * 0.20 * size, -far * 0.58), (0, -far)), ("q", (-far * 0.20 * size, -far * 0.58), (0, 0)))
            sheet.shape(move(petal, 50, 70, 1.0, a), deep if layer == 0 else light, light if layer == 0 else deep, 0.45)
    sheet.dot(50, 70, 3.4, deep, light, 0.7)
    sheet.dot(50, 70, 1.3, light)
    for n in range(16):
        a = math.tau * (n + 0.5) / 16
        sheet.dot(50 + math.cos(a) * 17.6, 70 + math.sin(a) * 17.6, 0.6, light)
    return sheet


def empty(trim=GOLD, ink=INK):
    """A card with an empty frame, for the pictures of a game. The inside is 80 by 120 units."""
    sheet = Sheet(W, H, FINE, PAPER)
    for inset, colour, width in ((7.6, ink, 0.6), (5.9, trim, 0.5)):
        sheet.line([(inset, inset), (W - inset, inset), (W - inset, H - inset), (inset, H - inset)], colour, width, True)
    for x in (5.9, W - 5.9):
        for y in (5.9, H - 5.9):
            sheet.shape([(x, y - 2.0), (x + 2.0, y), (x, y + 2.0), (x - 2.0, y)], trim, ink, 0.3)
    return sheet


def easy_empty():
    sheet = Sheet(W, H, FINE, PAPER)
    sheet.line([(8, 8), (W - 8, 8), (W - 8, H - 8), (8, H - 8)], (70, 142, 170, 255), 1.6, True)
    return sheet


def whole(cards, path):
    out = Image.new("RGB", (CELL[0] * 14, CELL[1] * 4), PAPER[:3])
    for (column, row), card in cards.items():
        out.paste((card.small(*CELL) if isinstance(card, Sheet) else card).convert("RGB"), (column * CELL[0], row * CELL[1]))
    out.save(path, optimize=True)
    return out


def easy():
    """From here on everything is drawn for the simple deck."""
    global EASY, PAPER, INK, RED, BLACK, GOLD, PALE_GOLD, SKIN, NAVY, BLUE, WINE, GREEN, LINE, BOX, COURTS
    EASY, PAPER = True, (255, 252, 243, 255)
    INK = BLACK = (43, 47, 72, 255)
    RED = WINE = (222, 66, 60, 255)
    GOLD, PALE_GOLD, SKIN = (248, 190, 78, 255), (255, 222, 146, 255), (250, 212, 176, 255)
    NAVY, BLUE, GREEN = (52, 84, 156, 255), (76, 140, 204, 255), (44, 140, 112, 255)
    LINE, BOX = 1.0, (13.5, 11.0, 86.5, 129.0)
    COURTS = [
        (GREEN, RED, GOLD, (128, 84, 56, 255), (176, 100, 52, 255), (92, 66, 58, 255)), (BLUE, RED, GOLD, (196, 184, 168, 255), (240, 192, 100, 255), (212, 142, 70, 255)),
        (RED, NAVY, GOLD, (240, 196, 112, 255), (244, 206, 124, 255), (232, 178, 92, 255)), (NAVY, BLUE, GOLD, (98, 88, 92, 255), (74, 62, 72, 255), (128, 84, 56, 255)),
    ]


def main():
    global FONT
    folder, FONT = sys.argv[1], sys.argv[2]
    deck(folder, "classic")
    easy()
    deck(folder, "simple")


def deck(folder, name):
    cards = {}
    for suit in range(4):
        cards[0, suit] = ace(suit)
        for rank in range(2, 11):
            cards[rank - 1, suit] = number(suit, rank)
        for rank in (11, 12, 13):
            cards[rank - 1, suit] = court(suit, rank)
    cards[13, 0], cards[13, 1], cards[13, 2], cards[13, 3] = joker(True), easy_back() if EASY else back(), easy_empty() if EASY else empty(), joker(False)
    whole(cards, f"{folder}/{name}.png")


if __name__ == "__main__":
    main()
