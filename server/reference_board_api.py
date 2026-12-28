"""Reference Board API: budget-guarded reference images and approval."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import api_errors
import providers
import reference_board

router = APIRouter(prefix="/api", tags=["reference-board"])


class GenerateReferenceRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    count: int = Field(default=3, ge=1, le=4)
    aspect_ratio: str = Field(default="16:9", max_length=8)
    resolution: str = Field(default="1k", max_length=8)
    estimated_cost: float | None = Field(default=None, ge=0.000001, le=1000.0)


class ApproveReferenceRequest(BaseModel):
    image_id: str = Field(min_length=1, max_length=40)
    approved_by: str = Field(min_length=2, max_length=120)


def _stores():
    from game_api import get_provider_store, get_store

    return get_store(), get_provider_store()


def _board(store, project_id: str) -> reference_board.ReferenceBoardStore:
    project = store.get_project(project_id)
    return reference_board.ReferenceBoardStore(project["directory"])


def _fail(exc: Exception):
    api_errors.fail(exc, extra=(
        (reference_board.ReferenceBoardError, 400),
        (providers.ProviderError, 400),
    ))


@router.post("/projects/{project_id}/reference-board", status_code=201)
def generate_reference_board(project_id: str, payload: GenerateReferenceRequest):
    try:
        store, provider_store = _stores()
        return reference_board.generate_references(
            store, provider_store, project_id, payload.prompt,
            count=payload.count, aspect_ratio=payload.aspect_ratio,
            resolution=payload.resolution, estimated_cost=payload.estimated_cost)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/reference-board")
def list_reference_boards(project_id: str, limit: int = 20):
    try:
        store, _ = _stores()
        return {"boards": _board(store, project_id).list(limit)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/reference-board/latest")
def latest_reference_board(project_id: str):
    try:
        store, _ = _stores()
        return {"board": _board(store, project_id).latest()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/reference-board/{board_id}")
def get_reference_board(project_id: str, board_id: str):
    try:
        store, _ = _stores()
        return _board(store, project_id).get(board_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/reference-board/{board_id}/images/{image_id}")
def get_reference_image(project_id: str, board_id: str, image_id: str):
    try:
        store, _ = _stores()
        path = _board(store, project_id).image_path(board_id, image_id)
        return FileResponse(str(path), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/reference-board/{board_id}/approve")
def approve_reference_image(project_id: str, board_id: str,
                            payload: ApproveReferenceRequest):
    try:
        store, _ = _stores()
        return _board(store, project_id).approve(
            board_id, payload.image_id, payload.approved_by)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)