"""Both hands on the weapon: how a realistic person carries and aims a rifle or a pistol.

DEX owns no movements of people with firearms. The legs, the back and the head of the usual ones
fit; only the arms are wrong. So the arms are worked out anew, picture by picture: the weapon
gets its place at the chest, and shoulder, elbow, wrist and fingers follow from where the hands have
to be. Aiming is made from the standing movement in the same way.

The weapon is a .glb whose barrel points to +Z, whose up is +Y and whose origin lies where the right
fist closes (tools/vehicles makes ours). Everything here is in the model's own space: +Y up, the
face towards +Z, so that the left hand is at +X. Lengths are metres for arms of 0.53 m.
"""

from __future__ import annotations

import numpy as np

import glb

CARRY = ("idle", "walk", "run", "sprint", "sneak", "duck", "look", "look-2", "shift", "hit", "hit-2")
CROUCHED = ("duck", "sneak")
UPRIGHT = ("idle", "look", "look-2", "shift", "walk", "talk", "hit", "hit-2")
RATE = 30
ARMS = 0.53
# Where the left hand holds: forwards from the grip, up from it.
FORE = {"rifle": (0.255, 0.045), "pistol": (0.0, -0.012)}
# Bends of the finger joints in degrees, from the palm outwards.
CLOSED = {"thumb": (12, 28, 20), "index": (52, 62, 35), "middle": (66, 72, 40), "ring": (68, 74, 40), "pinky": (70, 74, 40)}
TRIGGER = {**CLOSED, "index": (28, 48, 25)}
AROUND = {"thumb": (0, 10, 10), "index": (38, 42, 25), "middle": (40, 44, 28), "ring": (42, 44, 28), "pinky": (44, 44, 28)}


class HoldError(ValueError):
    pass


def hold(document: dict, binary: bytes, weapon: str) -> tuple[bytes, tuple[float, ...]]:
    """Put "rifle" or "pistol" into the hands in all movements that show somebody armed.

    Changes the document. Returns the new binary part and where the weapon is, seen from the right hand.
    """
    body = _Body(document, binary)
    out = _Writer(document, binary)
    grip = body.grip()
    clips = {item.get("name"): item for item in document.get("animations") or []}
    if "idle" not in clips:
        raise HoldError("nobody can aim who cannot stand")
    standing = body.play(clips["idle"])                   # before its arms are written anew
    if weapon == "rifle":
        for name in CARRY:
            if name in clips:
                times, turns, moves = body.play(clips[name])
                out.arms(clips[name], times, body.with_weapon(
                    turns, moves, _over_the_knee if name in CROUCHED else _across_the_chest, weapon, grip), body.arm_nodes)
    else:
        for name in CARRY:                                # it hangs in the closed right hand
            if name in clips:
                times, turns, _ = body.play(clips[name])
                fist = body.fingers("r", TRIGGER)
                out.arms(clips[name], times[:1], {node: turn[None] for node, turn in fist.items()}, set(fist))
    # Aiming: he stands as always, turned a little aside, and the weapon looks straight ahead.
    times, turns, moves = standing
    count = min(len(times), int(0.9 * RATE) + 1)
    still = np.zeros(count, dtype=int)
    turns, moves, times = turns[still], moves[still], np.arange(count) / RATE
    stance = body.stance(turns, moves, weapon)
    arms = body.with_weapon(stance, moves, _at_the_shoulder if weapon == "rifle" else _in_front_of_the_eyes, weapon, grip)
    everything = {node: stance[:, node] for node in range(len(body.nodes)) if node in body.moving}
    everything.update(arms)
    old = clips.get("attack")
    new = {"name": "attack", "channels": [], "samplers": []}
    if old is None:
        document["animations"].append(new)
    else:
        document["animations"][document["animations"].index(old)] = new
    out.arms(new, times, everything, set())
    out.places(new, times, body.hips, moves[:, body.hips])
    return out.done(), grip


# -- where the weapon is -------------------------------------------------------------------------------
# Each gives (place of the grip, way of the barrel, way up, pole of the right elbow, pole of the left).

def hang(document: dict, binary: bytes) -> bytes:
    """Empty arms hang beside the body, not away from it.

    DEX's movements were made for figures with broad shoulders and thick arms. On a person of real
    measures the hands stand off like a wrestler's. In all upright movements both arms come nearer until
    the hands are beside the hips or the skirt; an arm that is raised or bent stays as it is.
    """
    body = _Body(document, binary)
    clips = {item.get("name"): item for item in document.get("animations") or []}
    if "idle" not in clips:
        return binary
    _, turns, moves = body.play(clips["idle"])
    nearer = body.stands_off(turns[:1], moves[:1])
    if max(nearer.values()) < 1.0:
        return binary
    out = _Writer(document, binary)
    for name in UPRIGHT:
        if name not in clips:
            continue
        times, turns, moves = body.play(clips[name])
        world, places = body.world(turns, moves)
        found = {}
        for side, sign in (("l", 1), ("r", -1)):
            upper, lower, end = body.arm[side]
            down = np.minimum(-_unit(places[:, lower] - places[:, upper])[:, 1], -_unit(places[:, end] - places[:, lower])[:, 1])
            part = np.clip((down - 0.5) / 0.35, 0, 1)
            part = part * part * (3 - 2 * part)
            step = np.stack([_about((0, 0, 1), -sign * nearer[side] * value) for value in part])
            found[upper] = np.swapaxes(world[:, body.parent[upper]], 1, 2) @ step @ world[:, upper]
        out.arms(clips[name], times, found, set(found))
    return out.done()


def _across_the_chest(body, turns, places):
    chest = turns[:, body.chest] @ body.rest_turn[body.chest].T
    middle = (places[:, body.arm["r"][0]] + places[:, body.arm["l"][0]]) / 2
    unit = body.unit

    def of_chest(way):
        return np.einsum("fij,j->fi", chest, np.array(way, dtype=float))

    grip = middle + of_chest((0.02 * unit, -0.25 * unit, 0.27 * unit))
    return grip, of_chest((0.80, -0.42, 0.42)), of_chest((0.35, 0.9, 0.0)), of_chest((-0.75, -0.6, -0.25)), of_chest((0.7, -0.7, 0.1))


def _over_the_knee(body, turns, places):
    count, unit = len(turns), body.unit
    middle = (places[:, body.arm["r"][0]] + places[:, body.arm["l"][0]]) / 2
    grip = middle + np.array([-0.07, -0.17, 0.24]) * unit
    return grip, _all(count, (0.30, 0.02, 0.95)), _all(count, (0.15, 1, 0)), _all(count, (-0.8, -0.6, -0.1)), _all(count, (0.5, -0.85, 0))


def _at_the_shoulder(body, turns, places):
    count, unit = len(turns), body.unit
    kick = _kick(count)
    butt = places[:, body.arm["r"][0]] + np.array([0.055, 0.045, 0.075]) * unit
    ahead = np.stack([np.zeros(count), 0.05 * kick, np.ones(count)], axis=-1)
    grip = butt + np.array([0.0, -0.045, 0.305]) * unit - np.stack([np.zeros(count), np.zeros(count), 0.028 * kick], axis=-1)
    return grip, ahead, _all(count, (0, 1, 0)), _all(count, (-0.75, -0.65, -0.1)), _all(count, (0.35, -1, 0))


def _in_front_of_the_eyes(body, turns, places):
    count, unit = len(turns), body.unit
    kick = _kick(count)
    middle = (places[:, body.arm["r"][0]] + places[:, body.arm["l"][0]]) / 2
    grip = middle + np.array([-0.02, 0.03, 0.47]) * unit + np.stack([np.zeros(count), 0.015 * kick, -0.02 * kick], axis=-1)
    ahead = np.stack([np.zeros(count), 0.16 * kick, np.ones(count)], axis=-1)
    return grip, ahead, _all(count, (0, 1, 0)), _all(count, (-0.7, -0.7, 0)), _all(count, (0.7, -0.7, 0))


def _kick(count):
    """The shot pushes the weapon back at once; it returns within a quarter of a second."""
    since = np.arange(count) / RATE - 0.05
    return np.where(since < 0, 0.0, np.exp(-np.maximum(since, 0) / 0.07))


def _all(count, way):
    return np.tile(np.array(way, dtype=float), (count, 1))


# -- the body --------------------------------------------------------------------------------------------

class _Body:
    def __init__(self, document, binary):
        self.document, self.binary = document, binary
        self.nodes = document["nodes"]
        self.parent = {child: index for index, node in enumerate(self.nodes) for child in node.get("children") or []}
        named = {str(node.get("name") or "").lower(): index for index, node in enumerate(self.nodes)}
        self.named = named
        try:
            self.hips, self.chest, self.head = named["pelvis"], named["spine_03"], named["head"]
            self.spine = [named[f"spine_0{number}"] for number in (1, 2, 3)]
            self.arm = {side: [named[f"{part}_{side}"] for part in ("upperarm", "lowerarm", "hand")] for side in "lr"}
            self.finger = {side: {name: [named[f"{name}_0{number}_{side}"] for number in (1, 2, 3)] for name in CLOSED}
                           for side in "lr"}
        except KeyError as lacks:
            raise HoldError(f"no hands to hold a weapon: the skeleton has no {lacks}") from lacks
        self.order = []
        waiting = [index for index in range(len(self.nodes)) if index not in self.parent]
        while waiting:
            index = waiting.pop()
            self.order.append(index)
            waiting += self.nodes[index].get("children") or []
        self.own_turn = np.stack([_matrix(node.get("rotation") or (0, 0, 0, 1)) for node in self.nodes])
        self.own_move = np.array([node.get("translation") or (0, 0, 0) for node in self.nodes], dtype=float)
        turns, places = self.world(self.own_turn[None], self.own_move[None])
        self.rest_turn, self.rest = turns[0], places[0]
        self.unit = sum(np.linalg.norm(self.rest[a] - self.rest[b]) for a, b in
                        zip(self.arm["r"], self.arm["r"][1:])) / ARMS
        self.arm_nodes = {node for side in "lr" for node in
                          [*self.arm[side], *(joint for chain in self.finger[side].values() for joint in chain)]}
        self.moving = {joint for skin in document.get("skins") or [] for joint in skin["joints"]}
        self.palm = {side: self._palm(side) for side in "lr"}

    def _palm(self, side):
        """The hand at rest: (fingers, towards the index finger, out of the palm) as columns."""
        wrist = self.rest[self.arm[side][2]]
        ahead = _unit(self.rest[self.finger[side]["middle"][0]] - wrist)
        across = self.rest[self.finger[side]["index"][0]] - self.rest[self.finger[side]["pinky"][0]]
        across = _unit(across - ahead * (across @ ahead))
        out = np.cross(ahead, across) * (1 if side == "l" else -1)
        return np.stack([ahead, across, out], axis=-1)

    def world(self, turns, moves):
        """Turns and places of all nodes in the model, from those within their parents."""
        all_turns, places = np.empty_like(turns), np.empty_like(moves)
        for index in self.order:
            above = self.parent.get(index)
            if above is None:
                all_turns[:, index], places[:, index] = turns[:, index], moves[:, index]
            else:
                all_turns[:, index] = all_turns[:, above] @ turns[:, index]
                places[:, index] = places[:, above] + np.einsum("fij,fj->fi", all_turns[:, above], moves[:, index])
        return all_turns, places

    def play(self, animation):
        """A movement as (moments, turns, moves), every node within its parent, 30 pictures a second."""
        read = {}
        for channel in animation["channels"]:
            sampler, target = animation["samplers"][channel["sampler"]], channel["target"]
            if target.get("path") in ("rotation", "translation"):
                read[target["node"], target["path"]] = [
                    np.array(glb.rows(self.document, self.binary, sampler[end]), dtype=float) for end in ("input", "output")]
        seconds = max(times[-1, 0] for times, _ in read.values())
        moments = np.arange(max(2, round(seconds * RATE) + 1)) / RATE
        turns = np.tile(self.own_turn, (len(moments), 1, 1, 1))
        moves = np.tile(self.own_move, (len(moments), 1, 1))
        for (node, path), (times, values) in read.items():
            if path == "rotation":
                for step in range(1, len(values)):       # the short way round
                    if values[step] @ values[step - 1] < 0:
                        values[step] = -values[step]
            now = np.stack([np.interp(moments, times[:, 0], values[:, part]) for part in range(values.shape[1])], axis=-1)
            if path == "rotation":
                turns[:, node] = _matrix(now / np.linalg.norm(now, axis=-1, keepdims=True))
            else:
                moves[:, node] = now
        return moments, turns, moves

    def stands_off(self, turns, moves):
        """How many degrees each arm can come nearer before a hand or an elbow touches the body."""
        world, places = self.world(turns, moves)
        world, places = world[0], places[0]
        points = self._trunk(world, places)
        found = {}
        for side, sign in (("l", 1), ("r", -1)):
            upper, lower, end = self.arm[side]
            shoulder, angles = places[upper], [25.0]
            for joint, room in ((lower, 0.035), (end, 0.045), (self.finger[side]["middle"][2], 0.03)):
                here = places[joint]
                near = points[np.abs(points[:, 1] - here[1]) < 0.06 * self.unit]
                wide = np.quantile(near[:, 0] * sign, 0.97) if len(near) else 0.15 * self.unit
                aside, below = (here[0] - shoulder[0]) * sign, shoulder[1] - here[1]
                far = np.hypot(aside, below)
                wanted = np.clip((wide + room * self.unit - shoulder[0] * sign) / far, -1, 1)
                angles.append(np.degrees(np.arctan2(aside, below) - np.arcsin(wanted)))
            found[side] = float(max(0.0, min(angles)))
        return found

    def _numbers(self, index):
        """A list of the file, whatever its numbers are made of: joints are whole ones."""
        accessor = self.document["accessors"][index]
        view = self.document["bufferViews"][accessor["bufferView"]]
        kind = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[accessor["componentType"]])
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
        return np.ndarray((accessor["count"], width), kind, self.binary,
                          view.get("byteOffset", 0) + accessor.get("byteOffset", 0),
                          (view.get("byteStride") or kind.itemsize * width, kind.itemsize)).astype(float)

    def _trunk(self, world, places):
        """All points of the skin and the clothes that do not move with an arm, where they are now."""
        made = [np.empty((0, 3))]
        for node in self.nodes:
            if "mesh" not in node or "skin" not in node:
                continue
            skin = self.document["skins"][node["skin"]]
            joints = np.array(skin["joints"])
            back = np.array(glb.rows(self.document, self.binary, skin["inverseBindMatrices"])).reshape(-1, 4, 4)
            back = np.swapaxes(back, 1, 2)
            for part in self.document["meshes"][node["mesh"]]["primitives"]:
                needed = [part["attributes"].get(name) for name in ("POSITION", "JOINTS_0", "WEIGHTS_0")]
                if None in needed:
                    continue
                at, bones, weights = (self._numbers(number) for number in needed)
                bone = bones[np.arange(len(bones)), weights.argmax(axis=1)].astype(int)     # the strongest one will do
                trunk = ~np.isin(joints[bone], list(self.arm_nodes))
                at, bone = at[trunk], bone[trunk]
                at = np.einsum("pij,pj->pi", back[bone][:, :3, :3], at) + back[bone][:, :3, 3]
                node_of = joints[bone]
                made.append(np.einsum("pij,pj->pi", world[node_of], at) + places[node_of])
        return np.concatenate(made)

    def grip(self):
        """The weapon as the right hand sees it: how a fist closes around a grip."""
        frame = np.stack([_unit((0.12, -0.30, 0.94)), (0, 0, 0), (0, 0, 0)], axis=-1)
        up = np.array((0.0, 0.94, 0.30))
        frame[:, 1] = _unit(up - frame[:, 0] * (up @ frame[:, 0]))
        frame[:, 2] = -np.cross(frame[:, 0], frame[:, 1])
        hand = frame @ self.palm["r"].T @ self.rest_turn[self.arm["r"][2]]   # the hand while the weapon looks ahead
        wrist = -(frame @ np.array([0.078, 0.012, 0.030])) * self.unit
        turn = hand.T
        move = -turn @ wrist
        return (*turn[:, 0], 0.0, *turn[:, 1], 0.0, *turn[:, 2], 0.0, *move, 1.0)

    def stance(self, turns, moves, weapon):
        """The body of a marksman: left shoulder in front, a little bent forwards, the head on the sights."""
        aside, bent = (-30.0, 7.0) if weapon == "rifle" else (-6.0, 4.0)
        made = turns.copy()
        step = _about((0, 1, 0), aside / 3) @ _about((1, 0, 0), bent / 3)
        for bone in self.spine:
            world, _ = self.world(made, moves)
            above = world[:, self.parent[bone]]
            made[:, bone] = np.swapaxes(above, 1, 2) @ step @ world[:, bone]
        world, _ = self.world(made, moves)
        look = (_about((0, 0, 1), 9) @ _about((1, 0, 0), 9) if weapon == "rifle" else _about((1, 0, 0), 4)) @ self.rest_turn[self.head]
        made[:, self.head] = np.swapaxes(world[:, self.parent[self.head]], 1, 2) @ look
        return made

    def fingers(self, side, bends):
        """Turns of the finger bones within their parents, for a closed hand."""
        ahead, across, out = self.palm[side].T
        found = {}
        for name, chain in self.finger[side].items():
            bent, above = np.eye(3), self.rest_turn[self.parent[chain[0]]]
            for bone, angle in zip(chain, bends[name]):
                axis = np.cross(ahead, out)
                if name == "thumb":                      # it closes towards the fingers
                    way = _unit(self.rest[chain[2]] - self.rest[chain[0]])
                    axis = np.cross(way, _unit(out * 0.8 + ahead * 0.2 - across * 0.6))
                bent = _about(_unit(bent @ axis if name != "thumb" else axis), angle) @ bent
                turn = bent @ self.rest_turn[bone]
                found[bone] = above.T @ turn
                above = turn
        return found

    def with_weapon(self, turns, moves, place, weapon, grip):
        """New turns for shoulder, elbow, wrist and fingers of both arms: {node: turns within the parent}."""
        world, places = self.world(turns, moves)
        at, barrel, up, right, left = place(self, world, places)
        ahead = _unit(barrel)
        side = _unit(np.cross(up, ahead))
        gun = np.stack([side, np.cross(ahead, side), ahead], axis=-1)      # how the weapon is turned
        forwards, upwards = FORE[weapon]
        if weapon == "rifle":                             # from below: the palm carries, the fingers go round
            frame = np.stack([_unit((-0.62, 0.42, 0.66)), (0, 0, 0), (0, 0, 0)], axis=-1)
            index, back = np.array((0.45, 0.0, 0.89)), (0.075, 0.0, 0.032)
        else:                                             # over the right fist
            frame = np.stack([_unit((-0.45, -0.30, 0.84)), (0, 0, 0), (0, 0, 0)], axis=-1)
            index, back = np.array((0.0, 0.94, 0.34)), (0.080, 0.018, 0.040)
        frame[:, 1] = _unit(index - frame[:, 0] * (index @ frame[:, 0]))
        frame[:, 2] = np.cross(frame[:, 0], frame[:, 1])
        point = np.array([0.0, upwards, forwards]) * (self.unit if weapon == "pistol" else 1.0)
        other_hand = gun @ (frame @ self.palm["l"].T @ self.rest_turn[self.arm["l"][2]])
        other_wrist = at + np.einsum("fij,j->fi", gun, point - frame @ np.array(back) * self.unit)
        # Where the left arm is too short, the weapon comes to it: no hand holds the air beside it.
        reach = places[:, self.arm["l"][0]] - other_wrist
        far = np.linalg.norm(reach, axis=-1, keepdims=True)
        nearer = reach / far * np.maximum(far - 0.95 * ARMS * self.unit, 0)
        at, other_wrist = at + nearer, other_wrist + nearer
        inside = np.array(grip).reshape(4, 4).T
        hand = gun @ inside[:3, :3].T
        wrist = at - np.einsum("fij,j->fi", hand, inside[:3, 3])
        found = self._arm("r", world, places, wrist, hand, right)
        found.update(self._arm("l", world, places, other_wrist, other_hand, left))
        for one, bends in (("r", TRIGGER), ("l", AROUND if weapon == "rifle" else CLOSED)):
            for node, turn in self.fingers(one, bends).items():
                found[node] = np.tile(turn, (len(turns), 1, 1))
        return found

    def _arm(self, side, world, places, wrist, hand, pole):
        upper, lower, end = self.arm[side]
        shoulder = places[:, upper]
        long, short = (np.linalg.norm(self.rest[b] - self.rest[a]) for a, b in ((upper, lower), (lower, end)))
        reach = wrist - shoulder
        far = np.linalg.norm(reach, axis=-1, keepdims=True)
        way = reach / far
        far = np.clip(far, abs(long - short) + 0.02, 0.985 * (long + short))
        out = _unit(pole - way * np.sum(pole * way, axis=-1, keepdims=True))
        along = (long ** 2 - short ** 2 + far ** 2) / (2 * far)
        elbow = shoulder + way * along + out * np.sqrt(np.maximum(long ** 2 - along ** 2, 0))
        tip = shoulder + way * far
        first, second = _unit(elbow - shoulder), _unit(tip - elbow)
        rest_first = _unit(self.rest[lower] - self.rest[upper])
        rest_second = _unit(self.rest[end] - self.rest[lower])
        hinge, rest_hinge = _unit(np.cross(first, second)), _unit(np.cross(rest_first, rest_second))
        turns = {}
        for bone, now, then in ((upper, first, rest_first), (lower, second, rest_second)):
            new = np.stack([now, hinge, np.cross(now, hinge)], axis=-1)
            old = np.stack([then, rest_hinge, np.cross(then, rest_hinge)], axis=-1)
            turns[bone] = new @ old.T @ self.rest_turn[bone]
        # A turned wrist turns the lower arm with it, else the sleeve is wrung out at the cuff.
        loose = turns[lower] @ self.rest_turn[lower].T @ self.rest_turn[end]
        rest = hand @ np.swapaxes(loose, 1, 2)
        sine = np.stack([rest[:, 2, 1] - rest[:, 1, 2], rest[:, 0, 2] - rest[:, 2, 0], rest[:, 1, 0] - rest[:, 0, 1]], axis=-1)
        angle = 2 * np.arctan2(np.sum(sine * second, axis=-1) / 2, 1 + np.trace(rest, axis1=1, axis2=2))
        turns[lower] = np.stack([_about(axis, np.degrees(value) * 0.55) for axis, value in zip(second, angle)]) @ turns[lower]
        above = world[:, self.parent[upper]]
        return {upper: np.swapaxes(above, 1, 2) @ turns[upper], lower: np.swapaxes(turns[upper], 1, 2) @ turns[lower],
                end: np.swapaxes(turns[lower], 1, 2) @ hand}


class _Writer:
    def __init__(self, document, binary):
        self.document, self.data = document, bytearray(binary)

    def _add(self, values, kind):
        self.data.extend(b"\0" * (-len(self.data) % 4))
        values = np.asarray(values, dtype="<f4")
        views, accessors = self.document["bufferViews"], self.document["accessors"]
        views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": values.nbytes})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(values), "type": kind,
                          **({"min": [float(values.min())], "max": [float(values.max())]} if kind == "SCALAR" else {})})
        self.data.extend(values.tobytes())
        return len(accessors) - 1

    def arms(self, animation, times, turns, instead_of):
        """These nodes turn like this in this movement; what turned them before is forgotten."""
        animation["channels"] = [channel for channel in animation["channels"] if not (
            channel["target"].get("node") in instead_of and channel["target"].get("path") == "rotation")]
        clock = self._add(times, "SCALAR")
        for node, turn in turns.items():
            self._channel(animation, node, "rotation", clock, self._add(_quaternions(turn), "VEC4"))

    def places(self, animation, times, node, moves):
        self._channel(animation, node, "translation", self._add(times, "SCALAR"), self._add(moves, "VEC3"))

    @staticmethod
    def _channel(animation, node, path, clock, values):
        animation["samplers"].append({"input": clock, "output": values, "interpolation": "LINEAR"})
        animation["channels"].append({"sampler": len(animation["samplers"]) - 1, "target": {"node": node, "path": path}})

    def done(self):
        self.document["buffers"][0]["byteLength"] = len(self.data)
        return bytes(self.data)


# -- turns -------------------------------------------------------------------------------------------------

def _unit(way):
    way = np.asarray(way, dtype=float)
    return way / np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)


def _matrix(turn):
    x, y, z, w = np.moveaxis(np.asarray(turn, dtype=float), -1, 0)
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], axis=-1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], axis=-1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], axis=-1)], axis=-2)


def _about(axis, degrees):
    half = np.radians(degrees) / 2
    return _matrix((*(np.asarray(_unit(axis)) * np.sin(half)), np.cos(half)))


def _quaternions(turns):
    """Matrices as (x, y, z, w), each next one on the near side of the last."""
    made = []
    for m in turns:
        four = np.array([m[0, 0] - m[1, 1] - m[2, 2], m[1, 1] - m[0, 0] - m[2, 2], m[2, 2] - m[0, 0] - m[1, 1],
                         m[0, 0] + m[1, 1] + m[2, 2]])
        most = int(np.argmax(four))
        size = np.sqrt(max(four[most] + 1, 1e-12)) / 2
        part = 0.25 / size
        if most == 3:
            turn = np.array([(m[2, 1] - m[1, 2]) * part, (m[0, 2] - m[2, 0]) * part, (m[1, 0] - m[0, 1]) * part, size])
        else:
            i, j, k = most, (most + 1) % 3, (most + 2) % 3
            turn = np.empty(4)
            turn[i], turn[3] = size, (m[k, j] - m[j, k]) * part
            turn[j], turn[k] = (m[j, i] + m[i, j]) * part, (m[k, i] + m[i, k]) * part
        if made and turn @ made[-1] < 0:
            turn = -turn
        made.append(turn / np.linalg.norm(turn))
    return np.array(made)
