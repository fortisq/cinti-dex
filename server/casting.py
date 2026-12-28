"""
Cinti DEX - cast approved generated assets into a blueprint revision.

Casting is an explicit revision action:

- only approved generated assets can be cast
- the asset's licence must already exist in the blueprint (or be supplied)
- engine import settings are required
- the resulting blueprint must validate and the completeness audit must stay green
- the revision and its audit are saved together

No file is copied here; the approved asset already lives in
Assets/Generated/<project>/<category>/ from the review step.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any

import blueprint

REQUIRED_IMPORT = ("scale", "units", "forward", "up", "pivot")


from dex_util import utcnow as _utcnow

def _audit_id() -> str:
    return "AUD-cast-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


class CastBlocked(ValueError):
    def __init__(self, message: str, *, missing_licences: list | None = None,
                 missing_import: list | None = None, report=None, audit=None):
        super().__init__(message)
        self.missing_licences = missing_licences or []
        self.missing_import = missing_import or []
        self.report = report
        self.audit = audit

    def as_dict(self) -> dict:
        return {
            "error": str(self),
            "missing_licences": self.missing_licences,
            "missing_import": self.missing_import,
            "report": self.report.as_dict() if self.report is not None else None,
            "audit": self.audit,
        }


def _import_ready(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return all(value.get(key) not in (None, "") for key in REQUIRED_IMPORT)


def _licence_dict(value: Any, licence_id: str) -> dict | None:
    if not isinstance(value, dict):
        return None
    candidate = copy.deepcopy(value)
    candidate.setdefault("id", licence_id)
    if candidate.get("id") != licence_id:
        return None
    return candidate


def _entry(record: dict, engine_import: dict, milestone_id: str, feature_id: str) -> dict:
    entry: dict[str, Any] = {
        "id": record["asset_id"],
        "name": record["name"],
        "category": record["category"],
        "source_path": record["source_path"],
        "status": "approved",
        "hash": record["hash"],
        "created_at": record.get("created_at") or _utcnow(),
        "placeholder": False,
        "licence_id": record["licence_id"],
        "engine_import": copy.deepcopy(engine_import),
        "approved_by": record.get("approved_by") or "unknown",
        "approved_at": record.get("approved_at") or record.get("created_at") or _utcnow(),
    }
    optional = {
        "description": record.get("description"),
        "kind": record.get("kind"),
        "ext": record.get("ext"),
        "final_path": record.get("final_path"),
        "preview_path": record.get("preview_path"),
        "provider": record.get("provider"),
        "model": record.get("model"),
        "prompt": record.get("prompt"),
        "seed": record.get("seed"),
        "pipeline": record.get("pipeline"),
        "tool": record.get("tool"),
        "rights_note": record.get("rights_note"),
        "perceptual_hash": record.get("perceptual_hash"),
        "width": record.get("width"),
        "height": record.get("height"),
        "poly_count": record.get("poly_count"),
        "duration": record.get("duration"),
    }
    for key, value in optional.items():
        if value not in (None, ""):
            entry[key] = value
    if record.get("version") not in (None, ""):
        entry["version"] = str(record["version"])
    if record.get("tags"):
        entry["tags"] = record["tags"]
    if milestone_id:
        entry["milestone_id"] = milestone_id
    if feature_id:
        entry["feature_id"] = feature_id
    return entry


def castable(blueprint_store, generated_store, project_id: str) -> list[dict]:
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    assets = document.get("assets") or {}
    listed = set(assets.get("generated") or [])
    licences = {l.get("id") for l in (assets.get("licences") or []) if isinstance(l, dict)}
    blueprints = {
        g.get("id"): g for g in (document.get("generated_assets") or []) if isinstance(g, dict)
    }
    rows = generated_store.list(project_id=project_id, status="approved")
    out = []
    for row in rows:
        import_ready = _import_ready(row.get("engine_import"))
        licence_present = row.get("licence_id") in licences
        in_blueprint = row["asset_id"] in listed
        blueprint_version = str((blueprints.get(row["asset_id"]) or {}).get("version") or "")
        needs_update = in_blueprint and blueprint_version != str(row["version"])
        out.append({
            "asset_id": row["asset_id"],
            "name": row["name"],
            "category": row["category"],
            "version": row["version"],
            "licence_id": row["licence_id"],
            "licence_present": licence_present,
            "import_ready": import_ready,
            "in_blueprint": in_blueprint,
            "blueprint_version": blueprint_version or None,
            "needs_update": needs_update,
            "castable": licence_present and import_ready and (not in_blueprint or needs_update),
            "catalog_path": row.get("catalog_path"),
        })
    return out


def cast_generated(blueprint_store, generated_store, project_id: str,
                   payload: dict) -> dict:
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    current_revision = project.get("revision")
    if not document:
        raise CastBlocked("project has no blueprint")

    asset_ids = payload.get("asset_ids") or ([payload["asset_id"]] if payload.get("asset_id") else [])
    asset_ids = [str(a) for a in asset_ids if a]
    if not asset_ids:
        raise CastBlocked("asset_ids is required")
    if len(set(asset_ids)) != len(asset_ids):
        raise CastBlocked("asset_ids contains duplicates")

    overrides = payload.get("overrides") or {}
    if not isinstance(overrides, dict):
        overrides = {}

    candidate = copy.deepcopy(document)
    candidate.setdefault("assets", {})
    candidate["assets"].setdefault("generated", [])
    candidate["assets"].setdefault("licences", [])
    candidate.setdefault("generated_assets", [])

    existing_generated = {
        g.get("id"): g for g in candidate["generated_assets"] if isinstance(g, dict)
    }
    listed = set(candidate["assets"]["generated"])
    licences = {
        l.get("id"): l for l in candidate["assets"]["licences"] if isinstance(l, dict) and l.get("id")
    }
    features = {f.get("id"): f for f in (candidate.get("game") or {}).get("features", [])}
    levels = {l.get("id"): l for l in ((candidate.get("game") or {}).get("world") or {}).get("levels", [])}
    milestones = {m.get("id"): m for m in ((candidate.get("production") or {}).get("milestones", []))}

    missing_licences: list[dict] = []
    missing_import: list[str] = []
    cast_ids: list[str] = []
    changed = False

    for asset_id in asset_ids:
        try:
            record = generated_store.get(project_id, asset_id)
        except KeyError as exc:
            raise CastBlocked(f"generated asset not found: {asset_id}") from exc
        if record.get("status") != "approved":
            raise CastBlocked(
                f"generated asset {asset_id} is {record.get('status')}; only approved assets can be cast"
            )
        if not record.get("final_path"):
            raise CastBlocked(f"generated asset {asset_id} has no final_path")
        if not record.get("approved_by") or not record.get("approved_at"):
            raise CastBlocked(f"generated asset {asset_id} has no approval record")

        per = overrides.get(asset_id) if isinstance(overrides.get(asset_id), dict) else {}
        existing_entry = existing_generated.get(asset_id) or {}
        engine_import = per.get("engine_import") or payload.get("engine_import") or record.get("engine_import") or {}
        if not _import_ready(engine_import):
            missing_import.append(asset_id)
            continue

        licence_id = record.get("licence_id") or ""
        if not licence_id:
            missing_licences.append({"asset_id": asset_id, "licence_id": None})
            continue
        if licence_id not in licences:
            candidate_licence = (
                _licence_dict(per.get("licence"), licence_id)
                or _licence_dict(payload.get("licence"), licence_id)
                or next((_licence_dict(item, licence_id) for item in (payload.get("licences") or [])
                         if isinstance(item, dict) and item.get("id") == licence_id), None)
            )
            if candidate_licence:
                licences[licence_id] = candidate_licence
                candidate["assets"]["licences"].append(candidate_licence)
            else:
                missing_licences.append({"asset_id": asset_id, "licence_id": licence_id})
                continue

        feature_id = (per.get("feature_id") or payload.get("feature_id")
                      or record.get("feature_id") or existing_entry.get("feature_id") or "")
        if feature_id and feature_id not in features:
            raise CastBlocked(f"feature not found: {feature_id}")
        level_id = per.get("level_id") or payload.get("level_id") or ""
        if not level_id:
            level_id = next((lid for lid, level in levels.items()
                             if asset_id in (level.get("asset_ids") or [])), "")
        if not level_id and len(levels) == 1:
            level_id = next(iter(levels))
        if level_id and level_id not in levels:
            raise CastBlocked(f"level not found: {level_id}")
        milestone_id = (per.get("milestone_id") or payload.get("milestone_id")
                        or record.get("milestone_id") or existing_entry.get("milestone_id") or "")
        if not milestone_id and milestones:
            milestone_id = next(iter(milestones))
        if milestone_id and milestone_id not in milestones:
            raise CastBlocked(f"milestone not found: {milestone_id}")

        entry = _entry(record, engine_import, milestone_id, feature_id)
        previous = existing_generated.get(asset_id)
        if previous != entry:
            existing_generated[asset_id] = entry
            changed = True
        if asset_id not in listed:
            listed.add(asset_id)
            changed = True
        if feature_id and asset_id not in (features[feature_id].setdefault("asset_ids", [])):
            features[feature_id]["asset_ids"].append(asset_id)
            changed = True
        if level_id and asset_id not in (levels[level_id].setdefault("asset_ids", [])):
            levels[level_id]["asset_ids"].append(asset_id)
            changed = True
        cast_ids.append(asset_id)

    if missing_licences or missing_import:
        problems = []
        if missing_licences:
            problems.append("missing licences: " + ", ".join(
                f"{m['asset_id']} ({m['licence_id']})" for m in missing_licences
            ))
        if missing_import:
            problems.append("missing engine import settings: " + ", ".join(missing_import))
        raise CastBlocked("; ".join(problems), missing_licences=missing_licences,
                          missing_import=missing_import)

    if not changed:
        return {
            "already_cast": True,
            "revision": current_revision,
            "audit": project.get("audit"),
            "cast": [],
            "project": project,
        }

    candidate["generated_assets"] = list(existing_generated.values())
    candidate["assets"]["generated"] = sorted(listed)
    candidate["revision"] = int(current_revision) + 1
    candidate["parent_revision"] = current_revision
    candidate["status"] = "draft"
    candidate["approved_at"] = None
    candidate["approved_by"] = None
    candidate["updated_at"] = _utcnow()

    report = blueprint.validate_blueprint(candidate)
    if not report.ok:
        raise CastBlocked("casting would make the blueprint invalid", report=report)

    audit = blueprint.compute_audit(
        candidate,
        project_id=project_id,
        audit_id=_audit_id(),
        previous_audit=project.get("audit"),
        blueprint_sha256=None,
    )
    if audit.get("status") != "green":
        raise CastBlocked("casting would not leave a green audit", audit=audit)

    revision = blueprint_store.save_revision(project_id, candidate)
    audit["blueprint_revision"] = revision["revision"]
    saved_audit = blueprint_store.save_audit(project_id, audit)
    return {
        "already_cast": False,
        "revision": revision,
        "audit": saved_audit,
        "cast": cast_ids,
        "project": blueprint_store.get_project(project_id),
    }