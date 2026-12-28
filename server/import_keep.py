"""The models, pictures and sounds that stand in a game, kept in a folder while others are tried.

Bringing models in reads them from the drive with the packs and takes Blender. When that goes wrong half way, or the version with the new
models is thrown away, the game must not need the drive again to be what it was: the finished files themselves are put back.

    keep(project_dir, folder)       a complete copy, or none at all
    put_back(project_dir, folder)   the game has these files again and no others of this kind. Can be done again when it was cut off
    named(project_dir, role)        the game's own code asks for this model
    roles(folder)                   which models the game had, as the last import wrote it down
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import safe_write

FOLDERS = ("assets/models", "assets/textures", "assets/audio")
FILES = ("ImportSources/import-manifest.json", "src/scene.rs", "src/places.rs", "src/surfaces.rs")
STATUS = ("imported_models", "imported_textures", "anchors", "warnings", "composition", "last_import")      # what the last import says of itself
_SAYS = "status.json"


def _listed(root: Path) -> list[Path]:
    """Every file an import writes, except the drawn screen and the title page: those have their own way back."""
    found = [path for name in FOLDERS if (root / name).is_dir() for path in (root / name).rglob("*") if path.is_file()]
    found += [path for path in (root / "assets").glob("*") if path.is_file()] if (root / "assets").is_dir() else []
    return found + [root / name for name in FILES if (root / name).is_file()]


def _status(project_dir: Path) -> tuple[Path, dict]:
    path = project_dir / "bevy-adapter.json"
    try:
        told = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        told = {}
    return path, told if isinstance(told, dict) else {}


def keep(project_dir: str | Path, folder: str | Path) -> None:
    root, folder = Path(project_dir) / "Bevy", Path(folder)
    begun = folder.with_name(folder.name + ".new")
    drop(folder)
    begun.mkdir(parents=True)
    for path in _listed(root):
        target = begun / "Bevy" / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    _path, told = _status(Path(project_dir))
    safe_write.text(begun / _SAYS, json.dumps({key: told[key] for key in STATUS if key in told}))
    begun.rename(folder)                    # whatever is cut off before this line has kept nothing


def put_back(project_dir: str | Path, folder: str | Path) -> bool:
    """False when nothing was kept: then the game stays as it is."""
    root, kept = Path(project_dir) / "Bevy", Path(folder) / "Bevy"
    if not (Path(folder) / _SAYS).is_file():
        return False
    was = {path.relative_to(kept) for path in kept.rglob("*") if path.is_file()}
    for name in sorted(was):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        safe_write.copy(kept / name, target)
    for path in _listed(root):              # last of all: until then every file that is named somewhere is there
        if path.relative_to(root) not in was:
            path.unlink(missing_ok=True)
    path, told = _status(Path(project_dir))
    before = json.loads((Path(folder) / _SAYS).read_text(encoding="utf-8"))
    if told or before:
        beside = path.with_name(path.name + ".new")
        safe_write.text(beside, json.dumps({**{key: value for key, value in told.items() if key not in STATUS}, **before}, indent=2) + "\n")
        beside.replace(path)
    return True


def roles(folder: str | Path) -> set[str]:
    try:
        manifest = json.loads((Path(folder) / "Bevy" / FILES[0]).read_text(encoding="utf-8"))
        return {str(model.get("role")) for model in manifest.get("models") or []}
    except (OSError, json.JSONDecodeError, AttributeError):
        return set()


def named(project_dir: str | Path, role: str) -> bool:
    """The game's own code asks for this model. When the code cannot be read, it counts as asked for."""
    word = re.compile(rf"(?<![\w-]){re.escape(role)}(?![\w-])")
    try:
        return any(word.search(path.read_text(encoding="utf-8")) for path in (Path(project_dir) / "Bevy/src/game").rglob("*.rs"))
    except (OSError, UnicodeDecodeError):
        return True


def drop(folder: str | Path) -> None:
    for path in (Path(folder), Path(folder).with_name(Path(folder).name + ".new")):
        shutil.rmtree(path, ignore_errors=True)
