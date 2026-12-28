"""
Cinti DEX - Game Blueprint validation, completeness audit, and revision storage.

Layer 1 (structural) uses the JSON Schemas in docs/schemas. Layers 2 and 3
(referential and semantic/policy) are implemented here. See
docs/schemas/README.md for the rule register.

Blueprints are immutable revisions on disk:

    <projects_root>/<project-id>/
        blueprint.json                  # current revision (latest state)
        revisions/rev-0001.json         # immutable content (never rewritten)
        audits/<audit-id>.json          # immutable audit reports
        generated/                      # generated asset staging (later phases)

Approval is metadata: the revision file keeps the content that was submitted,
while the database and API overlay the approved status. That keeps revisions
immutable and auditable.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from typing import Any, Iterable

import jsonschema
from jsonschema import Draft202012Validator, FormatChecker

from config import PROJECTS_ROOT, SCHEMAS_DIR
import database
import studio_remove

BLUEPRINT_SCHEMA = "game-blueprint.schema.json"
AUDIT_SCHEMA = "completeness-audit.schema.json"
TEMPLATE_SCHEMA = "template-manifest.schema.json"

BLUEPRINT_SCHEMA_ID = "cinti-dex.game-blueprint/1"
AUDIT_SCHEMA_ID = "cinti-dex.completeness-audit/1"
TEMPLATE_SCHEMA_ID = "cinti-dex.template-manifest/1"

TBD_TOKENS = ("TBD", "TODO", "FIXME", "???")
CANONICAL_CHECKS = [
    ("AUD-001", "features", "Every feature has a design note, owner, milestone, and acceptance test"),
    ("AUD-002", "assets", "Every feature has cast assets or a generate/model/defer plan"),
    ("AUD-003", "licences", "Every asset has a licence and engine import plan"),
    ("AUD-004", "references", "Every visual pillar has approved references"),
    ("AUD-005", "levels", "Every level has a scene brief and asset list"),
    ("AUD-006", "server", "Every server feature has a schema, reducer, client, and security plan"),
    ("AUD-007", "milestones", "Every milestone has a target render and definition of done"),
    ("AUD-008", "providers", "Every required provider and model role is configured and approved"),
    ("AUD-009", "budgets", "Project and category caps are set; paid jobs cannot run uncapped"),
    ("AUD-010", "toolchain", "Engine, adapter, server, and toolchain versions are pinned"),
    ("AUD-011", "custom_tools", "Every user tool request is captured with an availability and licence answer"),
    ("AUD-012", "tbd", "No unowned TBD remains in the blueprint"),
    ("AUD-013", "release_gate", "Release-gate rules are configured for the project"),
    ("AUD-014", "reports", "Project HQ, milestone, and final report outputs are configured"),
    ("AUD-015", "design", "Every approved feature has a saved design brief"),
    ("AUD-016", "assembly", "Every required gameplay capability has an engine module"),
]
CANONICAL_CHECK_IDS = [c[0] for c in CANONICAL_CHECKS]
APPROVED_FEATURE_STATUSES = ("implemented", "verified")
CORE_ROLES = ("planner", "designer", "coder")

PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


# ---------------------------------------------------------------------------
# Validation primitives
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    layer: str
    rule: str
    path: str
    message: str
    severity: str = "error"

    def as_dict(self) -> dict:
        return {
            "layer": self.layer,
            "rule": self.rule,
            "path": self.path,
            "message": self.message,
            "severity": self.severity,
        }


@dataclass
class ValidationReport:
    kind: str
    issues: list[Issue] = field(default_factory=list)

    def add(self, layer: str, rule: str, path: str, message: str,
            severity: str = "error") -> None:
        self.issues.append(Issue(layer, rule, path, message, severity))

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "ok": self.ok,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "issues": [i.as_dict() for i in self.issues],
        }


class BlueprintValidationError(ValueError):
    """Raised when a blueprint or audit fails validation."""

    def __init__(self, message: str, report: ValidationReport):
        super().__init__(message)
        self.report = report

    def as_dict(self) -> dict:
        return {"error": str(self), "report": self.report.as_dict()}


@lru_cache(maxsize=8)
def _load_schema(filename: str) -> dict:
    path = Path(SCHEMAS_DIR) / filename
    if not path.exists():
        # Fallback for unusual installs: resolve relative to this file.
        path = Path(__file__).resolve().parent.parent / "docs" / "schemas" / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _json_pointer(parts: Iterable[Any]) -> str:
    out = []
    for part in parts:
        text = str(part).replace("~", "~0").replace("/", "~1")
        out.append(text)
    return "/" + "/".join(out) if out else ""


def structural_validation(document: Any, schema_filename: str,
                          kind: str) -> ValidationReport:
    report = ValidationReport(kind)
    schema = _load_schema(schema_filename)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(document), key=lambda e: list(e.absolute_path))
    for err in errors:
        report.add(
            "structural",
            "SCHEMA",
            _json_pointer(err.absolute_path),
            err.message,
        )
    return report


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _index_by_id(items: Any, path: str, report: ValidationReport,
                 rule: str = "BP-003") -> dict:
    """Index records by id and report duplicates or missing ids."""
    index: dict[str, dict] = {}
    for i, item in enumerate(_as_list(items)):
        if not isinstance(item, dict):
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id:
            report.add("referential", rule, f"{path}/{i}/id",
                       "record has no usable id")
            continue
        if item_id in index:
            report.add("referential", rule, f"{path}/{i}/id",
                       f"duplicate id '{item_id}'")
            continue
        index[item_id] = item
    return index


def _check_ref(report: ValidationReport, value: Any, valid: dict | set,
               path: str, rule: str, what: str) -> None:
    if value is None:
        return
    if value not in valid:
        report.add("referential", rule, path,
                   f"{what} '{value}' does not exist")


def _check_ref_list(report: ValidationReport, values: Any, valid: dict | set,
                    path: str, rule: str, what: str) -> None:
    for i, value in enumerate(_as_list(values)):
        _check_ref(report, value, valid, f"{path}/{i}", rule, what)


def _walk_strings(value: Any, path: str = "", skip_keys: bool = True):
    if isinstance(value, dict):
        for key, child in value.items():
            if skip_keys and str(key).startswith("x-"):
                continue
            yield from _walk_strings(child, f"{path}/{key}", skip_keys)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _walk_strings(child, f"{path}/{i}", skip_keys)
    elif isinstance(value, str):
        yield path, value


# ---------------------------------------------------------------------------
# Layer 2 - referential integrity
# ---------------------------------------------------------------------------

def _validate_references(doc: dict, report: ValidationReport) -> None:
    game = _as_dict(doc.get("game"))
    production = _as_dict(doc.get("production"))
    art = _as_dict(doc.get("art"))
    assets = _as_dict(doc.get("assets"))
    custom = _as_dict(doc.get("custom"))

    features = _index_by_id(game.get("features"), "/game/features", report)
    levels = _index_by_id(_as_dict(game.get("world")).get("levels"),
                          "/game/world/levels", report)
    screens = _index_by_id(game.get("ui", {}).get("screens") if isinstance(game.get("ui"), dict) else [],
                           "/game/ui/screens", report)
    hud = _index_by_id(game.get("ui", {}).get("hud") if isinstance(game.get("ui"), dict) else [],
                       "/game/ui/hud", report)
    targets = _index_by_id(art.get("targets"), "/art/targets", report)
    references = _index_by_id(art.get("references"), "/art/references", report)
    selected = _index_by_id(assets.get("selected"), "/assets/selected", report)
    gaps = _index_by_id(assets.get("gaps"), "/assets/gaps", report)
    licences = _index_by_id(assets.get("licences"), "/assets/licences", report)
    milestones = _index_by_id(production.get("milestones"),
                              "/production/milestones", report)
    tests = _index_by_id(production.get("tests"), "/production/tests", report)
    risks = _index_by_id(production.get("risks"), "/production/risks", report)
    decisions = _index_by_id(production.get("decisions"),
                             "/production/decisions", report)
    generated = _index_by_id(doc.get("generated_assets"),
                             "/generated_assets", report)
    releases = _index_by_id(doc.get("releases"), "/releases", report)
    reports = _index_by_id(doc.get("reports"), "/reports", report)

    # Assets can be selected or generated; one id namespace.
    all_assets: dict[str, dict] = {}
    for asset_id, record in selected.items():
        all_assets[asset_id] = record
    for asset_id, record in generated.items():
        if asset_id in all_assets:
            report.add("referential", "BP-003", f"/generated_assets/{asset_id}",
                       f"duplicate asset id '{asset_id}' across selected and generated assets")
        else:
            all_assets[asset_id] = record

    # Features
    for feature_id, feature in features.items():
        base = f"/game/features/{feature_id}"
        _check_ref(report, feature.get("milestone_id"), milestones,
                   f"{base}/milestone_id", "REF-FEATURE-MILESTONE", "milestone")
        _check_ref_list(report, feature.get("acceptance_test_ids"), tests,
                        f"{base}/acceptance_test_ids", "REF-FEATURE-TEST", "test")
        _check_ref_list(report, feature.get("asset_ids"), all_assets,
                        f"{base}/asset_ids", "REF-FEATURE-ASSET", "asset")
        _check_ref_list(report, feature.get("reference_ids"), references,
                        f"{base}/reference_ids", "REF-FEATURE-REFERENCE", "reference")
        _check_ref_list(report, feature.get("level_ids"), levels,
                        f"{base}/level_ids", "REF-FEATURE-LEVEL", "level")

    # Levels
    for level_id, level in levels.items():
        base = f"/game/world/levels/{level_id}"
        _check_ref_list(report, level.get("feature_ids"), features,
                        f"{base}/feature_ids", "REF-LEVEL-FEATURE", "feature")
        _check_ref_list(report, level.get("asset_ids"), all_assets,
                        f"{base}/asset_ids", "REF-LEVEL-ASSET", "asset")
        _check_ref(report, level.get("milestone_id"), milestones,
                   f"{base}/milestone_id", "REF-LEVEL-MILESTONE", "milestone")

    # UI screens
    for collection, items in (("screens", screens), ("hud", hud)):
        for screen_id, screen in items.items():
            _check_ref(report, screen.get("milestone_id"), milestones,
                       f"/game/ui/{collection}/{screen_id}/milestone_id",
                       "REF-UI-MILESTONE", "milestone")

    # Art
    for target_id, target in targets.items():
        base = f"/art/targets/{target_id}"
        _check_ref(report, target.get("milestone_id"), milestones,
                   f"{base}/milestone_id", "REF-ART-MILESTONE", "milestone")
        _check_ref_list(report, target.get("feature_ids"), features,
                        f"{base}/feature_ids", "REF-ART-FEATURE", "feature")
        _check_ref_list(report, target.get("level_ids"), levels,
                        f"{base}/level_ids", "REF-ART-LEVEL", "level")
    for approval in _as_list(art.get("approved_concepts")):
        if not isinstance(approval, dict):
            continue
        _check_ref(report, approval.get("reference_id"), references,
                   "/art/approved_concepts", "REF-CONCEPT-REFERENCE", "reference")

    # Assets
    for asset_id, asset in selected.items():
        base = f"/assets/selected/{asset_id}"
        _check_ref(report, asset.get("licence_id"), licences,
                   f"{base}/licence_id", "REF-ASSET-LICENCE", "licence")
        _check_ref(report, asset.get("milestone_id"), milestones,
                   f"{base}/milestone_id", "REF-ASSET-MILESTONE", "milestone")
        _check_ref_list(report, asset.get("feature_ids"), features,
                        f"{base}/feature_ids", "REF-ASSET-FEATURE", "feature")
        provenance = _as_dict(asset.get("provenance"))
        if provenance.get("generated_asset_id") is not None:
            _check_ref(report, provenance.get("generated_asset_id"), generated,
                       f"{base}/provenance/generated_asset_id",
                       "REF-ASSET-GENERATED", "generated asset")

    for gap_id, gap in gaps.items():
        base = f"/assets/gaps/{gap_id}"
        _check_ref(report, gap.get("feature_id"), features,
                   f"{base}/feature_id", "REF-GAP-FEATURE", "feature")
        _check_ref(report, gap.get("level_id"), levels,
                   f"{base}/level_id", "REF-GAP-LEVEL", "level")

    # Production
    for milestone_id, milestone in milestones.items():
        base = f"/production/milestones/{milestone_id}"
        _check_ref_list(report, milestone.get("feature_ids"), features,
                        f"{base}/feature_ids", "REF-MILESTONE-FEATURE", "feature")
        _check_ref_list(report, milestone.get("acceptance_test_ids"), tests,
                        f"{base}/acceptance_test_ids", "REF-MILESTONE-TEST", "test")

    # Custom requirements
    for i, requirement in enumerate(_as_list(custom.get("user_requirements"))):
        if isinstance(requirement, dict) and requirement.get("decision_id") is not None:
            _check_ref(report, requirement.get("decision_id"), decisions,
                       f"/custom/user_requirements/{i}/decision_id",
                       "REF-REQUIREMENT-DECISION", "decision")

    # Generated assets
    for asset_id, asset in generated.items():
        base = f"/generated_assets/{asset_id}"
        _check_ref(report, asset.get("licence_id"), licences,
                   f"{base}/licence_id", "REF-GENERATED-LICENCE", "licence")
        _check_ref(report, asset.get("milestone_id"), milestones,
                   f"{base}/milestone_id", "REF-GENERATED-MILESTONE", "milestone")
        _check_ref(report, asset.get("feature_id"), features,
                   f"{base}/feature_id", "REF-GENERATED-FEATURE", "feature")

    # Generated list in assets must point at real records.
    for i, gen_id in enumerate(_as_list(assets.get("generated"))):
        _check_ref(report, gen_id, generated,
                   f"/assets/generated/{i}", "REF-ASSET-GENERATED", "generated asset")

    # Releases and reports
    for release_id, release in releases.items():
        _check_ref(report, release.get("report_id"), reports,
                   f"/releases/{release_id}/report_id", "REF-RELEASE-REPORT", "report")
    for report_id, rep in reports.items():
        _check_ref(report, rep.get("release_id"), releases,
                   f"/reports/{report_id}/release_id", "REF-REPORT-RELEASE", "release")

    # Keep these indexes alive for semantic checks through one re-index.
    _ = (screens, hud, targets, references, risks)


# ---------------------------------------------------------------------------
# Layer 3 - semantic and policy rules (BP-001..BP-016)
# ---------------------------------------------------------------------------

def _validate_semantics(doc: dict, report: ValidationReport,
                        history: dict[int, dict] | None = None) -> None:
    game = _as_dict(doc.get("game"))
    production = _as_dict(doc.get("production"))
    art = _as_dict(doc.get("art"))
    assets = _as_dict(doc.get("assets"))
    custom = _as_dict(doc.get("custom"))
    engine = _as_dict(doc.get("engine"))

    features = _as_list(game.get("features"))
    levels = _as_list(_as_dict(game.get("world")).get("levels"))
    targets = _as_list(art.get("targets"))
    references = _as_list(art.get("references"))
    approvals = _as_list(art.get("approved_concepts"))
    selected = _as_list(assets.get("selected"))
    gaps = _as_list(assets.get("gaps"))
    licences = {a.get("id") for a in _as_list(assets.get("licences")) if isinstance(a, dict)}
    milestones = _as_list(production.get("milestones"))
    tests = _as_list(production.get("tests"))
    providers = _as_dict(_as_dict(production.get("providers")).get("roles"))
    budget = _as_dict(production.get("budget"))
    generated = _as_list(doc.get("generated_assets"))
    releases = _as_list(doc.get("releases"))
    reports = _as_list(doc.get("reports"))
    template = doc.get("template")

    feature_by_id = {f.get("id"): f for f in features if isinstance(f, dict)}
    milestone_by_id = {m.get("id"): m for m in milestones if isinstance(m, dict)}
    generated_by_id = {g.get("id"): g for g in generated if isinstance(g, dict)}
    test_by_id = {t.get("id"): t for t in tests if isinstance(t, dict)}

    # BP-001 revision and approval integrity
    revision = doc.get("revision")
    parent = doc.get("parent_revision")
    if isinstance(parent, int) and isinstance(revision, int) and parent >= revision:
        report.add("semantic", "BP-001", "/parent_revision",
                   "parent_revision must be lower than revision")
    if parent is None and revision not in (None, 1):
        report.add("semantic", "BP-001", "/parent_revision",
                   "revisions after the first must name a parent_revision")
    if history is not None and isinstance(parent, int) and parent not in history:
        report.add("semantic", "BP-001", "/parent_revision",
                   f"parent revision {parent} does not exist")
    if doc.get("status") == "approved":
        if not doc.get("approved_by") or not doc.get("approved_at"):
            report.add("semantic", "BP-001", "/status",
                       "approved blueprint must record approved_by and approved_at")
        completeness = _as_dict(production.get("completeness"))
        if completeness.get("status") not in ("green", "amber"):
            report.add("semantic", "BP-001", "/production/completeness/status",
                       "a blueprint cannot be approved without a green or amber audit")

    # BP-004 feature primary milestone
    for i, feature in enumerate(features):
        if not isinstance(feature, dict):
            continue
        milestone = milestone_by_id.get(feature.get("milestone_id"))
        if milestone is None:
            continue
        if feature.get("id") not in _as_list(milestone.get("feature_ids")):
            report.add("semantic", "BP-004", f"/game/features/{i}/milestone_id",
                       f"primary milestone {feature.get('milestone_id')} does not list feature {feature.get('id')}")

    # BP-005 milestone order
    orders = [m.get("order") for m in milestones if isinstance(m, dict)]
    if all(isinstance(o, int) for o in orders):
        if sorted(orders) != list(range(1, len(orders) + 1)):
            report.add("semantic", "BP-005", "/production/milestones",
                       "milestone order values must be unique and contiguous from 1")

    # BP-006 approved assets and placeholders
    for i, asset in enumerate(selected):
        if not isinstance(asset, dict):
            continue
        if asset.get("status") == "approved":
            if asset.get("placeholder") is not False:
                report.add("semantic", "BP-006", f"/assets/selected/{i}/placeholder",
                           "an approved asset cannot be a placeholder")
            if not isinstance(asset.get("engine_import"), dict):
                report.add("semantic", "BP-006", f"/assets/selected/{i}/engine_import",
                           "an approved asset needs engine import settings")
            if asset.get("licence_id") not in licences:
                report.add("semantic", "BP-006", f"/assets/selected/{i}/licence_id",
                           "an approved asset needs a known licence")

    for m in milestones:
        if not isinstance(m, dict) or m.get("status") not in ("verified", "complete"):
            continue
        for fid in _as_list(m.get("feature_ids")):
            feature = feature_by_id.get(fid)
            if not feature:
                continue
            for aid in _as_list(feature.get("asset_ids")):
                if aid in generated_by_id:
                    asset = generated_by_id[aid]
                else:
                    asset = next((a for a in selected
                                  if isinstance(a, dict) and a.get("id") == aid), None)
                if asset is None:
                    continue
                if asset.get("status") != "approved":
                    report.add("semantic", "BP-006", f"/game/features/{fid}/asset_ids",
                               f"verified milestone {m.get('id')} uses unapproved asset {aid}")
                if asset.get("placeholder") is not False:
                    report.add("semantic", "BP-006", f"/game/features/{fid}/asset_ids",
                               f"verified milestone {m.get('id')} uses placeholder asset {aid}")

    # BP-007 no unowned TBD
    for path, text in _walk_strings(doc):
        if any(token in text for token in TBD_TOKENS):
            report.add("semantic", "BP-007", path,
                       "remove TBD/TODO/FIXME/???; use a real value, gap, or decision")

    # BP-008 budgets
    def check_caps(caps: dict, path: str) -> None:
        soft = caps.get("soft_cap")
        hard = caps.get("hard_cap")
        if isinstance(soft, (int, float)) and isinstance(hard, (int, float)) and hard < soft:
            report.add("semantic", "BP-008", path,
                       "hard cap must be greater than or equal to soft cap")

    check_caps(_as_dict(budget.get("project")), "/production/budget/project")
    categories = _as_dict(budget.get("categories"))
    for name, caps in categories.items():
        if isinstance(caps, dict):
            check_caps(caps, f"/production/budget/categories/{name}")
    for name, caps in _as_dict(budget.get("providers")).items():
        if isinstance(caps, dict):
            check_caps(caps, f"/production/budget/providers/{name}")

    paid_enabled = budget.get("paid_jobs_enabled") is True
    if paid_enabled:
        project_caps = _as_dict(budget.get("project"))
        if not isinstance(project_caps.get("hard_cap"), (int, float)) or project_caps.get("hard_cap", 0) <= 0:
            report.add("semantic", "BP-008", "/production/budget/project/hard_cap",
                       "paid jobs require a project hard cap greater than zero")
        for name, caps in categories.items():
            if not isinstance(caps, dict) or caps.get("hard_cap", 0) <= 0:
                report.add("semantic", "BP-008", f"/production/budget/categories/{name}/hard_cap",
                           "paid jobs require a hard cap greater than zero for every category")
    for role, route in providers.items():
        if not isinstance(route, dict):
            continue
        if route.get("mode") == "paid":
            if not paid_enabled:
                report.add("semantic", "BP-008", f"/production/providers/roles/{role}/mode",
                           "paid provider route is configured while paid jobs are disabled")
            caps = _as_dict(_as_dict(budget.get("providers")).get(route.get("provider")))
            fallback_caps = _as_dict(budget.get("project"))
            hard = caps.get("hard_cap", fallback_caps.get("hard_cap", 0))
            if not isinstance(hard, (int, float)) or hard <= 0:
                report.add("semantic", "BP-008", f"/production/budget/providers/{route.get('provider')}",
                           "paid provider route has no positive hard cap")

    # BP-009 required provider roles
    required_roles = set(CORE_ROLES)
    if targets or references:
        required_roles.add("image_generator")
    if any(isinstance(g, dict) and g.get("category") == "model" for g in generated) or \
       any(isinstance(g, dict) and g.get("resolution") in ("generate", "model") for g in gaps):
        required_roles.add("model_3d")
    audio = _as_dict(game.get("audio"))
    if _as_list(audio.get("music")) or _as_list(audio.get("sfx")) or _as_list(audio.get("vo")):
        required_roles.add("audio")
    for role in sorted(required_roles):
        route = providers.get(role)
        if not isinstance(route, dict):
            report.add("semantic", "BP-009", f"/production/providers/roles/{role}",
                       f"required provider role '{role}' is not configured")
        elif route.get("approved") is not True:
            report.add("semantic", "BP-009", f"/production/providers/roles/{role}/approved",
                       f"provider role '{role}' is not approved")

    # BP-010 must-have features have approved visual anchors
    approved_ref_ids = {
        a.get("reference_id") for a in approvals if isinstance(a, dict)
    }
    target_feature_ids = set()
    for target in targets:
        if isinstance(target, dict) and target.get("approved") is True:
            target_feature_ids.update(_as_list(target.get("feature_ids")))
    for i, feature in enumerate(features):
        if not isinstance(feature, dict) or feature.get("priority") != "must":
            continue
        has_target = feature.get("id") in target_feature_ids
        has_ref = any(ref in approved_ref_ids for ref in _as_list(feature.get("reference_ids")))
        if not (has_target or has_ref):
            report.add("semantic", "BP-010", f"/game/features/{i}",
                       f"must-have feature {feature.get('id')} has no approved art target or reference")

    # BP-011 level completeness
    for i, level in enumerate(levels):
        if not isinstance(level, dict):
            continue
        if not _as_list(level.get("feature_ids")):
            report.add("semantic", "BP-011", f"/game/world/levels/{i}/feature_ids",
                       "level needs at least one feature")
        if not _as_list(level.get("asset_ids")):
            report.add("semantic", "BP-011", f"/game/world/levels/{i}/asset_ids",
                       "level needs an asset list")
        if not isinstance(level.get("target_render"), str) or not level.get("target_render"):
            report.add("semantic", "BP-011", f"/game/world/levels/{i}/target_render",
                       "level needs a target render path")

    # BP-012 published releases
    report_ids = {r.get("id") for r in reports if isinstance(r, dict)}
    release_gate_tests = [t for t in tests if isinstance(t, dict) and t.get("type") == "release_gate"]
    for i, release in enumerate(releases):
        if not isinstance(release, dict) or release.get("status") != "published":
            continue
        base = f"/releases/{i}"
        if release.get("report_id") not in report_ids:
            report.add("semantic", "BP-012", f"{base}/report_id",
                       "published release needs a report")
        if not release.get("checksums_path"):
            report.add("semantic", "BP-012", f"{base}/checksums_path",
                       "published release needs a checksums file")
        platforms = set(_as_list(release.get("platforms")))
        for j, artifact in enumerate(_as_list(release.get("artifacts"))):
            if isinstance(artifact, dict) and artifact.get("platform") not in platforms:
                report.add("semantic", "BP-012", f"{base}/artifacts/{j}/platform",
                           "artifact platform is not listed in release platforms")
        if not release_gate_tests:
            report.add("semantic", "BP-012", base,
                       "published release needs a release_gate test")
        elif not any(t.get("status") == "passing" for t in release_gate_tests):
            report.add("semantic", "BP-012", base,
                       "release_gate test must be passing")
        if any(isinstance(a, dict) and a.get("placeholder") is True for a in selected):
            report.add("semantic", "BP-012", "/assets/selected",
                       "published release cannot include placeholder assets")

    # BP-013 generated asset policy
    listed_generated = {gid for gid in _as_list(assets.get("generated"))}
    for gid in listed_generated:
        record = generated_by_id.get(gid)
        if record is None:
            continue
        if record.get("status") != "approved":
            report.add("semantic", "BP-013", "/assets/generated",
                       f"generated asset {gid} must be approved before use; it is {record.get('status')}")
    for g in generated:
        if not isinstance(g, dict):
            continue
        gid = g.get("id")
        if g.get("status") == "approved":
            if not g.get("final_path"):
                report.add("semantic", "BP-013", f"/generated_assets/{gid}/final_path",
                           "approved generated asset needs a final_path")
            if not g.get("approved_by") or not g.get("approved_at"):
                report.add("semantic", "BP-013", f"/generated_assets/{gid}",
                           "approved generated asset needs approver and timestamp")
        if g.get("status") in ("source_only", "rejected") and g.get("placeholder") is not True:
            report.add("semantic", "BP-013", f"/generated_assets/{gid}/placeholder",
                       "source-only or rejected generated assets must be tagged placeholder")

    # BP-014 template promotion
    if isinstance(template, dict) and template.get("status") in ("approved", "published"):
        completeness = _as_dict(production.get("completeness"))
        if completeness.get("status") not in ("green", "amber"):
            report.add("semantic", "BP-014", "/template/status",
                       "template promotion needs a green or amber completeness audit")
        elif completeness.get("status") == "amber" and not _as_list(completeness.get("accepted_gap_ids")):
            report.add("semantic", "BP-014", "/production/completeness/accepted_gap_ids",
                       "amber template promotion must name its accepted gaps")
        if not any(isinstance(m, dict) and m.get("status") == "verified" for m in milestones):
            report.add("semantic", "BP-014", "/template/status",
                       "template promotion needs at least one verified milestone")

    # BP-017 gameplay assembly consistency
    assembly_plan = _as_dict(doc.get("assembly"))
    if assembly_plan:
        engine_name = str(engine.get("name") or "").lower()
        if assembly_plan.get("engine") != engine_name:
            report.add("semantic", "BP-017", "/assembly/engine",
                       f"assembly engine {assembly_plan.get('engine')!r} does not match "
                       f"blueprint engine {engine_name!r}")
        module_by_id = {
            str(item.get("id")): item
            for item in _as_list(assembly_plan.get("selected_modules"))
            if isinstance(item, dict)
        }
        capability_ids = [
            str(item.get("id"))
            for item in _as_list(assembly_plan.get("capabilities"))
            if isinstance(item, dict)
        ]
        if len(capability_ids) != len(set(capability_ids)):
            report.add("semantic", "BP-017", "/assembly/capabilities",
                       "assembly capability ids must be unique")
        for index, capability in enumerate(_as_list(assembly_plan.get("capabilities"))):
            if not isinstance(capability, dict):
                continue
            capability_id = str(capability.get("id") or "")
            module_id = capability.get("module_id")
            if capability.get("status") == "ready" and not module_id:
                report.add("semantic", "BP-017",
                           f"/assembly/capabilities/{index}/module_id",
                           f"ready capability {capability_id} has no module")
            if capability.get("status") == "gap" and module_id:
                report.add("semantic", "BP-017",
                           f"/assembly/capabilities/{index}/module_id",
                           f"gap capability {capability_id} must not name a module")
            if module_id and str(module_id) not in module_by_id:
                report.add("semantic", "BP-017",
                           f"/assembly/capabilities/{index}/module_id",
                           f"module {module_id} is not in selected_modules")
            for dependency in _as_list(capability.get("dependencies")):
                if str(dependency) not in capability_ids:
                    report.add("semantic", "BP-017",
                               f"/assembly/capabilities/{index}/dependencies",
                               f"dependency {dependency} is not in the assembly")
        status = assembly_plan.get("status")
        blockers = _as_list(assembly_plan.get("blockers"))
        if status == "ready" and blockers:
            report.add("semantic", "BP-017", "/assembly/status",
                       "a ready assembly cannot have blockers")
        if status == "blocked" and not blockers:
            report.add("semantic", "BP-017", "/assembly/blockers",
                       "a blocked assembly must name at least one blocker")

    # BP-015 section ownership
    ownership = _as_dict(doc.get("ownership"))
    for section in ("identity", "engine", "game", "art", "assets", "production", "custom"):
        if not isinstance(ownership.get(section), str) or not ownership.get(section).strip():
            report.add("semantic", "BP-015", f"/ownership/{section}",
                       f"section '{section}' needs a named owner")

    # BP-016 exact toolchain pins
    def check_pin(value: Any, path: str) -> None:
        if isinstance(value, str) and value.strip().lower() in ("latest", "current", "stable", "*"):
            report.add("semantic", "BP-016", path,
                       "'latest' is not a version; pin an exact version")

    check_pin(engine.get("version"), "/engine/version")
    check_pin(engine.get("adapter_version"), "/engine/adapter_version")
    check_pin(engine.get("server_version"), "/engine/server_version")
    for name, value in _as_dict(engine.get("toolchain")).items():
        check_pin(value, f"/engine/toolchain/{name}")

    # Completeness reference integrity
    completeness = _as_dict(production.get("completeness"))
    if completeness.get("status") in ("green", "amber", "red") and not completeness.get("audit_id"):
        report.add("semantic", "BP-001", "/production/completeness/audit_id",
                   "a completed audit status needs an audit_id")


# ---------------------------------------------------------------------------
# Public blueprint API
# ---------------------------------------------------------------------------

def validate_blueprint(document: Any, *,
                       history: dict[int, dict] | None = None) -> ValidationReport:
    """Validate a blueprint through layers 1-3.

    `history` maps revision number -> document for parent-revision checks.
    """
    report = structural_validation(document, BLUEPRINT_SCHEMA, "blueprint")
    if not report.ok:
        return report
    _validate_references(document, report)
    _validate_semantics(document, report, history)
    return report


def validate_audit(document: Any, blueprint: dict | None = None) -> ValidationReport:
    """Validate a completeness audit, optionally against its blueprint."""
    report = structural_validation(document, AUDIT_SCHEMA, "audit")
    if not report.ok:
        return report

    checks = _as_list(document.get("checks"))
    ids = [c.get("id") for c in checks if isinstance(c, dict)]
    seen = set()
    for cid in ids:
        if cid in seen:
            report.add("referential", "AUD-UNIQUE", "/checks",
                       f"duplicate check id '{cid}'")
        seen.add(cid)
    missing = [cid for cid in CANONICAL_CHECK_IDS if cid not in seen]
    extra = [cid for cid in seen if cid not in CANONICAL_CHECK_IDS]
    if missing:
        report.add("referential", "AUD-COVERAGE", "/checks",
                   f"missing canonical checks: {', '.join(missing)}")
    if extra:
        report.add("referential", "AUD-COVERAGE", "/checks",
                   f"unknown check ids: {', '.join(sorted(extra))}")

    verdict = _audit_verdict(checks, _as_list(document.get("accepted_gaps")))
    summary = _as_dict(document.get("summary"))
    expected = verdict["summary"]
    for key, value in expected.items():
        if summary.get(key) != value:
            report.add("semantic", "AUD-SUMMARY", f"/summary/{key}",
                       f"summary says {summary.get(key)!r}, checks give {value}")

    expected_status = verdict["status"]
    if document.get("status") != expected_status:
        report.add("semantic", "AUD-STATUS", "/status",
                   f"status is {document.get('status')!r}; checks imply {expected_status!r}")

    gaps = _as_list(document.get("accepted_gaps"))
    active_gap_ids = set()
    gap_by_id = {}
    today = date.today()
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        gap_id = gap.get("id")
        gap_by_id[gap_id] = gap
        for j, cid in enumerate(_as_list(gap.get("check_ids"))):
            if cid not in seen:
                report.add("referential", "AUD-GAP", f"/accepted_gaps/{gap_id}/check_ids/{j}",
                           f"accepted gap references unknown check '{cid}'")
        if gap.get("status") == "active":
            active_gap_ids.add(gap_id)
            review = gap.get("review_date")
            if isinstance(review, str):
                try:
                    if date.fromisoformat(review) < today:
                        report.add("semantic", "AUD-EXPIRED", f"/accepted_gaps/{gap_id}/review_date",
                                   "accepted gap is past its review date; re-audit before publishing",
                                   severity="warning")
                except ValueError:
                    pass

    for i, check in enumerate(checks):
        if not isinstance(check, dict):
            continue
        cid = check.get("id")
        if check.get("status") == "accepted_gap":
            gap = _as_dict(check.get("accepted_gap"))
            if not gap:
                report.add("semantic", "AUD-GAP", f"/checks/{i}/accepted_gap",
                           "accepted_gap status needs gap acceptance details")
            matching = [g for g in gaps
                        if isinstance(g, dict) and g.get("status") == "active"
                        and cid in _as_list(g.get("check_ids"))]
            if not matching:
                report.add("semantic", "AUD-GAP", f"/checks/{i}",
                           "accepted check has no matching active accepted_gaps entry")
            elif not gap:
                pass
            elif gap.get("accepted_by") != matching[0].get("accepted_by"):
                report.add("semantic", "AUD-GAP", f"/checks/{i}/accepted_gap",
                           "check acceptance does not match the accepted_gaps record")

    gate = _as_dict(document.get("gate"))
    expected_generate = expected_status in ("green", "amber")
    expected_publish = expected_generate and not any(
        isinstance(g, dict) and g.get("status") == "active"
        and _is_past(g.get("review_date"))
        for g in gaps
    )
    if gate.get("can_generate") is not expected_generate:
        report.add("semantic", "AUD-GATE", "/gate/can_generate",
                   f"can_generate should be {expected_generate}")
    if gate.get("can_publish_template") is not expected_publish:
        report.add("semantic", "AUD-GATE", "/gate/can_publish_template",
                   f"can_publish_template should be {expected_publish}")
    expected_blocking = [
        c.get("id") for c in checks
        if isinstance(c, dict) and c.get("status") == "fail" and c.get("severity") == "blocking"
    ]
    if sorted(_as_list(gate.get("blocking_check_ids"))) != sorted(expected_blocking):
        report.add("semantic", "AUD-GATE", "/gate/blocking_check_ids",
                   "blocking_check_ids does not match failing blocking checks")
    if sorted(_as_list(gate.get("accepted_gap_ids"))) != sorted(active_gap_ids):
        report.add("semantic", "AUD-GATE", "/gate/accepted_gap_ids",
                   "accepted_gap_ids does not match active accepted gaps")

    if blueprint is not None:
        if document.get("blueprint_revision") != blueprint.get("revision"):
            report.add("referential", "AUD-REVISION", "/blueprint_revision",
                       "audit revision does not match the blueprint")
        if document.get("project_id") != blueprint.get("project_id"):
            # The blueprint itself has no project_id field; only compare when present.
            if blueprint.get("project_id") is not None:
                report.add("referential", "AUD-PROJECT", "/project_id",
                           "audit project does not match the blueprint")

    return report


def _is_past(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value) < date.today()
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Template manifest validation
# ---------------------------------------------------------------------------

REQUIRED_TEMPLATE_ARTEFACT_GROUPS: list[tuple[str, ...]] = [
    ("AGENTS.md", "CLAUDE.md"),
    ("opencode.jsonc", ".mcp.json"),
    ("blueprint.json",),
    ("template.json",),
    ("CHANGELOG.md",),
    ("LICENSE",),
    (".env.example",),
    ("LICENSES.md",),
    ("COSTS.md",),
    ("docs/TASK.md",),
    ("docs/KICKOFF.md",),
    ("docs/PLAN.md",),
    ("docs/TODO.md",),
    ("docs/DEVLOG.md",),
    ("docs/STATS.json",),
    ("docs/DECISIONS.md",),
    ("docs/DESIGN.md",),
    ("docs/STYLE_BIBLE.md",),
    ("docs/risks.md",),
    ("docs/references/manifest.json",),
    ("docs/concepts/",),
    ("docs/assets/manifest.json",),
    ("docs/assets/pipeline.md",),
    ("docs/assets/LICENSES.md",),
    ("docs/milestones/",),
    ("src/", "Assets/", "crates/"),
    ("tools/doctor",),
    ("tools/build",),
    ("tools/test",),
    ("tools/capture",),
    ("tools/report",),
    ("tools/release-gate",),
    ("scripts/installer",),
    ("scripts/asset-normalize",),
    ("scripts/engine-import",),
    ("generated/",),
    ("releases/",),
    ("reports/milestones/",),
    ("reports/final/",),
]


def _normalise_artefact_path(path: str) -> str:
    normalised = path.replace("\\", "/").strip()
    while normalised.startswith("./"):
        normalised = normalised[2:]
    return normalised


def validate_template(document: Any) -> ValidationReport:
    """Validate a template manifest structurally and against the required kit."""
    report = structural_validation(document, TEMPLATE_SCHEMA, "template")
    if not report.ok:
        return report

    paths = {
        _normalise_artefact_path(a.get("path", ""))
        for a in _as_list(document.get("artefacts"))
        if isinstance(a, dict)
    }
    for group in REQUIRED_TEMPLATE_ARTEFACT_GROUPS:
        normalised = tuple(_normalise_artefact_path(p) for p in group)
        if not any(p in paths for p in normalised):
            report.add("semantic", "TPL-001", "/artefacts",
                       f"required kit artefact missing: {' or '.join(group)}")

    if document.get("status") in ("approved", "published"):
        previews = _as_list(document.get("previews"))
        kinds = {p.get("kind") for p in previews if isinstance(p, dict)}
        if "image" not in kinds:
            report.add("semantic", "TPL-002", "/previews",
                       "approved or published template needs an image preview")
        if document.get("status") == "published" and "video" not in kinds:
            report.add("semantic", "TPL-002", "/previews",
                       "published template needs a video preview")

    if document.get("status") == "published" and not document.get("published_at"):
        report.add("semantic", "TPL-003", "/published_at",
                   "published template needs published_at")

    return report


# ---------------------------------------------------------------------------
# Completeness audit evaluation
# ---------------------------------------------------------------------------

def _check_for_issue(issue: Issue) -> str:
    path = issue.path
    rule = issue.rule
    if rule == "BP-007":
        return "AUD-012"
    if rule == "BP-004":
        return "AUD-001"
    if rule == "BP-005":
        return "AUD-007"
    if rule == "BP-006":
        return "AUD-002"
    if rule in ("BP-013",):
        return "AUD-002"
    if rule in ("BP-008",):
        return "AUD-009"
    if rule in ("BP-009",):
        return "AUD-008"
    if rule in ("BP-010",):
        return "AUD-004"
    if rule in ("BP-011",):
        return "AUD-005"
    if rule in ("BP-012", "BP-014"):
        return "AUD-013"
    if rule in ("BP-016",):
        return "AUD-010"
    if rule in ("BP-015", "BP-001"):
        return "AUD-014" if path.startswith("/production/completeness") else "AUD-001"
    if "licence" in path.lower():
        return "AUD-003"
    if path.startswith("/assets") or path.startswith("/generated_assets"):
        return "AUD-002"
    if path.startswith("/art"):
        return "AUD-004"
    if path.startswith("/game/world/levels"):
        return "AUD-005"
    if path.startswith("/production/milestones"):
        return "AUD-007"
    if path.startswith("/production/providers"):
        return "AUD-008"
    if path.startswith("/production/budget"):
        return "AUD-009"
    if path.startswith("/engine"):
        return "AUD-010"
    if path.startswith("/custom"):
        return "AUD-011"
    if path.startswith("/releases"):
        return "AUD-013"
    if path.startswith("/reports"):
        return "AUD-014"
    if path.startswith("/game/features"):
        return "AUD-001"
    return "AUD-001"


from dex_util import utcnow as _utcnow

def _next_gap_id(gaps: list) -> str:
    used = set()
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        match = re.match(r"^AGAP-([0-9]{3})$", str(gap.get("id") or ""))
        if match:
            used.add(int(match.group(1)))
    for number in range(1, 1000):
        if number not in used:
            return f"AGAP-{number:03d}"
    raise ValueError("no accepted-gap ids remain")


def _audit_verdict(checks: list, accepted_gaps: list) -> dict:
    """One derivation of audit summary, status, and gate from checks + gaps."""
    checks = [c for c in checks if isinstance(c, dict)]
    summary = {
        "passed": sum(1 for c in checks if c.get("status") == "pass"),
        "failed": sum(1 for c in checks if c.get("status") == "fail"),
        "accepted": sum(1 for c in checks if c.get("status") == "accepted_gap"),
        "not_applicable": sum(1 for c in checks if c.get("status") == "not_applicable"),
        "blocking_failures": sum(
            1 for c in checks
            if c.get("status") == "fail" and c.get("severity") == "blocking"),
        "advisory_failures": sum(
            1 for c in checks
            if c.get("status") == "fail" and c.get("severity") == "advisory"),
    }
    status = "red" if summary["failed"] else ("amber" if summary["accepted"] else "green")
    active = [g for g in accepted_gaps
              if isinstance(g, dict) and g.get("status") == "active"]
    can_generate = status in ("green", "amber")
    can_publish = can_generate and not any(_is_past(g.get("review_date")) for g in active)
    return {
        "summary": summary,
        "status": status,
        "gate": {
            "can_generate": can_generate,
            "can_publish_template": can_publish,
            "blocking_check_ids": [
                c.get("id") for c in checks
                if c.get("status") == "fail" and c.get("severity") == "blocking"],
            "accepted_gap_ids": [g.get("id") for g in active],
        },
    }


def accept_audit_gaps(audit: dict, blueprint: dict, *, check_ids: list[str],
                      accepted_by: str, rationale: str, review_date: str,
                      description: str | None = None) -> dict:
    """Create a new audit snapshot with named accepted gaps.

    The original audit is immutable. The returned audit is a new document with
    the selected failing checks converted to `accepted_gap` and a top-level
    `accepted_gaps` record. Status becomes amber when no unaccepted failure
    remains; otherwise it stays red.
    """
    if not accepted_by or not accepted_by.strip():
        raise ValueError("accepted_by is required")
    if not rationale or not rationale.strip():
        raise ValueError("rationale is required")
    try:
        review = date.fromisoformat(review_date)
    except (TypeError, ValueError) as exc:
        raise ValueError("review_date must be an ISO date (YYYY-MM-DD)") from exc
    if review < date.today():
        raise ValueError("review_date cannot be in the past")

    ids = [str(cid) for cid in (check_ids or [])]
    if not ids:
        raise ValueError("check_ids is required")
    if len(set(ids)) != len(ids):
        raise ValueError("check_ids contains duplicates")

    report = validate_audit(audit, blueprint)
    if not report.ok:
        raise ValueError("source audit is invalid: " + "; ".join(i.message for i in report.errors[:3]))

    checks = audit.get("checks") or []
    by_id = {c.get("id"): c for c in checks if isinstance(c, dict)}
    selected = []
    for cid in ids:
        check = by_id.get(cid)
        if check is None:
            raise ValueError(f"unknown check '{cid}'")
        if check.get("status") != "fail":
            raise ValueError(f"check {cid} is {check.get('status')}; only failing checks can be accepted")
        selected.append(check)

    now = _utcnow()
    gaps = deepcopy(audit.get("accepted_gaps") or [])
    gap_id = _next_gap_id(gaps)
    if not description or not description.strip():
        description = "; ".join(
            f"{c.get('id')}: {c.get('message') or c.get('title') or 'gap'}" for c in selected
        )
    acceptance = {
        "accepted_by": accepted_by.strip(),
        "accepted_at": now,
        "rationale": rationale.strip(),
        "review_date": review.isoformat(),
    }
    gap = {
        "id": gap_id,
        "check_ids": ids,
        "description": description.strip(),
        "accepted_by": acceptance["accepted_by"],
        "accepted_at": acceptance["accepted_at"],
        "rationale": acceptance["rationale"],
        "review_date": acceptance["review_date"],
        "status": "active",
    }
    gaps.append(gap)

    for check in selected:
        check = dict(check)
        check["status"] = "accepted_gap"
        check["accepted_gap"] = dict(acceptance)
        original = by_id.get(check.get("id"))
        if original is not None:
            original.clear()
            original.update(check)

    verdict = _audit_verdict(checks, gaps)
    summary = verdict["summary"]
    status = verdict["status"]
    active_gaps = [g for g in gaps if g.get("status") == "active"]

    new_audit = deepcopy(audit)
    new_audit["audit_id"] = "AUD-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    new_audit["generated_at"] = now
    new_audit["generated_by"] = f"Gap acceptance by {acceptance['accepted_by']}"
    new_audit["status"] = status
    new_audit["checks"] = checks
    new_audit["summary"] = summary
    new_audit["accepted_gaps"] = gaps
    new_audit["gate"] = verdict["gate"]

    report = validate_audit(new_audit, blueprint)
    if not report.ok:
        raise ValueError("accepted audit is invalid: " + "; ".join(i.message for i in report.errors[:3]))
    return new_audit


def compute_audit(blueprint: dict, *, project_id: str, audit_id: str,
                  generated_by: str = "DEX completeness auditor 0.1.0",
                  ruleset_version: str = "2026-12-02.1",
                  previous_audit: dict | None = None,
                  blueprint_sha256: str | None = None) -> dict:
    """Evaluate the 16 canonical checks and return an audit document."""
    report = validate_blueprint(blueprint)
    by_check: dict[str, list[Issue]] = {cid: [] for cid in CANONICAL_CHECK_IDS}
    for issue in report.issues:
        cid = _check_for_issue(issue)
        if cid in by_check:
            by_check[cid].append(issue)

    production = _as_dict(blueprint.get("production"))
    game = _as_dict(blueprint.get("game"))
    releases = _as_list(blueprint.get("releases"))
    tests = _as_list(production.get("tests"))
    reports = _as_list(blueprint.get("reports"))
    milestones = _as_list(production.get("milestones"))
    assets = _as_dict(blueprint.get("assets"))
    gaps = _as_list(assets.get("gaps"))

    # Extra checks that are not expressible as a single semantic rule.
    for i, feature in enumerate(_as_list(game.get("features"))):
        if not isinstance(feature, dict):
            continue
        fid = feature.get("id")
        has_asset = bool(_as_list(feature.get("asset_ids")))
        has_gap = any(
            isinstance(g, dict) and g.get("feature_id") == fid for g in gaps
        )
        if not has_asset and not has_gap:
            by_check["AUD-002"].append(Issue(
                "semantic", "AUD-002", f"/game/features/{i}",
                f"feature {fid} has no asset and no gap resolution"))
        if feature.get("status") in APPROVED_FEATURE_STATUSES:
            brief_id = str(feature.get("design_brief_id") or "").strip()
            skills = _as_list(feature.get("design_skills"))
            if not brief_id:
                by_check["AUD-015"].append(Issue(
                    "semantic", "AUD-015", f"/game/features/{i}/design_brief_id",
                    f"approved feature {fid} has no saved design brief"))
            if not skills:
                by_check["AUD-015"].append(Issue(
                    "semantic", "AUD-015", f"/game/features/{i}/design_skills",
                    f"design brief for {fid} has no selected skill ids"))

    for i, asset in enumerate(_as_list(assets.get("selected"))):
        if not isinstance(asset, dict):
            continue
        if asset.get("status") in ("selected", "approved") and not isinstance(asset.get("engine_import"), dict):
            by_check["AUD-003"].append(Issue(
                "semantic", "AUD-003", f"/assets/selected/{i}/engine_import",
                f"asset {asset.get('id')} has no engine import plan"))

    for i, asset in enumerate(_as_list(blueprint.get("generated_assets"))):
        if isinstance(asset, dict) and asset.get("status") == "approved" and not isinstance(asset.get("engine_import"), dict):
            by_check["AUD-003"].append(Issue(
                "semantic", "AUD-003", f"/generated_assets/{i}/engine_import",
                f"generated asset {asset.get('id')} has no engine import plan"))

    if by_check["AUD-013"] == [] and not any(
        isinstance(t, dict) and t.get("type") == "release_gate" for t in tests
    ) and not releases:
        by_check["AUD-013"].append(Issue(
            "semantic", "AUD-013", "/production/tests",
            "no release-gate test or release is configured"))
    if by_check["AUD-014"] == [] and not reports and not any(
        isinstance(m, dict) and m.get("report_path") for m in milestones
    ):
        by_check["AUD-014"].append(Issue(
            "semantic", "AUD-014", "/reports",
            "no final report or milestone report path is configured"))

    server_stack = _as_dict(blueprint.get("engine")).get("server_stack")
    previous_gaps = {
        g.get("id"): g for g in _as_list(_as_dict(previous_audit).get("accepted_gaps"))
        if isinstance(g, dict) and g.get("status") == "active"
    }
    used_gap_ids: list[str] = []

    checks: list[dict] = []
    for cid, category, title in CANONICAL_CHECKS:
        if cid == "AUD-016":
            assembly_plan = _as_dict(blueprint.get("assembly"))
            if not assembly_plan:
                checks.append({
                    "id": cid,
                    "category": category,
                    "title": title,
                    "severity": "blocking",
                    "status": "not_applicable",
                    "subject": {"type": "blueprint", "id": project_id},
                    "message": "no gameplay assembly plan is recorded on this revision.",
                })
                continue
            blockers = [item for item in _as_list(assembly_plan.get("blockers"))
                        if isinstance(item, dict)]
            if assembly_plan.get("status") == "ready" and not blockers:
                checks.append({
                    "id": cid,
                    "category": category,
                    "title": title,
                    "severity": "blocking",
                    "status": "pass",
                    "subject": {"type": "blueprint", "id": project_id},
                    "evidence": [{
                        "kind": "record",
                        "ref": "blueprint.json#/assembly",
                        "note": (
                            f"{len(_as_list(assembly_plan.get('capabilities')))} "
                            f"capabilit(ies) resolved to "
                            f"{len(_as_list(assembly_plan.get('selected_modules')))} "
                            f"module(s) for {assembly_plan.get('engine')}."),
                    }],
                })
                continue
            checks.append({
                "id": cid,
                "category": category,
                "title": title,
                "severity": "blocking",
                "status": "fail",
                "subject": {"type": "blueprint", "id": project_id},
                "message": "; ".join(
                    f"{item.get('capability_id')}: {item.get('reason')}"
                    for item in blockers[:4]) or "assembly status is blocked",
                "remediation": (
                    "Resolve each capability gap with an engine module, or deselect "
                    "the capability in the Plan Room and apply a new revision."),
            })
            continue

        if cid == "AUD-006" and server_stack == "none":
            checks.append({
                "id": cid,
                "category": category,
                "title": title,
                "severity": "blocking",
                "status": "not_applicable",
                "subject": {"type": "blueprint", "id": project_id},
                "message": "engine.server_stack is 'none'; no server plan is required.",
            })
            continue

        if cid == "AUD-006":
            checks.append({
                "id": cid,
                "category": category,
                "title": title,
                "severity": "blocking",
                "status": "fail",
                "subject": {"type": "blueprint", "id": project_id},
                "message": "blueprint schema v1 has no server plan section",
                "remediation": "Add the server/domain plan section or set server_stack to 'none'.",
            })
            continue

        issues = by_check[cid]
        if not issues:
            evidence_note = "No findings for this check."
            if cid == "AUD-015":
                approved_count = sum(
                    1 for feature in _as_list(game.get("features"))
                    if isinstance(feature, dict)
                    and feature.get("status") in APPROVED_FEATURE_STATUSES
                    and feature.get("design_brief_id")
                    and _as_list(feature.get("design_skills"))
                )
                evidence_note = (
                    f"{approved_count} implemented/verified feature(s) have a saved "
                    "design brief and selected skill ids."
                )
            checks.append({
                "id": cid,
                "category": category,
                "title": title,
                "severity": "blocking",
                "status": "pass",
                "subject": {"type": "blueprint", "id": project_id},
                "evidence": [{
                    "kind": "record",
                    "ref": "blueprint.json",
                    "note": evidence_note,
                }],
            })
            continue

        matched_gap = None
        for gap_id, gap in previous_gaps.items():
            if cid in _as_list(gap.get("check_ids")) and not _is_past(gap.get("review_date")):
                matched_gap = gap
                break
        if matched_gap is not None:
            if matched_gap.get("id") not in used_gap_ids:
                used_gap_ids.append(matched_gap.get("id"))
            checks.append({
                "id": cid,
                "category": category,
                "title": title,
                "severity": "blocking",
                "status": "accepted_gap",
                "subject": {"type": "blueprint", "id": project_id},
                "message": "; ".join(i.message for i in issues[:3]),
                "accepted_gap": {
                    "accepted_by": matched_gap.get("accepted_by"),
                    "accepted_at": matched_gap.get("accepted_at"),
                    "rationale": matched_gap.get("rationale"),
                    "review_date": matched_gap.get("review_date"),
                },
            })
            continue

        checks.append({
            "id": cid,
            "category": category,
            "title": title,
            "severity": "blocking",
            "status": "fail",
            "subject": {"type": "blueprint", "id": project_id},
            "message": "; ".join(i.message for i in issues[:3]),
            "remediation": "Fix the listed findings (see docs/schemas/README.md) and rerun the audit.",
        })

    accepted_gaps = [previous_gaps[gid] for gid in used_gap_ids if gid in previous_gaps]
    verdict = _audit_verdict(checks, accepted_gaps)

    return {
        "schema": AUDIT_SCHEMA_ID,
        "audit_id": audit_id,
        "project_id": project_id,
        "blueprint_revision": blueprint.get("revision"),
        **({"blueprint_sha256": blueprint_sha256} if blueprint_sha256 else {}),
        "generated_at": _utcnow(),
        "generated_by": generated_by,
        "ruleset_version": ruleset_version,
        "status": verdict["status"],
        "checks": checks,
        "summary": verdict["summary"],
        "accepted_gaps": accepted_gaps,
        "gate": verdict["gate"],
    }


# ---------------------------------------------------------------------------
# Revision storage
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:64] or "project"


def _canonical_hash(document: dict) -> str:
    blob = json.dumps(document, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _atomic_write(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(document, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(temp, path)


class BlueprintStore:
    """Filesystem + SQLite persistence for projects, revisions, and audits."""

    def __init__(self, root: str | Path | None = None,
                 db_path: str | Path | None = None):
        self.root = Path(root) if root is not None else Path(PROJECTS_ROOT)
        self.db_path = db_path
        self.root.mkdir(parents=True, exist_ok=True)
        database.init_game_tables(db_path)

    # -- connections -------------------------------------------------------
    def _conn(self) -> sqlite3.Connection:
        return database.get_conn(self.db_path)

    # -- projects ----------------------------------------------------------
    def create_project(self, name: str, blueprint: dict, *,
                       directory: str | Path | None = None,
                       template_id: str | None = None,
                       template_version: str | None = None) -> dict:
        report = validate_blueprint(blueprint)
        if not report.ok:
            raise BlueprintValidationError("initial blueprint is invalid", report)
        if blueprint.get("revision") != 1 or blueprint.get("parent_revision") is not None:
            raise BlueprintValidationError(
                "the first revision must have revision 1 and no parent",
                report,
            )

        project_id = self._unique_project_id(_slugify(name))
        target = self._project_dir(project_id, directory)
        if directory is not None and target.exists() and any(target.iterdir()):
            raise ValueError("project directory is not empty")
        target.mkdir(parents=True, exist_ok=True)

        document = deepcopy(blueprint)
        now = _utcnow()
        document["revision"] = 1
        document["parent_revision"] = None
        # A newly created revision is always a draft; approval is a separate step.
        document["status"] = "draft"
        document["approved_at"] = None
        document["approved_by"] = None
        document["created_at"] = document.get("created_at") or now
        document["updated_at"] = now

        digest = _canonical_hash(document)
        revision_path = target / "revisions" / "rev-0001.json"
        _atomic_write(revision_path, document)
        _atomic_write(target / "blueprint.json", document)

        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO game_projects
                   (id, name, engine, status, directory, template_id,
                    template_version, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    project_id,
                    name,
                    _as_dict(document.get("engine")).get("name", ""),
                    "draft",
                    str(target),
                    template_id,
                    template_version,
                    now,
                    now,
                ),
            )
            conn.execute(
                """INSERT INTO blueprint_revisions
                   (project_id, revision, parent_revision, status, sha256, path,
                    created_at, approved_at, approved_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project_id, 1, None, "draft", digest, str(revision_path),
                 now, None, None),
            )
            conn.commit()
        finally:
            conn.close()

        return self.get_project(project_id)

    def _unique_project_id(self, base: str) -> str:
        candidate = base
        suffix = 2
        going = studio_remove.going(self.root)[0]
        # What a removed game cost stays in the books under its id, and templates made from it stay too.
        taken = " UNION ALL ".join(["SELECT 1 FROM game_projects WHERE id = ?1",
                                    *(f"SELECT 1 FROM {table} WHERE project_id = ?1" for table in studio_remove.KEEP)])
        conn = self._conn()
        try:
            while True:
                row = conn.execute(taken, (candidate,)).fetchone()
                if row is None and candidate not in going and not (self.root / candidate).exists():
                    return candidate
                candidate = f"{base}-{suffix}"
                suffix += 1
        finally:
            conn.close()

    def _project_dir(self, project_id: str, directory: str | Path | None) -> Path:
        if not PROJECT_ID_RE.match(project_id):
            raise ValueError(f"invalid project id: {project_id!r}")
        root = self.root.resolve()
        target = Path(directory) if directory is not None else root / project_id
        target = target.resolve()
        if target != root and root not in target.parents:
            raise ValueError("project directory must live under the projects root")
        return target

    def list_projects(self) -> list[dict]:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM game_projects ORDER BY updated_at DESC"
            ).fetchall()
        finally:
            conn.close()
        projects, going = [], studio_remove.going(self.root)[0]
        for row in rows:
            item = dict(row)
            if item["id"] in going:
                continue
            latest = self.latest_revision_row(item["id"])
            item["revision"] = latest["revision"] if latest else None
            item["revision_status"] = latest["status"] if latest else None
            audit = self.latest_audit_row(item["id"], item["revision"]) if latest else None
            item["audit_status"] = audit["status"] if audit else None
            projects.append(item)
        return projects

    def get_project(self, project_id: str) -> dict:
        self._require_project_id(project_id)
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM game_projects WHERE id = ?", (project_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None or project_id in studio_remove.going(self.root)[0]:
            raise KeyError(project_id)
        project = dict(row)
        revision = self.latest_revision_row(project_id)
        if revision:
            project["revision"] = revision["revision"]
            project["revision_status"] = revision["status"]
            project["blueprint"] = self.get_revision(project_id, revision["revision"])
        else:
            project["revision"] = None
            project["blueprint"] = None
        if project.get("revision") is not None:
            audit = self.latest_audit_row(project_id, project["revision"])
        else:
            audit = self.latest_audit_row(project_id)
        project["audit"] = self.get_audit(project_id, audit["audit_id"]) if audit else None
        return project

    # -- revisions ---------------------------------------------------------
    def latest_revision_row(self, project_id: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT * FROM blueprint_revisions
                   WHERE project_id = ?
                   ORDER BY revision DESC LIMIT 1""",
                (project_id,),
            ).fetchone()
        finally:
            conn.close()
        return dict(row) if row else None

    def get_revision(self, project_id: str, revision: int) -> dict:
        self._require_project_id(project_id)
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT * FROM blueprint_revisions
                   WHERE project_id = ? AND revision = ?""",
                (project_id, revision),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(f"{project_id}:{revision}")
        path = self._file_of(project_id, row["path"])
        with path.open("r", encoding="utf-8") as fh:
            document = json.load(fh)
        return self._overlay_state(document, dict(row))

    def _file_of(self, project_id: str, saved: str) -> Path:
        """The file a row names. After a project was moved, the row still names the old place: the same file lies
        in the project's own folder then."""
        path = Path(saved)
        if path.exists():
            return path
        conn = self._conn()
        try:
            row = conn.execute("SELECT directory FROM game_projects WHERE id = ?", (project_id,)).fetchone()
        finally:
            conn.close()
        inside = PureWindowsPath(saved).parts[-2:]      # revisions/rev-0002.json, audits/....json
        for folder in ([Path(row["directory"])] if row else []) + [self._project_dir(project_id, None)]:
            if folder.joinpath(*inside).is_file():
                return folder.joinpath(*inside)
        raise FileNotFoundError(str(path))

    def _overlay_state(self, document: dict, row: dict) -> dict:
        document = deepcopy(document)
        document["status"] = row["status"]
        if row.get("approved_at"):
            document["approved_at"] = row["approved_at"]
            document["approved_by"] = row["approved_by"]
        else:
            document["approved_at"] = None
            document["approved_by"] = None
        return document

    def list_revisions(self, project_id: str) -> list[dict]:
        self._require_project_id(project_id)
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT revision, parent_revision, status, sha256, created_at,
                          approved_at, approved_by
                   FROM blueprint_revisions WHERE project_id = ?
                   ORDER BY revision""",
                (project_id,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def save_revision(self, project_id: str, blueprint: dict) -> dict:
        self._require_project_id(project_id)
        latest = self.latest_revision_row(project_id)
        if latest is None:
            raise KeyError(project_id)

        # Only the numbers are asked for. An old plan whose file is lost must not stop the game from going on.
        history = {r["revision"]: r for r in self.list_revisions(project_id)}
        next_revision = latest["revision"] + 1
        document = deepcopy(blueprint)
        now = _utcnow()
        document["revision"] = next_revision
        document["parent_revision"] = latest["revision"]
        document["status"] = "draft"
        document["approved_at"] = None
        document["approved_by"] = None
        document["updated_at"] = now

        report = validate_blueprint(document, history=history)
        if not report.ok:
            raise BlueprintValidationError("revision is invalid", report)

        target = Path(self.get_project(project_id)["directory"])
        revision_path = target / "revisions" / f"rev-{next_revision:04d}.json"
        _atomic_write(revision_path, document)
        _atomic_write(target / "blueprint.json", document)
        digest = _canonical_hash(document)

        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO blueprint_revisions
                   (project_id, revision, parent_revision, status, sha256, path,
                    created_at, approved_at, approved_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project_id, next_revision, latest["revision"], "draft",
                 digest, str(revision_path), now, None, None),
            )
            conn.execute(
                """UPDATE game_projects
                   SET status = 'in_progress', engine = ?, updated_at = ?
                   WHERE id = ?""",
                (_as_dict(document.get("engine")).get("name", ""), now, project_id),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_revision(project_id, next_revision)

    def save_design_note(self, project_id: str, feature_id: str, *, brief_id: str,
                         brief_md: str, skill_ids: list[str],
                         brief_revision: int | None = None,
                         source: str = "provider") -> dict:
        """Save a design brief as a design note in a new draft revision."""
        self._require_project_id(project_id)
        brief_md = (brief_md or "").strip()
        if not brief_md:
            raise ValueError("design brief text is required")
        if not brief_id:
            raise ValueError("design brief id is required")
        clean_skills = [str(item).strip() for item in (skill_ids or []) if str(item).strip()]
        if not clean_skills:
            raise ValueError("at least one design skill id is required")
        latest = self.latest_revision_row(project_id)
        if latest is None:
            raise KeyError(project_id)
        document = self.get_revision(project_id, latest["revision"])
        candidate = deepcopy(document)
        features = _as_list(_as_dict(candidate.get("game")).get("features"))
        feature = next((item for item in features
                        if isinstance(item, dict) and item.get("id") == feature_id), None)
        if feature is None:
            raise KeyError(feature_id)
        feature["design_note"] = brief_md
        feature["design_brief_id"] = str(brief_id)
        feature["design_brief_revision"] = int(brief_revision or latest["revision"])
        feature["design_skills"] = clean_skills
        feature["design_brief_source"] = source
        saved = self.save_revision(project_id, candidate)
        return {
            "revision": saved.get("revision"),
            "feature_id": feature_id,
            "design_brief_id": feature["design_brief_id"],
            "design_brief_revision": feature["design_brief_revision"],
            "design_skills": clean_skills,
            "design_note": brief_md,
            "status": saved.get("status"),
        }

    def approve_revision(self, project_id: str, revision: int,
                         approved_by: str) -> dict:
        self._require_project_id(project_id)
        if not approved_by:
            raise ValueError("approved_by is required")
        row = self.latest_revision_row(project_id)
        if row is None or row["revision"] != revision:
            raise KeyError(f"revision {revision} is not the current revision")
        if row["status"] == "approved":
            return self.get_revision(project_id, revision)
        audit_row = self.latest_audit_row(project_id, revision)
        if audit_row is None:
            raise ValueError("an audit is required before approval")
        audit = self.get_audit(project_id, audit_row["audit_id"])
        if audit.get("blueprint_revision") != revision:
            raise ValueError("audit does not match the revision")
        if audit.get("status") not in ("green", "amber") or not _as_dict(audit.get("gate")).get("can_generate"):
            raise ValueError("audit must be green or amber before approval")

        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE blueprint_revisions
                   SET status = 'approved', approved_at = ?, approved_by = ?
                   WHERE project_id = ? AND revision = ?""",
                (now, approved_by, project_id, revision),
            )
            conn.execute(
                """UPDATE game_projects
                   SET status = 'approved', updated_at = ? WHERE id = ?""",
                (now, project_id),
            )
            conn.commit()
        finally:
            conn.close()

        document = self.get_revision(project_id, revision)
        target = Path(self.get_project(project_id)["directory"])
        _atomic_write(target / "blueprint.json", document)
        return document

    # -- audits ------------------------------------------------------------
    def save_audit(self, project_id: str, audit: dict) -> dict:
        self._require_project_id(project_id)
        report = validate_audit(audit)
        if not report.ok:
            raise BlueprintValidationError("audit is invalid", report)
        revision = audit.get("blueprint_revision")
        blueprint = self.get_revision(project_id, revision)
        report = validate_audit(audit, blueprint=blueprint)
        if not report.ok:
            raise BlueprintValidationError("audit does not match the project revision", report)
        if audit.get("project_id") != project_id:
            raise BlueprintValidationError("audit project_id does not match", report)
        audit_id = audit.get("audit_id")
        if self._audit_exists(audit_id):
            raise ValueError(f"audit {audit_id} already exists")
        project = self.get_project(project_id)
        target = Path(project["directory"]) / "audits" / f"{audit_id}.json"
        _atomic_write(target, audit)

        gate = _as_dict(audit.get("gate"))
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO completeness_audits
                   (audit_id, project_id, revision, status, gate_generate,
                    gate_publish, path, generated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    audit_id,
                    project_id,
                    revision,
                    audit.get("status"),
                    1 if gate.get("can_generate") else 0,
                    1 if gate.get("can_publish_template") else 0,
                    str(target),
                    audit.get("generated_at"),
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"audit {audit_id} already exists") from exc
        finally:
            conn.close()
        return audit

    def run_audit(self, project_id: str, revision: int | None = None, *,
                  audit_id: str | None = None,
                  generated_by: str = "DEX completeness auditor 0.1.0") -> dict:
        if revision is None:
            latest = self.latest_revision_row(project_id)
            if latest is None:
                raise KeyError(project_id)
            revision = latest["revision"]
        document = self.get_revision(project_id, revision)
        previous = self.latest_audit_row(project_id, revision)
        previous_doc = self.get_audit(project_id, previous["audit_id"]) if previous else None
        if audit_id is None:
            audit_id = "AUD-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            while self._audit_exists(audit_id):
                audit_id += "-x"
        audit = compute_audit(
            document,
            project_id=project_id,
            audit_id=audit_id,
            generated_by=generated_by,
            previous_audit=previous_doc,
            blueprint_sha256=self._revision_hash(project_id, revision),
        )
        return self.save_audit(project_id, audit)

    def _audit_exists(self, audit_id: str) -> bool:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT 1 FROM completeness_audits WHERE audit_id = ?",
                (audit_id,),
            ).fetchone()
        finally:
            conn.close()
        return row is not None

    def accept_gaps(self, project_id: str, audit_id: str, *, check_ids: list[str],
                    accepted_by: str, rationale: str, review_date: str,
                    description: str | None = None) -> dict:
        """Accept named failing checks and store a new amber/red audit snapshot."""
        self._require_project_id(project_id)
        project = self.get_project(project_id)
        latest = self.latest_revision_row(project_id)
        if latest is None:
            raise KeyError(project_id)
        if latest["status"] == "approved":
            raise ValueError("the current revision is already approved; create a new revision first")
        audit = self.get_audit(project_id, audit_id)
        if audit.get("blueprint_revision") != latest["revision"]:
            raise ValueError("audit is not for the current revision")
        latest_audit = self.latest_audit_row(project_id, latest["revision"])
        if not latest_audit or latest_audit["audit_id"] != audit_id:
            raise ValueError("only the latest audit for the current revision can accept gaps")
        if not project.get("blueprint"):
            raise ValueError("project has no blueprint")
        new_audit = accept_audit_gaps(
            audit, project["blueprint"],
            check_ids=check_ids, accepted_by=accepted_by,
            rationale=rationale, review_date=review_date, description=description,
        )
        return self.save_audit(project_id, new_audit)

    def _revision_hash(self, project_id: str, revision: int) -> str | None:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT sha256 FROM blueprint_revisions
                   WHERE project_id = ? AND revision = ?""",
                (project_id, revision),
            ).fetchone()
        finally:
            conn.close()
        return row["sha256"] if row else None

    def latest_audit_row(self, project_id: str,
                         revision: int | None = None) -> dict | None:
        conn = self._conn()
        try:
            if revision is None:
                row = conn.execute(
                    """SELECT * FROM completeness_audits WHERE project_id = ?
                       ORDER BY generated_at DESC, audit_id DESC LIMIT 1""",
                    (project_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT * FROM completeness_audits
                       WHERE project_id = ? AND revision = ?
                       ORDER BY generated_at DESC, audit_id DESC LIMIT 1""",
                    (project_id, revision),
                ).fetchone()
        finally:
            conn.close()
        return dict(row) if row else None

    def get_audit(self, project_id: str, audit_id: str) -> dict:
        self._require_project_id(project_id)
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT * FROM completeness_audits
                   WHERE project_id = ? AND audit_id = ?""",
                (project_id, audit_id),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(audit_id)
        path = self._file_of(project_id, row["path"])
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def list_audits(self, project_id: str) -> list[dict]:
        self._require_project_id(project_id)
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT audit_id, revision, status, gate_generate, gate_publish,
                          generated_at
                   FROM completeness_audits WHERE project_id = ?
                   ORDER BY generated_at DESC, audit_id DESC""",
                (project_id,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def _require_project_id(self, project_id: str) -> None:
        if not isinstance(project_id, str) or not PROJECT_ID_RE.match(project_id):
            raise ValueError(f"invalid project id: {project_id!r}")