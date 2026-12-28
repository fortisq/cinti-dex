"""From EZ-Tree's skeleton to triangles, in metres, the foot at the origin, inside a budget.

Every corner carries in COLOR_0 what the wind does to it: red = how much it flutters (0 on
bark, 0.3 at the stem of a twig, 1 at its tip), green = how much the whole tree bends there
(the square of its height), blue = the beat of its limb, alpha = 1."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

UP = np.array([0.0, 1.0, 0.0])
UNDER = 0.18  # the trunk goes on below the ground, so no foot hangs in the air on a slope


@dataclass
class Part:
    """Corners and triangles of one material."""
    places: list = field(default_factory=list)
    normals: list = field(default_factory=list)
    uvs: list = field(default_factory=list)
    winds: list = field(default_factory=list)
    tangents: list = field(default_factory=list)
    corners: list = field(default_factory=list)
    count: int = 0
    drawn: dict = field(default_factory=dict)  # wood: the branches that are there, as they were drawn

    def add(self, places, normals, uvs, winds, corners, tangents=None):
        self.places.append(np.asarray(places, np.float32))
        self.normals.append(np.asarray(normals, np.float32))
        self.uvs.append(np.asarray(uvs, np.float32))
        self.winds.append(np.asarray(winds, np.float32))
        if tangents is not None:
            self.tangents.append(np.asarray(tangents, np.float32))
        self.corners.append(np.asarray(corners, np.uint32) + self.count)
        self.count += len(places)

    @property
    def triangles(self) -> int:
        return sum(len(corners) for corners in self.corners) // 3

    def bend(self, height: float) -> None:
        """Leaves reach above the last twig, so the height of a tree is known when all of it is there."""
        for places, winds in zip(self.places, self.winds):
            winds[:, 1] = np.clip(places[:, 1] / height, 0, 1) ** 2

    def joined(self) -> dict:
        join = lambda parts: np.concatenate(parts) if parts else np.zeros((0, 3), np.float32)  # noqa: E731
        return {"POSITION": join(self.places), "NORMAL": join(self.normals), "TEXCOORD_0": join(self.uvs),
                "COLOR_0": join(self.winds), **({"TANGENT": join(self.tangents)} if self.tangents else {}),
                "indices": np.concatenate(self.corners)}


@dataclass
class Chain:
    """A trunk, limb or twig from its start to its very tip."""
    points: np.ndarray
    radius: np.ndarray
    level: int
    limb: int
    number: int
    parent: int = -1  # the number of the chain it grows on


@dataclass
class Skeleton:
    chains: list
    leaf_at: np.ndarray
    leaf_turn: np.ndarray
    leaf_size: np.ndarray
    height: float
    evergreen: bool
    roots: float = 1.0  # how much the foot spreads


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _dice(number: int) -> float:
    value = (number * 0x9E3779B1) & 0xFFFFFFFF
    value = ((value ^ (value >> 15)) * 0x2C1B3C6D) & 0xFFFFFFFF
    return (value ^ (value >> 13)) / 0xFFFFFFFF


def read(grown: dict, height: float, wide: float = 1.0, thick: float = 1.0) -> Skeleton:
    """EZ-Tree's own units become metres; twigs that go on from the end of another are one."""
    branches = grown["branches"]
    evergreen = grown["type"] == "evergreen"
    goes_on, limb = {}, {}
    for number, branch in enumerate(branches):
        parent = branch["parent"]
        if parent >= 0 and not evergreen and parent not in goes_on:
            goes_on[parent] = number  # the first child of a deciduous branch is its own tip
        limb[number] = 0 if parent < 0 else (number if branch["level"] == 1 else limb[parent])
    followers = set(goes_on.values())
    head = {}
    for number, branch in enumerate(branches):
        head[number] = head[branch["parent"]] if number in followers else number
    chains = []
    for number, branch in enumerate(branches):
        if number in followers:
            continue
        points, radius, next_ = list(branch["at"]), list(branch["radius"]), goes_on.get(number)
        while next_ is not None:
            points += branches[next_]["at"][1:]
            radius += branches[next_]["radius"][1:]
            next_ = goes_on.get(next_)
        chains.append(Chain(np.array(points, float), np.array(radius, float), branch["level"], limb[number], number,
                            head.get(branch["parent"], -1)))
    leaves = grown["leaves"]
    leaf_at = np.array([leaf["at"] for leaf in leaves], float).reshape(-1, 3)
    size = np.array([leaf["size"] for leaf in leaves], float)
    top = max(chain.points[:, 1].max() for chain in chains)
    if len(leaf_at):
        top = max(top, np.quantile(leaf_at[:, 1] + size * 0.6, 0.995))
    scale = height / top
    stretch = np.array([scale * wide, scale, scale * wide])
    for chain in chains:
        chain.points *= stretch
        chain.radius *= scale * thick
    return Skeleton(chains, leaf_at * stretch, np.array([leaf["turn"] for leaf in leaves], float).reshape(-1, 4),
                    size * scale, height, evergreen)


def _simpler(points: np.ndarray, radius: np.ndarray, off: float) -> np.ndarray:
    """Which rings a bent tube needs so that it is nowhere further off than this."""
    whole = np.column_stack([points, radius * 1.5])
    keep = {0, len(whole) - 1}
    todo = [(0, len(whole) - 1)]
    while todo:
        first, last = todo.pop()
        if last - first < 2:
            continue
        line = whole[last] - whole[first]
        between = whole[first + 1:last] - whole[first]
        along = np.clip(between @ line / max(line @ line, 1e-12), 0, 1)
        away = np.linalg.norm(between - along[:, None] * line, axis=1)
        worst = int(away.argmax())
        if away[worst] > off:
            middle = first + 1 + worst
            keep.add(middle)
            todo += [(first, middle), (middle, last)]
    return np.array(sorted(keep))


def _sides(radius: float, most: int) -> int:
    for thick, sides in ((0.22, 12), (0.12, 9), (0.06, 7), (0.03, 5), (0.016, 4)):
        if radius > thick:
            return min(sides, most)
    return 3


def beat(limb: int, number: int) -> float:
    return (_dice(limb + 1) + 0.12 * _dice(number + 77)) % 1.0


def _nearest(line: np.ndarray, point: np.ndarray) -> np.ndarray:
    """The point of a bent line that is nearest to another point."""
    first, way = line[:-1], np.diff(line, axis=0)
    along = np.clip(((point - first) * way).sum(1) / np.maximum((way ** 2).sum(1), 1e-12), 0, 1)
    there = first + along[:, None] * way
    return there[np.linalg.norm(there - point, axis=1).argmin()]


def tube(part: Part, chain: Chain, sides: int, off: float, tile: float, tall: float,
         halves: bool, foot: float | None):
    """One branch as rings of corners, its bark once or more around it. It starts on the branch it
    grows on as that one was drawn: made simpler, it no longer is where it was."""
    points, radius = chain.points, np.maximum(chain.radius, 0.0025)
    keep = _simpler(points, radius, off)
    points, radius = points[keep], radius[keep]
    if chain.parent in part.drawn:
        points[0] = _nearest(part.drawn[chain.parent], points[0])
    part.drawn[chain.number] = points
    if foot is not None:
        # Roots spread the trunk where it enters the ground.
        flare = radius[0]
        rings = np.array([-UNDER, 0.0, flare * 0.55, flare * 1.3, flare * 2.6])
        rings = rings[rings < max(points[1][1] * 0.8, 0.01)]
        low = np.column_stack([np.interp(rings, points[:2, 1], points[:2, 0]), rings,
                               np.interp(rings, points[:2, 1], points[:2, 2])])
        radius = np.concatenate([np.interp(rings, points[:2, 1], radius[:2]), radius[1:]])
        points = np.concatenate([low, points[1:]])
    ahead = np.gradient(points, axis=0) if len(points) > 1 else np.array([UP])
    ahead = _unit(ahead)
    side = np.cross(ahead[0], [0.0, 0.0, 1.0] if abs(ahead[0][2]) < 0.9 else [1.0, 0.0, 0.0])
    around = np.arange(sides + 1) / sides
    angle = around * math.tau + _dice(chain.number) * math.tau
    wraps = 1 if halves else max(1, round(math.tau * radius[0] / tile))
    long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    length = tile * tall if halves or math.tau * radius[0] > tile * 0.6 else max(math.tau * radius[0], 0.12) * tall * 1.4
    places, normals, uvs, winds, tangents = [], [], [], [], []
    start = _dice(chain.number + 5)
    for ring, (point, thick, way) in enumerate(zip(points, radius, ahead)):
        side = _unit(side - way * (side @ way))
        other = np.cross(way, side)
        out = np.cos(angle)[:, None] * side + np.sin(angle)[:, None] * other
        wide = np.full(sides + 1, thick)
        if foot:
            lobes = foot * 0.42 + foot * 0.30 * np.cos(4 * angle + chain.number) + foot * 0.16 * np.cos(7 * angle + 1.3)
            wide = thick * (1 + lobes * math.exp(-max(point[1], 0.0) / (1.5 * radius[0])))
        places.append(point + out * wide[:, None])
        normals.append(out)
        tangents.append(np.column_stack([-np.sin(angle)[:, None] * side + np.cos(angle)[:, None] * other, np.ones(sides + 1)]))
        u = around * wraps + start
        if halves:  # trunk on the left half of the picture, twigs on the right one
            u = 0.004 + around * 0.492 + (0.0 if chain.level == 0 else 0.5)
        uvs.append(np.column_stack([u, np.full(sides + 1, start - long[ring] / length)]))
        winds.append(np.column_stack([np.zeros((sides + 1, 2)),
                                      np.full(sides + 1, beat(chain.limb, chain.number)), np.ones(sides + 1)]))
    row = sides + 1
    corners = [(r * row + s, r * row + s + 1, (r + 1) * row + s, r * row + s + 1, (r + 1) * row + s + 1, (r + 1) * row + s)
               for r in range(len(points) - 1) for s in range(sides)]
    part.add(np.concatenate(places), np.concatenate(normals), np.concatenate(uvs), np.concatenate(winds),
             np.array(corners).reshape(-1), np.concatenate(tangents))


def wood(tree: Skeleton, budget: int, tile: float, tall: float, halves: bool, most: int = 12,
         thin: float = 0.0, levels: int = 9) -> Part:
    """All branches, as fine as the budget allows."""
    off = 0.006
    chains = [chain for chain in tree.chains if chain.level <= levels]
    while True:
        part = Part()
        for chain in chains:
            if chain.level and (chain.radius[0] < thin or chain.parent not in part.drawn):
                continue
            tube(part, chain, _sides(chain.radius[0], most), off * (1 + 2 * (chain.level > 1)),
                 tile, tall, halves, tree.roots if chain.level == 0 else None)
        if part.triangles <= budget or off > 0.6:
            return part
        off *= 1.35
        if off > 0.05:
            most = max(4, most - 1)
        if off > 0.12:
            thin = max(thin * 1.25, 0.004)


def _turned(turn: np.ndarray, v: np.ndarray) -> np.ndarray:
    axis, w = turn[:, :3], turn[:, 3:4]
    t = 2 * np.cross(axis, v)
    return v + w * t + np.cross(axis, t)


def crown(tree: Skeleton) -> tuple[np.ndarray, np.ndarray]:
    """The middle of the leaves, a little low, and how far they reach."""
    low, high = np.quantile(tree.leaf_at, 0.03, 0), np.quantile(tree.leaf_at, 0.97, 0)
    middle = (low + high) / 2
    return middle - UP * (high - low)[1] * 0.12, np.maximum((high - low) / 2, 0.25)


def foliage(tree: Skeleton, budget: int, wide: float, stem: float, larger: float = 1.0, seed: int = 0, share: float = 1.0,
            crossed: bool = True) -> Part:
    """Every leaf spot of EZ-Tree gets two crossed pictures of a twig, or from far away only one. When there are more spots
    than triangles, evenly spread ones go and the others grow. `share`: how many are still there in autumn."""
    part = Part()
    spots = round(len(tree.leaf_at) * share)
    room = min(spots, budget // (4 if crossed else 2))
    if not room:
        return part
    kept = np.unique(np.linspace(0, len(tree.leaf_at) - 1, room).round().astype(int))
    size = tree.leaf_size[kept] * larger * min(2.6, math.sqrt(spots / len(kept) * (1 if crossed else 1.6))) ** 0.92
    at, turn = tree.leaf_at[kept], tree.leaf_turn[kept]
    middle, reach = crown(tree)
    luck = np.random.default_rng(seed + 3)

    # The nearest branch gives the leaf its beat.
    spine = np.concatenate([np.column_stack([chain.points, np.full(len(chain.points), beat(chain.limb, chain.number))])
                            for chain in tree.chains])
    beats = np.empty(len(at))
    for first in range(0, len(at), 256):
        some = at[first:first + 256]
        beats[first:first + 256] = spine[((some[:, None] - spine[None, :, :3]) ** 2).sum(-1).argmin(1), 3]

    outside = np.linalg.norm((at - middle) / reach, axis=1)
    up = (at[:, 1] - at[:, 1].min()) / max(np.ptp(at[:, 1]), 0.1)
    order = np.argsort(np.argsort(0.6 * outside + 0.45 * up + luck.normal(0, 0.10, len(at)))) / len(at)
    cell = np.digitize(order, (0.20, 0.50, 0.84))

    w, l = size * wide, size
    for quarter in (0.0, math.pi / 2) if crossed else (None,):
        # A single one stands any way around its twig.
        turned = np.full(len(at), quarter) if crossed else luck.uniform(0, math.pi, len(at))
        flat = _turned(turn, np.column_stack([np.cos(turned), np.zeros(len(at)), -np.sin(turned)]))
        ahead = _turned(turn, np.tile(UP, (len(at), 1)))
        face = np.cross(flat, ahead)
        left, right = -stem * w, (1 - stem) * w
        places = np.stack([at + flat * left[:, None], at + flat * right[:, None],
                           at + flat * right[:, None] + ahead * l[:, None],
                           at + flat * left[:, None] + ahead * l[:, None]], 1)
        # Lit as a crown, not as a heap of paper: mostly the way out of the crown, a little the card.
        out = _unit((places - middle) / reach ** 2 * reach.mean() + UP * (0.45 if tree.evergreen else 0.30))
        facing = np.sign((face * out.mean(1)).sum(-1))[:, None] * face
        normals = _unit(out + 0.35 * facing[:, None, :])
        u0, v0 = (cell % 2) * 0.5, (cell // 2) * 0.5
        a, b = 10 / 1024, 0.5 - 10 / 1024
        flip = luck.random(len(at)) < 0.5
        ua, ub = np.where(flip, u0 + b, u0 + a), np.where(flip, u0 + a, u0 + b)
        if stem != 0.5:  # a turned picture has its stem on the other side
            shift = np.where(flip, (2 * stem - 1), 0.0) * w
            places += (flat * shift[:, None])[:, None, :]
        uvs = np.stack([np.column_stack([ua, v0 + b]), np.column_stack([ub, v0 + b]),
                        np.column_stack([ub, v0 + a]), np.column_stack([ua, v0 + a])], 1)
        flutter = np.tile([0.3, 0.3, 1.0, 1.0], (len(at), 1))
        winds = np.stack([flutter, np.zeros_like(flutter), np.tile(beats[:, None], (1, 4)), np.ones((len(at), 4))], -1)
        first = np.arange(len(at))[:, None] * 4
        corners = (first + np.array([[0, 1, 2, 0, 2, 3]])).reshape(-1)
        part.add(places.reshape(-1, 3), normals.reshape(-1, 3), uvs.reshape(-1, 2), winds.reshape(-1, 4), corners)
    return part


def sprays(tree: Skeleton, branches: Part, budget: int, thick: float, seed: int, share: float, sides: int = 7) -> Part:
    """Bare twigs as thin cones where EZ-Tree has its leaves, on branches that are there. A picture
    of fine twigs turns to blots in the distance, for its small copies cannot hold a line."""
    part = Part()
    spine = np.concatenate([np.column_stack([chain.points, np.full(len(chain.points), beat(chain.limb, chain.number)),
                                             np.full(len(chain.points), chain.number in branches.drawn)]) for chain in tree.chains])
    near = np.array([((spot - spine[:, :3]) ** 2).sum(-1).argmin() for spot in tree.leaf_at])
    held = np.flatnonzero(spine[near, 4])
    spots = round(len(held) * share)
    room = min(spots, budget // (3 * (1 + sides)))
    if room < 1:
        return part
    kept = held[np.unique(np.linspace(0, len(held) - 1, room).round().astype(int))]
    luck = np.random.default_rng(seed + 9)
    many = len(kept)
    at, turn = tree.leaf_at[kept], tree.leaf_turn[kept]
    long = tree.leaf_size[kept] * luck.uniform(0.85, 1.15, many) * min(1.5, math.sqrt(spots / many)) ** 0.5
    ahead = _unit(_turned(turn, np.tile(UP, (many, 1))) + luck.normal(0, 0.12, (many, 3)))
    flat = _turned(turn, np.tile([1.0, 0.0, 0.0], (many, 1)))
    beats = spine[near[kept], 3]
    for number in range(1 + sides):
        if number == 0:
            foot, way, length, wide, sway = at, ahead, long, thick, 0.3
        else:
            up = 0.12 + 0.70 * (number - 1) / max(sides - 1, 1) + luck.uniform(-0.05, 0.05, many)
            around = number * 2.4 + luck.uniform(-0.5, 0.5, many)
            lean = luck.uniform(0.55, 1.0, many)
            side = _unit(flat - ahead * (flat * ahead).sum(-1, keepdims=True))
            out = np.cos(around)[:, None] * side + np.sin(around)[:, None] * np.cross(ahead, side)
            way = _unit(np.cos(lean)[:, None] * ahead + np.sin(lean)[:, None] * out + UP * 0.10)
            foot = at + ahead * (long * up)[:, None]
            length, wide, sway = long * (0.66 - 0.42 * up) * luck.uniform(0.75, 1.2, many), thick * 0.62, 0.3 + 0.7 * up
        across = _unit(np.cross(way, np.where(np.abs(way[:, 1:2]) < 0.9, UP, [1.0, 0.0, 0.0])))
        other = np.cross(way, across)
        rims = [math.cos(turn_) * across + math.sin(turn_) * other for turn_ in (0.0, math.tau / 3, 2 * math.tau / 3)]
        places = np.stack([*(foot + rim * wide for rim in rims), foot + way * length[:, None]], 1)
        normals = np.stack([*rims, way], 1)
        u = luck.random(many)
        uvs = np.stack([np.column_stack([u + n * 0.02, np.zeros(many)]) for n in range(3)] + [np.column_stack([u + 0.02, length * 0.4])], 1)
        flutter = np.column_stack([np.tile(np.broadcast_to(np.asarray(sway, float), (many,))[:, None], (1, 3)), np.ones(many)])
        winds = np.stack([flutter, np.zeros_like(flutter), np.tile(beats[:, None], (1, 4)), np.ones((many, 4))], -1)
        first = np.arange(many)[:, None] * 4
        corners = (first + np.array([[0, 1, 3, 1, 2, 3, 2, 0, 3]])).reshape(-1)
        part.add(places.reshape(-1, 3), normals.reshape(-1, 3), uvs.reshape(-1, 2), winds.reshape(-1, 4), corners)
    return part


def fronds(tree: Skeleton, count: int, long: float, seed: int, pieces: int = 7, shades: int = 0) -> Part:
    """The crown of a palm: ribs that bend down under their own weight, a half of leaflets on each
    side. EZ-Tree says where on the trunk each one grows and which way it points. With `shades`
    they are folded paper in plain colours."""
    part = Part()
    luck = np.random.default_rng(seed)
    limbs = sorted((chain for chain in tree.chains if chain.level == 1), key=lambda chain: chain.points[0][1])
    limbs = [limbs[at] for at in np.linspace(0, len(limbs) - 1, min(count, len(limbs))).round().astype(int)]
    trunk = tree.chains[0].points
    top = trunk[-1]
    for number, limb in enumerate(limbs):
        young = number / max(len(limbs) - 1, 1)
        dry = young < 0.12
        reach = limb.points[-1] - limb.points[0]
        turn = math.atan2(reach[2], reach[0])
        out = np.array([math.cos(turn), 0.0, math.sin(turn)])
        rise = math.radians(-62 if dry else -14 + 92 * young ** 0.85) + luck.normal(0, 0.10)
        length = long * (0.72 + 0.28 * math.sin(math.pi * min(1.0, 0.25 + 0.6 * young))) * luck.uniform(0.9, 1.08) * (0.75 if dry else 1)
        steps = np.linspace(0, 1, pieces + 1)
        falls = rise - math.radians(26 if dry else 62) * steps ** 1.5 * luck.uniform(0.8, 1.2)
        ways = np.cos(falls)[:, None] * out + np.sin(falls)[:, None] * UP
        start = top - UP * (1 - young) * 0.09 * long + out * tree.chains[0].radius[-1] * 0.6
        rib = start + np.concatenate([[np.zeros(3)], np.cumsum((ways[1:] + ways[:-1]) / 2, axis=0)]) * length / pieces
        side = np.cross(out, UP)
        roll = luck.normal(0, 0.28)
        over = np.cross(side, ways)
        beat_ = beat(limb.number, limb.number)
        strip = 3 if dry else min(2, int(young * 1.6 + luck.uniform(0.35, 1.0)))
        for hand in (-1, 1):
            fold = math.radians(24 - 46 * (1 - young)) + hand * roll * 0.4
            away = hand * side * math.cos(fold) + over * math.sin(fold)
            wide = 0.125 * long * (1.25 if shades else 1.0)
            if shades:
                wide = wide * np.clip(np.minimum(steps * 5 + 0.25, (1 - steps) * 2.4 + 0.02), 0, 1)[:, None]
            edge = rib + away * wide - UP * 0.10 * long * 0.35 * steps[:, None]
            if shades:
                triangles = []
                for a in range(pieces):
                    triangles += [(rib[a], rib[a + 1], edge[a + 1]), (rib[a], edge[a + 1], edge[a])]
                triangles = np.array(triangles)[:, ::hand]
                tone = {0: 1.6, 1: 3.4, 2: 5.0, 3: 0.4}[strip]
                _facets(part, triangles, lambda normal, at, tone=tone: tone + 1.2 * np.abs(normal[:, 1]) + 0.9 * normal[:, 0], 0, 0.45, beat_, shades)
                continue
            places = np.concatenate([rib, edge])
            normals = _unit(np.concatenate([over, over]) * 0.7 + _unit(places - (top - UP * 0.25 * long)) * 0.7 + UP * 0.25)
            v = (strip + np.repeat([0.004, 0.985], pieces + 1)) / 4
            uvs = np.column_stack([np.tile(steps, 2), v])
            flutter = np.concatenate([0.25 + 0.45 * steps, 0.35 + 0.65 * steps])
            winds = np.column_stack([flutter, np.zeros(len(places)), np.full(len(places), beat_), np.ones(len(places))])
            row = pieces + 1
            corners = [(a, a + 1, row + a + 1, a, row + a + 1, row + a)[::hand] for a in range(pieces)]
            part.add(places, normals, uvs, winds, np.array(corners).reshape(-1))
    return part


# -- low poly -----------------------------------------------------------------------------------

SNOW = 5  # from this shade on the palette is white when there is snow


def _ball(steps: int) -> tuple[np.ndarray, np.ndarray]:
    g = (1 + math.sqrt(5)) / 2
    points = [(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g),
              (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
             (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    points = [np.array(p, float) / math.sqrt(1 + g * g) for p in points]
    for _ in range(steps):
        known, finer = {}, []

        def middle(a, b):
            key = (min(a, b), max(a, b))
            if key not in known:
                known[key] = len(points)
                points.append(_unit(points[a] + points[b]))
            return known[key]
        for a, b, c in faces:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            finer += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = finer
    return np.array(points), np.array(faces)


def _facets(part: Part, triangles: np.ndarray, shade, row: int, flutter, beat_: float, shades: int):
    """Flat triangles, each with one plain colour out of the palette."""
    normal = _unit(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]))
    shade = np.clip(np.asarray(shade(normal, triangles.mean(1)) if callable(shade) else shade), 0, shades - 1).round()
    u = np.broadcast_to((shade + 0.5) / shades, (len(triangles),))
    uv = np.repeat(np.column_stack([u, np.full(len(triangles), (row + 0.5) / 2)]), 3, 0)
    places = triangles.reshape(-1, 3)
    wind = np.column_stack([np.broadcast_to(flutter, (len(places),)), np.zeros(len(places)),
                            np.full(len(places), beat_), np.ones(len(places))])
    part.add(places, np.repeat(normal, 3, 0), uv, wind, np.arange(len(places)))


def _cut(chain: Chain, part: float) -> Chain:
    """The first part of a branch; the rest would stick out of the crown."""
    long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(chain.points, axis=0), axis=1))])
    end = long[-1] * part
    kept = long < end
    point = [np.interp(end, long, chain.points[:, axis]) for axis in range(3)]
    return Chain(np.vstack([chain.points[kept], point]), np.append(chain.radius[kept], np.interp(end, long, chain.radius)),
                 chain.level, chain.limb, chain.number, chain.parent)


def _hidden(trunk: Chain, stones: list) -> float:
    """How much of the trunk to keep, so that its end is not seen: the highest place inside a stone."""
    for part in np.arange(0.96, 0.5, -0.02):
        end = _cut(trunk, part).points[-1]
        if any((((end - centre) / spread) ** 2).sum() < 0.5 for centre, spread in stones):
            return float(part)
    return 0.78


def plain_wood(tree: Skeleton, budget: int, shades: int, leaves: bool, limbs: bool = True, stones: list = ()) -> Part:
    """Few-sided trunk and main limbs with flat sides. Under leaves a trunk ends inside a stone."""
    part = Part()
    whole = tree.chains
    if leaves:
        whole = [_cut(chain, 0.62 if chain.level else _hidden(chain, stones)) for chain in whole if limbs or not chain.level]
    levels = 1 if any(chain.level == 1 for chain in whole) else 0
    chains = sorted((chain for chain in whole if chain.level <= levels + (budget > 1200)), key=lambda c: -c.radius[0])
    for chain in chains:
        if chain.level and chain.parent not in part.drawn:
            continue
        rough = Part(drawn=part.drawn)
        thick = Chain(chain.points, chain.radius * (1.15 if chain.level == 0 else 1.35), chain.level, chain.limb, chain.number, chain.parent)
        tube(rough, thick, 7 if chain.level == 0 else (5 if chain.level == 1 else 3), 0.05 * tree.height / 8, 1.0, 1.0, False, tree.roots if chain.level == 0 else None)
        done = rough.joined()
        if part.triangles + rough.triangles > budget:
            break
        triangles = done["POSITION"][done["indices"].reshape(-1, 3)]
        _facets(part, triangles, lambda normal, at: 3.4 + 2.2 * normal[:, 1] + 1.8 * normal[:, 0], 1, 0.0,
                beat(chain.limb, chain.number), shades)
    return part


def _together(centres: np.ndarray, spreads: np.ndarray) -> np.ndarray:
    """No stone hangs in the air alone: each one is moved until it lies in one of the others."""
    centres = centres.copy()
    done = [int(np.argmin(centres[:, 1]))]
    left = [number for number in range(len(centres)) if number != done[0]]
    while left:
        apart = np.array([[np.linalg.norm((centres[a] - centres[b]) / (spreads[a] + spreads[b])) for b in done] for a in left])
        row, column = np.unravel_index(apart.argmin(), apart.shape)
        mine, other = left.pop(row), done[column]
        if apart[row, column] > 0.72:
            centres[mine] = centres[other] + (centres[mine] - centres[other]) * 0.72 / apart[row, column]
        done.append(mine)
    return centres


def lumps(tree: Skeleton, budget: int, count: int, shades: int, seed: int) -> tuple[Part, list]:
    """The crown as a few cut stones of leaves, where EZ-Tree has its leaves, and where they are."""
    part = Part()
    luck = np.random.default_rng(seed)
    at = tree.leaf_at
    centres = at[luck.choice(len(at), count, replace=False)]
    for _ in range(14):
        nearest = ((at[:, None] - centres[None]) ** 2).sum(-1).argmin(1)
        centres = np.array([at[nearest == n].mean(0) if (nearest == n).any() else centres[n] for n in range(count)])
    middle, reach = crown(tree)
    ball, faces = _ball(2 if budget // count >= 320 else 1)
    used = [number for number in range(count) if (nearest == number).any()]
    spreads = []
    for number in used:
        mine = at[nearest == number]
        spread = np.maximum(np.quantile(np.abs(mine - centres[number]), 0.8, 0) * 1.42 + tree.leaf_size.mean() * 0.5, 0.12)
        spread = spread * 0.55 + spread.mean() * 0.45
        spreads.append(spread * np.array([1, 0.86, 1]))
    centres, spreads = _together(centres[used], np.array(spreads)), np.array(spreads)
    for number in np.argsort(centres[:, 1]):
        spread = spreads[number]
        waves = luck.normal(size=(5, 3)) * 2.2
        beats = luck.random(5) * math.tau
        rough = 1 + 0.10 * np.sin(ball @ waves.T + beats).sum(1) + luck.normal(0, 0.035, len(ball))
        points = centres[number] + ball * rough[:, None] * spread
        points[:, 1] = np.maximum(points[:, 1], centres[number][1] - spread[1] * 0.72)
        lift = (centres[number][1] - middle[1]) / reach[1]
        _facets(part, points[faces],
                lambda normal, where, lift=lift: 3.1 + 2.5 * normal[:, 1] + 0.9 * lift + 0.7 * normal[:, 0]
                + 1.0 * (where[:, 1] - centres[number][1]) / spread[1],
                0, 0.45, _dice(int(number) + 11), shades)
    return part, list(zip(centres, spreads))


def tiers(tree: Skeleton, budget: int, count: int, shades: int, seed: int, snow: bool = False) -> Part:
    """A conifer as skirts of hanging points, one above the other. Snow leaves their rims green."""
    part = Part()
    luck = np.random.default_rng(seed)
    low, high = np.quantile(tree.leaf_at[:, 1], 0.02), tree.height
    trunk = tree.chains[0].points
    reach = np.linalg.norm(tree.leaf_at[:, [0, 2]] - np.column_stack([np.interp(tree.leaf_at[:, 1], trunk[:, 1], trunk[:, a]) for a in (0, 2)]), axis=1)
    points = max(6, min(11, budget // count // (8 if snow else 4)))
    for number in range(count):
        part_up = number / count
        bottom = low + (high - low) * part_up * 0.90
        top = min(high, bottom + (high - low) * (1.0 / count * 2.1))
        if number == count - 1:
            top = high
        near = np.abs(tree.leaf_at[:, 1] - bottom) < (high - low) / count
        wide = (np.quantile(reach[near], 0.9) if near.any() else 0.4) + tree.leaf_size.mean() * 0.3
        axis = lambda y: np.array([np.interp(y, trunk[:, 1], trunk[:, 0]), y, np.interp(y, trunk[:, 1], trunk[:, 2])])  # noqa: E731
        peak, turn = axis(top), luck.random() * math.tau
        rim, inner = [], []
        for step in range(points * 2):
            angle = turn + step / (points * 2) * math.tau
            out = np.array([math.cos(angle), 0.0, math.sin(angle)])
            far = wide * (luck.uniform(0.92, 1.12) if step % 2 == 0 else luck.uniform(0.66, 0.76))
            drop = -0.10 * wide * luck.uniform(0.7, 1.5) if step % 2 == 0 else 0.10 * wide
            rim.append(axis(bottom) + out * far + UP * drop)
            inner.append(axis(bottom + 0.16 * wide) + out * wide * 0.18)
        triangles, kinds = [], []  # 0 needles, 1 underneath, 2 snow
        for step in range(points * 2):
            a, b = rim[step], rim[(step + 1) % (points * 2)]
            if snow:
                c, d = (peak + (corner - peak) * (0.74 if (step + number) % 2 == odd else 0.86) for odd, corner in enumerate((a, b)))
                triangles += [(peak, d, c), (c, d, b), (c, b, a)]
                kinds += [2, 0, 0]
            else:
                triangles.append((peak, b, a))
                kinds.append(0)
            triangles.append((a, b, inner[step]))
            kinds.append(1)
        triangles, kinds = np.array(triangles), np.array(kinds)

        def shade(normal, _, kinds=kinds, part_up=part_up):
            needles = 3.2 + 2.4 * normal[:, 0] + 1.6 * normal[:, 1] + 1.4 * part_up
            white = SNOW + 1.0 + 1.6 * normal[:, 0]
            return np.select([kinds == 1, kinds == 2], [0.4, np.maximum(white, SNOW)], np.minimum(needles, SNOW - 1) if snow else needles)
        _facets(part, triangles, shade, 0, 0.35, _dice(number + 3), shades)
    return part
