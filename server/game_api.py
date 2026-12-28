"""
Cinti DEX - Game Template API.

Phase 1 endpoints: blueprint validation (layers 1-3), revision storage,
completeness audit runs, and the approval contract.

Mounted by app.py at /api.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import blueprint
import casting
import model_catalog
import providers
import provider_smoke
import composition as composition_module
import godot_adapter as godot_adapter_module
import godot_clean as godot_clean_module
import bevy_adapter as bevy_adapter_module
import bevy_clean as bevy_clean_module
import unreal_adapter as unreal_adapter_module
import unreal_clean as unreal_clean_module
import engine_capture
import clean_build as clean_build_module
import artifact_smoke as artifact_smoke_module
import wsl_clean as wsl_clean_module
import wsl_unity_build as wsl_unity_build_module
import docker_clean as docker_clean_module
import release_verify
import macos_verify


router = APIRouter(prefix="/api", tags=["game-templates"])

from game_api_state import (
    _fail,
    configure_artifact_smoke,
    configure_bevy,
    configure_bevy_clean,
    configure_clean_build,
    configure_docker_clean,
    configure_godot,
    configure_godot_clean,
    configure_queue_controller,
    configure_release_play,
    configure_release_verify,
    configure_store,
    configure_unity,
    configure_unreal,
    configure_unreal_clean,
    configure_wsl_clean,
    configure_wsl_unity_build,
    get_artifact_smoke_runner,
    get_bevy_adapter,
    get_bevy_clean_runner,
    get_clean_builder,
    get_docker_clean_runner,
    get_generated_store,
    get_godot_adapter,
    get_godot_clean_runner,
    get_harness,
    get_provider_store,
    get_queue_controller,
    get_release_play_runner,
    get_release_store,
    get_release_verify_runner,
    get_store,
    get_template_store,
    get_unity_adapter,
    get_unreal_adapter,
    get_unreal_clean_runner,
    get_wsl_clean_runner,
    get_wsl_unity_builder,
)

import game_api_harness
import game_api_state
import game_api_visual


def configure_provider_store(store=None) -> None:
    """Swap only the provider store (tests inject fakes through this)."""
    game_api_state.configure_provider_store(store)


def __getattr__(name):
    """Mirror the injectable state so callers can peek at ``_provider_store``."""
    return getattr(game_api_state, name)



class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    blueprint: dict[str, Any]
    directory: Optional[str] = None
    template_id: Optional[str] = None
    template_version: Optional[str] = None


class RevisionRequest(BaseModel):
    blueprint: dict[str, Any]


class ApproveRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)


class ValidateBlueprintRequest(BaseModel):
    blueprint: dict[str, Any]


class ValidateAuditRequest(BaseModel):
    audit: dict[str, Any]
    blueprint: Optional[dict[str, Any]] = None


class ValidateTemplateRequest(BaseModel):
    template: dict[str, Any]


class ProviderSmokeRequest(BaseModel):
    roles: Optional[list[str]] = None
    include_paid: bool = False
    timeout: float = Field(default=45.0, ge=5.0, le=180.0)


class ProviderConfigRequest(BaseModel):
    api_key: str = ""
    base_url: Optional[str] = None
    label: Optional[str] = None


class RoutesRequest(BaseModel):
    roles: dict[str, Any]


class BudgetRequest(BaseModel):
    budget: dict[str, Any]


class ReserveRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=40)
    category: str = Field(min_length=1, max_length=20)
    estimated_cost: float = Field(default=0, ge=0)
    note: str = ""


class SettleRequest(BaseModel):
    actual_cost: float = Field(default=0, ge=0)
    status: str = "completed"
    note: str = ""


class VoidRequest(BaseModel):
    note: str = ""


class GeneratedRegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source_path: str = Field(min_length=1)
    category: str = "other"
    kind: str = ""
    description: str = ""
    asset_id: Optional[str] = None
    licence_id: str = Field(min_length=1)
    provider: str = ""
    model: str = ""
    prompt: str = ""
    seed: Optional[Any] = None
    pipeline: str = ""
    tool: str = ""
    rights_note: str = ""
    tags: list[str] = Field(default_factory=list)
    engine_import: dict[str, Any] = Field(default_factory=dict)
    raw: bool = False
    normalised_path: Optional[str] = None
    normalisation: dict[str, Any] = Field(default_factory=dict)
    preview_path: Optional[str] = None
    perceptual_hash: str = ""
    width: Optional[int] = None
    height: Optional[int] = None
    poly_count: Optional[int] = None
    duration: Optional[float] = None
    milestone_id: str = ""
    feature_id: str = ""
    skill_ids: list[str] = Field(default_factory=list)


class ApproveGeneratedRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)
    version: Optional[int] = None
    normalised_path: Optional[str] = None
    normalisation: Optional[dict[str, Any]] = None


class RejectGeneratedRequest(BaseModel):
    rejected_by: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=500)
    version: Optional[int] = None


class SourceOnlyRequest(BaseModel):
    marked_by: str = Field(min_length=1, max_length=120)
    note: str = ""
    version: Optional[int] = None


class CastGeneratedRequest(BaseModel):
    asset_ids: list[str] = Field(default_factory=list)
    asset_id: Optional[str] = None
    feature_id: Optional[str] = None
    milestone_id: Optional[str] = None
    level_id: Optional[str] = None
    licence: Optional[dict[str, Any]] = None
    licences: list[dict[str, Any]] = Field(default_factory=list)
    engine_import: Optional[dict[str, Any]] = None
    overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)


class AcceptGapsRequest(BaseModel):
    check_ids: list[str] = Field(min_length=1)
    accepted_by: str = Field(min_length=1, max_length=120)
    rationale: str = Field(min_length=1, max_length=1000)
    review_date: str = Field(min_length=10, max_length=10)
    description: Optional[str] = Field(default=None, max_length=1000)


class PromoteTemplateRequest(BaseModel):
    template_id: Optional[str] = None
    version: str = "0.1.0"
    name: Optional[str] = None
    owner: Optional[str] = None
    genre: Optional[str] = None
    style: Optional[str] = None
    summary: Optional[str] = None
    changelog: Optional[str] = None
    license: Optional[str] = None
    previews: list[dict[str, Any]] = Field(default_factory=list)
    preview_captions: dict[str, str] = Field(default_factory=dict)
    known_limitations: Optional[list[str]] = None
    disk_mb: Optional[int] = None
    os: Optional[list[str]] = None


class TemplateApproveRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)


class TemplatePublishRequest(BaseModel):
    published_by: str = Field(min_length=1, max_length=120)


class CreateReleaseRequest(BaseModel):
    version: str = Field(min_length=1, max_length=40)
    platforms: list[str] = Field(min_length=1)
    artifacts: list[dict[str, Any]] = Field(min_length=1)
    media: list[dict[str, Any]] = Field(default_factory=list)
    release_notes: str = ""
    known_issues: list[str] = Field(default_factory=list)
    system_requirements: str = ""


class ReleasePublishRequest(BaseModel):
    published_by: str = Field(min_length=1, max_length=120)


class ReleaseVerifyRequest(BaseModel):
    platform: str = "windows"


class ReleasePlayRequest(BaseModel):
    platform: str = "linux"


class CreateProjectFromTemplateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    directory: Optional[str] = None


class CompositionUpdateRequest(BaseModel):
    document: dict


class UnityBuildRequest(BaseModel):
    target: str = "windows"


class SequenceBounds(BaseModel):
    count: int = Field(default=6, ge=engine_capture.MIN_SEQUENCE_FRAMES,
                       le=engine_capture.MAX_SEQUENCE_FRAMES)
    fps: float = Field(default=4.0, ge=engine_capture.MIN_SEQUENCE_FPS,
                       le=engine_capture.MAX_SEQUENCE_FPS)


class SequenceRequest(SequenceBounds):
    target: str = "windows"


class GodotSequenceRequest(SequenceRequest):
    fps: float = Field(default=6.0, ge=engine_capture.MIN_SEQUENCE_FPS,
                       le=engine_capture.MAX_SEQUENCE_FPS)


class BevySequenceRequest(SequenceRequest):
    pass


class UnitySequenceRequest(SequenceBounds):
    mode: str = Field(default="render", pattern="^(render|final)$")


class CleanBuildRequest(BaseModel):
    target: str = "windows"


class ArtifactSmokeRequest(BaseModel):
    target: str = "windows"
    artifact_path: Optional[str] = None
    keep: bool = False


class WslCleanRequest(BaseModel):
    target: str = "linux"
    artifact_path: Optional[str] = None
    keep: bool = False


class WslUnityBuildRequest(BaseModel):
    target: str = "linux"
    license_path: Optional[str] = None
    entitlement_path: Optional[str] = None
    keep: bool = False


class DockerCleanRequest(BaseModel):
    target: str = "linux"
    artifact_path: Optional[str] = None


class RunAuditRequest(BaseModel):
    audit_id: Optional[str] = None
    generated_by: str = "DEX completeness auditor 0.1.0"


# ---------------------------------------------------------------------------
# Validation-only endpoints (no project required)
# ---------------------------------------------------------------------------

@router.post("/game/validate/blueprint")
def validate_blueprint_endpoint(payload: ValidateBlueprintRequest):
    report = blueprint.validate_blueprint(payload.blueprint)
    return report.as_dict()


@router.post("/game/validate/audit")
def validate_audit_endpoint(payload: ValidateAuditRequest):
    report = blueprint.validate_audit(payload.audit, payload.blueprint)
    return report.as_dict()


@router.post("/game/validate/template")
def validate_template_endpoint(payload: ValidateTemplateRequest):
    report = blueprint.validate_template(payload.template)
    return report.as_dict()


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

@router.get("/projects")
def list_projects():
    return {"projects": get_store().list_projects()}


@router.post("/projects", status_code=201)
def create_project(payload: CreateProjectRequest):
    try:
        return get_store().create_project(
            payload.name,
            payload.blueprint,
            directory=payload.directory,
            template_id=payload.template_id,
            template_version=payload.template_version,
        )
    except Exception as exc:  # noqa: BLE001 - mapped to HTTP status
        _fail(exc)


@router.get("/projects/{project_id}")
def get_project(project_id: str):
    try:
        return get_store().get_project(project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/validate")
def validate_project_draft(project_id: str, payload: ValidateBlueprintRequest):
    try:
        get_store().get_project(project_id)
        report = blueprint.validate_blueprint(payload.blueprint)
        return report.as_dict()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Revisions
# ---------------------------------------------------------------------------

@router.get("/projects/{project_id}/revisions")
def list_revisions(project_id: str):
    try:
        return {"revisions": get_store().list_revisions(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/revisions/{revision}")
def get_revision(project_id: str, revision: int):
    try:
        return get_store().get_revision(project_id, revision)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/revisions", status_code=201)
def save_revision(project_id: str, payload: RevisionRequest):
    try:
        return get_store().save_revision(project_id, payload.blueprint)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/revisions/{revision}/approve")
def approve_revision(project_id: str, revision: int, payload: ApproveRequest):
    try:
        return get_store().approve_revision(project_id, revision, payload.approved_by)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Audits
# ---------------------------------------------------------------------------

@router.post("/projects/{project_id}/revisions/{revision}/audits", status_code=201)
def run_audit(project_id: str, revision: int, payload: RunAuditRequest | None = None):
    payload = payload or RunAuditRequest()
    try:
        return get_store().run_audit(
            project_id,
            revision,
            audit_id=payload.audit_id,
            generated_by=payload.generated_by,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/audits")
def list_audits(project_id: str):
    try:
        return {"audits": get_store().list_audits(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/audits/{audit_id}")
def get_audit(project_id: str, audit_id: str):
    try:
        return get_store().get_audit(project_id, audit_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/audits/{audit_id}/accept-gaps")
def accept_audit_gaps(project_id: str, audit_id: str, payload: AcceptGapsRequest):
    try:
        return get_store().accept_gaps(
            project_id, audit_id,
            check_ids=payload.check_ids,
            accepted_by=payload.accepted_by,
            rationale=payload.rationale,
            review_date=payload.review_date,
            description=payload.description,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Providers, routing, and spend
# ---------------------------------------------------------------------------

@router.get("/providers")
def list_providers():
    store = get_provider_store()
    return {
        "providers": store.list_providers(),
        "routes": store.get_routes(),
        "encryption": providers.ENCRYPTION_MODE,
        "provider_modes": model_catalog.PROVIDER_MODES,
        "role_kinds": model_catalog.ROLE_KINDS,
    }


@router.post("/providers/smoke")
def smoke_providers(payload: ProviderSmokeRequest | None = None):
    payload = payload or ProviderSmokeRequest()
    try:
        return provider_smoke.smoke(
            get_provider_store(), roles=payload.roles,
            include_paid=payload.include_paid, timeout=payload.timeout)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/providers/routing")
def get_routing():
    return {"roles": get_provider_store().get_routes()}


@router.put("/providers/routing")
def set_routing(payload: RoutesRequest):
    try:
        return {"roles": get_provider_store().set_routes(payload.roles)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.put("/providers/{provider}")
def configure_provider(provider: str, payload: ProviderConfigRequest):
    try:
        return get_provider_store().configure_provider(
            provider, payload.api_key, payload.base_url, payload.label
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.delete("/providers/{provider}")
def remove_provider(provider: str):
    try:
        get_provider_store().remove_provider(provider)
        return {"provider": provider, "configured": False}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/providers/{provider}/test")
def test_provider(provider: str):
    try:
        return get_provider_store().test_connection(provider)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/providers/{provider}/models")
def provider_models(provider: str):
    try:
        return get_provider_store().discover_models(provider)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/providers/{provider}/model-settings")
def provider_model_settings(provider: str, model: str):
    try:
        return get_provider_store().model_settings(provider, model)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Project budget and spend ledger
# ---------------------------------------------------------------------------

def _project_document(project_id: str) -> tuple[dict, dict]:
    project = get_store().get_project(project_id)
    if not project.get("blueprint"):
        raise KeyError(project_id)
    return project, project["blueprint"]


@router.get("/projects/{project_id}/budget")
def get_budget(project_id: str):
    try:
        project, document = _project_document(project_id)
        budget = ((document.get("production") or {}).get("budget") or {})
        spend = get_provider_store().spend_summary(project_id)
        return {"project_id": project_id, "revision": project.get("revision"),
                "budget": budget, "spend": spend}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.put("/projects/{project_id}/budget")
def set_budget(project_id: str, payload: BudgetRequest):
    """Budgets live in the blueprint; changing one creates a new draft revision."""
    try:
        _, document = _project_document(project_id)
        candidate = json.loads(json.dumps(document))
        candidate.setdefault("production", {})["budget"] = payload.budget
        revision = get_store().save_revision(project_id, candidate)
        return {"revision": revision, "budget": payload.budget}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/spend")
def get_spend(project_id: str):
    try:
        _project_document(project_id)
        return get_provider_store().list_spend(project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/spend/reserve", status_code=201)
def reserve_spend(project_id: str, payload: ReserveRequest):
    try:
        _, document = _project_document(project_id)
        return get_provider_store().reserve(
            document,
            project_id=project_id,
            job_id=payload.job_id,
            role=payload.role,
            category=payload.category,
            estimated_cost=payload.estimated_cost,
            note=payload.note,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/spend/{job_id}/settle")
def settle_spend(project_id: str, job_id: str, payload: SettleRequest):
    try:
        _project_document(project_id)
        return get_provider_store().settle(
            project_id, job_id, payload.actual_cost, payload.status, payload.note
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/spend/{job_id}/void")
def void_spend(project_id: str, job_id: str, payload: VoidRequest | None = None):
    payload = payload or VoidRequest()
    try:
        _project_document(project_id)
        return get_provider_store().void(project_id, job_id, payload.note)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Generated assets: ingest, review, approve/reject
# ---------------------------------------------------------------------------

@router.get("/generated")
def list_generated(status: Optional[str] = None,
                   project: Optional[str] = None,
                   category: Optional[str] = None):
    try:
        return {"assets": get_generated_store().list(
            project_id=project, status=status, category=category
        )}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/generated", status_code=201)
def register_generated(project_id: str, payload: GeneratedRegisterRequest):
    try:
        return get_generated_store().register(project_id, payload.model_dump())
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/generated")
def list_project_generated(project_id: str, status: Optional[str] = None,
                           category: Optional[str] = None):
    try:
        get_store().get_project(project_id)
        return {"assets": get_generated_store().list(
            project_id=project_id, status=status, category=category
        )}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/generated/castable")
def list_castable_generated(project_id: str):
    try:
        get_store().get_project(project_id)
        return {"assets": casting.castable(get_store(), get_generated_store(), project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/generated/{asset_id}")
def get_generated(project_id: str, asset_id: str):
    try:
        get_store().get_project(project_id)
        return get_generated_store().get(project_id, asset_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/generated/{asset_id}/preview")
def generated_preview(project_id: str, asset_id: str, version: Optional[int] = None):
    try:
        get_store().get_project(project_id)
        path = get_generated_store().preview_file(project_id, asset_id, version)
        return FileResponse(str(path))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/generated/{asset_id}/file")
def generated_file(project_id: str, asset_id: str, version: Optional[int] = None):
    try:
        get_store().get_project(project_id)
        path = get_generated_store().final_file(project_id, asset_id, version)
        return FileResponse(str(path))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/generated/{asset_id}/approve")
def approve_generated(project_id: str, asset_id: str, payload: ApproveGeneratedRequest):
    try:
        get_store().get_project(project_id)
        return get_generated_store().approve(
            project_id, asset_id, payload.approved_by,
            version=payload.version,
            normalised_path=payload.normalised_path,
            normalisation=payload.normalisation,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/generated/{asset_id}/reject")
def reject_generated(project_id: str, asset_id: str, payload: RejectGeneratedRequest):
    try:
        get_store().get_project(project_id)
        return get_generated_store().reject(
            project_id, asset_id, payload.rejected_by, payload.reason,
            version=payload.version,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/generated/{asset_id}/source-only")
def source_only_generated(project_id: str, asset_id: str, payload: SourceOnlyRequest):
    try:
        get_store().get_project(project_id)
        return get_generated_store().mark_source_only(
            project_id, asset_id, payload.marked_by, payload.note,
            version=payload.version,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/generated/cast")
def cast_generated_assets(project_id: str, payload: CastGeneratedRequest):
    try:
        return casting.cast_generated(
            get_store(), get_generated_store(), project_id, payload.model_dump()
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Template promotion and lifecycle
# ---------------------------------------------------------------------------

@router.post("/projects/{project_id}/templates", status_code=201)
def promote_template(project_id: str, payload: PromoteTemplateRequest):
    try:
        return get_template_store().create_candidate(
            get_store(), project_id, payload.model_dump()
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/templates")
def list_templates():
    try:
        return {"templates": get_template_store().list_templates()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/templates/{template_id}")
def get_template(template_id: str):
    try:
        return get_template_store().get_template(template_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/templates/{template_id}/versions/{version}")
def get_template_version(template_id: str, version: str):
    try:
        return get_template_store().get_version(template_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/templates/{template_id}/versions/{version}/kit")
def download_template_kit(template_id: str, version: str):
    try:
        path = get_template_store().kit_path(template_id, version)
        return FileResponse(str(path), filename=f"{template_id}-{version}.zip",
                            media_type="application/zip")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/templates/{template_id}/versions/{version}/preview")
def template_preview(template_id: str, version: str):
    try:
        path = get_template_store().preview_path(template_id, version)
        return FileResponse(str(path))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/templates/{template_id}/versions/{version}/approve")
def approve_template(template_id: str, version: str, payload: TemplateApproveRequest):
    try:
        return get_template_store().approve(
            get_store(), template_id, version, payload.approved_by
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/templates/{template_id}/versions/{version}/publish")
def publish_template(template_id: str, version: str, payload: TemplatePublishRequest):
    try:
        return get_template_store().publish(
            get_store(), template_id, version, payload.published_by
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/templates/{template_id}/versions/{version}/deprecate")
def deprecate_template(template_id: str, version: str):
    try:
        return get_template_store().deprecate(template_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


def _template_post_create(project: dict) -> dict:
    """Run the engine import/generate step for a newly created template project."""
    engine = str(((project.get("blueprint") or {}).get("engine") or {}).get("name")
                 or "").lower()
    project_id = project.get("id")
    try:
        if engine == "unity":
            result = get_unity_adapter().generate(get_store(), project_id)
            action = "generate"
        elif engine == "godot":
            result = get_godot_adapter().import_assets(get_store(), project_id)
            action = "import"
        elif engine == "unreal":
            result = get_unreal_adapter().import_assets(get_store(), project_id)
            action = "import"
        elif engine == "bevy":
            result = get_bevy_adapter().import_assets(get_store(), project_id)
            action = "import"
        else:
            return {"ok": False, "engine": engine, "action": "none",
                    "error": f"no engine adapter for {engine or 'unknown'}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "engine": engine, "action": "import",
                "error": str(exc)}
    counts = result.get("counts") or {}
    errors = result.get("import_errors") or result.get("errors") or []
    adapter_ok = result.get("ok")
    ok = adapter_ok if isinstance(adapter_ok, bool) else not errors
    return {
        "ok": ok,
        "engine": engine,
        "action": action,
        "imported_assets": result.get("imported_assets"),
        "imported_models": (result.get("imported_models") or counts.get("models")
                            or result.get("models")),
        "imported_textures": (result.get("imported_textures") or counts.get("textures")
                              or result.get("textures")),
        "import_errors": [] if ok else errors,
        "import_warnings": errors if ok else [],
    }


@router.post("/templates/{template_id}/versions/{version}/create-project", status_code=201)
def create_project_from_template(template_id: str, version: str,
                                 payload: CreateProjectFromTemplateRequest):
    try:
        return get_template_store().create_project(
            get_store(), template_id, version, payload.model_dump(),
            post_create=_template_post_create,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Releases, release gate, and final reports
# ---------------------------------------------------------------------------

@router.get("/releases")
def list_all_releases():
    try:
        return {"releases": get_release_store().list_releases()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases")
def list_project_releases(project_id: str):
    try:
        get_store().get_project(project_id)
        return {"releases": get_release_store().list_releases(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases", status_code=201)
def create_release(project_id: str, payload: CreateReleaseRequest):
    try:
        return get_release_store().create_release(
            get_store(), project_id, payload.model_dump()
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}")
def get_release(project_id: str, version: str):
    try:
        get_store().get_project(project_id)
        return get_release_store().get_release(project_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/gate")
def run_release_gate(project_id: str, version: str):
    try:
        return get_release_store().run_gate(get_store(), project_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/verify")
def verify_release_artifact(project_id: str, version: str,
                            payload: ReleaseVerifyRequest | None = None):
    payload = payload or ReleaseVerifyRequest()
    try:
        project = get_store().get_project(project_id)
        release = get_release_store().get_release(project_id, version)
        return release_verify.verify(
            project, release, payload.platform,
            runner=get_release_verify_runner(),
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/play")
def play_release_artifact(project_id: str, version: str,
                          payload: ReleasePlayRequest | None = None):
    payload = payload or ReleasePlayRequest()
    try:
        project = get_store().get_project(project_id)
        release = get_release_store().get_release(project_id, version)
        return release_verify.verify_play(
            project, release, payload.platform,
            wsl_runner=get_release_play_runner(),
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/verification")
def get_release_verification(project_id: str, version: str,
                             platform: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        if platform:
            record = release_verify.latest_record(
                project["directory"], version, platform)
            if record is None:
                raise FileNotFoundError(
                    f"no {platform} verification for {version}")
            return record
        records = {}
        for name in sorted(set(release_verify.PLATFORMS) | {"linux-live"}):
            record = release_verify.latest_record(
                project["directory"], version, name)
            if record:
                records[name] = record
        return {"verification": records}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/report")
def generate_release_report(project_id: str, version: str):
    try:
        return get_release_store().generate_report(get_store(), project_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/publish")
def publish_release(project_id: str, version: str, payload: ReleasePublishRequest):
    try:
        return get_release_store().publish(
            get_store(), project_id, version, payload.published_by
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/releases/{version}/archive")
def archive_release(project_id: str, version: str):
    try:
        return get_release_store().archive(project_id, version)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/report/html")
def release_report_html(project_id: str, version: str):
    try:
        path = get_release_store().report_path(project_id, version, "html")
        return FileResponse(str(path), media_type="text/html")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/report/media/{filename}")
def release_report_media(project_id: str, version: str, filename: str):
    """Serve a report's copied media next to its HTML (relative media/ links)."""
    try:
        release = get_release_store().get_release(project_id, version)
        report = release.get("report") or {}
        media_dir = Path(report.get("media_path") or "").resolve()
        if not media_dir.is_dir():
            raise FileNotFoundError("report media folder is missing")
        target = (media_dir / filename).resolve()
        if target.parent != media_dir:
            raise HTTPException(status_code=400, detail="path escapes the report media folder")
        if not target.is_file():
            raise FileNotFoundError(f"report media not found: {filename}")
        return FileResponse(str(target))
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/report/pdf")
def release_report_pdf(project_id: str, version: str):
    try:
        path = get_release_store().report_path(project_id, version, "pdf")
        return FileResponse(str(path), media_type="application/pdf",
                            filename=f"{project_id}-{version}-report.pdf")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/report/REPORT.pdf")
def release_report_pdf_relative(project_id: str, version: str):
    """Compatibility URL for the report footer's relative REPORT.pdf link."""
    return release_report_pdf(project_id, version)


@router.get("/projects/{project_id}/releases/{version}/report/stats")
def release_report_stats(project_id: str, version: str):
    try:
        path = get_release_store().report_path(project_id, version, "stats")
        return FileResponse(str(path), media_type="application/json")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/checksums")
def release_checksums(project_id: str, version: str):
    try:
        path = get_release_store().checksums_path(project_id, version)
        return FileResponse(str(path), media_type="text/plain")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/releases/{version}/artifacts/{index}")
def release_artifact(project_id: str, version: str, index: int):
    try:
        path = get_release_store().artifact_path(project_id, version, index)
        return FileResponse(str(path))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Unity adapter and harness
# ---------------------------------------------------------------------------

@router.get("/projects/{project_id}/composition")
def get_composition(project_id: str):
    try:
        project = get_store().get_project(project_id)
        document, source, path = composition_module.resolve(project["directory"])
        return {
            "project_id": project_id,
            "source": source,
            "override_path": path,
            "document": document,
            "issues": composition_module.validate(document),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.put("/projects/{project_id}/composition")
def put_composition(project_id: str, payload: CompositionUpdateRequest):
    try:
        project = get_store().get_project(project_id)
        path = composition_module.write_override(project["directory"], payload.document)
        return {
            "project_id": project_id,
            "source": "project",
            "override_path": str(path),
            "document": payload.document,
            "issues": [],
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.delete("/projects/{project_id}/composition")
def delete_composition(project_id: str):
    try:
        project = get_store().get_project(project_id)
        removed = composition_module.clear_override(project["directory"])
        document, source, path = composition_module.resolve(project["directory"])
        return {
            "project_id": project_id,
            "removed": removed,
            "source": source,
            "override_path": path,
            "document": document,
            "issues": [],
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unity/generate")
def unity_generate(project_id: str):
    try:
        return get_unity_adapter().generate(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unity/build")
def unity_build(project_id: str, payload: UnityBuildRequest | None = None):
    payload = payload or UnityBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in {"windows", "webgl", "linux", "macos"}:
        raise HTTPException(status_code=400, detail=f"unsupported Unity build target: {target}")
    try:
        return get_unity_adapter().build(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unity/screenshot")
def unity_screenshot(project_id: str, mode: str = "final"):
    try:
        return get_unity_adapter().screenshot(get_store(), project_id, mode=mode)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unity/sequence")
def unity_sequence(project_id: str,
                   payload: UnitySequenceRequest | None = None):
    payload = payload or UnitySequenceRequest()
    try:
        return get_unity_adapter().sequence(
            get_store(), project_id,
            count=payload.count, fps=payload.fps, mode=payload.mode)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unity/webgl/smoke")
def unity_webgl_smoke(project_id: str):
    try:
        return get_unity_adapter().webgl_smoke(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/generate")
def godot_generate(project_id: str):
    try:
        return get_godot_adapter().generate(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/import")
def godot_import(project_id: str):
    try:
        return get_godot_adapter().import_assets(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/build")
def godot_build(project_id: str, payload: UnityBuildRequest | None = None):
    payload = payload or UnityBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in godot_adapter_module.SUPPORTED_TARGETS:
        raise HTTPException(status_code=400, detail=f"unsupported Godot build target: {target}")
    try:
        return get_godot_adapter().build(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/smoke")
def godot_smoke(project_id: str):
    try:
        return get_godot_adapter().smoke(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/screenshot")
def godot_screenshot(project_id: str):
    try:
        return get_godot_adapter().screenshot(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/sequence")
def godot_sequence(project_id: str,
                   payload: GodotSequenceRequest | None = None):
    payload = payload or GodotSequenceRequest()
    try:
        return get_godot_adapter().sequence(
            get_store(), project_id,
            count=payload.count, fps=payload.fps, target=payload.target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/godot/status")
def godot_status(project_id: str):
    try:
        return get_godot_adapter().status(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot/macos-verify")
def godot_macos_verify(project_id: str):
    try:
        return macos_verify.verify(get_store().get_project(project_id))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/godot/macos-verify/latest")
def godot_macos_verify_latest(project_id: str):
    try:
        project = get_store().get_project(project_id)
        record = macos_verify.latest_record(project["directory"])
        if record is None:
            raise FileNotFoundError("no macOS bundle verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/godot-clean-build")
def godot_clean_build_start(project_id: str,
                            payload: CleanBuildRequest | None = None):
    payload = payload or CleanBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in godot_clean_module.TARGETS:
        raise HTTPException(status_code=400,
                            detail=f"unsupported Godot clean-build target: {target}")
    try:
        return get_godot_clean_runner()(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/godot-clean-build/latest")
def godot_clean_build_latest(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = godot_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Godot clean-build verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal/generate")
def unreal_generate(project_id: str):
    try:
        return get_unreal_adapter().generate(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal/import")
def unreal_import(project_id: str):
    try:
        return get_unreal_adapter().import_assets(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal/build")
def unreal_build(project_id: str, payload: UnityBuildRequest | None = None):
    payload = payload or UnityBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in unreal_adapter_module.SUPPORTED_TARGETS:
        raise HTTPException(status_code=400, detail=f"unsupported Unreal build target: {target}")
    try:
        return get_unreal_adapter().build(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal/smoke")
def unreal_smoke(project_id: str):
    try:
        return get_unreal_adapter().smoke(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal/screenshot")
def unreal_screenshot(project_id: str):
    try:
        return get_unreal_adapter().screenshot(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unreal/status")
def unreal_status(project_id: str):
    try:
        return get_unreal_adapter().status(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/generate")
def bevy_generate(project_id: str):
    try:
        return get_bevy_adapter().generate(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/import")
def bevy_import(project_id: str):
    try:
        return get_bevy_adapter().import_assets(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/build")
def bevy_build(project_id: str, payload: UnityBuildRequest | None = None):
    payload = payload or UnityBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in bevy_adapter_module.SUPPORTED_TARGETS:
        raise HTTPException(status_code=400,
                            detail=f"unsupported Bevy build target: {target}")
    try:
        return get_bevy_adapter().build(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/smoke")
def bevy_smoke(project_id: str):
    try:
        return get_bevy_adapter().smoke(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/screenshot")
def bevy_screenshot(project_id: str):
    try:
        return get_bevy_adapter().screenshot(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy/sequence")
def bevy_sequence(project_id: str,
                  payload: BevySequenceRequest | None = None):
    payload = payload or BevySequenceRequest()
    try:
        return get_bevy_adapter().sequence(
            get_store(), project_id,
            count=payload.count, fps=payload.fps, target=payload.target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/bevy/status")
def bevy_status(project_id: str):
    try:
        return get_bevy_adapter().status(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/bevy-clean-build")
def bevy_clean_build_start(project_id: str,
                           payload: CleanBuildRequest | None = None):
    payload = payload or CleanBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in bevy_clean_module.TARGETS:
        raise HTTPException(status_code=400,
                            detail=f"unsupported Bevy clean-build target: {target}")
    try:
        return get_bevy_clean_runner()(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/bevy-clean-build/latest")
def bevy_clean_build_latest(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = bevy_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Bevy clean-build verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/bevy-clean-build/artifact")
def bevy_clean_build_artifact(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = bevy_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Bevy clean-build verification")
        path = Path((record.get("artifact") or {}).get("path") or "")
        if not path.exists():
            raise FileNotFoundError("Bevy clean-build artifact missing")
        return FileResponse(str(path), media_type="application/zip", filename=path.name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/unreal-clean-build")
def unreal_clean_build_start(project_id: str,
                             payload: CleanBuildRequest | None = None):
    payload = payload or CleanBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in unreal_clean_module.TARGETS:
        raise HTTPException(status_code=400,
                            detail=f"unsupported Unreal clean-build target: {target}")
    try:
        return get_unreal_clean_runner()(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unreal-clean-build/latest")
def unreal_clean_build_latest(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = unreal_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Unreal clean-build verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/clean-build")
def clean_build_start(project_id: str, payload: CleanBuildRequest | None = None):
    payload = payload or CleanBuildRequest()
    target = (payload.target or "windows").lower()
    if target not in clean_build_module.TARGETS:
        raise HTTPException(status_code=400, detail=f"unsupported clean-build target: {target}")
    try:
        return get_clean_builder()(get_store(), project_id, target=target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/clean-build/latest")
def clean_build_latest(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = clean_build_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no clean-build verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/clean-build/targets")
def clean_build_targets(project_id: str):
    try:
        project = get_store().get_project(project_id)
        records = clean_build_module.latest_by_target(project["directory"])
        return {"targets": [
            {
                "target": target,
                "ok": bool(record.get("ok")),
                "clean_start": bool(record.get("clean_start")),
                "run_id": record.get("run_id"),
                "duration_seconds": record.get("duration_seconds"),
                "artifact": record.get("artifact"),
            }
            for target, record in sorted(records.items())
        ]}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/clean-build/artifact")
def clean_build_artifact(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = clean_build_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no clean-build verification")
        path = Path((record.get("artifact") or {}).get("path") or "")
        if not path.exists():
            raise FileNotFoundError("clean-build artifact missing")
        return FileResponse(str(path), media_type="application/zip", filename=path.name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/artifact-smoke")
def artifact_smoke_start(project_id: str, payload: ArtifactSmokeRequest | None = None):
    payload = payload or ArtifactSmokeRequest()
    target = (payload.target or "windows").lower()
    if target not in artifact_smoke_module.PLATFORMS:
        raise HTTPException(status_code=400, detail=f"unsupported artifact-smoke target: {target}")
    try:
        project = get_store().get_project(project_id)
        return get_artifact_smoke_runner()(
            project["directory"], target,
            artifact_path=payload.artifact_path, keep=payload.keep,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/artifact-smoke/latest")
def artifact_smoke_latest(project_id: str, target: str = "windows"):
    try:
        project = get_store().get_project(project_id)
        record = artifact_smoke_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no artifact smoke evidence")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/artifact-smoke/targets")
def artifact_smoke_targets(project_id: str):
    try:
        project = get_store().get_project(project_id)
        records = {}
        for target in sorted(artifact_smoke_module.PLATFORMS):
            record = artifact_smoke_module.latest_record(project["directory"], target)
            if record:
                records[target] = record
        return {"targets": [
            {
                "target": target,
                "ok": bool(record.get("ok")),
                "run_id": record.get("run_id"),
                "execution": (record.get("result") or {}).get("execution"),
                "duration_seconds": record.get("duration_seconds"),
                "error": record.get("error"),
            }
            for target, record in records.items()
        ]}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/wsl-clean")
def wsl_clean_start(project_id: str, payload: WslCleanRequest | None = None):
    payload = payload or WslCleanRequest()
    if (payload.target or "linux").lower() != "linux":
        raise HTTPException(status_code=400, detail="WSL clean verification supports linux only")
    try:
        project = get_store().get_project(project_id)
        return get_wsl_clean_runner()(
            project["directory"], artifact_path=payload.artifact_path, keep=payload.keep
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/wsl-clean/latest")
def wsl_clean_latest(project_id: str, target: str = "linux"):
    try:
        project = get_store().get_project(project_id)
        record = wsl_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no WSL clean-machine verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/wsl-unity-build")
def wsl_unity_build_start(project_id: str,
                          payload: WslUnityBuildRequest | None = None):
    payload = payload or WslUnityBuildRequest()
    if (payload.target or "linux").lower() != "linux":
        raise HTTPException(status_code=400, detail="guest Unity build supports linux only")
    try:
        project = get_store().get_project(project_id)
        kwargs = {"keep": payload.keep}
        if payload.license_path:
            kwargs["license_file"] = payload.license_path
        if payload.entitlement_path:
            kwargs["entitlement"] = payload.entitlement_path
        return get_wsl_unity_builder()(project["directory"], **kwargs)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/wsl-unity-build/latest")
def wsl_unity_build_latest(project_id: str, target: str = "linux"):
    try:
        project = get_store().get_project(project_id)
        record = wsl_unity_build_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no guest Unity build")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/docker-clean")
def docker_clean_start(project_id: str, payload: DockerCleanRequest | None = None):
    payload = payload or DockerCleanRequest()
    if (payload.target or "linux").lower() != "linux":
        raise HTTPException(status_code=400, detail="Docker clean verification supports linux only")
    try:
        project = get_store().get_project(project_id)
        return get_docker_clean_runner()(project["directory"],
                                         artifact_path=payload.artifact_path)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/docker-clean/latest")
def docker_clean_latest(project_id: str, target: str = "linux"):
    try:
        project = get_store().get_project(project_id)
        record = docker_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Docker clean-machine verification")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unity/webgl/smoke")
def unity_webgl_smoke_status(project_id: str):
    try:
        project = get_store().get_project(project_id)
        path = Path(project["directory"]) / "webgl" / "smoke.json"
        if not path.exists():
            raise FileNotFoundError("no WebGL smoke result")
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unity/webgl/smoke/screenshot")
def unity_webgl_smoke_screenshot(project_id: str):
    try:
        project = get_store().get_project(project_id)
        path = Path(project["directory"]) / "webgl" / "smoke.json"
        if not path.exists():
            raise FileNotFoundError("no WebGL smoke result")
        smoke = json.loads(path.read_text(encoding="utf-8"))
        shot = Path(smoke.get("screenshot_path") or "")
        if not shot.exists():
            raise FileNotFoundError("no WebGL smoke screenshot")
        return FileResponse(str(shot), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unity/screenshot/latest")
def unity_screenshot_latest(project_id: str):
    try:
        project = get_store().get_project(project_id)
        shots = sorted(
            (Path(project["directory"]) / "screenshots").glob("*.png"),
            key=lambda path: path.stat().st_mtime,
        )
        if not shots:
            raise FileNotFoundError("no screenshot captured")
        return FileResponse(str(shots[-1]), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/godot/screenshot/latest")
def godot_screenshot_latest(project_id: str):
    try:
        project = get_store().get_project(project_id)
        shots = sorted(
            (Path(project["directory"]) / "screenshots").glob("godot-*.png"),
            key=lambda path: path.stat().st_mtime,
        )
        if not shots:
            raise FileNotFoundError("no Godot screenshot captured")
        return FileResponse(str(shots[-1]), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unreal/screenshot/latest")
def unreal_screenshot_latest(project_id: str):
    try:
        project = get_store().get_project(project_id)
        shots = sorted(
            (Path(project["directory"]) / "screenshots").glob("unreal-*.png"),
            key=lambda path: path.stat().st_mtime,
        )
        if not shots:
            raise FileNotFoundError("no Unreal screenshot captured")
        return FileResponse(str(shots[-1]), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/bevy/screenshot/latest")
def bevy_screenshot_latest(project_id: str):
    try:
        project = get_store().get_project(project_id)
        shots = sorted(
            (Path(project["directory"]) / "screenshots").glob("bevy-*.png"),
            key=lambda path: path.stat().st_mtime,
        )
        if not shots:
            raise FileNotFoundError("no Bevy screenshot captured")
        return FileResponse(str(shots[-1]), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/godot-clean-build/artifact")
def godot_clean_build_artifact(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = godot_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Godot clean-build verification")
        path = Path((record.get("artifact") or {}).get("path") or "")
        if not path.exists():
            raise FileNotFoundError("Godot clean-build artifact missing")
        return FileResponse(str(path), media_type="application/zip", filename=path.name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/unreal-clean-build/artifact")
def unreal_clean_build_artifact(project_id: str, target: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        record = unreal_clean_module.latest_record(project["directory"], target)
        if record is None:
            raise FileNotFoundError("no Unreal clean-build verification")
        path = Path((record.get("artifact") or {}).get("path") or "")
        if not path.exists():
            raise FileNotFoundError("Unreal clean-build artifact missing")
        return FileResponse(str(path), media_type="application/zip", filename=path.name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

# ---------------------------------------------------------------------------
# Visual regression / semantics and the harness queue live in their own
# routers (game_api_visual, game_api_harness).  Include them at the end so the
# route order matches the pre-split module exactly.
# ---------------------------------------------------------------------------

router.include_router(game_api_visual.router)
router.include_router(game_api_harness.router)
