"""Cast accepted DEX catalogue assets into a blueprint revision.

This is the DEX counterpart to casting generated assets. It only accepts
assets that are documented in the project licence manifest, compatible with the
project engine, and explicitly selected by the asset plan. The resulting
revision must validate and its completeness audit must stay green.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import asset_plan
import blueprint
import config
import database

CATEGORY_TYPE = {
    "3d": "model",
    "model": "model",
    "texture": "texture",
    "material": "material",
    "audio": "audio",
    "music": "music",
    "sfx": "audio",
    "interface": "ui",
    "ui": "ui",
    "animation": "animation",
    "vfx": "vfx",
}

IMPORT_DEFAULTS = {
    "model": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
              "pivot": "base", "collision": "convex", "lods": 2,
              "materials": 1, "texture_max": 2048,
              "import_preset": "unity-model"},
    "texture": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
                "pivot": "center", "import_preset": "unity-texture"},
    "audio": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
              "pivot": "origin", "import_preset": "unity-audio"},
    "music": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
              "pivot": "origin", "import_preset": "unity-audio"},
    "ui": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
           "pivot": "center", "import_preset": "unity-ui"},
}


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 48) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "asset")[:limit]


def _audit_id() -> str:
    return ("AUD-dexcast-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            + "-" + uuid.uuid4().hex[:6])


def _manifest(project_dir: Path) -> dict:
    path = project_dir / "licenses" / "manifest.json"
    if not path.exists():
        raise ValueError("project has no licence manifest; run licensing first")
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(item.get("asset_id")): item for item in data.get("assets") or []}


def _file_hash(rel_path: str) -> str | None:
    try:
        path = config.abs_path(rel_path)
    except Exception:  # noqa: BLE001
        return None
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def _asset_type(category: str) -> str:
    return CATEGORY_TYPE.get((category or "").lower(), "other")


def _feature_for(need: dict, features: dict) -> str:
    text = f"{need.get('description') or ''} {need.get('category') or ''}".lower()
    wanted = None
    if "click" in text or "menu" in text:
        wanted = "F-007"
    elif "sword" in text or "attack" in text or "hit" in text:
        wanted = "F-002"
    elif "screen" in text or "ui" in text or "hud" in text:
        wanted = "F-006"
    return wanted if wanted in features else ""


def cast_dex(blueprint_store, project_id: str, plan_id: str,
             need_ids: list[str], *, cast_by: str,
             allow_review: bool = False) -> dict:
    cast_by = (cast_by or "").strip()
    if not cast_by:
        raise ValueError("cast_by is required")
    need_ids = [str(item).strip() for item in need_ids or [] if str(item).strip()]
    if not need_ids:
        raise ValueError("need_ids is required")
    if len(set(need_ids)) != len(need_ids):
        raise ValueError("need_ids contains duplicates")

    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    project_dir = Path(project["directory"])
    engine = str((document.get("engine") or {}).get("name") or "").lower() or None
    plan = asset_plan.AssetPlanStore(project_dir).get(plan_id)
    if plan.get("status") != "accepted":
        raise ValueError("accept the asset plan before casting")
    licence_map = _manifest(project_dir)

    candidate = copy.deepcopy(document)
    assets = candidate.setdefault("assets", {})
    selected = assets.setdefault("selected", [])
    licences = {item.get("id") for item in assets.get("licences") or []
                if isinstance(item, dict)}
    features = {item.get("id"): item for item in
                ((candidate.get("game") or {}).get("features") or [])
                if isinstance(item, dict)}
    milestones = {item.get("id"): item for item in
                  ((candidate.get("production") or {}).get("milestones") or [])
                  if isinstance(item, dict)}
    existing_ids = {item.get("id") for item in selected}
    existing_dex = {str((item.get("dex") or {}).get("asset_id"))
                    for item in selected if isinstance(item, dict)}
    needs = {item.get("id"): item for item in plan.get("needs") or []}

    cast: list[dict] = []
    skipped: list[dict] = []
    for need_id in need_ids:
        need = needs.get(need_id)
        if need is None:
            skipped.append({"need_id": need_id, "reason": "need not found"})
            continue
        chosen = need.get("selected")
        if not chosen:
            skipped.append({"need_id": need_id, "reason": "no selected asset"})
            continue
        asset_id = str(chosen.get("asset_id"))
        licence = licence_map.get(asset_id)
        if licence is None:
            skipped.append({"need_id": need_id, "reason": "asset missing from licence manifest"})
            continue
        if licence.get("status") != "documented" and not allow_review:
            skipped.append({"need_id": need_id,
                            "reason": f"licence status is {licence.get('status')}"})
            continue
        licence_id = licence.get("licence_id")
        if licence_id not in licences:
            skipped.append({"need_id": need_id,
                            "reason": f"licence {licence_id} is not in the blueprint"})
            continue

        row = database.get_asset(int(asset_id)) if asset_id.isdigit() else None
        if row is None:
            skipped.append({"need_id": need_id, "reason": "catalogue asset not found"})
            continue
        if not asset_plan._engine_compatible(row, engine):
            skipped.append({"need_id": need_id, "reason": f"incompatible with {engine}"})
            continue
        if asset_id in existing_dex:
            skipped.append({"need_id": need_id, "reason": "already cast"})
            continue

        asset_type = _asset_type(str(row.get("category") or need.get("category") or ""))
        feature_id = _feature_for(need, features)
        milestone_id = str((features.get(feature_id) or {}).get("milestone_id")
                           or need.get("milestone_id") or "M-01")
        if milestone_id not in milestones:
            milestone_id = next(iter(milestones), "")
        base_id = f"AST-dex-{_slug(str(row.get('source') or 'dex'), 16)}-{asset_id}"
        entry_id = base_id
        suffix = 2
        while entry_id in existing_ids:
            entry_id = f"{base_id}-{suffix}"
            suffix += 1

        entry = {
            "id": entry_id,
            "name": str(row.get("file_name") or chosen.get("name") or need_id)[:120],
            "type": asset_type,
            "source": "dex",
            "dex": {
                "pack_id": f"DEX-{_slug(str(row.get('source') or 'pack'), 20)}-"
                           f"{_slug(str(row.get('pack_name') or 'pack'), 32)}",
                "member_path": str(row.get("rel_path") or chosen.get("rel_path")),
                "asset_id": asset_id,
            },
            "licence_id": licence_id,
            "engine_import": copy.deepcopy(IMPORT_DEFAULTS.get(asset_type)
                                           or IMPORT_DEFAULTS["model"]),
            "status": "approved",
            "placeholder": False,
            "milestone_id": milestone_id,
            "feature_ids": [feature_id] if feature_id else [],
        }
        digest = _file_hash(str(row.get("rel_path") or ""))
        if digest:
            entry["hash"] = digest
        selected.append(entry)
        existing_ids.add(entry_id)
        existing_dex.add(asset_id)
        if feature_id:
            feature = features[feature_id]
            feature.setdefault("asset_ids", [])
            if entry_id not in feature["asset_ids"]:
                feature["asset_ids"].append(entry_id)
        cast.append({"need_id": need_id, "asset_id": asset_id, "entry_id": entry_id,
                     "name": entry["name"], "licence_id": licence_id})

    if not cast:
        return {"already_cast": True, "revision": project.get("revision"),
                "audit": project.get("audit"), "cast": [], "skipped": skipped,
                "project": project}

    candidate["updated_at"] = _utcnow()
    report = blueprint.validate_blueprint(candidate)
    if not report.ok:
        raise ValueError("casting would make the blueprint invalid: "
                         + "; ".join(issue.message for issue in report.issues[:5]))
    audit = blueprint.compute_audit(
        candidate, project_id=project_id, audit_id=_audit_id(),
        previous_audit=project.get("audit"), blueprint_sha256=None)
    if audit.get("status") != "green":
        raise ValueError("casting would not leave a green audit: "
                         + str(audit.get("summary")))
    revision = blueprint_store.save_revision(project_id, candidate)
    audit["blueprint_revision"] = revision["revision"]
    saved_audit = blueprint_store.save_audit(project_id, audit)
    saved_plan = asset_plan.AssetPlanStore(project_dir).record_cast(
        plan_id, cast, revision["revision"], cast_by)
    return {"already_cast": False, "revision": revision, "audit": saved_audit,
            "cast": cast, "skipped": skipped, "plan": saved_plan,
            "project": blueprint_store.get_project(project_id)}