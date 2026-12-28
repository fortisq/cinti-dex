"""Per-project skill pin/ignore preferences for the DEX skill router."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import database
import skills

MAX_IDS = 24


class SkillPreferenceError(ValueError):
    """Raised for invalid or unknown skill preference input."""


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_ids(values) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise SkillPreferenceError("pinned/ignored must be a list of skill ids")
    cleaned = []
    for item in values:
        skill_id = str(item).strip()
        if not skill_id:
            continue
        if skill_id not in cleaned:
            cleaned.append(skill_id)
    if len(cleaned) > MAX_IDS:
        raise SkillPreferenceError(f"at most {MAX_IDS} skill ids per list")
    return cleaned


def _validate(project_id: str, pinned: list[str], ignored: list[str]) -> None:
    by_id = skills.get_library().by_id
    unknown = [item for item in pinned + ignored if item not in by_id]
    if unknown:
        raise SkillPreferenceError("unknown skill id(s): " + ", ".join(unknown))
    overlap = [item for item in pinned if item in set(ignored)]
    if overlap:
        raise SkillPreferenceError(
            "skill id(s) cannot be both pinned and ignored: " + ", ".join(overlap))


def _project_exists(conn, project_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM game_projects WHERE id = ?", (project_id,)
    ).fetchone()
    return row is not None


def get(project_id: str, db_path: str | Path | None = None) -> dict:
    database.init_game_tables(db_path)
    conn = database.get_conn(db_path)
    try:
        if not _project_exists(conn, project_id):
            raise KeyError(project_id)
        row = conn.execute(
            """SELECT pinned_json, ignored_json, updated_at, updated_by
               FROM project_skill_preferences WHERE project_id = ?""",
            (project_id,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return {
            "project_id": project_id,
            "pinned": [],
            "ignored": [],
            "updated_at": None,
            "updated_by": "",
        }
    return {
        "project_id": project_id,
        "pinned": json.loads(row["pinned_json"] or "[]"),
        "ignored": json.loads(row["ignored_json"] or "[]"),
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"] or "",
    }


def save(project_id: str, pinned, ignored, updated_by: str = "",
         db_path: str | Path | None = None) -> dict:
    pinned_ids = _clean_ids(pinned)
    ignored_ids = _clean_ids(ignored)
    _validate(project_id, pinned_ids, ignored_ids)
    database.init_game_tables(db_path)
    conn = database.get_conn(db_path)
    try:
        if not _project_exists(conn, project_id):
            raise KeyError(project_id)
        conn.execute(
            """INSERT INTO project_skill_preferences
                   (project_id, pinned_json, ignored_json, updated_at, updated_by)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(project_id) DO UPDATE SET
                   pinned_json = excluded.pinned_json,
                   ignored_json = excluded.ignored_json,
                   updated_at = excluded.updated_at,
                   updated_by = excluded.updated_by""",
            (project_id, json.dumps(pinned_ids), json.dumps(ignored_ids),
             _utcnow(), (updated_by or "").strip()[:120]),
        )
        conn.commit()
    finally:
        conn.close()
    return get(project_id, db_path)


def route(project_id: str, query: str, *, project_dir: str | Path | None = None,
          engine: str | None = None, limit: int = skills.DEFAULT_LIMIT,
          include_context: bool = False,
          max_context_chars: int = skills.DEFAULT_CONTEXT_CHARS,
          db_path: str | Path | None = None) -> dict:
    preferences = get(project_id, db_path)
    result = skills.route(
        query,
        project_dir=project_dir,
        engine=engine,
        limit=limit,
        include_context=include_context,
        max_context_chars=max_context_chars,
        pinned=preferences["pinned"],
        ignored=preferences["ignored"],
    )
    result["project_id"] = project_id
    result["preferences"]["updated_at"] = preferences["updated_at"]
    result["preferences"]["updated_by"] = preferences["updated_by"]
    return result