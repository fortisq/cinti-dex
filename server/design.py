"""Provider-backed design briefs grounded in the routed game-dev skills."""

from __future__ import annotations

import json
import hashlib
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import blueprint
import database
import providers
import skills

SCHEMA = "cinti-dex.design-brief/1"
ROLE = "designer"
CATEGORY = "text"
DEFAULT_MAX_TOKENS = 1400
MAX_TOKENS_LIMIT = 4096
RETIRED_MODELS = providers.RETIRED_MODELS


class DesignBriefError(ValueError):
    pass


from dex_util import utcnow as _utcnow

def _slug(value: str, limit: int = 42) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "brief")[:limit]


def _project_summary(document: dict) -> dict:
    identity = document.get("identity") or {}
    engine = document.get("engine") or {}
    game = document.get("game") or {}
    production = document.get("production") or {}
    features = []
    for feature in game.get("features") or []:
        if not isinstance(feature, dict):
            continue
        features.append({
            "id": feature.get("id"),
            "name": feature.get("name"),
            "status": feature.get("status"),
            "priority": feature.get("priority"),
            "design_note": feature.get("design_note") or feature.get("description"),
        })
    milestones = [
        {"id": item.get("id"), "name": item.get("name"), "status": item.get("status")}
        for item in production.get("milestones") or [] if isinstance(item, dict)
    ]
    tests = [
        {"id": item.get("id"), "name": item.get("name"), "type": item.get("type"),
         "status": item.get("status")}
        for item in production.get("tests") or [] if isinstance(item, dict)
    ]
    selected_assets = (document.get("assets") or {}).get("selected") or []
    return {
        "name": identity.get("name"),
        "logline": identity.get("logline"),
        "pitch": identity.get("pitch"),
        "engine": {"name": engine.get("name"), "version": engine.get("version")},
        "features": features[:20],
        "milestones": milestones[:10],
        "tests": tests[:20],
        "selected_asset_ids": selected_assets[:40],
        "generated_assets": len(document.get("generated_assets") or []),
        "revision": document.get("revision"),
    }


def _system_prompt(engine: str) -> str:
    return (
        "You are Cinti DEX's senior game designer. Turn the project blueprint and "
        "the selected game-development playbooks into an implementation-ready design "
        "brief.\n\n"
        "Hard rules from Cinti DEX:\n"
        "- Never specify raw AI-generated geometry as final game art.\n"
        "- Never specify untextured primitives in a final build; prototypes must be labelled.\n"
        "- Approvals must be named and dated.\n"
        "- Provider keys stay server-side; never print or ask for keys.\n"
        "- Prefer the project's pinned engine version over a playbook baseline.\n"
        "- Do not invent assets. Refer to existing DEX assets, casting, or an explicit gap.\n\n"
        f"Target engine: {engine or 'unknown'}. Write concrete, testable decisions with "
        "numbers where possible. Keep the brief under 900 words.\n\n"
        "Return Markdown with exactly these sections:\n"
        "# <Feature> design brief\n"
        "## Goal\n"
        "## Player experience\n"
        "## Mechanics and data\n"
        "## Content and level\n"
        "## Art, audio and UI\n"
        "## Technical plan\n"
        "## Acceptance tests\n"
        "## Risks and open gaps\n"
    )


def _user_prompt(query: str, summary: dict, routed: dict) -> str:
    return (
        "Project summary:\n```json\n"
        + json.dumps(summary, indent=2, ensure_ascii=False)
        + "\n```\n\nSelected game-development playbooks:\n"
        + (routed.get("context") or "(none)")
        + "\n\nDesign request:\n"
        + query.strip()
        + "\n"
    )


def _sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _brief_fields(feature: dict) -> dict:
    return {
        "design_note": str(feature.get("design_note") or ""),
        "design_brief_id": str(feature.get("design_brief_id") or ""),
        "design_brief_revision": feature.get("design_brief_revision"),
        "design_skills": sorted(str(item) for item in (feature.get("design_skills") or [])),
        "design_brief_source": str(feature.get("design_brief_source") or ""),
    }


def _brief_summary(feature: dict) -> dict:
    fields = _brief_fields(feature)
    return {
        "brief_id": fields["design_brief_id"] or None,
        "brief_revision": fields["design_brief_revision"],
        "skills": fields["design_skills"],
        "source": fields["design_brief_source"] or None,
        "design_note_chars": len(fields["design_note"]),
        "design_note_sha256": _sha(fields["design_note"])[:16],
    }


def brief_diff(blueprint_store, project_id: str,
               base_revision: int | None = None) -> dict:
    """Compare each feature's design brief with the last approved revision."""
    project = blueprint_store.get_project(project_id)
    current_revision = int(project.get("revision") or 0)
    revisions = blueprint_store.list_revisions(project_id)
    if base_revision is not None:
        base_row = next((row for row in revisions
                         if int(row.get("revision") or 0) == int(base_revision)), None)
        if base_row is None:
            raise KeyError(base_revision)
        if int(base_revision) > current_revision:
            raise ValueError("base revision is newer than the current revision")
        base_kind = "explicit"
    else:
        approved = [row for row in revisions
                    if row.get("status") == "approved"
                    and int(row.get("revision") or 0) < current_revision]
        base_row = max(approved, key=lambda row: int(row["revision"])) if approved else None
        base_kind = "last_approved" if base_row else "none"

    current_document = blueprint_store.get_revision(project_id, current_revision)
    base_document = (blueprint_store.get_revision(project_id, int(base_row["revision"]))
                     if base_row else None)
    current_features = [
        item for item in ((current_document.get("game") or {}).get("features") or [])
        if isinstance(item, dict)
    ]
    base_features = [
        item for item in (((base_document or {}).get("game") or {}).get("features") or [])
        if isinstance(item, dict)
    ]
    base_by_id = {item.get("id"): item for item in base_features}

    items: list[dict] = []
    summary = {"features": len(current_features), "changed": 0, "unchanged": 0,
               "added": 0, "removed": 0, "missing_brief": 0, "approved_features": 0}
    for feature in current_features:
        fid = feature.get("id")
        status = str(feature.get("status") or "")
        if status in blueprint.APPROVED_FEATURE_STATUSES:
            summary["approved_features"] += 1
        base_feature = base_by_id.get(fid)
        current_fields = _brief_fields(feature)
        base_fields = _brief_fields(base_feature) if base_feature else None
        changed_fields = ([field for field in current_fields
                           if not base_fields or current_fields[field] != base_fields.get(field)])
        has_brief = bool(current_fields["design_brief_id"] and current_fields["design_skills"])
        missing_brief = status in blueprint.APPROVED_FEATURE_STATUSES and not has_brief
        if missing_brief:
            summary["missing_brief"] += 1
        if base_feature is None:
            change = "added"
            summary["added"] += 1
        elif changed_fields:
            change = "changed"
            summary["changed"] += 1
        else:
            change = "unchanged"
            summary["unchanged"] += 1
        items.append({
            "feature_id": fid,
            "name": feature.get("name"),
            "status": status,
            "change": change,
            "changed_fields": changed_fields,
            "brief_status": ("missing" if missing_brief
                             else "present" if has_brief else "not_required"),
            "current": {**_brief_summary(feature), "fields": current_fields},
            "base": {**_brief_summary(base_feature), "fields": base_fields}
                    if base_feature else None,
        })

    current_ids = {item.get("id") for item in current_features}
    for base_feature in base_features:
        if base_feature.get("id") in current_ids:
            continue
        summary["removed"] += 1
        items.append({
            "feature_id": base_feature.get("id"),
            "name": base_feature.get("name"),
            "status": base_feature.get("status"),
            "change": "removed",
            "changed_fields": [],
            "brief_status": "removed",
            "current": None,
            "base": {**_brief_summary(base_feature),
                     "fields": _brief_fields(base_feature)},
        })

    order = {"changed": 0, "added": 1, "missing": 2, "removed": 3, "unchanged": 4}
    items.sort(key=lambda item: (order.get(
        "missing" if item["brief_status"] == "missing" else item["change"], 5),
        str(item["feature_id"])))
    return {
        "schema": "cinti-dex.design-brief-diff/1",
        "project_id": project_id,
        "current_revision": current_revision,
        "current_status": project.get("revision_status"),
        "base_revision": int(base_row["revision"]) if base_row else None,
        "base_kind": base_kind,
        "base_approved_at": base_row.get("approved_at") if base_row else None,
        "base_approved_by": base_row.get("approved_by") if base_row else None,
        "summary": summary,
        "features": items,
        "generated_at": _utcnow(),
    }


def status(blueprint_store, provider_store, project_id: str) -> dict:
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    route = provider_store.resolve_route(ROLE, document)
    budget = (document.get("production") or {}).get("budget") or {}
    return {
        "role": ROLE,
        "provider": route["provider"] or "",
        "model": route["model"],
        "mode": route["mode"],
        "configured": route["configured"],
        "paid_jobs_enabled": budget.get("paid_jobs_enabled") is True,
        "category": CATEGORY,
        "max_tokens_default": DEFAULT_MAX_TOKENS,
    }


def generate(blueprint_store, provider_store, project_id: str, query: str, *,
             role: str = ROLE, max_tokens: int = DEFAULT_MAX_TOKENS,
             limit: int = 4, estimated_cost: float = 0.0,
             brief_store: "DesignBriefStore | None" = None) -> dict:
    query = (query or "").strip()
    if not query:
        raise DesignBriefError("query is required")
    max_tokens = max(200, min(MAX_TOKENS_LIMIT, int(max_tokens or DEFAULT_MAX_TOKENS)))
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    revision = int(project.get("revision") or document.get("revision") or 0)
    project_dir = Path(project["directory"])
    engine = str(((document.get("engine") or {}).get("name")) or "").lower() or None

    routed = skills.route(
        query,
        project_dir=project_dir,
        engine=engine,
        limit=limit,
        include_context=True,
        max_context_chars=20000,
    )
    summary = _project_summary(document)
    system = _system_prompt(routed.get("engine") or engine or "unknown")
    user = _user_prompt(query, summary, routed)
    prompt_chars = len(system) + len(user)

    route = provider_store.resolve_route(role, document)
    mode = route["mode"]
    if mode == "paid" and estimated_cost <= 0:
        raise DesignBriefError(
            "the designer route is paid; pass estimated_cost > 0 so the budget ledger "
            "can reserve the job"
        )
    provider_name = route["provider"] or ""
    model_name = route["model"]
    if provider_name and not route["configured"]:
        raise providers.ProviderError(f"{provider_name} key is not configured")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    job_id = f"design-{_slug(project_id)}-{stamp}"
    reservation = None
    if provider_store:
        reservation = provider_store.reserve(
            document, project_id=project_id, job_id=job_id, role=role,
            category=CATEGORY, estimated_cost=max(0.0, float(estimated_cost or 0.0)),
            note=f"design brief: {query[:120]}",
            provider_override=provider_name or None,
            model_override=model_name or None,
        )

    try:
        completion = provider_store.complete(
            role,
            [{"role": "system", "content": system},
             {"role": "user", "content": user}],
            max_tokens=max_tokens,
            temperature=0.4,
            provider=provider_name,
            model=model_name,
        )
    except Exception:
        if reservation is not None:
            try:
                provider_store.settle(project_id, job_id, 0.0, status="failed",
                                      note="provider call failed")
            except Exception:  # noqa: BLE001
                pass
        raise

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
                              note=f"design brief: {query[:120]}")

    store = brief_store or DesignBriefStore()
    record = store.create(
        project_id=project_id,
        revision=revision,
        query=query,
        skill_ids=routed.get("selected") or [],
        provider=completion.get("provider"),
        model=completion.get("model"),
        brief_md=completion["text"],
        prompt_chars=prompt_chars,
        context_chars=len(routed.get("context") or ""),
        usage=usage,
        cost_usd=actual_cost,
    )
    return {
        **record,
        "schema": SCHEMA,
        "engine": routed.get("engine"),
        "engine_source": routed.get("engine_source"),
        "skills": routed.get("skills"),
        "source": routed.get("source"),
        "budget": reservation.get("decision") if reservation else None,
        "job_id": job_id if reservation else None,
    }


class DesignBriefStore:
    def __init__(self, db_path: str | Path | None = None):
        self.db_path = db_path
        database.init_game_tables(db_path)

    def _conn(self):
        return database.get_conn(self.db_path)

    def create(self, *, project_id: str, revision: int, query: str,
               skill_ids: list[str], provider: str | None, model: str | None,
               brief_md: str, prompt_chars: int, context_chars: int,
               usage: dict, cost_usd: float) -> dict:
        brief_id = f"DBR-{_slug(project_id)}-{revision}-{uuid.uuid4().hex[:8]}"
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO design_briefs
                   (id, project_id, revision, query, skill_ids_json, provider, model,
                    brief_md, prompt_chars, context_chars, usage_json, cost_usd, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (brief_id, project_id, revision, query, json.dumps(skill_ids),
                 provider, model, brief_md, prompt_chars, context_chars,
                 json.dumps(usage), float(cost_usd or 0), now),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get(project_id, brief_id)

    def list(self, project_id: str, revision: int | None = None,
             limit: int = 20) -> list[dict]:
        conn = self._conn()
        try:
            if revision is None:
                rows = conn.execute(
                    """SELECT id, project_id, revision, query, skill_ids_json, provider,
                              model, prompt_chars, context_chars, cost_usd, created_at
                       FROM design_briefs WHERE project_id = ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (project_id, max(1, min(100, int(limit)))),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT id, project_id, revision, query, skill_ids_json, provider,
                              model, prompt_chars, context_chars, cost_usd, created_at
                       FROM design_briefs WHERE project_id = ? AND revision = ?
                       ORDER BY created_at DESC LIMIT ?""",
                    (project_id, int(revision), max(1, min(100, int(limit)))),
                ).fetchall()
        finally:
            conn.close()
        out = []
        for row in rows:
            item = dict(row)
            item["skill_ids"] = json.loads(item.pop("skill_ids_json") or "[]")
            out.append(item)
        return out

    def get(self, project_id: str, brief_id: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM design_briefs WHERE project_id = ? AND id = ?",
                (project_id, brief_id),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            raise KeyError(brief_id)
        item = dict(row)
        item["skill_ids"] = json.loads(item.pop("skill_ids_json") or "[]")
        item["usage"] = json.loads(item.pop("usage_json") or "{}")
        return item

    def latest(self, project_id: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT id FROM design_briefs WHERE project_id = ?
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id,),
            ).fetchone()
        finally:
            conn.close()
        return self.get(project_id, row["id"]) if row else None