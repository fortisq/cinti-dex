"""make_signs.py <folder for the picture> <file for the widths>: letters and digits for the tiles of the table package, signs.png.

Every sign is a few lines and bows with a round pen, drawn by the code below: no font is used. The sheet has 8 columns and 5 rows,
white on nothing, so that the game says the colour. How wide each sign is goes into `signs.rs` of the crate.
"""
from __future__ import annotations

import math
import sys

from PIL import Image, ImageDraw

ORDER = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-!?"
COLUMNS, ROWS, CELL, FINE = 8, 5, 128, 4
PEN = 0.155          # how thick the pen is; a sign is 1 high
HIGH = 0.74          # how much of its cell a sign is high


def bow(x, y, rx, ry, start, end, steps=28):
    """Part of an ellipse; 0 is to the right, 90 is down."""
    return [(x + rx * math.cos(math.radians(start + (end - start) * n / steps)), y + ry * math.sin(math.radians(start + (end - start) * n / steps))) for n in range(steps + 1)]


# Each sign: how wide it is, and its lines from the upper left corner, 0 to 1 downwards, along the middle of the pen.
W = 0.52
SIGNS = {
    "0": (W, [bow(W / 2, 0.5, W / 2, 0.5, 0, 360)]),
    "1": (0.26, [[(0, 0.2), (0.24, 0), (0.24, 1)]]),
    "2": (W, [bow(W / 2, 0.27, W / 2, 0.27, 190, 385) + [(0, 1), (W, 1)]]),
    "3": (W, [bow(W / 2, 0.24, W * 0.46, 0.24, 200, 450) + bow(W / 2, 0.735, W / 2, 0.265, 270, 520)]),
    "4": (0.58, [[(0.42, 1), (0.42, 0), (0, 0.72), (0.58, 0.72)]]),
    "5": (W, [[(W * 0.92, 0), (0.07, 0), (0.03, 0.46)] + bow(W * 0.46, 0.68, W * 0.54, 0.32, 222, 508)]),
    "6": (W, [[(W * 0.70, 0), (W * 0.05, 0.57)], bow(W / 2, 0.69, W / 2, 0.31, 0, 360)]),
    "7": (W, [[(0, 0), (W, 0), (W * 0.36, 1)]]),
    "8": (W, [bow(W / 2, 0.235, W * 0.43, 0.235, 0, 360), bow(W / 2, 0.735, W / 2, 0.265, 0, 360)]),
    "9": (W, [[(W * 0.30, 1), (W * 0.95, 0.43)], bow(W / 2, 0.31, W / 2, 0.31, 0, 360)]),
    "A": (0.62, [[(0, 1), (0.31, 0), (0.62, 1)], [(0.11, 0.68), (0.51, 0.68)]]),
    "B": (W, [[(0, 0), (0, 1)], [(0, 0), (0.24, 0)] + bow(0.24, 0.24, 0.23, 0.24, 270, 450) + [(0, 0.48)], [(0.26, 0.48)] + bow(0.26, 0.74, 0.26, 0.26, 270, 450) + [(0, 1)]]),
    "C": (0.56, [bow(0.33, 0.5, 0.33, 0.5, 312, 48)]),
    "D": (0.56, [[(0, 0), (0.18, 0)] + bow(0.18, 0.5, 0.38, 0.5, 270, 450) + [(0, 1), (0, 0)]]),
    "E": (0.46, [[(0.46, 0), (0, 0), (0, 1), (0.46, 1)], [(0, 0.49), (0.40, 0.49)]]),
    "F": (0.44, [[(0.44, 0), (0, 0), (0, 1)], [(0, 0.49), (0.38, 0.49)]]),
    "G": (0.60, [bow(0.33, 0.5, 0.33, 0.5, 312, 20) + [(0.62, 0.56), (0.36, 0.56)]]),
    "H": (0.54, [[(0, 0), (0, 1)], [(0.54, 0), (0.54, 1)], [(0, 0.49), (0.54, 0.49)]]),
    "I": (0.0, [[(0, 0), (0, 1)]]),
    "J": (0.38, [[(0.38, 0), (0.38, 0.72)] + bow(0.17, 0.72, 0.21, 0.28, 0, 150)]),
    "K": (0.54, [[(0, 0), (0, 1)], [(0.50, 0), (0.02, 0.56)], [(0.18, 0.40), (0.54, 1)]]),
    "L": (0.44, [[(0, 0), (0, 1), (0.44, 1)]]),
    "M": (0.70, [[(0, 1), (0, 0), (0.35, 0.62), (0.70, 0), (0.70, 1)]]),
    "N": (0.56, [[(0, 1), (0, 0), (0.56, 1), (0.56, 0)]]),
    "O": (0.64, [bow(0.32, 0.5, 0.32, 0.5, 0, 360)]),
    "P": (0.50, [[(0, 1), (0, 0), (0.22, 0)] + bow(0.22, 0.28, 0.28, 0.28, 270, 450) + [(0, 0.56)]]),
    "Q": (0.64, [bow(0.32, 0.5, 0.32, 0.5, 0, 360), [(0.38, 0.72), (0.64, 1.02)]]),
    "R": (0.52, [[(0, 1), (0, 0), (0.22, 0)] + bow(0.22, 0.27, 0.27, 0.27, 270, 450) + [(0, 0.54)], [(0.24, 0.54), (0.52, 1)]]),
    "S": (0.50, [bow(0.25, 0.25, 0.24, 0.25, 325, 90) + bow(0.25, 0.75, 0.25, 0.25, 270, 505)]),
    "T": (0.56, [[(0, 0), (0.56, 0)], [(0.28, 0), (0.28, 1)]]),
    "U": (0.54, [[(0, 0), (0, 0.72)] + bow(0.27, 0.72, 0.27, 0.28, 180, 0) + [(0.54, 0)]]),
    "V": (0.60, [[(0, 0), (0.30, 1), (0.60, 0)]]),
    "W": (0.86, [[(0, 0), (0.21, 1), (0.43, 0.22), (0.65, 1), (0.86, 0)]]),
    "X": (0.56, [[(0, 0), (0.56, 1)], [(0.56, 0), (0, 1)]]),
    "Y": (0.58, [[(0, 0), (0.29, 0.52), (0.58, 0)], [(0.29, 0.52), (0.29, 1)]]),
    "Z": (0.52, [[(0, 0), (0.52, 0), (0, 1), (0.52, 1)]]),
    "+": (0.50, [[(0, 0.52), (0.50, 0.52)], [(0.25, 0.27), (0.25, 0.77)]]),
    "-": (0.34, [[(0, 0.52), (0.34, 0.52)]]),
    "!": (0.0, [[(0, 0), (0, 0.66)], [(0, 1), (0, 1.0)]]),
    "?": (0.44, [bow(0.22, 0.24, 0.22, 0.24, 190, 400) + [(0.22, 0.52), (0.22, 0.68)], [(0.22, 1), (0.22, 1.0)]]),
}


def main():
    wide = CELL * FINE
    ink = Image.new("L", (COLUMNS * wide, ROWS * wide), 0)
    pen = ImageDraw.Draw(ink)
    size = HIGH * wide / (1 + PEN)          # from the middle of the pen above to its middle below
    thick = PEN * size
    for number, sign in enumerate(ORDER):
        width, lines = SIGNS[sign]
        left = (number % COLUMNS + 0.5) * wide - width * size / 2
        top = (number // COLUMNS + 0.5) * wide - size / 2
        for line in lines:
            points = [(left + x * size, top + y * size) for x, y in line]
            pen.line(points, fill=255, width=round(thick), joint="curve")
            for x, y in points:
                pen.ellipse([x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2], fill=255)
    ink = ink.resize((COLUMNS * CELL, ROWS * CELL), Image.LANCZOS)
    sheet = Image.new("RGBA", ink.size, (255, 255, 255, 0))
    sheet.putalpha(ink)
    sheet.save(f"{sys.argv[1]}/signs.png", optimize=True)
    # As parts of a cell, with the pen on both sides.
    widths = ", ".join(f"{(SIGNS[sign][0] + PEN) / (1 + PEN) * HIGH:.3f}" for sign in ORDER)
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as file:
        file.write("//! Written by tools/table/make_signs.py: which sign stands where on `signs.png`, and how wide it is in parts of its cell.\n"
                   f'pub(crate) const ORDER: &str = "{ORDER}";\npub(crate) const COLUMNS: usize = {COLUMNS};\npub(crate) const ROWS: usize = {ROWS};\n'
                   f"/// How much of its cell a sign is high.\npub(crate) const HIGH: f32 = {HIGH};\npub(crate) const WIDTHS: [f32; {len(ORDER)}] = [{widths}];\n")


if __name__ == "__main__":
    main()
