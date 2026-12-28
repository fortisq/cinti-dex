"""Paints a vehicle: colour, normal and occlusion-roughness-metal pictures, worked out for every point of its skin.

Nothing is drawn by hand and no picture is used. Every texel knows where it is on the vehicle (metres), which way it looks,
what it is made of, how open it lies and whether it is an edge; dust, chips, soot and rust follow from that.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

KINDS = ("paint", "rubber", "track", "canvas", "glass", "dark", "wood", "gunmetal", "rope", "lamp", "bare")


def linear(red, green, blue):
    value = np.array([red, green, blue], np.float32) / 255
    return np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4).astype(np.float32)


def screen(value):
    value = np.clip(value, 0, 1)
    return np.where(value <= 0.0031308, value * 12.92, 1.055 * value ** (1 / 2.4) - 0.055)


def step(low, high, value):
    part = np.clip((value - low) / (high - low), 0, 1)
    return part * part * (3 - 2 * part)


def noise(place, size, seed=0, octaves=1):
    """Smooth noise in space, 0..1, features about `size` metres (one number, or one for each axis)."""
    made, share, whole = np.zeros(len(place), np.float32), 1.0, 0.0
    for octave in range(octaves):
        spot = place / (np.array(size, np.float32) / 2 ** octave) + 57.3 * (seed + octave * 17)
        cell = np.floor(spot).astype(np.int64)
        part = (spot - cell).astype(np.float32)
        part = part * part * (3 - 2 * part)
        value = np.zeros(len(place), np.float32)
        for corner in range(8):
            off = [(corner >> k) & 1 for k in range(3)]
            key = ((cell[:, 0] + off[0]) * 73856093) ^ ((cell[:, 1] + off[1]) * 19349663) ^ ((cell[:, 2] + off[2]) * 83492791) ^ ((seed + octave) * 2654435761)
            key = (key ^ (key >> 13)) * 1274126177 & 0x7FFFFFFF
            key = (key ^ (key >> 16)) & 0xFFFF
            much = np.ones(len(place), np.float32)
            for k in range(3):
                much *= part[:, k] if off[k] else 1 - part[:, k]
            value += much * (key.astype(np.float32) / 65535)
        made += value * share
        whole += share
        share *= 0.5
    return made / whole


class Skin:
    """The unfolded surface: for each covered texel its place, direction, part and kind."""

    def __init__(self, folder: Path, side: int = 2048):
        shape = np.load(Path(folder) / "shape.npz")
        self.side = side
        self.marks = json.loads((Path(folder) / "marks.json").read_text(encoding="utf-8"))
        owner = raster(shape["skin_uv"], side)
        self.flat = np.flatnonzero(owner["triangle"].ravel() >= 0)
        self.spot = np.full(side * side, -1, np.int64)
        self.spot[self.flat] = np.arange(len(self.flat))
        triangle, a, b = (owner[key].ravel()[self.flat] for key in ("triangle", "a", "b"))
        c = 1 - a - b
        mix = lambda rows: rows[triangle, 0] * a[:, None] + rows[triangle, 1] * b[:, None] + rows[triangle, 2] * c[:, None]
        self.place, normal = mix(shape["skin_place"]), mix(shape["skin_normal"])
        self.normal = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-6)
        self.part, self.island = shape["skin_part"][triangle], shape["skin_island"][triangle]
        self.kind, self.node = shape["part_kind"][self.part], shape["part_node"][self.part]
        self.metres = shape["skin_metres"][triangle] / side
        light = np.load(Path(folder) / "light.npz")
        baked = light["open"].shape[0]
        for name in ("open", "cavity", "edge"):
            picture = light[name].astype(np.float32)
            if baked != side:
                picture = picture[np.ix_(np.arange(side) * baked // side, np.arange(side) * baked // side)]
            setattr(self, name, picture.ravel()[self.flat])
        self.height, self.kept = np.zeros(len(self.flat), np.float32), {}
        self._blocks()

    def noise(self, size, seed=0, octaves=1):
        """The same noise serves every paint of a vehicle: worked out once, kept as half numbers."""
        key = (size, seed, octaves)
        if key not in self.kept:
            self.kept[key] = noise(self.place, size, seed, octaves).astype(np.float16)
        return self.kept[key].astype(np.float32)

    def _blocks(self, size=32):
        """Texels in small squares with their boxes in space, to find those near a mark quickly."""
        y, x = np.divmod(self.flat, self.side)
        square = (y // size) * (self.side // size) + x // size
        order = np.argsort(square, kind="stable")
        cuts = np.flatnonzero(np.diff(square[order])) + 1
        self.groups = np.split(order, cuts)
        self.low = np.array([self.place[group].min(axis=0) for group in self.groups])
        self.high = np.array([self.place[group].max(axis=0) for group in self.groups])

    def near(self, low, high):
        hit = np.flatnonzero(((self.low <= high) & (self.high >= low)).all(axis=1))
        if not len(hit):
            return np.zeros(0, np.int64)
        found = np.concatenate([self.groups[k] for k in hit])
        place = self.place[found]
        return found[((place >= low) & (place <= high)).all(axis=1)]

    def slope(self):
        """The normal map: (n, 3) in the axes of the picture."""
        grid = np.zeros(self.side * self.side, np.float32)
        grid[self.flat] = self.height
        lands = np.full(self.side * self.side, -1, np.int64)
        lands[self.flat] = self.island
        made = np.zeros((len(self.flat), 3), np.float32)
        y, x = np.divmod(self.flat, self.side)
        for axis, (dy, dx) in enumerate(((0, 1), (1, 0))):
            total, count = np.zeros(len(self.flat), np.float32), np.zeros(len(self.flat), np.float32)
            for sign in (1, -1):
                ny, nx = np.clip(y + dy * sign, 0, self.side - 1), np.clip(x + dx * sign, 0, self.side - 1)
                other = ny * self.side + nx
                same = lands[other] == self.island
                total += np.where(same, (grid[other] - self.height) * sign, 0)
                count += same
            lean = total / np.maximum(count, 1) / self.metres
            made[:, axis] = -lean if axis == 0 else lean
        made[:, 2] = 1
        return made / np.linalg.norm(made, axis=1, keepdims=True)

    def picture(self, value, mode=None):
        """Values of the texels -> a picture, with the islands grown a little so that no seam shows."""
        value = value.reshape(len(self.flat), -1)
        whole = np.zeros((self.side * self.side, value.shape[1]), np.float32)
        whole[:] = value.mean(axis=0)
        whole[self.flat] = value
        have = self.spot >= 0
        whole, have = whole.reshape(self.side, self.side, -1), have.reshape(self.side, self.side)
        for _ in range(6):
            total, count = np.zeros_like(whole), np.zeros(have.shape, np.float32)
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                total += np.roll(whole * have[..., None], (dy, dx), (0, 1))
                count += np.roll(have, (dy, dx), (0, 1))
            new = ~have & (count > 0)
            whole[new] = total[new] / count[new][:, None]
            have = have | new
        return whole


def raster(uv, side):
    """Which triangle lies on each texel, and where in it."""
    triangle = np.full((side, side), -1, np.int32)
    first, second = np.zeros((side, side), np.float32), np.zeros((side, side), np.float32)
    spots = np.stack([uv[..., 0] * side - 0.5, (1 - uv[..., 1]) * side - 0.5], axis=2).astype(np.float64)
    for number, ((x0, y0), (x1, y1), (x2, y2)) in enumerate(spots.tolist()):
        area = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(area) < 1e-9:
            continue
        left, right = max(0, int(min(x0, x1, x2))), min(side - 1, int(max(x0, x1, x2)) + 1)
        top, low = max(0, int(min(y0, y1, y2))), min(side - 1, int(max(y0, y1, y2)) + 1)
        y, x = np.mgrid[top:low + 1, left:right + 1]
        a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / area
        b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / area
        slack = 0.35 / max(1.0, abs(area) ** 0.5)
        inside = (a >= -slack) & (b >= -slack) & (a + b <= 1 + slack)
        exact = (a >= 0) & (b >= 0) & (a + b <= 1)
        room = triangle[top:low + 1, left:right + 1]
        take = inside & ((room < 0) | exact)
        room[take] = number
        first[top:low + 1, left:right + 1][take] = np.clip(a[take], 0, 1)
        second[top:low + 1, left:right + 1][take] = np.clip(b[take], 0, 1)
    return {"triangle": triangle, "a": first, "b": second}


# -- small things that have no triangles -------------------------------------------------------------

def details(skin: Skin) -> dict:
    """Bolts, weld seams and grooves into the height; where they are, for the dirt."""
    count = len(skin.flat)
    rim, bead, line = np.zeros(count, np.float32), np.zeros(count, np.float32), np.zeros(count, np.float32)
    for x, y, z, nx, ny, nz, radius, high in skin.marks["bolts"]:
        at, out, reach = np.array([x, y, z]), np.array([nx, ny, nz]), radius * 2.0
        near = skin.near(at - reach - 0.02, at + reach + 0.02)
        near = near[(skin.normal[near] @ out) > 0.6]
        away = skin.place[near] - at
        deep = np.abs(away @ out)
        flat = np.sqrt(np.maximum((away ** 2).sum(axis=1) - deep ** 2, 0))
        near, flat = near[deep < 0.03], flat[deep < 0.03]
        head = 1 - step(radius * 0.72, radius * 1.05, flat)
        skin.height[near] = np.maximum(skin.height[near], head * high)
        rim[near] = np.maximum(rim[near], np.exp(-((flat - radius * 1.15) / (radius * 0.40)) ** 2))
    for (ax, ay, az, bx, by, bz, wide, size), store in [(row, bead) for row in skin.marks["welds"]] + [(row, line) for row in skin.marks["grooves"]]:
        a, b = np.array([ax, ay, az]), np.array([bx, by, bz])
        long = np.linalg.norm(b - a)
        if long < 1e-6:
            continue
        reach = wide * 2.5 + 0.01
        near = skin.near(np.minimum(a, b) - reach, np.maximum(a, b) + reach)
        along = (skin.place[near] - a) @ (b - a) / long
        away = np.linalg.norm(skin.place[near] - a - np.clip(along, 0, long)[:, None] * (b - a) / long, axis=1)
        near, along, away = near[away < reach], along[away < reach], away[away < reach]
        half = np.maximum(wide, skin.metres[near] * 1.1)
        body = np.clip(1 - (away / half) ** 2, 0, 1)
        if store is bead:
            ripple = 0.72 + 0.28 * np.abs(np.sin(along * np.pi / 0.022))
            skin.height[near] = np.maximum(skin.height[near], body * ripple * size)
        else:
            skin.height[near] = np.minimum(skin.height[near], -np.sqrt(body) * size)
        store[near] = np.maximum(store[near], body)
    return {"rim": rim, "bead": bead, "line": line, "run": streaks(skin)}


def streaks(skin: Skin) -> np.ndarray:
    """Dirty water that ran down from bolts, handles and seams on every wall that leans enough."""
    luck, made = np.random.default_rng(3), np.zeros(len(skin.flat), np.float32)
    starts = [(np.array(row[:3]), np.array(row[3:6]), row[6]) for row in skin.marks["bolts"]]
    for x0, y0, z0, x1, y1, z1, _, size in skin.marks["welds"] + skin.marks["grooves"]:
        if not size:                                                  # only a painted line
            continue
        a, b = np.array([x0, y0, z0]), np.array([x1, y1, z1])
        for part in luck.random(int(np.linalg.norm(b - a) / 0.09)):
            starts.append((a + (b - a) * part, None, luck.uniform(0.010, 0.026)))
    for at, out, radius in starts:
        if luck.random() < 0.15:
            continue
        long, wide = luck.uniform(0.14, 0.60), max(0.010, radius * luck.uniform(0.8, 1.6))
        if out is None:
            long *= 0.6
            low, high = at - long, at + [long, long, 0.02]
        else:                                                      # the wall is known, so is the way the water takes
            way = np.array([out[0] * out[2], out[1] * out[2], out[2] ** 2 - 1])
            end = at + way / max(np.linalg.norm(way), 1e-6) * long
            low, high = np.minimum(at, end) - wide - 0.02, np.maximum(at, end) + wide + 0.02
        near = skin.near(low, high)
        near = near[(np.abs(skin.normal[near, 2]) < 0.94) & ((skin.normal[near] @ out > 0.8) if out is not None else True)]
        if not len(near):
            continue
        normal, away = skin.normal[near], skin.place[near] - at
        down = np.stack([normal[:, 0] * normal[:, 2], normal[:, 1] * normal[:, 2], normal[:, 2] ** 2 - 1], axis=1)
        down /= np.maximum(np.linalg.norm(down, axis=1, keepdims=True), 1e-6)
        along = (away * down).sum(axis=1)
        aside = np.linalg.norm(away - along[:, None] * down, axis=1)
        body = step(0.0, 0.02, along) * (1 - np.clip(along / long, 0, 1)) ** 0.7 * step(wide + skin.metres[near] * 0.9, wide * 0.3, aside)
        made[near] = np.maximum(made[near], body * luck.uniform(0.45, 1.0))
    return made


def soot_of(skin: Skin) -> np.ndarray:
    made = np.zeros(len(skin.flat), np.float32)
    for x, y, z, radius, strength, *stretch in skin.marks["soot"]:
        away = (skin.place - np.array([x, y, z], np.float32)) * np.array(stretch, np.float32) / radius
        made = np.maximum(made, strength * np.exp(-(away ** 2).sum(axis=1)))
    return made


# -- the paints --------------------------------------------------------------------------------------

LOOKS = {
    "sand": {"paint": linear(146, 138, 110), "dust": linear(188, 160, 118), "mud": linear(142, 114, 80), "dusty": 0.85, "chips": 1.0},
    "green": {"paint": linear(104, 112, 76), "second": linear(112, 88, 62), "third": linear(48, 50, 45), "dust": linear(140, 124, 95), "mud": linear(92, 74, 53), "dusty": 0.62, "chips": 1.0},
    "winter": {"paint": linear(74, 80, 57), "wash": linear(210, 213, 211), "dust": linear(140, 132, 118), "mud": linear(84, 72, 58), "dusty": 0.50, "chips": 1.0},
    "desert": {"paint": linear(152, 142, 113), "dust": linear(188, 160, 118), "mud": linear(142, 114, 80), "dusty": 0.80, "chips": 0.8, "wood": linear(124, 106, 82)},
    "army": {"paint": linear(88, 92, 62), "wood": linear(112, 96, 74), "dust": linear(140, 124, 95), "mud": linear(92, 74, 53), "dusty": 0.62, "chips": 0.8},
    "army-snow": {"paint": linear(84, 89, 62), "wood": linear(108, 94, 74), "dust": linear(128, 120, 104), "mud": linear(74, 62, 48), "dusty": 0.42, "chips": 0.8, "snowed": True},
    "burnt": {"paint": linear(120, 108, 84), "dust": linear(150, 132, 104), "mud": linear(104, 84, 60), "dusty": 0.45, "chips": 1.0, "burnt": True},
}


def coat(skin: Skin, look: str, marks: dict, soot: np.ndarray) -> dict:
    """Colour (linear), roughness, metal and the height that dirt adds."""
    told, p, n = LOOKS[look], skin.place, skin.normal
    count = len(p)
    kind = {name: skin.kind == number for number, name in enumerate(KINDS)}
    z, up = p[:, 2], np.clip(n[:, 2], 0, 1)
    upright = 1 - np.abs(n[:, 2])
    big, middle, small, fine = skin.noise(1.3, 1, 3), skin.noise(0.35, 2, 3), skin.noise(0.07, 3, 3), skin.noise(0.018, 4, 2)
    # the noise keeps near its middle (nine tenths lie between 0.34 and 0.67): for shades of colour it is spread out
    broad, patchy = (np.clip((one - 0.5) * 2.4 + 0.5, 0, 1) for one in (big, middle))
    convex, corner = step(0.70, 0.93, skin.cavity), np.clip(1 - skin.cavity, 0, 1)
    edge = np.clip((1 - skin.edge - 0.010) / 0.045, 0, 1) * convex
    tint = np.random.default_rng(5).normal(0, 1, int(skin.part.max()) + 1).astype(np.float32)[skin.part]
    colour = np.empty((count, 3), np.float32)
    rough, metal, lift = np.full(count, 0.66, np.float32), np.zeros(count, np.float32), np.zeros(count, np.float32)
    painted = kind["paint"]

    # the coat of paint, faded and uneven, each plate a little different
    colour[:] = told["paint"]
    if "second" in told:
        waves = skin.noise((1.9, 1.9, 2.4), 21, 2) + 0.05 * (small - 0.5)
        colour[:] = np.where((waves > 0.535)[:, None], told["second"], colour)
        other = skin.noise((1.6, 1.6, 2.0), 33, 2) + 0.05 * (small - 0.5)
        colour[:] = np.where((other > 0.605)[:, None], told["third"], colour)
    colour *= (0.93 + 0.10 * tint + 0.26 * (broad - 0.5) + 0.30 * (patchy - 0.5) + 0.22 * (small - 0.5))[:, None]
    fade = (0.05 + 0.30 * up * step(0.42, 0.72, big))[:, None]
    colour = colour + (colour.mean(axis=1, keepdims=True) * 1.22 - colour) * fade * 0.6
    if "wash" in told:                                              # lime wash, rubbed off where hands, boots and rain are
        rub = 0.85 * edge + 0.75 * middle + 0.42 * small + 0.30 * skin.noise((0.05, 0.05, 0.7), 8, 2) * upright + 0.45 * corner
        rub += 0.30 * step(1.15, 0.5, z)
        keep = np.maximum((1 - step(0.72, 0.90, rub)) * 0.95, 0.10)
        colour = colour + (told["wash"] * (0.80 + 0.30 * middle)[:, None] - colour) * keep[:, None]
        rough += 0.16 * keep
        lift += keep * 0.0004

    def put(mask, new, shine, metallic=0.0):
        nonlocal colour, rough, metal
        mask = np.clip(mask, 0, 1).astype(np.float32)
        colour = colour + (new - colour) * mask[:, None]
        rough = rough + (shine - rough) * mask
        metal = metal + (metallic - metal) * mask

    # rough patches to walk on, and paint worn darker and smoother where people climb
    pads = pads_of(skin)
    put(0.62 * pads * painted, told.get("wash", told["paint"]) * (0.42 + 0.30 * fine)[:, None], 0.96)
    lift += pads * 0.0016 * skin.noise(0.007, 91)
    walked = up * step(0.50, 0.68, middle) * step(0.6, 1.0, skin.open)
    colour *= (1 - 0.34 * walked * painted)[:, None]
    rough -= 0.20 * walked * painted
    # rain takes dirt down the walls
    runs = step(0.50, 0.76, skin.noise((0.030, 0.030, 0.8), 11, 2)) * upright * step(0.30, 0.62, big)
    colour *= (1 - 0.42 * runs)[:, None]

    put(0.72 * marks["run"] * painted, told["mud"] * 0.20 + linear(70, 42, 26) * 0.30, 0.88)
    # the film of dirt and hands' grease: thick where parts shade each other, in blotches elsewhere
    film = 0.85 * np.clip(1 - skin.open, 0, 1) ** 1.2 + 0.34 * step(0.45, 0.95, patchy) * (0.4 + 1.2 * small)
    put(np.clip(film, 0, 0.75) * painted, told["mud"] * 0.30 + told["paint"] * 0.12, 0.86)
    if "ring" in skin.marks["facts"]:                              # nobody ever cleans under the turret
        x, y, height, reach = skin.marks["facts"]["ring"]
        away = np.hypot(p[:, 0] - x, p[:, 1] - y)
        put(0.62 * step(reach + 0.35, reach * 0.72, away + 0.5 * (middle - 0.5)) * (skin.node == 0) * up * (np.abs(z - height) < 0.12), told["mud"] * 0.20, 0.90)

    # scratches and chips: first the primer, then the steel
    steel, primer = linear(152, 146, 138), linear(58, 45, 37)
    lines = np.maximum(step(0.83, 0.91, skin.noise((0.45, 0.009, 0.009), 41)), step(0.84, 0.92, skin.noise((0.009, 0.40, 0.009), 42)))
    lines *= step(0.56, 0.74, skin.noise(0.45, 43, 2))
    worn = edge * told["chips"] * (0.45 + 0.75 * step(0.35, 0.70, middle)) * np.where(skin.node == 1, 1.45, 1.0)
    put(step(0.60, 0.74, 0.72 * worn + 0.62 * small + 0.20 * (fine - 0.5) - 0.06 + 0.30 * lines) * painted, primer, 0.72, 0.15)
    put(step(0.80, 0.92, 0.80 * worn + 0.62 * small + 0.20 * (fine - 0.5) - 0.06) * painted, steel, 0.40, 0.85)

    # what is not painted
    wear = step(0.45, 0.8, edge + 0.4 * small)
    put(kind["rubber"], linear(40, 38, 37) * (0.8 + 0.4 * small)[:, None], 0.88)
    put(kind["track"], linear(62, 54, 48) * (0.6 + 0.8 * small)[:, None], 0.60, 0.55)
    put(kind["track"] * wear, linear(170, 164, 156), 0.34, 0.95)
    if kind["canvas"].any():
        cloth = np.array([linear(96, 92, 66), linear(74, 78, 56), linear(116, 100, 72)])[skin.part % 3]
        put(kind["canvas"], cloth * (0.55 + 0.45 * middle + 0.40 * small)[:, None], 0.95)
        lift += kind["canvas"] * (0.012 * skin.noise((0.09, 0.05, 0.05), 51, 2) + 0.0015 * fine)
    put(kind["glass"], linear(18, 28, 36) * (0.8 + 0.5 * middle)[:, None], 0.08)
    put(kind["dark"], linear(14, 13, 12), 0.95)
    if kind["wood"].any():
        grain = skin.noise((0.012, 0.30, 0.012), 61, 2)
        put(kind["wood"], told.get("wood", linear(142, 106, 66)) * (0.5 + 0.8 * grain)[:, None], 0.82)
    put(kind["gunmetal"], linear(46, 47, 50) * (0.8 + 0.4 * small)[:, None], 0.42, 0.75)
    put(kind["gunmetal"] * wear, linear(140, 140, 142), 0.32, 0.95)
    put(kind["rope"], linear(78, 72, 65) * (0.40 + 1.1 * skin.noise(0.012, 62))[:, None], 0.52, 0.6)
    put(kind["lamp"], linear(190, 186, 174), 0.15)
    put(kind["bare"], linear(62, 52, 46) * (0.8 + 0.4 * middle)[:, None], 0.80, 0.25)
    put(kind["bare"] * step(0.40, 0.62, middle), linear(112, 64, 38) * (0.55 + 0.9 * small)[:, None], 0.92, 0.05)

    if told.get("burnt"):
        burn(skin, colour, put, big, middle, small, fine, z, up, kind)

    # grime in corners, round bolts, in grooves; a little rust under bolts and seams
    glass = kind["glass"] | kind["lamp"]
    dark = np.clip(1.9 * corner + 0.75 * marks["rim"] + 1.0 * marks["line"] + 0.30 * marks["bead"], 0, 0.92)
    put(dark * 0.85 * ~glass, told["mud"] * 0.24, 0.92)
    put(step(0.62, 0.82, 0.55 * small + 0.5 * marks["rim"] + 0.35 * corner + 0.25 * marks["bead"]) * 0.55 * painted, linear(104, 60, 36), 0.90)

    # dust lies where it falls and stays: thin on open plates, thick in corners, thicker towards the ground
    low = np.exp(-np.maximum(z - 0.45, 0) / 0.50)
    lying = up * step(0.42, 0.90, 0.62 * middle + 0.30 * small + 0.95 * corner)
    dust = np.clip(0.66 * low * (0.30 + 1.1 * middle) + 0.60 * lying + 0.05 + 0.16 * upright * step(0.45, 0.8, big), 0, 0.88) * told["dusty"]
    dust *= 1 - 0.7 * edge
    moving = kind["track"] | kind["rubber"]
    dust = np.where(moving, np.maximum(dust * 0.55, 0.30 * told["dusty"] * (0.4 + 0.9 * small)), dust)
    dust = np.where(glass, 0.25 * dust, np.where(kind["dark"], 0.12 * dust, dust))
    put(dust, told["dust"] * (0.80 + 0.36 * middle)[:, None], 0.94)
    # mud thrown up by the tracks: many small splashes, close together below, single ones above
    splash = 0.50 * skin.noise(0.050, 72, 3) + 0.38 * skin.noise(0.16, 73, 2) + 0.24 * fine
    thrown = step(0.60, 0.72, splash + 0.42 * np.exp(-np.maximum(z - 0.30, 0) / 0.33) - 0.02) * step(1.40, 1.05, z)
    thrown = np.where(kind["track"], np.maximum(thrown, step(0.45, 0.75, corner + 0.7 * small - 0.1)), thrown) * ~glass * ~kind["dark"]
    put(thrown * 0.80, told["mud"] * (0.62 + 0.70 * small)[:, None], 0.96)
    lift += thrown * (0.002 + 0.004 * small)
    if "wash" in told:                                              # snow that lies where nobody walks and nothing is hot
        snow = up ** 3 * step(0.56, 0.62, 0.66 * middle + 0.55 * corner + 0.22 * big + 0.06 * small) * step(0.0, 0.25, 0.5 - soot) * ~kind["track"] * (z > 0.9)
        put(snow, linear(236, 240, 246), 0.88)
        lift += snow * (0.006 + 0.006 * middle)

    oil = np.zeros(count, np.float32)
    for x, y, high, radius, strength in skin.marks.get("oil", []):
        away = np.linalg.norm((p - np.array([x, y, high], np.float32)), axis=1) / radius
        oil = np.maximum(oil, strength * step(1.1, 0.35, away + 0.9 * (middle - 0.5) + 0.7 * (small - 0.5)))
    put(0.68 * oil * ~glass, linear(30, 26, 22), 0.30)
    put(np.clip(soot * (0.55 + 0.9 * middle), 0, 0.94), linear(24, 22, 21), 0.95)
    return {"colour": np.clip(colour, 0.004, 0.92), "rough": np.clip(rough + 0.08 * (small - 0.5), 0.05, 1), "metal": np.clip(metal, 0, 1), "lift": lift}


# small things: a colour, roughness and metal for every kind of surface that is not steel, rubber, glass
def camouflage(*shades):
    return [linear(*bytes.fromhex(shade)) for shade in shades]


SMALL = {
    "coyote": {"paint": (linear(150, 124, 88), 0.62, 0), "dust": linear(176, 150, 112)},
    "wood": {"paint": (linear(40, 38, 37), 0.55, 0), "wood": (linear(112, 64, 35), 0.40, 0), "bare": (linear(66, 36, 27), 0.40, 0), "dust": linear(150, 130, 104)},
    "black": {"paint": (linear(40, 41, 42), 0.60, 0), "canvas": (linear(74, 78, 54), 0.90, 0), "dust": linear(150, 132, 106)},
    "olive": {"paint": (linear(82, 88, 58), 0.62, 0), "wood": (linear(66, 72, 50), 0.50, 0), "canvas": (linear(70, 74, 52), 0.92, 0), "dust": linear(150, 132, 104)},
    "helmet-sand": {"paint": (linear(150, 132, 98), 0.95, 0), "camo": camouflage("a8946a", "8a7450", "c0b088", "6b5a3e"), "rope": (linear(120, 104, 76), 0.90, 0), "dust": linear(190, 166, 126)},
    "helmet-green": {"paint": (linear(84, 88, 62), 0.95, 0), "camo": camouflage("59603f", "3a4229", "7b7a55", "2a2b20"), "rope": (linear(78, 80, 58), 0.90, 0), "dust": linear(140, 126, 98)},
}


def small_coat(skin: Skin, look: str, marks: dict) -> dict:
    """Weapons and gear held in the hand: blued steel, plastic, wood, cloth, worn by hands and dust."""
    told, count = SMALL[look], len(skin.place)
    middle, small, fine, grain = skin.noise(0.055, 2, 3), skin.noise(0.012, 3, 3), skin.noise(0.0035, 4, 2), skin.noise(0.0012, 5)
    corner = np.clip(1 - skin.cavity, 0, 1)
    edge = np.clip((1 - skin.edge - 0.010) / 0.06, 0, 1) * step(0.60, 0.90, skin.cavity)
    colour, rough, metal, lift = np.zeros((count, 3), np.float32), np.full(count, 0.6, np.float32), np.zeros(count, np.float32), np.zeros(count, np.float32)
    kinds = {"paint": (linear(40, 40, 40), 0.6, 0), "wood": (linear(120, 74, 40), 0.45, 0), "canvas": (linear(92, 88, 62), 0.92, 0), "rope": (linear(92, 88, 66), 0.9, 0), "bare": (linear(60, 44, 36), 0.5, 0),
             "gunmetal": (linear(46, 47, 50), 0.40, 0.85), "dark": (linear(33, 34, 35), 0.55, 0.15), "rubber": (linear(34, 33, 33), 0.88, 0), "glass": (linear(26, 40, 58), 0.06, 0.2), "lamp": (linear(186, 142, 66), 0.30, 0.95),
             "track": (linear(60, 58, 56), 0.5, 0.7), **{key: value for key, value in told.items() if key in KINDS}}
    for number, name in enumerate(KINDS):
        mine = skin.kind == number
        colour[mine], rough[mine], metal[mine] = kinds[name]
    of = {name: skin.kind == number for number, name in enumerate(KINDS)}
    cloth = of["canvas"] | of["rope"]
    if "camo" in told:
        for shade, size, seed, level in zip(told["camo"], (1, 0.060, 0.042, 0.030), (0, 21, 22, 23), (0, 0.52, 0.57, 0.60)):
            spots = of["canvas"] if not seed else of["canvas"] & (skin.noise((size, size * 1.4, size * 0.7), seed, 2) > level)
            colour[spots] = shade
    if of["wood"].any() and "wood" in told and look == "wood":            # thin glued layers along the barrel
        layers = 0.5 + 0.5 * np.sin((skin.place[:, 0] * 1.0 + 0.006 * middle) * 2 * np.pi / 0.0042)
        fibre = skin.noise((0.0016, 0.040, 0.0016), 31, 2)
        colour[of["wood"]] *= (0.62 + 0.36 * layers + 0.36 * fibre)[of["wood"], None]
    if cloth.any():                                                       # a weave
        weave = 0.5 + 0.25 * np.sin(skin.place @ np.array([1.0, 0.6, 0.0], np.float32) * 2 * np.pi / 0.0018) + 0.25 * np.sin(skin.place @ np.array([0.0, 0.5, 1.0], np.float32) * 2 * np.pi / 0.0018)
        colour[cloth] *= (0.82 + 0.20 * weave + 0.16 * (small - 0.5))[cloth, None]
        lift += cloth * (0.00012 * weave + 0.0011 * skin.noise((0.020, 0.012, 0.020), 51, 2))
    colour *= (0.92 + 0.42 * (middle - 0.5) + 0.26 * (small - 0.5) + 0.10 * (fine - 0.5))[:, None]
    plastic = of["paint"] & ("camo" not in told)
    lift += plastic * 0.00005 * grain + of["rubber"] * 0.00010 * grain
    rough += 0.22 * (small - 0.5) + 0.10 * (middle - 0.5)

    def put(mask, new, shine, metallic):
        nonlocal colour, rough, metal
        mask = np.clip(mask, 0, 1).astype(np.float32)
        colour, rough, metal = colour + (new - colour) * mask[:, None], rough + (shine - rough) * mask, metal + (metallic - metal) * mask

    lines = np.maximum(step(0.86, 0.93, skin.noise((0.0009, 0.035, 0.0009), 41)), step(0.87, 0.94, skin.noise((0.020, 0.0010, 0.0010), 42))) * step(0.50, 0.70, skin.noise(0.05, 43, 2))
    steel = of["gunmetal"] | of["dark"]
    put(steel * step(0.55, 0.95, edge + 0.55 * (small - 0.4)) * 0.75, linear(150, 150, 152), 0.28, 0.95)
    put(steel * lines * 0.45, linear(120, 120, 122), 0.32, 0.9)
    put(plastic * step(0.50, 0.95, edge + 0.5 * (small - 0.4)) * 0.55, np.minimum(kinds["paint"][0] * 1.9 + 0.02, 0.8), 0.45, 0)
    put(plastic * lines * 0.40, np.minimum(kinds["paint"][0] * 1.7 + 0.015, 0.8), 0.5, 0)
    put(of["wood"] * step(0.55, 0.95, edge + 0.5 * (small - 0.4)) * 0.6, np.minimum(kinds["wood"][0] * 1.7, 0.8), 0.6, 0)
    # grease and dirt in the corners, a little dust where nobody wipes
    clear = of["glass"] | of["lamp"]
    put(np.clip(1.5 * corner + 0.8 * marks["line"] + 0.6 * marks["rim"], 0, 0.9) * ~clear, colour * 0.22, 0.85, 0)
    dust = np.clip(0.60 * step(0.22, 0.75, corner) + 0.10 * middle + 0.03, 0, 0.6) * (0.5 + 0.8 * small) * np.where(clear, 0.15, np.where(steel, 0.55, 0.8))
    put(dust, told["dust"], 0.93, 0)
    return {"colour": np.clip(colour, 0.004, 0.92), "rough": np.clip(rough, 0.05, 1), "metal": np.clip(metal, 0, 1), "lift": lift}


def pads_of(skin: Skin) -> np.ndarray:
    made = np.zeros(len(skin.flat), np.float32)
    for x, y, z, wide, long, across, along in skin.marks.get("pads", []):
        near = skin.near(np.array([x - wide - long, y - wide - long, z - 0.10]), np.array([x + wide + long, y + wide + long, z + 0.06]))
        near = near[skin.normal[near, 2] > 0.9]
        dx, dy = skin.place[near, 0] - x, skin.place[near, 1] - y
        a, b = np.abs(dx * across + dy * along) - wide, np.abs(dy * across - dx * along) - long
        away = np.maximum(a, b) + np.where((a > -0.04) & (b > -0.04), 0.02, 0)        # round corners, nearly
        made[near] = np.maximum(made[near], step(0.004, -0.006, away))
    return made


def burn(skin, colour, put, big, middle, small, fine, z, up, kind):
    """What a fire leaves: scaled rust, soot, pale ash where it was hottest."""
    heat = np.clip(0.55 * big + 0.55 * middle + 0.35 * step(0.6, 1.8, z) - 0.02, 0, 1)
    metal_ = ~(kind["canvas"] | kind["wood"])
    put(metal_ * step(0.34, 0.50, heat), linear(112, 78, 56) * (0.55 + 0.9 * small)[:, None], 0.94, 0.05)
    put(metal_ * step(0.50, 0.72, heat + 0.12 * (small - 0.5)), linear(70, 58, 51) * (0.6 + 0.8 * small)[:, None], 0.95, 0.05)
    put(metal_ * 0.75 * step(0.58, 0.72, 0.7 * middle + 0.4 * small) * up, linear(136, 128, 119), 0.97)
    put(step(0.50, 0.66, 0.72 * skin.noise(0.8, 71, 3) + 0.30 * middle), linear(26, 24, 23), 0.96)
    put((kind["canvas"] | kind["wood"] | kind["rubber"]) * 1.0, linear(30, 27, 25) * (0.6 + 0.8 * small)[:, None], 0.97)
    skin.height += 0.0012 * (fine - 0.5) * metal_


def paint(folder: Path, look: str, side: int, skin: Skin | None = None, snowy: bool = False) -> dict:
    """{"base", "normal", "orm"}: pictures as arrays of bytes. snowy: the snow of the model is shown, and leaves grains around it."""
    skin = skin or Skin(folder, side)
    if "marks" not in skin.kept:                                   # the same for every paint of a vehicle
        skin.height[:] = 0
        skin.kept["marks"] = details(skin), soot_of(skin), skin.height.copy()
    marks, soot, height = skin.kept["marks"]
    skin.height[:] = height
    import soil
    import walls
    works, building = look in soil.LOOKS, "boards" in skin.marks["facts"]
    made = soil.coat(skin, look, marks, soot) if works else walls.coat(skin, look, marks, soot) if building else small_coat(skin, look, marks) if look in SMALL else coat(skin, look, marks, soot)
    if LOOKS.get(look, {}).get("snowed"):
        import snowing
        snowing.dust(skin, made, walls.shade("eef1f5"), step)
    if snowy:
        import snowing
        snowing.settle(skin, made, walls.shade("eef1f5"), step)
    p = skin.place
    rough_cast = 0.0007 * skin.noise(0.016, 81, 2) + 0.0022 * skin.noise(0.45, 82, 2)          # the skin of thick plates is never flat
    skin.height += made["lift"] + np.where(np.isin(skin.kind, (4, 9)) | building | (look in SMALL), 0, rough_cast)
    # the light that corners keep out is also in the colour a little: seen from far, it holds the parts apart
    shade = (0.12 + 0.88 * skin.cavity) * (0.52 + 0.48 * skin.open)
    colour = made["colour"] * shade[:, None]
    normal = skin.slope()
    base = skin.picture(screen(colour))
    orm = skin.picture(np.stack([np.clip(skin.open, 0, 1), made["rough"], made["metal"]], axis=1))
    slope = skin.picture(normal)
    slope /= np.maximum(np.linalg.norm(slope, axis=2, keepdims=True), 1e-6)
    to_bytes = lambda value: np.clip(value * 255 + 0.5, 0, 255).astype(np.uint8)
    return {"base": to_bytes(base), "normal": to_bytes(slope * 0.5 + 0.5), "orm": to_bytes(orm)}
