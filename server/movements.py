"""How people move: which owned files hold which movement, and how fast a movement walks.

People share one skeleton, so a handful of clips serves them all. Two sources fit it: the
Synty animation packs and the Universal Animation Library of Quaternius (CC0), which has the
talking and the working that Synty does not sell. Many movements lie in one file of that
library; `take` cuts one of them out, together with the T-pose the converter measures from.

The host picks movements by these names (moves.rs). It needs none of them: what is missing is
replaced by the nearest one there is. Animals bring their own movements (animal_models.py).
"""

from __future__ import annotations

import math
import statistics
import struct
from pathlib import Path
from typing import NamedTuple

import glb


class Movement(NamedTuple):
    name: str
    pack: str
    member: str
    take: str | None = None  # which movement of a file that holds many
    legs: str | None = None  # only its upper half, on the legs of this one: see at_a_bench


_SYNTY = "Synty/ANIMATION - "
_POLYGON = "SourceFiles/Animations/Polygon/"
_WALKING = _SYNTY + "Base Locomotion/ANIMATION_Base_Locomotion_SourceFiles_v3.zip"
_SWORDS = _SYNTY + "Sword Combat/ANIMATION_Sword_Combat_SourceFiles_v5.zip"
_IDLES = _SYNTY + "Idles/ANIMATION_Idles_SourceFiles_v3.zip"
_EMOTES = _SYNTY + "Emotes and Taunts/ANIMATION_Emotes_And_Taunts_SourceFiles_v1.zip"
_LIBRARY = "FreeAssets/Quaternius/Universal Animation Library"
_LIBRARY_1 = (_LIBRARY + "/Universal Animation Library[Standard].zip",
              "Universal Animation Library[Standard]/Unreal-Godot/UAL1_Standard.glb")

# Every one of them was looked at on a soldier: feet on the ground, no twisted limbs.
PEOPLE = (
    Movement("idle", _WALKING, _POLYGON + "Masculine/Idle/A_Idle_Standing_Masc.fbx"),
    Movement("walk", _WALKING, _POLYGON + "Masculine/Locomotion/Walk/A_Walk_F_Masc.fbx"),
    Movement("run", _WALKING, _POLYGON + "Masculine/Locomotion/Run/A_Run_F_Masc.fbx"),
    Movement("sprint", _WALKING, _POLYGON + "Masculine/Locomotion/Sprint/A_Sprint_F_Masc.fbx"),
    Movement("attack", _SWORDS, _POLYGON + "Attack/LightCombo01/A_Attack_LightCombo01A_Sword.fbx"),
    Movement("fall-forward", _SWORDS, _POLYGON + "Death/A_Death_F_01_Sword.fbx"),
    Movement("fall-back", _SWORDS, _POLYGON + "Death/A_Death_R_01_Sword.fbx"),
    Movement("fall-back-2", *_LIBRARY_1, "Death01"),
    Movement("fall-side", _SWORDS, _POLYGON + "Death/A_Death_L_01_Sword.fbx"),
    Movement("hit", _SWORDS, _POLYGON + "Hit/HitReact/A_Hit_F_React_Sword.fbx"),
    Movement("hit-2", _SWORDS, _POLYGON + "Hit/HitReact/A_Hit_L_React_Sword.fbx"),
    Movement("duck", _WALKING, _POLYGON + "Masculine/Idle/A_Idle_Crouching_Masc.fbx"),
    Movement("sneak", _WALKING,
             _POLYGON + "Masculine/Locomotion/Crouch/A_Crouch_FwdStrafeF_Masc.fbx"),
    Movement("look", _IDLES, _POLYGON + "Masculine/Look/Actions/A_POLY_IDL_Look_L_Masc.fbx"),
    Movement("look-2", _IDLES, _POLYGON + "Masculine/Look/Actions/A_POLY_IDL_Look_R_Masc.fbx"),
    Movement("shift", _IDLES,
             _POLYGON + "Masculine/WeightShift/Actions/A_POLY_IDL_WeightShift_L_Masc.fbx"),
    Movement("talk", *_LIBRARY_1, "Idle_Talking_Loop"),
    Movement("sit", *_LIBRARY_1, "Sitting_Idle_Loop"),
    Movement("wave", _EMOTES, _POLYGON + "Masculine/Greet/A_POLY_EMOT_Greet_Wave_Masc.fbx"),
    # Hands at the height of a table or a bench, the body upright. Nobody sells that: it is the
    # upper half of somebody who mends something on the ground, stood up. A child at a grown-up's
    # table has both hands before the chest instead; the host sees how high the table is.
    Movement("work", *_LIBRARY_1, "Fixing_Kneeling", "Idle_Loop"),
    Movement("work-high", _IDLES,
             _POLYGON + "Masculine/UsePhone/Actions/A_POLY_IDL_UsePhone_TwoHands_Typing_Masc.fbx"),
    Movement("dig", *_LIBRARY_1, "Fixing_Kneeling"),
    Movement("cheer", _EMOTES,
             _POLYGON + "Masculine/Happy/A_POLY_EMOT_Happy_ArmsRaised_Masc.fbx"),
)
TPOSE = "A_TPose"


def take(source: Path, name: str, output: Path) -> None:
    """Cut one movement and the T-pose out of a library file: no meshes, only the skeleton."""
    document, binary = glb.read(source)
    wanted = [item for item in document.get("animations") or []
              if item.get("name") in (name, TPOSE)]
    if name not in {item["name"] for item in wanted}:
        raise glb.GlbError(f"{source.name} holds no movement {name}")
    skins = document.get("skins") or []
    data = bytearray()
    accessors: list[dict] = []
    views: list[dict] = []
    moved: dict[int, int] = {}

    def keep(index: int) -> int:
        if index not in moved:
            accessor = dict(document["accessors"][index])
            view = document["bufferViews"][accessor["bufferView"]]
            start = view.get("byteOffset", 0)
            views.append({"buffer": 0, "byteOffset": len(data), "byteLength": view["byteLength"]})
            data.extend(binary[start:start + view["byteLength"]])
            data.extend(b"\0" * (-len(data) % 4))
            accessors.append({**accessor, "bufferView": len(views) - 1})
            moved[index] = len(accessors) - 1
        return moved[index]

    animations = [{**item, "samplers": [
        {**sampler, "input": keep(sampler["input"]), "output": keep(sampler["output"])}
        for sampler in item["samplers"]]} for item in wanted]
    glb.write(output, {
        "asset": {"version": "2.0"}, "scene": document.get("scene", 0),
        "scenes": document["scenes"],
        "nodes": [{key: value for key, value in node.items() if key not in ("mesh", "skin")}
                  for node in document["nodes"]],
        "skins": [{key: keep(value) if key == "inverseBindMatrices" else value
                   for key, value in skin.items()} for skin in skins],
        "accessors": accessors, "bufferViews": views, "animations": animations,
        "buffers": [{"byteLength": len(data)}],
    }, bytes(data))


# The part of the kneeling repair in which he stays down and only his hands work.
BENCH_PART = (0.25, 0.66)
BENCH_LEAN = 0.45    # how much of his bow is left once he stands
BENCH_ARMS = 10.0    # degrees his arms hang lower than they would then


def at_a_bench(source: Path, name: str, legs: str, output: Path) -> None:
    """Cut out one movement and the T-pose, but stood up: only the upper half of `name`, on the legs of `legs`.

    It goes forth and back, so that it can go on for ever without a jerk.
    """
    document, binary = glb.read(source)
    nodes, animations = document["nodes"], {item.get("name"): item for item in document.get("animations") or []}
    if name not in animations or legs not in animations:
        raise glb.GlbError(f"{source.name} holds no movement {name if name not in animations else legs}")
    named = {str(node.get("name") or "").lower(): index for index, node in enumerate(nodes)}
    try:
        hips, spine = named["pelvis"], [named[f"spine_0{number}"] for number in (1, 2, 3)]
        shoulders = {named[f"upperarm_{side}"]: named[f"clavicle_{side}"] for side in "lr"}
    except KeyError as exc:
        raise glb.GlbError(f"{source.name} has no {exc} in its skeleton") from exc
    order = [spine[0]]                                   # from the spine outwards: an arm needs to know how the chest stands
    for index in order:
        order += nodes[index].get("children") or []

    def tracks(item: dict) -> dict[tuple[int, str], list]:
        return {(channel["target"]["node"], channel["target"]["path"]):
                glb.rows(document, binary, item["samplers"][channel["sampler"]]["output"]) for channel in item["channels"]}

    def rest(node: int, path: str) -> tuple[float, ...]:
        return tuple(nodes[node].get(path) or {"translation": (0.0,) * 3, "rotation": (0.0, 0.0, 0.0, 1.0)}.get(path, (1.0,) * 3))

    above, below = tracks(animations[name]), tracks(animations[legs])
    count, own = (max(len(rows) for rows in half.values()) for half in (above, below))
    times = [document["accessors"][item["samplers"][0]["input"]] for item in (animations[name], animations[legs])]
    seconds, turn = (float((accessor.get("max") or [1.0])[0]) for accessor in times)
    there = list(range(round((count - 1) * BENCH_PART[0]), round((count - 1) * BENCH_PART[1]) + 1))
    frames = there + there[-2::-1]
    beat = seconds / max(1, count - 1)
    rounds = max(1, round((len(frames) - 1) * beat / max(turn, 0.1)))
    walks = [round(((step * rounds / (len(frames) - 1)) % 1.0) * (own - 1)) for step in range(len(frames))]

    def at(half: dict, node: int, path: str, step: int) -> tuple[float, ...]:
        rows = half.get((node, path))
        return tuple(rows[min(step, len(rows) - 1)]) if rows else rest(node, path)

    made: dict[tuple[int, str], list[tuple[float, ...]]] = {}
    lower = [index for index in range(len(nodes)) if index not in set(order)]
    for node, path in sorted({key for key in (*above, *below)}, key=lambda key: order.index(key[0]) if key[0] in order else -1):
        rows = []
        for step, (frame, leg) in enumerate(zip(frames, walks)):
            if node in lower:
                rows.append(at(below, node, path, leg))
                continue
            value = at(above, node, path, frame)
            if path == "rotation" and node == spine[0]:
                standing = at(below, hips, path, leg)
                upright = _turned(standing, at(below, node, path, leg))
                value = _turned(_back(standing), _between(upright, _turned(at(above, hips, path, frame), value), BENCH_LEAN))
            elif path == "rotation" and node in spine:
                value = _between(at(below, node, path, leg), value, BENCH_LEAN)
            elif path == "rotation" and node in shoulders:
                chest = at(below, hips, path, leg)
                for joint in (*spine, shoulders[node]):
                    chest = _turned(chest, made[joint, path][step] if (joint, path) in made else rest(joint, path))
                half = math.radians(BENCH_ARMS) / 2
                value = _turned(_back(chest), _turned((math.sin(half), 0.0, 0.0, math.cos(half)), _turned(chest, value)))
            rows.append(value)
        made[node, path] = rows

    data = bytearray(binary)

    def store(rows: list, kind: str, **more) -> int:
        data.extend(b"\0" * (-len(data) % 4))
        packed = b"".join(struct.pack(f"<{len(row)}f", *row) for row in rows)
        document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(packed)})
        document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126,
                                      "count": len(rows), "type": kind, **more})
        data.extend(packed)
        return len(document["accessors"]) - 1

    clock = store([(step * beat,) for step in range(len(frames))], "SCALAR", min=[0.0], max=[(len(frames) - 1) * beat])
    channels = [{"sampler": number, "target": {"node": node, "path": path}} for number, (node, path) in enumerate(made)]
    samplers = [{"input": clock, "output": store(rows, "VEC4" if path == "rotation" else "VEC3"), "interpolation": "LINEAR"}
                for (_, path), rows in made.items()]
    document["animations"] = [{"name": name, "channels": channels, "samplers": samplers},
                              *(item for item in document["animations"] if item.get("name") == TPOSE)]
    document["buffers"] = [{"byteLength": len(data)}]
    glb.write(output, document, bytes(data))
    take(output, name, output)


def _back(turn) -> tuple[float, ...]:
    return (*(-value for value in turn[:3]), turn[3])


def _between(a, b, part: float) -> tuple[float, ...]:
    """From one rotation a part of the way to another."""
    sign = 1.0 if sum(x * y for x, y in zip(a, b)) >= 0.0 else -1.0
    mixed = [x + (sign * y - x) * part for x, y in zip(a, b)]
    size = math.sqrt(sum(value * value for value in mixed)) or 1.0
    return tuple(value / size for value in mixed)


def _turned(a, b) -> tuple[float, ...]:
    """The rotation b followed by a (x, y, z, w)."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _mean(turns) -> tuple[float, ...]:
    first = turns[0]
    total = [0.0] * 4
    for turn in turns:
        sign = 1.0 if sum(a * b for a, b in zip(first, turn)) >= 0.0 else -1.0
        total = [a + sign * b for a, b in zip(total, turn)]
    size = math.sqrt(sum(value * value for value in total)) or 1.0
    return tuple(value / size for value in total)


def add_upper_halves(document: dict, binary: bytes, clips: dict[str, str]) -> bytes | None:
    """For {"attack": "attack-walking"}: the same movement for everything above the hips only.

    Played on top of a walk, the legs go on walking. The hips of a marksman are turned aside and
    his spine turns back; on walking hips the spine has to do without that, so its rotation is
    written anew from how the hips stand while walking. Returns the longer binary part.
    """
    nodes = document.get("nodes") or []
    named = {str(node.get("name") or "").lower(): index for index, node in enumerate(nodes)}
    spine = named.get("spine_01")
    hips = next((index for index, node in enumerate(nodes)
                 if spine is not None and spine in (node.get("children") or [])), None)
    animations = {item.get("name"): item for item in document.get("animations") or []}
    if hips is None or "walk" not in animations:
        return None
    upper, waiting = set(), [spine]
    while waiting:
        index = waiting.pop()
        upper.add(index)
        waiting += nodes[index].get("children") or []

    def turns(animation: dict, node: int) -> list[tuple[float, ...]]:
        for channel in animation["channels"]:
            if channel["target"].get("node") == node and channel["target"].get("path") == "rotation":
                return glb.rows(document, binary, animation["samplers"][channel["sampler"]]["output"])
        return [tuple(nodes[node].get("rotation") or (0.0, 0.0, 0.0, 1.0))]

    walking = _mean(turns(animations["walk"], hips))
    back = tuple(-value for value in walking[:3]) + (walking[3],)
    data = bytearray(binary)
    for name, new in clips.items():
        animation = animations.get(name)
        if animation is None or new in animations:
            continue
        at_hips = turns(animation, hips)
        channels, samplers = [], []
        for channel in animation["channels"]:
            node, path = channel["target"].get("node"), channel["target"].get("path")
            if node not in upper:
                continue
            sampler = dict(animation["samplers"][channel["sampler"]])
            if node == spine and path == "rotation":
                own = glb.rows(document, binary, sampler["output"])
                share = (len(at_hips) - 1) / max(1, len(own) - 1)
                fixed = [_turned(back, _turned(at_hips[round(step * share)], turn))
                         for step, turn in enumerate(own)]
                data.extend(b"\0" * (-len(data) % 4))
                document["bufferViews"].append(
                    {"buffer": 0, "byteOffset": len(data), "byteLength": 16 * len(fixed)})
                data.extend(b"".join(struct.pack("<4f", *turn) for turn in fixed))
                document["accessors"].append(
                    {"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126,
                     "count": len(fixed), "type": "VEC4"})
                sampler["output"] = len(document["accessors"]) - 1
            channels.append({"sampler": len(samplers), "target": dict(channel["target"])})
            samplers.append(sampler)
        if channels:
            document["animations"].append({"name": new, "channels": channels, "samplers": samplers})
    document["buffers"][0]["byteLength"] = len(data)
    return bytes(data)


def stride_speed(document: dict, binary: bytes, clip: str) -> float | None:
    """How fast (m/s) somebody moves whose feet stand still on the ground in this clip.

    The clip plays on the spot, so a foot that is down slides backwards; its speed is the answer.
    """
    times = [document["accessors"][sampler["input"]] for item in document.get("animations") or []
             if item.get("name") == clip for sampler in item["samplers"]]
    seconds = max((float((item.get("max") or [0.0])[0]) for item in times), default=0.0)
    count = max((item["count"] - 1 for item in times), default=0)
    joints = {str(document["nodes"][index].get("name") or index)
              for skin in document.get("skins") or [] for index in skin["joints"]}
    if seconds <= 0.0 or not joints or not 4 <= count <= 200:
        return None
    poses = [{name: place[12:15] for name, place in
              glb.pose(document, binary, clip, step / count).items() if name in joints}
             for step in range(count + 1)]
    height = max(place[1] for place in poses[0].values())
    lowest = {name: min(pose[name][1] for pose in poses) for name in poses[0]}
    # The ground is at zero; the last bones of some legs hang below it, unseen.
    sole = min((low for low in lowest.values() if low > -0.02 * height), default=0.0)
    feet = {name: low for name, low in lowest.items() if sole <= low < sole + 0.05 * height}
    for lift in (0.004, 0.015, 0.03):  # a galloping horse hardly touches the ground
        slides = [(before[name][2] - after[name][2]) * count / seconds
                  for name, low in feet.items() for before, after in zip(poses, poses[1:])
                  if max(before[name][1], after[name][1]) < low + lift * height]
        slides = [speed for speed in slides if speed > 0.0]
        if len(slides) > 3:
            return round(statistics.mean(slides), 2)
    return None
