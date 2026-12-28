"""Generate a confirmed asset-plan gap as a final, approved game asset.

Only gaps the user accepted provisionally are generated. The job uses the same
budget reservation/settlement ledger as every other paid route, saves the file
under the project, registers it in the generated-asset store, and records it on
the plan.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import asset_plan
import blender_normalizer
import providers

SCHEMA = "cinti-dex.gap-generation/1"
DEFAULT_AUDIO_COST = 0.05
DEFAULT_TEXTURE_COST = 0.10
DEFAULT_MODEL_COST = 0.672
AUDIO_IMPORT = {
    "scale": 1, "units": "m", "forward": "+z", "up": "+y",
    "pivot": "origin", "import_preset": "unity-audio",
}
TEXTURE_IMPORT = {
    "scale": 1, "units": "m", "forward": "+z", "up": "+y",
    "pivot": "center", "import_preset": "unity-texture",
    "compression": "ASTC 6x6",
}
MODEL_IMPORT = {
    "scale": 1, "units": "m", "forward": "+z", "up": "+y",
    "pivot": "base", "collision": "convex", "lods": 2,
    "materials": 1, "texture_max": 2048,
    "import_preset": "unity-model",
}


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 42) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "gap")[:limit]


def _download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "CintiDEX/1.0", "Accept": "audio/*"})
    with urlopen(request, timeout=120) as response:
        return response.read()


def _download_bytes(url: str, accept: str = "*/*") -> bytes:
    request = Request(url, headers={"User-Agent": "CintiDEX/1.0", "Accept": accept})
    with urlopen(request, timeout=120) as response:
        return response.read()


def _make_seamless(image, blend: int = 24):
    """Make a square texture tileable with an edge-blend against a rolled copy.

    The two axes are blended with a linear band that fades the original into a
    half-shifted copy, so left/right and top/bottom edges agree. This is a
    deterministic fallback; full FFT seam-placement remains a later upgrade.
    """
    if blend <= 0:
        return image
    try:
        import numpy as np

        from PIL import Image
    except Exception:  # noqa: BLE001
        return image
    img = image.convert("RGB")
    array = np.asarray(img, dtype=np.float32)
    height, width, _ = array.shape
    rolled = np.roll(np.roll(array, width // 2, axis=1), height // 2, axis=0)
    band = min(int(blend), width // 4, height // 4)
    xs = np.minimum(np.arange(width), width - np.arange(width)) / float(band)
    ys = np.minimum(np.arange(height), height - np.arange(height)) / float(band)
    alpha_x = np.clip(xs[None, :], 0.0, 1.0)
    alpha_y = np.clip(ys[:, None], 0.0, 1.0)
    alpha = 1.0 - np.minimum(alpha_x, alpha_y)
    out = array * (1.0 - alpha[..., None]) + rolled * alpha[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _texture_target(project_dir: Path, need: dict) -> Path:
    root = project_dir / "generated" / "textures"
    root.mkdir(parents=True, exist_ok=True)
    return root / (f"{need['id'].lower()}-{_slug(need['description'])}-"
                   f"{uuid.uuid4().hex[:6]}.png")


def _model_targets(project_dir: Path, need: dict) -> tuple[Path, Path, Path]:
    root = project_dir / "generated" / "models" / f"{need['id'].lower()}-{_slug(need['description'])}-{uuid.uuid4().hex[:6]}"
    source = root / "source.glb"
    final = root / "final" / f"{root.name}.glb"
    report = root / "normalise.json"
    root.mkdir(parents=True, exist_ok=True)
    return source, final, report


def _pick_3d_output(urls: list[str]) -> str:
    for suffix in (".glb", ".gltf", ".obj", ".fbx"):
        for url in urls:
            if url.lower().split("?", 1)[0].endswith(suffix):
                return url
    return urls[0]


def _png_bytes(image) -> bytes:
    from io import BytesIO

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _audio_target(project_dir: Path, need: dict) -> Path:
    root = project_dir / "generated" / "audio"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{need['id'].lower()}-{_slug(need['description'])}-{uuid.uuid4().hex[:6]}.mp3"


def generate_gap(blueprint_store, provider_store, generated_store, project_id: str,
                 plan_id: str, need_id: str, *, approved_by: str,
                 duration_seconds: float = 5.0,
                 estimated_cost: float | None = None,
                 prompt: str | None = None) -> dict:
    approved_by = (approved_by or "").strip()
    if not approved_by:
        raise ValueError("approved_by is required")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    project_dir = Path(project["directory"])
    plan_store = asset_plan.AssetPlanStore(project_dir)
    plan = plan_store.get(plan_id)
    if plan.get("status") not in ("accepted", "draft"):
        raise ValueError("accept the asset plan before generating gaps")
    need = next((item for item in plan.get("needs") or []
                 if item.get("id") == need_id), None)
    if need is None:
        raise KeyError(need_id)
    if need.get("status") == "generated" or need.get("generated_asset"):
        raise ValueError(f"{need_id} is already generated")
    if need.get("recommended") and need.get("status") == "dex_match":
        raise ValueError(f"{need_id} already has a DEX match; cast it instead")

    text = (prompt or need.get("description") or "").strip()
    if not text:
        raise ValueError("a generation prompt is required")
    duration = max(1.0, min(22.0, float(duration_seconds or 5.0)))
    estimate = float(estimated_cost) if estimated_cost is not None else DEFAULT_AUDIO_COST
    if estimate <= 0:
        raise ValueError("estimated_cost must be greater than zero")

    job_id = f"gap-{_slug(project_id)}-{uuid.uuid4().hex[:8]}"
    budget_document = deepcopy(document)
    route = provider_store.get_routes().get("sfx_generator") or providers.DEFAULT_ROUTES[
        "sfx_generator"]
    budget_document.setdefault("production", {}).setdefault(
        "providers", {}).setdefault("roles", {})["sfx_generator"] = route
    reservation = provider_store.reserve(
        budget_document, project_id=project_id, job_id=job_id,
        role="sfx_generator", category="audio", estimated_cost=estimate,
        note=f"asset plan gap {need_id}: {text[:120]}",
    )
    try:
        generated = provider_store.generate_audio(
            text, role="sfx_generator", duration_seconds=duration)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, 0.0, status="failed",
                                  note=f"asset plan gap {need_id} failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    target = _audio_target(project_dir, need)
    try:
        raw = _download(generated["outputs"][0])
        if not raw:
            raise ValueError("audio provider returned an empty file")
        target.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        asset = generated_store.register(project_id, {
            "name": f"{need_id} {need['description']}"[:120],
            "description": need["description"],
            "category": "sfx",
            "kind": "audio",
            "source_path": str(target),
            "provider": generated.get("provider"),
            "model": generated.get("model"),
            "prompt": text,
            "seed": None,
            "pipeline": "text-to-sound-effects",
            "tool": "atlascloud",
            "licence_id": "LIC-atlascloud-generated",
            "rights_note": "Generated with a paid AtlasCloud ElevenLabs SFX route.",
            "duration": duration,
            "engine_import": AUDIO_IMPORT,
            "milestone_id": need.get("milestone_id") or "M-01",
            "feature_id": need.get("feature_id") or "",
            "tags": ["generated", "gap", need_id],
        })
        approved = generated_store.approve(project_id, asset["asset_id"], approved_by)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, estimate, status="failed",
                                  note=f"asset plan gap {need_id} registration failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    provider_store.settle(project_id, job_id, estimate, status="completed",
                          note=f"asset plan gap {need_id}: {text[:120]}")
    plan = plan_store.record_generated(plan_id, need_id, {
        "asset_id": approved["asset_id"],
        "name": approved["name"],
        "category": approved["category"],
        "provider": approved.get("provider"),
        "model": approved.get("model"),
        "prompt": text,
        "duration": duration,
        "cost_usd": estimate,
        "sha256": digest,
        "bytes": target.stat().st_size,
        "final_path": approved.get("final_path"),
        "catalog_path": approved.get("catalog_path"),
        "status": approved.get("status"),
        "approved_by": approved.get("approved_by"),
        "approved_at": approved.get("approved_at"),
    })
    return {
        "schema": SCHEMA,
        "project_id": project_id,
        "plan_id": plan_id,
        "need_id": need_id,
        "prompt": text,
        "provider": generated.get("provider"),
        "model": generated.get("model"),
        "request_ids": generated.get("request_ids") or [],
        "duration_seconds": duration,
        "cost_usd": estimate,
        "budget": reservation.get("decision") if reservation else None,
        "asset": approved,
        "plan": plan,
    }


def generate_texture_gap(blueprint_store, provider_store, generated_store,
                         project_id: str, plan_id: str, need_id: str, *,
                         approved_by: str,
                         estimated_cost: float | None = None,
                         prompt: str | None = None,
                         resolution: str = "1k",
                         seamless: bool = True,
                         tile_size: int = 1024) -> dict:
    """Generate a confirmed texture gap as an approved texture asset.

    The image doubles as the albedo start: it is squared on a 1:1 canvas and,
    when ``seamless`` is set, edge-blended into a tileable map before it is
    registered and approved.
    """
    approved_by = (approved_by or "").strip()
    if not approved_by:
        raise ValueError("approved_by is required")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    project_dir = Path(project["directory"])
    plan_store = asset_plan.AssetPlanStore(project_dir)
    plan = plan_store.get(plan_id)
    if plan.get("status") not in ("accepted", "draft"):
        raise ValueError("accept the asset plan before generating gaps")
    need = next((item for item in plan.get("needs") or []
                 if item.get("id") == need_id), None)
    if need is None:
        raise KeyError(need_id)
    if need.get("status") == "generated" or need.get("generated_asset"):
        raise ValueError(f"{need_id} is already generated")
    if need.get("recommended") and need.get("status") == "dex_match":
        raise ValueError(f"{need_id} already has a DEX match; cast it instead")

    text = (prompt or need.get("description") or "").strip()
    if not text:
        raise ValueError("a generation prompt is required")
    estimate = float(estimated_cost) if estimated_cost is not None else DEFAULT_TEXTURE_COST
    if estimate <= 0:
        raise ValueError("estimated_cost must be greater than zero")

    job_id = f"gap-{_slug(project_id)}-{uuid.uuid4().hex[:8]}"
    budget_document = deepcopy(document)
    route = provider_store.get_routes().get("image_generator") or providers.DEFAULT_ROUTES[
        "image_generator"]
    budget_document.setdefault("production", {}).setdefault(
        "providers", {}).setdefault("roles", {})["image_generator"] = route
    reservation = provider_store.reserve(
        budget_document, project_id=project_id, job_id=job_id,
        role="image_generator", category="image", estimated_cost=estimate,
        note=f"asset plan texture gap {need_id}: {text[:120]}",
    )
    try:
        generated = provider_store.generate_image(
            text, role="image_generator", aspect_ratio="1:1",
            resolution=str(resolution))
    except Exception:
        try:
            provider_store.settle(project_id, job_id, 0.0, status="failed",
                                  note=f"asset plan texture gap {need_id} failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    target = _texture_target(project_dir, need)
    try:
        raw = _download_bytes(generated["outputs"][0], accept="image/*")
        if not raw:
            raise ValueError("image provider returned an empty file")
        from PIL import Image

        from io import BytesIO

        with Image.open(BytesIO(raw)) as source:
            source.load()
            source = source.convert("RGB")
            tile = source.resize((tile_size, tile_size))
            if seamless:
                tile = _make_seamless(tile)
        target.write_bytes(_png_bytes(tile))
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        width, height = tile.size
        asset = generated_store.register(project_id, {
            "name": f"{need_id} {need['description']}"[:120],
            "description": need["description"],
            "category": "texture",
            "kind": "albedo",
            "source_path": str(target),
            "provider": generated.get("provider"),
            "model": generated.get("model"),
            "prompt": text,
            "seed": None,
            "pipeline": "atlascloud-image -> seamless-tile -> normalise -> approve",
            "tool": "atlascloud",
            "licence_id": "LIC-atlascloud-generated",
            "rights_note": "Generated texture; no third-party source imagery.",
            "width": width,
            "height": height,
            "seamless": bool(seamless),
            "engine_import": TEXTURE_IMPORT,
            "milestone_id": need.get("milestone_id") or "M-01",
            "feature_id": need.get("feature_id") or "",
            "tags": ["generated", "gap", need_id, "texture"],
        })
        approved = generated_store.approve(project_id, asset["asset_id"], approved_by)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, estimate, status="failed",
                                  note=f"asset plan texture gap {need_id} registration failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    provider_store.settle(project_id, job_id, estimate, status="completed",
                          note=f"asset plan texture gap {need_id}: {text[:120]}")
    plan = plan_store.record_generated(plan_id, need_id, {
        "asset_id": approved["asset_id"],
        "name": approved["name"],
        "category": approved["category"],
        "kind": "albedo",
        "provider": approved.get("provider"),
        "model": approved.get("model"),
        "prompt": text,
        "width": width,
        "height": height,
        "seamless": bool(seamless),
        "cost_usd": estimate,
        "sha256": digest,
        "bytes": target.stat().st_size,
        "final_path": approved.get("final_path"),
        "catalog_path": approved.get("catalog_path"),
        "status": approved.get("status"),
        "approved_by": approved.get("approved_by"),
        "approved_at": approved.get("approved_at"),
    })
    return {
        "schema": SCHEMA,
        "project_id": project_id,
        "plan_id": plan_id,
        "need_id": need_id,
        "prompt": text,
        "provider": generated.get("provider"),
        "model": generated.get("model"),
        "request_ids": generated.get("request_ids") or [],
        "resolution": resolution,
        "seamless": bool(seamless),
        "width": width,
        "height": height,
        "cost_usd": estimate,
        "budget": reservation.get("decision") if reservation else None,
        "asset": approved,
        "plan": plan,
    }


def generate_model_gap(blueprint_store, provider_store, generated_store,
                       project_id: str, plan_id: str, need_id: str, *,
                       approved_by: str,
                       estimated_cost: float | None = None,
                       prompt: str | None = None,
                       mode: str = "full",
                       geometry_resolution: str = "standard",
                       texture_resolution: str = "2k",
                       should_remesh: bool = False,
                       target_polycount: int | None = None,
                       target_height: float = 1.0,
                       normalizer=None) -> dict:
    """Generate a confirmed 3D gap, normalise it in Blender, and approve it.

    The 3D route is resolved from the ``model_3d`` provider role. Meshy v7.1
    text-to-3D is the current paid AtlasCloud route; any compatible model can be
    selected in provider settings without changing this pipeline.
    """
    approved_by = (approved_by or "").strip()
    if not approved_by:
        raise ValueError("approved_by is required")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    project_dir = Path(project["directory"])
    plan_store = asset_plan.AssetPlanStore(project_dir)
    plan = plan_store.get(plan_id)
    if plan.get("status") not in ("accepted", "draft"):
        raise ValueError("accept the asset plan before generating gaps")
    need = next((item for item in plan.get("needs") or []
                 if item.get("id") == need_id), None)
    if need is None:
        raise KeyError(need_id)
    if need.get("status") == "generated" or need.get("generated_asset"):
        raise ValueError(f"{need_id} is already generated")
    if need.get("recommended") and need.get("status") == "dex_match":
        raise ValueError(f"{need_id} already has a DEX match; cast it instead")
    category = str(need.get("category") or "").lower()
    if category not in ("3d", "model", "prop"):
        raise ValueError(f"{need_id} is not a 3D gap")

    text = (prompt or need.get("description") or "").strip()
    if not text:
        raise ValueError("a generation prompt is required")
    route = provider_store.get_routes().get("model_3d") or providers.DEFAULT_ROUTES[
        "model_3d"]
    free_preview = str(route.get("mode") or "") == "free_preview"
    estimate = (float(estimated_cost) if estimated_cost is not None
                else (0.0 if free_preview else DEFAULT_MODEL_COST))
    if estimate < 0 or (estimate == 0 and not free_preview):
        raise ValueError("estimated_cost must be greater than zero for a paid route")

    job_id = f"gap-{_slug(project_id)}-{uuid.uuid4().hex[:8]}"
    budget_document = deepcopy(document)
    budget_document.setdefault("production", {}).setdefault(
        "providers", {}).setdefault("roles", {})["model_3d"] = route
    reservation = provider_store.reserve(
        budget_document, project_id=project_id, job_id=job_id,
        role="model_3d", category="model3d", estimated_cost=estimate,
        note=f"asset plan 3D gap {need_id}: {text[:120]}",
    )
    try:
        generated = provider_store.generate_3d(
            text, role="model_3d", mode=mode,
            geometry_resolution=geometry_resolution,
            texture_resolution=texture_resolution,
            output_format=("glb",), should_remesh=should_remesh,
            target_polycount=target_polycount)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, 0.0, status="failed",
                                  note=f"asset plan 3D gap {need_id} failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    source, final, report_path = _model_targets(project_dir, need)
    try:
        content = generated.get("content") or []
        if content:
            raw = content[0]
            suffix = ".glb"
        else:
            output_url = _pick_3d_output(list(generated.get("outputs") or []))
            suffix = Path(output_url.split("?", 1)[0]).suffix.lower()
            if suffix not in (".glb", ".gltf", ".fbx", ".obj"):
                raise ValueError(f"unsupported 3D output format: {suffix or 'unknown'}")
            raw = _download_bytes(output_url, accept="model/gltf-binary,application/octet-stream,*/*")
        if not raw:
            raise ValueError("3D provider returned an empty file")
        source = source.with_suffix(suffix)
        source.write_bytes(raw)
        runner = normalizer or blender_normalizer.BlenderNormalizer()
        normalisation = runner.normalize(
            source, final, role="prop", target_height=float(target_height),
            report_path=report_path, static_mesh=True)
        digest = hashlib.sha256(final.read_bytes()).hexdigest()
        dimensions = normalisation.get("dimensions") or []
        is_trellis = str(generated.get("provider") or "") == "nvidia"
        licence_id = "LIC-nvidia-preview" if is_trellis else "LIC-atlascloud-generated"
        rights_note = ("Generated with NVIDIA TRELLIS preview terms; no third-party "
                       "source geometry." if is_trellis else
                       "Generated 3D model; no third-party source geometry.")
        asset = generated_store.register(project_id, {
            "name": f"{need_id} {need['description']}"[:120],
            "description": need["description"],
            "category": "model",
            "kind": "prop",
            "ext": final.suffix.lower().lstrip("."),
            "source_path": str(final),
            "provider": generated.get("provider"),
            "model": generated.get("model"),
            "prompt": text,
            "seed": None,
            "pipeline": "text-to-3d -> blender-normalize -> approve",
            "tool": "blender",
            "licence_id": licence_id,
            "rights_note": rights_note,
            "poly_count": normalisation.get("poly_count"),
            "dimensions": dimensions,
            "normalisation": normalisation,
            "engine_import": MODEL_IMPORT,
            "milestone_id": need.get("milestone_id") or "M-02",
            "feature_id": need.get("feature_id") or "",
            "tags": ["generated", "gap", need_id, "model", "normalised"],
        })
        approved = generated_store.approve(project_id, asset["asset_id"], approved_by)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, estimate, status="failed",
                                  note=f"asset plan 3D gap {need_id} registration failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    provider_store.settle(project_id, job_id, estimate, status="completed",
                          note=f"asset plan 3D gap {need_id}: {text[:120]}")
    plan = plan_store.record_generated(plan_id, need_id, {
        "asset_id": approved["asset_id"],
        "name": approved["name"],
        "category": approved["category"],
        "kind": "prop",
        "provider": approved.get("provider"),
        "model": approved.get("model"),
        "prompt": text,
        "poly_count": normalisation.get("poly_count"),
        "dimensions": dimensions,
        "cost_usd": estimate,
        "sha256": digest,
        "bytes": final.stat().st_size,
        "final_path": approved.get("final_path"),
        "catalog_path": approved.get("catalog_path"),
        "status": approved.get("status"),
        "approved_by": approved.get("approved_by"),
        "approved_at": approved.get("approved_at"),
    })
    return {
        "schema": SCHEMA,
        "project_id": project_id,
        "plan_id": plan_id,
        "need_id": need_id,
        "prompt": text,
        "provider": generated.get("provider"),
        "model": generated.get("model"),
        "request_ids": generated.get("request_ids") or [],
        "mode": mode,
        "geometry_resolution": geometry_resolution,
        "cost_usd": estimate,
        "budget": reservation.get("decision") if reservation else None,
        "normalisation": normalisation,
        "asset": approved,
        "plan": plan,
    }