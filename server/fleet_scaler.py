"""Elastic remote worker fleet scaler.

Reads queue depth and per-capability capacity from the Redis scheduler, then
spawns or stops Docker workers on the NAS and WSL hosts. A capability can have
more than one provider, so work is balanced across additional Docker hosts.
The same planning logic is injectable for tests.
"""

from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
import shlex
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import redis_queue  # noqa: E402
import autoscaler  # noqa: E402


class FleetScalerError(RuntimeError):
    pass


def _safe_name(value: str) -> str:
    safe = "".join(
        char if char.isalnum() or char in "-_" else "-" for char in value
    )
    return safe.strip("-") or "worker"


class DockerFleetProvider:
    """Spawn a long-lived harness worker container on one Docker host."""

    def __init__(self, capability: str, kind: str, *, image: str,
                 workspace: str, redis_url: str, prefix: str,
                 api_url: str, token: str, capacity: int = 1,
                 ssh_host: str = "nas", distro: str = "dexlinux",
                 extra_env: dict[str, str] | None = None,
                 name: str | None = None, max_workers: int = 4,
                 max_jobs: int = 0, idle_timeout: int = 30):
        self.capability = capability
        self.kind = kind
        self.image = image
        self.workspace = workspace
        self.redis_url = redis_url
        self.prefix = prefix
        self.api_url = api_url
        self.token = token
        self.capacity = max(1, int(capacity))
        self.ssh_host = ssh_host
        self.distro = distro
        self.name = _safe_name(
            name or (f"{kind}-{distro}" if kind == "wsl" else kind)
        )
        self.max_workers = max(1, int(max_workers))
        self.max_jobs = max(0, int(max_jobs))
        self.idle_timeout = max(1, int(idle_timeout))
        self.extra_env = dict(extra_env or {})
        self.spawned: list[str] = []

    @property
    def key(self) -> str:
        return f"{self.capability}:{self.name}"

    @property
    def worker_prefix(self) -> str:
        return f"fleet-{self.capability}-{self.name}-"

    def new_worker_id(self) -> str:
        return f"{self.worker_prefix}{uuid.uuid4().hex[:8]}"

    def _worker_command(self, worker_id: str) -> list[str]:
        return [
            "--queue", "--worker-id", worker_id,
            "--capabilities", self.capability,
            "--max-jobs", str(self.max_jobs),
            "--idle-timeout", str(self.idle_timeout),
        ]

    def _run_args(self, worker_id: str) -> list[str]:
        env = [
            "PYTHONPATH=/workspace/server",
            "DEX_QUEUE_BACKEND=redis",
            f"DEX_REDIS_URL={self.redis_url}",
            f"DEX_REDIS_PREFIX={self.prefix}",
            f"DEX_WORKER_API_URL={self.api_url}",
            f"DEX_WORKER_TOKEN={self.token}",
            f"DEX_DB_PATH=/tmp/fleet-{worker_id}.db",
            f"DEX_PROJECTS_ROOT=/tmp/fleet-{worker_id}-projects",
        ] + [f"{key}={value}" for key, value in self.extra_env.items()]
        return [
            "run", "-d", "--name", worker_id, "--network", "host",
            "-v", f"{self.workspace}:/workspace:ro",
            *[item for value in env for item in ("-e", value)],
            self.image, *self._worker_command(worker_id),
        ]

    def spawn(self, worker_id: str) -> str:
        args = self._run_args(worker_id)
        if self.kind == "nas":
            command = "sudo -n /usr/local/bin/docker " + " ".join(
                shlex.quote(item) for item in args)
            result = subprocess.run(
                ["ssh", "-o", "BatchMode=yes", self.ssh_host, command],
                capture_output=True, text=True, timeout=120)
        else:
            result = subprocess.run(
                ["wsl.exe", "-d", self.distro, "-u", "root", "--",
                 "docker", *args],
                capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise FleetScalerError(
                f"spawn {worker_id} failed: {(result.stderr or result.stdout)[-500:]}")
        self.spawned.append(worker_id)
        return worker_id

    def stop(self, worker_id: str) -> None:
        if self.kind == "nas":
            command = "sudo -n /usr/local/bin/docker rm -f " + shlex.quote(worker_id)
            subprocess.run(["ssh", "-o", "BatchMode=yes", self.ssh_host, command],
                           capture_output=True, text=True, timeout=60)
        else:
            subprocess.run(
                ["wsl.exe", "-d", self.distro, "-u", "root", "--",
                 "docker", "rm", "-f", worker_id],
                capture_output=True, text=True, timeout=60)
        if worker_id in self.spawned:
            self.spawned.remove(worker_id)


class FleetScaler:
    def __init__(self, queue, providers: list[DockerFleetProvider], *,
                 max_per_capability: int = 4, min_per_capability: int = 0,
                 tick_seconds: float = 1.0,
                 starvation_seconds: float = 60.0,
                 recover=None):
        self.queue = queue
        self._recover = recover
        self.providers = list(providers)
        self.providers_by_capability: dict[str, list[DockerFleetProvider]] = {}
        for provider in self.providers:
            self.providers_by_capability.setdefault(
                provider.capability, []).append(provider)
        self.max_per_capability = max(1, int(max_per_capability))
        self.min_per_capability = max(0, int(min_per_capability))
        self.tick_seconds = max(0.1, float(tick_seconds))
        self.starvation_seconds = max(1.0, float(starvation_seconds))
        self._pending: autoscaler.PendingTracker = autoscaler.PendingTracker(
            ttl_seconds=120.0)
        self.trace: list[dict] = []
        self._last_error = ""

    def _active_by_capability(self, status: dict) -> dict[str, int]:
        counts: dict[str, int] = {}
        for worker in status.get("workers") or []:
            if worker.get("status") not in {"starting", "idle", "busy"}:
                continue
            for capability in worker.get("capabilities") or []:
                counts[capability] = counts.get(capability, 0) + 1
        return counts

    def _provider_for_worker(self, worker: dict) -> DockerFleetProvider | None:
        worker_id = worker.get("worker_id") or ""
        capabilities = worker.get("capabilities") or []
        for provider in self.providers:
            if worker_id.startswith(provider.worker_prefix):
                return provider
        for provider in self.providers:
            if provider.capability in capabilities:
                return provider
        return None

    def _active_by_provider(self, status: dict,
                            capability: str) -> dict[str, int]:
        providers = self.providers_by_capability.get(capability) or []
        counts = {provider.key: 0 for provider in providers}
        for worker in status.get("workers") or []:
            if worker.get("status") not in {"starting", "idle", "busy"}:
                continue
            provider = self._provider_for_worker(worker)
            if provider is not None and provider.capability == capability:
                counts[provider.key] = counts.get(provider.key, 0) + 1
        return counts

    def _pending_by_provider(self, capability: str) -> dict[str, int]:
        counts = {provider.key: 0
                  for provider in self.providers_by_capability.get(capability) or []}
        now = time.monotonic()
        for worker_id in self._pending.ids():
            entry = self._pending.entry(worker_id)
            if entry is None:
                self._pending.remove(worker_id)
                continue
            provider, created = entry
            if now - created > 120:
                self._pending.remove(worker_id)
                continue
            if provider.capability == capability:
                counts[provider.key] = counts.get(provider.key, 0) + 1
        return counts

    def _desired_workers(self, capability: str, queued: dict[str, int]) -> int:
        providers = self.providers_by_capability.get(capability) or []
        if not providers:
            return 0
        worker_capacity = max(1, min(provider.capacity for provider in providers))
        wanted = int(queued.get(capability, 0))
        desired = max(self.min_per_capability,
                      math.ceil(wanted / worker_capacity))
        return min(self.max_per_capability, desired,
                   sum(provider.max_workers for provider in providers))

    def plan(self, status: dict) -> dict[str, int]:
        queued = status.get("queued_by_capability") or {}
        active = self._active_by_capability(status)
        pending: dict[str, int] = {}
        now = time.monotonic()
        for worker_id in self._pending.ids():
            entry = self._pending.entry(worker_id)
            if entry is None:
                continue
            provider, created = entry
            if now - created > 120:
                continue
            pending[provider.capability] = pending.get(provider.capability, 0) + 1
        result: dict[str, int] = {}
        for capability in self.providers_by_capability:
            desired = self._desired_workers(capability, queued)
            result[capability] = max(
                0, desired - active.get(capability, 0) - pending.get(capability, 0))
        return result

    def _recover_expired(self) -> int:
        # Prefer the run-state-aware policy (harness.recover_expired_queue) when
        # injected; it marks started runs failed instead of replaying them.
        if callable(self._recover):
            return len(self._recover() or [])
        expired = getattr(self.queue, "expired_jobs", None)
        requeue = getattr(self.queue, "requeue", None)
        if not callable(expired) or not callable(requeue):
            return 0
        recovered = 0
        for job in expired():
            try:
                requeue(job["job_id"])
                recovered += 1
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
        return recovered

    def reconcile_once(self) -> autoscaler.ReconcileResult:
        recovered = self._recover_expired()
        status = self.queue.scheduler_status(
            starvation_seconds=self.starvation_seconds)
        active = self._active_by_capability(status)
        workers = [worker for worker in status.get("workers") or []
                   if worker.get("status") in {"starting", "idle", "busy"}]
        spawned = 0
        stopped = 0
        errors = []
        now = time.monotonic()
        total_desired = 0
        for capability, providers in self.providers_by_capability.items():
            desired = self._desired_workers(
                capability, status.get("queued_by_capability") or {})
            total_desired += desired
            active_by_provider = self._active_by_provider(status, capability)
            pending_by_provider = self._pending_by_provider(capability)
            current = sum(active_by_provider.values())
            pending = sum(pending_by_provider.values())
            needed = max(0, desired - current - pending)
            reserved = dict(pending_by_provider)
            spawn_plan = []
            for _ in range(needed):
                candidates = [
                    provider for provider in providers
                    if active_by_provider.get(provider.key, 0)
                    + reserved.get(provider.key, 0)
                    < provider.max_workers
                ]
                if not candidates:
                    break
                provider = min(
                    candidates,
                    key=lambda item: (
                        active_by_provider.get(item.key, 0)
                        + reserved.get(item.key, 0),
                        item.name,
                    ),
                )
                spawn_plan.append((provider, provider.new_worker_id()))
                reserved[provider.key] = reserved.get(provider.key, 0) + 1
            if spawn_plan:
                with ThreadPoolExecutor(
                        max_workers=min(len(spawn_plan), 8)) as pool:
                    futures = {
                        pool.submit(provider.spawn, worker_id): (provider, worker_id)
                        for provider, worker_id in spawn_plan
                    }
                    for future in as_completed(futures):
                        provider, worker_id = futures[future]
                        try:
                            future.result()
                            self._pending.add(worker_id, provider,
                                              spawned_at=time.monotonic())
                            spawned += 1
                        except Exception as exc:  # noqa: BLE001
                            errors.append(str(exc))
                            self._last_error = str(exc)

            idle = [worker for worker in workers
                    if int(worker.get("active") or 0) == 0
                    and worker.get("status") == "idle"
                    and self._provider_for_worker(worker) is not None
                    and self._provider_for_worker(worker).capability == capability]
            idle.sort(
                key=lambda worker: (
                    -active_by_provider.get(
                        self._provider_for_worker(worker).key, 0),
                    worker.get("worker_id") or "",
                )
            )
            excess = max(0, current - desired)
            for worker in idle[:excess]:
                provider = self._provider_for_worker(worker)
                if provider is None:
                    continue
                worker_id = worker.get("worker_id") or ""
                try:
                    self.queue.request_stop_worker(worker_id, reason="fleet-scale-down")
                    provider.stop(worker_id)
                    self._pending.remove(worker_id)
                    stopped += 1
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc))
                    self._last_error = str(exc)
        active_ids = {worker.get("worker_id") for worker in workers}
        for worker_id in self._pending.ids():
            if worker_id in active_ids:
                self._pending.remove(worker_id)
        trace = {
            "at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "queued": status.get("queued"),
            "queued_by_capability": status.get("queued_by_capability") or {},
            "active": status.get("active"),
            "active_capacity": status.get("active_capacity"),
            "capacity": status.get("capacity"),
            "fairness_ratio": status.get("fairness_ratio"),
            "starvation_count": status.get("starvation_count"),
            "spawned": spawned,
            "stopped": stopped,
            "recovered": recovered,
            "pending": self._pending.count(),
            "providers": {
                provider.name: provider.kind for provider in self.providers
            },
            "errors": errors,
        }
        self.trace.append(trace)
        return autoscaler.ReconcileResult(
            queued=int(status.get("queued") or 0),
            active=int(status.get("active") or 0),
            pending=self._pending.count(),
            desired=total_desired,
            spawned=spawned,
            stopped=stopped,
            recovered=recovered,
            error=self._last_error or "",
            extra={
                "queued_by_capability": status.get("queued_by_capability") or {},
                "active_capacity": status.get("active_capacity"),
                "capacity": status.get("capacity"),
                "fairness_ratio": status.get("fairness_ratio"),
                "starvation_count": status.get("starvation_count"),
                "providers": {
                    provider.name: provider.kind for provider in self.providers
                },
                "errors": errors,
                "at": trace["at"],
            },
        )

    def status(self) -> dict:
        """Return the latest reconcile trace as controller status."""
        last = self.trace[-1] if self.trace else {}
        return {
            "schema": "cinti-dex.harness-autoscaler/1",
            "spawned": last.get("spawned", 0),
            "stopped": last.get("stopped", 0),
            "recovered": last.get("recovered", 0),
            "pending": last.get("pending", 0),
            "errors": last.get("errors", []),
            "ticks": len(self.trace),
            "last_error": self._last_error,
        }

    def start(self) -> dict:
        return self.status()

    def stop(self, timeout: float = 10.0) -> dict:
        return self.status()

    def is_running(self) -> bool:
        return False

    def prewarm(self, target_capacity: int, *,
                max_seconds: float = 240.0) -> dict:
        """Scale to a target active capacity before jobs are queued."""
        deadline = time.monotonic() + max(1.0, float(max_seconds))
        last: autoscaler.ReconcileResult | None = None
        while time.monotonic() < deadline:
            last = self.reconcile_once()
            if (int(last.extra.get("active_capacity", 0) or 0) >= target_capacity
                    and int(last.pending) == 0):
                return last
            time.sleep(self.tick_seconds)
        raise FleetScalerError(
            f"prewarm did not reach capacity {target_capacity}: {last}")

    def run_until_drained(self, *, max_seconds: float = 600.0) -> dict:
        deadline = time.monotonic() + max(1.0, float(max_seconds))
        idle_ticks = 0
        while time.monotonic() < deadline:
            trace = self.reconcile_once()
            if (trace.queued == 0
                    and int(trace.extra.get("active_capacity", 0) or 0) == 0
                    and trace.pending == 0):
                idle_ticks += 1
                if idle_ticks >= 2:
                    break
            else:
                idle_ticks = 0
            time.sleep(self.tick_seconds)
        for worker_id in self._pending.ids():
            provider = self._pending.metadata(worker_id)
            if provider is None:
                continue
            try:
                self.queue.request_stop_worker(worker_id, reason="fleet-drain")
                provider.stop(worker_id)
            except Exception:  # noqa: BLE001
                pass
        self._pending.clear()
        return {"ticks": len(self.trace), "trace": self.trace,
                "error": self._last_error}


def build_providers(args) -> list[DockerFleetProvider]:
    common = dict(
        image=args.image, redis_url=args.redis_url, prefix=args.prefix,
        api_url=args.api_url, token=args.token, capacity=1,
        max_workers=getattr(args, "max_per_capability", 4),
        max_jobs=getattr(args, "worker_max_jobs", 0),
        idle_timeout=getattr(args, "worker_idle_timeout", 30),
    )
    artifact_env = {}
    if getattr(args, "artifact_delay", 0):
        artifact_env["DEX_ARTIFACT_DELAY"] = str(args.artifact_delay)
    echo_env = {}
    if getattr(args, "echo_delay", 0):
        echo_env["DEX_ECHO_DELAY"] = str(args.echo_delay)
    env_by_capability = {"artifact": artifact_env, "echo": echo_env}
    providers = [
        DockerFleetProvider("artifact", "nas", workspace=args.nas_workspace,
                             ssh_host=args.nas_host, extra_env=artifact_env,
                             **common),
        DockerFleetProvider("echo", "wsl", workspace=args.wsl_workspace,
                             distro=args.wsl_distro, extra_env=echo_env,
                             **common),
    ]
    for spec in getattr(args, "extra_provider", []) or []:
        if "@" not in spec:
            raise FleetScalerError(
                f"invalid --extra-provider {spec!r}; expected CAPABILITY@WSL_DISTRO")
        capability, distro = spec.split("@", 1)
        providers.append(DockerFleetProvider(
            capability, "wsl", workspace=args.wsl_workspace,
            distro=distro, name=f"wsl-{distro}",
            extra_env=env_by_capability.get(capability, {}), **common))
    return providers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEX elastic fleet scaler")
    parser.add_argument("--redis-url", required=True)
    parser.add_argument("--prefix", default="dex:queue:")
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--image", default="cinti-dex/harness-worker:linux")
    parser.add_argument("--nas-workspace", default="/volume1/docker/dex-worker/workspace")
    parser.add_argument("--nas-host", default="nas")
    parser.add_argument("--wsl-workspace", default="/mnt/g/DEX")
    parser.add_argument("--wsl-distro", default="dexlinux")
    parser.add_argument(
        "--extra-provider", action="append", default=[], metavar="CAPABILITY@DISTRO",
        help="add a WSL Docker provider for an existing capability")
    parser.add_argument("--max-per-capability", type=int, default=4)
    parser.add_argument(
        "--worker-max-jobs", type=int, default=0,
        help="jobs per worker before exit; 1 gives one job per worker for strict overlap")
    parser.add_argument("--worker-idle-timeout", type=int, default=30)
    parser.add_argument("--min-per-capability", type=int, default=0)
    parser.add_argument("--starvation-seconds", type=float, default=60.0)
    parser.add_argument("--tick", type=float, default=1.0)
    parser.add_argument("--max-seconds", type=float, default=600.0)
    parser.add_argument("--artifact-delay", type=float, default=0.0)
    parser.add_argument("--echo-delay", type=float, default=0.0)
    parser.add_argument("--trace", default=None)
    args = parser.parse_args(argv)
    queue = redis_queue.RedisQueue(args.redis_url, args.prefix)
    scaler = FleetScaler(queue, build_providers(args),
                         max_per_capability=args.max_per_capability,
                         min_per_capability=args.min_per_capability,
                         tick_seconds=args.tick,
                         starvation_seconds=args.starvation_seconds)
    result = scaler.run_until_drained(max_seconds=args.max_seconds)
    for item in result["trace"]:
        print("FLEET " + json.dumps(item, separators=(",", ":")), flush=True)
    if args.trace:
        Path(args.trace).write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0 if not result.get("error") else 1


if __name__ == "__main__":
    raise SystemExit(main())