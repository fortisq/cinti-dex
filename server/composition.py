"""Authored scene composition for the imported-asset Unity template.

This is the single source of truth for the pilot's deliberate layout. The
adapter writes it to ``Assets/Resources/Outpost/composition.json`` and the
generated bootstrap instantiates anchors from it at runtime, so the scene is
data-driven rather than generic procedural placement.

Roles map to imported-asset roles resolved by the Unity adapter.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

SCHEMA = "cinti-dex.composition/1"
LAYOUT_ID = "outpost-7-authored-v1"
REQUIRED_ROLES = {"player", "enemy", "banner", "crate"}
MIN_ANCHORS = 12


class CompositionError(ValueError):
    pass


def _anchor(role: str, name: str, x: float, z: float,
            rotation_y: float = 0.0, scale: float = 1.0) -> dict:
    return {
        "role": role,
        "name": name,
        "position": [x, 0.0, z],
        "rotation_y": rotation_y,
        "scale": scale,
    }


ANCHORS = [
    # Spawn: south end of the plaza, facing the quest board.
    _anchor("player", "PlayerSpawn", 0.0, -9.0, 0.0, 1.0),
    # Gate: two rocks frame the entrance to the outpost.
    _anchor("rock", "GateRockWest", -3.2, -5.0, 20.0, 1.25),
    _anchor("rock", "GateRockEast", 3.2, -5.0, -35.0, 1.2),
    # Supply cluster: off the path to the west.
    _anchor("crate", "SupplyCrateA", -5.6, 0.8, 18.0, 1.0),
    _anchor("crate", "SupplyCrateB", -6.9, 1.9, 62.0, 0.9),
    _anchor("crate", "SupplyCrateC", -4.8, 2.3, -12.0, 1.05),
    # Quest board at the north end, guarded by the enemy.
    _anchor("banner", "QuestBoard", 0.0, 6.4, 180.0, 1.0),
    _anchor("enemy", "EnemyGuard", 0.9, 5.0, 180.0, 1.0),
    # Forest edge: irregular arc north/east/west, varied scale and rotation.
    _anchor("tree", "PineNorthWest", -13.0, -2.0, 12.0, 1.15),
    _anchor("tree", "PineWest", -11.5, 4.0, 78.0, 1.0),
    _anchor("tree", "PineNorthWestFar", -13.5, 10.0, 143.0, 1.25),
    _anchor("tree", "PineNorth", -8.5, 14.0, 27.0, 1.1),
    _anchor("tree", "PineNorthCenter", -3.0, 15.5, 205.0, 1.3),
    _anchor("tree", "PineNorthEast", 3.5, 15.0, 96.0, 1.05),
    _anchor("tree", "PineEastFar", 9.0, 13.5, 311.0, 1.2),
    _anchor("tree", "PineEast", 13.0, 9.0, 54.0, 1.0),
    _anchor("tree", "PineEastNear", 14.0, 3.0, 168.0, 1.25),
    _anchor("tree", "PineSouthEast", 12.5, -3.0, 240.0, 1.1),
    _anchor("tree", "PineSouth", 8.5, -8.5, 19.0, 0.95),
    _anchor("tree", "PineSouthWest", -8.5, -10.0, 130.0, 1.15),
    # Boundary rocks: break the tree arc and frame the south approach.
    _anchor("rock", "RockSouthWest", -6.5, -11.0, 20.0, 0.8),
    _anchor("rock", "RockSouthEast", 6.2, -10.5, 75.0, 0.9),
    _anchor("rock", "RockEast", 9.5, -4.0, 40.0, 0.7),
    _anchor("rock", "RockWest", -9.8, -3.5, 110.0, 0.85),
]

LIGHTING = {
    "sun_rotation": [42.0, -28.0, 0.0],
    "sun_intensity": 1.35,
    "ambient": [0.38, 0.41, 0.46],
    "background": [0.44, 0.52, 0.58],
    "fog_density": 0.012,
    "fill_rotation": [18.0, 150.0, 0.0],
    "fill_intensity": 0.28,
    "fill_color": [0.55, 0.65, 0.85],
    "fire": {
        "position": [0.0, 1.6, 6.4],
        "color": [1.0, 0.68, 0.36],
        "intensity": 2.4,
        "range": 8.0,
    },
}

PATH = {
    "width": 3.6,
    "from_z": -13.0,
    "to_z": 6.8,
    "tint": [0.78, 0.76, 0.72],
}


def build() -> dict:
    """Return the authored composition document."""
    return {
        "schema": SCHEMA,
        "layout": LAYOUT_ID,
        "authored": True,
        "anchors": [dict(anchor) for anchor in ANCHORS],
        "lighting": copy.deepcopy(LIGHTING),
        "path": dict(PATH),
    }


def anchor_roles() -> list[str]:
    return [anchor["role"] for anchor in ANCHORS]


def validate(document: dict) -> list[str]:
    """Return human-readable problems, empty when the document is valid."""
    if not isinstance(document, dict):
        return ["composition must be a JSON object"]
    problems: list[str] = []
    if document.get("schema") != SCHEMA:
        problems.append("schema is not " + SCHEMA)
    if document.get("authored") is not True:
        problems.append("authored flag is not true")
    anchors = document.get("anchors")
    if not isinstance(anchors, list) or len(anchors) < MIN_ANCHORS:
        problems.append(f"expected at least {MIN_ANCHORS} anchors")
        anchors = anchors if isinstance(anchors, list) else []
    roles: set[str] = set()
    positions: set[tuple[float, float]] = set()
    for anchor in anchors:
        if not isinstance(anchor, dict):
            problems.append("anchor entry is not an object")
            continue
        role = anchor.get("role")
        if isinstance(role, str) and role:
            roles.add(role)
        values = anchor.get("position")
        if isinstance(values, list) and len(values) >= 3:
            try:
                positions.add((round(float(values[0]), 3), round(float(values[2]), 3)))
            except (TypeError, ValueError):
                problems.append(f"anchor {anchor.get('name') or role} has a non-numeric position")
        else:
            problems.append(f"anchor {anchor.get('name') or role} has no position")
    missing = REQUIRED_ROLES - roles
    if missing:
        problems.append("missing required roles: " + ", ".join(sorted(missing)))
    if len(positions) <= 1 and len(anchors) > 1:
        problems.append("anchors share one position; layout is not authored")
    lighting = document.get("lighting")
    if not isinstance(lighting, dict) or not isinstance(lighting.get("fire"), dict):
        problems.append("lighting/ambience block is missing")
    return problems


def override_path(project_dir: str | Path) -> Path:
    return Path(project_dir) / "composition.json"


def load_override(project_dir: str | Path) -> dict | None:
    path = override_path(project_dir)
    if not path.exists():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CompositionError(f"project composition could not be parsed: {exc}") from exc
    problems = validate(document)
    if problems:
        raise CompositionError("project composition is invalid: " + "; ".join(problems))
    return document


def resolve(project_dir: str | Path) -> tuple[dict, str, str | None]:
    """Return (document, source, override_path). Source is 'project' or 'default'."""
    path = override_path(project_dir)
    document = load_override(project_dir)
    if document is not None:
        return document, "project", str(path)
    return build(), "default", None


def write_override(project_dir: str | Path, document: dict) -> Path:
    problems = validate(document)
    if problems:
        raise CompositionError("; ".join(problems))
    path = override_path(project_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def clear_override(project_dir: str | Path) -> bool:
    path = override_path(project_dir)
    if path.exists():
        path.unlink()
        return True
    return False