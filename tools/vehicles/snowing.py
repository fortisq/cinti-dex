"""How snow meets what it lies on, in the paint of a winter look.

The snow of a model is a shape of its own, and a shape ends in a line, like paper. Real snow ends in crumbs: it gets thin,
what is under it shines through, and grains lie on well beyond its edge. So every point of the building learns how much
snow there is around it (a coarse grid in space), takes grains of it, and the thin rim of the snow takes some of the
colour below. Used by paint.paint() for the looks that end with "-snow".
"""
import numpy as np

REACH = 0.15                                                           # how far the grains lie beyond the edge, metres
LEVEL = 0.5                                                            # floors, roofs and sills above one another stay apart


def soft(grid, radius):
    """Three plain averages over the two level directions: nearly a bell curve."""
    for _ in range(3):
        for axis in (0, 1):
            wide = np.concatenate([np.repeat(grid.take([0], axis) * 0, radius + 1, axis), grid, np.repeat(grid.take([0], axis) * 0, radius, axis)], axis)
            total = np.cumsum(wide, axis, dtype=np.float32)
            size = 2 * radius + 1
            grid = (total.take(range(size, total.shape[axis]), axis) - total.take(range(total.shape[axis] - size), axis)) / size
    return grid


def levels(grid):
    """The level itself and the ones above and below it."""
    done = grid.copy()
    done[:, :, 1:] = np.maximum(done[:, :, 1:], grid[:, :, :-1])
    done[:, :, :-1] = np.maximum(done[:, :, :-1], grid[:, :, 1:])
    return done


def settle(skin, made, white, step):
    """Changes the colour, roughness and height in `made` where snow ends or is near."""
    snow = (skin.kind == 3) & (skin.node == 1)
    if not snow.any():
        return
    place, up = skin.place, skin.normal[:, 2]
    size = max(0.030, 1.4 * float(np.median(skin.metres[snow])))
    low = place[snow].min(axis=0) - 0.5
    count = np.ceil((place[snow].max(axis=0) + 0.5 - low) / (size, size, LEVEL)).astype(int) + 1
    spot = np.floor((place - low) / (size, size, LEVEL)).astype(int)
    inside = ((spot >= 0) & (spot < count)).all(axis=1)
    spot = np.clip(spot, 0, count - 1)
    flat = np.ravel_multi_index(spot.T, count)

    def grid(mask, value=None):
        return np.bincount(flat[mask], None if value is None else value[mask], int(np.prod(count))).reshape(count).astype(np.float32)
    there = levels((grid(snow) > 0).astype(np.float32))
    there = (soft(there, 1) > 0.35).astype(np.float32)                 # texels lie farther apart than cells here and there
    around = soft(there, max(1, round(REACH / size / 1.6))).ravel()[flat] * inside
    lumps, crumbs = skin.noise(0.11, 201, 2) - 0.5, skin.noise(0.030, 202, 2) - 0.5
    colour, ground = made["colour"], ~snow & (skin.kind != 4)

    # what lies below, for the thin rim of the snow
    top = ground & inside & (up > 0.3)
    if top.any():
        much = soft(grid(top), 2)
        much = much[:, :, :] + np.pad(much, ((0, 0), (0, 0), (1, 0)))[:, :, :-1]
        below = []
        for k in range(3):
            layer = soft(grid(top, colour[:, k]), 2)
            below.append(((layer + np.pad(layer, ((0, 0), (0, 0), (1, 0)))[:, :, :-1]) / np.maximum(much, 1e-4)).ravel()[flat])
        known = (much.ravel()[flat] > 1e-3) & inside
        thin = snow * known * step(0.86, 0.52, around + 0.55 * lumps + 0.45 * crumbs) * 0.78
        colour += (np.stack(below, axis=1) * 0.9 - colour) * thin[:, None]
        made["lift"] -= thin * 0.004

    # grains beyond the edge, and a breath of snow on everything that looks up
    lies = np.clip((up - 0.30) / 0.35, 0, 1) * ground
    grains = step(0.16, 0.46, around + 0.75 * lumps + 0.60 * crumbs) * (around > 0.015)
    breath = step(0.10, 0.34, 0.8 * (skin.noise(0.65, 203, 2) - 0.5) + 0.5 * lumps + 0.6 * crumbs) * 0.55
    much = np.clip(np.maximum(grains * 0.94, breath) * lies, 0, 1)
    colour += (white * (0.90 + 0.14 * lumps)[:, None] - colour) * much[:, None]
    made["rough"] += (0.86 - made["rough"]) * much
    made["metal"] *= 1 - much
    made["lift"] += 0.0035 * grains * lies


def dust(skin, made, white, step):
    """A night's snow on a vehicle that stood outside: on roof, bonnet and cover, half slipped off, none on what turns or is hot."""
    up, open_ = skin.normal[:, 2], skin.open
    broad, lumps, crumbs = skin.noise(0.55, 211, 3) - 0.5, skin.noise(0.12, 212, 2) - 0.5, skin.noise(0.032, 213, 2) - 0.5
    place = 1.5 * (up - 0.80) + 1.15 * broad + 0.55 * lumps + 0.35 * crumbs + 0.20 * np.clip(1 - skin.cavity, 0, 1) - 0.35 * (open_ < 0.45)
    much = step(-0.02, 0.24, place) * (up > 0.25) * (skin.node == 0) * ~np.isin(skin.kind, (4, 9))
    thin = 0.35 * step(-0.30, 0.05, place) * (up > 0.25) * (skin.node == 0)
    much = np.maximum(much * 0.95, thin)
    made["colour"] += (white * (0.92 + 0.20 * lumps)[:, None] - made["colour"]) * much[:, None]
    made["rough"] += (0.84 - made["rough"]) * much
    made["metal"] *= 1 - much
    made["lift"] += 0.006 * much * (1 + lumps)
