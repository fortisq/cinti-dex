"""Asset Plan API: DEX-first candidates, alternatives, gaps, and selection."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import asset_plan
import dex_casting
import gap_generation
import reference_board

router = APIRouter(prefix="/api", tags=["asset-plan"])


class BuildAssetPlanRequest(BaseModel):
    reference_board_id: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=3, ge=1, le=6)
    use_provider: bool = True


class SelectAssetRequest(BaseModel):
    need_id: str = Field(min_length=1, max_length=40)
    asset_id: str = Field(min_length=1, max_length=120)
    selected_by: str = Field(min_length=2, max_length=120)


class AcceptPlanRequest(BaseModel):
    accepted_by: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=2000)
    select_recommended: bool = True


class ReplaceAssetRequest(BaseModel):
    asset_id: str = Field(min_length=1, max_length=120)
    selected_by: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=2000)


class RejectAssetRequest(BaseModel):
    rejected_by: str = Field(min_length=2, max_length=120)
    reason: str = Field(default="", max_length=2000)


class GenerateGapRequest(BaseModel):
    approved_by: str = Field(min_length=2, max_length=120)
    duration_seconds: float = Field(default=5.0, ge=1.0, le=22.0)
    estimated_cost: float | None = Field(default=None, ge=0)
    prompt: str | None = Field(default=None, max_length=2000)
    resolution: str = Field(default="1k", max_length=20)
    seamless: bool = True
    tile_size: int = Field(default=1024, ge=64, le=4096)
    mode: str = Field(default="full", pattern="^(full|preview)$")
    geometry_resolution: str = Field(default="standard", pattern="^(standard|2k|4k)$")
    texture_resolution: str = Field(default="2k", pattern="^(2k|4k|8k)$")
    should_remesh: bool = False
    target_polycount: int | None = Field(default=None, ge=100, le=300000)
    target_height: float = Field(default=1.0, gt=0.05, le=50)


class CastDexRequest(BaseModel):
    need_ids: list[str] = Field(min_length=1, max_length=100)
    cast_by: str = Field(min_length=2, max_length=120)
    allow_review: bool = False


def _stores():
    from game_api import get_provider_store, get_store

    return get_store(), get_provider_store()


def _plan_store(store, project_id: str) -> asset_plan.AssetPlanStore:
    project = store.get_project(project_id)
    return asset_plan.AssetPlanStore(project["directory"])


def _fail(exc: Exception):
    if isinstance(exc, FileNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/projects/{project_id}/asset-plan", status_code=201)
def build_asset_plan(project_id: str, payload: BuildAssetPlanRequest):
    try:
        store, provider_store = _stores()
        project = store.get_project(project_id)
        board = None
        board_store = reference_board.ReferenceBoardStore(project["directory"])
        if payload.reference_board_id:
            board = board_store.get(payload.reference_board_id)
        else:
            board = board_store.latest()
        return asset_plan.build_plan(
            store, project_id, reference_board=board, limit=payload.limit,
            provider_store=provider_store, use_provider=payload.use_provider)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/asset-plan")
def list_asset_plans(project_id: str, limit: int = 20):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"plans": _plan_store(store, project_id).list(limit)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/asset-plan/latest")
def latest_asset_plan(project_id: str):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"plan": _plan_store(store, project_id).latest()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/asset-plan/{plan_id}")
def get_asset_plan(project_id: str, plan_id: str):
    try:
        store, _ = _stores()
        return _plan_store(store, project_id).get(plan_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/select")
def select_asset(project_id: str, plan_id: str, payload: SelectAssetRequest):
    try:
        store, _ = _stores()
        return _plan_store(store, project_id).select(
            plan_id, payload.need_id, payload.asset_id, payload.selected_by)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/needs/{need_id}/replace")
def replace_asset(project_id: str, plan_id: str, need_id: str,
                  payload: ReplaceAssetRequest):
    try:
        store, _ = _stores()
        return _plan_store(store, project_id).replace(
            plan_id, need_id, payload.asset_id, payload.selected_by,
            note=payload.note)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/needs/{need_id}/reject")
def reject_asset(project_id: str, plan_id: str, need_id: str,
                 payload: RejectAssetRequest):
    try:
        store, _ = _stores()
        return _plan_store(store, project_id).reject(
            plan_id, need_id, payload.rejected_by, reason=payload.reason)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/accept")
def accept_asset_plan(project_id: str, plan_id: str, payload: AcceptPlanRequest):
    try:
        store, _ = _stores()
        return _plan_store(store, project_id).accept(
            plan_id, payload.accepted_by, note=payload.note,
            select_recommended=payload.select_recommended)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/needs/{need_id}/generate")
def generate_gap_asset(project_id: str, plan_id: str, need_id: str,
                       payload: GenerateGapRequest):
    try:
        store, provider_store = _stores()
        from game_api import get_generated_store

        project = store.get_project(project_id)
        plan = asset_plan.AssetPlanStore(project["directory"]).get(plan_id)
        need = next((item for item in plan.get("needs") or []
                     if item.get("id") == need_id), None)
        if need is None:
            raise KeyError(need_id)
        category = str(need.get("category") or "").lower()
        if category in ("texture", "material"):
            return gap_generation.generate_texture_gap(
                store, provider_store, get_generated_store(), project_id,
                plan_id, need_id, approved_by=payload.approved_by,
                estimated_cost=payload.estimated_cost,
                prompt=payload.prompt, resolution=payload.resolution,
                seamless=payload.seamless, tile_size=payload.tile_size)
        if category in ("3d", "model", "prop"):
            return gap_generation.generate_model_gap(
                store, provider_store, get_generated_store(), project_id,
                plan_id, need_id, approved_by=payload.approved_by,
                estimated_cost=payload.estimated_cost, prompt=payload.prompt,
                mode=payload.mode,
                geometry_resolution=payload.geometry_resolution,
                texture_resolution=payload.texture_resolution,
                should_remesh=payload.should_remesh,
                target_polycount=payload.target_polycount,
                target_height=payload.target_height)
        return gap_generation.generate_gap(
            store, provider_store, get_generated_store(), project_id,
            plan_id, need_id, approved_by=payload.approved_by,
            duration_seconds=payload.duration_seconds,
            estimated_cost=payload.estimated_cost, prompt=payload.prompt)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/asset-plan/{plan_id}/cast-dex")
def cast_dex_assets(project_id: str, plan_id: str, payload: CastDexRequest):
    try:
        store, _ = _stores()
        return dex_casting.cast_dex(
            store, project_id, plan_id, payload.need_ids,
            cast_by=payload.cast_by, allow_review=payload.allow_review)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)