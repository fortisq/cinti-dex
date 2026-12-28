"""REST endpoints for the vendored game-development skill library."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import skills
import skill_prefs

router = APIRouter(prefix="/api", tags=["skills"])


class SkillRouteRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    project_id: Optional[str] = None
    engine: Optional[str] = None
    limit: int = Field(default=skills.DEFAULT_LIMIT, ge=1, le=skills.MAX_LIMIT)
    include_context: bool = False
    max_context_chars: int = Field(default=skills.DEFAULT_CONTEXT_CHARS,
                                   ge=2000, le=60000)


class SkillPreferencesRequest(BaseModel):
    pinned: list[str] = Field(default_factory=list)
    ignored: list[str] = Field(default_factory=list)
    updated_by: str = Field(default="", max_length=120)


def _project(project_id: str):
    from game_api import get_store

    project = get_store().get_project(project_id)
    return project, Path(project["directory"])


def _db_path():
    from game_api import get_store

    return get_store().db_path


def _default_query(project: dict) -> str:
    document = project.get("blueprint") or {}
    identity = document.get("identity") or {}
    parts = [
        str(identity.get("name") or project.get("name") or ""),
        "game design and implementation",
    ]
    added = 0
    for feature in (document.get("game") or {}).get("features") or []:
        if isinstance(feature, dict) and feature.get("name"):
            parts.append(str(feature["name"]))
            added += 1
        if added >= 5:
            break
    if added == 0:
        parts.append(str(identity.get("logline") or ""))
    query = " ".join(part.strip() for part in parts if part and part.strip())
    return query[:1500] or "game design, implementation and production"


def _project_engine(project: dict | None) -> str | None:
    if not project:
        return None
    engine = ((project.get("blueprint") or {}).get("engine") or {})
    name = engine.get("name") or project.get("engine")
    return str(name).lower() if name else None


def _route(payload: SkillRouteRequest) -> dict:
    project = None
    project_dir = None
    if payload.project_id:
        project, project_dir = _project(payload.project_id)
        result = skill_prefs.route(
            payload.project_id,
            payload.query,
            project_dir=project_dir,
            engine=payload.engine or _project_engine(project),
            limit=payload.limit,
            include_context=payload.include_context,
            max_context_chars=payload.max_context_chars,
            db_path=_db_path(),
        )
        return result
    return skills.route(
        payload.query,
        project_dir=project_dir,
        engine=payload.engine,
        limit=payload.limit,
        include_context=payload.include_context,
        max_context_chars=payload.max_context_chars,
    )


@router.get("/skills")
def skills_catalog(include: bool = True):
    return skills.catalog(include_skills=include)


@router.get("/skills/route")
def skills_route_get(q: str, project_id: Optional[str] = None,
                     engine: Optional[str] = None,
                     limit: int = skills.DEFAULT_LIMIT,
                     include_context: bool = False):
    payload = SkillRouteRequest(query=q, project_id=project_id, engine=engine,
                                limit=limit, include_context=include_context)
    return _route(payload)


@router.post("/skills/route")
def skills_route_post(payload: SkillRouteRequest):
    return _route(payload)


@router.get("/projects/{project_id}/skills/preferences")
def project_skill_preferences(project_id: str):
    try:
        _project(project_id)
        return skill_prefs.get(project_id, _db_path())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc


@router.put("/projects/{project_id}/skills/preferences")
def save_project_skill_preferences(project_id: str,
                                   payload: SkillPreferencesRequest):
    try:
        _project(project_id)
        return skill_prefs.save(project_id, payload.pinned, payload.ignored,
                                payload.updated_by, _db_path())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    except skill_prefs.SkillPreferenceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/skills/{skill_id}")
def skill_detail(skill_id: str):
    try:
        return skills.get_skill(skill_id)
    except skills.SkillError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/skills/{skill_id}/reference")
def skill_reference(skill_id: str, path: str):
    try:
        return skills.get_reference(skill_id, path)
    except skills.SkillError as exc:
        status = 400 if "escapes" in str(exc) else 404
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.get("/projects/{project_id}/skills/context")
def project_skills_context(project_id: str, q: str = "",
                           engine: Optional[str] = None,
                           limit: int = skills.DEFAULT_LIMIT,
                           max_context_chars: int = skills.DEFAULT_CONTEXT_CHARS):
    try:
        project, project_dir = _project(project_id)
        query = (q or "").strip() or _default_query(project)
        result = skill_prefs.route(
            project_id,
            query,
            project_dir=project_dir,
            engine=engine or _project_engine(project),
            limit=limit,
            include_context=True,
            max_context_chars=max_context_chars,
            db_path=_db_path(),
        )
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    except skills.SkillError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc