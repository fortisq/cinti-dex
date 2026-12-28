"""Cinematic Lab API.

Project-scoped spec storage, animatic/script builds, render jobs, the local
render queue, and media downloads around :mod:`cinematic`.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import api_errors
import cinematic
import cinematic_pack
import cinematic_publish
import cinematic_queue
import cinematic_social
import cinematic_vox
import config
import providers

router = APIRouter(prefix="/api", tags=["cinematic"])

CID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


class CinematicCreateRequest(BaseModel):
    title: str = Field(default="Outpost Flyover", min_length=1, max_length=120)
    type: str = Field(default="flyover", min_length=1, max_length=40)
    template: str = Field(default="flyover", min_length=1, max_length=40)
    spec: Optional[dict[str, Any]] = None


class CinematicUpdateRequest(BaseModel):
    spec: dict[str, Any]


class CinematicRenderRequest(BaseModel):
    renderer: Optional[str] = None
    samples: Optional[int] = Field(default=None, ge=1, le=4096)
    timeout: int = Field(default=7200, ge=30, le=28800)
    voice: bool = True
    music: bool = True


class CinematicQueueRequest(BaseModel):
    renderer: Optional[str] = None
    samples: Optional[int] = Field(default=None, ge=1, le=4096)
    timeout: int = Field(default=7200, ge=30, le=28800)
    voice: bool = True
    music: bool = True
    pack: bool = False
    scheduled_at: Optional[str] = None
    priority: int = 0


class CinematicPublishRequest(BaseModel):
    platform: str = Field(default=cinematic_publish.LOCAL_PLATFORM,
                          min_length=2, max_length=32)
    account: str = Field(default="", max_length=120)
    approved_by: str = Field(min_length=1, max_length=120)
    approval_note: str = Field(min_length=3, max_length=1000)
    confirm: bool = False
    scheduled_at: Optional[str] = None
    priority: int = Field(default=0, ge=-100, le=100)


class VoxImportRequest(BaseModel):
    source_video: str = Field(min_length=1, max_length=2000)
    source_beats: str = Field(min_length=1, max_length=2000)
    source_poster: Optional[str] = Field(default=None, max_length=2000)
    title: Optional[str] = Field(default=None, max_length=160)
    topic: Optional[str] = Field(default=None, max_length=400)
    source_url: str = Field(default=cinematic_vox.DEFAULT_SOURCE, max_length=1000)
    source_commit: Optional[str] = Field(default=None, max_length=80)
    attribution: str = Field(default=cinematic_vox.DEFAULT_ATTRIBUTION,
                             max_length=500)
    cost_usd: float = Field(default=0.0, ge=0.0, le=100000)
    cinematic_id: Optional[str] = Field(default=None, max_length=80)


def _store():
    from game_api import get_store

    return get_store()


_queue_factory = cinematic_queue.get_queue


def _queue():
    return _queue_factory()


def configure_queue(queue: cinematic_queue.LocalCinematicQueue | None = None) -> None:
    """Test hook; ``None`` restores the process-wide queue."""
    global _queue_factory
    if queue is None:
        _queue_factory = cinematic_queue.get_queue
    else:
        _queue_factory = lambda: queue


def _fail(exc: Exception):
    api_errors.fail(exc, extra=(
        (cinematic_publish.PublishBlocked, 409),
        (cinematic_publish.PublishError, 400),
        (cinematic_pack.PackError, 400),
        (cinematic.CinematicError, 400),
        (cinematic_queue.CinematicQueueError, 400),
        (cinematic_vox.VoxImportError, 400),
    ))


def _project(project_id: str) -> tuple[dict, Path]:
    project = _store().get_project(project_id)
    return project, Path(project["directory"]).resolve()


def _root(project_dir: Path) -> Path:
    return (project_dir / "cinematics").resolve()


def _cinematic_dir(project_dir: Path, cinematic_id: str) -> Path:
    if not CID_RE.match(cinematic_id or ""):
        raise cinematic.CinematicError("invalid cinematic id")
    root = _root(project_dir)
    target = (root / cinematic_id).resolve()
    if target != root and root not in target.parents:
        raise cinematic.CinematicError("cinematic path escapes the project")
    if not target.is_dir():
        raise FileNotFoundError(f"cinematic not found: {cinematic_id}")
    return target


def _load_spec(directory: Path) -> dict:
    path = directory / "cinematic.json"
    if not path.is_file():
        raise FileNotFoundError(f"cinematic spec not found: {path}")
    return cinematic.load_spec(path)


def _summary(directory: Path, spec: dict, evidence: dict | None = None) -> dict:
    video = directory / "final.mp4"
    animatic = directory / "animatic.html"
    script = directory / "render_scene.py"
    plan = directory / "render-plan.json"
    summary = {
        "id": str(spec.get("id")),
        "title": str(spec.get("title") or spec.get("id")),
        "type": str(spec.get("type") or "cinematic"),
        "project_id": spec.get("project_id"),
        "status": "draft",
        "format": spec.get("format") or {},
        "has_animatic": animatic.is_file(),
        "has_script": script.is_file(),
        "has_plan": plan.is_file(),
        "has_video": video.is_file(),
        "video_bytes": video.stat().st_size if video.is_file() else None,
        "video_sha256": cinematic._hash_file(video) if video.is_file() else None,
        "evidence_ok": bool(evidence and evidence.get("ok")),
        "updated_at": (directory / "cinematic.json").stat().st_mtime,
    }
    if evidence:
        summary["video"] = evidence.get("video")
        summary["frames"] = evidence.get("frames")
        summary["render"] = evidence.get("render")
        summary["status"] = "rendered" if evidence.get("ok") else "review"
    elif animatic.is_file() and script.is_file():
        summary["status"] = "animatic_ready"
    return summary


def _evidence(directory: Path) -> dict | None:
    path = directory / "evidence.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _default_spec(project: dict, payload: CinematicCreateRequest) -> dict:
    if payload.spec is not None:
        spec = copy.deepcopy(payload.spec)
    else:
        template_name = {
            "pr_short": "cinematic-pr-short.json",
            "pr-short": "cinematic-pr-short.json",
            "flyover": "cinematic-outpost-flyover.json",
        }.get(payload.template.strip().lower(),
               f"cinematic-{payload.template}.json")
        template = config.EXAMPLES_DIR / template_name
        if not template.is_file():
            raise cinematic.CinematicError(
                f"no built-in cinematic template '{payload.template}'")
        spec = copy.deepcopy(json.loads(template.read_text(encoding="utf-8")))
    if spec.get("schema") != cinematic.SPEC_SCHEMA:
        raise cinematic.CinematicError(
            f"cinematic spec schema must be {cinematic.SPEC_SCHEMA}")
    spec["project_id"] = project["id"]
    spec["title"] = payload.title or spec.get("title") or spec.get("id")
    spec["type"] = payload.type or spec.get("type") or "flyover"
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", spec["title"]).strip("-._").lower()
    spec["id"] = str(spec.get("id") or ("CIN-" + (base or "cinematic")))
    return spec


def _unique_dir(root: Path, spec: dict) -> tuple[str, Path]:
    base = str(spec["id"])
    candidate = base
    index = 2
    while (root / candidate).exists():
        candidate = f"{base}-{index}"
        index += 1
    spec["id"] = candidate
    return candidate, root / candidate


@router.get("/projects/{project_id}/cinematics")
def list_cinematics(project_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        root = _root(project_dir)
        items = []
        if root.is_dir():
            for directory in sorted(root.iterdir()):
                if not directory.is_dir():
                    continue
                try:
                    spec = _load_spec(directory)
                except (FileNotFoundError, cinematic.CinematicError):
                    continue
                items.append(_summary(directory, spec, _evidence(directory)))
        items.sort(key=lambda item: item.get("updated_at") or 0, reverse=True)
        return {"cinematics": items, "root": str(root)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics", status_code=201)
def create_cinematic(project_id: str, payload: CinematicCreateRequest):
    try:
        project, project_dir = _project(project_id)
        spec = _default_spec(project, payload)
        root = _root(project_dir)
        root.mkdir(parents=True, exist_ok=True)
        cinematic_id, directory = _unique_dir(root, spec)
        directory.mkdir(parents=True, exist_ok=False)
        spec_path = directory / "cinematic.json"
        spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        if str(spec.get("type") or "").lower() in ("pr_short", "pr-short"):
            built = {"ok": True, "mode": "social",
                     "note": "social spec stored; render assembles the vertical cut"}
        else:
            built = cinematic.build(spec_path, project_dir, directory)
        return {"cinematic": _summary(directory, spec), "build": built}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics/import-vox", status_code=201)
def import_vox_cinematic(project_id: str, payload: VoxImportRequest):
    try:
        project, _project_dir = _project(project_id)
        imported = cinematic_vox.import_vox(
            project,
            source_video=payload.source_video,
            source_beats=payload.source_beats,
            source_poster=payload.source_poster,
            title=payload.title,
            topic=payload.topic,
            source_url=payload.source_url,
            source_commit=payload.source_commit,
            attribution=payload.attribution,
            cost_usd=payload.cost_usd,
            cinematic_id=payload.cinematic_id,
        )
        directory = Path(imported["directory"])
        return {
            "cinematic": _summary(directory, imported["spec"],
                                  imported["evidence"]),
            "evidence": imported["evidence"],
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-queue")
def list_cinematic_queue(project_id: str, limit: int = 30):
    try:
        _project_row, _project_dir = _project(project_id)
        queue = _queue()
        return {
            "jobs": queue.list(project_id, limit=max(1, min(100, limit))),
            "stats": queue.stats(project_id),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematic-queue/dispatch")
def dispatch_cinematic_queue(project_id: str, limit: int = 1):
    try:
        _project_row, _project_dir = _project(project_id)
        queue = _queue()
        jobs = queue.process_due(limit=max(1, min(10, limit)))
        return {"jobs": jobs, "stats": queue.stats(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-queue/{job_id}")
def get_cinematic_queue_job(project_id: str, job_id: str):
    try:
        _project_row, _project_dir = _project(project_id)
        queue = _queue()
        job = queue.get(job_id)
        if job.get("project_id") != project_id:
            raise KeyError(job_id)
        return {"job": job, "log_tail": queue.log_tail(job_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematic-queue/{job_id}/cancel")
def cancel_cinematic_queue_job(project_id: str, job_id: str):
    try:
        _project_row, _project_dir = _project(project_id)
        queue = _queue()
        job = queue.get(job_id)
        if job.get("project_id") != project_id:
            raise KeyError(job_id)
        return {"job": queue.cancel(job_id), "stats": queue.stats(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematic-queue/{job_id}/retry")
def retry_cinematic_queue_job(project_id: str, job_id: str):
    try:
        _project_row, _project_dir = _project(project_id)
        queue = _queue()
        job = queue.get(job_id)
        if job.get("project_id") != project_id:
            raise KeyError(job_id)
        return {"job": queue.retry(job_id), "stats": queue.stats(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}")
def get_cinematic(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        spec = _load_spec(directory)
        evidence = _evidence(directory)
        plan = None
        if (directory / "render-plan.json").is_file():
            plan = json.loads((directory / "render-plan.json").read_text(encoding="utf-8"))
        return {
            "cinematic": _summary(directory, spec, evidence),
            "spec": spec,
            "plan": plan,
            "evidence": evidence,
            "files": {
                "animatic": str(directory / "animatic.html") if (directory / "animatic.html").is_file() else None,
                "script": str(directory / "render_scene.py") if (directory / "render_scene.py").is_file() else None,
                "video": str(directory / "final.mp4") if (directory / "final.mp4").is_file() else None,
                "poster": str(directory / "poster.png") if (directory / "poster.png").is_file() else None,
            },
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.put("/projects/{project_id}/cinematics/{cinematic_id}")
def update_cinematic(project_id: str, cinematic_id: str,
                     payload: CinematicUpdateRequest):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        spec = copy.deepcopy(payload.spec)
        spec["project_id"] = project_id
        spec["id"] = cinematic_id
        spec_path = directory / "cinematic.json"
        spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        built = cinematic.build(spec_path, project_dir, directory)
        return {"cinematic": _summary(directory, spec, _evidence(directory)),
                "build": built}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics/{cinematic_id}/build")
def build_cinematic(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        spec = _load_spec(directory)
        if str(spec.get("type") or "").lower() in ("pr_short", "pr-short"):
            built = {"ok": True, "mode": "social",
                     "note": "social spec stored; render assembles the vertical cut"}
        elif str(spec.get("type") or "").lower() == "vox_explainer":
            built = {"ok": True, "mode": "imported",
                     "note": "vox-director output is imported; rebuild is a re-import"}
        else:
            built = cinematic.build(directory / "cinematic.json", project_dir, directory)
        return {"cinematic": _summary(directory, spec, _evidence(directory)),
                "build": built}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics/{cinematic_id}/queue",
             status_code=202)
def queue_cinematic_render(project_id: str, cinematic_id: str,
                           payload: CinematicQueueRequest | None = None):
    payload = payload or CinematicQueueRequest()
    try:
        _project_row, project_dir = _project(project_id)
        _cinematic_dir(project_dir, cinematic_id)
        spec = _load_spec(_cinematic_dir(project_dir, cinematic_id))
        if str(spec.get("type") or "").lower() == "vox_explainer":
            raise cinematic.CinematicError(
                "vox-director explainers are imported, not queued for render")
        queue = _queue()
        job = queue.enqueue(
            project_id, cinematic_id,
            scheduled_at=payload.scheduled_at,
            priority=payload.priority,
            renderer=payload.renderer,
            samples=payload.samples,
            timeout=payload.timeout,
            voice=payload.voice,
            music=payload.music,
            pack=payload.pack,
        )
        queue.start_worker()
        return {"job": job, "stats": queue.stats(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics/{cinematic_id}/render")
def render_cinematic(project_id: str, cinematic_id: str,
                     payload: CinematicRenderRequest | None = None):
    payload = payload or CinematicRenderRequest()
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        spec = _load_spec(directory)
        if str(spec.get("type") or "").lower() == "vox_explainer":
            raise cinematic.CinematicError(
                "vox-director explainers are imported; re-import to refresh")
        if str(spec.get("type") or "").lower() in ("pr_short", "pr-short"):
            evidence = cinematic_social.assemble(
                directory / "cinematic.json", project_dir, directory,
                voice=payload.voice, music=payload.music)
        else:
            evidence = cinematic.render(
                directory,
                renderer=payload.renderer,
                samples=payload.samples,
                timeout=payload.timeout,
            )
        return {"cinematic": _summary(directory, spec, evidence),
                "evidence": evidence}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}/animatic")
def cinematic_animatic(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        path = directory / "animatic.html"
        if not path.is_file():
            raise FileNotFoundError("cinematic has no animatic")
        return FileResponse(str(path), media_type="text/html", filename="animatic.html")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}/script")
def cinematic_script(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        path = directory / "render_scene.py"
        if not path.is_file():
            raise FileNotFoundError("cinematic has no render script")
        return FileResponse(str(path), media_type="text/x-python", filename="render_scene.py")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}/video")
def cinematic_video(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        path = directory / "final.mp4"
        if not path.is_file():
            raise FileNotFoundError("cinematic has no rendered video")
        return FileResponse(str(path), media_type="video/mp4", filename="final.mp4")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}/poster")
def cinematic_poster(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        path = directory / "poster.png"
        if not path.is_file():
            raise FileNotFoundError("cinematic has no poster")
        return FileResponse(str(path), media_type="image/png", filename="poster.png")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-packs")
def list_cinematic_packs(project_id: str, cinematic_id: Optional[str] = None):
    try:
        _project_row, project_dir = _project(project_id)
        if cinematic_id:
            _cinematic_dir(project_dir, cinematic_id)
        return {"packs": cinematic_pack.list_packs(project_dir, cinematic_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/cinematics/{cinematic_id}/packs",
             status_code=201)
def build_cinematic_pack(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        result = cinematic_pack.build_pack(project_dir, directory)
        return result
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-packs/{pack_id}")
def get_cinematic_pack(project_id: str, pack_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        return {"manifest": cinematic_pack.load_pack(project_dir, pack_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


_PACK_MEDIA = {
    ".mp4": "video/mp4", ".srt": "text/plain", ".png": "image/png",
    ".json": "application/json", ".md": "text/markdown",
}


@router.get("/projects/{project_id}/cinematic-packs/{pack_id}/file")
def cinematic_pack_file(project_id: str, pack_id: str, name: str):
    try:
        _project_row, project_dir = _project(project_id)
        manifest = cinematic_pack.load_pack(project_dir, pack_id)
        allowed = {item.get("name") for item in manifest.get("files") or []}
        allowed.update({"manifest.json", "README.md"})
        if name not in allowed:
            raise FileNotFoundError(f"pack file not found: {name}")
        pack_dir = Path(manifest["delivery_dir"]).resolve()
        root = (project_dir / "delivery" / "cinematics").resolve()
        if pack_dir != root and root not in pack_dir.parents:
            raise FileNotFoundError(f"pack file not found: {name}")
        path = pack_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"pack file not found: {name}")
        return FileResponse(
            str(path), media_type=_PACK_MEDIA.get(path.suffix.lower(),
                                                   "application/octet-stream"),
            filename=name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-publish/platforms")
def cinematic_publish_platforms(project_id: str):
    try:
        _project_row, _project_dir = _project(project_id)
        return {"platforms": cinematic_publish.platform_status()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post(
    "/projects/{project_id}/cinematics/{cinematic_id}/packs/{pack_id}/publish",
    status_code=202)
def publish_cinematic_pack(project_id: str, cinematic_id: str, pack_id: str,
                           payload: CinematicPublishRequest):
    try:
        _project_row, project_dir = _project(project_id)
        _cinematic_dir(project_dir, cinematic_id)
        if not payload.confirm:
            raise cinematic_publish.PublishError(
                "publishing requires confirm=true and a named approver")
        manifest = cinematic_pack.load_pack(project_dir, pack_id)
        if manifest.get("cinematic_id") != cinematic_id:
            raise KeyError(pack_id)
        platforms = {item["id"]: item
                     for item in cinematic_publish.platform_status()}
        platform = platforms.get(payload.platform)
        if platform is None:
            raise cinematic_publish.PublishBlocked(
                f"unknown publish platform: {payload.platform}")
        if not platform["enabled"]:
            if (platform.get("credential_env")
                    and not platform.get("credentials_configured")):
                raise cinematic_publish.PublishBlocked(
                    f"{platform['label']} credentials are not configured "
                    f"({platform['credential_env']})")
            raise cinematic_publish.PublishBlocked(
                f"{platform['label']} upload adapter is not implemented; "
                "only local_review is enabled")
        queue = _queue()
        job = queue.enqueue_publish(
            project_id, cinematic_id, pack_id,
            platform=payload.platform,
            account=payload.account,
            approved_by=payload.approved_by,
            approval_note=payload.approval_note,
            scheduled_at=payload.scheduled_at,
            priority=payload.priority,
        )
        queue.start_worker()
        return {"job": job, "stats": queue.stats(project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-publishes")
def list_cinematic_publishes(project_id: str, limit: int = 50):
    try:
        _project_row, project_dir = _project(project_id)
        queue = _queue()
        jobs = [job for job in queue.list(project_id,
                                          limit=max(1, min(200, limit)))
                if job.get("kind") == "publish"]
        return {
            "publishes": jobs,
            "receipts": cinematic_publish.list_receipts(project_dir),
            "stats": queue.stats(project_id),
        }
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-publishes/{job_id}")
def get_cinematic_publish(project_id: str, job_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        queue = _queue()
        job = queue.get(job_id)
        if job.get("project_id") != project_id or job.get("kind") != "publish":
            raise KeyError(job_id)
        receipt = None
        if job.get("receipt_path"):
            try:
                receipt = json.loads(
                    Path(job["receipt_path"]).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                receipt = None
        if receipt is None:
            receipt = next(
                (item for item in cinematic_publish.list_receipts(project_dir)
                 if item.get("job_id") == job_id), None)
        return {"job": job, "receipt": receipt}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematic-receipts/{receipt_id}")
def get_cinematic_receipt(project_id: str, receipt_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        return {"receipt": cinematic_publish.load_receipt(
            project_dir, receipt_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/cinematics/{cinematic_id}/evidence")
def cinematic_evidence(project_id: str, cinematic_id: str):
    try:
        _project_row, project_dir = _project(project_id)
        directory = _cinematic_dir(project_dir, cinematic_id)
        evidence = _evidence(directory)
        if evidence is None:
            raise FileNotFoundError("cinematic has no evidence")
        return evidence
    except Exception as exc:  # noqa: BLE001
        _fail(exc)