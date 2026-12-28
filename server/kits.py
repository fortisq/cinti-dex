"""Kit and gameplay-module registry.

Two inventories live here:

- **kits** are vendor/sample projects with a generated
  ``cinti-dex.kit-manifest/1`` file (Fab sample projects, purchased template
  kits, engine demos).
- **modules** are source repositories with a ``CAPABILITY.txt`` and a permissive
  licence (RTS selection, fog of war, inventory, quests, dialogue, save/load,
  networking, matchmaking).

The registry is deliberately separate from the asset catalogue. A kit is a
whole project, not a texture or model, and a module is code that may be adapted
into a gameplay capability.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import config
import systems_shelf

SCHEMA = "cinti-dex.kit-registry/1"
MANIFEST_SCHEMA = "cinti-dex.kit-manifest/1"
DEFAULT_LICENCE_FILES = ("LICENSE", "LICENSE.txt", "LICENSE.md",
                         "LICENCE", "LICENCE.txt", "COPYING", "COPYING.txt")


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 60) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "item")[:limit]


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a JSON object")
    return data


_HEADER_LINE = re.compile(r"^([A-Za-z][A-Za-z _-]{0,30}):\s*(.*)$")


def _parse_capability(path: Path) -> dict[str, str]:
    """Read a CAPABILITY.txt: ``key: value`` header lines, then free text.

    The header ends at the first blank line. Everything after it is the
    description; a ``Use it as:`` line in the body is kept as ``use_as``.
    Body lines that happen to contain a colon are not header keys.
    """
    fields: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return fields
    lines = text.splitlines()
    index = 0
    while index < len(lines) and lines[index].strip():
        match = _HEADER_LINE.match(lines[index].strip())
        if match:
            key = match.group(1).strip().lower().replace(" ", "_").replace("-", "_")
            value = match.group(2).strip()
            if key and value and key not in fields:
                fields[key] = value
        index += 1
    body: list[str] = []
    for line in lines[index:]:
        stripped = line.strip()
        if stripped.lower().startswith("use it as:"):
            fields["use_as"] = stripped.split(":", 1)[1].strip()
            continue
        body.append(stripped)
    description = re.sub(r"\s+", " ", " ".join(item for item in body if item)).strip()
    if description:
        fields["description"] = description[:1200]
    return fields


def _first_file(root: Path, names) -> str:
    for name in names:
        candidate = root / name
        if candidate.is_file():
            return str(candidate)
    return ""


def _module_from_dir(directory: Path) -> dict | None:
    capability_path = directory / "CAPABILITY.txt"
    if not capability_path.is_file():
        return None
    fields = _parse_capability(capability_path)
    repository = (fields.get("repository") or directory.name).strip()
    licence_path = _first_file(directory, DEFAULT_LICENCE_FILES)
    stars = 0
    try:
        stars = int(fields.get("stars") or 0)
    except ValueError:
        pass
    record = {
        "id": "MOD-" + _slug(repository),
        "kind": "module",
        "name": repository,
        "capability": (fields.get("capability") or "unknown").strip(),
        "engine": (fields.get("engine") or "unknown").strip(),
        "licence": (fields.get("license") or fields.get("licence") or "unknown").strip(),
        "stars": stars,
        "source_url": (fields.get("source") or fields.get("repository_url") or "").strip(),
        "description": fields.get("description") or "",
        "use_as": fields.get("use_as") or "",
        "fetched": (fields.get("fetched") or "").strip(),
        "root": str(directory),
        "licence_path": licence_path,
        "capability_path": str(capability_path),
        "status": "available",
        "linked_kit_id": "",
        "notes": "",
    }
    return record


def _kit_from_manifest(path: Path) -> dict:
    data = _read_json(path)
    name = str(data.get("name") or path.stem).strip()
    record = {
        "id": "KIT-" + _slug(name),
        "kind": "kit",
        "name": name,
        "genre_type": data.get("genre_type") or "",
        "capability": data.get("genre_type") or "kit",
        "engine": data.get("engine") or "unknown",
        "engine_version": data.get("engine_version") or "",
        "source": data.get("source") or {},
        "licence_files": data.get("licence_files") or [],
        "entitlement_proof": data.get("entitlement_proof") or [],
        "size": data.get("size") or {},
        "sha256": data.get("sha256") or {},
        "included_packages_plugins": data.get("included_packages_plugins") or {},
        "feature_modules": data.get("feature_modules") or [],
        "asset_inventory": data.get("asset_inventory") or {},
        "placeholder_flags": data.get("placeholder_flags") or {},
        "build_run": data.get("build_run") or "",
        "known_issues": data.get("known_issues") or [],
        "previews": data.get("previews") or [],
        "root": str(data.get("root") or ""),
        "manifest_path": str(path),
        "status": "manifested",
        "linked_module_id": "",
        "notes": "",
    }
    return record


class KitRegistry:
    def __init__(self, registry_root: str | Path | None = None,
                 manifests_root: str | Path | None = None,
                 opensource_root: str | Path | None = None):
        self.registry_root = Path(registry_root or config.KITS_REGISTRY_ROOT)
        self.manifests_root = Path(manifests_root or config.KITS_MANIFEST_ROOT)
        self.opensource_root = Path(opensource_root or config.OPENSOURCE_ROOT)
        self.own_systems = opensource_root is None   # what builds wrote themselves (systems_shelf.py)
        self.path = self.registry_root / "registry.json"

    def source_signature(self) -> str:
        """Cheap fingerprint of every manifest and CAPABILITY.txt on disk."""
        entries: list[str] = []
        if self.manifests_root.is_dir():
            for path in self.manifests_root.glob("*.json"):
                if path.name == "registry.json":
                    continue
                try:
                    entries.append(f"k|{path.name}|{path.stat().st_mtime_ns}")
                except OSError:
                    continue
        if self.opensource_root.is_dir():
            for directory in self.opensource_root.iterdir():
                capability_path = directory / "CAPABILITY.txt"
                try:
                    entries.append(
                        f"m|{directory.name}|{capability_path.stat().st_mtime_ns}")
                except OSError:
                    continue
        if self.own_systems:
            entries += [f"s|{path.parent.name}|{path.stat().st_mtime_ns}" for path in config.SYSTEMS_ROOT.glob("*/*/system.json")]
        entries.sort()
        return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()[:16]

    def refresh(self) -> dict:
        records: list[dict] = []
        if self.manifests_root.is_dir():
            for path in sorted(self.manifests_root.glob("*.json")):
                if path.name == "registry.json":
                    continue
                try:
                    records.append(_kit_from_manifest(path))
                except Exception:  # noqa: BLE001
                    continue
        if self.opensource_root.is_dir():
            for directory in sorted(self.opensource_root.iterdir()):
                if not directory.is_dir():
                    continue
                module = _module_from_dir(directory)
                if module:
                    records.append(module)

        if self.own_systems:
            records += systems_shelf.as_modules()

        by_root: dict[str, list[dict]] = {}
        for item in records:
            if not item.get("root"):
                continue
            root = str(Path(item["root"]).resolve()).lower()
            by_root.setdefault(root, []).append(item)
        for item in records:
            if not item.get("root"):
                continue
            root = str(Path(item["root"]).resolve()).lower()
            for linked in by_root.get(root, []):
                if linked is item:
                    continue
                if item["kind"] == "kit" and linked["kind"] == "module":
                    item["linked_module_id"] = linked["id"]
                if item["kind"] == "module" and linked["kind"] == "kit":
                    item["linked_kit_id"] = linked["id"]

        records.sort(key=lambda item: (item["kind"], item["name"].lower()))
        document = {
            "schema": SCHEMA,
            "generated_at": _utcnow(),
            "source_signature": self.source_signature(),
            "counts": {
                "kits": len([item for item in records if item["kind"] == "kit"]),
                "modules": len([item for item in records if item["kind"] == "module"]),
            },
            "items": records,
        }
        self.registry_root.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
        temporary.replace(self.path)
        return document

    def load(self) -> dict:
        if not self.path.is_file():
            return self.refresh()
        try:
            document = _read_json(self.path)
        except Exception:  # noqa: BLE001
            return self.refresh()
        if document.get("schema") != SCHEMA or not isinstance(document.get("items"), list):
            return self.refresh()
        # A module or kit added on disk after the last scan must show up
        # without a manual POST /api/kits/scan.
        if document.get("source_signature") != self.source_signature():
            return self.refresh()
        return document

    def list(self, *, kind: str | None = None, capability: str | None = None,
             engine: str | None = None) -> dict:
        document = self.load()
        items = document["items"]
        if kind:
            items = [item for item in items if item.get("kind") == kind]
        if capability:
            needle = capability.lower()
            items = [item for item in items
                     if needle in str(item.get("capability") or "").lower()]
        if engine:
            needle = engine.lower()
            items = [item for item in items
                     if needle in str(item.get("engine") or "").lower()]
        return {**document, "items": items,
                "counts": {"kits": len([i for i in items if i["kind"] == "kit"]),
                           "modules": len([i for i in items if i["kind"] == "module"])}}

    def get(self, item_id: str) -> dict:
        for item in self.load()["items"]:
            if item.get("id") == item_id:
                return item
        raise KeyError(item_id)