"""One packaging and artifact-inspection contract for every engine.

Build artifacts are zips; whether an entry is executable must mean the same
thing for Unity, Godot, Unreal, and Bevy, and the clean-build verifiers must
inspect them the same way. Executable entries carry the regular-file type bit
plus 0o755; everything else carries 0o644.
"""

from __future__ import annotations

import shutil
import time
import zipfile
from pathlib import Path

EXECUTABLE_ATTR = 0o100755 << 16
DATA_ATTR = 0o100644 << 16


def how(name: str) -> int:
    """The closed file of a game (closed_files.py) is as small as it gets already; trying again costs half a minute for a large one."""
    return zipfile.ZIP_STORED if name.lower().endswith(".data") else zipfile.ZIP_DEFLATED


def zip_members(members, output: Path) -> None:
    """Write (arcname, source_path, executable) triples with one attr policy."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for arcname, source, executable in sorted(members, key=lambda item: item[0]):
            source = Path(source)
            info = zipfile.ZipInfo(arcname, time.localtime(source.stat().st_mtime)[:6])
            info.compress_type = how(arcname)
            info.external_attr = EXECUTABLE_ATTR if executable else DATA_ATTR
            info.file_size = source.stat().st_size
            with source.open("rb") as read, archive.open(info, "w") as write:
                shutil.copyfileobj(read, write, 1 << 20)


def zip_folder(folder: Path, output: Path, *,
               executable_names: set[str] | None = None,
               executable_prefixes: tuple[str, ...] = (),
               executable_suffixes: set[str] | None = None,
               exclude_suffixes: set[str] | None = None) -> None:
    folder = Path(folder)
    output = Path(output)
    names = set(executable_names or ())
    prefixes = tuple(executable_prefixes or ())
    suffixes = {s.lower() for s in (executable_suffixes or ())}
    exclude = {s.lower() for s in (exclude_suffixes or ())}
    members = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.resolve() == output.resolve():
            continue
        if path.suffix.lower() in exclude:
            continue
        arcname = path.relative_to(folder).as_posix()
        executable = (arcname in names
                      or any(arcname.startswith(prefix) for prefix in prefixes)
                      or path.suffix.lower() in suffixes)
        members.append((arcname, path, executable))
    zip_members(members, output)


def inspect_zip(path: Path, target: str | None = None) -> dict:
    """One definition of a valid packaged artifact across engines."""
    path = Path(path)
    if not path.exists():
        return {"exists": False}
    inspection = {"exists": True, "bytes": path.stat().st_size}
    if path.suffix.lower() != ".zip":
        return inspection
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        executable_modes = []
        elf = False
        for info in archive.infolist():
            mode = (info.external_attr >> 16) & 0o777
            if mode & 0o111:
                executable_modes.append(info.filename)
            if target == "linux" and not elf:
                try:
                    elf = archive.read(info.filename)[:4] == b"\x7fELF"
                except Exception:  # noqa: BLE001
                    continue
        inspection.update({
            "entries": len(names),
            "has_data_folder": any("_Data/" in name or "/Data/" in name for name in names),
            "has_executable": bool(executable_modes) or elf or any(
                name.endswith((".exe", ".x86_64", ".html"))
                or ".app/Contents/MacOS/" in name
                for name in names
            ),
            "executable_entries": executable_modes[:8],
            "sample": names[:12],
        })
        if target in {"web", "webgl"}:
            inspection["has_index"] = "index.html" in names
            inspection["has_wasm"] = any(name.endswith(".wasm") for name in names)
        if target == "macos":
            inspection["app_bundle"] = any(
                ".app/Contents/MacOS/" in name for name in names)
    return inspection