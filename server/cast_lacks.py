"""What a game asked for and does not get, in plain sentences, and what the host cannot do at all.

Nothing is replaced in silence: the import answer, the planner, the coder and the person read the
same lines. They stand in the blueprint's assets ("x-note") and in src/places.rs (`LACKS`).
"""

from __future__ import annotations

import re
from typing import Iterable

# For whoever invents or plans a game: true of every game on the Bevy host.
LIMITS = (
    "The ground is flat: no slopes, stairs, bridges to walk on or second floors.",
    "There is no water: no sea, river or lake to swim, sail, fish or drive in. A harbour or a beach has its things, not its waves.",
    "There are no rooms: walls, doors, corridors and ceilings only exist as far as the game code builds them from boxes with a picture of stone on them. "
    "A map inside or under the earth is one dark open floor with walls around its edge and its own lamps.",
    "Models come from a fixed library: what has no model is played by the nearest one or left out. No model is bent, cut open or taken apart.",
    "People walk, run, strike, shoot, crouch, fall, wave, talk, work and cheer. They do not jump, climb, swim, ride, sit on chairs or carry each other.",
)


# The sounds a `burst` of each kind may have, best first: the same table as EVENTS in src/sound.rs.
BURSTS = {
    "explosion": ("explosion", "explosion-big", "collapse"), "fire": ("fire-magic", "fire"),
    "muzzle": ("rifle", "pistol", "burst", "cannon", "old-cannon"), "splash": ("splash", "step-water"),
    "magic": ("magic", "wind-magic", "heal"), "heal": ("heal", "magic"), "pickup": ("pickup", "coin"),
    "leaves": ("leaves",), "debris": ("debris", "stone-hit", "collapse"), "wood": ("wood-break",),
    "sparks": ("ricochet", "armour-hit"), "poof": ("whoosh",), "lightning": ("thunder",), "holy": ("heal", "magic"),
    "poison": ("magic",), "shadow": ("wind-magic", "magic"),
}


def template_of(blueprint: dict) -> dict:
    """The game template inside a blueprint; {} for a project older than templates."""
    found = blueprint.get("x-game-template") or {}
    if not isinstance(found, dict):
        return {}
    return found["template"] if isinstance(found.get("template"), dict) else found


def lines(template: dict, assets: Iterable[dict]) -> list[str]:
    """One sentence for everything that is missing or not as asked: models first, then sounds."""
    import cast_finder

    assets = list(assets or [])
    return cast_finder.lacks(template, assets) + silent(template, assets)


def silent(template: dict, assets: Iterable[dict]) -> list[str]:
    """The sounds that were asked for and that nobody recorded."""
    import sound_finder

    assets = list(assets or [])
    if not any(asset.get("type") == "audio" for asset in assets):
        return []                        # a game without any sound: that is said elsewhere
    names = {re.sub(r"-\d+$", "", str(asset.get("x-role") or "")) for asset in assets if asset.get("type") == "audio"}
    quiet = [kind for kind, sounds in BURSTS.items() if not names.intersection(sounds)]
    more = [f"sound: burst makes none here for {', '.join(quiet)}; leave it silent."] if quiet else []
    try:
        return sound_finder.gaps(template, assets) + more
    except Exception:                    # noqa: BLE001 - a list of what is missing never stops an import
        return more


def of(blueprint: dict) -> list[str]:
    """The same for a finished blueprint."""
    template = template_of(blueprint)
    if not template:
        return []
    assets = blueprint.get("assets") or {}
    return [*lines(template, assets.get("selected") or []), *map(str, assets.get("x-not-found") or [])]        # the last ones: cast_fetch.lacks
