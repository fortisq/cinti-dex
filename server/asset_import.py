"""Shared DEX asset resolution and role inference for the engine importers.

Unity, Godot, Unreal, and Bevy all resolve a cast asset to bytes (pack zip
member, USB root, or project path) and infer a gameplay role from its name.
Those contracts live here once; each adapter keeps only its engine-specific
destination layout and unit scale.
"""

from __future__ import annotations

import zipfile
import zlib
from pathlib import Path

from config import USB_ROOT


class AssetImportError(ValueError):
    pass


def resolve_asset_bytes(project_dir: Path, asset: dict, *,
                        error=AssetImportError) -> tuple[bytes, str, str]:
    """Return (bytes, source_label, extension) for a cast asset."""
    dex = asset.get("dex") or {}
    pack_id = dex.get("pack_id") or ""
    member = dex.get("member_path") or ""
    candidates: list[Path] = []
    if pack_id:
        pack = Path(pack_id)
        if not pack.is_absolute():
            pack = Path(USB_ROOT) / pack_id
        if pack.exists() and pack.suffix.lower() == ".zip" and member:
            try:
                with zipfile.ZipFile(pack) as archive:
                    return (archive.read(member), f"{pack_id}:{member}",
                            Path(member).suffix.lower())
            except KeyError as exc:
                raise error(f"asset member not found: {member}") from exc
            except (OSError, zipfile.BadZipFile, zlib.error) as exc:      # a damaged pack costs its own models, not the whole import
                raise error(f"the pack cannot be read: {pack_id}: {exc}") from exc
        candidates.append(pack)
        if member:
            candidates.append(pack / member)
    if member:
        candidates.append(Path(USB_ROOT) / member)
        candidates.append(project_dir / member)
    if asset.get("path"):
        candidates.append(project_dir / asset["path"])
        candidates.append(Path(USB_ROOT) / asset["path"])
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate.read_bytes(), str(candidate), candidate.suffix.lower()
    raise error(f"asset source not found for {asset.get('id')}")


def infer_role(asset: dict, asset_type: str, *, ground_models: bool = False) -> str:
    """One role vocabulary for every engine importer."""
    explicit = (asset.get("x-role") or "").strip().lower()
    if explicit:
        return explicit
    name = (asset.get("name") or "").lower()
    if asset_type == "animation":
        return "animation"
    if asset_type in ("audio", "music"):
        for token in ("swing", "swish", "slash"):
            if token in name:
                return "swing"
        for token in ("hit", "impact"):
            if token in name:
                return "hit"
        for token in ("click", "ui", "button"):
            if token in name:
                return "click"
        for token in ("wind", "ambience", "forest"):
            if token in name:
                return "wind"
        return "audio"
    if asset_type == "texture":
        if any(token in name for token in ("ground", "grass", "terrain", "mud")):
            return "ground"
        if any(token in name for token in ("atlas", "texture_01", "texture_02",
                                           "kingdom_texture", "polygonfantasy")):
            return "atlas"
        return "texture"
    if any(token in name for token in ("soldier", "ranger", "hero", "player", "knight")):
        return "player"
    if any(token in name for token in ("headsman", "wolf", "enemy", "monster", "boar", "king")):
        return "enemy"
    if any(token in name for token in ("crate", "barrel", "chest")):
        return "crate"
    if any(token in name for token in ("tree", "pine", "foliage")):
        return "tree"
    if any(token in name for token in ("quest", "board", "banner", "sign")):
        return "banner"
    if any(token in name for token in ("rock", "cliff", "stone")):
        return "rock"
    if ground_models and any(token in name for token in ("ground", "floor", "terrain", "path")):
        return "ground"
    return "prop"


TARGET_HEIGHT = {
    "player": 1.8, "enemy": 1.8,
    "crate": 0.8, "tree": 6.0, "banner": 2.6, "rock": 1.0,
}


def target_height(role: str, extra: dict | None = None) -> float:
    table = dict(TARGET_HEIGHT)
    if extra:
        table.update(extra)
    return table.get(role, 1.0)