"""Static verification of a packaged macOS .app bundle.

macOS runtime execution and notarization still require Apple hardware and
credentials; this verifies the bundle structure, Mach-O header, Info.plist, and
code-signature presence from the exported ZIP.
"""

from __future__ import annotations

import hashlib
import json
import plistlib
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "cinti-dex.macos-verify/1"


class MacosVerifyError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def _artifact(project: dict, artifact_path: str | Path | None) -> Path:
    if artifact_path:
        return Path(artifact_path)
    status_path = Path(project["directory"]) / "godot-adapter.json"
    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        status = {}
    build = (status.get("builds") or {}).get("macos") or {}
    value = build.get("artifact_path") or build.get("app_bundle")
    if not value:
        raise MacosVerifyError("no Godot macOS build is recorded")
    return Path(value)


def verify(project: dict, *, artifact_path: str | Path | None = None) -> dict:
    path = _artifact(project, artifact_path)
    if not path.exists():
        raise MacosVerifyError(f"macOS artifact not found: {path}")
    record = {
        "schema": SCHEMA,
        "project_id": project.get("id"),
        "artifact": {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        },
        "bundle": None,
        "executable": None,
        "executable_bytes": None,
        "macho": None,
        "universal": False,
        "cpu_types": [],
        "info": {},
        "signed": False,
        "notarized": False,
        "ok": False,
        "error": "",
        "verified_at": _utcnow(),
    }
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            executables = [name for name in names
                           if "/Contents/MacOS/" in name and not name.endswith("/")]
            plists = [name for name in names
                      if name.endswith("/Contents/Info.plist")]
            if not executables:
                raise MacosVerifyError("bundle has no Contents/MacOS executable")
            if not plists:
                raise MacosVerifyError("bundle has no Contents/Info.plist")
            executable = executables[0]
            with archive.open(executable) as handle:
                header = handle.read(120)
            if len(header) < 8:
                raise MacosVerifyError("Mach-O header is truncated")
            magic = header[:4]
            cpu_types = []
            if magic == b"\xca\xfe\xba\xbe":
                macho = "fat"
                count = struct.unpack(">I", header[4:8])[0]
                for index in range(min(count, 8)):
                    offset = 8 + index * 20
                    if offset + 4 > len(header):
                        break
                    cpu_types.append(struct.unpack(">I", header[offset:offset + 4])[0])
            elif magic in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe"):
                macho = "thin"
            else:
                raise MacosVerifyError(
                    f"not a Mach-O executable (magic {magic.hex()})")
            info = plistlib.loads(archive.read(plists[0]))
            bundle = plists[0].split("/Contents/Info.plist")[0]
            expected = str(info.get("CFBundleExecutable") or "")
            record.update({
                "bundle": bundle,
                "executable": executable,
                "executable_bytes": archive.getinfo(executable).file_size,
                "macho": macho,
                "universal": macho == "fat" and len(cpu_types) > 1,
                "cpu_types": cpu_types,
                "info": {
                    key: info.get(key)
                    for key in ("CFBundleIdentifier", "CFBundleExecutable",
                                "CFBundleShortVersionString", "CFBundleVersion")
                },
                "signed": any(
                    name.endswith("_CodeSignature/CodeResources")
                    for name in names),
                "notarized": False,
                "ok": bool(expected and executable.endswith("/" + expected)),
            })
            if not record["ok"]:
                record["error"] = "CFBundleExecutable does not match the bundle"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    out = Path(project["directory"]) / "Godot" / "Builds" / "macos-verification.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if not record["ok"]:
        raise MacosVerifyError(record.get("error") or "macOS bundle verification failed")
    return record


def latest_record(project_dir: str | Path) -> dict | None:
    path = Path(project_dir) / "Godot" / "Builds" / "macos-verification.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None