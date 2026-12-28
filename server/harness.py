"""
Cinti DEX - build harness launch.

The first harness slice runs an explicit, resumable step list against a
project. The Unity pilot uses:

    unity.generate -> unity.build

Each run is recorded under:

    projects/<project>/harness/runs/<run-id>/run.json
    projects/<project>/harness/runs/<run-id>/LOG.txt
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import redis_queue
from unity_adapter import UnityAdapter
from godot_adapter import GodotAdapter
from unreal_adapter import UnrealAdapter
from bevy_adapter import BevyAdapter
import artifact_smoke
import wsl_clean
import wsl_unity_build
import docker_clean
import godot_clean
import unreal_clean

DEFAULT_STEPS = ["unity.generate", "unity.build"]
KNOWN_STEPS = set(DEFAULT_STEPS) | {
    "unity.screenshot", "unity.build.webgl", "unity.webgl.smoke",
    "unity.build.linux", "unity.build.macos",
    "godot.generate", "godot.import", "godot.build", "godot.build.windows",
    "godot.build.linux", "godot.build.macos", "godot.build.web",
    "godot.smoke.windows", "godot.screenshot",
    "godot.clean.windows", "godot.clean.linux", "godot.clean.macos",
    "godot.clean.web",
    "unreal.generate", "unreal.import", "unreal.build", "unreal.build.windows",
    "unreal.smoke.windows", "unreal.screenshot", "unreal.clean.windows",
    "bevy.generate", "bevy.import", "bevy.build", "bevy.build.windows",
    "bevy.build.linux", "bevy.smoke.windows", "bevy.screenshot",
    "artifact.smoke.windows", "artifact.smoke.linux", "artifact.smoke.macos",
    "wsl.clean.linux", "unity.build.linux.guest", "docker.clean.linux",
    "queue.echo", "artifact.write", "godot.export.linux",
}
BACKGROUND_STATUSES = {"queued", "running", "paused", "success", "failed", "cancelled"}
LIVE_STATUSES = {"queued", "running"}


def godot_export_linux(project: dict, timeout: int = 900) -> dict:
    """Run the Godot headless editor to export a real Linux/X11 artifact."""
    root = Path(project["directory"])
    game_dir = root / "Godot" if (root / "Godot" / "project.godot").exists() else root
    if not (game_dir / "project.godot").exists():
        raise HarnessError("Godot project.godot was not found in the bundle")
    editor = os.environ.get("DEX_GODOT_EDITOR") or shutil.which("godot") or "/opt/godot/godot"
    if not Path(editor).is_file():
        raise HarnessError(f"Godot Linux editor not found: {editor}")
    log_path = game_dir / "godot-export-linux.log"
    environment = os.environ.copy()
    environment.setdefault("HOME", "/root")
    started = time.time()
    import_result = subprocess.run(
        [editor, "--headless", "--path", str(game_dir), "--import"],
        capture_output=True, text=True, timeout=timeout, env=environment)
    output = game_dir / "Builds" / "Linux" / "outpost-7.x86_64"
    output.parent.mkdir(parents=True, exist_ok=True)
    export_result = subprocess.run(
        [editor, "--headless", "--path", str(game_dir),
         "--export-release", "Linux/X11", str(output)],
        capture_output=True, text=True, timeout=timeout, env=environment)
    log_path.write_text((import_result.stdout or "") + (import_result.stderr or "")
                        + (export_result.stdout or "") + (export_result.stderr or ""),
                        encoding="utf-8", errors="replace")
    if export_result.returncode != 0 or not output.is_file():
        tail = "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
        raise HarnessError(
            f"Godot Linux export failed (exit {export_result.returncode}): {tail}")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    return {
        "ok": True,
        "engine": "godot",
        "platform": "linux",
        "editor": editor,
        "artifact_path": str(output),
        "artifact_bytes": output.stat().st_size,
        "artifact_sha256": digest,
        "duration_seconds": round(time.time() - started, 2),
        "log_path": str(log_path),
    }


def step_capabilities(steps: list[str]) -> list[str]:
    """Derive worker capabilities required by a harness step list."""
    capabilities = set()
    for step in steps:
        name = step.lower()
        if name == "artifact.write":
            capabilities.add("artifact")
        elif name.startswith("artifact.smoke"):
            capabilities.add("smoke")
        elif name.startswith("unity"):
            capabilities.add("unity")
        elif name.startswith("godot"):
            capabilities.add("godot")
        elif name.startswith("unreal"):
            capabilities.add("unreal")
        elif name.startswith("bevy"):
            capabilities.add("bevy")
        elif name == "queue.echo":
            capabilities.add("echo")
        elif name.startswith("wsl."):
            capabilities.add("wsl")
        elif name.startswith("docker."):
            capabilities.add("docker")
    return sorted(capabilities)


from dex_util import utcnow as _utcnow

def _refresh_progress(run: dict) -> None:
    steps = run.get("steps") or []
    total = len(steps)
    completed = sum(1 for step in steps if step.get("status") == "success")
    run["progress"] = {
        "completed": completed,
        "total": total,
        "percent": 100 if total and completed == total else (
            int(round(100 * completed / total)) if total else 0
        ),
        "failed": any(step.get("status") == "failed" for step in steps),
    }


def save_run_record(run_dir: Path, run: dict) -> dict:
    """One writer for run.json: preserves cancel state, retries Windows replace."""
    run["updated_at"] = _utcnow()
    _refresh_progress(run)
    path = Path(run_dir) / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            current = {}
        if current.get("cancel_requested"):
            for key in ("cancel_requested", "cancelled_at", "cancelled_by"):
                run[key] = current.get(key)
    payload = json.dumps(run, indent=2) + "\n"
    last_error: Exception | None = None
    for _ in range(50):
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            temporary.write_text(payload, encoding="utf-8")
            temporary.replace(path)
            return run
        except OSError as exc:
            last_error = exc
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            # Windows can reject the replace while a reader (the API or a
            # test poll) holds the file open; retry briefly like a journal.
            time.sleep(0.01)
    if last_error:
        raise last_error
    return run


def sweep_stale_workers(queue, lease_seconds: float) -> list:
    """One stale-heartbeat sweep shared by every autoscaler path."""
    stale = queue.stale_workers(stale_after_seconds=max(lease_seconds * 2, 60))
    for worker in stale:
        queue.stop_worker(worker["worker_id"], error="heartbeat stale")
    return stale


def local_queue_snapshot(runner, blueprint_store, *,
                         lease_seconds: float = 300.0) -> dict:
    """Recover expired leases, sweep stale heartbeats, snapshot active workers.

    Shared by the one-shot (``Harness.autoscale_queue``) and the continuous
    (``harness_autoscaler.QueueController``) local autoscalers, so both apply the
    same run-state-aware recovery and stale-worker policy.
    """
    queue = runner.queue(blueprint_store)
    recovered = runner.recover_expired_queue(blueprint_store)
    stale = sweep_stale_workers(queue, lease_seconds)
    active = queue.active_workers(stale_after_seconds=max(lease_seconds * 2, 60))
    return {"queue": queue, "recovered": recovered, "stale": stale,
            "active": active}


def spawn_local_worker(runner, worker_id: str):
    """Register one local worker through the runner's launcher seam."""
    return runner.queue_launcher(worker_id)


class HarnessError(ValueError):
    pass


class HarnessRunner:
    def __init__(self, adapter: UnityAdapter | None = None,
                 worker_launcher: Callable[[str, str], str] | None = None,
                 smoke_runner: Callable[..., dict] | None = None,
                 queue_launcher: Callable[[str], str] | None = None,
                 godot_adapter: GodotAdapter | None = None,
                 clean_runner: Callable[..., dict] | None = None,
                 unreal_adapter: UnrealAdapter | None = None,
                 unreal_clean_runner: Callable[..., dict] | None = None,
                 bevy_adapter: BevyAdapter | None = None):
        self.adapter = adapter or UnityAdapter()
        self.godot_adapter = godot_adapter or GodotAdapter()
        self.clean_runner = clean_runner or godot_clean.verify
        self.unreal_adapter = unreal_adapter or UnrealAdapter()
        self.unreal_clean_runner = unreal_clean_runner or unreal_clean.verify
        self.bevy_adapter = bevy_adapter or BevyAdapter()
        self.smoke_runner = smoke_runner or artifact_smoke.run
        self._controls: dict[tuple[str, str], dict] = {}
        self._controls_lock = threading.Lock()
        self.worker_launcher = worker_launcher or self._launch_worker_process
        self.queue_launcher = queue_launcher or self._launch_queue_worker

    def queue(self, blueprint_store) -> object:
        return redis_queue.create_queue(blueprint_store.db_path)

    def _launch_worker_process(self, project_id: str, run_id: str) -> str:
        command = [
            sys.executable,
            str(Path(__file__).resolve().parent / "harness_worker.py"),
            "--project-id", project_id,
            "--run-id", run_id,
        ]
        log_path = None
        try:
            # The worker resolves the store from the same environment as the API.
            log_path = Path(tempfile.gettempdir()) / f"dex-harness-worker-{run_id}.log"
        except Exception:  # noqa: BLE001
            log_path = None
        output = open(log_path, "ab") if log_path else subprocess.DEVNULL
        process = subprocess.Popen(
            command,
            cwd=str(Path(__file__).resolve().parent.parent),
            stdout=output,
            stderr=subprocess.STDOUT if log_path else subprocess.DEVNULL,
            env=os.environ.copy(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if log_path:
            output.close()
        return f"external:{socket.gethostname()}:{process.pid}"

    def _launch_queue_worker(self, worker_id: str) -> str:
        command = [
            sys.executable,
            str(Path(__file__).resolve().parent / "harness_worker.py"),
            "--queue",
            "--worker-id", worker_id,
            "--max-jobs", "1",
        ]
        log_path = Path(tempfile.gettempdir()) / f"dex-harness-{worker_id.replace(':', '-')}.log"
        output = open(log_path, "ab")
        process = subprocess.Popen(
            command,
            cwd=str(Path(__file__).resolve().parent.parent),
            stdout=output,
            stderr=subprocess.STDOUT,
            env=os.environ.copy(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        output.close()
        return f"queue:{socket.gethostname()}:{process.pid}"

    def _run_dir(self, project: dict, run_id: str) -> Path:
        return Path(project["directory"]) / "harness" / "runs" / run_id

    def _log(self, project: dict, run_id: str, message: str) -> None:
        log_path = self._run_dir(project, run_id) / "LOG.txt"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(message.rstrip() + "\n")

    def _save(self, project: dict, run: dict) -> dict:
        return save_run_record(self._run_dir(project, run["run_id"]), run)

    def _validate_steps(self, steps: list[str] | None) -> list[str]:
        steps = list(steps or DEFAULT_STEPS)
        if not steps:
            raise HarnessError("at least one step is required")
        unknown = [s for s in steps if s not in KNOWN_STEPS]
        if unknown:
            raise HarnessError("unknown harness steps: " + ", ".join(unknown))
        return steps

    def _step_result(self, blueprint_store, project: dict, project_id: str,
                     run: dict, step_name: str):
        """Run one harness step; sync and worker modes share this dispatcher."""
        if step_name == "unity.generate":
            return self.adapter.generate(blueprint_store, project_id)
        if step_name == "unity.build":
            return self.adapter.build(blueprint_store, project_id)
        if step_name == "unity.build.webgl":
            return self.adapter.build(blueprint_store, project_id, target="webgl")
        if step_name == "unity.build.linux":
            return self.adapter.build(blueprint_store, project_id, target="linux")
        if step_name == "unity.build.macos":
            return self.adapter.build(blueprint_store, project_id, target="macos")
        if step_name == "unity.screenshot":
            return self.adapter.screenshot(blueprint_store, project_id)
        if step_name == "unity.webgl.smoke":
            return self.adapter.webgl_smoke(blueprint_store, project_id)
        if step_name == "godot.generate":
            return self.godot_adapter.generate(blueprint_store, project_id)
        if step_name == "godot.import":
            return self.godot_adapter.import_assets(blueprint_store, project_id)
        if step_name == "godot.build":
            return self.godot_adapter.build(blueprint_store, project_id)
        if step_name == "godot.build.windows":
            return self.godot_adapter.build(blueprint_store, project_id, target="windows")
        if step_name == "godot.build.linux":
            return self.godot_adapter.build(blueprint_store, project_id, target="linux")
        if step_name == "godot.build.macos":
            return self.godot_adapter.build(blueprint_store, project_id, target="macos")
        if step_name == "godot.build.web":
            return self.godot_adapter.build(blueprint_store, project_id, target="web")
        if step_name == "godot.smoke.windows":
            return self.godot_adapter.smoke(blueprint_store, project_id, target="windows")
        if step_name == "godot.screenshot":
            return self.godot_adapter.screenshot(blueprint_store, project_id)
        if step_name == "godot.clean.windows":
            return self.clean_runner(blueprint_store, project_id, target="windows")
        if step_name == "godot.clean.linux":
            return self.clean_runner(blueprint_store, project_id, target="linux")
        if step_name == "godot.clean.macos":
            return self.clean_runner(blueprint_store, project_id, target="macos")
        if step_name == "godot.clean.web":
            return self.clean_runner(blueprint_store, project_id, target="web")
        if step_name == "unreal.generate":
            return self.unreal_adapter.generate(blueprint_store, project_id)
        if step_name == "unreal.import":
            return self.unreal_adapter.import_assets(blueprint_store, project_id)
        if step_name == "unreal.build":
            return self.unreal_adapter.build(blueprint_store, project_id)
        if step_name == "unreal.build.windows":
            return self.unreal_adapter.build(blueprint_store, project_id, target="windows")
        if step_name == "unreal.smoke.windows":
            return self.unreal_adapter.smoke(blueprint_store, project_id, target="windows")
        if step_name == "unreal.screenshot":
            return self.unreal_adapter.screenshot(blueprint_store, project_id)
        if step_name == "unreal.clean.windows":
            return self.unreal_clean_runner(blueprint_store, project_id, target="windows")
        if step_name == "bevy.generate":
            return self.bevy_adapter.generate(blueprint_store, project_id)
        if step_name == "bevy.import":
            return self.bevy_adapter.import_assets(blueprint_store, project_id)
        if step_name == "bevy.build":
            return self.bevy_adapter.build(blueprint_store, project_id)
        if step_name == "bevy.build.windows":
            return self.bevy_adapter.build(blueprint_store, project_id, target="windows")
        if step_name == "bevy.build.linux":
            return self.bevy_adapter.build(blueprint_store, project_id, target="linux")
        if step_name == "bevy.smoke.windows":
            return self.bevy_adapter.smoke(blueprint_store, project_id, target="windows")
        if step_name == "bevy.screenshot":
            return self.bevy_adapter.screenshot(blueprint_store, project_id)
        if step_name == "artifact.smoke.windows":
            return self.smoke_runner(project["directory"], "windows")
        if step_name == "artifact.smoke.linux":
            return self.smoke_runner(project["directory"], "linux")
        if step_name == "artifact.smoke.macos":
            return self.smoke_runner(project["directory"], "macos")
        if step_name == "wsl.clean.linux":
            return wsl_clean.run(project["directory"])
        if step_name == "unity.build.linux.guest":
            return wsl_unity_build.run_checked(project["directory"])
        if step_name == "docker.clean.linux":
            return docker_clean.run(project["directory"])
        if step_name == "queue.echo":
            delay = float(os.environ.get("DEX_ECHO_DELAY", "0") or 0)
            if delay > 0:
                time.sleep(delay)
            return {"ok": True, "host": socket.gethostname(),
                    "pid": os.getpid(), "delay": delay}
        if step_name == "artifact.write":
            delay = float(os.environ.get("DEX_ARTIFACT_DELAY", "0") or 0)
            if delay > 0:
                time.sleep(delay)
            artifact_dir = Path(project["directory"]) / "Builds" / "worker-artifacts"
            artifact_dir.mkdir(parents=True, exist_ok=True)
            artifact_path = artifact_dir / f"{run['run_id']}.zip"
            manifest = {
                "schema": "cinti-dex.worker-artifact/1",
                "run_id": run["run_id"],
                "project_id": project_id,
                "host": socket.gethostname(),
                "pid": os.getpid(),
                "created_at": _utcnow(),
                "steps_requested": run.get("steps_requested") or [],
            }
            with zipfile.ZipFile(artifact_path, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("artifact.json", json.dumps(manifest, indent=2) + "\n")
                archive.writestr("payload.txt", f"artifact for {run['run_id']}\n")
            digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
            return {
                "ok": True,
                "host": socket.gethostname(),
                "pid": os.getpid(),
                "artifact_path": str(artifact_path),
                "artifact_bytes": artifact_path.stat().st_size,
                "artifact_sha256": digest,
            }
        if step_name == "godot.export.linux":
            return godot_export_linux(project)
        raise HarnessError(f"unknown step {step_name}")

    def _control(self, project_id: str, run_id: str) -> dict | None:
        with self._controls_lock:
            return self._controls.get((project_id, run_id))

    def _register(self, project_id: str, run_id: str) -> dict:
        control = {
            "pause": threading.Event(),
            "stop": threading.Event(),
            "thread": None,
        }
        with self._controls_lock:
            self._controls[(project_id, run_id)] = control
        return control

    def _release(self, project_id: str, run_id: str, control: dict | None = None) -> None:
        with self._controls_lock:
            key = (project_id, run_id)
            if control is None or self._controls.get(key) is control:
                self._controls.pop(key, None)

    def _spawn(self, blueprint_store, project_id: str, run_id: str, start_index: int) -> None:
        control = self._register(project_id, run_id)
        thread = threading.Thread(
            target=self._worker,
            args=(blueprint_store, project_id, run_id, start_index, control),
            name=f"harness-{run_id}",
            daemon=True,
        )
        control["thread"] = thread
        thread.start()

    def launch(self, blueprint_store, project_id: str, steps: list[str] | None = None) -> dict:
        project = blueprint_store.get_project(project_id)
        if not project.get("blueprint"):
            raise HarnessError("project has no blueprint")
        steps = self._validate_steps(steps)

        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        run_dir = self._run_dir(project, run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        log_path = run_dir / "LOG.txt"
        run = {
            "run_id": run_id,
            "project_id": project_id,
            "mode": "sync",
            "status": "running",
            "steps_requested": steps,
            "capabilities": step_capabilities(steps),
            "started_at": _utcnow(),
            "finished_at": None,
            "steps": [],
            "artifacts": [],
            "screenshots": [],
            "error": "",
        }

        def log(message: str) -> None:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(message.rstrip() + "\n")

        log(f"harness run {run_id} for {project_id}")
        status = "success"
        try:
            for step in steps:
                started = _utcnow()
                log(f"START {step}")
                record = {"name": step, "status": "running", "started_at": started,
                          "finished_at": None, "result": None, "error": ""}
                try:
                    result = self._step_result(
                        blueprint_store, project, project_id, run, step)
                    record["status"] = "success"
                    record["result"] = result
                    if isinstance(result, dict):
                        artifact = result.get("artifact_path")
                        if artifact and artifact not in run["artifacts"]:
                            run["artifacts"].append(artifact)
                        shot = result.get("screenshot_path")
                        if shot:
                            run.setdefault("screenshots", [])
                            if shot not in run["screenshots"]:
                                run["screenshots"].append(shot)
                    log(f"OK {step}")
                except Exception as exc:  # noqa: BLE001
                    record["status"] = "failed"
                    record["error"] = str(exc)
                    run["error"] = str(exc)
                    status = "failed"
                    log(f"FAIL {step}: {exc}")
                finally:
                    record["finished_at"] = _utcnow()
                run["steps"].append(record)
                if status == "failed":
                    break
        finally:
            run["status"] = status
            run["finished_at"] = _utcnow()
            self._save(project, run)
            log(f"FINISH {status}")
        return run

    # -- background jobs ---------------------------------------------------
    def start(self, blueprint_store, project_id: str, steps: list[str] | None = None,
              paused: bool = False, dispatch: str = "inline",
              launch_worker: bool = False, priority: int = 0,
              capabilities: list[str] | None = None) -> dict:
        dispatch = (dispatch or "inline").lower()
        if dispatch not in {"inline", "external", "queue"}:
            raise HarnessError(f"unknown dispatch mode: {dispatch}")
        project = blueprint_store.get_project(project_id)
        if not project.get("blueprint"):
            raise HarnessError("project has no blueprint")
        steps = self._validate_steps(steps)
        required_capabilities = sorted(set(capabilities or [])) or step_capabilities(steps)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        now = _utcnow()
        run = {
            "run_id": run_id,
            "project_id": project_id,
            "mode": "background",
            "dispatch": dispatch,
            "status": "paused" if paused else "queued",
            "steps_requested": steps,
            "capabilities": required_capabilities,
            "started_at": now,
            "finished_at": None,
            "paused_at": now if paused else None,
            "resumed_at": None,
            "pause_requested": False,
            "cancel_requested": False,
            "cancelled_at": None,
            "cancelled_by": None,
            "worker_id": None,
            "queue_job_id": None,
            "dispatched": dispatch in {"external", "queue"},
            "dispatched_at": now if dispatch in {"external", "queue"} else None,
            "steps": [
                {"name": name, "status": "pending", "started_at": None,
                 "finished_at": None, "result": None, "error": ""}
                for name in steps
            ],
            "artifacts": [],
            "screenshots": [],
            "error": "",
        }
        self._save(project, run)
        self._log(project, run_id, f"harness background job {run_id} for {project_id}")
        self._log(project, run_id,
                  ("PAUSED at start: " if paused else "QUEUED ") + ", ".join(steps))
        if not paused:
            if dispatch == "external":
                self._log(project, run_id, "DISPATCH external")
                if launch_worker:
                    try:
                        launcher_id = self.worker_launcher(project_id, run_id)
                        run["worker_id"] = launcher_id
                        run["dispatched_at"] = _utcnow()
                        self._save(project, run)
                        self._log(project, run_id, "WORKER " + launcher_id)
                    except Exception as exc:  # noqa: BLE001
                        run["dispatch_error"] = str(exc)
                        self._save(project, run)
                        self._log(project, run_id, "DISPATCH FAILED " + str(exc))
                        raise HarnessError(f"could not launch external worker: {exc}") from exc
            elif dispatch == "queue":
                queue = self.queue(blueprint_store)
                job = queue.enqueue(project_id, run_id, priority=priority,
                                    capabilities=required_capabilities)
                run["queue_job_id"] = job["job_id"]
                run["dispatched_at"] = _utcnow()
                self._save(project, run)
                self._log(project, run_id, "ENQUEUE " + job["job_id"])
                if launch_worker:
                    scaled = self.autoscale_queue(blueprint_store, max_workers=1)
                    self._log(project, run_id,
                              "AUTOSCALE spawned=" + str(scaled["spawned"]))
            else:
                self._spawn(blueprint_store, project_id, run_id, 0)
        return self.get_run(blueprint_store, project_id, run_id)

    # -- queue dispatcher -------------------------------------------------
    def recover_expired_queue(self, blueprint_store) -> list[dict]:
        """Recover jobs whose worker lease expired.

        A job still marked queued in its run is safely requeued. A run that had
        already started is marked failed rather than replayed, avoiding
        duplicate build/smoke side effects.
        """
        queue = self.queue(blueprint_store)
        recovered: list[dict] = []
        for job in queue.expired_jobs():
            action = "failed"
            try:
                project = blueprint_store.get_project(job["project_id"])
                run = self.get_run(blueprint_store, job["project_id"], job["run_id"])
                status = run.get("status")
                if status == "queued":
                    queue.requeue(job["job_id"], "worker lease expired; requeued")
                    action = "requeued"
                elif status == "success":
                    queue.complete(job["job_id"], status="completed")
                    action = "completed"
                elif status in {"failed", "cancelled"}:
                    queue.complete(job["job_id"], status=status,
                                   error=run.get("error") or status)
                    action = "cancelled" if status == "cancelled" else "failed"
                else:
                    now = _utcnow()
                    run["status"] = "failed"
                    run["error"] = "worker lease expired while running"
                    run["finished_at"] = now
                    self._save(project, run)
                    self._log(project, job["run_id"],
                              "LEASE EXPIRED; run marked failed")
                    lock_path = self._run_dir(project, job["run_id"]) / ".worker.lock"
                    try:
                        lock_path.unlink(missing_ok=True)
                    except OSError:
                        pass
                    queue.fail(job["job_id"], run["error"])
            except Exception as exc:  # noqa: BLE001
                queue.fail(job["job_id"], f"lease recovery failed: {exc}")
                action = "failed"
            recovered.append({"job_id": job["job_id"], "run_id": job["run_id"],
                              "action": action})
        return recovered

    def claim_queue_job(self, blueprint_store, worker_id: str, *,
                       lease_seconds: float = 300.0) -> dict | None:
        queue = self.queue(blueprint_store)
        self.recover_expired_queue(blueprint_store)
        for _ in range(20):
            job = queue.claim(worker_id, lease_seconds=lease_seconds)
            if job is None:
                return None
            try:
                run = self.get_run(blueprint_store, job["project_id"], job["run_id"])
            except Exception as exc:  # noqa: BLE001
                queue.fail(job["job_id"], f"run not readable: {exc}")
                continue
            status = run.get("status")
            if status == "queued":
                return job
            if status == "success":
                queue.complete(job["job_id"], status="completed")
            elif status in {"failed", "cancelled"}:
                queue.complete(job["job_id"], status=status,
                               error=run.get("error") or status)
            else:
                queue.fail(job["job_id"],
                           f"run is {status}; worker lease was acquired late")
            continue
        return None

    def autoscale_queue(self, blueprint_store, *, max_workers: int = 2,
                        min_workers: int = 0, lease_seconds: float = 300.0) -> dict:
        max_workers = max(1, int(max_workers))
        min_workers = max(0, min(int(min_workers), max_workers))
        snapshot = local_queue_snapshot(
            self, blueprint_store, lease_seconds=lease_seconds
        )
        queue = snapshot["queue"]
        recovered = snapshot["recovered"]
        active = snapshot["active"]
        stats = queue.stats()
        queued = stats["jobs"]["queued"]
        desired = max(min_workers, min(max_workers, len(active) + queued))
        spawn = max(0, desired - len(active))
        spawned: list[str] = []
        for _ in range(spawn):
            worker_id = f"queue:{socket.gethostname()}:{uuid.uuid4().hex[:8]}"
            launcher_id = spawn_local_worker(self, worker_id)
            spawned.append(launcher_id or worker_id)
        return {
            "desired": desired,
            "active": len(active),
            "queued": queued,
            "spawned": len(spawned),
            "workers": spawned,
            "recovered": recovered,
            "stats": queue.stats(),
        }

    def queue_status(self, blueprint_store, project_id: str | None = None) -> dict:
        queue = self.queue(blueprint_store)
        return {
            "stats": queue.stats(),
            "metrics": queue.job_metrics(window_seconds=60.0),
            "jobs": queue.list_jobs(project_id, limit=50),
            "workers": queue.active_workers(),
            "stale_workers": queue.stale_workers(),
        }

    def _worker(self, blueprint_store, project_id: str, run_id: str,
                start_index: int, control: dict) -> None:
        project = None
        run = None
        try:
            project = blueprint_store.get_project(project_id)
            run = self.get_run(blueprint_store, project_id, run_id)
            for index in range(start_index, len(run["steps"])):
                latest = self.get_run(blueprint_store, project_id, run_id)
                if control["stop"].is_set() or latest.get("cancel_requested"):
                    run["cancel_requested"] = True
                    run["cancelled_at"] = latest.get("cancelled_at") or _utcnow()
                    run["cancelled_by"] = latest.get("cancelled_by")
                    run["status"] = "cancelled"
                    run["finished_at"] = _utcnow()
                    self._log(project, run_id, "CANCELLED before " + run["steps"][index]["name"])
                    self._save(project, run)
                    return
                if control["pause"].is_set():
                    run["status"] = "paused"
                    run["finished_at"] = None
                    run["paused_at"] = _utcnow()
                    run["pause_requested"] = False
                    self._log(project, run_id, "PAUSED before " + run["steps"][index]["name"])
                    self._save(project, run)
                    return
                step = run["steps"][index]
                step["status"] = "running"
                step["started_at"] = _utcnow()
                run["status"] = "running"
                self._save(project, run)
                self._log(project, run_id, "START " + step["name"])
                try:
                    result = self._step_result(
                        blueprint_store, project, project_id, run, step["name"])
                    step["status"] = "success"
                    step["result"] = result
                    if isinstance(result, dict):
                        artifact = result.get("artifact_path")
                        if artifact and artifact not in run["artifacts"]:
                            run["artifacts"].append(artifact)
                        shot = result.get("screenshot_path")
                        if shot:
                            run.setdefault("screenshots", [])
                            if shot not in run["screenshots"]:
                                run["screenshots"].append(shot)
                    self._log(project, run_id, "OK " + step["name"])
                except Exception as exc:  # noqa: BLE001
                    step["status"] = "failed"
                    step["error"] = str(exc)
                    run["error"] = str(exc)
                    run["status"] = "failed"
                    run["finished_at"] = _utcnow()
                    self._log(project, run_id, f"FAIL {step['name']}: {exc}")
                    self._save(project, run)
                    return
                finally:
                    step["finished_at"] = _utcnow()
                # Persist after every completed step so progress survives a
                # restart even while the job keeps running.
                self._save(project, run)
            else:
                run["status"] = "success"
                run["finished_at"] = _utcnow()
                run["pause_requested"] = False
                self._save(project, run)
                self._log(project, run_id, "FINISH success")
        except Exception as exc:  # noqa: BLE001
            try:
                if project is None:
                    project = blueprint_store.get_project(project_id)
                if run is None:
                    run = self.get_run(blueprint_store, project_id, run_id)
                run["status"] = "failed"
                run["error"] = str(exc)
                run["finished_at"] = _utcnow()
                self._save(project, run)
                self._log(project, run_id, f"FAIL worker: {exc}")
            except Exception:  # pragma: no cover - last-resort logging
                pass
        finally:
            self._release(project_id, run_id, control)

    def execute_external(self, blueprint_store, project_id: str, run_id: str,
                         worker_id: str | None = None) -> dict:
        project = blueprint_store.get_project(project_id)
        run = self.get_run(blueprint_store, project_id, run_id)
        if run.get("dispatch") not in {"external", "queue"}:
            raise HarnessError(f"run {run_id} is not an external or queue job")
        if run.get("status") != "queued":
            raise HarnessError(f"run {run_id} is {run.get('status')}, not queued")
        run_dir = self._run_dir(project, run_id)
        lock_path = run_dir / ".worker.lock"
        worker_id = worker_id or f"external:{socket.gethostname()}:{os.getpid()}"
        try:
            lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise HarnessError(f"run {run_id} is already claimed") from exc
        try:
            os.write(lock_fd, worker_id.encode("utf-8"))
            os.close(lock_fd)
            run["status"] = "running"
            run["worker_id"] = worker_id
            run["claimed_at"] = _utcnow()
            self._log(project, run_id, "CLAIM " + worker_id)
            self._save(project, run)
            control = self._register(project_id, run_id)
            self._worker(blueprint_store, project_id, run_id, 0, control)
        finally:
            try:
                lock_path.unlink()
            except OSError:
                pass
        final = self.get_run(blueprint_store, project_id, run_id)
        if run.get("dispatch") == "queue":
            queue = self.queue(blueprint_store)
            job = queue.find_by_run(project_id, run_id)
            if job is not None and job["status"] in {"queued", "leased"}:
                if final.get("status") == "success":
                    queue.complete(job["job_id"], status="completed")
                elif final.get("status") == "cancelled":
                    queue.complete(job["job_id"], status="cancelled",
                                   error="cancelled")
                else:
                    queue.complete(job["job_id"], status="failed",
                                   error=final.get("error") or "run failed")
        return final

    def cancel(self, blueprint_store, project_id: str, run_id: str,
               cancelled_by: str = "unknown") -> dict:
        run = self.get_run(blueprint_store, project_id, run_id)
        if run.get("status") in ("success", "failed", "cancelled"):
            return run
        project = blueprint_store.get_project(project_id)
        now = _utcnow()
        run["cancel_requested"] = True
        run["cancelled_at"] = now
        run["cancelled_by"] = (cancelled_by or "unknown").strip()
        control = self._control(project_id, run_id)
        if control is not None:
            control["stop"].set()
        if run.get("status") in ("queued", "paused"):
            run["status"] = "cancelled"
            run["finished_at"] = now
            self._log(project, run_id, "CANCELLED by " + run["cancelled_by"])
        else:
            self._log(project, run_id, "CANCEL requested by " + run["cancelled_by"])
        self._save(project, run)
        if run.get("dispatch") == "queue":
            self.queue(blueprint_store).cancel_run(
                project_id, run_id, error="cancelled by " + run["cancelled_by"]
            )
        return self.get_run(blueprint_store, project_id, run_id)

    def pause(self, blueprint_store, project_id: str, run_id: str) -> dict:
        run = self.get_run(blueprint_store, project_id, run_id)
        if run.get("dispatch") in {"external", "queue"}:
            raise HarnessError("external/queue runs support cancel, not pause")
        if run["status"] not in LIVE_STATUSES:
            raise HarnessError(f"run {run_id} is {run['status']}, not running")
        project = blueprint_store.get_project(project_id)
        control = self._control(project_id, run_id)
        if control is None:
            run["status"] = "paused"
            run["paused_at"] = _utcnow()
            run["pause_requested"] = False
            self._log(project, run_id, "PAUSED (no active worker)")
            self._save(project, run)
        else:
            control["pause"].set()
            run["pause_requested"] = True
            self._log(project, run_id, "PAUSE requested")
            self._save(project, run)
        return self.get_run(blueprint_store, project_id, run_id)

    def resume(self, blueprint_store, project_id: str, run_id: str) -> dict:
        run = self.get_run(blueprint_store, project_id, run_id)
        if run["status"] != "paused":
            raise HarnessError(f"run {run_id} is {run['status']}, not paused")
        project = blueprint_store.get_project(project_id)
        remaining = next(
            (i for i, step in enumerate(run["steps"]) if step.get("status") != "success"),
            None,
        )
        if remaining is None:
            run["status"] = "success"
            run["finished_at"] = _utcnow()
            self._save(project, run)
            return run
        for step in run["steps"][remaining:]:
            if step.get("status") in ("running", "failed"):
                step["status"] = "pending"
                step["started_at"] = None
                step["finished_at"] = None
                step["error"] = ""
        run["status"] = "running"
        run["finished_at"] = None
        run["resumed_at"] = _utcnow()
        run["pause_requested"] = False
        run["error"] = ""
        self._save(project, run)
        self._log(project, run_id, "RESUME at " + run["steps"][remaining]["name"])
        if run.get("dispatch") in {"external", "queue"}:
            run["status"] = "queued"
            run["dispatched"] = True
            run["dispatched_at"] = _utcnow()
            self._save(project, run)
            if run.get("dispatch") == "queue":
                queue = self.queue(blueprint_store)
                job = queue.enqueue(project_id, run_id)
                run["queue_job_id"] = job["job_id"]
                self._save(project, run)
                self._log(project, run_id, "REQUEUE " + job["job_id"])
                return self.get_run(blueprint_store, project_id, run_id)
            try:
                launcher_id = self.worker_launcher(project_id, run_id)
                run["worker_id"] = launcher_id
                self._save(project, run)
                self._log(project, run_id, "REDISPATCH " + launcher_id)
            except Exception as exc:  # noqa: BLE001
                run["dispatch_error"] = str(exc)
                self._save(project, run)
                raise HarnessError(f"could not launch external worker: {exc}") from exc
            return self.get_run(blueprint_store, project_id, run_id)
        self._spawn(blueprint_store, project_id, run_id, remaining)
        return self.get_run(blueprint_store, project_id, run_id)

    def wait(self, blueprint_store, project_id: str, run_id: str,
             timeout: float = 30.0, statuses: set[str] | None = None) -> dict:
        """Wait for a background run to settle (used by tests and scripts)."""
        statuses = set(statuses or ("success", "failed", "paused", "cancelled"))
        deadline = time.time() + timeout
        while time.time() < deadline:
            run = self.get_run(blueprint_store, project_id, run_id)
            control = self._control(project_id, run_id)
            alive = bool(control and control.get("thread") and control["thread"].is_alive())
            if run["status"] in statuses and not alive:
                return run
            if not alive and run["status"] in LIVE_STATUSES:
                # Crash or process restart left a live status with no worker.
                time.sleep(0.05)
                run = self.get_run(blueprint_store, project_id, run_id)
                control = self._control(project_id, run_id)
                alive = bool(control and control.get("thread") and control["thread"].is_alive())
                if not alive and run["status"] in LIVE_STATUSES:
                    project = blueprint_store.get_project(project_id)
                    run["status"] = "failed"
                    run["error"] = "worker exited without a final state"
                    run["finished_at"] = _utcnow()
                    self._save(project, run)
                    continue
            time.sleep(0.02)
        raise TimeoutError(f"harness run {run_id} did not reach {sorted(statuses)}")

    def list_runs(self, blueprint_store, project_id: str) -> list[dict]:
        project = blueprint_store.get_project(project_id)
        root = Path(project["directory"]) / "harness" / "runs"
        if not root.exists():
            return []
        runs = []
        for path in sorted(root.glob("*/run.json"), reverse=True):
            try:
                runs.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                continue
        return runs

    def get_run(self, blueprint_store, project_id: str, run_id: str) -> dict:
        project = blueprint_store.get_project(project_id)
        path = self._run_dir(project, run_id) / "run.json"
        if not path.exists():
            raise KeyError(run_id)
        last_error: Exception | None = None
        for _ in range(20):
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                last_error = exc
                time.sleep(0.01)
        if isinstance(last_error, FileNotFoundError):
            raise KeyError(run_id)
        if last_error:
            raise last_error
        raise KeyError(run_id)

    def log_path(self, blueprint_store, project_id: str, run_id: str) -> Path:
        project = blueprint_store.get_project(project_id)
        path = self._run_dir(project, run_id) / "LOG.txt"
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path
