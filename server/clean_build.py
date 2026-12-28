"""Clean-machine build verification.

Creates a fresh, isolated project workspace (no Library, Assets, Builds, or
ProjectSettings from an earlier build), runs the Unity generate/build pipeline,
records environment and artifact evidence, and copies the artifact + logs back
to the source project for the release gate.
"""

from __future__ import annotations

import copy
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
import unity_adapter

SCHEMA = "cinti-dex.clean-build/1"
TARGETS = {"windows", "webgl", "linux", "macos"}


class CleanBuildError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util
import packaging

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def inspect_artifact(path: Path, target: str) -> dict:
    return packaging.inspect_zip(path, target)


def latest_record(project_dir: str | Path, target: str | None = None) -> dict | None:
    folder = Path(project_dir) / "clean-builds"
    if target:
        path = folder / f"latest-{target}.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        fallback = folder / "latest.json"
        if fallback.exists():
            try:
                record = json.loads(fallback.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
            return record if record.get("target") == target else None
        return None
    path = folder / "latest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def latest_by_target(project_dir: str | Path) -> dict[str, dict]:
    folder = Path(project_dir) / "clean-builds"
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


def _environment(adapter, editor, editor_version, blender, blender_version) -> dict:
    disk = shutil.disk_usage(tempfile.gettempdir())
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "hostname": socket.gethostname(),
        "cwd": os.getcwd(),
        "temp_dir": tempfile.gettempdir(),
        "disk_free_bytes": disk.free,
        "editor_path": str(editor) if editor else None,
        "editor_version": editor_version,
        "blender_path": str(blender) if blender else None,
        "blender_version": blender_version,
        "env": {
            key: os.environ.get(key)
            for key in ("UNITY_EDITOR", "BLENDER_PATH", "DEX_PROJECTS_ROOT",
                        "DEX_DB_PATH", "DEX_CLEAN_ROOT")
            if os.environ.get(key)
        },
    }


def verify(blueprint_store, project_id: str, target: str = "windows", *,
           adapter_factory=None, workspace_root=None, keep: bool = False,
           timeout: int = 1800) -> dict:
    target = (target or "windows").lower()
    if target not in TARGETS:
        raise CleanBuildError(f"unsupported clean-build target: {target}")
    original = blueprint_store.get_project(project_id)
    document = copy.deepcopy(original["blueprint"])
    # A clean build imports the current document into a brand-new project, so
    # the revision lineage from the source project must not leak into it.
    document["revision"] = 1
    document["parent_revision"] = None
    document["status"] = "draft"
    document["approved_at"] = None
    document["approved_by"] = None
    original_dir = Path(original["directory"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    root = Path(workspace_root or os.environ.get("DEX_CLEAN_ROOT") or tempfile.gettempdir())
    workspace = root / f"dex-clean-{stamp}"
    workspace.mkdir(parents=True, exist_ok=True)
    evidence_dir = original_dir / "clean-builds" / stamp
    evidence_dir.mkdir(parents=True, exist_ok=True)
    started_at = _utcnow()
    started = time.time()
    clean_store = blueprint.BlueprintStore(
        root=workspace / "projects", db_path=workspace / "clean.db"
    )
    clean_project = clean_store.create_project(f"Clean Build {stamp}", copy.deepcopy(document))
    clean_dir = Path(clean_project["directory"])
    pre_existing = {
        "library": (clean_dir / "Library").exists(),
        "assets": (clean_dir / "Assets").exists(),
        "builds": (clean_dir / "Builds").exists(),
        "project_settings": (clean_dir / "ProjectSettings").exists(),
    }
    adapter = adapter_factory() if adapter_factory else unity_adapter.UnityAdapter(timeout=timeout)
    editor, editor_version = adapter.detect_editor()
    try:
        blender, blender_version = adapter.normaliser.detect_blender()
    except Exception:  # noqa: BLE001
        blender, blender_version = None, None
    environment = _environment(adapter, editor, editor_version, blender, blender_version)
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
        "error": "",
        "evidence_dir": str(evidence_dir),
    }
    try:
        result = adapter.build(clean_store, clean_project["id"], target=target)
        artifact = Path(result["artifact_path"])
        inspection = inspect_artifact(artifact, target)
        copied = evidence_dir / artifact.name
        shutil.copy2(artifact, copied)
        log_path = Path(result.get("log_path") or "")
        if log_path.exists():
            shutil.copy2(log_path, evidence_dir / log_path.name)
        status_path = clean_dir / "unity-adapter.json"
        if status_path.exists():
            shutil.copy2(status_path, evidence_dir / "unity-adapter.json")
        ok = bool(result.get("ok")) and inspection.get("exists") and (
            inspection.get("has_executable") or inspection.get("has_index")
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
                key: result.get(key)
                for key in ("target", "artifact_bytes", "artifact_sha256",
                            "log_path", "duration_seconds", "warnings")
            },
        })
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        (evidence_dir / "clean-build.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        latest_dir = original_dir / "clean-builds"
        latest_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(record, indent=2) + "\n"
        (latest_dir / f"latest-{target}.json").write_text(payload, encoding="utf-8")
        (latest_dir / "latest.json").write_text(payload, encoding="utf-8")
        if not keep:
            shutil.rmtree(workspace, ignore_errors=True)
    if not record["ok"]:
        raise CleanBuildError(record.get("error") or "clean build failed")
    return record