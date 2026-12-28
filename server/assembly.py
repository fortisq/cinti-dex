"""Capability-aware gameplay assembly plans.

The catalogue in :mod:`capabilities` answers "which modules exist for a
capability?". This module answers the next question: "which modules will this
project actually assemble, and is that assembly buildable on its engine?".

A plan is resolved once by the Plan Room, stored on the plan, then copied onto
the blueprint revision when the plan is applied. Build adapters and the release
gate call :func:`assert_ready` so a required capability with no module for the
selected engine cannot quietly become a build.

Modules are registry-resolved, not integrated. The plan therefore records
``integration_status: registry_only`` and requires an adapter smoke test for
every selected capability before a release can claim it works.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import capabilities as capability_catalogue
import engine_catalog
import kits

SCHEMA = "cinti-dex.gameplay-assembly/1"
ENGINES = engine_catalog.ENGINES
STATUSES = ("ready", "blocked")
MODES = ("auto", "manual")

# Capabilities whose modules run outside the game client and can therefore be
# used by any engine.
SERVER_CAPABILITIES = {"game-server", "matchmaking"}

# Hard dependencies. A dependent capability is not buildable without its
# dependency; soft recommendations belong in docs, not here.
DEPENDENCIES = {
    "rts-core": ("rts-selection", "rts-camera"),
    "matchmaking": ("game-server",),
}

# Advisory conflicts: both can coexist, but they compete for the same design
# slot and should be confirmed by the planner.
CONFLICTS = (
    {
        "capabilities": ["rts-core", "tower-defense"],
        "severity": "warning",
        "reason": "Both define a primary match loop; confirm this is a hybrid.",
    },
)

# Genre and intent signals used only when the caller asks for auto-selection.
GENRE_SIGNALS = (
    (("rts", "real-time strategy", "real time strategy", "strategy"),
     ("rts-core", "rts-selection", "rts-camera", "fog-of-war", "pathfinding")),
    (("rpg", "role-playing", "role playing", "action rpg", "quest"),
     ("inventory", "crafting", "quests", "dialogue", "save-load")),
    (("tower defense", "tower defence", "tower-defense"),
     ("tower-defense", "pathfinding", "save-load")),
    (("survival", "crafting", "base building"),
     ("inventory", "crafting", "save-load")),
    (("shooter", "fps", "third-person shooter", "third person shooter"),
     ("inventory", "save-load")),
    (("multiplayer", "co-op", "coop", "pvp", "matchmaking", "online", "mmo"),
     ("game-server", "matchmaking", "save-load")),
)

FEATURE_SIGNALS = (
    ("inventory", "inventory"),
    ("craft", "crafting"),
    ("crafting", "crafting"),
    ("quest", "quests"),
    ("quests", "quests"),
    ("dialogue", "dialogue"),
    ("save", "save-load"),
    ("load", "save-load"),
    ("fog", "fog-of-war"),
    ("pathfind", "pathfinding"),
    ("pathfinding", "pathfinding"),
    ("path find", "pathfinding"),
    ("tower", "tower-defense"),
    ("matchmak", "matchmaking"),
    ("matchmaking", "matchmaking"),
    ("server", "game-server"),
    ("selection", "rts-selection"),
    ("camera", "rts-camera"),
    ("rts", "rts-core"),
)


def _contains_phrase(text: str, phrase: str) -> bool:
    """Match a whole word/phrase so 'reports' does not match 'rts'."""
    if not phrase:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"
    return re.search(pattern, text) is not None


class AssemblyBlocked(ValueError):
    """Raised when a required capability has no engine module."""

    def __init__(self, message: str, blockers: list[dict] | None = None):
        super().__init__(message)
        self.blockers = blockers or []


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 48) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "capability")[:limit]


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _normalise_engine(value: str) -> str:
    engine = (value or "").strip().lower()
    if engine not in ENGINES:
        raise ValueError(f"unsupported assembly engine: {value}")
    return engine


def _module_fits(module: dict, engine: str, capability_id: str) -> bool:
    if capability_id in SERVER_CAPABILITIES:
        return True
    raw = str(module.get("engine") or "").strip().lower()
    if not raw:
        return False
    if raw == engine or raw.startswith(engine + " ") or raw.startswith(engine + "-"):
        return True
    if engine == "unity" and raw in {"c#", "csharp", "c sharp", "c#/.net"}:
        return True
    return False


def _module_summary(module: dict, capability_id: str) -> dict:
    try:
        stars = int(module.get("stars") or 0)
    except (TypeError, ValueError):
        stars = 0
    return {
        "id": str(module.get("id") or ""),
        "name": str(module.get("name") or ""),
        "capability": capability_id,
        "engine": str(module.get("engine") or ""),
        "licence": str(module.get("licence") or ""),
        "stars": max(0, stars),
        "source_url": str(module.get("source_url") or ""),
        "root": str(module.get("root") or ""),
        "licence_path": str(module.get("licence_path") or ""),
        "integration_status": "registry_only",
    }


def _reason_text(summary: dict, intent: str) -> str:
    text = " ".join([
        str(intent or "").lower(),
        str(summary.get("pitch") or "").lower(),
        str(summary.get("logline") or "").lower(),
        " ".join(str(item).lower() for item in _as_list(summary.get("genres"))),
        " ".join(str(item.get("name") or "").lower()
                 for item in _as_list(summary.get("features"))
                 if isinstance(item, dict)),
    ])
    return text.replace("_", " ")


def _candidates(summary: dict, intent: str) -> list[tuple[str, str]]:
    """Return ``(capability_id, reason)`` in proposal order."""
    text = _reason_text(summary, intent)
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(capability_id: str, reason: str) -> None:
        capability_id = capability_catalogue.canonical(capability_id)
        if not capability_id or capability_id in seen:
            return
        seen.add(capability_id)
        ordered.append((capability_id, reason))

    for phrases, capability_ids in GENRE_SIGNALS:
        matched = next((phrase for phrase in phrases
                        if _contains_phrase(text, phrase)), "")
        if not matched:
            continue
        for capability_id in capability_ids:
            add(capability_id, f"genre/intent signal: {matched}")

    for phrase, capability_id in FEATURE_SIGNALS:
        if _contains_phrase(text, phrase):
            add(capability_id, f"feature/intent signal: {phrase}")

    return ordered


def _dependency_ids(capability_id: str) -> tuple[str, ...]:
    return tuple(DEPENDENCIES.get(capability_id, ()))


def _select_auto(groups: dict, summary: dict, intent: str) -> tuple[list[str], dict, list[dict]]:
    selected: list[str] = []
    reasons: dict[str, str] = {}
    skipped: list[dict] = []
    for capability_id, reason in _candidates(summary, intent):
        group = groups.get(capability_id)
        if group is None:
            continue
        available = [m for m in group["modules"] if _module_fits(m, summary["engine"], capability_id)]
        if not available:
            skipped.append({
                "capability_id": capability_id,
                "reason": f"no module for {summary['engine']}",
            })
            continue
        missing = [dep for dep in _dependency_ids(capability_id)
                   if dep not in groups or not any(
                       _module_fits(m, summary["engine"], dep)
                       for m in groups[dep]["modules"])]
        if missing:
            skipped.append({
                "capability_id": capability_id,
                "reason": "missing dependency module(s): " + ", ".join(missing),
            })
            continue
        if capability_id not in selected:
            selected.append(capability_id)
            reasons[capability_id] = reason
        for dep in _dependency_ids(capability_id):
            if dep not in selected:
                selected.append(dep)
                reasons[dep] = f"required by {capability_id}"
    return selected, reasons, skipped


def _select_manual(groups: dict, selected: list[str]) -> tuple[list[str], dict]:
    ordered: list[str] = []
    reasons: dict[str, str] = {}
    queue: list[tuple[str, str]] = []
    for value in selected or []:
        capability_id = capability_catalogue.canonical(str(value))
        if not capability_id or capability_id not in groups:
            raise ValueError(f"unknown capability: {value}")
        queue.append((capability_id, "selected by the planner"))
    while queue:
        capability_id, reason = queue.pop(0)
        if capability_id in reasons:
            continue
        reasons[capability_id] = reason
        ordered.append(capability_id)
        for dep in _dependency_ids(capability_id):
            if dep not in reasons:
                queue.append((dep, f"required by {capability_id}"))
    return ordered, reasons


def _pick_module(modules: list[dict], override: str | None) -> dict | None:
    if override:
        for module in modules:
            if str(module.get("id") or "") == str(override):
                return module
        raise ValueError(f"module override is not valid for this capability/engine: {override}")
    return modules[0] if modules else None


def build_plan(engine: str, *, summary: dict | None = None,
               intent: str = "", selected: list[str] | None = None,
               overrides: dict[str, str] | None = None,
               auto: bool = True, registry: kits.KitRegistry | None = None) -> dict:
    """Resolve a capability selection to one module per capability."""
    engine = _normalise_engine(engine)
    summary = {**({"engine": engine} if not summary else summary)}
    summary["engine"] = engine
    catalogue = capability_catalogue.build(registry)
    groups = {item["id"]: item for item in catalogue["capabilities"]}
    overrides = {str(key): str(value) for key, value in (overrides or {}).items()
                 if str(value or "").strip()}

    if auto:
        ordered, reasons, skipped = _select_auto(groups, summary, intent)
        mode = "auto"
    else:
        ordered, reasons = _select_manual(groups, selected or [])
        skipped = []
        mode = "manual"

    selected_modules: list[dict] = []
    capability_rows: list[dict] = []
    blockers: list[dict] = []
    warnings: list[str] = []
    selected_set = set(ordered)

    for capability_id in ordered:
        group = groups[capability_id]
        modules = [module for module in group["modules"]
                   if _module_fits(module, engine, capability_id)]
        module = _pick_module(modules, overrides.get(capability_id))
        alternatives = [_module_summary(item, capability_id) for item in modules]
        dependency_ids = list(_dependency_ids(capability_id))
        source = "selected"
        reason = reasons.get(capability_id, "selected")
        if reason.startswith("required by "):
            source = "dependency"
        elif mode == "auto":
            source = "auto"

        row = {
            "id": capability_id,
            "name": group.get("name") or capability_id,
            "required": True,
            "reason": reason,
            "source": source,
            "status": "ready" if module else "gap",
            "module_id": str(module.get("id")) if module else None,
            "module_name": str(module.get("name")) if module else None,
            "module_engine": str(module.get("engine")) if module else None,
            "licence": str(module.get("licence") or "") if module else None,
            "dependencies": dependency_ids,
            "alternatives": alternatives,
        }
        capability_rows.append(row)

        if module is None:
            blockers.append({
                "capability_id": capability_id,
                "reason": f"no {engine} module satisfies '{capability_id}'",
                "remediation": (
                    "Acquire or port a module for this engine, or deselect the "
                    "capability in the Plan Room before building."),
            })
            continue
        if not str(module.get("licence") or "").strip():
            blockers.append({
                "capability_id": capability_id,
                "reason": f"module {module.get('id')} has no recorded licence",
                "remediation": "Add the upstream licence file before building.",
            })
        selected_modules.append(_module_summary(module, capability_id))

    for dependency in DEPENDENCIES.items():
        if dependency[0] in selected_set:
            missing = [dep for dep in dependency[1] if dep not in selected_set]
            if missing:
                warnings.append(
                    f"{dependency[0]} depends on unselected capability: "
                    + ", ".join(missing))
    for conflict in CONFLICTS:
        pair = conflict["capabilities"]
        if all(item in selected_set for item in pair):
            warnings.append(conflict["reason"])

    seen_modules: set[str] = set()
    licences: list[dict] = []
    for module in selected_modules:
        if module["id"] in seen_modules:
            continue
        seen_modules.add(module["id"])
        licences.append({
            "module_id": module["id"],
            "capability": module["capability"],
            "licence": module["licence"],
            "source_url": module["source_url"],
            "licence_path": module["licence_path"],
        })

    dependencies = []
    for capability_id in ordered:
        for dep in _dependency_ids(capability_id):
            dependencies.append({
                "from": capability_id,
                "to": dep,
                "type": "requires",
                "reason": f"{capability_id} needs {dep} for a complete loop.",
            })

    conflicts = []
    for conflict in CONFLICTS:
        pair = conflict["capabilities"]
        if all(item in selected_set for item in pair):
            conflicts.append({
                "capabilities": pair,
                "severity": conflict["severity"],
                "reason": conflict["reason"],
            })

    required_tests = []
    for row in capability_rows:
        module_name = row["module_name"] or "a module for this engine"
        required_tests.append({
            "id": f"T-CAP-{_slug(row['id'])}",
            "name": f"{row['name']} capability smoke",
            "type": "integration",
            "expected": (
                f"{row['name']} resolves to {module_name} and passes an adapter "
                "smoke test in the built project."),
            "capability_ids": [row["id"]],
        })

    if selected_modules:
        warnings.append(
            "Selected modules are registry-resolved only; run the capability "
            "smoke test before release.")

    status = "blocked" if blockers else "ready"
    return {
        "schema": SCHEMA,
        "plan_id": None,
        "engine": engine,
        "status": status,
        "selection_mode": mode,
        "capabilities": capability_rows,
        "selected_modules": selected_modules,
        "licences": licences,
        "dependencies": dependencies,
        "conflicts": conflicts,
        "required_tests": required_tests,
        "blockers": blockers,
        "warnings": warnings,
        "skipped": skipped,
        "generated_at": _utcnow(),
    }


def describe(plan: dict | None) -> str:
    plan = plan or {}
    capabilities = len(_as_list(plan.get("capabilities")))
    modules = len(_as_list(plan.get("selected_modules")))
    blockers = len(_as_list(plan.get("blockers")))
    return (f"{capabilities} capabilities, {modules} module(s), "
            f"{blockers} blocker(s)")


def assert_ready(document: dict | None) -> None:
    """Raise when a blueprint's assembly plan has blocking gaps."""
    if not isinstance(document, dict):
        return
    plan = document.get("assembly")
    if not isinstance(plan, dict):
        return
    blockers = [item for item in _as_list(plan.get("blockers"))
                if isinstance(item, dict)]
    if plan.get("status") != "blocked" and not blockers:
        return
    parts = []
    for blocker in blockers:
        capability = blocker.get("capability_id") or "assembly"
        reason = blocker.get("reason") or "unresolved capability"
        parts.append(f"{capability}: {reason}")
    message = "gameplay assembly is blocked"
    if parts:
        message += " - " + "; ".join(parts)
    raise AssemblyBlocked(message, blockers)