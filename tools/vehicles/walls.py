"""The paint of buildings: plaster that falls off the bricks, sheet metal, boards, concrete, snow. Used by paint.py.

What the kinds of parts.py mean on a building: paint = plaster (or concrete panels), track = bare concrete, wood = boards and beams,
rope = painted window frames, gunmetal = sheet metal of the roof, rubber = roofing felt, bare = brick, canvas = snow.
"""
import numpy as np

from paint import KINDS, Skin, linear, step


def shade(text):
    return linear(*bytes.fromhex(text))


GREY_WOOD, BROWN_WOOD = shade("8d8479"), shade("6f553d")
ROOFS = {"red": shade("7c3a2c"), "green": shade("3c5a45"), "grey": shade("7f858a"), "ochre": shade("9a6a35"), "blue": shade("51687a")}
LOOKS = {
    "red": {"roof": "red", "plaster": shade("d6cfae"), "wood": BROWN_WOOD, "frame": shade("d8d6cc")},
    "green": {"roof": "green", "plaster": shade("cfd0c8"), "wood": GREY_WOOD, "frame": shade("5f7f8f")},
    "grey": {"roof": "grey", "plaster": shade("c9c2b4"), "wood": BROWN_WOOD, "frame": shade("d8d6cc")},
    "ochre": {"roof": "ochre", "plaster": shade("b9c6b4"), "wood": BROWN_WOOD, "frame": shade("dcd9ce")},
    "blue": {"roof": "blue", "plaster": shade("d9d5c8"), "wood": GREY_WOOD, "frame": shade("7a4a36")},
    "raw": {"roof": "grey", "plaster": shade("c9c2b4"), "wood": GREY_WOOD, "frame": GREY_WOOD},
    "painted-green": {"roof": "grey", "plaster": shade("c9c2b4"), "wood": shade("6f8a72"), "frame": GREY_WOOD, "flaking": 1.0},
    "painted-white": {"roof": "grey", "plaster": shade("c9c2b4"), "wood": shade("d5d1c2"), "frame": GREY_WOOD, "flaking": 1.0},
    "concrete": {"roof": "grey", "plaster": shade("b3aea3"), "wood": shade("5b4636"), "frame": shade("d2d0c8"), "panels": True},
    "stone-sand": {"roof": "grey", "plaster": shade("c9b48c"), "wood": GREY_WOOD, "frame": GREY_WOOD, "stone": [shade(one) for one in ("c4aa82", "b4966e", "d0bc98", "a68a66", "bba386")], "foot": shade("c8a878")},
    "mud-brick": {"roof": "grey", "plaster": shade("b8986a"), "wood": shade("7a5f42"), "frame": GREY_WOOD, "stone": [shade(one) for one in ("b39465", "a2835a", "c0a172", "ad8c60", "99794f")], "foot": shade("c09c68")},
    "stone-grey": {"roof": "grey", "plaster": shade("c9c2b4"), "wood": GREY_WOOD, "frame": GREY_WOOD, "stone": [shade(one) for one in ("938f86", "7f7b73", "a39c8d", "726c62", "8a8172")], "foot": shade("5a5245"), "moss": shade("5f6839")},
}


def along_wall(skin: Skin) -> np.ndarray:
    """How far along its wall a place lies, in metres."""
    return np.where(np.abs(skin.normal[:, 0]) > np.abs(skin.normal[:, 1]), skin.place[:, 1], skin.place[:, 0])


def luck(*numbers) -> np.ndarray:
    """0 .. 1 for whole numbers, always the same."""
    key = sum(np.asarray(number).astype(np.int64) * prime for number, prime in zip(numbers, (73856093, 19349663, 83492791)))
    key = ((key ^ (key >> 13)) * 1274126177) & 0x7FFFFFFF
    return ((key ^ (key >> 16)) & 0xFFFF).astype(np.float32) / 65535


def bricks(u, z):
    """(joint 0..1, luck of each brick)."""
    row = np.floor(z / 0.080)
    spot = u / 0.260 + 0.5 * (row % 2)
    a, b = np.abs((z / 0.080) % 1 - 0.5) * 0.080, np.abs(spot % 1 - 0.5) * 0.260
    return np.maximum(step(0.031, 0.038, a), step(0.120, 0.128, b)), luck(row, np.floor(spot), row * 0 + 3)


def coat(skin: Skin, look: str, marks: dict, soot: np.ndarray) -> dict:
    # one piece of rubble stands for many: where the drawn one happens to lie in the dark, the others do not
    loose = np.isin(skin.part, skin.marks["facts"].get("loose", []))
    for light, least in ((skin.cavity, 0.72), (skin.open, 0.62)):
        light[loose] = np.maximum(light[loose], least)
    told, p, n, count = LOOKS[look], skin.place, skin.normal, len(skin.place)
    z, up, upright = p[:, 2], np.clip(n[:, 2], 0, 1), 1 - np.abs(n[:, 2])
    kind = {name: skin.kind == number for number, name in enumerate(KINDS)}
    big, middle, small, fine = skin.noise(1.9, 1, 3), skin.noise(0.45, 2, 3), skin.noise(0.09, 3, 3), skin.noise(0.022, 4, 2)
    broad, patchy = (np.clip((one - 0.5) * 2.4 + 0.5, 0, 1) for one in (big, middle))
    corner = np.clip(1 - skin.cavity, 0, 1)
    edge = np.clip((1 - skin.edge - 0.010) / 0.06, 0, 1) * step(0.60, 0.90, skin.cavity)
    u = along_wall(skin)
    colour, rough, metal, lift = np.zeros((count, 3), np.float32), np.full(count, 0.9, np.float32), np.zeros(count, np.float32), np.zeros(count, np.float32)
    tint = np.random.default_rng(5).normal(0, 1, int(skin.part.max()) + 1).astype(np.float32)[skin.part]

    def put(mask, new, shine, metallic=0.0):
        nonlocal colour, rough, metal
        mask = np.clip(mask, 0, 1).astype(np.float32)
        colour, rough, metal = colour + (new - colour) * mask[:, None], rough + (shine - rough) * mask, metal + (metallic - metal) * mask

    joint, one = bricks(u, z)
    brick = (np.array([shade("93503a"), shade("a4654a"), shade("7c4433"), shade("8a5a48")])[(one * 3.99).astype(int)] * (0.72 + 0.35 * small + 0.25 * middle)[:, None])
    brick = brick + (shade("a39a8c") * (0.7 + 0.4 * small)[:, None] - brick) * (0.85 * joint)[:, None]
    grey = shade("98948b") * (0.72 + 0.30 * broad + 0.30 * (small - 0.5) + 0.22 * patchy)[:, None]

    # plaster: stained, cracked, gone in places, mostly low down, at corners and at edges
    wall = kind["paint"]
    if wall.any():
        plaster = told["plaster"] * (0.80 + 0.20 * broad + 0.18 * (small - 0.5) + 0.10 * patchy)[:, None]
        put(wall, plaster, 0.92)
        lift += wall * 0.0015 * skin.noise(0.030, 91, 2)
        if told.get("panels"):                                      # concrete with a skin of small stones, repaired in squares
            lift += wall * 0.0012 * skin.noise(0.014, 92)
            repaired = wall * step(0.62, 0.63, skin.noise((0.9, 0.9, 0.7), 93))
            put(repaired * 0.6, plaster * 1.18, 0.9)
        else:
            gone = 0.62 * middle + 0.30 * big + 0.16 * (small - 0.5) + 0.10 * np.exp(-np.maximum(z - 0.45, 0) / 0.5) + 0.12 * edge
            off = wall * upright * step(0.575, 0.590, gone)
            rim = wall * upright * step(0.555, 0.575, gone) * (1 - off)
            put(rim * 0.8, told["plaster"] * 1.12, 0.95)
            put(off, brick, 0.93)
            lift -= off * (0.012 + 0.006 * joint)
        cracks = np.abs(skin.noise(0.9, 95, 3) - 0.5)
        put(wall * step(0.0055, 0.0015, cracks) * step(0.45, 0.6, big) * 0.75, told["plaster"] * 0.22, 0.95)
    put(kind["bare"], brick, 0.93)
    lift -= kind["bare"] * 0.006 * joint
    put(kind["track"], grey, 0.93)
    lift += kind["track"] * (0.002 * small + 0.0015 * fine)
    heap = np.isin(skin.part, skin.marks["facts"].get("rubble", []))
    if heap.any():                                                  # what lies under the big pieces: dust, earth, lumps of brick and concrete
        lumps, chips = skin.noise(0.17, 81, 2), skin.noise(0.055, 82, 2)
        put(heap, shade("7a7064") * (0.45 + 0.45 * broad + 0.35 * small)[:, None], 0.96)
        put(heap * step(0.56, 0.60, lumps), grey * 0.95, 0.94)
        put(heap * step(0.43, 0.39, lumps), shade("8a5a48") * (0.5 + 0.7 * small)[:, None], 0.95)
        put(heap * step(0.62, 0.66, chips) * 0.8, shade("a49c8e") * (0.6 + 0.5 * fine)[:, None], 0.94)
        put(heap * step(0.36, 0.31, chips) * 0.7, shade("2f2a25"), 0.97)
        lift += heap * (0.022 * np.abs(lumps - 0.5) + 0.010 * chips)
    if "stone" in told:                                             # every stone has its own colour and its own layers
        each = skin.part * 7 % len(told["stone"])
        layers = skin.noise((0.16, 0.16, 0.022), 71, 2)
        rock = np.array(told["stone"])[each] * (0.66 + 0.28 * layers + 0.30 * middle + 0.34 * (small - 0.5) + 0.20 * (fine - 0.5) + 0.06 * tint)[:, None]
        put(kind["track"], rock, 0.92)
        lift += kind["track"] * (0.0035 * layers + 0.0045 * small + 0.0012 * fine)
        put(kind["track"] * step(0.60, 0.70, skin.noise(0.11, 72, 2)) * 0.5, np.array(told["stone"])[(each + 2) % len(told["stone"])] * 1.12, 0.9)
        # nothing here has sharp corners any more: chipped edges, holes, and dust of the same stone in blotches
        chipped = np.clip((1 - skin.edge - 0.02) / 0.22, 0, 1) * (0.30 + 1.0 * small)
        pit = step(0.63, 0.71, skin.noise(0.050, 73)) * step(0.40, 0.58, middle)
        put(kind["track"] * step(0.20, 0.60, chipped) * 0.42, rock * 1.30, 0.94)
        put(kind["track"] * step(0.54, 0.72, skin.noise(0.30, 74, 2)) * 0.38, told["foot"] * (0.62 + 0.5 * small)[:, None], 0.95)
        put(kind["track"] * pit * 0.55, rock * 0.42, 0.96)
        put(kind["track"] * np.exp(-np.maximum(z, 0) / 0.22) * (0.25 + 0.7 * middle) * 0.8, told["foot"] * (0.75 + 0.4 * small)[:, None], 0.95)
        lift -= kind["track"] * (0.014 * chipped + 0.007 * pit)
        if "moss" in told:
            put(kind["track"] * step(0.50, 0.62, 0.7 * middle + 0.3 * small + 0.10 * up) * (0.35 + 0.5 * up), told["moss"] * (0.6 + 0.7 * small)[:, None], 0.97)

    # sheet metal: every sheet has its own age, some were replaced, rust starts at the lower edges
    sheet = kind["gunmetal"]
    if sheet.any():
        long = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), p[:, 0], p[:, 1])
        cross = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), p[:, 1], p[:, 0])
        column = np.floor(cross / 0.62)
        spot = long / 1.45 + 0.37 * (column % 3)
        each = luck(column, np.floor(spot), column * 0 + 1)
        paint_ = ROOFS[told["roof"]]
        base = paint_ * (0.74 + 0.36 * each + 0.22 * (broad - 0.5) + 0.20 * (small - 0.5))[:, None]
        base = np.where((each > 0.90)[:, None], shade("8b8f91") * (0.8 + 0.3 * middle)[:, None], np.where((each < 0.06)[:, None], shade("6d4634") * (0.8 + 0.4 * small)[:, None], base))
        put(sheet, base, 0.55, 0.12)
        lap = np.abs(spot % 1 - 0.5) * 1.45
        put(sheet * step(0.708, 0.720, lap) * 0.65, paint_ * 0.20, 0.8)
        lift += sheet * (0.0022 * step(0.700, 0.715, lap) + 0.004 * skin.noise(0.55, 96, 2))
        runs = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), skin.noise((1.1, 0.045, 1.1), 97, 2), skin.noise((0.045, 1.1, 1.1), 98, 2))
        rust = 0.62 * middle + 0.30 * runs + 0.18 * step(0.60, 0.72, lap) + 0.14 * edge + 0.10 * (small - 0.5) + 0.05 * corner
        put(sheet * step(0.52, 0.66, rust) * 0.85, shade("7a4a2f") * (0.55 + 0.75 * small)[:, None], 0.92)
        put(sheet * step(0.62, 0.74, rust), shade("4e3225") * (0.6 + 0.7 * small)[:, None], 0.95)
        put(sheet * step(0.60, 0.80, runs) * 0.30, paint_ * 0.35, 0.7)
    felt = kind["rubber"]
    put(felt, shade("4a4a49") * (0.7 + 0.4 * middle + 0.3 * small)[:, None], 0.95)
    level = felt & (up > 0.7) & ("roof" in skin.marks["facts"])
    if level.any():                                                 # strips of felt, patches, tar, the rims that puddles left
        strip, along = np.floor(p[:, 0] / 1.0), p[:, 1] / 4.3 + 0.37 * (np.floor(p[:, 0] / 1.0) % 3)
        each = luck(strip, np.floor(along), strip * 0 + 5)
        put(level, shade("55534f") * (0.62 + 0.34 * each + 0.30 * (broad - 0.5) + 0.24 * (small - 0.5) + 0.12 * (fine - 0.5))[:, None], 0.95)
        put(level * (each > 0.88), shade("38383a") * (0.8 + 0.3 * middle)[:, None], 0.9)
        seam = np.minimum(np.abs(p[:, 0] % 1.0 - 0.5) * -1 + 0.5, (0.5 - np.abs(along % 1 - 0.5)) * 4.3)
        put(level * step(0.075, 0.035, seam + 0.05 * (small - 0.5)) * 0.8, shade("262628"), 0.75)
        pool = skin.noise(2.7, 94, 3)
        put(level * step(0.50, 0.66, pool) * 0.42, shade("6e675a") * (0.7 + 0.5 * small)[:, None], 0.9)
        put(level * np.exp(-((pool - 0.55) / 0.016) ** 2) * (0.05 + 0.34 * step(0.35, 0.65, middle)), shade("827b6c"), 0.93)
        put(level * step(0.62, 0.70, middle) * step(0.45, 0.60, small) * 0.45, shade("4f5434"), 0.96)
        lift += level * (0.004 * step(0.06, 0.02, seam) + 0.0015 * fine)

    # wood: grain along the longest side of the part; walls of boards show every single board
    wood = kind["wood"] | kind["rope"]
    if wood.any():
        axis = longest(skin)
        boards = np.isin(skin.part, skin.marks["facts"].get("boards", []))
        axis = np.where(boards, 2, axis)
        grain = np.select([axis == 0, axis == 1], [skin.noise((0.55, 0.014, 0.014), 61, 2), skin.noise((0.014, 0.55, 0.014), 62, 2)], skin.noise((0.014, 0.014, 0.55), 63, 2))
        number = np.floor(u / 0.145)
        gap = np.abs((u / 0.145) % 1 - 0.5) * 0.145
        board = np.where(boards, luck(number, skin.part, number * 0 + 9) - 0.5, np.clip(tint * 0.22, -0.5, 0.5))
        plain = (GREY_WOOD if "flaking" in told else told["wood"]) * (0.62 + 0.62 * grain + 0.42 * board + 0.20 * (middle - 0.5))[:, None]
        put(kind["wood"], plain, 0.88)
        lift += wood * 0.0022 * grain
        put(kind["rope"], GREY_WOOD * (0.62 + 0.5 * grain)[:, None], 0.88)
        for mask, tone, much in ((kind["rope"], told["frame"], 0.92), (kind["wood"] & ("flaking" in told), told["wood"], 0.88)):
            worn = 0.45 * grain + 0.35 * middle + 0.35 * edge + 0.22 * small + 0.10 * np.exp(-z / 0.35)
            put(mask * step(0.80, 0.66, worn) * much, tone * (0.86 + 0.20 * board + 0.16 * (small - 0.5))[:, None], 0.72)
        put(boards * step(0.064, 0.069, gap) * 0.92, told["wood"] * 0.10, 0.95)
        lift -= boards * 0.008 * step(0.062, 0.069, gap)

    if kind["glass"].any():
        glass, (across, height) = kind["glass"], on_pane(skin)
        style, bar = np.zeros(int(skin.part.max()) + 1, np.int32), np.zeros(count, bool)
        for one in skin.marks["facts"].get("glass", []):
            style[one["part"]] = one["kind"]
            for left, right, low, high in one["bars"]:
                bar |= (skin.part == one["part"]) & (across >= left) & (across <= right) & (height >= low) & (height <= high)
        for light in (skin.cavity, skin.open):                       # the real frame lies on it and would leave it black
            light[bar] = np.maximum(light[bar], 0.85)
        cloth = np.where(style[skin.part] > 3, 1.0, 0.0)[:, None]
        style, cloud = style[skin.part] % 4, skin.noise(0.95, 41, 2)
        put(glass, shade("151c21") * (0.8 + 0.4 * middle)[:, None], 0.08)
        sky = np.where(style == 0, 0.75 * height + 0.35 * across + 0.9 * (cloud - 0.5) - 0.45, 0.95 * height - 0.30 * across + 0.7 * (cloud - 0.5) - 0.30)
        put(glass * (style < 2) * step(0.0, 0.55, sky) * np.where(style == 0, 0.42, 0.60), shade("8b98a3"), 0.10)
        folds = 0.5 + 0.5 * np.sin(across * 64 + 5 * skin.noise((0.10, 0.10, 0.9), 42))
        drawn = step(0.30, 0.27, across + 0.05 * height + 0.05 * (cloud - 0.5)) + step(0.60, 0.63, across - 0.07 * height)
        put(glass * (style == 2) * np.clip(drawn, 0, 1), (shade("a39b8a") + (shade("8a979c") - shade("a39b8a")) * cloth) * (0.36 + 0.34 * folds + 0.18 * height)[:, None], 0.22)
        put(glass * (style == 3) * step(0.75, 1.10, height + 0.4 * (cloud - 0.5)) * 0.30, shade("5d6a73"), 0.10)
        for one in skin.marks["facts"].get("glass", []):             # dirt along the frame
            wide, tall = one["size"]
            rim = np.minimum(np.minimum(across, 1 - across) * wide, np.minimum(height, 1 - height) * tall) - 0.07
            put((skin.part == one["part"]) * step(0.07, 0.0, rim - 0.05 * (small - 0.5)) * 0.28, shade("7d776b"), 0.7)
        put(bar, told["frame"] * (0.72 + 0.2 * middle)[:, None], 0.75)
    put(kind["dark"], shade("17140f"), 0.95)
    put(kind["lamp"], shade("d9d5c8"), 0.22)

    # water that ran down, damp above the ground, moss on concrete, dirt under everything that stands out
    solid = ~(kind["canvas"] | kind["glass"] | kind["dark"] | kind["lamp"])
    drops = skin.noise((0.06, 0.06, 1.7), 11, 2)
    put(solid * upright * ~sheet * step(0.50, 0.72, drops) * step(0.35, 0.65, big) * 0.38, shade("4d463b"), 0.95)
    put(marks["run"] * (wall | kind["track"]) * 0.45, shade("4a4136"), 0.95)
    put(marks["line"] * solid * 0.80, shade("2c2925"), 0.95)
    damp = np.exp(-np.maximum(z - 0.10, 0) / 0.33) * upright * (0.45 + 0.9 * middle)
    put(np.clip(damp, 0, 0.75) * solid * (skin.node == 0) * ~loose, told.get("foot", shade("5a5245")), 0.95)
    put(((kind["track"] & ("stone" not in told)) | felt | sheet) * up * step(0.56, 0.68, middle) * step(0.5, 0.7, broad) * 0.40, shade("565a3a"), 0.95)
    put(np.clip(1.25 * corner + 0.40 * np.clip(1 - skin.open, 0, 1) ** 1.5, 0, 0.78) * solid, colour * 0.30, 0.95)
    put(edge * ((kind["track"] & ("stone" not in told)) | (wall & bool(told.get("panels")))) * (0.3 + 0.8 * small) * 0.6, shade("c4beb2"), 0.95)

    # snow: nearly white, a little blue where it is thin, soft
    snow = kind["canvas"]
    put(snow, shade("eef1f5") * (0.93 + 0.07 * middle)[:, None], 0.80)
    put(snow * step(0.60, 0.72, skin.noise(0.16, 99, 2)) * step(0.35, 0.05, z) * 0.30, shade("a59f94"), 0.9)
    lift += snow * (0.010 * skin.noise(0.22, 52, 2) + 0.0012 * fine)
    put(snow * step(0.52, 0.74, big) * 0.30, shade("cfd8e3"), 0.82)
    if skin.marks["facts"].get("trodden"):                          # a way people went: pressed flat, step by step
        trod, print_ = tracks(skin, np.flatnonzero(snow), skin.marks["facts"]["trodden"], skin.marks["facts"]["roof"])
        put(trod * (0.30 + 0.35 * middle), shade("b9c0c8"), 0.75)
        put(print_ * (0.30 + 0.45 * middle), shade("8e98a6"), 0.7)
        lift -= 0.030 * print_ + 0.004 * trod * small

    if np.any(soot > 0.02):
        black = np.clip(soot * (0.45 + 1.0 * middle), 0, 0.95) * ~snow * np.where(loose, 0.45, 1)
        put(black, shade("1f1c1a") * (0.7 + 0.6 * small)[:, None], 0.97)
        put(np.clip(soot * 1.1 - 0.35, 0, 0.5) * snow, shade("6d6a68"), 0.95)
    return {"colour": np.clip(colour, 0.004, 0.92), "rough": np.clip(rough + 0.08 * (small - 0.5), 0.05, 1), "metal": np.clip(metal, 0, 1), "lift": lift}


def tracks(skin: Skin, among, ways, level) -> tuple[np.ndarray, np.ndarray]:
    """(how much a place is trodden, where a boot went in) for snow near ways of straight pieces on one level."""
    trod, print_ = (np.zeros(len(skin.place), np.float32) for _ in range(2))
    p = skin.place[among]
    for way in ways:
        done = 0.0
        for a, b in zip(way, way[1:]):
            a, b = np.array(a, np.float32), np.array(b, np.float32)
            long = float(np.linalg.norm(b - a))
            along = np.clip((p[:, :2] - a) @ (b - a) / long, 0, long)
            side = (p[:, 0] - a[0]) * (b - a)[1] / long - (p[:, 1] - a[1]) * (b - a)[0] / long
            off = np.linalg.norm(p[:, :2] - a - along[:, None] * (b - a) / long, axis=1)
            near = np.abs(p[:, 2] - level) < 0.5
            trod[among] = np.maximum(trod[among], near * step(0.48, 0.20, off + 0.16 * (skin.noise(0.3, 53, 2)[among] - 0.5)))
            for lane, start in ((0.15, 0.0), (-0.13, 0.36), (0.30, 0.55), (-0.31, 0.12)):   # there and back again
                stride = (done + along + start) / 0.72
                foot = np.hypot((stride % 1 - 0.5) * 0.72 / 0.145, (side - lane - 0.13 * (luck(np.floor(stride), np.floor(stride) * 0 + 3) - 0.5)) / 0.062)
                print_[among] = np.maximum(print_[among], near * (off < 0.6) * step(1.15, 0.75, foot))
            done += long
    return trod, print_


def on_pane(skin: Skin) -> tuple[np.ndarray, np.ndarray]:
    """Where on its own part a spot lies: across (0 to 1 along the longer level side) and up (0 to 1)."""
    if "pane" not in skin.kept:
        count = int(skin.part.max()) + 1
        low, high = np.full((count, 3), 1e9, np.float32), np.full((count, 3), -1e9, np.float32)
        np.minimum.at(low, skin.part, skin.place)
        np.maximum.at(high, skin.part, skin.place)
        size = np.maximum(high - low, 1e-6)
        where = np.clip((skin.place - low[skin.part]) / size[skin.part], 0, 1)
        skin.kept["pane"] = (np.where((size[:, 0] >= size[:, 1])[skin.part], where[:, 0], where[:, 1]), where[:, 2])
    return skin.kept["pane"]


def longest(skin: Skin) -> np.ndarray:
    """The axis (0, 1, 2) along which each part is longest."""
    if "longest" not in skin.kept:
        count = int(skin.part.max()) + 1
        low, high = np.full((count, 3), 1e9), np.full((count, 3), -1e9)
        np.minimum.at(low, skin.part, skin.place)
        np.maximum.at(high, skin.part, skin.place)
        skin.kept["longest"] = (high - low).argmax(axis=1)
    return skin.kept["longest"][skin.part]
