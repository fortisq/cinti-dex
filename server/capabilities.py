"""Engine-neutral gameplay capability catalogue.

Capabilities are the contracts the gameplay assembly layer selects from. A
capability can be satisfied by one or more engine-specific modules; a capability
with no module is a visible gap rather than an invented implementation.
"""

from __future__ import annotations

from datetime import datetime, timezone

import kits

SCHEMA = "cinti-dex.capability-catalogue/1"

CAPABILITIES = {
    "rts-core": {
        "name": "RTS match loop",
        "description": "Selection, orders, resources, production and match flow.",
    },
    "rts-selection": {
        "name": "RTS unit selection",
        "description": "Click, drag and group selection with command feedback.",
    },
    "rts-camera": {
        "name": "RTS camera",
        "description": "Pan, zoom, edge scroll and focus controls.",
    },
    "fog-of-war": {
        "name": "Fog of war",
        "description": "Visibility masks, explored state and unit reveal.",
    },
    "pathfinding": {
        "name": "Pathfinding",
        "description": "Flow-field or graph pathfinding for groups and individuals.",
    },
    "inventory": {
        "name": "Inventory",
        "description": "Item stacks, slots, containers and transfer rules.",
    },
    "crafting": {
        "name": "Crafting and building",
        "description": "Recipes, requirements, placement and construction.",
    },
    "quests": {
        "name": "Quests",
        "description": "Objectives, state transitions and completion tracking.",
    },
    "dialogue": {
        "name": "Dialogue",
        "description": "Branching dialogue, choices and dialogue state.",
    },
    "save-load": {
        "name": "Save and load",
        "description": "Serialized player/world state and restore.",
    },
    "tower-defense": {
        "name": "Tower defence",
        "description": "Waves, tower placement, targeting and economy.",
    },
    "game-server": {
        "name": "Game server",
        "description": "Authoritative sessions, replication and match hosting.",
    },
    "matchmaking": {
        "name": "Matchmaking",
        "description": "Queueing, pools, tickets and match assignment.",
    },
}

ALIASES = {
    "rts": "rts-core",
    "unit-selection": "rts-selection",
    "rts-selection": "rts-selection",
    "rts-camera": "rts-camera",
    "fog-of-war": "fog-of-war",
    "pathfinding": "pathfinding",
    "inventory": "inventory",
    "crafting-building": "crafting",
    "crafting": "crafting",
    "quests": "quests",
    "dialogue": "dialogue",
    "save-load": "save-load",
    "tower-defense": "tower-defense",
    "game-server": "game-server",
    "matchmaking": "matchmaking",
}


from dex_util import utcnow as _utcnow

def canonical(capability: str) -> str:
    value = (capability or "").strip().lower()
    if value in ALIASES:
        return ALIASES[value]
    if value in CAPABILITIES:
        return value
    return ""


def build(registry: kits.KitRegistry | None = None) -> dict:
    registry = registry or kits.KitRegistry()
    # SYS-: what builds wrote themselves (systems_shelf.py). Only the chat build can put these into a game.
    modules = [module for module in registry.list(kind="module").get("items", [])
               if not str(module.get("id")).startswith("SYS-")]
    groups: dict[str, dict] = {}
    for capability_id, definition in CAPABILITIES.items():
        groups[capability_id] = {
            "id": capability_id,
            "name": definition["name"],
            "description": definition["description"],
            "status": "gap",
            "engines": [],
            "modules": [],
        }

    for module in modules:
        capability_id = canonical(module.get("capability"))
        if not capability_id or capability_id not in groups:
            continue
        group = groups[capability_id]
        group["modules"].append({
            "id": module.get("id"),
            "name": module.get("name"),
            "engine": module.get("engine"),
            "licence": module.get("licence"),
            "stars": module.get("stars") or 0,
            "source_url": module.get("source_url") or "",
            "root": module.get("root") or "",
            "licence_path": module.get("licence_path") or "",
        })

    for group in groups.values():
        group["modules"].sort(key=lambda item: (-int(item.get("stars") or 0),
                                                str(item.get("name") or "")))
        engines = sorted({str(item.get("engine") or "unknown")
                          for item in group["modules"]})
        group["engines"] = engines
        group["module_count"] = len(group["modules"])
        group["status"] = "available" if group["modules"] else "gap"

    items = sorted(groups.values(), key=lambda item: item["id"])
    return {
        "schema": SCHEMA,
        "generated_at": _utcnow(),
        "counts": {
            "capabilities": len(items),
            "available": len([item for item in items if item["status"] == "available"]),
            "gaps": len([item for item in items if item["status"] == "gap"]),
            "modules": len(modules),
        },
        "capabilities": items,
    }


def get(capability_id: str, registry: kits.KitRegistry | None = None) -> dict:
    capability_id = canonical(capability_id)
    for item in build(registry)["capabilities"]:
        if item["id"] == capability_id:
            return item
    raise KeyError(capability_id)