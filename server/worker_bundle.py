"""Project/DB bundle transfer for remote harness workers.

The API snapshots the project (source + the queued run) and its SQLite database,
then streams a gzip tar to a worker. The worker executes against the bundle and
uploads the completed run directory back to the API.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from pathlib import Path

import config
import database
import dex_util
import harness

SCHEMA = "cinti-dex.worker-bundle/1"
IGNORE = (
    "Library", "Builds", "Temp", "obj", "bin", "target", ".git", "cache",
    "releases", "reports", "clean-builds", "wsl-clean", "docker-clean",
    "artifact-smoke", "wsl-unity-build", "live-tests", "Logs", "harness",
)


class WorkerBundleError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def _copy_project(source: Path, destination: Path, run_id: str) -> None:
    shutil.copytree(
        source, destination,
        ignore=shutil.ignore_patterns(*IGNORE),
        dirs_exist_ok=True,
    )
    run_source = source / "harness" / "runs" / run_id
    if not run_source.exists():
        raise WorkerBundleError(f"run directory not found: {run_source}")
    shutil.copytree(
        run_source, destination / "harness" / "runs" / run_id,
        ignore=shutil.ignore_patterns(".worker.lock"),
        dirs_exist_ok=True,
    )


def _rewrite_paths(connection: sqlite3.Connection, project_id: str,
                   project_dir: Path) -> None:
    connection.execute(
        "UPDATE game_projects SET directory = ? WHERE id = ?",
        (str(project_dir), project_id),
    )
    for table, folder in (("blueprint_revisions", "revisions"),
                          ("completeness_audits", "audits")):
        rows = connection.execute(
            f"SELECT rowid, path FROM {table} WHERE project_id = ?",
            (project_id,),
        ).fetchall()
        for rowid, path in rows:
            filename = Path(str(path).replace("\\", "/")).name
            connection.execute(
                f"UPDATE {table} SET path = ? WHERE rowid = ?",
                (str(project_dir / folder / filename), rowid),
            )


def _backup_database(source_db: Path, destination: Path, project_id: str,
                     project_dir: Path) -> None:
    source = sqlite3.connect(str(source_db))
    target = sqlite3.connect(str(destination))
    try:
        source.backup(target)
        _rewrite_paths(target, project_id, project_dir)
        # Remote workers do not need provider secrets or the spend ledger.
        for table in ("provider_registry", "provider_routes", "spend_ledger"):
            target.execute(f"DELETE FROM {table}")
        target.commit()
    finally:
        target.close()
        source.close()


def build_bundle_bytes(store, job: dict) -> bytes:
    """Return a gzip tar containing projects/, store.db, and bundle.json."""
    project_id = job["project_id"]
    run_id = job["run_id"]
    project = store.get_project(project_id)
    project_dir = Path(project["directory"])
    db_path = Path(store.db_path or config.DB_PATH)
    work = Path(tempfile.mkdtemp(prefix="dex-bundle-"))
    try:
        bundled_project = work / "projects" / project_id
        _copy_project(project_dir, bundled_project, run_id)
        _backup_database(db_path, work / "store.db", project_id, bundled_project)
        manifest = {
            "schema": SCHEMA,
            "job_id": job["job_id"],
            "project_id": project_id,
            "run_id": run_id,
            "project_dir": str(bundled_project),
            "source_project_dir": str(project_dir),
            "lease_owner": job.get("lease_owner"),
        }
        (work / "bundle.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:gz") as archive:
            for name in ("bundle.json", "store.db", "projects"):
                archive.add(work / name, arcname=name)
        data = output.getvalue()
        if not data:
            raise WorkerBundleError("bundle archive is empty")
        return data
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _safe_extract(archive: tarfile.TarFile, destination: Path) -> None:
    destination = destination.resolve()
    for member in archive.getmembers():
        target = (destination / member.name).resolve()
        if target != destination and destination not in target.parents:
            raise WorkerBundleError(f"unsafe bundle member: {member.name}")
        if member.issym() or member.islnk():
            raise WorkerBundleError(f"links are not allowed: {member.name}")
    archive.extractall(destination, filter="data")


def extract_bundle(data: bytes, destination: str | Path) -> dict:
    """Extract a bundle and rewrite the project directory for this worker."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        _safe_extract(archive, destination)
    manifest_path = destination / "bundle.json"
    db_path = destination / "store.db"
    if not manifest_path.exists() or not db_path.exists():
        raise WorkerBundleError("bundle is missing bundle.json or store.db")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    project_dir = destination / "projects" / manifest["project_id"]
    if not project_dir.exists():
        raise WorkerBundleError("bundle is missing its project directory")
    connection = sqlite3.connect(str(db_path))
    try:
        _rewrite_paths(connection, manifest["project_id"], project_dir)
        connection.commit()
    finally:
        connection.close()
    return {
        "root": destination,
        "projects": destination / "projects",
        "db": db_path,
        "project_dir": project_dir,
        "manifest": manifest,
    }


def _project_file(project_dir: Path, value) -> tuple[Path, str] | None:
    if isinstance(value, dict):
        value = value.get("path") or value.get("screenshot_path")
    if not value:
        return None
    path = Path(str(value))
    if not path.is_file():
        return None
    try:
        relative = path.resolve().relative_to(project_dir.resolve())
    except ValueError:
        return None
    return path, relative.as_posix()


def collect_run_result(project_dir: str | Path, run_id: str) -> bytes:
    """Return a gzip tar of the run directory plus generated project files."""
    project = Path(project_dir)
    run_dir = project / "harness" / "runs" / run_id
    if not run_dir.exists():
        raise WorkerBundleError(f"run directory not found: {run_dir}")
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    entries = []
    seen = set()
    for key in ("artifacts", "screenshots"):
        for value in record.get(key) or []:
            found = _project_file(project, value)
            if found is None:
                continue
            path, relative = found
            if relative in seen:
                continue
            seen.add(relative)
            entries.append({"path": str(path), "rel": relative})
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        archive.add(run_dir, arcname="run",
                    filter=lambda item: None if item.name.endswith(".worker.lock")
                    else item)
        for entry in entries:
            archive.add(project / entry["rel"],
                        arcname="artifacts/" + entry["rel"])
        manifest = {"schema": "cinti-dex.worker-result/1",
                    "run_id": run_id, "artifacts": entries}
        data = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
        info = tarfile.TarInfo("result-manifest.json")
        info.size = len(data)
        info.mtime = 0
        archive.addfile(info, io.BytesIO(data))
    return output.getvalue()


def import_run_result(project_dir: str | Path, project_id: str, run_id: str,
                      data: bytes) -> dict:
    """Replace the API's run directory with a worker-uploaded result."""
    destination = Path(project_dir)
    target = destination / "harness" / "runs" / run_id
    work = Path(tempfile.mkdtemp(prefix="dex-result-"))
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            _safe_extract(archive, work)
        uploaded = work / "run"
        manifest = uploaded / "run.json"
        if not manifest.exists():
            raise WorkerBundleError("result is missing run/run.json")
        record = json.loads(manifest.read_text(encoding="utf-8"))
        if record.get("run_id") != run_id or record.get("project_id") != project_id:
            raise WorkerBundleError("result run/project id does not match the job")
        result_manifest = work / "result-manifest.json"
        entries = []
        if result_manifest.exists():
            entries = json.loads(result_manifest.read_text(encoding="utf-8")).get("artifacts") or []
        replacements = {}
        for entry in entries:
            relative = Path(str(entry.get("rel") or ""))
            if relative.is_absolute() or ".." in relative.parts:
                raise WorkerBundleError("result artifact path escapes the project")
            source = work / "artifacts" / relative
            if not source.is_file():
                continue
            target_file = destination / relative
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target_file)
            replacements[str(entry.get("path"))] = str(target_file)
        temporary = target.with_name(target.name + ".incoming")
        if temporary.exists():
            shutil.rmtree(temporary)
        shutil.copytree(uploaded, temporary)
        if target.exists():
            shutil.rmtree(target)
        temporary.replace(target)
        record_path = target / "run.json"
        final = json.loads(record_path.read_text(encoding="utf-8"))
        def rewrite(node):
            if isinstance(node, dict):
                return {key: rewrite(value) for key, value in node.items()}
            if isinstance(node, list):
                return [rewrite(value) for value in node]
            if isinstance(node, str) and node in replacements:
                return replacements[node]
            return node
        final = rewrite(final)
        for value in replacements.values():
            if value not in (final.get("artifacts") or []):
                final.setdefault("artifacts", []).append(value)
        harness.save_run_record(target, final)
        return final
    finally:
        shutil.rmtree(work, ignore_errors=True)