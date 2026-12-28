"""Models that are finished: G:/GameReady/<set>/ holds .glb files with their own pictures and an
index.json that says what each one is. They go into a game as they are. Blender would only
harm them: the wind in the corners of a tree, the soft skin of a person.

A person gets its movements when a game is made, and may name a weapon ("holds": a file of the
same set, or "set/file" of another one); the import puts it into both hands (weapon_hold)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import asset_import

SCHEMA = "cinti-dex.game-ready/1"
WEAPONS = ("rifle", "pistol")                       # the two ways to hold one (weapon_hold)
WEAPONS_SET = "dex-weapons"
# Who is called after a weapon carries that one ("type" in the index of the weapons).
CALLED_AFTER = (("machine-gun", re.compile(r"machine ?gun|\blmg\b|(support|heavy) gunner")),
                ("rocket-launcher", re.compile(r"rocket|bazooka|\brpg\b|anti ?(tank|armou?r)")))


@lru_cache(maxsize=32)
def _lines(index: str, changed: int, size: int) -> dict[str, dict]:
    try:
        document = json.loads(Path(index).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(document, dict) or document.get("schema") != SCHEMA:
        return {}
    return {str(line.get("file")): line for line in document.get("models") or [] if isinstance(line, dict)}


def _set_of(path: Path) -> tuple[Path, dict[str, dict]] | None:
    """The folder of the set this file belongs to, and what its index says."""
    for folder in path.parents[:3]:
        index = folder / "index.json"
        try:
            now = index.stat()
        except OSError:
            continue
        return folder, _lines(str(index), now.st_mtime_ns, now.st_size)
    return None


def line_of(path: Path) -> dict | None:
    """What the index of its set says about this file; None when it is no finished model."""
    home = _set_of(path)
    return home[1].get(path.relative_to(home[0]).as_posix()) if home else None


def find(asset: dict) -> tuple[Path, dict] | None:
    """The finished model an asset of the cast names: (its file, its line in the index).

    `dex.pack_id` is the folder of the set (or the file itself), `dex.member_path` the file."""
    dex = asset.get("dex") or {}
    pack, member = str(dex.get("pack_id") or ""), str(dex.get("member_path") or "")
    if not (member or pack).lower().endswith(".glb"):
        return None
    root = Path(asset_import.USB_ROOT)
    for path in ([root / pack / member, root / member] if member else [root / pack]):
        line = line_of(path) if path.is_file() else None
        if line:
            return path, line
    return None


def facts(line: dict) -> dict:
    """Size and surfaces in the words the importer uses for every other model."""
    wide, high, long = (float(value) for value in (line.get("size") or [1.0, 1.0, 1.0])[:3])
    return {"dimensions": [wide, long, high], "surfaces": [], "game_ready": True}


def weapon(asset: dict) -> tuple[Path, str] | None:
    """The weapon somebody holds as (file, "rifle" or "pistol").

    Soldiers always have their rifle in hand. A pistol belongs into the holster until the cast
    says `x-armed`; `x-armed: false` empties the hands of everybody."""
    found = find(asset)
    if not found or not found[1].get("holds"):
        return None
    folder = (_set_of(found[0]) or (found[0].parent,))[0]
    held = _called_after(asset, folder.parent / WEAPONS_SET)
    for path in filter(None, (held, folder / str(found[1]["holds"]), folder.parent / str(found[1]["holds"]))):
        kind = str((line_of(path) or {}).get("weapon") or "") if path.is_file() else ""
        if kind in WEAPONS:
            return (path, kind) if asset.get("x-armed", kind == "rifle") else None
    return None


def _called_after(asset: dict, weapons: Path) -> Path | None:
    """The weapon the role is named after: a machine gunner has a machine gun, not a rifle."""
    role = re.sub(r"[^a-z0-9]+", " ", str(asset.get("x-role") or "").lower())
    wanted = next((kind for kind, words in CALLED_AFTER if words.search(role)), None)
    home = _set_of(weapons / "index.json") if wanted else None
    return next((home[0] / name for name, line in home[1].items() if line.get("type") == wanted), None) if home else None
