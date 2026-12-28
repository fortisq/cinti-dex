"""The paint of field works: dug earth, sandbags, planks and logs, concrete, rusty iron, snow. Used by paint.py for fieldworks.py.

What the kinds of parts.py mean here: track = earth, rope = cloth of a bag, wood = planks and logs, paint = concrete,
bare = iron, gunmetal = sheet metal, canvas = snow.
"""
import numpy as np

from paint import KINDS, noise, step
from walls import longest, luck, shade

LOOKS = {
    "earth": {"soil": "77603f", "deep": "4a3826", "pale": "9a835d", "clay": "8a6238", "grass": "626539", "wood": "857157", "bag": ("9c8b66", "8b7d5c", "a69672")},
    "mud": {"soil": "4f3e2d", "deep": "2c2219", "pale": "6d5943", "clay": "5f4730", "wood": "5f5041", "bag": ("6f6549", "615a42", "7a6f52"), "wet": True},
    "earth-snow": {"soil": "574534", "deep": "30261d", "pale": "75644f", "clay": "664a31", "wood": "6d5f4e", "bag": ("77704f", "6a6448", "847c5b"), "snow": True},
    "bags-sand": {"soil": "b19468", "deep": "6b5438", "pale": "c9ae80", "clay": "a07c4e", "wood": "857157", "bag": ("b7a27a", "a6926c", "c2af88")},
    "bags-olive": {"soil": "6b563d", "deep": "3e3022", "pale": "8a7657", "clay": "7a5a38", "wood": "6d5f4e", "bag": ("747052", "666347", "837d5e")},
    "iron": {"soil": "5f4c37", "deep": "33281d", "pale": "7a6850", "clay": "6b4d32", "wood": "6d5f4e", "bag": ("747052", "666347", "837d5e")},
    "cement": {"soil": "5f4c37", "deep": "33281d", "pale": "7a6850", "clay": "6b4d32", "wood": "6d5f4e", "bag": ("747052", "666347", "837d5e")},
}
for _look in ("bags-olive", "iron", "cement"):                           # the same things in winter
    LOOKS[f"{_look}-snow"] = LOOKS[_look]


def on_bag(skin):
    """Where a point lies on its own bag: along (-1 .. 1), across (-1 .. 1), up (-1 .. 1); nothing for other parts."""
    place, known = np.zeros((len(skin.place), 3), np.float32), np.zeros(len(skin.place), bool)
    rows = skin.marks["facts"].get("bags", [])
    if rows:
        count = int(skin.part.max()) + 1
        frames, have = np.zeros((count, 3, 4), np.float32), np.zeros(count, bool)
        for number, *values in rows:
            frames[number], have[number] = np.array(values, np.float32).reshape(3, 4), True
        known = have[skin.part]
        frame = frames[skin.part[known]]
        place[known] = np.einsum("nij,nj->ni", frame[:, :, :3], skin.place[known]) + frame[:, :, 3]
    return place, known


def coat(skin, look: str, marks: dict, soot: np.ndarray) -> dict:
    told, p, n, count = LOOKS[look], skin.place, skin.normal, len(skin.place)
    z, up, upright = p[:, 2], np.clip(n[:, 2], 0, 1), 1 - np.abs(n[:, 2])
    kind = {name: skin.kind == number for number, name in enumerate(KINDS)}
    facts = skin.marks["facts"]
    loose, trodden = (np.isin(skin.part, facts.get(key, [])) for key in ("loose", "floor"))
    for light, least in ((skin.cavity, 0.72), (skin.open, 0.62)):       # one clod stands for many, elsewhere in the light
        light[loose] = np.maximum(light[loose], least)
    big, middle, small, fine = skin.noise(1.7, 1, 3), skin.noise(0.45, 2, 3), skin.noise(0.10, 3, 3), skin.noise(0.022, 4, 2)
    corner = np.clip(1 - skin.cavity, 0, 1)
    edge = np.clip((1 - skin.edge - 0.010) / 0.06, 0, 1) * step(0.60, 0.90, skin.cavity)
    colour, rough, metal, lift = np.zeros((count, 3), np.float32), np.full(count, 0.95, np.float32), np.zeros(count, np.float32), np.zeros(count, np.float32)
    tint = np.random.default_rng(5).normal(0, 1, int(skin.part.max()) + 1).astype(np.float32)[skin.part]
    soil, deep, pale, clay = (shade(told[key]) for key in ("soil", "deep", "pale", "clay"))
    wet = told.get("wet", False)

    def put(mask, new, shine, metallic=0.0):
        nonlocal colour, rough, metal
        mask = np.clip(mask, 0, 1).astype(np.float32)
        colour, rough, metal = colour + (new - colour) * mask[:, None], rough + (shine - rough) * mask, metal + (metallic - metal) * mask

    # earth: layers in the cut wall, dry crumbs on top, stones, the marks of the spade
    earth = kind["track"]
    if earth.any():
        # level and upright noise crossing each other looks like bricks: the layers sag and dip, the spade went in at a slant
        sag = p @ np.array([[0.8, 0.6, 0.10], [-0.6, 0.8, -0.07], [0, 0, 1]], np.float32) + np.outer(0.34 * (middle - 0.5) + 0.12 * (small - 0.5), np.array([0, 0, 1], np.float32))
        layers = noise(sag, (0.85, 0.85, 0.17), 11, 2)
        crumbs, spade = skin.noise(0.055, 12, 2), noise(p @ np.array([[0.9, 0.2, 0.42], [-0.2, 0.95, -0.35], [-0.40, 0.25, 0.85]], np.float32), (0.17, 0.17, 0.52), 13, 2)
        steep = step(0.55, 0.30, up)
        put(earth, soil * (0.70 + 0.36 * middle + 0.30 * (small - 0.5) + 0.34 * (crumbs - 0.5) + 0.16 * (fine - 0.5))[:, None], 0.96)
        put(earth * steep * step(0.44, 0.64, layers) * 0.65, clay * (0.70 + 0.5 * small)[:, None], 0.95)
        put(earth * steep * step(0.50, 0.32, layers) * 0.75, deep * (0.8 + 0.6 * small)[:, None], 0.95)
        put(earth * steep * step(0.54, 0.74, spade) * 0.36, deep, 0.9)
        put(earth * step(0.45, 0.75, up) * step(0.46, 0.66, 0.6 * middle + 0.4 * big) * 0.60, pale * (0.72 + 0.6 * crumbs)[:, None], 0.97)
        put(earth * step(0.52, 0.68, 0.55 * big + 0.45 * small) * 0.55, deep * (0.8 + 0.6 * crumbs)[:, None], 0.95)
        askew = p @ np.array([[0.74, 0.53, 0.41], [-0.62, 0.78, 0.11], [-0.26, -0.33, 0.91]], np.float32)
        pebble = step(0.70, 0.80, 0.72 * noise(askew, 0.052, 14) + 0.28 * noise(askew, 0.021, 15)) * step(0.35, 0.60, middle)
        put(earth * pebble * (0.16 + 0.22 * up), (0.5 * shade("85796a") + 0.5 * pale) * (0.6 + 0.6 * small)[:, None], 0.9)
        heaps = skin.noise(0.24, 18, 2)                                  # it was thrown there by the spadeful
        put(earth * ~trodden * step(0.50, 0.36, heaps) * (0.25 + 0.5 * up), deep * (1.1 + 0.6 * crumbs)[:, None], 0.95)
        lift += earth * (0.050 * heaps * (0.35 + 0.65 * up) * ~trodden + 0.028 * small + 0.013 * crumbs + 0.004 * fine + 0.006 * pebble + 0.016 * steep * spade)
        if "grass" in told:                                              # it begins to grow over what lies outside
            green = earth * ~trodden * step(0.55, 0.85, up) * step(0.95, 0.35, z) * step(0.44, 0.58, 0.5 * middle + 0.5 * small)
            blades = skin.noise((0.018, 0.018, 0.05), 15, 2)
            put(green * step(0.38, 0.56, blades) * 0.85, shade(told["grass"]) * (0.55 + 0.8 * blades)[:, None], 0.95)
            lift += green * 0.012 * blades
        put(loose * earth * 0.6, soil * (0.72 + 0.22 * np.clip(tint, -1, 1) + 0.4 * small)[:, None], 0.96)
        # the way itself: pressed, dark, and where it rains full of water
        path = np.exp(-(np.abs(skin.noise((0.6, 0.6, 9), 16, 2) - 0.5) / 0.16) ** 2)
        put(trodden * (0.45 + 0.35 * path), deep * (0.95 + 0.7 * small)[:, None], 0.80)
        lift -= trodden * 0.012 * path
        if wet:
            rough -= earth * np.clip(0.14 + 0.20 * step(0.42, 0.80, middle), 0, 1)
            pool = skin.noise((0.75, 0.75, 9), 17, 3)
            water = trodden * step(0.505, 0.530, pool + 0.04 * (small - 0.5))
            put(trodden * step(0.44, 0.50, pool) * 0.7, deep * 0.72, 0.35)
            put(water, shade("2f2a22") * (0.8 + 0.3 * middle)[:, None], 0.06)
            lift = np.where(water > 0.5, -0.012, lift)

    # bags: coarse cloth, each filled from its own heap, folds at the seams
    cloth = kind["rope"]
    if cloth.any():
        where, known = on_bag(skin)
        along, across, high = where.T
        colours = np.array([shade(one) for one in told["bag"]])
        each = luck(skin.part, skin.part * 0 + 2)
        base = colours[(each * 2.999).astype(int)] * (0.86 + 0.075 * tint + 0.30 * (middle - 0.5) + 0.22 * (small - 0.5))[:, None]
        put(cloth, base, 0.93)
        end = np.clip((np.abs(along) - 0.62) / 0.34, 0, 1) * known
        fold = 0.5 + 0.5 * np.sin(across * 13 + 3.5 * skin.noise(0.12, 21) + skin.part * 1.7)
        lift += cloth * (0.010 * end * fold + 0.004 * skin.noise(0.06, 22, 2) + 0.0016 * fine)
        put(cloth * end * step(0.55, 0.15, fold) * 0.42, base * 0.42, 0.95)
        weave = np.sin(along * 0.30 * 2 * np.pi / 0.021) * np.sin(across * 0.17 * 2 * np.pi / 0.021)
        put(cloth * known * step(0.15, 0.75, weave) * 0.16, base * 0.55, 0.95)
        put(cloth * known * np.exp(-((np.abs(along) - 0.925) / 0.022) ** 2) * 0.62, base * 0.38, 0.95)      # the stitches
        put(cloth * known * np.exp(-((high + 0.12 + 0.10 * along) / 0.075) ** 2) * step(0.8, 0.95, np.abs(across)) * 0.35, base * 0.45, 0.95)
        put(cloth * step(0.52, 0.72, 0.6 * middle + 0.4 * skin.noise(0.21, 23, 2)) * 0.50, soil * (0.65 + 0.5 * small)[:, None], 0.95)
        put(cloth * step(0.35, 0.95, up) * 0.24, base * 1.30, 0.95)            # bleached by the sun
        damp = np.exp(-np.maximum(z - 0.03, 0) / 0.16) * (0.45 + 0.8 * middle) * (1.4 if wet or told.get("snow") else 1)
        put(cloth * np.clip(damp, 0, 0.8), deep * (1.0 + 0.5 * small)[:, None], 0.9 if not wet else 0.55)
        torn = np.isin(skin.part, facts.get("torn", [])) * step(0.60, 0.70, 0.55 * middle + 0.45 * small + 0.12 * (1 - np.abs(along)))
        put(torn * cloth, soil * (1.0 + 0.4 * crumbs_of(skin))[:, None], 0.97)
        lift -= torn * cloth * 0.012

    wood = kind["wood"]
    if wood.any():
        axis = longest(skin)
        grain = np.select([axis == 0, axis == 1], [skin.noise((0.55, 0.014, 0.014), 61, 2), skin.noise((0.014, 0.55, 0.014), 62, 2)], skin.noise((0.014, 0.014, 0.55), 63, 2))
        end = np.abs(np.take_along_axis(n, axis[:, None], 1)[:, 0]) > 0.8
        plain = shade(told["wood"])
        put(wood, plain * (0.56 + 0.66 * grain + 0.13 * np.clip(tint, -1.5, 1.5) + 0.22 * (middle - 0.5))[:, None], 0.90)
        put(wood * end * 0.8, plain * (0.9 + 0.5 * skin.noise(0.03, 64, 2))[:, None], 0.92)
        put(wood * step(0.40, 0.28, grain) * 0.5, plain * 0.28, 0.95)
        put(wood * step(0.50, 0.70, 0.6 * middle + 0.4 * small) * (0.35 + 0.35 * (z < 0.2)), soil * (0.6 + 0.6 * small)[:, None], 0.95 if not wet else 0.5)
        lift += wood * 0.0026 * grain
        if wet:
            rough -= wood * 0.30 * step(0.45, 0.6, middle)

    concrete = kind["paint"]
    if concrete.any():
        grey = shade("a09b90")
        boards = np.abs((z / 0.17) % 1 - 0.5) * 0.17
        put(concrete, grey * (0.66 + 0.26 * middle + 0.24 * (small - 0.5) + 0.12 * (fine - 0.5) + 0.14 * (luck(np.floor(z / 0.17), np.floor(z / 0.17) * 0 + 4) - 0.5))[:, None], 0.93)
        put(concrete * upright * step(0.079, 0.083, boards) * 0.40, grey * 0.35, 0.95)
        hole = step(0.70, 0.74, skin.noise(0.028, 31)) * step(0.45, 0.6, middle)
        put(concrete * hole * 0.65, grey * 0.30, 0.95)
        lift += concrete * (0.003 * small - 0.004 * hole + 0.0015 * step(0.079, 0.083, boards))
        drops = skin.noise((0.05, 0.05, 1.2), 32, 2)
        put(concrete * upright * step(0.50, 0.72, drops) * 0.42, shade("4d463b"), 0.95)
        put(concrete * step(0.52, 0.68, 0.6 * middle + 0.4 * small + 0.10 * up) * 0.42, shade("565a3a"), 0.96)
        put(concrete * np.clip(np.exp(-np.maximum(z - 0.05, 0) / 0.16) * (0.5 + 0.8 * middle), 0, 0.8), deep * 1.3, 0.95)
        put(concrete * edge * (0.3 + 0.8 * small) * 0.7, shade("c6c0b4"), 0.93)
        put(concrete * step(0.10, 0.0, np.abs(z - 1.02)) * step(0.44, 0.60, small) * 0.35, shade("7a4a2f"), 0.95)

    iron = kind["bare"] | kind["gunmetal"]
    if iron.any():
        old = 0.55 * middle + 0.30 * small + 0.15 * big
        put(iron, shade("4a4038") * (0.7 + 0.5 * small)[:, None], 0.62, 0.55)
        put(iron * step(0.36, 0.52, old), shade("6f4029") * (0.55 + 0.75 * small)[:, None], 0.90, 0.10)
        put(iron * step(0.54, 0.66, old) * 0.8, shade("8a5530") * (0.6 + 0.6 * fine)[:, None], 0.93, 0.0)
        put(iron * step(0.40, 0.30, old) * 0.6, shade("6d6a66"), 0.45, 0.8)
        put(iron * edge * 0.5, shade("8b857d"), 0.40, 0.8)
        put(iron * np.clip(np.exp(-np.maximum(z, 0) / 0.10), 0, 1) * 0.7, soil * 0.8, 0.95, 0.0)
        lift += iron * (0.0020 * small + 0.0014 * fine)
        put(marks["bead"] * iron * 0.7, shade("5b5650"), 0.5, 0.6)
    put(kind["dark"], shade("17140f"), 0.95)

    solid = ~(kind["canvas"] | kind["dark"])
    put(np.clip(1.25 * corner + 0.45 * np.clip(1 - skin.open, 0, 1) ** 1.4, 0, 0.75) * solid, colour * 0.34, 0.95)

    if told.get("snow"):                                                 # dirty snow over earth: on what looks up, blown thin, full of crumbs
        lumps = skin.noise(0.13, 41, 3) - 0.5
        lies = 1.25 * (up - 0.62) + 0.95 * (middle - 0.5) + 0.70 * lumps + 0.40 * (skin.noise(0.035, 42, 2) - 0.5) + 0.55 * step(0.75, 0.15, z) * ~trodden - 0.62 * trodden - 0.10 * loose - 0.25 * step(0.75, 0.45, skin.open) - 0.05
        much = step(0.05, 0.26, lies) * np.where(earth | cloth, 1.0, 0.9 * wood) * (0.75 + 0.25 * step(0.2, 0.5, lies))
        put(much, shade("e6eaef") * (0.88 + 0.16 * middle + 0.10 * lumps)[:, None], 0.84)
        lift += 0.012 * much
        dirt = np.maximum(step(0.60, 0.69, skin.noise(0.045, 43, 2)) * (0.35 + 0.6 * step(0.36, 0.60, big)), step(0.59, 0.70, noise(p @ np.array([[0.74, 0.53, 0.41], [-0.62, 0.78, 0.11], [-0.26, -0.33, 0.91]], np.float32), 0.075, 44, 2)) * (0.15 + 0.75 * step(0.42, 0.62, middle)) * earth)
        put(much * dirt, soil * (0.8 + 0.5 * small)[:, None], 0.93)
        put(much * step(0.55, 0.75, 0.5 * big + 0.5 * middle) * 0.28, shade("8f8578"), 0.9)

    snow = kind["canvas"]
    put(snow, shade("eef1f5") * (0.92 + 0.08 * middle)[:, None], 0.80)
    put(snow * step(0.52, 0.74, big) * 0.25, shade("cfd8e3"), 0.82)
    lift += snow * (0.010 * skin.noise(0.22, 52, 2) + 0.0012 * fine)
    if np.any(soot > 0.02):
        put(np.clip(soot * (0.45 + 1.0 * middle), 0, 0.95) * ~snow, shade("1f1c1a"), 0.97)
    return {"colour": np.clip(colour, 0.004, 0.92), "rough": np.clip(rough + 0.06 * (small - 0.5), 0.04, 1), "metal": np.clip(metal, 0, 1), "lift": lift}


def crumbs_of(skin):
    return skin.noise(0.03, 45, 2) - 0.5
