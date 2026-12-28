"""
Cinti DEX - generated-asset ingestion, review, and approval.

Generated assets move through a deliberate review queue:

    pending -> approved -> catalogued (visible to the normal scan)
    pending -> rejected
    pending -> source_only (never catalogued, never released)

Raw AI/procedural sources stay quarantined until a normalised file and
normalisation metadata are supplied. Approval copies the final file into the
project and into Assets/Generated/<project>/<category>/, where the normal DEX
scanner can index it.

Storage:

    projects/<project>/generated/<asset-id>/v<version>/
        source/
        final/              # normalised/approved copy
        previews/
        metadata.json
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import ASSETS_ROOT, GENERATED_ROOT, PROJECTS_ROOT
import database
import skills

PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ASSET_ID_RE = re.compile(r"^AST-[A-Za-z0-9._-]+$")
GENERATED_CATEGORIES = {
    "model", "texture", "material", "audio", "music", "sfx", "ui",
    "vfx", "animation", "image", "other",
}
STATUSES = {"pending", "approved", "rejected", "source_only", "archived"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tga", ".bmp", ".gif"}


from dex_util import utcnow as _utcnow
import dex_util

def _slug(text: str, limit: int = 48) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", (text or "").strip()).strip("-._")
    return (value[:limit] or "asset").lower()


def _hash_file(path: Path) -> str:
    return dex_util.hash_file(path)


def _atomic_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(document, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(temp, path)


def _copy_into(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() == destination.resolve():
        return
    temp = destination.with_suffix(destination.suffix + ".tmp")
    shutil.copy2(source, temp)
    os.replace(temp, destination)


class GeneratedAssetError(ValueError):
    pass


class GeneratedStore:
    def __init__(self, projects_root: str | Path | None = None,
                 catalog_root: str | Path | None = None,
                 db_path: str | Path | None = None):
        self.projects_root = Path(projects_root) if projects_root else Path(PROJECTS_ROOT)
        self.catalog_root = Path(catalog_root) if catalog_root else Path(GENERATED_ROOT)
        self.db_path = db_path
        database.init_game_tables(db_path)

    def _conn(self):
        return database.get_conn(self.db_path)

    # -- project / path helpers -------------------------------------------
    def _project_row(self, project_id: str) -> dict:
        if not PROJECT_ID_RE.match(project_id or ""):
            raise ValueError("invalid project id")
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT id, name, directory FROM game_projects WHERE id = ?",
                (project_id,),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            raise KeyError(project_id)
        return dict(row)

    def _resolve_source(self, project_dir: Path, source_path: str) -> Path:
        if not source_path:
            raise GeneratedAssetError("source_path is required")
        candidate = Path(source_path)
        if not candidate.is_absolute():
            candidate = project_dir / candidate
        resolved = candidate.resolve()
        roots = [project_dir.resolve(), Path(__file__).resolve().parent.parent.resolve(),
                 Path(ASSETS_ROOT).resolve()]
        if not any(root == resolved or root in resolved.parents for root in roots):
            raise GeneratedAssetError("source path must live under the project or DEX workspace")
        if not resolved.exists() or not resolved.is_file():
            raise GeneratedAssetError(f"source file not found: {source_path}")
        return resolved

    def _version_dir(self, project_dir: Path, asset_id: str, version: int) -> Path:
        return project_dir / "generated" / asset_id / f"v{version}"

    def _unique_asset_id(self, conn, project_id: str, name: str, digest: str) -> str:
        base = "AST-gen-" + _slug(name) + "-" + digest[:6]
        candidate = base
        suffix = 2
        while conn.execute(
            "SELECT 1 FROM generated_assets WHERE project_id = ? AND asset_id = ?",
            (project_id, candidate),
        ).fetchone():
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate

    # -- serialization -----------------------------------------------------
    def _record(self, row) -> dict:
        item = dict(row)
        for key in ("tags_json", "skills_json", "engine_import_json", "normalisation_json"):
            default = [] if key in ("tags_json", "skills_json") else {}
            raw = item.get(key) or ("[]" if default == [] else "{}")
            try:
                item[key.replace("_json", "")] = json.loads(raw)
            except json.JSONDecodeError:
                item[key.replace("_json", "")] = default
        for key in ("tags_json", "skills_json", "engine_import_json", "normalisation_json"):
            item.pop(key, None)
        item["raw"] = bool(item.get("raw"))
        item["placeholder"] = bool(item.get("placeholder"))
        source = item.get("source_path")
        if source:
            item["metadata_path"] = str(Path(source).parent.parent / "metadata.json")
        return item

    def _row(self, project_id: str, asset_id: str, version: int | None = None):
        conn = self._conn()
        try:
            if version is None:
                row = conn.execute(
                    """SELECT * FROM generated_assets
                       WHERE project_id = ? AND asset_id = ?
                       ORDER BY version DESC LIMIT 1""",
                    (project_id, asset_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT * FROM generated_assets
                       WHERE project_id = ? AND asset_id = ? AND version = ?""",
                    (project_id, asset_id, version),
                ).fetchone()
        finally:
            conn.close()
        return row

    # -- ingestion ---------------------------------------------------------
    def register(self, project_id: str, payload: dict) -> dict:
        project = self._project_row(project_id)
        project_dir = Path(project["directory"])
        project_dir.mkdir(parents=True, exist_ok=True)

        name = (payload.get("name") or "").strip()
        if not name:
            raise GeneratedAssetError("name is required")
        category = (payload.get("category") or "other").strip()
        if category not in GENERATED_CATEGORIES:
            raise GeneratedAssetError(f"category must be one of {', '.join(sorted(GENERATED_CATEGORIES))}")
        licence_id = (payload.get("licence_id") or "").strip()
        if not licence_id:
            raise GeneratedAssetError("licence_id is required")
        skill_ids = list(dict.fromkeys(
            str(item).strip() for item in (payload.get("skill_ids") or [])
            if str(item).strip()))
        unknown_skills = [item for item in skill_ids
                          if item not in skills.get_library().by_id]
        if unknown_skills:
            raise GeneratedAssetError(
                "unknown skill id(s): " + ", ".join(unknown_skills))

        source = self._resolve_source(project_dir, payload.get("source_path") or "")
        digest = _hash_file(source)
        ext = source.suffix.lower().lstrip(".")
        raw = bool(payload.get("raw"))

        conn = self._conn()
        try:
            requested_id = (payload.get("asset_id") or "").strip()
            if requested_id:
                if not ASSET_ID_RE.match(requested_id):
                    raise GeneratedAssetError("asset_id must match AST-[A-Za-z0-9._-]+")
                asset_id = requested_id
            else:
                asset_id = self._unique_asset_id(conn, project_id, name, digest)
            version_row = conn.execute(
                """SELECT COALESCE(MAX(version), 0) AS version
                   FROM generated_assets WHERE project_id = ? AND asset_id = ?""",
                (project_id, asset_id),
            ).fetchone()
            version = int(version_row["version"]) + 1
            duplicate = conn.execute(
                """SELECT project_id, asset_id, version, status
                   FROM generated_assets
                   WHERE project_id = ? AND hash = ? AND status IN ('pending', 'approved')
                   LIMIT 1""",
                (project_id, digest),
            ).fetchone()
        finally:
            conn.close()

        version_dir = self._version_dir(project_dir, asset_id, version)
        source_dir = version_dir / "source"
        preview_dir = version_dir / "previews"
        final_dir = version_dir / "final"
        source_dir.mkdir(parents=True, exist_ok=True)
        preview_dir.mkdir(parents=True, exist_ok=True)
        final_dir.mkdir(parents=True, exist_ok=True)

        stored_source = source_dir / source.name
        _copy_into(source, stored_source)

        normalised_path = ""
        normalisation = payload.get("normalisation") or {}
        if payload.get("normalised_path"):
            normalised = self._resolve_source(project_dir, payload["normalised_path"])
            stored_normalised = final_dir / normalised.name
            _copy_into(normalised, stored_normalised)
            normalised_path = str(stored_normalised)
            if not isinstance(normalisation, dict):
                normalisation = {}

        preview_path = None
        if payload.get("preview_path"):
            preview = self._resolve_source(project_dir, payload["preview_path"])
            stored_preview = preview_dir / preview.name
            _copy_into(preview, stored_preview)
            preview_path = str(stored_preview)
        elif source.suffix.lower() in IMAGE_EXTS:
            stored_preview = preview_dir / source.name
            _copy_into(stored_source, stored_preview)
            preview_path = str(stored_preview)

        now = _utcnow()
        engine_import = payload.get("engine_import") or {}
        tags = payload.get("tags") or []
        seed = payload.get("seed")
        record = {
            "project_id": project_id,
            "asset_id": asset_id,
            "version": version,
            "name": name,
            "description": payload.get("description") or "",
            "category": category,
            "kind": payload.get("kind") or "",
            "ext": ext,
            "source_path": str(stored_source),
            "final_path": None,
            "preview_path": preview_path,
            "catalog_path": None,
            "provider": payload.get("provider") or "",
            "model": payload.get("model") or "",
            "prompt": payload.get("prompt") or "",
            "seed": "" if seed is None else str(seed),
            "pipeline": payload.get("pipeline") or "",
            "tool": payload.get("tool") or "",
            "licence_id": licence_id,
            "rights_note": payload.get("rights_note") or "",
            "hash": digest,
            "perceptual_hash": payload.get("perceptual_hash") or "",
            "width": payload.get("width"),
            "height": payload.get("height"),
            "poly_count": payload.get("poly_count"),
            "duration": payload.get("duration"),
            "status": "pending",
            "tags_json": json.dumps(tags),
            "skills_json": json.dumps(skill_ids),
            "skills": skill_ids,
            "engine_import_json": json.dumps(engine_import),
            "raw": 1 if raw else 0,
            "normalised_path": normalised_path,
            "normalisation_json": json.dumps(normalisation if isinstance(normalisation, dict) else {}),
            "milestone_id": payload.get("milestone_id") or "",
            "feature_id": payload.get("feature_id") or "",
            "created_at": now,
            "approved_by": None,
            "approved_at": None,
            "rejected_by": None,
            "rejected_at": None,
            "reject_reason": "",
            "placeholder": 1,
        }
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO generated_assets
                   (project_id, asset_id, version, name, description, category, kind, ext,
                    source_path, final_path, preview_path, catalog_path, provider, model,
                    prompt, seed, pipeline, tool, licence_id, rights_note, hash,
                    perceptual_hash, width, height, poly_count, duration, status,
                    tags_json, skills_json, engine_import_json, raw, normalised_path,
                    normalisation_json, milestone_id, feature_id, created_at,
                    approved_by, approved_at, rejected_by, rejected_at, reject_reason,
                    placeholder)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                           ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["project_id"], record["asset_id"], record["version"],
                    record["name"], record["description"], record["category"],
                    record["kind"], record["ext"], record["source_path"],
                    record["final_path"], record["preview_path"], record["catalog_path"],
                    record["provider"], record["model"], record["prompt"], record["seed"],
                    record["pipeline"], record["tool"], record["licence_id"],
                    record["rights_note"], record["hash"], record["perceptual_hash"],
                    record["width"], record["height"], record["poly_count"],
                    record["duration"], record["status"], record["tags_json"],
                    record["skills_json"], record["engine_import_json"],
                    record["raw"], record["normalised_path"],
                    record["normalisation_json"], record["milestone_id"],
                    record["feature_id"], record["created_at"], record["approved_by"],
                    record["approved_at"], record["rejected_by"], record["rejected_at"],
                    record["reject_reason"], record["placeholder"],
                ),
            )
            conn.commit()
        finally:
            conn.close()

        self._write_metadata(version_dir, record)
        result = self._record(self._row(project_id, asset_id, version))
        if duplicate:
            result["duplicate_of"] = {
                "project_id": duplicate["project_id"],
                "asset_id": duplicate["asset_id"],
                "version": duplicate["version"],
                "status": duplicate["status"],
            }
        return result

    def _write_metadata(self, version_dir: Path, record: dict) -> None:
        metadata = dict(record)
        for key in ("tags_json", "skills_json", "engine_import_json", "normalisation_json"):
            metadata.pop(key, None)
        metadata.setdefault("skills", [])
        _atomic_json(version_dir / "metadata.json", metadata)

    # -- listing -----------------------------------------------------------
    def list(self, project_id: str | None = None, status: str | None = None,
             category: str | None = None, latest_only: bool = True) -> list[dict]:
        clauses = []
        params: list[Any] = []
        if project_id:
            if not PROJECT_ID_RE.match(project_id):
                raise ValueError("invalid project id")
            clauses.append("g.project_id = ?")
            params.append(project_id)
        if category:
            clauses.append("g.category = ?")
            params.append(category)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        conn = self._conn()
        try:
            rows = conn.execute(
                f"""SELECT g.*, p.name AS project_name
                    FROM generated_assets g
                    LEFT JOIN game_projects p ON p.id = g.project_id
                    {where}
                    ORDER BY g.created_at DESC, g.project_id, g.asset_id, g.version DESC""",
                params,
            ).fetchall()
        finally:
            conn.close()
        records = [self._record(r) for r in rows]
        if latest_only:
            seen = set()
            latest = []
            for record in records:
                key = (record["project_id"], record["asset_id"])
                if key in seen:
                    continue
                seen.add(key)
                latest.append(record)
            records = latest
        if status:
            if status not in STATUSES:
                raise ValueError("invalid status")
            records = [r for r in records if r["status"] == status]
        return records

    def get(self, project_id: str, asset_id: str) -> dict:
        if not ASSET_ID_RE.match(asset_id or ""):
            raise ValueError("invalid asset id")
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT g.*, p.name AS project_name
                   FROM generated_assets g
                   LEFT JOIN game_projects p ON p.id = g.project_id
                   WHERE g.project_id = ? AND g.asset_id = ?
                   ORDER BY g.version DESC""",
                (project_id, asset_id),
            ).fetchall()
        finally:
            conn.close()
        if not rows:
            raise KeyError(asset_id)
        versions = [self._record(r) for r in rows]
        latest = dict(versions[0])
        latest["versions"] = versions
        return latest

    # -- review actions ----------------------------------------------------
    def _latest_version(self, project_id: str, asset_id: str, version: int | None) -> int:
        row = self._row(project_id, asset_id, version)
        if not row:
            raise KeyError(f"{project_id}/{asset_id}")
        return int(row["version"])

    def approve(self, project_id: str, asset_id: str, approved_by: str,
                version: int | None = None, normalised_path: str | None = None,
                normalisation: dict | None = None) -> dict:
        if not approved_by:
            raise GeneratedAssetError("approved_by is required")
        project = self._project_row(project_id)
        version = self._latest_version(project_id, asset_id, version)
        row = self._row(project_id, asset_id, version)
        if row["status"] == "approved":
            return self._record(row)
        if row["status"] != "pending":
            raise GeneratedAssetError(f"asset is {row['status']}; only pending assets can be approved")

        project_dir = Path(project["directory"])
        version_dir = self._version_dir(project_dir, asset_id, version)
        final_dir = version_dir / "final"
        final_dir.mkdir(parents=True, exist_ok=True)

        normalisation_data = dict(row["normalisation_json"] and json.loads(row["normalisation_json"]) or {})
        if normalisation:
            normalisation_data.update(normalisation)
        chosen_normalised = normalised_path or row["normalised_path"] or ""
        if chosen_normalised:
            normalised = self._resolve_source(project_dir, chosen_normalised)
            stored = final_dir / normalised.name
            _copy_into(normalised, stored)
            chosen_normalised = str(stored)

        if row["raw"]:
            if not chosen_normalised:
                raise GeneratedAssetError(
                    "raw AI/procedural assets require a normalised file before approval"
                )
            if not normalisation_data.get("tool") or not normalisation_data.get("pipeline"):
                raise GeneratedAssetError(
                    "raw assets require normalisation metadata (tool and pipeline)"
                )

        final_source = Path(chosen_normalised) if chosen_normalised else Path(row["source_path"])
        if not final_source.exists():
            raise GeneratedAssetError(f"final source not found: {final_source}")

        final_name = f"{asset_id}_{_slug(row['name'])}.{(row['ext'] or final_source.suffix.lstrip('.'))}"
        final_path = final_dir / final_name
        _copy_into(final_source, final_path)

        catalog_dir = self.catalog_root / project_id / row["category"]
        catalog_path = catalog_dir / final_name
        _copy_into(final_path, catalog_path)

        now = _utcnow()
        conn = self._conn()
        try:
            replaced = [dict(r) for r in conn.execute(
                """SELECT version, catalog_path FROM generated_assets
                   WHERE project_id = ? AND asset_id = ? AND version <> ?
                     AND status = 'approved'""",
                (project_id, asset_id, version),
            ).fetchall()]
            conn.execute(
                """UPDATE generated_assets SET status = 'archived'
                   WHERE project_id = ? AND asset_id = ? AND version <> ?
                     AND status = 'approved'""",
                (project_id, asset_id, version),
            )
            conn.execute(
                """UPDATE generated_assets
                   SET status = 'approved', final_path = ?, catalog_path = ?,
                       approved_by = ?, approved_at = ?, placeholder = 0,
                       normalised_path = ?, normalisation_json = ?
                   WHERE project_id = ? AND asset_id = ? AND version = ?""",
                (str(final_path), str(catalog_path), approved_by, now,
                 chosen_normalised, json.dumps(normalisation_data),
                 project_id, asset_id, version),
            )
            conn.commit()
        finally:
            conn.close()

        result = self._record(self._row(project_id, asset_id, version))
        result["replaced_versions"] = replaced
        self._write_metadata(version_dir, result)
        return result

    def reject(self, project_id: str, asset_id: str, rejected_by: str,
               reason: str, version: int | None = None) -> dict:
        if not rejected_by:
            raise GeneratedAssetError("rejected_by is required")
        if not reason:
            raise GeneratedAssetError("rejection reason is required")
        version = self._latest_version(project_id, asset_id, version)
        row = self._row(project_id, asset_id, version)
        if row["status"] not in ("pending", "source_only"):
            raise GeneratedAssetError(f"asset is {row['status']}; cannot reject")
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE generated_assets
                   SET status = 'rejected', rejected_by = ?, rejected_at = ?,
                       reject_reason = ?, placeholder = 1
                   WHERE project_id = ? AND asset_id = ? AND version = ?""",
                (rejected_by, now, reason, project_id, asset_id, version),
            )
            conn.commit()
        finally:
            conn.close()
        result = self._record(self._row(project_id, asset_id, version))
        project = self._project_row(project_id)
        self._write_metadata(self._version_dir(Path(project["directory"]), asset_id, version), result)
        return result

    def mark_source_only(self, project_id: str, asset_id: str, marked_by: str,
                         note: str = "", version: int | None = None) -> dict:
        version = self._latest_version(project_id, asset_id, version)
        row = self._row(project_id, asset_id, version)
        if row["status"] not in ("pending",):
            raise GeneratedAssetError(f"asset is {row['status']}; only pending assets can be quarantined")
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE generated_assets
                   SET status = 'source_only', placeholder = 1,
                       reject_reason = ?, rejected_by = ?, rejected_at = ?
                   WHERE project_id = ? AND asset_id = ? AND version = ?""",
                (note or "marked source-only", marked_by, now, project_id, asset_id, version),
            )
            conn.commit()
        finally:
            conn.close()
        result = self._record(self._row(project_id, asset_id, version))
        project = self._project_row(project_id)
        self._write_metadata(self._version_dir(Path(project["directory"]), asset_id, version), result)
        return result

    def preview_file(self, project_id: str, asset_id: str,
                     version: int | None = None) -> Path:
        project = self._project_row(project_id)
        row = self._row(project_id, asset_id, version)
        if not row or not row["preview_path"]:
            raise KeyError(asset_id)
        path = Path(row["preview_path"]).resolve()
        version_dir = self._version_dir(Path(project["directory"]), asset_id, int(row["version"])).resolve()
        if version_dir not in path.parents:
            raise GeneratedAssetError("preview is outside the generated asset directory")
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path

    def final_file(self, project_id: str, asset_id: str,
                   version: int | None = None) -> Path:
        project = self._project_row(project_id)
        row = self._row(project_id, asset_id, version)
        if not row or not row["final_path"]:
            raise KeyError(asset_id)
        path = Path(row["final_path"]).resolve()
        version_dir = self._version_dir(Path(project["directory"]), asset_id, int(row["version"])).resolve()
        if version_dir not in path.parents:
            raise GeneratedAssetError("final file is outside the generated asset directory")
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path