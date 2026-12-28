"""Visual-regression, reference, sequence, settings, and semantics routes.

Split from ``game_api`` so the visual surface has one owner; the router is
included by ``game_api.router`` and keeps the same /api paths.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import learned_perceptual
import visual_regression
import visual_sequence

from game_api_state import _fail, get_store


router = APIRouter(tags=["game-templates"])


class VisualReferenceRequest(BaseModel):
    approved_by: str = Field(min_length=1)
    name: str = Field(default="", max_length=64)
    platform: str = Field(default="", max_length=40)
    variant: str = Field(default="", max_length=40)
    screenshot_prefix: str = Field(default="", max_length=120)
    select: bool = True


class VisualReferenceSelectRequest(BaseModel):
    name: str = Field(default="", max_length=64)


class VisualSequenceApproveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    frames: Optional[list[str]] = None
    approved_by: str = Field(min_length=1, max_length=120)
    platform: str = Field(default="", max_length=40)
    variant: str = Field(default="", max_length=40)
    fps: Optional[float] = Field(default=None, gt=0, le=240)


class VisualSequenceCompareRequest(BaseModel):
    frames: Optional[list[str]] = None


class VisualSettingsRequest(BaseModel):
    settings: dict


class VisualSemanticsLearnRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=120)
    labels: dict[str, str]


@router.post("/projects/{project_id}/visual/reference")
def approve_visual_reference(project_id: str, payload: VisualReferenceRequest):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        shot = visual_regression.latest_screenshot(
            project_dir, prefix=payload.screenshot_prefix or None)
        if shot is None:
            raise FileNotFoundError("no screenshot captured")
        info = visual_regression.approve_reference(
            project_dir, shot, payload.approved_by,
            name=payload.name,
            platform=payload.platform,
            variant=payload.variant,
            screenshot_prefix=payload.screenshot_prefix,
        )
        settings = (visual_regression.select_reference(project_dir, payload.name)
                    if payload.select else None)
        return {"project_id": project_id, **info,
                "selected": (settings or {}).get("reference", "")}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/reference")
def get_visual_reference(project_id: str, name: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        if name is None:
            info = visual_regression.reference_context(project_dir)["meta"]
            info = info or None
        else:
            info = visual_regression.load_reference(project_dir, name)
        if info is None:
            raise FileNotFoundError("no approved visual reference")
        return {"project_id": project_id, **info}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/references")
def list_visual_references(project_id: str):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        settings = visual_regression.load_settings(project_dir)
        return {
            "project_id": project_id,
            "selected": settings.get("reference", ""),
            "references": visual_regression.list_references(project_dir),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/visual/references/select")
def select_visual_reference(project_id: str,
                            payload: VisualReferenceSelectRequest):
    try:
        project = get_store().get_project(project_id)
        settings = visual_regression.select_reference(
            project["directory"], payload.name)
        return {"project_id": project_id,
                "selected": settings.get("reference", ""),
                "settings": settings,
                "references": visual_regression.list_references(
                    project["directory"])}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.delete("/projects/{project_id}/visual/references/{name}")
def delete_visual_reference(project_id: str, name: str):
    try:
        project = get_store().get_project(project_id)
        visual_regression.delete_reference(project["directory"], name)
        return {"project_id": project_id, "deleted": True}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/sequences")
def list_visual_sequences(project_id: str):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        try:
            latest = [
                str(path.relative_to(project_dir.resolve())).replace("\\", "/")
                for path in visual_sequence.latest_live_frames(project_dir)
            ]
        except visual_sequence.SequenceError:
            latest = []
        return {
            "project_id": project_id,
            "sequences": visual_sequence.list_sequences(project_dir),
            "latest_live_frames": latest,
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/visual/sequences/approve")
def approve_visual_sequence(project_id: str,
                            payload: VisualSequenceApproveRequest):
    try:
        project = get_store().get_project(project_id)
        sequence = visual_sequence.approve_sequence(
            project["directory"], payload.name, payload.frames,
            payload.approved_by,
            platform=payload.platform,
            variant=payload.variant,
            fps=payload.fps,
        )
        return {"project_id": project_id, "sequence": sequence}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/sequences/{name}")
def get_visual_sequence(project_id: str, name: str):
    try:
        project = get_store().get_project(project_id)
        return {"project_id": project_id,
                "sequence": visual_sequence.load_sequence(
                    project["directory"], name)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/visual/sequences/{name}/compare")
def compare_visual_sequence(project_id: str, name: str,
                            payload: VisualSequenceCompareRequest | None = None):
    try:
        project = get_store().get_project(project_id)
        payload = payload or VisualSequenceCompareRequest()
        result = visual_sequence.compare_sequence(
            project["directory"], name, payload.frames)
        return {"project_id": project_id, **result}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.delete("/projects/{project_id}/visual/sequences/{name}")
def delete_visual_sequence(project_id: str, name: str):
    try:
        project = get_store().get_project(project_id)
        visual_sequence.delete_sequence(project["directory"], name)
        return {"project_id": project_id, "deleted": True}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/settings")
def get_visual_settings(project_id: str):
    try:
        project = get_store().get_project(project_id)
        return {
            "project_id": project_id,
            "path": str(visual_regression.settings_path(project["directory"])),
            "settings": visual_regression.load_settings(project["directory"]),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.put("/projects/{project_id}/visual/settings")
def put_visual_settings(project_id: str, payload: VisualSettingsRequest):
    try:
        project = get_store().get_project(project_id)
        path = visual_regression.save_settings(project["directory"], payload.settings)
        return {
            "project_id": project_id,
            "path": str(path),
            "settings": visual_regression.load_settings(project["directory"]),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/perceptual")
def get_visual_perceptual(project_id: str):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        settings = visual_regression.load_settings(project_dir)
        config = dict(settings.get("perceptual") or {})
        return {
            "project_id": project_id,
            "settings": config,
            "model": learned_perceptual.available(config),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/semantics")
def get_visual_semantics(project_id: str, name: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        context = visual_regression.reference_context(project_dir)
        reference_name = context["name"] if name is None else name
        key = None if reference_name in ("", "default") else reference_name
        settings = context["settings"]
        return {
            "project_id": project_id,
            "reference_name": reference_name or "default",
            "path": str(visual_regression.semantics_path(project_dir, key)),
            "enabled": bool(((settings.get("instances") or {})
                             .get("semantics") or {}).get("enabled")),
            "semantics": visual_regression.load_semantics(project_dir, key),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/visual/semantics/learn")
def learn_visual_semantics(project_id: str, payload: VisualSemanticsLearnRequest):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        context = visual_regression.reference_context(project_dir)
        reference = context["reference"]
        if not reference.is_file():
            raise FileNotFoundError("no approved visual reference")
        settings = context["settings"]
        reference_name = context["name"]
        key = None if reference_name in ("", "default") else reference_name
        model = visual_regression.learn_semantics(
            project_dir, reference, payload.labels,
            settings.get("instances", visual_regression.default_instances()),
            payload.approved_by,
            reference_name=key,
        )
        instances = dict(settings.get("instances") or {})
        semantics = dict(instances.get("semantics") or {})
        semantics["enabled"] = True
        instances["semantics"] = semantics
        settings["instances"] = instances
        visual_regression.save_settings(project_dir, settings)
        return {
            "project_id": project_id,
            "reference_name": reference_name or "default",
            "path": str(visual_regression.semantics_path(project_dir, key)),
            "semantics": model,
            "settings": visual_regression.load_settings(project_dir),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.delete("/projects/{project_id}/visual/semantics")
def delete_visual_semantics(project_id: str, name: Optional[str] = None):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        context = visual_regression.reference_context(project_dir)
        reference_name = context["name"] if name is None else name
        key = None if reference_name in ("", "default") else reference_name
        path = visual_regression.semantics_path(project_dir, key)
        path.unlink(missing_ok=True)
        settings = visual_regression.load_settings(project_dir)
        instances = dict(settings.get("instances") or {})
        semantics = dict(instances.get("semantics") or {})
        semantics["enabled"] = False
        instances["semantics"] = semantics
        settings["instances"] = instances
        visual_regression.save_settings(project_dir, settings)
        return {"project_id": project_id,
                "reference_name": reference_name or "default",
                "deleted": True, "path": str(path)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/comparison")
def get_visual_comparison(project_id: str):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        context = visual_regression.reference_context(project_dir)
        reference = context["reference"]
        shot = visual_regression.latest_screenshot(
            project_dir, include_webgl=context["include_webgl"],
            prefix=context["screenshot_prefix"] or None)
        if not reference.exists():
            return {"project_id": project_id, "status": "no_reference",
                    "reference_name": context["name"]}
        if shot is None:
            return {"project_id": project_id, "status": "no_screenshot",
                    "reference_name": context["name"]}
        comparison = visual_regression.compare_with_settings(
            project_dir, reference, shot,
            diff_path=project_dir / "references" / "diff.png",
        )
        return {"project_id": project_id,
                "reference_name": context["name"],
                "reference_platform": context["meta"].get("platform", ""),
                "reference_variant": context["meta"].get("variant", ""),
                **comparison}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/visual/diff")
def get_visual_diff(project_id: str):
    try:
        project = get_store().get_project(project_id)
        project_dir = Path(project["directory"])
        context = visual_regression.reference_context(project_dir)
        reference = context["reference"]
        shot = visual_regression.latest_screenshot(
            project_dir, include_webgl=context["include_webgl"],
            prefix=context["screenshot_prefix"] or None)
        if not reference.exists() or shot is None:
            raise FileNotFoundError("reference and screenshot required")
        diff_path = project_dir / "references" / "diff.png"
        visual_regression.compare_with_settings(project_dir, reference, shot,
                                                diff_path=diff_path)
        return FileResponse(str(diff_path), media_type="image/png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

