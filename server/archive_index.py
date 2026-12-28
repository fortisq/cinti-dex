"""Deep pack-content index.

Lists the files INSIDE every zip/RAR (names + sizes only, no extraction) so the
portal can search for assets like "tree", "car" or "character" across all packs.
"""

from __future__ import annotations

import os
import re
import time
import zipfile
import threading
import subprocess
from datetime import datetime, timezone

from config import abs_path, friendly_name
import database

_IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tga", ".bmp", ".dds", ".psd", ".tif", ".tiff", ".exr", ".hdr"}
_AUDIO = {".wav", ".mp3", ".ogg", ".flac", ".aiff", ".aif", ".m4a", ".wma"}
_MODEL = {".fbx", ".obj", ".gltf", ".glb", ".blend", ".max", ".ma", ".mb", ".c4d"}
_UE = {".uasset", ".umap"}
_TEXT = {".txt", ".md", ".pdf", ".json", ".xml", ".csv", ".ini", ".cs", ".shader",
         ".mat", ".prefab", ".unity", ".asset", ".controller", ".anim", ".yaml", ".yml"}
_ARCHIVE = {".zip", ".rar", ".7z", ".unitypackage"}

_SKIP_PREFIXES = ("__MACOSX/", ".git/", ".svn/")
_SKIP_SUFFIXES = (".import", ".unwrap_cache", ".meta", ".ds_store", "thumbs.db")
_SKIP_NAMES = {".DS_Store", "Thumbs.db"}

_status = {
    "running": False,
    "total": 0,
    "done": 0,
    "members": 0,
    "skipped": 0,
    "current": "",
    "started": None,
    "finished": None,
    "error": None,
}
_status_lock = threading.Lock()


def get_status() -> dict:
    with _status_lock:
        return dict(_status)


def _skip_member(name: str) -> bool:
    n = name.replace("\\", "/")
    base = n.rsplit("/", 1)[-1]
    if not base or base in _SKIP_NAMES:
        return True
    low = n.lower()
    if any(low.startswith(p) for p in _SKIP_PREFIXES):
        return True
    if base.startswith("._"):
        return True
    if low.endswith(_SKIP_SUFFIXES):
        return True
    if "/__macosx/" in low:
        return True
    return False


def normalize_tokens(name: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    s = re.sub(r"[_\-.\\/]+", " ", s)
    s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
    s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return f" {s} " if s else ""


def member_category(name: str, ext: str) -> str:
    e = (ext or "").lower()
    low = (name or "").lower()
    norm = normalize_tokens(name)
    # Particle/VFX assets, regardless of file type
    if re.search(r"\b(particle|particles|niagara|cascade|vfx|fxs?|smoke|spark|sparks|"
                 r"explosion|explosions|muzzle|muzzleflash|trail|beam|shockwave|dust|"
                 r"ember|embers|flame|flames|fire|magic)\b", norm):
        return "fx"
    if e in _IMAGE:
        return "texture"
    if e in _AUDIO:
        return "audio"
    if e in _UE:
        return "unreal"
    if e in _MODEL:
        if "/anim" in low or "animation" in low or low.rsplit("/", 1)[-1].startswith("a_"):
            return "animation"
        return "3d"
    if e in _ARCHIVE:
        return "archive"
    if e in _TEXT:
        return "text"
    return "other"


def _list_zip_members(full: str):
    with zipfile.ZipFile(full) as zf:
        return [(i.filename, i.file_size) for i in zf.infolist() if not i.is_dir()]


def _list_rar_members(full: str):
    r = subprocess.run(["tar", "-tvf", str(full)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        return []
    pat = re.compile(r"^\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s+\w+\s+\d+\s+[\d:]+\s+(.*)$")
    out = []
    for line in r.stdout.splitlines():
        m = pat.match(line)
        if not m:
            continue
        name = m.group(2).strip()
        if not name or name.endswith("/"):
            continue
        out.append((name, int(m.group(1))))
    return out


def index_archives(force: bool = False) -> None:
    """Index members of all zip/RAR assets. Safe to re-run (skips unchanged)."""
    with _status_lock:
        if _status["running"]:
            return
        _status.update({
            "running": True, "total": 0, "done": 0, "members": 0, "skipped": 0,
            "current": "", "started": time.time(), "finished": None, "error": None,
        })

    conn = database.get_conn()
    try:
        conn.execute("PRAGMA synchronous=NORMAL")
        rows = conn.execute(
            "SELECT rel_path, file_ext, file_size, source, pack_name FROM assets "
            "WHERE is_missing=0 AND file_ext IN ('.zip','.rar') ORDER BY file_size ASC"
        ).fetchall()
        with _status_lock:
            _status["total"] = len(rows)

        for idx, r in enumerate(rows):
            rel = r["rel_path"]
            full = abs_path(rel)
            if not full.exists():
                continue
            st = full.stat()
            prev = conn.execute(
                "SELECT mtime_ns, size FROM archive_index_status WHERE archive_rel=?", (rel,)
            ).fetchone()
            if not force and prev and prev["mtime_ns"] == st.st_mtime_ns and prev["size"] == st.st_size:
                with _status_lock:
                    _status["skipped"] += 1
                    _status["done"] += 1
                continue

            kind = "rar" if (r["file_ext"] or "").lower() == ".rar" else "zip"
            try:
                members = _list_rar_members(str(full)) if kind == "rar" else _list_zip_members(str(full))
            except Exception:
                members = []

            records = []
            for name, size in members:
                if _skip_member(name):
                    continue
                clean = name.replace("\\", "/")
                ext = os.path.splitext(clean)[1].lower()
                records.append((
                    rel, kind, clean, ext, size, normalize_tokens(clean),
                    member_category(clean, ext), r["source"] or "", r["pack_name"] or "",
                ))

            conn.execute("DELETE FROM archive_members WHERE archive_rel=?", (rel,))
            for i in range(0, len(records), 1000):
                conn.executemany(
                    "INSERT INTO archive_members "
                    "(archive_rel, archive_kind, member_name, member_ext, member_size, tokens, category, source, pack_name) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    records[i:i + 1000],
                )
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO archive_index_status (archive_rel, mtime_ns, size, member_count, indexed_at) "
                "VALUES (?,?,?,?,?) ON CONFLICT(archive_rel) DO UPDATE SET "
                "mtime_ns=excluded.mtime_ns, size=excluded.size, "
                "member_count=excluded.member_count, indexed_at=excluded.indexed_at",
                (rel, st.st_mtime_ns, st.st_size, len(records), now),
            )
            with _status_lock:
                _status["members"] += len(records)
                _status["done"] += 1
                _status["current"] = rel
            if idx % 20 == 0:
                conn.commit()
    except Exception as e:
        with _status_lock:
            _status["error"] = str(e)
    finally:
        try:
            conn.commit()
        except Exception:
            pass
        conn.close()
        with _status_lock:
            _status["running"] = False
            _status["finished"] = time.time()
            _status["current"] = ""


def _split(val):
    if not val:
        return []
    return [v.strip() for v in val.split(",") if v.strip()]


_MEMBER_CACHE: dict = {}
_MEMBER_CACHE_TTL = 30.0
_MEMBER_CACHE_MAX = 96


def search_members(search: str, source=None, category=None, limit: int = 48, offset: int = 0) -> dict:
    terms = [t for t in re.split(r"[^\w]+", (search or "").lower()) if t]
    if not terms:
        return {"members": [], "total": 0, "offset": offset, "limit": limit}
    # The token LIKE scan touches ~670k rows. Cache recent queries so typing,
    # paging and revisiting a search stay responsive.
    cache_key = (search or "", source or "", category or "", limit, offset)
    now = time.time()
    hit = _MEMBER_CACHE.get(cache_key)
    if hit and now - hit[0] < _MEMBER_CACHE_TTL:
        return hit[1]
    clauses = []
    params = []
    for t in terms:
        pats = database.search_term_patterns(t)
        clauses.append("(" + " OR ".join(["tokens LIKE ? ESCAPE '\\'"] * len(pats)) + ")")
        params.extend(pats)
    srcs = _split(source)
    if srcs:
        clauses.append("source IN (" + ",".join("?" * len(srcs)) + ")")
        params.extend(srcs)
    cats = _split(category)
    if cats:
        clauses.append("category IN (" + ",".join("?" * len(cats)) + ")")
        params.extend(cats)
    where = " AND ".join(clauses)
    conn = database.get_conn()
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM archive_members WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT id, archive_rel, archive_kind, member_name, member_ext, member_size, "
            f"category, source, pack_name FROM archive_members WHERE {where} "
            f"ORDER BY member_name COLLATE NOCASE ASC LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
    finally:
        conn.close()
    members = []
    for r in rows:
        d = dict(r)
        d["friendly_name"] = friendly_name(d["member_name"].rsplit("/", 1)[-1])
        members.append(d)
    result = {"members": members, "total": total, "offset": offset, "limit": limit}
    if len(_MEMBER_CACHE) >= _MEMBER_CACHE_MAX:
        _MEMBER_CACHE.clear()
    _MEMBER_CACHE[cache_key] = (now, result)
    return result


def stats() -> dict:
    conn = database.get_conn()
    try:
        total = conn.execute("SELECT COUNT(*) FROM archive_members").fetchone()[0]
        archives = conn.execute("SELECT COUNT(*) FROM archive_index_status").fetchone()[0]
        available = conn.execute(
            "SELECT COUNT(*) FROM assets WHERE is_missing=0 AND file_ext IN ('.zip','.rar')"
        ).fetchone()[0]
    finally:
        conn.close()
    st = get_status()
    st.update({"indexed_members": total, "indexed_archives": archives, "available_archives": available})
    return st