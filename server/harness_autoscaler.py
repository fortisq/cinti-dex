"""Continuous harness queue autoscaler.

The API can run this controller in-process, or the same class can be launched as
a standalone process:

    python harness_autoscaler.py --interval 2 --max-workers 3 --cooldown 10

It reconciles queue depth against active/pending workers, obeys a spawn
cooldown, records metrics, and recovers expired leases on every tick.
Pending-worker tracking and cooldown accounting are shared with the remote
``FleetScaler`` through ``autoscaler.PendingTracker`` and
``autoscaler.CooldownTracker`` so both reconcile paths use one controller
contract.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autoscaler  # noqa: E402
import blueprint  # noqa: E402
import harness  # noqa: E402
import harness_queue  # noqa: E402
import redis_queue  # noqa: E402


class _StoppedChecker:
    """Wraps queue.get_worker so a missing or stopped worker counts as stopped."""

    def __init__(self, queue):
        self.queue = queue

    def __call__(self, worker_id: str) -> bool:
        try:
            return self.queue.get_worker(worker_id)["status"] == "stopped"
        except (harness_queue.HarnessQueueError, redis_queue.RedisQueueError):
            return True


class QueueController:
    def __init__(self, runner: harness.HarnessRunner, blueprint_store, *,
                 interval_seconds: float = 2.0,
                 min_workers: int = 0, max_workers: int = 2,
                 lease_seconds: float = 300.0,
                 cooldown_seconds: float = 10.0,
                 pending_ttl_seconds: float = 60.0,
                 metrics_window_seconds: float = 60.0,
                 max_queue_latency_seconds: float = 120.0,
                 min_throughput_per_minute: float = 0.5,
                 max_failure_rate: float = 0.2,
                 max_idle_workers: int = 0,
                 controller_id: str | None = None):
        self.runner = runner
        self.store = blueprint_store
        self.interval_seconds = max(0.05, float(interval_seconds))
        self.min_workers = max(0, int(min_workers))
        self.max_workers = max(1, int(max_workers))
        if self.min_workers > self.max_workers:
            self.min_workers = self.max_workers
        self.lease_seconds = max(1.0, float(lease_seconds))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.pending_ttl_seconds = max(self.interval_seconds * 3,
                                       float(pending_ttl_seconds))
        self.metrics_window_seconds = max(1.0, float(metrics_window_seconds))
        self.max_queue_latency_seconds = max(0.0, float(max_queue_latency_seconds))
        self.min_throughput_per_minute = max(0.0, float(min_throughput_per_minute))
        self.max_failure_rate = min(1.0, max(0.0, float(max_failure_rate)))
        self.max_idle_workers = max(0, int(max_idle_workers))
        self.controller_id = controller_id or (
            f"autoscaler:{socket.gethostname()}:{uuid.uuid4().hex[:8]}"
        )
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._pending = autoscaler.PendingTracker(
            ttl_seconds=self.pending_ttl_seconds)
        self._cooldown = autoscaler.CooldownTracker(
            cooldown_seconds=self.cooldown_seconds)
        self._started_at: str | None = None
        self._last_tick: str | None = None
        self._ticks = 0
        self._spawned_total = 0
        self._recovered_total = 0
        self._drained_total = 0
        self._last_metrics: dict | None = None
        self._last_result: autoscaler.ReconcileResult | None = None
        self._last_slo: dict = {"status": "idle", "failures": []}
        self._last_error = ""

    # -- lifecycle --------------------------------------------------------
    def start(self) -> dict:
        if self.is_running():
            return self.status()
        self._stop.clear()
        self._started_at = _utcnow()
        self._thread = threading.Thread(
            target=self._loop, name="dex-queue-autoscaler", daemon=True
        )
        self._thread.start()
        return self.status()

    def stop(self, timeout: float = 10.0) -> dict:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        self._thread = None
        return self.status()

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.reconcile_once()
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
            self._stop.wait(self.interval_seconds)

    # -- reconcile --------------------------------------------------------
    def reconcile_once(self) -> autoscaler.ReconcileResult:
        with self._lock:
            now = time.monotonic()
            snapshot = harness.local_queue_snapshot(
                self.runner, self.store, lease_seconds=self.lease_seconds
            )
            queue = snapshot["queue"]
            recovered = snapshot["recovered"]
            active = snapshot["active"]

            active_ids = {worker["worker_id"] for worker in active}
            self._pending.cleanup(
                now=now, active_ids=active_ids,
                is_stopped=_StoppedChecker(queue),
            )
            stats = queue.stats()
            queued = stats["queue_depth"]
            job_metrics = queue.job_metrics(
                window_seconds=self.metrics_window_seconds
            )
            busy_workers = sum(
                1 for worker in active
                if worker["status"] in {"starting", "busy"} or worker.get("current_job_id")
            )
            idle_workers = [worker for worker in active if worker["status"] == "idle"]
            desired = max(
                self.min_workers,
                min(self.max_workers,
                    busy_workers + self._pending.count() + queued),
            )
            drained = 0
            drain_budget = max(0, len(active) - desired)
            idle_budget = max(0, len(idle_workers) - self.max_idle_workers)
            for worker in idle_workers[:min(drain_budget, idle_budget)]:
                queue.request_stop_worker(worker["worker_id"], reason="scale-down")
                drained += 1
            active_after_drain = len(active) - drained
            needed = max(0, desired - active_after_drain - self._pending.count())
            cooldown_remaining = self._cooldown.remaining(now)
            spawned = 0
            error = ""
            try:
                if needed > 0 and cooldown_remaining <= 0.0:
                    for _ in range(needed):
                        worker_id = (
                            f"queue:{socket.gethostname()}:{uuid.uuid4().hex[:8]}"
                        )
                        harness.spawn_local_worker(self.runner, worker_id)
                        self._pending.add(worker_id, spawned_at=now)
                        spawned += 1
                    if spawned:
                        self._cooldown.set(now)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)
                self._last_error = error

            slo_status, slo_failures = self._evaluate_slo(
                job_metrics, queued=queued, busy=busy_workers
            )
            cooldown_remaining = self._cooldown.remaining(now)
            metrics = queue.record_metrics(
                self.controller_id,
                queued=queued,
                active=len(active),
                pending=self._pending.count(),
                desired=desired,
                spawned=spawned,
                recovered=len(recovered),
                cooldown_remaining=cooldown_remaining,
                completed=job_metrics["completed"],
                throughput_per_minute=job_metrics["throughput_per_minute"],
                latency_p50_seconds=job_metrics["latency_p50_seconds"],
                latency_p95_seconds=job_metrics["latency_p95_seconds"],
                execution_p50_seconds=job_metrics["execution_p50_seconds"],
                failure_rate=job_metrics["failure_rate"],
                slo_status=slo_status,
                drained=drained,
                error=error,
            )
            self._ticks += 1
            self._spawned_total += spawned
            self._recovered_total += len(recovered)
            self._drained_total += drained
            self._last_tick = _utcnow()
            self._last_result = autoscaler.ReconcileResult(
                queued=queued,
                active=len(active),
                pending=self._pending.count(),
                desired=desired,
                spawned=spawned,
                stopped=drained,
                recovered=len(recovered),
                error=error,
                extra={
                    "slo_status": slo_status,
                    "completed": job_metrics["completed"],
                    "throughput_per_minute": job_metrics["throughput_per_minute"],
                    "latency_p50_seconds": job_metrics["latency_p50_seconds"],
                    "latency_p95_seconds": job_metrics["latency_p95_seconds"],
                    "execution_p50_seconds": job_metrics["execution_p50_seconds"],
                    "failure_rate": job_metrics["failure_rate"],
                    "cooldown_remaining": cooldown_remaining,
                    "controller_id": self.controller_id,
                },
            )
            self._last_metrics = metrics
            self._last_slo = {
                "status": slo_status,
                "failures": slo_failures,
                **job_metrics,
            }
            if not error:
                self._last_error = ""
            return self._last_result

    def _evaluate_slo(self, metrics: dict, *, queued: int, busy: int):
        failures: list[str] = []
        work = (int(metrics.get("completed", 0))
                + int(metrics.get("failed", 0)) + queued + busy)
        if work == 0:
            return "idle", failures
        if float(metrics.get("oldest_queued_seconds", 0)) > self.max_queue_latency_seconds:
            failures.append(
                "oldest queue latency "
                f"{metrics.get('oldest_queued_seconds')}s > "
                f"{self.max_queue_latency_seconds}s"
            )
        finished = int(metrics.get("completed", 0)) + int(metrics.get("failed", 0))
        if finished and float(metrics.get("throughput_per_minute", 0)) < self.min_throughput_per_minute:
            failures.append(
                "throughput "
                f"{metrics.get('throughput_per_minute')}/min < "
                f"{self.min_throughput_per_minute}/min"
            )
        if float(metrics.get("failure_rate", 0)) > self.max_failure_rate:
            failures.append(
                "failure rate "
                f"{metrics.get('failure_rate')} > {self.max_failure_rate}"
            )
        return ("fail" if failures else "pass"), failures

    def status(self) -> dict:
        queue = self.runner.queue(self.store)
        result = self._last_result or autoscaler.ReconcileResult()
        return {
            "schema": "cinti-dex.harness-autoscaler/1",
            "controller_id": self.controller_id,
            "running": self.is_running(),
            "interval_seconds": self.interval_seconds,
            "min_workers": self.min_workers,
            "max_workers": self.max_workers,
            "lease_seconds": self.lease_seconds,
            "cooldown_seconds": self.cooldown_seconds,
            "metrics_window_seconds": self.metrics_window_seconds,
            "max_queue_latency_seconds": self.max_queue_latency_seconds,
            "min_throughput_per_minute": self.min_throughput_per_minute,
            "max_failure_rate": self.max_failure_rate,
            "max_idle_workers": self.max_idle_workers,
            "started_at": self._started_at,
            "last_tick": self._last_tick,
            "ticks": self._ticks,
            "spawned_total": self._spawned_total,
            "recovered_total": self._recovered_total,
            "drained_total": self._drained_total,
            "pending": self._pending.count(),
            "cooldown_remaining": round(
                max(0.0, result.extra.get("cooldown_remaining", 0.0)), 3),
            "last_metrics": self._last_metrics,
            "slo": self._last_slo,
            "busy_workers": sum(
                1 for worker in queue.active_workers()
                if worker["status"] in {"starting", "busy"} or worker.get("current_job_id")
            ),
            "idle_workers": sum(
                1 for worker in queue.active_workers() if worker["status"] == "idle"
            ),
            "draining_workers": queue.stats()["workers"].get("draining", 0),
            "last_error": self._last_error,
            "queue": queue.stats(),
            "history": list(reversed(queue.metrics_history(self.controller_id, limit=20))),
        }


from dex_util import utcnow as _utcnow

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEX continuous queue autoscaler")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--min-workers", type=int, default=0)
    parser.add_argument("--max-workers", type=int, default=2)
    parser.add_argument("--lease-seconds", type=float, default=300.0)
    parser.add_argument("--cooldown", type=float, default=10.0)
    parser.add_argument("--metrics-window", type=float, default=60.0)
    parser.add_argument("--max-queue-latency", type=float, default=120.0)
    parser.add_argument("--min-throughput", type=float, default=0.5)
    parser.add_argument("--max-failure-rate", type=float, default=0.2)
    parser.add_argument("--max-idle-workers", type=int, default=0)
    parser.add_argument("--projects-root", default=None)
    parser.add_argument("--db-path", default=None)
    args = parser.parse_args(argv)
    store = blueprint.BlueprintStore(root=args.projects_root, db_path=args.db_path)
    runner = harness.HarnessRunner()
    controller = QueueController(
        runner, store,
        interval_seconds=args.interval,
        min_workers=args.min_workers,
        max_workers=args.max_workers,
        lease_seconds=args.lease_seconds,
        cooldown_seconds=args.cooldown,
        metrics_window_seconds=args.metrics_window,
        max_queue_latency_seconds=args.max_queue_latency,
        min_throughput_per_minute=args.min_throughput,
        max_failure_rate=args.max_failure_rate,
        max_idle_workers=args.max_idle_workers,
    )
    print(json.dumps(controller.status(), indent=2), flush=True)
    controller.start()
    try:
        while controller.is_running():
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        print(json.dumps(controller.stop(), indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
