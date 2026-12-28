"""Is this table round? Measured from the model, because the packs call it only "Table_03"."""

from __future__ import annotations

from functools import lru_cache

import cast_picture
import cast_seen
from cast_files import pack_name

ROUND, SQUARE, OVAL, LONG, HALF = "round", "square", "oval", "long", "half-round"


def _outline(points) -> tuple[float, float]:
    """(how much of its box the outline fills, short side by long side), seen from above."""
    import numpy as np

    flat = np.unique(np.round(points, 4), axis=0)
    if len(flat) < 3:
        return 0.0, 0.0
    flat = flat[np.lexsort((flat[:, 1], flat[:, 0]))]

    def half(rows):
        out: list = []
        for point in rows:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (point[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (point[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(point)
        return out[:-1]

    hull = np.asarray(half(flat) + half(flat[::-1]))
    x, y = hull[:, 0], hull[:, 1]
    area = abs(float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum())) / 2
    sides = hull.max(0) - hull.min(0)
    return (area / float(sides[0] * sides[1]) if sides.min() > 1e-6 else 0.0), (float(sides.min() / sides.max()) if sides.max() else 0.0)


def of(pack_id: str, member: str) -> str:
    """round, square, oval, long or half-round, seen from above; "" when it cannot be told. The tables, rugs and benches of
    the packs were measured once, that is on the sheet of `cast_seen`."""
    known = (cast_seen.sheet().get("shapes") or {}).get(cast_seen.key(pack_name(pack_id), member.rsplit("/", 1)[-1].rsplit(".", 1)[0]))
    return measure(pack_id, member) if known is None else str(known)


@lru_cache(maxsize=2048)
def measure(pack_id: str, member: str) -> str:
    import numpy as np

    model = cast_picture.mesh(pack_id, member)
    if model is None or not len(model.at):
        return ""
    points = model.at.reshape(-1, 3)
    low, high = float(points[:, 2].min()), float(points[:, 2].max())
    # The top says what a table is: round feet under a square top make no round table.
    top = points[points[:, 2] > high - 0.25 * (high - low)] if high - low > 1e-3 else points
    whole = np.ptp(points[:, :2], axis=0).max()
    top = top if np.ptp(top[:, :2], axis=0).max() > 0.6 * whole else points
    full, ratio = _outline(top[:, :2])
    if not full:
        return ""
    if full < 0.86 and full > 0.7:
        return ROUND if ratio > 0.9 else HALF if 0.42 < ratio < 0.62 and full > 0.76 and _flat_side(top[:, :2]) else OVAL
    return SQUARE if ratio > 0.86 else LONG


def _flat_side(points) -> bool:
    """A half circle has all its width at one edge."""
    import numpy as np

    low, high = points.min(0), points.max(0)
    axis = int(np.argmin(high - low))
    other, depth = 1 - axis, float(high[axis] - low[axis])
    wide = float(high[other] - low[other])
    return any(np.ptp(points[np.abs(points[:, axis] - edge) < 0.06 * depth][:, other]) > 0.9 * wide for edge in (low[axis], high[axis]))


def fits(wanted: str, found: str) -> float:
    """1 = as asked, 0.5 = near enough, 0 = another shape."""
    if wanted == found:
        return 1.0
    return 0.5 if {wanted, found} in ({ROUND, OVAL}, {LONG, OVAL}, {HALF, OVAL}) else 0.0
