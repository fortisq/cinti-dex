"""Guided Create G4: approved build actions from the chat.

Build actions are the existing DEX engine-adapter calls. The chat only prepares
explicit approval cards; a second, approved request runs one action and appends
the result. Nothing runs from Plan mode.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import coder
import guided_create
import engine_catalog

SCHEMA = "cinti-dex.guided-build/1"
ACTIONS = ("audit", "generate", "import", "code", "build", "smoke", "screenshot", "evidence")
LABELS = {
    "audit": "Run completeness audit",
    "generate": "Generate engine source",
    "import": "Import and normalise DEX assets",
    "code": "Write the game code",
    "build": "Build the packaged artifact",
    "smoke": "Run the packaged smoke test",
    "screenshot": "Capture a headless screenshot",
    "evidence": "Collect build evidence",
}


class BuildGateError(ValueError):
    pass


from dex_util import utcnow as _utcnow

def _project_store():
    from game_api import get_store

    return get_store()


def _adapter(engine: str, store):
    from game_api import (get_bevy_adapter, get_godot_adapter,
                          get_unreal_adapter, get_unity_adapter)
    return {
        "godot": get_godot_adapter,
        "unity": get_unity_adapter,
        "unreal": get_unreal_adapter,
        "bevy": get_bevy_adapter,
    }[engine]()


def _artifact_smoke():
    from game_api import get_artifact_smoke_runner

    return get_artifact_smoke_runner()


def _provider_store():
    from game_api import get_provider_store

    return get_provider_store()


def coder_route(provider_store=None) -> dict | None:
    """Who writes the code, for the approval card; None when unreadable."""
    try:
        return coder.route(provider_store or _provider_store())
    except Exception:  # noqa: BLE001 - the card still works without it
        return None


def gate(session: dict, *, project_store=None) -> tuple[dict, dict]:
    if str(session.get("mode") or "plan") != "build":
        raise BuildGateError("switch to Build mode first")
    if not session.get("project_id"):
        raise BuildGateError("create the project before building")
    plan = session.get("plan")
    if not plan:
        raise BuildGateError("resolve the Plan Room plan first")
    if not session.get("plan_approved"):
        raise BuildGateError("approve the plan before building")
    capability = plan.get("capability_plan") or {}
    if capability.get("status") != "ready" or plan.get("gaps"):
        gaps = ", ".join(str(item.get("capability_id"))
                         for item in plan.get("gaps") or [])
        raise BuildGateError(
            "the plan has blocking capability gaps"
            + (f": {gaps}" if gaps else ""))
    store = project_store or _project_store()
    project = store.get_project(session["project_id"])
    engine = str(project.get("engine")
                 or ((project.get("blueprint") or {}).get("engine") or {}).get("name")
                 or "").lower()
    if engine not in engine_catalog.ENGINES:
        raise BuildGateError(f"unsupported project engine: {engine or 'unknown'}")
    return project, plan


def actions_for(project: dict) -> list[dict]:
    engine = str(project.get("engine") or "").lower()
    actions = []
    for action in ACTIONS:
        if action == "import" and engine == "unity":
            continue
        if action == "code" and engine not in coder.ENGINES:
            continue
        actions.append({"action": action, "label": LABELS[action]})
    return actions


def prepare_build(session: dict, *, target: str = "windows",
                  project_store=None, provider_store=None) -> dict:
    project, _plan = gate(session, project_store=project_store)
    engine = str(project.get("engine") or "").lower()
    target = (target or "windows").lower()
    prepared = set(session.get("build_prepared") or [])
    if not prepared:
        session["messages"].append(guided_create.new_message(
            "assistant",
            f"Build gate open for {project.get('id')} ({engine}, {target}). "
            f"Each action below is a separate approval. Building is $0.00 on the "
            f"local engine toolchain; only writing code can use a paid model.",
            kind="text",
            payload={"project_id": project.get("id"), "engine": engine,
                     "target": target, "cost_usd": 0.0},
        ))
    for item in actions_for(project):
        action = item["action"]
        decision_id = f"build:{action}"
        if decision_id in prepared:
            continue
        prepared.add(decision_id)
        price = "Estimated cost: $0.00."
        if action == "code":
            who = coder_route(provider_store)
            price = (f"Coder: {who['provider']} / {who['model']}; {who['cost']}. It gets up "
                     f"to {coder.MAX_ATTEMPTS} tries; DEX runs the game to check each one."
                     if who else "Coder: the one chosen in Studio settings.")
        session["messages"].append(guided_create.new_message(
            "assistant",
            f"Approve {item['label']} for {project.get('id')} ({engine}, {target})? "
            f"Gate: plan approved; assembly ready. {price}",
            kind="decision",
            options=["Approve & run", "Cancel"],
            decision_id=decision_id,
            payload={"action": action, "project_id": project.get("id"),
                     "engine": engine, "target": target,
                     "cost_usd": None if action == "code" else 0.0,
                     "gate": "ready"},
        ))
    session["build_prepared"] = sorted(prepared)
    session["build_target"] = target
    guided_create.record_checkpoint(session, "build prepared")
    return session


def _adapter_result(action: str, project: dict, adapter: Any,
                    target: str, *, project_store=None,
                    artifact_smoke=None) -> dict:
    store = project_store or _project_store()
    if action == "generate":
        return adapter.generate(store, project["id"])
    if action == "import":
        return adapter.import_assets(store, project["id"])
    if action == "build":
        return adapter.build(store, project["id"], target=target)
    if action == "smoke":
        if hasattr(adapter, "smoke"):
            return adapter.smoke(store, project["id"])
        runner = artifact_smoke or _artifact_smoke()
        return runner(project["directory"], target)
    if action == "screenshot":
        return adapter.screenshot(store, project["id"])
    raise BuildGateError(f"unsupported build action: {action}")


def _compact(action: str, result: Any) -> dict:
    if not isinstance(result, dict):
        return {"ok": True, "result": str(result)[:1000]}
    keep = ("ok", "status", "project_id", "engine", "target", "path", "artifact",
            "artifact_path", "artifact_bytes", "artifact_sha256",
            "build_path", "bytes", "sha256", "executable_path", "log_path",
            "screenshot", "screenshot_path", "returncode", "duration_seconds",
            "video", "still", "steps", "renderer", "message", "skipped",
            "import", "imported_models", "warnings",
            "provider", "model", "mode", "cost_usd", "proof", "files", "tries",
            "evidence_path")
    compact = {key: result.get(key) for key in keep if key in result}
    if not compact:
        compact = {"ok": bool(result.get("ok", True))}
    return compact


def run_action(session: dict, action: str, *, target: str = "windows",
               approved: bool = False, project_store=None, adapter=None,
               artifact_smoke=None, instructions: str = "",
               provider_store=None) -> dict:
    if not approved:
        raise BuildGateError("explicit approval is required for every build action")
    action = (action or "").strip().lower()
    if action not in ACTIONS:
        raise BuildGateError(f"unknown build action: {action}")
    project, plan = gate(session, project_store=project_store)
    target = (target or session.get("build_target") or "windows").lower()
    engine = str(project.get("engine") or "").lower()
    entry = {
        "id": "BUILD-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"),
        "action": action,
        "status": "running",
        "target": target,
        "engine": engine,
        "started_at": _utcnow(),
    }
    session.setdefault("build_actions", []).append(entry)
    session["messages"].append(guided_create.new_message(
        "user", f"Approved build action: {action}."
        + (f" Task: {instructions.strip()}" if instructions.strip() else ""),
        kind="decision"))
    try:
        if action == "audit":
            revision = int(project.get("revision") or 1)
            result = (project_store or _project_store()).run_audit(
                project["id"], revision)
        elif action == "evidence":
            project_dir = Path(project["directory"])
            status_path = project_dir / f"{engine}-adapter.json"
            status = {}
            if status_path.is_file():
                try:
                    status = json.loads(status_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    status = {}
            build = status.get("last_build") or {}
            screenshots = sorted((project_dir / "screenshots").glob("*.png"),
                                 key=lambda path: path.stat().st_mtime)
            result = {
                "ok": True,
                "project_id": project["id"],
                "engine": engine,
                "plan_id": (plan or {}).get("id"),
                "artifact_path": build.get("artifact_path"),
                "artifact_bytes": build.get("artifact_bytes"),
                "artifact_sha256": build.get("artifact_sha256"),
                "executable_path": build.get("executable_path"),
                "log_path": build.get("log_path"),
                "screenshot_path": str(screenshots[-1]) if screenshots else None,
                "imported_models": status.get("imported_models"),
                "warnings": status.get("warnings") or [],
            }
        elif action == "code":
            store = project_store or _project_store()
            result = coder.run(
                store, project["id"], adapter=adapter or _adapter(engine, store),
                provider_store=provider_store or _provider_store(),
                instructions=instructions)
            result["tries"] = len(result["attempts"])
        else:
            chosen = adapter or _adapter(engine, project_store)
            result = _adapter_result(
                action, project, chosen, target,
                project_store=project_store or _project_store(),
                artifact_smoke=artifact_smoke)
        compact = _compact(action, result)
        ok = bool(compact.get("ok", True))
        entry["status"] = "completed" if ok else "failed"
        entry["result"] = compact
        entry["finished_at"] = _utcnow()
        text = f"Build action {action} {'completed' if ok else 'failed'} for {project['id']}."
        if action == "code" and ok:
            changed = [f["path"] for f in compact["files"] if f["changed"]]
            text = (f"{compact['model']} wrote {', '.join(changed) or 'no changes'} "
                    f"(try {compact['tries']} of {coder.MAX_ATTEMPTS}). "
                    f"Checked: {compact['proof']}. "
                    + ("Used your Claude plan." if compact["mode"] == "subscription"
                       else f"Cost: ${compact['cost_usd']:.4f}."))
        if compact.get("bytes"):
            text += f" {compact['bytes']} B."
        if compact.get("sha256"):
            text += f" SHA-256 {compact['sha256'][:16]}."
        session["messages"].append(guided_create.new_message(
            "assistant", text,
            kind="build" if ok else "notice",
            payload={"action": action, "status": entry["status"],
                     "project_id": project["id"], "target": target,
                     "result": compact},
        ))
        guided_create.record_checkpoint(session, f"build:{action}")
        return session
    except Exception as exc:  # noqa: BLE001
        entry["status"] = "failed"
        entry["error"] = str(exc)[:2000]
        entry["finished_at"] = _utcnow()
        session["messages"].append(guided_create.new_message(
            "assistant",
            f"Build action {action} failed: {str(exc)[:800]}",
            kind="notice",
            payload={"action": action, "status": "failed",
                     "project_id": project["id"], "error": str(exc)[:1200]},
        ))
        guided_create.record_checkpoint(session, f"build:{action}:failed")
        return session


def summary(session: dict) -> dict:
    actions = session.get("build_actions") or []
    plan = session.get("plan") or {}
    return {
        "schema": SCHEMA,
        "project_id": session.get("project_id"),
        "plan_id": plan.get("id"),
        "plan_approved": bool(session.get("plan_approved")),
        "assembly_status": (plan.get("capability_plan") or {}).get("status"),
        "actions": actions,
        "count": len(actions),
        "completed": len([item for item in actions
                          if item.get("status") == "completed"]),
    }