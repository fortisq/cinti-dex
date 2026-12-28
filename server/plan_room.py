"""Pre-build Plan Room: engine choice, scope, template, tests, and risks.

The Plan Room is deliberately separate from the strict blueprint schema. It
produces an approvable plan before any engine code is generated, then leaves the
existing blueprint/revision flow as the source of truth for builds.
"""

from __future__ import annotations

import json
import os
import re
from copy import deepcopy
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import assembly
import database
import engine_catalog
import providers

SCHEMA = "cinti-dex.plan-room/1"
ROLE = "planner"
CATEGORY = "text"
DEFAULT_MAX_TOKENS = 3000
MAX_TOKENS_LIMIT = 4096
SCOPES = ("prototype", "vertical_slice", "full_game")
ENGINES = engine_catalog.ENGINES
ENGINE_VERSIONS = engine_catalog.VERSIONS
ENGINE_TARGETS = engine_catalog.TARGETS
ENGINE_DEFAULTS = engine_catalog.DEFAULTS
RETIRED_MODELS = providers.RETIRED_MODELS


class PlanRoomError(ValueError):
    pass


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 48) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "plan")[:limit]


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _normalise_constraints(payload: dict | None) -> dict:
    payload = payload or {}
    scope = str(payload.get("scope") or "vertical_slice").lower()
    if scope not in SCOPES:
        scope = "vertical_slice"
    targets = []
    for item in _as_list(payload.get("target_platforms")):
        value = str(item or "").lower().strip()
        if value and value not in targets:
            targets.append(value)
    if not targets:
        targets = ["windows"]
    preference = str(payload.get("engine_preference") or "").lower().strip()
    if preference not in ENGINES:
        preference = None
    try:
        timeline = max(1, int(payload.get("timeline_weeks") or 12))
    except (TypeError, ValueError):
        timeline = 12
    try:
        team = max(1, int(payload.get("team_size") or 4))
    except (TypeError, ValueError):
        team = 4
    try:
        budget = max(0.0, float(payload.get("budget_usd") or 0.0))
    except (TypeError, ValueError):
        budget = 0.0
    return {
        "scope": scope,
        "target_platforms": targets,
        "timeline_weeks": timeline,
        "team_size": team,
        "multiplayer": bool(payload.get("multiplayer")),
        "art_style": str(payload.get("art_style") or "")[:240],
        "engine_preference": preference,
        "budget_usd": budget,
    }


def _project_summary(document: dict) -> dict:
    identity = document.get("identity") or {}
    engine = document.get("engine") or {}
    game = document.get("game") or {}
    production = document.get("production") or {}
    assets = document.get("assets") or {}
    features = [item for item in _as_list(game.get("features")) if isinstance(item, dict)]
    milestones = [item for item in _as_list(production.get("milestones"))
                  if isinstance(item, dict)]
    tests = [item for item in _as_list(production.get("tests"))
             if isinstance(item, dict)]
    selected = [item for item in _as_list(assets.get("selected"))
                if isinstance(item, dict)]
    approved = [item for item in selected if item.get("status") == "approved"]
    placeholders = [item for item in selected if item.get("placeholder")]
    return {
        "name": identity.get("name") or "Untitled project",
        "logline": identity.get("logline") or "",
        "pitch": identity.get("pitch") or "",
        "engine": {
            "name": str(engine.get("name") or "").lower(),
            "version": engine.get("version"),
            "render_pipeline": engine.get("render_pipeline"),
        },
        "genres": _as_list(game.get("genres")),
        "perspective": game.get("perspective") or "third_person",
        "players": game.get("players") or {},
        "features": features,
        "milestones": milestones,
        "tests": tests,
        "selected_assets": selected,
        "selected_asset_ids": [str(item.get("id")) for item in selected],
        "approved_assets": len(approved),
        "placeholder_assets": len(placeholders),
        "asset_gaps": len(_as_list(assets.get("gaps"))),
        "revision": document.get("revision"),
        "status": document.get("status"),
    }


def _keyword_score(text: str) -> dict[str, float]:
    scores = {engine: 0.0 for engine in ENGINES}
    words = {
        "unity": ("unity", "c#", "csharp", "mobile", "asset store", "monetization"),
        "unreal": ("unreal", "aaa", "open world", "cinematic", "high fidelity",
                   "nanite", "lumen", "console", "ray tracing"),
        "godot": ("godot", "2d", "pixel", "indie", "game jam", "handheld",
                  "small team", "open source"),
        "bevy": ("bevy", "ecs", "rust", "simulation", "procedural", "performance"),
    }
    for engine, phrases in words.items():
        for phrase in phrases:
            if phrase in text:
                scores[engine] += 1.5
    return scores


def _engine_recommendation(summary: dict, intent: str,
                           constraints: dict, override: str | None = None) -> dict:
    text = " ".join([
        intent.lower(),
        str(summary.get("pitch") or "").lower(),
        str(summary.get("logline") or "").lower(),
        " ".join(str(item).lower() for item in summary.get("genres") or []),
        constraints.get("art_style", "").lower(),
    ])
    scores = {engine: 1.0 for engine in ENGINES}
    for engine, value in _keyword_score(text).items():
        scores[engine] += value
    current = summary["engine"].get("name") or ""
    if current in scores:
        scores[current] += 2.5
    preference = constraints.get("engine_preference")
    if preference in scores:
        scores[preference] += 12.0
    scope = constraints["scope"]
    if scope == "prototype":
        scores["godot"] += 0.9
        scores["bevy"] += 0.4
        scores["unreal"] -= 0.6
    elif scope == "full_game":
        scores["unreal"] += 0.5
        scores["unity"] += 0.5
        scores["godot"] -= 0.2
    if constraints["team_size"] <= 2:
        scores["godot"] += 0.35
        scores["bevy"] += 0.2
        scores["unreal"] -= 0.2
    if constraints["timeline_weeks"] <= 12:
        scores["godot"] += 0.3
        scores["unreal"] -= 0.3
    if constraints["multiplayer"]:
        scores["unreal"] += 0.4
        scores["unity"] += 0.3
        scores["godot"] += 0.2
    for target in constraints["target_platforms"]:
        for engine in ENGINES:
            if target not in ENGINE_TARGETS[engine]:
                scores[engine] -= 0.6
    if override in scores:
        scores[override] += 8.0
    scores = {engine: max(0.05, round(score, 4))
              for engine, score in scores.items()}
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    chosen, chosen_score = ordered[0]
    total = sum(scores.values()) or 1.0
    reasons = []
    if chosen == current:
        reasons.append(f"Keeps the current {chosen} project and its existing tests.")
    elif current:
        reasons.append(f"Changes from {current} to {chosen} based on the requested plan.")
    else:
        reasons.append(f"No engine is pinned; {chosen} is the strongest match.")
    if preference == chosen:
        reasons.append("The selected engine preference is respected.")
    if scope == "prototype" and chosen in ("godot", "bevy"):
        reasons.append("Prototype scope favours a lightweight engine and fast iteration.")
    if scope == "full_game" and chosen == "unreal":
        reasons.append("Full-game scope with high-fidelity content favours Unreal.")
    if constraints["multiplayer"]:
        reasons.append("Multiplayer is recorded as a first-class constraint.")
    for target in constraints["target_platforms"]:
        if target in ENGINE_TARGETS[chosen]:
            reasons.append(f"Target {target} is supported by the adapter plan.")
    alternatives = [
        {"engine": engine, "score": score,
         "why": ("Strong alternative; review template and build-target differences."
                 if engine != chosen else "Selected engine.")}
        for engine, score in ordered[1:4]
    ]
    version = (summary["engine"].get("version")
               if chosen == current and summary["engine"].get("version")
               else ENGINE_VERSIONS[chosen])
    return {
        "engine": chosen,
        "version": version,
        "current_engine": current or None,
        "change_required": bool(current and current != chosen),
        "confidence": round(chosen_score / total, 2),
        "reasons": reasons,
        "alternatives": alternatives,
    }


def _default_features(scope: str) -> list[dict]:
    rows = [
        ("Player controller and camera", "Gameplay", "must"),
        ("Core interaction loop", "Design", "must"),
        ("Readable combat or challenge beat", "Gameplay", "must"),
        ("HUD and feedback", "UI", "must"),
        ("Save/checkpoint or session state", "Systems", "should"),
        ("Build, smoke test, and release gate", "Production", "must"),
    ]
    if scope == "prototype":
        rows = rows[:4]
    return [
        {"id": f"F-{index:03d}", "name": name, "owner": owner,
         "priority": priority, "status": "planned"}
        for index, (name, owner, priority) in enumerate(rows, start=1)
    ]


def _default_milestones(scope: str) -> list[dict]:
    names = [
        ("First playable", "One controlled character in a test space."),
        ("Vertical slice", "One complete loop with real assets and feedback."),
        ("Release candidate", "Packaged build, screenshots, playtest, and gate."),
    ]
    if scope == "prototype":
        names = names[:2]
    return [
        {"id": f"M-{index:02d}", "name": name, "objective": objective,
         "order": index, "status": "planned"}
        for index, (name, objective) in enumerate(names, start=1)
    ]


def _default_tests(scope: str) -> list[dict]:
    tests = [
        {"id": "T-001", "name": "Core loop is playable", "type": "play",
         "expected": "The player can complete the core loop.", "status": "planned"},
        {"id": "T-002", "name": "Visual evidence exists", "type": "visual",
         "expected": "Screenshots show authored, textured assets.", "status": "planned"},
        {"id": "T-003", "name": "Build is executable", "type": "build",
         "expected": "The target platform build starts and exits cleanly.", "status": "planned"},
        {"id": "T-004", "name": "Release gate", "type": "release_gate",
         "expected": "No raw AI geometry, untextured primitives, or placeholders.",
         "status": "planned"},
    ]
    return tests if scope != "prototype" else tests[:3]


def _template_plan(summary: dict, constraints: dict, engine: str,
                   version: str) -> dict:
    scope = constraints["scope"]
    features = summary["features"] or _default_features(scope)
    milestones = summary["milestones"] or _default_milestones(scope)
    tests = summary["tests"] or _default_tests(scope)
    requested = constraints["target_platforms"]
    supported = sorted(ENGINE_TARGETS[engine])
    targets = [target for target in requested if target in ENGINE_TARGETS[engine]]
    unsupported = [target for target in requested if target not in ENGINE_TARGETS[engine]]
    if not targets:
        targets = [target for target in ("windows", "linux", "webgl")
                   if target in ENGINE_TARGETS[engine]][:1] or supported[:1]
    template_id = _slug(f"{engine}-{summary.get('perspective')}-{scope}")
    return {
        "id": template_id,
        "name": f"{engine.title()} {summary.get('perspective', 'third-person')} {scope.replace('_', ' ')}",
        "engine": engine,
        "version": version,
        "perspective": summary.get("perspective"),
        "features": features,
        "milestones": milestones,
        "tests": tests,
        "build_targets": targets,
        "unsupported_targets": unsupported,
        "steps": [
            "Generate the engine project from the approved template.",
            "Import and normalise selected DEX assets; block placeholders.",
            "Verify composition, textures, animation, and audio.",
            f"Build and smoke-test: {', '.join(targets)}.",
            "Capture screenshots and record a live playtest.",
            "Run the release gate, package artifacts, and publish.",
        ],
    }


def _asset_plan(summary: dict) -> dict:
    selected = summary["selected_assets"]
    return {
        "selected_count": len(selected),
        "approved_count": summary["approved_assets"],
        "placeholder_count": summary["placeholder_assets"],
        "gap_count": summary["asset_gaps"],
        "selected_ids": summary["selected_asset_ids"][:80],
        "rules": [
            "Only approved, textured DEX or generated assets may reach a release.",
            "Raw AI geometry and untextured primitives are prototype-only and labelled.",
            "Missing assets become explicit casting or generation tasks before build.",
        ],
    }


def _risks(summary: dict, constraints: dict, recommendation: dict,
           template: dict) -> list[str]:
    risks = []
    if recommendation["change_required"]:
        risks.append(
            f"Engine change: current blueprint is {recommendation['current_engine']}; "
            f"this plan recommends {recommendation['engine']}.")
    if template["unsupported_targets"]:
        risks.append(
            "Requested targets need an extra engine/toolchain: "
            + ", ".join(template["unsupported_targets"]) + ".")
    if summary["placeholder_assets"]:
        risks.append(f"{summary['placeholder_assets']} selected asset(s) are placeholders.")
    if summary["approved_assets"] < len(summary["selected_assets"]):
        risks.append("Some selected assets are not approved for release.")
    if summary["asset_gaps"]:
        risks.append(f"{summary['asset_gaps']} asset gap(s) must be resolved before build.")
    if len(summary["tests"]) < 2:
        risks.append("The blueprint has fewer than two acceptance tests; add play/build/gate coverage.")
    if constraints["scope"] == "full_game" and constraints["timeline_weeks"] < 16:
        risks.append("A full game in under 16 weeks is likely to overrun; consider a vertical slice first.")
    if not summary["features"]:
        risks.append("No features exist yet; the plan uses starter features and needs review.")
    return risks


def _local_plan(document: dict, intent: str, constraints: dict,
                engine_override: str | None = None,
                capability_selection: dict | None = None) -> dict:
    summary = _project_summary(document)
    recommendation = _engine_recommendation(
        summary, intent, constraints, override=engine_override)
    engine = recommendation["engine"]
    version = recommendation["version"]
    template = _template_plan(summary, constraints, engine, version)
    selection = capability_selection or {"mode": "auto", "selected": [], "modules": {}}
    capability_plan = assembly.build_plan(
        engine, summary=summary, intent=intent,
        selected=None if selection.get("mode") == "auto" else selection.get("selected") or [],
        overrides=selection.get("modules") or {},
        auto=(selection.get("mode") or "auto") == "auto")
    risks = _risks(summary, constraints, recommendation, template)
    for blocker in capability_plan.get("blockers") or []:
        risks.append(
            f"Assembly blocker: {blocker.get('capability_id')} - "
            f"{blocker.get('reason')}. {blocker.get('remediation')}")
    assumptions = [
        "The approved blueprint remains the build source of truth.",
        "Existing DEX assets are preferred; gaps become explicit casting or generation tasks.",
        "The plan is approved once, before code generation; build failures become reports, not questions.",
        "No raw AI geometry or untextured primitives are allowed in the release path.",
    ]
    blocking = []
    if recommendation["change_required"]:
        assumptions.append(
            "Changing engines requires a new blueprint revision and a fresh template; "
            "the plan does not silently rewrite the current revision.")
    return {
        "schema": SCHEMA,
        "intent": intent,
        "constraints": constraints,
        "summary": (
            f"{summary['name']}: {constraints['scope'].replace('_', ' ')} plan for "
            f"{', '.join(constraints['target_platforms'])}. "
            f"{len(template['features'])} features, {len(template['milestones'])} milestones, "
            f"{len(template['tests'])} acceptance tests. "
            f"Assembly: {assembly.describe(capability_plan)}."),
        "engine_recommendation": recommendation,
        "template": template,
        "capability_selection": selection,
        "capability_plan": capability_plan,
        "scope": {
            "scope": constraints["scope"],
            "target_platforms": constraints["target_platforms"],
            "timeline_weeks": constraints["timeline_weeks"],
            "team_size": constraints["team_size"],
            "multiplayer": constraints["multiplayer"],
            "feature_count": len(template["features"]),
            "milestone_count": len(template["milestones"]),
            "test_count": len(template["tests"]),
        },
        "asset_plan": _asset_plan(summary),
        "build_plan": {
            "targets": template["build_targets"],
            "steps": template["steps"],
            "requires": [
                f"{engine} editor/toolchain for the pinned version",
                "approved DEX assets and licence records",
                *[f"module {module['id']} ({module['licence']}) for {module['capability']}"
                  for module in capability_plan.get("selected_modules") or []],
                "optional provider key for AI-authored design briefs",
                "optional Jev key for AI playtests",
            ],
        },
        "acceptance_tests": template["tests"],
        "risks": risks,
        "assumptions": assumptions,
        "blocking_questions": blocking,
        "next_action": (
            "Review and approve this plan. Build the current revision, or create a "
            "new revision if the recommended engine differs."),
        "source": "local",
    }


def _provider_status(provider_store, document: dict) -> dict:
    if provider_store is None:
        return {"role": ROLE, "provider": None, "model": None, "mode": "local",
                "configured": False, "attempted": False, "used": False,
                "reason": "no provider store"}
    info = provider_store.resolve_route(ROLE, document)
    return {
        "role": ROLE,
        "provider": info["provider"],
        "model": info["model"],
        "mode": info["mode"],
        "configured": info["configured"],
        "attempted": False,
        "used": False,
        "reason": info["reason"],
    }


def _prompt(summary: dict, intent: str, constraints: dict) -> tuple[str, str]:
    system = (
        "You are Cinti DEX's planning director. Produce a pre-build plan for a "
        "game project. Return ONLY a JSON object, no markdown.\n"
        "Schema:\n"
        '{"summary": "...", "engine": "unity|unreal|godot|bevy", '
        '"engine_reason": "...", "alternatives": [{"engine": "...", "why": "..."}], '
        '"risks": ["..."], "assumptions": ["..."], "blocking_questions": ["..."]}\n'
        "Rules: prefer the current engine unless the intent/constraints justify a "
        "change; never invent assets; keep blocking_questions empty unless the plan "
        "cannot proceed without a user decision; no raw AI geometry or untextured "
        "final assets."
    )
    payload = {
        "project": {
            "name": summary["name"],
            "pitch": summary["pitch"],
            "engine": summary["engine"],
            "genres": summary["genres"],
            "perspective": summary["perspective"],
            "features": [item.get("name") for item in summary["features"][:20]],
            "milestones": [item.get("name") for item in summary["milestones"][:10]],
            "tests": [item.get("name") for item in summary["tests"][:20]],
            "selected_assets": summary["selected_asset_ids"][:40],
            "asset_gaps": summary["asset_gaps"],
        },
        "intent": intent,
        "constraints": constraints,
    }
    return system, json.dumps(payload, indent=2, ensure_ascii=False)


def _extract_json(text: str) -> dict | None:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _provider_plan(provider_store, document: dict, project_id: str,
                   intent: str, constraints: dict, *,
                   max_tokens: int, estimated_cost: float,
                   use_provider: bool) -> tuple[dict | None, dict]:
    status = _provider_status(provider_store, document)
    if not use_provider:
        status["reason"] = "provider disabled for this plan"
        return None, status
    if not status.get("configured"):
        return None, status
    provider_name = status.get("provider")
    if not provider_name:
        status["reason"] = "no planner provider is routed"
        return None, status
    mode = status.get("mode") or "paid"
    if mode == "paid" and estimated_cost <= 0:
        status["reason"] = "paid planner route requires estimated_cost > 0"
        return None, status
    status["attempted"] = True
    job_id = f"plan-{_slug(project_id)}-{uuid.uuid4().hex[:10]}"
    reservation = None
    try:
        reservation = provider_store.reserve(
            document, project_id=project_id, job_id=job_id, role=ROLE,
            category=CATEGORY, estimated_cost=max(0.0, float(estimated_cost or 0.0)),
            note=f"plan room: {intent[:120]}",
        )
        system, user = _prompt(_project_summary(document), intent, constraints)
        completion = provider_store.complete(
            ROLE,
            [{"role": "system", "content": system},
             {"role": "user", "content": user}],
            max_tokens=max(200, min(MAX_TOKENS_LIMIT, int(max_tokens))),
            temperature=0.2,
            provider=provider_name,
            model=status.get("model"),
        )
        parsed = _extract_json(completion.get("text") or "")
        if parsed is None:
            status["reason"] = "provider returned non-JSON; deterministic plan used"
            if reservation is not None:
                provider_store.settle(project_id, job_id, 0.0, status="completed",
                                      note="plan room: non-JSON fallback")
            return None, status
        usage = completion.get("usage") or {}
        actual_cost = 0.0
        if mode == "paid":
            actual_cost = completion.get("cost_usd")
            if actual_cost is None:
                tokens = providers.normalize_usage(usage)["total_tokens"]
                actual_cost = (providers.cost_usd(usage, mode)
                               if tokens and providers.price_per_1m_usd() > 0
                               else float(estimated_cost or 0.0))
        if reservation is not None:
            provider_store.settle(project_id, job_id, actual_cost, status="completed",
                                  note=f"plan room: {intent[:120]}")
        status.update({"used": True, "reason": "", "cost_usd": actual_cost,
                       "usage": usage, "job_id": job_id})
        return parsed, status
    except Exception as exc:  # noqa: BLE001
        status["reason"] = f"provider unavailable: {exc}"
        if reservation is not None:
            try:
                provider_store.settle(project_id, job_id, 0.0, status="failed",
                                      note="plan room provider failed")
            except Exception:  # noqa: BLE001
                pass
        return None, status


def _merge_provider(local: dict, suggestion: dict | None,
                    document: dict) -> dict:
    if not suggestion:
        return local
    engine = str(suggestion.get("engine") or "").lower()
    if engine in ENGINES and engine != local["engine_recommendation"]["engine"]:
        # Rebuild the structured template around the provider's engine choice.
        local = _local_plan(
            document, local["intent"], local["constraints"],
            engine_override=engine,
            capability_selection=local.get("capability_selection"))
    summary = str(suggestion.get("summary") or "").strip()
    if summary:
        local["summary"] = summary
    reason = str(suggestion.get("engine_reason") or "").strip()
    if reason:
        local["engine_recommendation"]["reasons"].insert(0, reason)
    for key in ("risks", "assumptions", "blocking_questions"):
        values = suggestion.get(key)
        if isinstance(values, list):
            existing = local.get(key) or []
            for value in values:
                text = str(value).strip()
                if text and text not in existing:
                    existing.append(text)
            local[key] = existing
    local["provider_suggestion"] = suggestion
    local["source"] = "provider"
    return local


def _engine_object(engine: str, version: str) -> dict:
    defaults = deepcopy(ENGINE_DEFAULTS[engine])
    defaults["name"] = engine
    defaults["version"] = version
    for key, value in list(defaults["toolchain"].items()):
        if value is None:
            defaults["toolchain"][key] = version
    return defaults


def _next_id(items: list[dict], prefix: str, digits: int = 3) -> str:
    highest = 0
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    for item in items:
        match = pattern.match(str(item.get("id") or ""))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}-{highest + 1:0{digits}d}"


def _new_test(item: dict, index: int) -> dict:
    test_type = str(item.get("type") or "").lower()
    if test_type not in ("unit", "integration", "play", "visual", "build",
                         "release_gate", "manual"):
        test_type = "manual"
    name = str(item.get("name") or f"Acceptance test {index}").strip() or f"Acceptance test {index}"
    expected = str(item.get("expected") or name).strip() or name
    return {
        "id": str(item["id"]),
        "name": name,
        "type": test_type,
        "expected": expected,
        "status": "planned",
    }


def _new_feature(item: dict, milestone_id: str, test_ids: list[str],
                 default_reference_ids: list[str] | None = None) -> dict:
    priority = str(item.get("priority") or "must").lower()
    if priority not in ("must", "should", "could"):
        priority = "must"
    name = str(item.get("name") or item.get("id") or "Planned feature").strip()
    description = str(item.get("description") or name).strip() or name
    note = str(item.get("design_note") or description).strip() or description
    feature = {
        "id": str(item["id"]),
        "name": name,
        "description": description,
        "design_note": note,
        "owner": str(item.get("owner") or "Gameplay").strip() or "Gameplay",
        "priority": priority,
        "status": "planned",
        "milestone_id": milestone_id,
        "acceptance_test_ids": test_ids,
    }
    for key, pattern in (("asset_ids", r"^AST-[A-Za-z0-9._-]+$"),
                         ("reference_ids", r"^REF-[0-9]{3}$"),
                         ("level_ids", r"^LVL-[A-Za-z0-9._-]+$")):
        values = [str(value) for value in _as_list(item.get(key))
                  if re.match(pattern, str(value))]
        if values:
            feature[key] = values
    if not feature.get("reference_ids") and default_reference_ids:
        feature["reference_ids"] = default_reference_ids[:1]
    return feature


def _new_milestone(item: dict, order: int, feature_ids: list[str],
                   test_ids: list[str]) -> dict:
    name = str(item.get("name") or item.get("id") or "Planned milestone").strip()
    objective = str(item.get("objective") or name).strip() or name
    return {
        "id": str(item["id"]),
        "name": name,
        "order": max(1, order),
        "objective": objective,
        "status": "planned",
        "target_render": str(item.get("target_render")
                              or "docs/concepts/ART-001-target.png"),
        "definition_of_done": [str(value) for value in _as_list(
            item.get("definition_of_done")) if str(value).strip()] or [objective],
        "feature_ids": feature_ids,
        "acceptance_test_ids": test_ids,
    }


def _apply_plan_to_document(document: dict, plan: dict, applied_by: str) -> dict:
    doc = deepcopy(document)
    recommendation = plan.get("engine_recommendation") or {}
    engine = str(recommendation.get("engine") or "").lower()
    if engine not in ENGINES:
        raise PlanRoomError("plan has no valid engine recommendation")
    version = str(recommendation.get("version") or ENGINE_VERSIONS[engine])
    current_engine = doc.get("engine") if isinstance(doc.get("engine"), dict) else {}
    if current_engine.get("name") == engine:
        next_engine = deepcopy(current_engine)
        next_engine["name"] = engine
        next_engine["version"] = version
    else:
        next_engine = _engine_object(engine, version)
    doc["engine"] = next_engine

    template = plan.get("template") or {}
    template_id = str(template.get("id") or f"{engine}-plan")
    if not template_id.startswith("TPL-"):
        template_id = "TPL-" + _slug(template_id)
    doc["template"] = {
        "template_id": template_id,
        "version": "0.1.0",
        "status": "candidate",
        "source_project_id": str(plan.get("project_id") or ""),
    }

    capability_plan = plan.get("capability_plan")
    if isinstance(capability_plan, dict):
        doc["assembly"] = {**deepcopy(capability_plan),
                           "plan_id": str(plan.get("id") or "") or None}

    production = doc.get("production") if isinstance(doc.get("production"), dict) else {}
    game = doc.get("game") if isinstance(doc.get("game"), dict) else {}
    tests = [deepcopy(item) for item in _as_list(production.get("tests"))
             if isinstance(item, dict) and item.get("id")]
    test_ids = {str(item.get("id")) for item in tests}
    for index, item in enumerate(_as_list(template.get("tests")), start=1):
        if not isinstance(item, dict):
            continue
        test_id = str(item.get("id") or "")
        if not re.match(r"^T-[0-9]{3}$", test_id) or test_id in test_ids:
            continue
        tests.append(_new_test(item, index))
        test_ids.add(test_id)
    if not tests:
        fallback = _default_tests(plan.get("scope", {}).get("scope", "vertical_slice"))
        tests = [_new_test(item, index) for index, item in enumerate(fallback, start=1)]
        test_ids = {str(item["id"]) for item in tests}
    first_test = str(tests[0]["id"])

    milestones = [deepcopy(item) for item in _as_list(production.get("milestones"))
                  if isinstance(item, dict) and item.get("id")]
    milestone_ids = {str(item.get("id")) for item in milestones}
    plan_milestones = _as_list(template.get("milestones"))
    for index, item in enumerate(plan_milestones, start=1):
        if not isinstance(item, dict):
            continue
        milestone_id = str(item.get("id") or "")
        if not re.match(r"^M-[0-9]{2,3}$", milestone_id) or milestone_id in milestone_ids:
            continue
        milestone_tests = [str(value) for value in _as_list(
            item.get("acceptance_test_ids")) if str(value) in test_ids]
        milestones.append(_new_milestone(
            item, len(milestones) + 1, [], milestone_tests or [first_test]))
        milestone_ids.add(milestone_id)
    if not milestones:
        fallback = _default_milestones(plan.get("scope", {}).get("scope", "vertical_slice"))
        milestones = [_new_milestone(item, index, [], [first_test])
                      for index, item in enumerate(fallback, start=1)]
        milestone_ids = {str(item["id"]) for item in milestones}
    first_milestone = str(milestones[0]["id"])

    features = [deepcopy(item) for item in _as_list(game.get("features"))
                if isinstance(item, dict) and item.get("id")]
    feature_ids = {str(item.get("id")) for item in features}
    approved_refs = [
        str(item.get("reference_id")) for item in _as_list(
            (doc.get("art") or {}).get("approved_concepts"))
        if isinstance(item, dict) and re.match(
            r"^REF-[0-9]{3}$", str(item.get("reference_id") or ""))
    ]
    if not approved_refs:
        approved_refs = [
            str(item.get("id")) for item in _as_list(
                (doc.get("art") or {}).get("references"))
            if isinstance(item, dict) and re.match(
                r"^REF-[0-9]{3}$", str(item.get("id") or ""))
        ]
    plan_milestone_for_feature = {}
    for milestone in plan_milestones:
        if not isinstance(milestone, dict):
            continue
        milestone_id = str(milestone.get("id") or "")
        for feature_id in _as_list(milestone.get("feature_ids")):
            plan_milestone_for_feature[str(feature_id)] = milestone_id
    plan_features = _as_list(template.get("features"))
    for item in plan_features:
        if not isinstance(item, dict):
            continue
        feature_id = str(item.get("id") or "")
        if not re.match(r"^F-[0-9]{3}$", feature_id) or feature_id in feature_ids:
            continue
        milestone_id = str(item.get("milestone_id")
                          or plan_milestone_for_feature.get(feature_id) or "")
        if milestone_id not in milestone_ids:
            milestone_id = first_milestone
        selected_tests = [str(value) for value in _as_list(item.get("acceptance_test_ids"))
                          if str(value) in test_ids] or [first_test]
        features.append(_new_feature(
            item, milestone_id, selected_tests, approved_refs))
        feature_ids.add(feature_id)
    if not features:
        fallback = _default_features(plan.get("scope", {}).get("scope", "vertical_slice"))
        features = [_new_feature(item, first_milestone, [first_test], approved_refs)
                    for item in fallback]
        feature_ids = {str(item["id"]) for item in features}
    first_feature = str(features[0]["id"])

    # Make new milestones point at real features/tests and keep every
    # milestone schema-valid even when the plan only carried a name.
    for milestone in milestones:
        valid_features = [str(value) for value in _as_list(milestone.get("feature_ids"))
                          if str(value) in feature_ids]
        if not valid_features:
            valid_features = [str(item.get("id")) for item in features
                              if item.get("milestone_id") == milestone.get("id")]
        if not valid_features:
            valid_features = [first_feature]
        milestone["feature_ids"] = valid_features
        valid_tests = [str(value) for value in _as_list(milestone.get("acceptance_test_ids"))
                       if str(value) in test_ids]
        if not valid_tests:
            valid_tests = [test for feature in features
                           if feature.get("id") in valid_features
                           for test in _as_list(feature.get("acceptance_test_ids"))
                           if str(test) in test_ids]
        milestone["acceptance_test_ids"] = valid_tests or [first_test]

    production["tests"] = tests
    production["milestones"] = milestones
    game["features"] = features
    decisions = [item for item in _as_list(production.get("decisions"))
                 if isinstance(item, dict)]
    decisions.append({
        "id": _next_id(decisions, "DEC"),
        "title": "Plan Room plan applied",
        "decision": f"{plan.get('id')} -> {engine} {version} / "
                    f"{(plan.get('scope') or {}).get('scope', 'vertical_slice')}",
        "rationale": str(plan.get("summary") or "Approved Plan Room plan."),
        "status": "decided",
        "date": datetime.now(timezone.utc).date().isoformat(),
        "owner": applied_by,
    })
    production["decisions"] = decisions
    production["completeness"] = {
        "audit_id": None,
        "status": "not_run",
        "accepted_gap_ids": [],
    }
    custom = doc.get("custom") if isinstance(doc.get("custom"), dict) else {}
    for key in ("tools", "user_requirements", "pipeline_notes"):
        if not isinstance(custom.get(key), list):
            custom[key] = []
    custom["pipeline_notes"].append(
        f"Plan Room {plan.get('id')}: engine {engine} {version}; "
        f"scope {(plan.get('scope') or {}).get('scope', 'vertical_slice')}; "
        f"template {template_id}; assembly {assembly.describe(capability_plan)}; "
        f"applied by {applied_by}.")
    doc["custom"] = custom
    doc["production"] = production
    doc["game"] = game
    return doc


def apply_plan(blueprint_store, project_id: str, plan_id: str, applied_by: str, *,
               plan_store: "PlanRoomStore | None" = None,
               run_audit: bool = True) -> dict:
    applied_by = (applied_by or "").strip()
    if not applied_by:
        raise PlanRoomError("applied_by is required")
    store = plan_store or PlanRoomStore()
    plan = store.get(project_id, plan_id)
    if plan.get("status") != "approved":
        raise PlanRoomError("only an approved plan can be applied")
    if plan.get("applied_revision") is not None:
        raise PlanRoomError(f"plan was already applied to revision {plan['applied_revision']}")
    project = blueprint_store.get_project(project_id)
    latest = blueprint_store.latest_revision_row(project_id)
    if latest is None:
        raise KeyError(project_id)
    document = blueprint_store.get_revision(project_id, int(latest["revision"]))
    new_document = _apply_plan_to_document(document, plan, applied_by)
    revision = blueprint_store.save_revision(project_id, new_document)
    audit = None
    audit_error = ""
    if run_audit:
        try:
            audit = blueprint_store.run_audit(project_id, revision["revision"])
        except Exception as exc:  # noqa: BLE001
            audit_error = str(exc)
    updated = store.mark_applied(project_id, plan_id, revision["revision"], applied_by)
    return {
        "plan": updated,
        "revision": revision,
        "audit": audit,
        "audit_error": audit_error,
        "applied_by": applied_by,
    }


def generate(blueprint_store, provider_store, project_id: str, intent: str, *,
             constraints: dict | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             estimated_cost: float = 0.0, use_provider: bool = True,
             capabilities: list[str] | None = None,
             capability_modules: dict[str, str] | None = None,
             auto_capabilities: bool = True,
             plan_store: "PlanRoomStore | None" = None) -> dict:
    intent = (intent or "").strip()
    if not intent:
        raise PlanRoomError("intent is required")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    revision = int(project.get("revision") or document.get("revision") or 0)
    normal = _normalise_constraints(constraints)
    selection = {
        "mode": "auto" if auto_capabilities else "manual",
        "selected": [str(item) for item in (capabilities or [])],
        "modules": {str(key): str(value)
                    for key, value in (capability_modules or {}).items()},
    }
    local = _local_plan(document, intent, normal,
                        capability_selection=selection)
    suggestion, provider_state = _provider_plan(
        provider_store, document, project_id, intent, normal,
        max_tokens=max_tokens, estimated_cost=estimated_cost,
        use_provider=use_provider)
    plan = _merge_provider(local, suggestion, document)
    plan["provider"] = provider_state
    store = plan_store or PlanRoomStore()
    return store.create(project_id=project_id, revision=revision,
                        intent=intent, plan=plan)


def update_assembly(blueprint_store, project_id: str, plan_id: str, *,
                    capabilities: list[str] | None = None,
                    modules: dict[str, str] | None = None,
                    plan_store: "PlanRoomStore | None" = None) -> dict:
    """Rebuild a draft plan's assembly from explicit capability choices."""
    store = plan_store or PlanRoomStore()
    plan = store.get(project_id, plan_id)
    if plan.get("status") != "draft":
        raise PlanRoomError("only a draft plan can change its assembly")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    summary = _project_summary(document)
    engine = str((plan.get("engine_recommendation") or {}).get("engine") or "")
    capability_plan = assembly.build_plan(
        engine, summary=summary, intent=plan.get("intent") or "",
        selected=[str(item) for item in (capabilities or [])],
        overrides={str(key): str(value)
                   for key, value in (modules or {}).items()},
        auto=False)
    capability_plan["plan_id"] = plan_id
    selection = {
        "mode": "manual",
        "selected": [str(item) for item in (capabilities or [])],
        "modules": {str(key): str(value)
                    for key, value in (modules or {}).items()},
    }
    payload = {**plan, "capability_selection": selection,
               "capability_plan": capability_plan}
    base_summary = str(plan.get("summary") or "").split("Assembly:", 1)[0].rstrip()
    payload["summary"] = (
        f"{base_summary} Assembly: {assembly.describe(capability_plan)}.").strip()
    risks = [item for item in (plan.get("risks") or [])
             if not str(item).startswith("Assembly blocker:")]
    for blocker in capability_plan.get("blockers") or []:
        risks.append(
            f"Assembly blocker: {blocker.get('capability_id')} - "
            f"{blocker.get('reason')}. {blocker.get('remediation')}")
    payload["risks"] = risks
    payload["build_plan"] = {
        **(plan.get("build_plan") or {}),
        "requires": [
            f"{engine} editor/toolchain for the pinned version",
            "approved DEX assets and licence records",
            *[f"module {module['id']} ({module['licence']}) for {module['capability']}"
              for module in capability_plan.get("selected_modules") or []],
            "optional provider key for AI-authored design briefs",
            "optional Jev key for AI playtests",
        ],
    }
    return store.update_plan(project_id, plan_id, payload)


def status(blueprint_store, provider_store, project_id: str,
           plan_store: "PlanRoomStore | None" = None) -> dict:
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    store = plan_store or PlanRoomStore()
    provider_state = _provider_status(provider_store, document)
    return {
        "project_id": project_id,
        "revision": int(project.get("revision") or document.get("revision") or 0),
        **provider_state,
        "plan_count": store.count(project_id),
        "latest": store.latest(project_id),
    }


class PlanRoomStore:
    def __init__(self, db_path: str | Path | None = None):
        self.db_path = db_path
        database.init_game_tables(db_path)

    def _conn(self):
        return database.get_conn(self.db_path)

    def create(self, *, project_id: str, revision: int, intent: str,
               plan: dict) -> dict:
        plan_id = f"PLAN-{_slug(project_id)}-{revision}-{uuid.uuid4().hex[:8]}"
        now = _utcnow()
        payload = {**plan, "id": plan_id, "project_id": project_id,
                   "revision": revision, "intent": intent, "status": "draft",
                   "created_at": now, "approved_at": None, "approved_by": None}
        provider = payload.get("provider") or {}
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO plan_room_plans
                   (id, project_id, revision, intent, engine, status, source,
                    provider, model, plan_json, cost_usd, created_at,
                    approved_at, approved_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (plan_id, project_id, revision, intent,
                 (payload.get("engine_recommendation") or {}).get("engine"),
                 "draft", payload.get("source") or "local",
                 provider.get("provider"), provider.get("model"),
                 json.dumps(payload, ensure_ascii=False),
                 float(provider.get("cost_usd") or 0.0), now, None, None),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get(project_id, plan_id)

    def _decode(self, row) -> dict:
        payload = json.loads(row["plan_json"])
        payload.update({
            "id": row["id"],
            "project_id": row["project_id"],
            "revision": row["revision"],
            "engine": row["engine"],
            "status": row["status"],
            "source": row["source"],
            "provider": payload.get("provider") or {},
            "cost_usd": row["cost_usd"],
            "created_at": row["created_at"],
            "approved_at": row["approved_at"],
            "approved_by": row["approved_by"],
            "applied_revision": row["applied_revision"],
            "applied_at": row["applied_at"],
            "applied_by": row["applied_by"],
        })
        return payload

    def get(self, project_id: str, plan_id: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM plan_room_plans WHERE project_id=? AND id=?",
                (project_id, plan_id)).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(plan_id)
        return self._decode(row)

    def list(self, project_id: str, limit: int = 20) -> list[dict]:
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM plan_room_plans WHERE project_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (project_id, max(1, min(100, int(limit))))).fetchall()
        finally:
            conn.close()
        return [self._decode(row) for row in rows]

    def latest(self, project_id: str) -> dict | None:
        rows = self.list(project_id, limit=1)
        return rows[0] if rows else None

    def count(self, project_id: str) -> int:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM plan_room_plans WHERE project_id=?",
                (project_id,)).fetchone()
        finally:
            conn.close()
        return int(row["n"] if row else 0)

    def update_plan(self, project_id: str, plan_id: str, plan: dict) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT status FROM plan_room_plans
                   WHERE project_id=? AND id=?""",
                (project_id, plan_id)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            if row["status"] != "draft":
                raise PlanRoomError("only a draft plan can be updated")
            payload = {k: v for k, v in plan.items()
                       if k not in ("approved_at", "approved_by",
                                    "applied_revision", "applied_at",
                                    "applied_by")}
            conn.execute(
                """UPDATE plan_room_plans
                   SET plan_json=?, engine=?
                   WHERE project_id=? AND id=? AND status='draft'""",
                (json.dumps(payload, ensure_ascii=False),
                 (payload.get("engine_recommendation") or {}).get("engine"),
                 project_id, plan_id))
            conn.commit()
        finally:
            conn.close()
        return self.get(project_id, plan_id)

    def mark_applied(self, project_id: str, plan_id: str,
                     revision: int, applied_by: str) -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT status, applied_revision FROM plan_room_plans
                   WHERE project_id=? AND id=?""",
                (project_id, plan_id)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            if row["status"] != "approved":
                raise PlanRoomError("only an approved plan can be applied")
            if row["applied_revision"] is not None:
                raise PlanRoomError(
                    f"plan was already applied to revision {row['applied_revision']}")
            conn.execute(
                """UPDATE plan_room_plans
                   SET applied_revision=?, applied_at=?, applied_by=?
                   WHERE project_id=? AND id=?""",
                (int(revision), now, applied_by, project_id, plan_id))
            conn.commit()
        finally:
            conn.close()
        return self.get(project_id, plan_id)

    def approve(self, project_id: str, plan_id: str, approved_by: str) -> dict:
        approved_by = (approved_by or "").strip()
        if not approved_by:
            raise PlanRoomError("approved_by is required")
        now = _utcnow()
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT status FROM plan_room_plans WHERE project_id=? AND id=?",
                (project_id, plan_id)).fetchone()
            if row is None:
                raise KeyError(plan_id)
            if row["status"] != "draft":
                raise PlanRoomError(f"plan is already {row['status']}")
            conn.execute(
                """UPDATE plan_room_plans
                   SET status='approved', approved_at=?, approved_by=?
                   WHERE project_id=? AND id=?""",
                (now, approved_by, project_id, plan_id))
            conn.commit()
        finally:
            conn.close()
        return self.get(project_id, plan_id)