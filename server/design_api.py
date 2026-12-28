"""Provider-backed design brief endpoints, grounded in routed skills."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import api_errors
import design
import providers

router = APIRouter(prefix="/api", tags=["design-brief"])


class DesignBriefRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    role: str = Field(default=design.ROLE, min_length=2, max_length=32)
    max_tokens: int = Field(default=design.DEFAULT_MAX_TOKENS, ge=200, le=design.MAX_TOKENS_LIMIT)
    limit: int = Field(default=4, ge=1, le=8)
    estimated_cost: float = Field(default=0.0, ge=0.0, le=1000.0)


class SaveDesignBriefRequest(BaseModel):
    feature_id: str = Field(min_length=1, max_length=64)


def _stores():
    from game_api import get_provider_store, get_store

    store = get_store()
    return store, get_provider_store()


def _brief_store(store):
    return design.DesignBriefStore(getattr(store, "db_path", None))


def _fail(exc: Exception):
    api_errors.fail(exc, extra=(
        (design.DesignBriefError, 400),
        (providers.ProviderError, 400),
    ))


@router.get("/design-brief/status")
def design_brief_status(project_id: str):
    try:
        store, provider_store = _stores()
        return design.status(store, provider_store, project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/design-brief-diff")
def design_brief_diff(project_id: str, base_revision: Optional[int] = None):
    try:
        store, _ = _stores()
        return design.brief_diff(store, project_id, base_revision)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/design-brief", status_code=201)
def create_design_brief(project_id: str, payload: DesignBriefRequest):
    try:
        store, provider_store = _stores()
        return design.generate(
            store, provider_store, project_id, payload.query,
            role=payload.role, max_tokens=payload.max_tokens, limit=payload.limit,
            estimated_cost=payload.estimated_cost,
            brief_store=_brief_store(store),
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/design-briefs")
def list_design_briefs(project_id: str, revision: Optional[int] = None,
                       limit: int = 20):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"briefs": _brief_store(store).list(project_id, revision, limit)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/revisions/{revision}/design-briefs")
def list_revision_design_briefs(project_id: str, revision: int, limit: int = 20):
    try:
        store, _ = _stores()
        store.get_revision(project_id, revision)
        return {"revision": revision,
                "briefs": _brief_store(store).list(project_id, revision, limit)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/design-briefs/latest")
def latest_design_brief(project_id: str):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"brief": _brief_store(store).latest(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/design-briefs/{brief_id}")
def get_design_brief(project_id: str, brief_id: str):
    try:
        store, _ = _stores()
        return _brief_store(store).get(project_id, brief_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/design-briefs/{brief_id}/save", status_code=201)
def save_design_brief(project_id: str, brief_id: str, payload: SaveDesignBriefRequest):
    try:
        store, _ = _stores()
        brief = _brief_store(store).get(project_id, brief_id)
        result = store.save_design_note(
            project_id,
            payload.feature_id,
            brief_id=brief_id,
            brief_md=brief["brief_md"],
            skill_ids=brief["skill_ids"],
            brief_revision=brief["revision"],
            source=f"{brief.get('provider') or 'manual'}/{brief.get('model') or 'note'}",
        )
        return {**result, "brief": brief}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)