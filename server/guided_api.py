"""Guided Create API (G1)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import api_errors
import blueprint
import guided_build
import guided_create
import guided_orchestrator
import providers

router = APIRouter(prefix="/api", tags=["guided-create"])

_store: guided_create.GuidedStore | None = None
_orchestrator_factory = lambda: guided_orchestrator.ProviderOrchestrator(
    _provider_store())


def get_store() -> guided_create.GuidedStore:
    global _store
    if _store is None:
        _store = guided_create.GuidedStore()
    return _store


def configure_store(store: guided_create.GuidedStore | None = None) -> None:
    global _store
    _store = store


def configure_orchestrator(factory=None) -> None:
    global _orchestrator_factory
    _orchestrator_factory = factory or (
        lambda: guided_orchestrator.ProviderOrchestrator())


def _orchestrator():
    return _orchestrator_factory()


def _project_store():
    from game_api import get_store
    return get_store()


def _provider_store():
    from game_api import get_provider_store
    return get_provider_store()


class CreateSessionRequest(BaseModel):
    message: Optional[str] = None
    provider: str = "deterministic"
    model: str = "guided-g1"


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class DecisionRequest(BaseModel):
    decision_id: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=400)


class ModeRequest(BaseModel):
    mode: str = Field(pattern="^(plan|build)$")


class ModelRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=200)


class GuidedPlanRequest(BaseModel):
    scope: Optional[str] = Field(default=None, max_length=32)
    target_platforms: Optional[list[str]] = None
    timeline_weeks: Optional[int] = Field(default=None, ge=1, le=520)
    team_size: Optional[int] = Field(default=None, ge=1, le=200)
    multiplayer: Optional[bool] = None
    art_style: Optional[str] = Field(default=None, max_length=240)
    engine_preference: Optional[str] = Field(default=None, max_length=32)
    budget_usd: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    capabilities: Optional[list[str]] = None
    capability_modules: dict[str, str] = Field(default_factory=dict)
    auto_capabilities: bool = True


class ApprovePlanRequest(BaseModel):
    approved_by: str = Field(default="Studio Owner", min_length=2, max_length=120)


class BuildPrepareRequest(BaseModel):
    target: str = Field(default="windows", min_length=3, max_length=20)


class BuildActionRequest(BaseModel):
    action: str = Field(min_length=3, max_length=40)
    target: str = Field(default="windows", min_length=3, max_length=20)
    approved: bool = False
    instructions: str = Field(default="", max_length=4000)


class CheckpointRequest(BaseModel):
    label: Optional[str] = Field(default=None, max_length=120)


class RewindRequest(BaseModel):
    checkpoint_id: str = Field(min_length=3, max_length=80)


class ForkRequest(BaseModel):
    checkpoint_id: Optional[str] = Field(default=None, max_length=80)
    label: Optional[str] = Field(default=None, max_length=120)


class ShelfSelectRequest(BaseModel):
    skip: bool = False
    capabilities: list[str] = Field(default_factory=list, max_length=40)
    modules: list[str] = Field(default_factory=list, max_length=60)
    playbooks: list[str] = Field(default_factory=list, max_length=20)
    assets: list[str] = Field(default_factory=list, max_length=40)


class CreateProjectRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    blueprint: dict[str, Any]
    directory: Optional[str] = None


def _fail(exc: Exception):
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=f"guided session not found: {exc}") from exc
    api_errors.fail(exc)


def _session_response(session: dict) -> dict:
    return {"session": session, "summary": guided_create.summary(session)}


@router.get("/guided/models")
def guided_models():
    try:
        routes = _provider_store().get_routes()
        models = [{"id": "guided-g1", "provider": "deterministic",
                   "label": "Deterministic interviewer (fallback)",
                   "mode": "local"}]
        seen = set()
        for role, route in routes.items():
            if role not in ("planner", "designer", "coder", "vision_critic"):
                continue
            provider = str(route.get("provider") or "")
            model = str(route.get("model") or "")
            if not provider or not model:
                continue
            key = (provider, model)
            if key in seen:
                continue
            seen.add(key)
            models.append({"id": model, "provider": provider,
                           "label": f"{provider} / {model}",
                           "role": role, "mode": route.get("mode")})
        return {"models": models, "deterministic": True,
                "default": {"provider": "deterministic", "model": "guided-g1"},
                "interview": guided_create.interview_flow(),
                "note": "G2 runs the selected provider model in plan mode; invalid output falls back to the deterministic interviewer."}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions", status_code=201)
def create_session(payload: CreateSessionRequest):
    try:
        session = guided_create.create_session(
            get_store(), message=payload.message,
            provider=payload.provider, model=payload.model,
            orchestrator=_orchestrator())
        return _session_response(session)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/guided/sessions")
def list_sessions(limit: int = 30):
    try:
        sessions = []
        for session in get_store().list(limit=max(1, min(100, limit))):
            sessions.append({
                "id": session.get("id"),
                "status": session.get("status"),
                "updated_at": session.get("updated_at"),
                "name": (session.get("draft") or {}).get("name"),
                "mode": session.get("mode"),
                "project_id": session.get("project_id"),
                "label": session.get("label"),
                "checkpoints": len(session.get("checkpoints") or []),
            })
        return {"sessions": sessions}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/guided/sessions/{session_id}")
def get_session(session_id: str):
    try:
        return _session_response(get_store().get(session_id))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/messages")
def send_message(session_id: str, payload: MessageRequest):
    try:
        session = guided_create.post_message(
            get_store(), session_id, payload.text, orchestrator=_orchestrator())
        return _session_response(session)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/decision")
def apply_decision(session_id: str, payload: DecisionRequest):
    try:
        session = guided_create.answer_decision(
            get_store(), session_id, payload.decision_id, payload.value,
            orchestrator=_orchestrator())
        return _session_response(session)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/guided/sessions/{session_id}/shelf")
def get_shelf(session_id: str):
    try:
        session = get_store().get(session_id)
        return {"shelf": session.get("shelf"),
                "selection": (session.get("draft") or {}).get("shelf")}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/shelf")
def select_shelf(session_id: str, payload: ShelfSelectRequest):
    try:
        selection = {"capabilities": payload.capabilities, "modules": payload.modules,
                     "playbooks": payload.playbooks, "assets": payload.assets}
        return _session_response(guided_create.select_shelf(
            get_store(), session_id, selection, skip=payload.skip))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/shelf/refresh")
def refresh_shelf(session_id: str):
    try:
        return _session_response(guided_create.refresh_shelf(get_store(), session_id))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/mode")
def set_mode(session_id: str, payload: ModeRequest):
    try:
        return _session_response(guided_create.set_mode(
            get_store(), session_id, payload.mode))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/model")
def set_model(session_id: str, payload: ModelRequest):
    try:
        return _session_response(guided_create.set_model(
            get_store(), session_id, payload.provider, payload.model))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/plan")
def plan_session(session_id: str, payload: GuidedPlanRequest | None = None):
    try:
        payload = payload or GuidedPlanRequest()
        constraints = payload.model_dump(exclude_none=True)
        session = guided_create.resolve_plan(
            get_store(), session_id, constraints=constraints,
            provider_store=_provider_store(),
            capabilities=payload.capabilities,
            capability_modules=payload.capability_modules,
            auto_capabilities=payload.auto_capabilities)
        return {
            "session": session,
            "summary": guided_create.summary(session),
            "plan": session.get("plan"),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/plan/approve")
def approve_plan(session_id: str, payload: ApprovePlanRequest | None = None):
    try:
        payload = payload or ApprovePlanRequest()
        session = guided_create.approve_plan(
            get_store(), session_id, approved_by=payload.approved_by)
        return {"session": session, "summary": guided_create.summary(session),
                "plan": session.get("plan")}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/build/prepare")
def prepare_build(session_id: str, payload: BuildPrepareRequest | None = None):
    try:
        payload = payload or BuildPrepareRequest()
        session = get_store().get(session_id)
        session = guided_build.prepare_build(
            session, target=payload.target, project_store=_project_store(),
            provider_store=_provider_store())
        get_store().save(session)
        return {"session": session, "summary": guided_create.summary(session),
                "build": guided_build.summary(session)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/build")
def run_build(session_id: str, payload: BuildActionRequest):
    try:
        session = get_store().get(session_id)
        session = guided_build.run_action(
            session, payload.action, target=payload.target,
            approved=payload.approved, project_store=_project_store(),
            instructions=payload.instructions, provider_store=_provider_store())
        get_store().save(session)
        return {"session": session, "summary": guided_create.summary(session),
                "build": guided_build.summary(session)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/guided/sessions/{session_id}/checkpoints")
def guided_checkpoints(session_id: str):
    try:
        session = get_store().get(session_id)
        return {"checkpoints": guided_create.list_checkpoints(session),
                "seq": int(session.get("checkpoint_seq") or 0)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/checkpoints")
def guided_checkpoint(session_id: str, payload: CheckpointRequest | None = None):
    try:
        payload = payload or CheckpointRequest()
        session = guided_create.create_checkpoint(
            get_store(), session_id, payload.label or "manual checkpoint")
        return {
            "session": session,
            "summary": guided_create.summary(session),
            "checkpoints": guided_create.list_checkpoints(session),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/rewind")
def guided_rewind(session_id: str, payload: RewindRequest):
    try:
        session = guided_create.rewind_to_checkpoint(
            get_store(), session_id, payload.checkpoint_id)
        return {"session": session, "summary": guided_create.summary(session),
                "checkpoints": guided_create.list_checkpoints(session)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/fork")
def guided_fork(session_id: str, payload: ForkRequest | None = None):
    try:
        payload = payload or ForkRequest()
        session = guided_create.fork_session(
            get_store(), session_id, checkpoint_id=payload.checkpoint_id,
            label=payload.label)
        return {"session": session, "summary": guided_create.summary(session),
                "checkpoints": guided_create.list_checkpoints(session)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/resume")
def guided_resume(session_id: str):
    try:
        session = guided_create.resume_session(get_store(), session_id)
        return {"session": session, "summary": guided_create.summary(session)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/guided/sessions/{session_id}/create", status_code=201)
def create_project(session_id: str, payload: CreateProjectRequest):
    try:
        session = get_store().get(session_id)
        if session.get("status") == "created" and session.get("project_id"):
            raise ValueError("this guided session already created a project")
        # The server, not the client, owns what was chosen on the shelf: a
        # client-sent x-shelf is replaced, or dropped when nothing was chosen.
        payload.blueprint.pop("x-shelf", None)
        shelf_choice = guided_create.blueprint_shelf(session)
        if shelf_choice:
            payload.blueprint["x-shelf"] = shelf_choice
        report = blueprint.validate_blueprint(payload.blueprint)
        if not report.ok:
            raise blueprint.BlueprintValidationError(
                "guided blueprint is invalid", report)
        name = (payload.name or (session.get("draft") or {}).get("name")
                or "Untitled game").strip()
        project = _project_store().create_project(
            name, payload.blueprint, directory=payload.directory or None)
        audit = _project_store().run_audit(project["id"], project["revision"])
        session["status"] = "created"
        session["project_id"] = project["id"]
        session["messages"].append(guided_create.new_message(
            "assistant",
            f"Project {project['id']} created. Audit {audit.get('audit_id')} is "
            f"{audit.get('status')} ({audit.get('summary', {}).get('passed', 0)} pass, "
            f"{audit.get('summary', {}).get('failed', 0)} fail).",
            kind="result",
            payload={"project_id": project["id"], "audit_id": audit.get("audit_id"),
                     "audit_status": audit.get("status")},
        ))
        get_store().save(session)
        return {"session": session, "summary": guided_create.summary(session),
                "project": project, "audit": audit}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)