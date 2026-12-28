"""A pen for printed things: smooth paths, fills, outlines and patterns, drawn large and made small. For the cards of the table package."""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFont


def curve(*points, steps=18):
    """A path through commands: a point is a corner, ("c", a, b, to) a curve with two handles, ("q", a, to) one with one."""
    out = [points[0]]
    for one in points[1:]:
        if one[0] == "c":
            p, a, b, q = out[-1], *one[1:]
            out += [tuple((1 - t) ** 3 * p[k] + 3 * (1 - t) ** 2 * t * a[k] + 3 * (1 - t) * t * t * b[k] + t ** 3 * q[k] for k in (0, 1))
                    for t in (n / steps for n in range(1, steps + 1))]
        elif one[0] == "q":
            p, a, q = out[-1], *one[1:]
            out += [tuple((1 - t) ** 2 * p[k] + 2 * (1 - t) * t * a[k] + t * t * q[k] for k in (0, 1)) for t in (n / steps for n in range(1, steps + 1))]
        else:
            out.append(one)
    return out


def mirror(path, middle=50.0):
    """The same path on the other side."""
    return [(2 * middle - x, y) for x, y in path]


def both(path, middle=50.0):
    """One half of a shape and its mirror image: a whole shape."""
    return list(path) + mirror(path, middle)[::-1]


def move(path, dx=0.0, dy=0.0, size=1.0, turn=0.0):
    c, s = math.cos(turn), math.sin(turn)
    return [((x * c - y * s) * size + dx, (x * s + y * c) * size + dy) for x, y in path]


def ring(x, y, r, r2=None, count=48):
    return [(x + math.cos(math.tau * n / count) * r, y + math.sin(math.tau * n / count) * (r2 or r)) for n in range(count)]


class Sheet:
    """A drawing `wide` by `high` units, `fine` points for each unit."""

    def __init__(self, wide, high, fine, paper=None):
        self.wide, self.high, self.fine = wide, high, fine
        self.image = Image.new("RGBA", (round(wide * fine), round(high * fine)), paper or (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    def at(self, path):
        return [(x * self.fine, y * self.fine) for x, y in path]

    def fill(self, path, colour):
        self.draw.polygon(self.at(path), fill=colour)

    def line(self, path, colour, width=0.5, closed=False):
        path = self.at(list(path) + [path[0]] if closed else path)
        w = max(1, round(width * self.fine))
        self.draw.line(path, fill=colour, width=w, joint="curve")
        for x, y in (path[0], path[-1]):
            self.draw.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=colour)

    def shape(self, path, colour, ink=None, width=0.5):
        self.fill(path, colour)
        if ink:
            self.line(path, ink, width, True)

    def dot(self, x, y, r, colour, ink=None, width=0.4):
        self.shape(ring(x, y, r), colour, ink, width)

    def within(self, path, paint):
        """What `paint(sheet)` draws, but only inside of the path."""
        other = Sheet(self.wide, self.high, self.fine)
        paint(other)
        mask = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(mask).polygon(self.at(path), fill=255)
        other.image.putalpha(ImageChops.multiply(other.image.getchannel("A"), mask))
        self.image.alpha_composite(other.image)

    def text(self, x, y, words, font, size, colour, wide=None, spread=0.0):
        """In the middle of a point; `wide` narrows it to so many units."""
        type_ = ImageFont.truetype(font, round(size * self.fine))
        box = [type_.getbbox(sign) for sign in words]
        gap = spread * self.fine
        long = sum(b[2] - b[0] for b in box) + gap * (len(words) - 1)
        high = max(b[3] for b in box) - min(b[1] for b in box)
        glyphs = Image.new("L", (max(1, round(long)), high), 0)
        pen, x0, top = ImageDraw.Draw(glyphs), 0.0, min(b[1] for b in box)
        for sign, b in zip(words, box):
            pen.text((round(x0 - b[0]), -top), sign, font=type_, fill=255)
            x0 += b[2] - b[0] + gap
        if wide and glyphs.width > wide * self.fine:
            glyphs = glyphs.resize((round(wide * self.fine), glyphs.height), Image.LANCZOS)
        plate = Image.new("RGBA", glyphs.size, colour)
        plate.putalpha(glyphs)
        self.image.alpha_composite(plate, (round(x * self.fine - glyphs.width / 2), round(y * self.fine - glyphs.height / 2)))

    def put(self, other, x=0.0, y=0.0):
        self.image.alpha_composite(other.image if isinstance(other, Sheet) else other, (round(x * self.fine), round(y * self.fine)))

    def turned(self):
        """The same drawing upside down."""
        out = Sheet(self.wide, self.high, self.fine)
        out.image = self.image.rotate(180)
        out.draw = ImageDraw.Draw(out.image)
        return out

    def small(self, wide, high):
        return self.image.resize((wide, high), Image.LANCZOS)
