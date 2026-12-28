import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from config import (
    SCAN_ROOTS,
    EXTENSION_MAP,
    IGNORE_NAMES,
    IGNORE_DIRS,
    rel_path,
)
import database


_TWO_D_RE = re.compile(r"(?<![a-z0-9])2d")
_GUI_RE = re.compile(r"(?<![a-z])gui(?![a-z])")
_ICON_RE = re.compile(r"icons?(?![a-z])")
_TOKEN_RES = {}


def _token_re(token):
    pattern = _TOKEN_RES.get(token)
    if pattern is None:
        pattern = re.compile(r"\b" + re.escape(token) + r"\b")
        _TOKEN_RES[token] = pattern
    return pattern


def _has_token(text, *tokens):
    if not text:
        return False
    return any(_token_re(token).search(text) for token in tokens)


def _contains(text, *needles):
    if not text:
        return False
    return any(needle in text for needle in needles)


def _looks_2d(text):
    if not text:
        return False
    # "2d" is usually a filename prefix ("2dcharacters.zip"), so no trailing \b.
    if _TWO_D_RE.search(text):
        return True
    return _has_token(text, "sprite", "sprites", "pixel art", "tileset", "tilesets", "tile set")


def _audio_intent(text):
    if _contains(text, "music") or _has_token(text, "soundtrack", "ost"):
        return "music"
    if _contains(text, "sfx") or _contains(text, "sound") or _has_token(text, "voice", "voices"):
        return "sfx"
    if _contains(text, "audio"):
        return "audio"
    return None


def _gui_intent(text):
    if not text:
        return None
    if (_GUI_RE.search(text)
            or _ICON_RE.search(text)
            or _contains(text, "cursor", "interface", "menu")
            or _has_token(text, "ui", "hud")):
        return "interface"
    return None


def _name_intent(text):
    """File-name language. Audio and GUI are explicit sub-types of a 2D pack."""
    if not text:
        return None
    if _contains(text, "vfx") or _has_token(text, "particle", "particles", "niagara",
                                            "cascade", "fx"):
        return "fx"
    audio = _audio_intent(text)
    if audio:
        return audio
    gui = _gui_intent(text)
    if gui:
        return gui
    if _looks_2d(text):
        return "2d"
    return _genre_intent(text)


def _pack_intent(text):
    """Pack-level language. A 2D bundle stays 2D for silent archive names."""
    if not text:
        return None
    if _contains(text, "vfx") or _has_token(text, "particle", "particles", "niagara",
                                            "cascade", "fx"):
        return "fx"
    if _looks_2d(text):
        return "2d"
    gui = _gui_intent(text)
    if gui:
        return gui
    audio = _audio_intent(text)
    if audio:
        return audio
    return _genre_intent(text)


def _genre_intent(text):
    if _has_token(text, "animation", "animations", "mocap"):
        return "animation"
    if _has_token(text, "rig", "rigs", "rigging"):
        return "rigging"
    if _has_token(text, "texture", "textures", "material", "materials"):
        return "texture"
    if _has_token(text, "polygon", "simple", "sidekick", "isometric", "environment",
                  "biome", "kit", "modular", "props", "character", "characters",
                  "creature", "creatures", "weapon", "weapons", "building", "buildings",
                  "3d"):
        return "3d"
    return None


def categorize(ext, pack_name="", file_name="", source=""):
    """Determine an asset category.

    File-name language wins, then specific extensions, then pack/source language
    (vendor fallback last). This keeps 2D/GUI/audio bundles out of "3d" even when
    their archive files have generic extensions.
    """
    ext = (ext or "").lower()
    name_text = (file_name or "").lower()
    pack_text = f"{pack_name or ''} {source or ''}".lower()

    if ext in (".uasset", ".umap"):
        # Unreal content naming conventions: T_/M_/MI_ textures/materials,
        # SM_/SK_ meshes, and L_ levels.
        if name_text.startswith(("t_", "m_", "mi_")):
            return "texture"
        if name_text.startswith(("sm_", "sk_", "l_")):
            return "3d"

    intent = _name_intent(name_text)
    if intent:
        return intent

    base = EXTENSION_MAP.get(ext, "other")
    if base not in ("other", "archive"):
        return base

    intent = _pack_intent(pack_text)
    if intent:
        return intent

    if source and source.lower() in ("leartes", "synty"):
        return "3d"

    return base


def extract_source_and_pack(rel):
    parts = Path(rel).parts
    if len(parts) >= 3:
        return parts[0], parts[1]  # source = first folder, pack = second folder
    elif len(parts) == 2:
        return parts[0], parts[1]
    return "", ""


def _utcnow():
    return datetime.now(timezone.utc).isoformat()


_progress_lock = threading.Lock()
_progress = {
    "running": False,
    "phase": "idle",
    "started_at": None,
    "finished_at": None,
    "files_seen": 0,
    "processed": 0,
    "total": 0,
    "elapsed_seconds": 0.0,
    "result": None,
    "error": None,
}


def get_progress() -> dict:
    with _progress_lock:
        return dict(_progress)


def _update_progress(**values) -> None:
    with _progress_lock:
        _progress.update(values)


def start_scan() -> bool:
    """Start a scan in a background thread. False when one is already running."""
    with _progress_lock:
        if _progress["running"]:
            return False
        _progress.update({
            "running": True,
            "phase": "starting",
            "started_at": _utcnow(),
            "finished_at": None,
            "files_seen": 0,
            "processed": 0,
            "total": 0,
            "elapsed_seconds": 0.0,
            "result": None,
            "error": None,
        })
    thread = threading.Thread(target=_run_scan, name="dex-scan", daemon=True)
    thread.start()
    return True


def _run_scan() -> None:
    started = time.time()

    def report(update):
        payload = dict(update)
        payload["elapsed_seconds"] = round(time.time() - started, 1)
        _update_progress(**payload)

    try:
        result = scan_assets(progress=report)
        _update_progress(
            running=False,
            phase="done",
            finished_at=_utcnow(),
            elapsed_seconds=round(time.time() - started, 1),
            result=result,
        )
    except Exception as exc:  # noqa: BLE001
        _update_progress(
            running=False,
            phase="error",
            finished_at=_utcnow(),
            elapsed_seconds=round(time.time() - started, 1),
            error=str(exc),
        )


def scan_assets(progress=None):
    def report(phase, **values):
        if progress is not None:
            progress({"phase": phase, **values})

    disk_files = {}
    files_seen = 0

    report("walking", files_seen=0)
    for scan_root in SCAN_ROOTS:
        if not scan_root.exists():
            continue
        for root, dirs, files in os.walk(scan_root):
            # Filter ignored directories in-place
            dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
            # Also skip hidden/system dirs
            dirs[:] = [d for d in dirs if not d.startswith("$")]

            for fname in files:
                if fname in IGNORE_NAMES:
                    continue
                ext = os.path.splitext(fname)[1].lower()
                if ext in {".lnk", ".ini", ".db", ".sys", ".part"}:
                    continue
                abs_path = os.path.join(root, fname)
                try:
                    rel = rel_path(abs_path)
                except ValueError:
                    continue
                # Don't index files inside the DEX folder itself
                if rel.startswith("DEX/"):
                    continue
                disk_files[rel] = abs_path
                files_seen += 1
                if files_seen % 500 == 0:
                    report("walking", files_seen=files_seen)

    report("walking", files_seen=files_seen, total=len(disk_files))
    report("reading-index", files_seen=files_seen, total=len(disk_files))

    import sqlite3

    conn = sqlite3.connect(str(database.DB_PATH))
    conn.row_factory = sqlite3.Row
    indexed_rows = conn.execute(
        "SELECT rel_path, file_size, category FROM assets"
    ).fetchall()
    conn.close()

    indexed_paths = {r["rel_path"]: r for r in indexed_rows}

    to_write = []
    files_new = 0
    files_updated = 0
    files_recategorized = 0
    processed = 0
    total = len(disk_files)

    report("indexing", files_seen=files_seen, processed=0, total=total)
    for rel, abs_path in disk_files.items():
        processed += 1
        try:
            file_size = os.stat(abs_path).st_size
        except OSError:
            continue

        existing = indexed_paths.get(rel)
        file_name = os.path.basename(abs_path)
        ext = os.path.splitext(abs_path)[1].lower()
        source, pack_name = extract_source_and_pack(rel)
        category = categorize(ext, pack_name, file_name, source)

        if existing is not None and existing["file_size"] == file_size:
            if existing["category"] == category:
                if processed % 1000 == 0:
                    report("indexing", files_seen=files_seen,
                           processed=processed, total=total,
                           files_new=files_new, files_updated=files_updated,
                           files_recategorized=files_recategorized)
                continue
            # Same bytes, better label: rewrite the row so classifier fixes land.
            to_write.append({
                "rel_path": rel,
                "file_name": file_name,
                "category": category,
                "source": source,
                "pack_name": pack_name,
                "file_size": file_size,
                "file_ext": ext,
            })
            files_recategorized += 1
        else:
            to_write.append({
                "rel_path": rel,
                "file_name": file_name,
                "category": category,
                "source": source,
                "pack_name": pack_name,
                "file_size": file_size,
                "file_ext": ext,
            })
            if existing is None:
                files_new += 1
            else:
                files_updated += 1

        if processed % 500 == 0:
            report("indexing", files_seen=files_seen, processed=processed,
                   total=total, files_new=files_new,
                   files_updated=files_updated,
                   files_recategorized=files_recategorized)

    if to_write:
        report("writing", processed=processed, total=total,
               files_new=files_new, files_updated=files_updated,
               files_recategorized=files_recategorized)
        database.upsert_assets_bulk(to_write)

    on_disk = set(disk_files.keys())
    missing_paths = [p for p in indexed_paths if p not in on_disk]
    files_removed = database.mark_missing(missing_paths) if missing_paths else 0

    scan_id = database.record_scan(
        files_found=len(disk_files),
        files_new=files_new,
        files_updated=files_updated,
        files_removed=files_removed,
        status="success",
        notes="",
    )

    result = {
        "scan_id": scan_id,
        "files_found": len(disk_files),
        "files_new": files_new,
        "files_updated": files_updated,
        "files_recategorized": files_recategorized,
        "files_removed": files_removed,
        "status": "success",
    }
    report("done", processed=processed, total=total, files_seen=files_seen,
           files_new=files_new, files_updated=files_updated,
           files_recategorized=files_recategorized,
           files_removed=files_removed, result=result)
    return result


if __name__ == "__main__":
    database.init_db()
    result = scan_assets()
    print(result)
