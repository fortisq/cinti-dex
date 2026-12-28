"""Unreal fresh-workspace clean-build verification.

Creates a brand-new project workspace with no Unreal intermediate data, DDC,
cooked content, or prior builds, runs the Unreal adapter generate/import/build/
smoke pipeline, and records artifact plus runtime evidence for RG-015.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import shutil
import socket
import sys
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import blueprint
import unreal_adapter
import smoke_contract

SCHEMA = "cinti-dex.unreal-clean-build/1"
TARGETS = {"windows"}


class UnrealCleanError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util
import packaging

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def _inspect_artifact(path: Path, target: str) -> dict:
    return packaging.inspect_zip(path, target)


def _record_dir(project_dir: Path) -> Path:
    return project_dir / "clean-builds" / "unreal"


def latest_record(project_dir: str | Path, target: str | None = None) -> dict | None:
    folder = _record_dir(Path(project_dir))
    if target:
        path = folder / f"latest-{target}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        fallback = folder / "latest.json"
        if not fallback.exists():
            return None
        try:
            record = json.loads(fallback.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return record if record.get("target") == target else None
    path = folder / "latest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def latest_by_target(project_dir: str | Path) -> dict[str, dict]:
    folder = _record_dir(Path(project_dir))
    records: dict[str, dict] = {}
    if not folder.exists():
        return records
    for path in folder.glob("latest-*.json"):
        target = path.stem.replace("latest-", "", 1)
        try:
            records[target] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
    return records


def _environment(adapter, engine, engine_version, blender, blender_version) -> dict:
    disk = shutil.disk_usage(tempfile.gettempdir())
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "hostname": socket.gethostname(),
        "temp_dir": tempfile.gettempdir(),
        "disk_free_bytes": disk.free,
        "engine_path": str(engine) if engine else None,
        "engine_version": engine_version,
        "blender_path": str(blender) if blender else None,
        "blender_version": blender_version,
        "env": {
            key: os.environ.get(key)
            for key in ("UNREAL_ENGINE", "UE_ROOT", "BLENDER_PATH",
                        "DEX_PROJECTS_ROOT", "DEX_DB_PATH", "DEX_CLEAN_ROOT")
            if os.environ.get(key)
        },
    }


def verify(blueprint_store, project_id: str, target: str = "windows", *,
           adapter_factory=None, workspace_root=None, keep: bool = False,
           timeout: int = 7200) -> dict:
    target = (target or "windows").lower()
    if target not in TARGETS:
        raise UnrealCleanError(f"unsupported Unreal clean-build target: {target}")
    original = blueprint_store.get_project(project_id)
    document = copy.deepcopy(original["blueprint"])
    document["revision"] = 1
    document["parent_revision"] = None
    document["status"] = "draft"
    document["approved_at"] = None
    document["approved_by"] = None
    original_dir = Path(original["directory"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    root = Path(workspace_root or os.environ.get("DEX_CLEAN_ROOT")
                or (Path("C:/dx-clean") if os.name == "nt" else tempfile.gettempdir()))
    workspace = root / f"u{stamp}"
    workspace.mkdir(parents=True, exist_ok=True)
    evidence_dir = _record_dir(original_dir) / stamp
    evidence_dir.mkdir(parents=True, exist_ok=True)
    started_at = _utcnow()
    started = time.time()
    clean_store = blueprint.BlueprintStore(
        root=workspace / "p", db_path=workspace / "clean.db"
    )
    clean_project = clean_store.create_project("Dex", copy.deepcopy(document))
    clean_dir = Path(clean_project["directory"])
    pre_existing = {
        "unreal_project": (clean_dir / "Unreal").exists(),
        "intermediate": (clean_dir / "Unreal" / "Intermediate").exists(),
        "saved": (clean_dir / "Unreal" / "Saved").exists(),
        "builds": (clean_dir / "Unreal" / "Builds").exists(),
        "import_sources": (clean_dir / "Unreal" / "ImportSources").exists(),
    }
    adapter = adapter_factory() if adapter_factory else unreal_adapter.UnrealAdapter(timeout=timeout)
    engine, engine_version = adapter.detect_engine()
    try:
        blender, blender_version = adapter.normaliser.detect_blender()
    except Exception:  # noqa: BLE001
        blender, blender_version = None, None
    environment = _environment(adapter, engine, engine_version, blender, blender_version)
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "source_project_id": project_id,
        "clean_project_id": clean_project["id"],
        "target": target,
        "ok": False,
        "started_at": started_at,
        "finished_at": None,
        "duration_seconds": None,
        "workspace": str(workspace),
        "workspace_kept": keep,
        "pre_existing": pre_existing,
        "clean_start": not any(pre_existing.values()),
        "environment": environment,
        "artifact": None,
        "build": None,
        "smoke": None,
        "error": "",
        "evidence_dir": str(evidence_dir),
    }
    try:
        result = adapter.build(clean_store, clean_project["id"], target=target)
        artifact = Path(result["artifact_path"])
        inspection = _inspect_artifact(artifact, target)
        copied = evidence_dir / artifact.name
        shutil.copy2(artifact, copied)
        log_path = Path(result.get("log_path") or "")
        if log_path.exists():
            shutil.copy2(log_path, evidence_dir / log_path.name)
        status_path = clean_dir / "unreal-adapter.json"
        if status_path.exists():
            shutil.copy2(status_path, evidence_dir / "unreal-adapter.json")
        smoke = adapter.smoke(clean_store, clean_project["id"], target=target)
        import_result = result.get("import") or {}
        report = smoke.get("report") or {}
        ok = bool(
            result.get("ok")
            and inspection.get("exists")
            and inspection.get("has_executable")
            and smoke.get("ok")
            and smoke_contract.core_ok(report)
            and int(import_result.get("counts", {}).get("models") or 0) > 0
            and int(report.get("animation_clips") or 0) > 0
            and int(report.get("animated_rigs") or 0) > 0
            and int(report.get("retargeted_animations") or 0) > 0
        )
        record.update({
            "ok": ok,
            "artifact": {
                "source_path": str(artifact),
                "path": str(copied),
                "filename": artifact.name,
                "bytes": copied.stat().st_size,
                "sha256": _sha256(copied),
                "inspection": inspection,
            },
            "build": {
                "target": result.get("target"),
                "artifact_bytes": result.get("artifact_bytes"),
                "artifact_sha256": result.get("artifact_sha256"),
                "imported_models": (import_result.get("counts") or {}).get("models"),
                "imported_textures": (import_result.get("counts") or {}).get("textures"),
                "imported_animations": (import_result.get("counts") or {}).get("animations"),
                "template_kind": result.get("template_kind"),
                "duration_seconds": result.get("duration_seconds"),
                "warnings": result.get("warnings") or [],
            },
            "smoke": {
                "ok": smoke.get("ok"),
                "exit_code": smoke.get("exit_code"),
                "report": report,
            },
        })
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        payload = json.dumps(record, indent=2) + "\n"
        (evidence_dir / "clean-build.json").write_text(payload, encoding="utf-8")
        folder = _record_dir(original_dir)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"latest-{target}.json").write_text(payload, encoding="utf-8")
        (folder / "latest.json").write_text(payload, encoding="utf-8")
        if not keep:
            shutil.rmtree(workspace, ignore_errors=True)
    if not record["ok"]:
        raise UnrealCleanError(record.get("error") or "Unreal clean build failed")
    return record
