"""
Cinti DEX — Database layer (SQLite)
Single portable database file on the USB drive.
"""

import sqlite3
import json
import os
import re
from pathlib import Path
from datetime import datetime, timezone

from config import DB_PATH


# Schema for the game-template subsystem (blueprints, revisions, audits).
# Kept separate from the asset catalog so it can be initialised lazily.
GAME_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS game_projects (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    engine         TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'draft',
    directory      TEXT NOT NULL,
    template_id    TEXT,
    template_version TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS blueprint_revisions (
    project_id      TEXT NOT NULL REFERENCES game_projects(id) ON DELETE CASCADE,
    revision        INTEGER NOT NULL,
    parent_revision INTEGER,
    status          TEXT NOT NULL DEFAULT 'draft',
    sha256          TEXT NOT NULL,
    path            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    approved_at     TEXT,
    approved_by     TEXT,
    PRIMARY KEY (project_id, revision)
);

CREATE TABLE IF NOT EXISTS completeness_audits (
    audit_id       TEXT PRIMARY KEY,
    project_id     TEXT NOT NULL REFERENCES game_projects(id) ON DELETE CASCADE,
    revision       INTEGER NOT NULL,
    status         TEXT NOT NULL,
    gate_generate  INTEGER NOT NULL DEFAULT 0,
    gate_publish   INTEGER NOT NULL DEFAULT 0,
    path           TEXT NOT NULL,
    generated_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_game_revisions_project ON blueprint_revisions(project_id, revision);
CREATE INDEX IF NOT EXISTS idx_game_audits_project ON completeness_audits(project_id, revision);

-- Per-project skill pin/ignore preferences for the vendored skill router.
CREATE TABLE IF NOT EXISTS project_skill_preferences (
    project_id    TEXT PRIMARY KEY REFERENCES game_projects(id) ON DELETE CASCADE,
    pinned_json   TEXT NOT NULL DEFAULT '[]',
    ignored_json  TEXT NOT NULL DEFAULT '[]',
    updated_at    TEXT NOT NULL,
    updated_by    TEXT NOT NULL DEFAULT ''
);

-- Provider registry, routing, and the spend ledger (Phase 2)
CREATE TABLE IF NOT EXISTS provider_registry (
    provider       TEXT PRIMARY KEY,
    label          TEXT NOT NULL,
    base_url       TEXT NOT NULL,
    key_ciphertext TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_routes (
    role          TEXT PRIMARY KEY,
    provider      TEXT NOT NULL,
    model         TEXT NOT NULL,
    mode          TEXT NOT NULL,
    approved      INTEGER NOT NULL DEFAULT 1,
    fallback_json TEXT NOT NULL DEFAULT '[]',
    updated_at    TEXT NOT NULL,
    options_json  TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS spend_ledger (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id     TEXT NOT NULL,
    job_id         TEXT NOT NULL,
    role           TEXT NOT NULL,
    provider       TEXT NOT NULL,
    model          TEXT NOT NULL,
    category       TEXT NOT NULL,
    estimated_cost REAL NOT NULL DEFAULT 0,
    actual_cost    REAL,
    status         TEXT NOT NULL DEFAULT 'reserved',
    note           TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    UNIQUE(project_id, job_id)
);

CREATE INDEX IF NOT EXISTS idx_spend_project ON spend_ledger(project_id, status);
CREATE INDEX IF NOT EXISTS idx_spend_category ON spend_ledger(project_id, category);

-- Generated assets: source -> review -> approved -> catalogued
CREATE TABLE IF NOT EXISTS generated_assets (
    project_id       TEXT NOT NULL REFERENCES game_projects(id) ON DELETE CASCADE,
    asset_id         TEXT NOT NULL,
    version          INTEGER NOT NULL,
    name             TEXT NOT NULL,
    description      TEXT NOT NULL DEFAULT '',
    category         TEXT NOT NULL DEFAULT 'other',
    kind             TEXT NOT NULL DEFAULT '',
    ext              TEXT NOT NULL DEFAULT '',
    source_path      TEXT NOT NULL,
    final_path       TEXT,
    preview_path     TEXT,
    catalog_path     TEXT,
    provider         TEXT NOT NULL DEFAULT '',
    model            TEXT NOT NULL DEFAULT '',
    prompt           TEXT NOT NULL DEFAULT '',
    seed             TEXT NOT NULL DEFAULT '',
    pipeline         TEXT NOT NULL DEFAULT '',
    tool             TEXT NOT NULL DEFAULT '',
    licence_id       TEXT NOT NULL,
    rights_note      TEXT NOT NULL DEFAULT '',
    hash             TEXT NOT NULL,
    perceptual_hash  TEXT NOT NULL DEFAULT '',
    width            INTEGER,
    height           INTEGER,
    poly_count       INTEGER,
    duration         REAL,
    status           TEXT NOT NULL DEFAULT 'pending',
    tags_json        TEXT NOT NULL DEFAULT '[]',
    skills_json      TEXT NOT NULL DEFAULT '[]',
    engine_import_json TEXT NOT NULL DEFAULT '{}',
    raw              INTEGER NOT NULL DEFAULT 0,
    normalised_path  TEXT NOT NULL DEFAULT '',
    normalisation_json TEXT NOT NULL DEFAULT '{}',
    milestone_id     TEXT NOT NULL DEFAULT '',
    feature_id       TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    approved_by      TEXT,
    approved_at      TEXT,
    rejected_by      TEXT,
    rejected_at      TEXT,
    reject_reason    TEXT NOT NULL DEFAULT '',
    placeholder      INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (project_id, asset_id, version)
);

CREATE INDEX IF NOT EXISTS idx_generated_project ON generated_assets(project_id, status);
CREATE INDEX IF NOT EXISTS idx_generated_status ON generated_assets(status);
CREATE INDEX IF NOT EXISTS idx_generated_hash ON generated_assets(project_id, hash);

-- Approved template lifecycle and immutable published versions
CREATE TABLE IF NOT EXISTS templates (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    engine          TEXT NOT NULL DEFAULT '',
    genre           TEXT NOT NULL DEFAULT '',
    style           TEXT NOT NULL DEFAULT '',
    summary         TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'candidate',
    owner           TEXT NOT NULL DEFAULT '',
    project_id      TEXT NOT NULL,
    current_version TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS template_versions (
    template_id        TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    version            TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'candidate',
    project_id         TEXT NOT NULL,
    blueprint_revision INTEGER NOT NULL,
    manifest_path      TEXT NOT NULL,
    kit_path           TEXT NOT NULL,
    kit_sha256         TEXT NOT NULL,
    kit_bytes          INTEGER NOT NULL DEFAULT 0,
    preview_path       TEXT,
    changelog_path     TEXT,
    created_at         TEXT NOT NULL,
    approved_at        TEXT,
    approved_by        TEXT,
    published_at       TEXT,
    published_by       TEXT,
    PRIMARY KEY (template_id, version)
);

CREATE INDEX IF NOT EXISTS idx_templates_status ON templates(status, updated_at);
CREATE INDEX IF NOT EXISTS idx_template_versions ON template_versions(template_id, version);

-- AI design briefs (skill-routed, provider-generated)
CREATE TABLE IF NOT EXISTS design_briefs (
    id               TEXT PRIMARY KEY,
    project_id       TEXT NOT NULL,
    revision         INTEGER NOT NULL,
    query            TEXT NOT NULL,
    skill_ids_json   TEXT NOT NULL DEFAULT '[]',
    provider         TEXT,
    model            TEXT,
    brief_md         TEXT NOT NULL,
    prompt_chars     INTEGER NOT NULL DEFAULT 0,
    context_chars    INTEGER NOT NULL DEFAULT 0,
    usage_json       TEXT NOT NULL DEFAULT '{}',
    cost_usd         REAL NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_design_briefs_project
    ON design_briefs(project_id, revision, created_at);

-- Pre-build plans: engine choice, template, scope, risks, approval
CREATE TABLE IF NOT EXISTS plan_room_plans (
    id           TEXT PRIMARY KEY,
    project_id   TEXT NOT NULL,
    revision     INTEGER NOT NULL,
    intent       TEXT NOT NULL,
    engine       TEXT,
    status       TEXT NOT NULL DEFAULT 'draft',
    source       TEXT NOT NULL DEFAULT 'local',
    provider     TEXT,
    model        TEXT,
    plan_json    TEXT NOT NULL,
    cost_usd     REAL NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    approved_at  TEXT,
    approved_by  TEXT,
    applied_revision INTEGER,
    applied_at   TEXT,
    applied_by   TEXT
);

CREATE INDEX IF NOT EXISTS idx_plan_room_project
    ON plan_room_plans(project_id, created_at);

-- Releases, gates, and final reports
CREATE TABLE IF NOT EXISTS releases (
    project_id         TEXT NOT NULL,
    version            TEXT NOT NULL,
    release_id         TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'draft',
    platforms_json     TEXT NOT NULL DEFAULT '[]',
    artifacts_json     TEXT NOT NULL DEFAULT '[]',
    media_json         TEXT NOT NULL DEFAULT '[]',
    known_issues_json  TEXT NOT NULL DEFAULT '[]',
    system_requirements TEXT NOT NULL DEFAULT '',
    release_notes      TEXT NOT NULL DEFAULT '',
    release_notes_path TEXT,
    checksums_path     TEXT,
    report_id          TEXT,
    report_html        TEXT,
    report_pdf         TEXT,
    gate_status        TEXT,
    gate_path          TEXT,
    published_at       TEXT,
    published_by       TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    PRIMARY KEY (project_id, version)
);

CREATE TABLE IF NOT EXISTS release_reports (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL,
    release_version TEXT NOT NULL,
    html_path       TEXT NOT NULL,
    pdf_path        TEXT NOT NULL,
    stats_path      TEXT NOT NULL,
    media_path      TEXT NOT NULL,
    generated_at    TEXT NOT NULL,
    UNIQUE(project_id, release_version)
);

CREATE INDEX IF NOT EXISTS idx_releases_project ON releases(project_id, status);
CREATE INDEX IF NOT EXISTS idx_release_reports_project ON release_reports(project_id, release_version);
"""


def get_conn(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection to the SQLite database."""
    path = Path(db_path) if db_path is not None else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _migrate_game_schema(conn) -> None:
    """One idempotent migration path for every game-table entry point."""
    release_cols = [r[1] for r in conn.execute("PRAGMA table_info(releases)").fetchall()]
    if "published_by" not in release_cols:
        conn.execute("ALTER TABLE releases ADD COLUMN published_by TEXT")
    generated_cols = [r[1] for r in conn.execute("PRAGMA table_info(generated_assets)").fetchall()]
    if "skills_json" not in generated_cols:
        conn.execute("ALTER TABLE generated_assets ADD COLUMN skills_json TEXT NOT NULL DEFAULT '[]'")
    route_cols = [r[1] for r in conn.execute("PRAGMA table_info(provider_routes)").fetchall()]
    if "options_json" not in route_cols:
        conn.execute("ALTER TABLE provider_routes ADD COLUMN options_json TEXT NOT NULL DEFAULT '{}'")
    plan_cols = [r[1] for r in conn.execute("PRAGMA table_info(plan_room_plans)").fetchall()]
    for column in ("applied_revision", "applied_at", "applied_by"):
        if column not in plan_cols:
            conn.execute(f"ALTER TABLE plan_room_plans ADD COLUMN {column}")


def init_db() -> None:
    """Create tables if they don't exist."""
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS assets (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                rel_path       TEXT NOT NULL UNIQUE,
                file_name      TEXT NOT NULL,
                category       TEXT NOT NULL DEFAULT 'other',
                source         TEXT NOT NULL DEFAULT '',
                pack_name      TEXT NOT NULL DEFAULT '',
                file_size      INTEGER NOT NULL DEFAULT 0,
                file_ext       TEXT NOT NULL DEFAULT '',
                date_added     TEXT NOT NULL,
                date_scanned   TEXT NOT NULL,
                license        TEXT DEFAULT '',
                tags           TEXT DEFAULT '',
                notes          TEXT DEFAULT '',
                engine         TEXT DEFAULT '',
                preview_path   TEXT DEFAULT '',
                custom_fields  TEXT DEFAULT '{}',
                is_manual      INTEGER NOT NULL DEFAULT 0,
                is_missing     INTEGER NOT NULL DEFAULT 0,
                search_text    TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS scans (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_date      TEXT NOT NULL,
                files_found    INTEGER NOT NULL DEFAULT 0,
                files_new      INTEGER NOT NULL DEFAULT 0,
                files_updated  INTEGER NOT NULL DEFAULT 0,
                files_removed  INTEGER NOT NULL DEFAULT 0,
                status         TEXT NOT NULL DEFAULT 'success',
                notes          TEXT DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_assets_rel_path ON assets(rel_path);
            CREATE INDEX IF NOT EXISTS idx_assets_category ON assets(category);
            CREATE INDEX IF NOT EXISTS idx_assets_source ON assets(source);
            CREATE INDEX IF NOT EXISTS idx_assets_pack ON assets(pack_name);
            CREATE INDEX IF NOT EXISTS idx_assets_missing ON assets(is_missing);

            -- Files contained inside packs/archives (deep search index)
            CREATE TABLE IF NOT EXISTS archive_members (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                archive_rel   TEXT NOT NULL,
                archive_kind  TEXT NOT NULL,
                member_name   TEXT NOT NULL,
                member_ext    TEXT NOT NULL DEFAULT '',
                member_size   INTEGER NOT NULL DEFAULT 0,
                tokens        TEXT NOT NULL DEFAULT '',
                category      TEXT NOT NULL DEFAULT 'other',
                source        TEXT NOT NULL DEFAULT '',
                pack_name     TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_members_archive ON archive_members(archive_rel);
            CREATE INDEX IF NOT EXISTS idx_members_category ON archive_members(category);
            CREATE INDEX IF NOT EXISTS idx_members_source ON archive_members(source);
            CREATE INDEX IF NOT EXISTS idx_members_pack ON archive_members(pack_name);

            CREATE TABLE IF NOT EXISTS archive_index_status (
                archive_rel   TEXT PRIMARY KEY,
                mtime_ns      INTEGER NOT NULL,
                size          INTEGER NOT NULL,
                member_count  INTEGER NOT NULL,
                indexed_at    TEXT NOT NULL
            );
            """
        )
        conn.executescript(GAME_SCHEMA_SQL)
        _migrate_game_schema(conn)
        # Migration for catalogs created before whole-word search
        cols = [r[1] for r in conn.execute("PRAGMA table_info(assets)").fetchall()]
        if "search_text" not in cols:
            conn.execute("ALTER TABLE assets ADD COLUMN search_text TEXT NOT NULL DEFAULT ''")
        # Backfill any rows that don't have normalized search text yet
        rows = conn.execute(
            "SELECT id, rel_path, file_name, pack_name, source, tags, notes "
            "FROM assets WHERE search_text = ''"
        ).fetchall()
        for r in rows:
            conn.execute(
                "UPDATE assets SET search_text = ? WHERE id = ?",
                (normalize_search_text(r["file_name"], r["pack_name"],
                                       r["tags"], r["notes"]), r["id"]),
            )
        conn.commit()
    finally:
        conn.close()


def asset_row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["custom_fields"] = json.loads(d.get("custom_fields") or "{}")
    except (json.JSONDecodeError, TypeError):
        d["custom_fields"] = {}
    return d


# ---------- Asset CRUD ----------

def upsert_asset(
    rel_path: str,
    file_name: str,
    category: str,
    source: str,
    pack_name: str,
    file_size: int,
    file_ext: str,
    is_manual: int = 0,
    custom_fields: dict | None = None,
) -> int:
    """Insert or update an asset atomically. Returns the asset id."""
    now = datetime.now(timezone.utc).isoformat()
    cf_json = json.dumps(custom_fields or {})
    stext = normalize_search_text(file_name, pack_name)
    conn = get_conn()
    try:
        cur = conn.execute(
            """
            INSERT INTO assets
            (rel_path, file_name, category, source, pack_name, file_size,
             file_ext, date_added, date_scanned, custom_fields, is_manual,
             is_missing, search_text)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            ON CONFLICT(rel_path) DO UPDATE SET
                file_name = excluded.file_name,
                category = excluded.category,
                source = excluded.source,
                pack_name = excluded.pack_name,
                file_size = excluded.file_size,
                file_ext = excluded.file_ext,
                date_scanned = excluded.date_scanned,
                custom_fields = excluded.custom_fields,
                is_manual = excluded.is_manual,
                is_missing = 0,
                search_text = excluded.search_text
            """,
            (
                rel_path,
                file_name,
                category,
                source,
                pack_name,
                file_size,
                file_ext,
                now,
                now,
                cf_json,
                is_manual,
                stext,
            ),
        )
        return cur.lastrowid
    finally:
        conn.commit()
        conn.close()


def upsert_assets_bulk(records: list[dict], chunk_size: int = 1000) -> int:
    """Insert or update many assets in one connection.

    Each record needs ``rel_path``, ``file_name``, ``category``, ``source``,
    ``pack_name``, ``file_size`` and ``file_ext``. Returns the row count.
    """
    if not records:
        return 0
    now = datetime.now(timezone.utc).isoformat()
    payload = [
        (
            record["rel_path"],
            record["file_name"],
            record["category"],
            record["source"],
            record["pack_name"],
            record["file_size"],
            record["file_ext"],
            now,
            now,
            json.dumps(record.get("custom_fields") or {}),
            int(record.get("is_manual") or 0),
            normalize_search_text(record["file_name"], record["pack_name"]),
        )
        for record in records
    ]
    conn = get_conn()
    try:
        for start in range(0, len(payload), chunk_size):
            conn.executemany(
                """
                INSERT INTO assets
                (rel_path, file_name, category, source, pack_name, file_size,
                 file_ext, date_added, date_scanned, custom_fields, is_manual,
                 is_missing, search_text)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(rel_path) DO UPDATE SET
                    file_name = excluded.file_name,
                    category = excluded.category,
                    source = excluded.source,
                    pack_name = excluded.pack_name,
                    file_size = excluded.file_size,
                    file_ext = excluded.file_ext,
                    date_scanned = excluded.date_scanned,
                    custom_fields = excluded.custom_fields,
                    is_manual = excluded.is_manual,
                    is_missing = 0,
                    search_text = excluded.search_text
                """,
                payload[start:start + chunk_size],
            )
        conn.commit()
        return len(payload)
    finally:
        conn.close()


def mark_missing(rel_paths: list[str]) -> int:
    """Mark assets as missing (no longer on disk). Returns count."""
    if not rel_paths:
        return 0
    conn = get_conn()
    try:
        total = 0
        for start in range(0, len(rel_paths), 500):
            chunk = rel_paths[start:start + 500]
            placeholders = ",".join("?" for _ in chunk)
            cur = conn.execute(
                f"UPDATE assets SET is_missing = 1 WHERE rel_path IN ({placeholders})",
                chunk,
            )
            total += cur.rowcount
        conn.commit()
        return total
    finally:
        conn.close()


def clear_missing() -> int:
    """Clear missing flags (assets found again). Returns count."""
    conn = get_conn()
    try:
        cur = conn.execute("UPDATE assets SET is_missing = 0 WHERE is_missing = 1")
        return cur.rowcount
    finally:
        conn.commit()
        conn.close()


def _split_filter(val: str | None) -> list[str]:
    """Split a comma-separated filter value into a clean list."""
    if not val:
        return []
    return [v.strip() for v in val.split(",") if v.strip()]


def normalize_search_text(*parts) -> str:
    """Normalize a name into spaced lowercase tokens (SM_Tree01 -> ' sm tree 01 ')."""
    raw = " ".join(str(p or "") for p in parts)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw)
    s = re.sub(r"[_\-.\\/]+", " ", s)
    s = re.sub(r"([A-Za-z])(\d)", r"\1 \2", s)
    s = re.sub(r"(\d)([A-Za-z])", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return f" {s} " if s else ""


def search_term_patterns(term: str) -> list[str]:
    """Exact word plus simple plural forms, for normalized spaced tokens."""
    esc = term.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pats = [f"% {esc} %"]
    if term.endswith("s"):
        pats.append(f"% {esc}es %")
    else:
        pats.extend([f"% {esc}s %", f"% {esc}es %"])
    return pats


def _search_clause(search: str | None, params: list) -> str:
    """Exact-word (plus plural) search over the normalized search_text column."""
    terms = [t for t in re.split(r"[^\w]+", (search or "").lower()) if t]
    if not terms:
        return ""
    parts = []
    for t in terms:
        pats = search_term_patterns(t)
        parts.append("(" + " OR ".join(["search_text LIKE ? ESCAPE '\\'"] * len(pats)) + ")")
        params.extend(pats)
    return " AND (" + " AND ".join(parts) + ")"


def list_assets(
    category: str | None = None,
    source: str | None = None,
    pack: str | None = None,
    search: str | None = None,
    include_missing: bool = False,
    sort_by: str = "file_name",
    sort_dir: str = "asc",
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    conn = get_conn()
    try:
        query = "SELECT * FROM assets WHERE 1=1"
        params: list = []

        if not include_missing:
            query += " AND is_missing = 0"

        cats = _split_filter(category)
        if cats:
            query += " AND category IN (" + ",".join("?" for _ in cats) + ")"
            params.extend(cats)

        srcs = _split_filter(source)
        if srcs:
            query += " AND source IN (" + ",".join("?" for _ in srcs) + ")"
            params.extend(srcs)

        if pack:
            query += " AND pack_name = ?"
            params.append(pack)

        if search:
            clause = _search_clause(search, params)
            if clause:
                query += clause

        # Validate sort column to prevent SQL injection
        valid_sort_cols = {"file_name", "category", "source", "pack_name", "file_size", "date_added", "file_ext"}
        if sort_by not in valid_sort_cols:
            sort_by = "file_name"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "asc"

        query += f" ORDER BY {sort_by} {sort_dir} LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(query, params).fetchall()
        return [asset_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def count_assets(
    category: str | None = None,
    source: str | None = None,
    pack: str | None = None,
    search: str | None = None,
    include_missing: bool = False,
) -> int:
    conn = get_conn()
    try:
        query = "SELECT COUNT(*) FROM assets WHERE 1=1"
        params: list = []

        if not include_missing:
            query += " AND is_missing = 0"

        cats = _split_filter(category)
        if cats:
            query += " AND category IN (" + ",".join("?" for _ in cats) + ")"
            params.extend(cats)

        srcs = _split_filter(source)
        if srcs:
            query += " AND source IN (" + ",".join("?" for _ in srcs) + ")"
            params.extend(srcs)

        if pack:
            query += " AND pack_name = ?"
            params.append(pack)

        if search:
            clause = _search_clause(search, params)
            if clause:
                query += clause

        row = conn.execute(query, params).fetchone()
        return row[0]
    finally:
        conn.close()


IMAGE_EXTS_SQL = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".psd", ".tif", ".tiff", ".exr", ".hdr", ".dds")
AUDIO_EXTS_SQL = (".wav", ".mp3", ".ogg", ".flac", ".aiff", ".aif", ".m4a", ".wma")
MEDIA_EXTS_SQL = (IMAGE_EXTS_SQL + AUDIO_EXTS_SQL + (
    ".zip", ".rar", ".7z", ".unitypackage", ".fbx", ".obj", ".gltf", ".glb",
    ".uasset", ".umap", ".blend", ".max", ".ma", ".mb", ".c4d", ".abc",
))


def list_packs(
    source: str | None = None,
    category: str | None = None,
    search: str | None = None,
    sort_by: str = "pack_name",
    sort_dir: str = "asc",
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """Return packs (one entry per source+pack_name) with counts and a hero image.

    This powers the top-level "Packs" browse view so each pack appears ONCE
    instead of one card per file.
    """
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT source, pack_name, rel_path, file_name, file_ext, category, file_size FROM assets WHERE is_missing = 0"
        ).fetchall()
    finally:
        conn.close()

    srcs = _split_filter(source)
    cats = _split_filter(category)
    search_l = (search or "").strip().lower()

    img_ext_set = set(IMAGE_EXTS_SQL)
    audio_ext_set = set(AUDIO_EXTS_SQL)
    media_ext_set = set(MEDIA_EXTS_SQL)

    packs = {}
    for r in rows:
        src = r["source"] or ""
        pack = r["pack_name"] or ""
        key = (src, pack)
        entry = packs.get(key)
        if entry is None:
            entry = {
                "source": src,
                "pack_name": pack,
                "file_count": 0,
                "total_size": 0,
                "categories": {},
                "hero": None,
                "hero_score": -1,
                "zip": None,
                "zip_size": 0,
                "zip_score": -999,
                "audio": None,
                "unity": None,
                "rar": None,
                "has_media": False,
            }
            packs[key] = entry
        entry["file_count"] += 1
        entry["total_size"] += r["file_size"] or 0
        cat = r["category"] or "other"
        entry["categories"][cat] = entry["categories"].get(cat, 0) + 1
        # candidate hero image
        ext = (r["file_ext"] or "").lower()
        if ext in media_ext_set:
            entry["has_media"] = True
        if ext in img_ext_set:
            fname = (r["file_name"] or "").lower()
            score = 0
            if "icon" in fname: score = 10
            elif "preview" in fname: score = 8
            elif "thumb" in fname: score = 6
            else: score = 1
            if score > entry["hero_score"]:
                entry["hero_score"] = score
                entry["hero"] = r["rel_path"]
        elif ext == ".zip":
            # pick the most preview-friendly zip (prefer Unreal content over
            # Unity archives that often only contain a nested .unitypackage)
            sz = (r["file_size"] if "file_size" in r.keys() else 0) or 0
            low = (r["rel_path"] or "").lower()
            score = 0
            if "unreal" in low:
                score += 100
            elif "unity" in low:
                score -= 10
            if 0 < sz < 2 * 1024 ** 3:
                score += 10
            elif sz > 3 * 1024 ** 3:
                score -= 20
            if score > entry["zip_score"]:
                entry["zip_score"] = score
                entry["zip_size"] = sz
                entry["zip"] = r["rel_path"]
        elif ext in audio_ext_set:
            if entry["audio"] is None:
                entry["audio"] = r["rel_path"]
        elif ext == ".unitypackage":
            if entry["unity"] is None:
                entry["unity"] = r["rel_path"]
        elif ext == ".rar":
            if entry["rar"] is None:
                entry["rar"] = r["rel_path"]

    # filter
    result = []
    for (src, pack), e in packs.items():
        if not pack and not src:
            continue
        if not e["has_media"]:
            continue  # license/readme-only folders are not asset packs
        if srcs and src not in srcs:
            continue
        if cats and not any(c in e["categories"] for c in cats):
            continue
        if search_l and search_l not in (pack + " " + src).lower():
            continue
        # dominant category
        dom_cat = max(e["categories"].items(), key=lambda kv: kv[1])[0] if e["categories"] else "other"
        result.append({
            "source": src,
            "pack_name": pack,
            "file_count": e["file_count"],
            "total_size": e["total_size"],
            "categories": e["categories"],
            "category": dom_cat,
            "hero": e["hero"],
            "hero_zip": e["zip"] if not e["hero"] else None,
            "hero_audio": e["audio"] if not e["hero"] else None,
            "hero_unity": e["unity"] if not e["hero"] else None,
            "hero_rar": e["rar"] if not e["hero"] else None,
        })

    # sort
    if sort_by == "file_count":
        result.sort(key=lambda p: p["file_count"], reverse=(sort_dir == "desc"))
    elif sort_by == "source":
        result.sort(key=lambda p: (p["source"].lower(), p["pack_name"].lower()), reverse=(sort_dir == "desc"))
    elif sort_by == "category":
        result.sort(key=lambda p: (p["category"].lower(), p["pack_name"].lower()), reverse=(sort_dir == "desc"))
    else:  # pack_name
        result.sort(key=lambda p: p["pack_name"].lower(), reverse=(sort_dir == "desc"))

    total = len(result)
    page = result[offset: offset + limit]
    return {"packs": page, "total": total, "offset": offset, "limit": limit}


def get_asset(asset_id: int) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if row is None:
            return None
        return asset_row_to_dict(row)
    finally:
        conn.close()


def get_asset_by_path(rel_path: str) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM assets WHERE rel_path = ?", (rel_path,)
        ).fetchone()
        if row is None:
            return None
        return asset_row_to_dict(row)
    finally:
        conn.close()


def update_asset_metadata(
    asset_id: int,
    category: str | None = None,
    source: str | None = None,
    pack_name: str | None = None,
    license_text: str | None = None,
    tags: str | None = None,
    notes: str | None = None,
    engine: str | None = None,
    preview_path: str | None = None,
    custom_fields: dict | None = None,
) -> bool:
    conn = get_conn()
    try:
        fields = []
        params = []
        if category is not None:
            fields.append("category = ?"); params.append(category)
        if source is not None:
            fields.append("source = ?"); params.append(source)
        if pack_name is not None:
            fields.append("pack_name = ?"); params.append(pack_name)
        if license_text is not None:
            fields.append("license = ?"); params.append(license_text)
        if tags is not None:
            fields.append("tags = ?"); params.append(tags)
        if notes is not None:
            fields.append("notes = ?"); params.append(notes)
        if engine is not None:
            fields.append("engine = ?"); params.append(engine)
        if preview_path is not None:
            fields.append("preview_path = ?"); params.append(preview_path)
        if custom_fields is not None:
            fields.append("custom_fields = ?"); params.append(json.dumps(custom_fields))

        if not fields:
            return False

        params.append(asset_id)
        query = f"UPDATE assets SET {', '.join(fields)} WHERE id = ?"
        cur = conn.execute(query, params)
        if cur.rowcount:
            row = conn.execute(
                "SELECT rel_path, file_name, pack_name, source, tags, notes FROM assets WHERE id = ?",
                (asset_id,),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE assets SET search_text = ? WHERE id = ?",
                    (normalize_search_text(row["file_name"], row["pack_name"],
                                           row["tags"], row["notes"]), asset_id),
                )
        return cur.rowcount > 0
    finally:
        conn.commit()
        conn.close()


def delete_asset(asset_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        return cur.rowcount > 0
    finally:
        conn.commit()
        conn.close()


# ---------- Scan records ----------

def record_scan(
    files_found: int,
    files_new: int,
    files_updated: int,
    files_removed: int,
    status: str = "success",
    notes: str = "",
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_conn()
    try:
        cur = conn.execute(
            """
            INSERT INTO scans
            (scan_date, files_found, files_new, files_updated, files_removed, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (now, files_found, files_new, files_updated, files_removed, status, notes),
        )
        return cur.lastrowid
    finally:
        conn.commit()
        conn.close()


def get_last_scan() -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM scans ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


# ---------- Categories / Sources ----------

def list_categories() -> list[str]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT DISTINCT category FROM assets WHERE is_missing = 0 ORDER BY category"
        ).fetchall()
        return [r["category"] for r in rows]
    finally:
        conn.close()


def list_sources() -> list[str]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT DISTINCT source FROM assets WHERE is_missing = 0 ORDER BY source"
        ).fetchall()
        return [r["source"] for r in rows]
    finally:
        conn.close()


# ---------- Game templates (blueprints, revisions, audits) ----------

def init_game_tables(db_path: str | Path | None = None) -> None:
    """Create game-template tables if they don't exist (idempotent)."""
    conn = get_conn(db_path)
    try:
        conn.executescript(GAME_SCHEMA_SQL)
        _migrate_game_schema(conn)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized at", DB_PATH)