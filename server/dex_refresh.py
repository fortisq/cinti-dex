"""DEX refresh: manifests, registry, capabilities, and asset scan.

The downloader AI can add kits and asset packs between sessions. This module
detects new content under the watched roots, writes missing kit manifests for
Fab sample projects and OpenSource modules, refreshes the kit/module registry
and capability catalogue, and starts the normal DEX asset scan.

Run it manually through the API/Studio, or schedule:

    python C:/DEX/server/dex_refresh.py

Set ``DEX_REFRESH_INTERVAL`` in seconds to start the in-process watcher from
``app.py``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import capabilities
import config
import database
import kits
import scanner

SCHEMA = "cinti-dex.refresh/1"
STATE_PATH = Path(config.DB_DIR) / "dex-refresh.json"
DOC_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".webm"}
SKIP_DIRS = {"Binaries", "Intermediate", "Saved", "DerivedDataCache",
             ".git", "node_modules", "target"}
PLACEHOLDER = re.compile(r"placeholder|_temp\b|temp_|todo|wip", re.I)
LICENCE_NAMES = ("LICENSE", "LICENSE.txt", "LICENSE.md",
                 "LICENCE", "LICENCE.txt", "COPYING", "COPYING.txt")

_watch_thread: threading.Thread | None = None
_watch_interval = 0.0
_watch_stop = threading.Event()
_watch_lock = threading.Lock()


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (value or "").strip()).strip("_")
    return (cleaned or "kit")[:limit]


def _root_stats(root: Path, *, suffixes: tuple[str, ...] | None = None,
                names: tuple[str, ...] | None = None) -> dict:
    files = 0
    total = 0
    newest = 0.0
    if root.is_dir():
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if suffixes and path.suffix.lower() not in suffixes:
                continue
            if names and path.name not in names:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            files += 1
            total += stat.st_size
            newest = max(newest, stat.st_mtime)
    return {"root": str(root), "files": files, "bytes": total,
            "newest_mtime": round(newest, 3), "exists": root.is_dir()}


def snapshot() -> dict:
    registry = kits.KitRegistry()
    document = registry.load()
    module_count = len([item for item in document.get("items", [])
                        if item.get("kind") == "module"])
    kit_count = len([item for item in document.get("items", [])
                     if item.get("kind") == "kit"])
    catalogue = capabilities.build(registry)
    roots = {
        "kits": _root_stats(Path(config.KITS_MANIFEST_ROOT),
                            suffixes=(".json",)),
        "opensource": _root_stats(Path(config.OPENSOURCE_ROOT),
                                  names=("CAPABILITY.txt",)),
        "freeassets": _root_stats(Path(config.USB_ROOT) / "FreeAssets"),
        "itch": _root_stats(Path(config.USB_ROOT) / "itch"),
    }
    return {
        "schema": SCHEMA,
        "generated_at": _utcnow(),
        "roots": roots,
        "counts": {
            "kits": kit_count,
            "modules": module_count,
            "capabilities": catalogue["counts"]["capabilities"],
            "available": catalogue["counts"]["available"],
            "gaps": catalogue["counts"]["gaps"],
            "asset_files": sum(item["files"] for item in roots.values()),
            "asset_bytes": sum(item["bytes"] for item in roots.values()),
        },
        "last_scan": database.get_last_scan(),
    }


def _signature(document: dict) -> list:
    return [
        (name, item.get("files"), item.get("bytes"), item.get("newest_mtime"))
        for name, item in sorted((document.get("roots") or {}).items())
    ]


def _delta(before: dict, after: dict) -> dict:
    keys = ("kits", "modules", "capabilities", "available", "gaps",
            "asset_files", "asset_bytes")
    counts = {}
    for key in keys:
        counts[key] = int((after.get("counts") or {}).get(key) or 0) - int(
            (before.get("counts") or {}).get(key) or 0)
    roots = {}
    for name in sorted(set((before.get("roots") or {})) |
                       set((after.get("roots") or {}))):
        old = (before.get("roots") or {}).get(name) or {}
        new = (after.get("roots") or {}).get(name) or {}
        roots[name] = {
            "files": int(new.get("files") or 0) - int(old.get("files") or 0),
            "bytes": int(new.get("bytes") or 0) - int(old.get("bytes") or 0),
        }
    return {"counts": counts, "roots": roots}


# -- kit manifests ---------------------------------------------------------

def _walk(root: Path):
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        for name in sorted(files):
            yield Path(directory), name


def _tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for directory, name in _walk(root):
        path = directory / name
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        try:
            with path.open("rb") as handle:
                while True:
                    chunk = handle.read(1 << 20)
                    if not chunk:
                        break
                    digest.update(chunk)
        except OSError:
            digest.update(b"<unreadable>")
    return digest.hexdigest()


def _uproject(root: Path) -> tuple[str | None, str, list[str]]:
    for directory, name in _walk(root):
        if not name.endswith(".uproject"):
            continue
        path = directory / name
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:  # noqa: BLE001
            return None, path.relative_to(root).as_posix(), []
        plugins = [item.get("Name") for item in (data.get("Plugins") or [])
                   if item.get("Name")]
        return data.get("EngineAssociation"), path.relative_to(root).as_posix(), plugins
    return None, "", []


def _readme(root: Path) -> str:
    for name in ("README.md", "README.txt", "readme.md", "Readme.md"):
        path = root / name
        if path.is_file():
            try:
                return path.read_text(encoding="utf-8", errors="replace")[:4000]
            except OSError:
                return ""
    return ""


def _build_manifest(root: Path, name: str, engine: str, genre: str,
                    vendor: str, url: str, licence: list[str],
                    proof: list[str]) -> dict:
    files = 0
    total = 0
    extensions: Counter = Counter()
    top: Counter = Counter()
    maps = 0
    placeholders = 0
    previews: list[str] = []
    for directory, filename in _walk(root):
        path = directory / filename
        try:
            size = path.stat().st_size
        except OSError:
            continue
        files += 1
        total += size
        suffix = path.suffix.lower()
        extensions[suffix] += 1
        if suffix == ".umap":
            maps += 1
        relative = directory.relative_to(root)
        if str(relative) != ".":
            top[str(relative).split(os.sep)[0]] += 1
        if PLACEHOLDER.search(filename):
            placeholders += 1
        if suffix in DOC_EXT and re.search(r"preview|screenshot|thumb|cover|banner",
                                           filename, re.I):
            previews.append(path.relative_to(root).as_posix())
    association, project_file, plugins = _uproject(root)
    readme = _readme(root)
    return {
        "schema": kits.MANIFEST_SCHEMA,
        "name": name,
        "engine": engine,
        "engine_version": association or "",
        "genre_type": genre,
        "source": {"vendor": vendor, "url": url},
        "licence_files": licence,
        "entitlement_proof": proof,
        "size": {"bytes": total, "files": files, "gb": round(total / 1e9, 2)},
        "sha256": {
            "value": _tree_sha256(root),
            "method": ("sorted relative path + file bytes; "
                       "Binaries/Intermediate/Saved/.git excluded"),
        },
        "included_packages_plugins": {"project_file": project_file,
                                      "plugins": plugins},
        "feature_modules": [{"module": key, "files": value}
                            for key, value in top.most_common(8)],
        "asset_inventory": {
            "maps": maps,
            "by_extension": [{"ext": key or "(none)", "files": value}
                             for key, value in extensions.most_common(10)],
        },
        "placeholder_flags": {
            "placeholder_named_files": placeholders,
            "unverified": True,
            "note": "placeholder detection is filename-based only",
        },
        "build_run": readme[:1200],
        "known_issues": [],
        "previews": previews[:10],
        "generated_at": _utcnow(),
        "root": str(root),
    }


def _existing_roots() -> set[str]:
    roots: set[str] = set()
    manifest_root = Path(config.KITS_MANIFEST_ROOT)
    if not manifest_root.is_dir():
        return roots
    for path in manifest_root.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        root = str(data.get("root") or "").strip()
        if root:
            roots.add(str(Path(root).resolve()).lower())
    return roots


def _candidate_specs() -> list[dict]:
    specs: list[dict] = []
    fab_root = Path(config.USB_ROOT) / "Fab"
    if fab_root.is_dir():
        for title in sorted(fab_root.iterdir()):
            project = title / "unreal-engine"
            if not project.is_dir():
                continue
            if not any(name.endswith(".uproject") for _, name in _walk(project)):
                continue
            specs.append({
                "root": project,
                "name": title.name,
                "engine": "Unreal Engine",
                "genre": "unreal project / sample",
                "vendor": "Fab / Epic Games",
                "url": "https://www.fab.com/",
                "licence": [],
                "proof": [],
            })
    opensource_root = Path(config.OPENSOURCE_ROOT)
    if opensource_root.is_dir():
        for repo in sorted(opensource_root.iterdir()):
            capability_file = repo / "CAPABILITY.txt"
            if not repo.is_dir() or not capability_file.is_file():
                continue
            fields: dict[str, str] = {}
            for line in capability_file.read_text(encoding="utf-8",
                                                  errors="replace").splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    fields[key.strip().lower()] = value.strip()
            repository = fields.get("repository") or repo.name
            licence = [str((repo / name).resolve()).replace("\\", "/")
                       for name in LICENCE_NAMES if (repo / name).is_file()]
            specs.append({
                "root": repo,
                "name": repository.split("/")[-1],
                "engine": fields.get("engine") or "",
                "genre": fields.get("capability") or "",
                "vendor": "GitHub (open source)",
                "url": "https://github.com/" + repository,
                "licence": licence,
                "proof": [],
            })
    return specs


def generate_missing_manifests() -> dict:
    existing = _existing_roots()
    manifest_root = Path(config.KITS_MANIFEST_ROOT)
    manifest_root.mkdir(parents=True, exist_ok=True)
    created: list[dict] = []
    skipped: list[str] = []
    errors: list[dict] = []
    for spec in _candidate_specs():
        root = spec["root"]
        resolved = str(root.resolve()).lower()
        if resolved in existing:
            skipped.append(str(root))
            continue
        base = _slug(spec["name"])
        path = manifest_root / f"{base}.json"
        counter = 2
        while path.exists():
            path = manifest_root / f"{base}_{counter}.json"
            counter += 1
        try:
            manifest = _build_manifest(
                root, spec["name"], spec["engine"], spec["genre"],
                spec["vendor"], spec["url"], spec["licence"], spec["proof"])
            path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            created.append({"path": str(path), "name": spec["name"],
                            "root": str(root)})
            existing.add(resolved)
        except Exception as exc:  # noqa: BLE001
            errors.append({"root": str(root), "error": str(exc)})
    return {"created": created, "skipped": len(skipped), "errors": errors,
            "manifest_root": str(manifest_root)}


# -- refresh ---------------------------------------------------------------

def _read_state() -> dict | None:
    if not STATE_PATH.exists():
        return None
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _write_state(state: dict) -> dict:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    temporary.replace(STATE_PATH)
    return state


def status() -> dict:
    current = snapshot()
    return {**current, "last_refresh": _read_state(),
            "watcher": watcher_status()}


def run(*, generate: bool = True, scan: bool = True,
        trigger: str = "manual") -> dict:
    started = time.time()
    before = snapshot()
    manifests = generate_missing_manifests() if generate else {
        "created": [], "skipped": 0, "errors": []}
    registry = kits.KitRegistry().refresh()
    catalogue = capabilities.build()
    scan_started = False
    scan_error = ""
    if scan:
        try:
            scan_started = scanner.start_scan()
        except Exception as exc:  # noqa: BLE001
            scan_error = str(exc)
    after = snapshot()
    state = {
        "schema": SCHEMA,
        "started_at": _utcnow(),
        "finished_at": _utcnow(),
        "duration_seconds": round(time.time() - started, 2),
        "trigger": trigger,
        "manifests": manifests,
        "registry": registry.get("counts") or {},
        "capabilities": catalogue.get("counts") or {},
        "scan": {"started": scan_started, "error": scan_error},
        "before": before,
        "after": after,
        "delta": _delta(before, after),
        "signature": _signature(after),
        "note": ("The asset scan runs in the background; poll /api/scan/progress "
                 "for the final asset count."),
    }
    return _write_state(state)


def watcher_status() -> dict:
    return {"running": bool(_watch_thread and _watch_thread.is_alive()),
            "interval_seconds": int(_watch_interval or
                                    os.environ.get("DEX_REFRESH_INTERVAL") or 0),
            "state_path": str(STATE_PATH)}


def _watch_loop(interval: float) -> None:
    last = _signature(snapshot())
    while not _watch_stop.wait(interval):
        current = snapshot()
        signature = _signature(current)
        if signature == last:
            continue
        last = signature
        try:
            run(generate=True, scan=True, trigger="watcher")
        except Exception:  # noqa: BLE001
            continue


def start_watcher(interval_seconds: float | None = None) -> dict:
    global _watch_thread, _watch_interval
    interval = float(interval_seconds or os.environ.get("DEX_REFRESH_INTERVAL")
                     or 300)
    if interval < 10:
        interval = 10
    with _watch_lock:
        _watch_interval = interval
        if _watch_thread and _watch_thread.is_alive():
            return watcher_status()
        _watch_stop.clear()
        _watch_thread = threading.Thread(
            target=_watch_loop, args=(interval,), name="dex-refresh-watcher",
            daemon=True)
        _watch_thread.start()
    return watcher_status()


def stop_watcher() -> dict:
    global _watch_thread
    _watch_stop.set()
    thread = _watch_thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=2.0)
    _watch_thread = None
    return watcher_status()


if __name__ == "__main__":
    print(json.dumps(run(generate=True, scan=True, trigger="cli"),
                     indent=2, ensure_ascii=False))