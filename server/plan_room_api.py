"""Plan Room API: engine choice, template, scope, tests, and approval."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import api_errors
import plan_room
import providers

router = APIRouter(prefix="/api", tags=["plan-room"])


class PlanRequest(BaseModel):
    intent: str = Field(min_length=3, max_length=4000)
    scope: str = Field(default="vertical_slice", min_length=3, max_length=32)
    target_platforms: list[str] = Field(default_factory=lambda: ["windows"])
    timeline_weeks: int = Field(default=12, ge=1, le=520)
    team_size: int = Field(default=4, ge=1, le=200)
    multiplayer: bool = False
    art_style: str = Field(default="", max_length=240)
    engine_preference: Optional[str] = Field(default=None, max_length=32)
    capabilities: Optional[list[str]] = Field(default=None, max_length=32)
    capability_modules: dict[str, str] = Field(default_factory=dict)
    auto_capabilities: bool = True
    max_tokens: int = Field(default=plan_room.DEFAULT_MAX_TOKENS,
                            ge=200, le=plan_room.MAX_TOKENS_LIMIT)
    estimated_cost: float = Field(default=0.0, ge=0.0, le=1000.0)
    use_provider: bool = True


class AssemblyRequest(BaseModel):
    capabilities: list[str] = Field(default_factory=list, max_length=32)
    modules: dict[str, str] = Field(default_factory=dict)


class ApprovePlanRequest(BaseModel):
    approved_by: str = Field(min_length=2, max_length=120)


class ApplyPlanRequest(BaseModel):
    applied_by: str = Field(min_length=2, max_length=120)
    run_audit: bool = True


def _stores():
    from game_api import get_provider_store, get_store

    store = get_store()
    return store, get_provider_store()


def _plan_store(store):
    return plan_room.PlanRoomStore(getattr(store, "db_path", None))


def _fail(exc: Exception):
    api_errors.fail(exc, extra=(
        (plan_room.PlanRoomError, 400),
        (providers.ProviderError, 400),
    ))


@router.get("/plan-room/status")
def plan_room_status(project_id: str):
    try:
        store, provider_store = _stores()
        return plan_room.status(store, provider_store, project_id,
                                plan_store=_plan_store(store))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/plan-room/plans", status_code=201)
def create_plan(project_id: str, payload: PlanRequest):
    try:
        store, provider_store = _stores()
        return plan_room.generate(
            store, provider_store, project_id, payload.intent,
            constraints={
                "scope": payload.scope,
                "target_platforms": payload.target_platforms,
                "timeline_weeks": payload.timeline_weeks,
                "team_size": payload.team_size,
                "multiplayer": payload.multiplayer,
                "art_style": payload.art_style,
                "engine_preference": payload.engine_preference,
            },
            max_tokens=payload.max_tokens,
            estimated_cost=payload.estimated_cost,
            use_provider=payload.use_provider,
            capabilities=payload.capabilities,
            capability_modules=payload.capability_modules,
            auto_capabilities=payload.auto_capabilities,
            plan_store=_plan_store(store),
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/plan-room/plans")
def list_plans(project_id: str, limit: int = 20):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"plans": _plan_store(store).list(project_id, limit)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/plan-room/plans/latest")
def latest_plan(project_id: str):
    try:
        store, _ = _stores()
        store.get_project(project_id)
        return {"plan": _plan_store(store).latest(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/plan-room/plans/{plan_id}")
def get_plan(project_id: str, plan_id: str):
    try:
        store, _ = _stores()
        return _plan_store(store).get(project_id, plan_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/plan-room/plans/{plan_id}/apply")
def apply_plan(project_id: str, plan_id: str, payload: ApplyPlanRequest):
    try:
        store, _ = _stores()
        return plan_room.apply_plan(
            store, project_id, plan_id, payload.applied_by,
            plan_store=_plan_store(store), run_audit=payload.run_audit)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/plan-room/plans/{plan_id}/assembly")
def update_assembly(project_id: str, plan_id: str, payload: AssemblyRequest):
    try:
        store, _ = _stores()
        return plan_room.update_assembly(
            store, project_id, plan_id,
            capabilities=payload.capabilities,
            modules=payload.modules,
            plan_store=_plan_store(store))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/plan-room/plans/{plan_id}/approve")
def approve_plan(project_id: str, plan_id: str, payload: ApprovePlanRequest):
    try:
        store, _ = _stores()
        return _plan_store(store).approve(project_id, plan_id, payload.approved_by)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)