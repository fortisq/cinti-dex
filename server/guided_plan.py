"""Guided Create G3: Plan Room and capability resolution from a draft.

The guided draft is not a project yet, so this module builds a blueprint-shaped
document in memory and reuses the existing Plan Room local planner and gameplay
assembly. No project, revision, or spend is created.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any

import assembly
import engine_catalog
import plan_room
import providers

SCHEMA = "cinti-dex.guided-plan/1"


from dex_util import utcnow as _utcnow

def _genres(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in str(value or "").split(",") if item.strip()]


def draft_document(session: dict) -> dict:
    """Map the classic-wizard draft shape to a planning document."""
    draft = session.get("draft") or {}
    features = []
    for item in draft.get("features") or []:
        if not isinstance(item, dict):
            continue
        features.append({
            "id": item.get("id"),
            "name": item.get("name"),
            "description": item.get("description") or item.get("name"),
            "priority": item.get("priority") or "must",
            "asset_ids": item.get("asset_ids") or [],
            "reference_ids": item.get("reference_ids") or [],
            "level_ids": item.get("level_ids") or [],
        })
    milestones = copy.deepcopy(draft.get("milestones") or [])
    tests = copy.deepcopy(draft.get("tests") or [])
    selected = copy.deepcopy(draft.get("selected") or [])
    return {
        "schema": "cinti-dex.game-blueprint/1",
        "revision": 1,
        "status": "draft",
        "identity": {
            "name": draft.get("name") or "Untitled project",
            "studio": draft.get("studio") or "Studio Owner",
            "logline": draft.get("logline") or "",
            "pitch": draft.get("pitch") or "",
        },
        "engine": {
            "name": draft.get("engine") or "unity",
            "version": draft.get("engineVersion") or "",
            "render_pipeline": engine_catalog.RENDER_PIPELINES.get(
                draft.get("engine") or "unity", "default"),
        },
        "game": {
            "genres": _genres(draft.get("genres")),
            "perspective": draft.get("perspective") or "third_person",
            "players": {"mode": draft.get("playersMode") or "single"},
            "features": features,
            "world": {
                "setting": draft.get("setting") or "",
                "tone": draft.get("tone") or "",
            },
        },
        "production": {
            "milestones": milestones,
            "tests": tests,
            "budget": {
                "paid_jobs_enabled": bool(draft.get("paidJobs")),
                "project": {
                    "soft_cap": draft.get("budgetSoft") or 0,
                    "hard_cap": draft.get("budgetHard") or 0,
                },
            },
            "providers": {
                "roles": {
                    "planner": {
                        "provider": session.get("provider") or "deterministic",
                        "model": session.get("model") or "guided-g1",
                        "mode": "local",
                        "approved": True,
                    }
                }
            },
        },
        "assets": {
            "selected": selected,
            "gaps": copy.deepcopy(draft.get("gaps") or []),
        },
        "art": {
            "style": draft.get("style") or "",
            "palette": copy.deepcopy(draft.get("palette") or []),
        },
    }


def _constraints(session: dict, payload: dict | None = None) -> dict:
    draft = session.get("draft") or {}
    payload = payload or {}
    players = str(draft.get("playersMode") or "single").lower()
    scope = payload.get("scope")
    if not scope:
        scope = "full_game" if players in ("mmo", "multiplayer") else "vertical_slice"
    constraints = {
        "scope": scope,
        "target_platforms": payload.get("target_platforms") or ["windows"],
        "timeline_weeks": payload.get("timeline_weeks") or 12,
        "team_size": payload.get("team_size") or 4,
        "multiplayer": (
            bool(payload.get("multiplayer"))
            if payload.get("multiplayer") is not None
            else players in ("mmo", "multiplayer", "coop")
        ),
        "art_style": payload.get("art_style") or draft.get("style") or draft.get("tone") or "",
        "engine_preference": payload.get("engine_preference") or draft.get("engine"),
        "budget_usd": payload.get("budget_usd") or 0,
    }
    return plan_room._normalise_constraints(constraints)


def _route_log(session: dict, provider_store: providers.ProviderStore | None) -> list[dict]:
    store = provider_store or providers.ProviderStore()
    entries = []
    for role in ("planner", "designer", "coder", "vision_critic"):
        info = store.resolve_route(role)
        entries.append({
            "role": role,
            "provider": info["provider"],
            "model": info["model"],
            "mode": info["mode"],
            "configured": info["configured"],
            "status": "used" if role == "planner" and
            str(session.get("provider") or "deterministic") != "deterministic"
            else ("available" if info["configured"] else "missing key"),
        })
    entries.insert(0, {
        "role": "orchestrator",
        "provider": session.get("provider") or "deterministic",
        "model": session.get("model") or "guided-g1",
        "mode": "plan",
        "configured": True,
        "status": "used" if str(session.get("provider") or "deterministic")
        != "deterministic" else "fallback",
    })
    return entries


def _budget_proposal(session: dict, constraints: dict) -> dict:
    draft = session.get("draft") or {}
    soft = float(draft.get("budgetSoft") or 0)
    hard = float(draft.get("budgetHard") or 0)
    full = constraints.get("scope") == "full_game"
    suggested_hard = 100.0 if full else 25.0
    suggested_soft = 50.0 if full else 10.0
    return {
        "current": {
            "soft_cap_usd": soft,
            "hard_cap_usd": hard,
            "paid_jobs_enabled": bool(draft.get("paidJobs")),
        },
        "suggested": {
            "project_soft_cap_usd": suggested_soft,
            "project_hard_cap_usd": suggested_hard,
            "note": "Set caps in Classic > Plan before any paid generation. "
                    "G3 resolves the plan only; it does not spend.",
        },
        "status": "configured" if hard > 0 and draft.get("paidJobs") else "unset",
        "requires_approval": True,
    }


def _shelf_systems(session: dict) -> dict:
    return {str(item.get("id")): item for item in
            ((session.get("shelf") or {}).get("systems") or []) if isinstance(item, dict)}


def _apply_shelf_builds(session: dict, capability_plan: dict, choice: dict) -> None:
    """Capabilities the user chose to build from a playbook or template are
    planned work, not module gaps. They stay required and keep their smoke
    test; they no longer block approval."""
    planned = set(choice.get("playbook_capabilities") or [])
    if not planned:
        return
    systems = _shelf_systems(session)
    rows = capability_plan.get("capabilities") or []
    converted: set[str] = set()
    for row in rows:
        if row.get("id") not in planned or row.get("status") != "gap":
            continue
        system = systems.get(row["id"]) or {}
        if system.get("status") == "template":
            row["status"] = "template"
            row["module_name"] = system.get("module_name")
            row["licence"] = system.get("licence")
            row["build_from"] = f"template {system.get('module_name')}"
        else:
            row["status"] = "playbook"
            row["build_from"] = "playbook " + ", ".join(system.get("playbooks") or [])
        row["playbooks"] = list(system.get("playbooks") or [])
        converted.add(row["id"])
    if not converted:
        return
    capability_plan["blockers"] = [
        item for item in capability_plan.get("blockers") or []
        if not (isinstance(item, dict) and item.get("capability_id") in converted
                and "module" in str(item.get("reason") or ""))]
    capability_plan["planned_builds"] = sorted(converted)
    capability_plan.setdefault("warnings", []).append(
        "Built from playbook/template (no registry module): " + ", ".join(sorted(converted))
        + ". Each still needs its capability smoke test before release.")
    if not capability_plan["blockers"]:
        capability_plan["status"] = "ready"


def _shelf_summary(session: dict, choice: dict) -> dict | None:
    if not choice:
        return None
    pulled = session.get("shelf") or {}
    extras = {str(item.get("id")): item for item in pulled.get("extras") or []}
    return {
        "engine": choice.get("engine"),
        "capabilities": list(choice.get("capabilities") or []),
        "planned_builds": list(choice.get("playbook_capabilities") or []),
        "modules": [{"id": module_id,
                     "name": (extras.get(module_id) or {}).get("name"),
                     "category": (extras.get(module_id) or {}).get("category"),
                     "licence": (extras.get(module_id) or {}).get("licence"),
                     "usage_note": (extras.get(module_id) or {}).get("usage_note")}
                    for module_id in choice.get("modules") or []],
        "playbooks": list(choice.get("playbooks") or []),
        "assets": len(choice.get("assets") or []),
    }


def build_plan(session: dict, *, constraints: dict | None = None,
               provider_store: providers.ProviderStore | None = None,
               capabilities: list[str] | None = None,
               capability_modules: dict[str, str] | None = None,
               auto_capabilities: bool = True) -> dict:
    document = draft_document(session)
    draft = session.get("draft") or {}
    choice = draft.get("shelf") or {}
    if not isinstance(choice, dict) or choice.get("engine") != draft.get("engine"):
        choice = {}
    if choice and auto_capabilities and capabilities is None:
        # The user picked systems on the shelf; that is the selection.
        capabilities = list(choice.get("capabilities") or [])
        auto_capabilities = False
    intent = " ".join(filter(None, [
        str(draft.get("pitch") or "").strip(),
        str(draft.get("logline") or "").strip(),
        str(draft.get("name") or "").strip(),
    ])) or "Build the guided project"
    normal = _constraints(session, constraints)
    plan = plan_room._local_plan(
        document, intent, normal,
        engine_override=str(draft.get("engine") or "") or None,
        capability_selection={
            "mode": "auto" if auto_capabilities else "manual",
            "selected": [str(item) for item in (capabilities or [])],
            "modules": {str(key): str(value)
                        for key, value in (capability_modules or {}).items()},
        },
    )
    capability_plan = plan.get("capability_plan") or {}
    _apply_shelf_builds(session, capability_plan, choice)
    skipped = [item for item in capability_plan.get("skipped") or []
               if isinstance(item, dict)]
    gaps = []
    for item in skipped:
        gap = {
            "capability_id": item.get("capability_id"),
            "reason": item.get("reason") or "no engine module",
            "remediation": "Acquire or port a module, or deselect the capability.",
            "severity": "blocking",
        }
        gaps.append(gap)
        capability_plan.setdefault("blockers", []).append(gap)
        plan.setdefault("risks", []).append(
            f"Capability gap: {gap['capability_id']} - {gap['reason']}. "
            f"{gap['remediation']}")
    for blocker in capability_plan.get("blockers") or []:
        if isinstance(blocker, dict) and not any(
                gap.get("capability_id") == blocker.get("capability_id")
                for gap in gaps):
            gaps.append({
                "capability_id": blocker.get("capability_id"),
                "reason": blocker.get("reason") or "assembly blocker",
                "remediation": blocker.get("remediation") or
                "Resolve the module gap before building.",
                "severity": "blocking",
            })
    if gaps:
        capability_plan["status"] = "blocked"
    plan["capability_plan"] = capability_plan
    plan["gaps"] = gaps
    plan["shelf"] = _shelf_summary(session, choice)
    plan["schema"] = SCHEMA
    plan["id"] = "GPLAN-" + uuid.uuid4().hex[:12]
    plan["session_id"] = session.get("id")
    plan["source"] = "guided_draft"
    plan["generated_at"] = _utcnow()
    plan["route_log"] = _route_log(session, provider_store)
    plan["budget_proposal"] = _budget_proposal(session, normal)
    plan["engine_recommendation"]["current_engine"] = draft.get("engine") or "unknown"
    base_summary = str(plan.get("summary") or "").split("Assembly:", 1)[0].rstrip()
    plan["summary"] = (
        f"{base_summary} Assembly: {assembly.describe(capability_plan)}. "
        f"Gaps: {len(gaps)}. Plan resolved from the guided draft; no project or "
        f"spend was created."
    ).strip()
    return plan


def summary(plan: dict | None) -> dict:
    plan = plan or {}
    capability = plan.get("capability_plan") or {}
    return {
        "schema": plan.get("schema") or SCHEMA,
        "id": plan.get("id"),
        "engine": (plan.get("engine_recommendation") or {}).get("engine"),
        "engine_version": (plan.get("engine_recommendation") or {}).get("version"),
        "capabilities": len(capability.get("capabilities") or []),
        "modules": len(capability.get("selected_modules") or []),
        "gaps": len(plan.get("gaps") or []),
        "assembly_status": capability.get("status"),
        "route_log": plan.get("route_log") or [],
        "budget_status": (plan.get("budget_proposal") or {}).get("status"),
        "generated_at": plan.get("generated_at"),
    }