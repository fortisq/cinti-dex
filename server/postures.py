"""How somebody stands in a movement: measured once, when the figure is brought in.

The name of a movement says nothing about the body in it. "work" was somebody kneeling on the
ground, and a game that let people sort their cards with it laid them over the table. So every
movement of a figure with a head is measured: how low its head comes, as a share of where the
head is while it stands, and where its hands are. The host shows an act only with a movement
that suits it (moves.rs), and the test knows how high the head should be (bodies.rs).
"""

from __future__ import annotations

import struct
from pathlib import Path

import glb

SAMPLES = 16
# From here on somebody stands: a nod, a bow over a bench and a run are still upright.
UPRIGHT = 0.8


def _chain(nodes: list[dict], bone: int) -> list[int]:
    """The nodes from the root down to this one."""
    above = {child: index for index, node in enumerate(nodes) for child in node.get("children") or []}
    chain = [bone]
    while chain[-1] in above and len(chain) < 200:
        chain.append(above[chain[-1]])
    return chain[::-1]


def _joints(document: dict) -> dict[str, int]:
    nodes = document.get("nodes") or []
    return {str(nodes[index].get("name") or "").lower(): index
            for skin in document.get("skins") or [] for index in skin.get("joints") or []}


def measure(document: dict, binary: bytes) -> dict:
    """{"head": metres of the standing head, "clips": {name: {"low": share, "hands": share}}}; {} without a head."""
    nodes, named = document.get("nodes") or [], _joints(document)
    if "head" not in named:
        return {}
    chains = {bone: _chain(nodes, named[bone]) for bone in ("head", "hand_l", "hand_r") if bone in named}
    wanted = {index for chain in chains.values() for index in chain}
    heights: dict[str, dict[str, list[float]]] = {}
    for item in document.get("animations") or []:
        tracks: dict[tuple[int, str], list] = {}
        for channel in item.get("channels") or []:
            node, path = channel["target"].get("node"), channel["target"].get("path")
            if node in wanted and path in ("translation", "rotation", "scale"):
                tracks[node, path] = glb.rows(document, binary, item["samplers"][channel["sampler"]]["output"])
        found = heights.setdefault(str(item.get("name")), {bone: [] for bone in chains})
        for step in range(SAMPLES):
            places = {}
            for index in wanted:
                node = nodes[index]
                now = {path: row[int((len(row) - 1) * step / (SAMPLES - 1))]
                       for path in ("translation", "rotation", "scale") if (row := tracks.get((index, path)))}
                rest = {path: node[path] for path in ("translation", "rotation", "scale") if node.get(path)}
                places[index] = node.get("matrix") or glb.matrix(**{**rest, **now})
            for bone, chain in chains.items():
                whole = glb.IDENTITY
                for index in chain:
                    whole = glb.multiply(whole, places[index])
                found[bone].append(whole[13])
    standing = heights.get("idle") or max(heights.values(), key=lambda one: min(one["head"]), default=None)
    head = sum(standing["head"]) / len(standing["head"]) if standing else 0.0
    if head <= 0.01:
        return {}
    clips = {}
    for name, bones in heights.items():
        hands = [height for bone in ("hand_l", "hand_r") for height in bones.get(bone) or []]
        clips[name] = {"low": round(min(bones["head"]) / head, 2),
                       "hands": round(sum(hands) / len(hands) / head, 2) if hands else 0.0}
    return {"head": round(head, 3), "clips": clips}


def of_file(path: Path) -> dict:
    try:
        return measure(*glb.read(path))
    except (OSError, glb.GlbError, IndexError, KeyError, TypeError, ValueError, struct.error):
        return {}
