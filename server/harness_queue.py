"""Durable harness job queue with worker leases.

SQLite is used as the queue store so a single DEX database can coordinate API
processes and external workers without a separate broker. The public surface is
intentionally broker-shaped (enqueue, claim, heartbeat, complete, expire) so a
Redis/SQS backend can replace it later.

Semantics:
- a job is claimed by one worker at a time using a lease;
- leases expire after a visibility timeout and are recovered by the runner;
- workers register heartbeats so the dispatcher can autoscale.
"""

from __future__ import annotations

import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import database

SCHEMA = "cinti-dex.harness-queue/1"
JOB_STATUSES = {"queued", "leased", "completed", "failed", "cancelled"}
WORKER_STATUSES = {"starting", "idle", "busy", "draining", "stopped"}


class HarnessQueueError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow

def _after(seconds: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat().replace(
        "+00:00", "Z"
    )


def _row(row) -> dict | None:
    return dict(row) if row is not None else None


class HarnessQueue:
    def __init__(self, db_path: str | Path | None):
        self.db_path = Path(db_path) if db_path is not None else None
        self._init()

    def _conn(self):
        conn = database.get_conn(self.db_path)
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init(self) -> None:
        conn = self._conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS harness_queue_jobs (
                    job_id           TEXT PRIMARY KEY,
                    project_id       TEXT NOT NULL,
                    run_id           TEXT NOT NULL,
                    status           TEXT NOT NULL,
                    priority         INTEGER NOT NULL DEFAULT 0,
                    attempts         INTEGER NOT NULL DEFAULT 0,
                    max_attempts     INTEGER NOT NULL DEFAULT 3,
                    lease_owner      TEXT,
                    lease_expires_at TEXT,
                    created_at       TEXT NOT NULL,
                    updated_at       TEXT NOT NULL,
                    started_at       TEXT,
                    finished_at      TEXT,
                    error            TEXT NOT NULL DEFAULT '',
                    capabilities     TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_harness_queue_claim
                    ON harness_queue_jobs(status, priority, created_at);
                CREATE INDEX IF NOT EXISTS idx_harness_queue_run
                    ON harness_queue_jobs(project_id, run_id);
                CREATE TABLE IF NOT EXISTS harness_queue_workers (
                    worker_id       TEXT PRIMARY KEY,
                    hostname        TEXT NOT NULL,
                    pid             INTEGER,
                    status          TEXT NOT NULL,
                    current_job_id  TEXT,
                    jobs_completed  INTEGER NOT NULL DEFAULT 0,
                    jobs_failed     INTEGER NOT NULL DEFAULT 0,
                    started_at      TEXT NOT NULL,
                    heartbeat_at    TEXT NOT NULL,
                    stopped_at      TEXT,
                    stop_requested  INTEGER NOT NULL DEFAULT 0,
                    last_error      TEXT NOT NULL DEFAULT '',
                    capabilities    TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS harness_queue_metrics (
                    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                    controller_id      TEXT NOT NULL,
                    recorded_at        TEXT NOT NULL,
                    queued             INTEGER NOT NULL,
                    active             INTEGER NOT NULL,
                    pending            INTEGER NOT NULL,
                    desired            INTEGER NOT NULL,
                    spawned            INTEGER NOT NULL,
                    recovered          INTEGER NOT NULL,
                    cooldown_remaining REAL NOT NULL,
                    completed          INTEGER NOT NULL DEFAULT 0,
                    throughput_per_minute REAL NOT NULL DEFAULT 0,
                    latency_p50_seconds REAL NOT NULL DEFAULT 0,
                    latency_p95_seconds REAL NOT NULL DEFAULT 0,
                    execution_p50_seconds REAL NOT NULL DEFAULT 0,
                    failure_rate        REAL NOT NULL DEFAULT 0,
                    slo_status          TEXT NOT NULL DEFAULT 'idle',
                    drained             INTEGER NOT NULL DEFAULT 0,
                    error              TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_harness_queue_metrics
                    ON harness_queue_metrics(controller_id, recorded_at);
                """
            )
            conn.commit()
            self._migrate(conn)
        finally:
            conn.close()

    def _migrate(self, conn) -> None:
        def columns(table: str) -> set[str]:
            return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}

        worker_columns = columns("harness_queue_workers")
        if "stop_requested" not in worker_columns:
            conn.execute(
                "ALTER TABLE harness_queue_workers ADD COLUMN stop_requested INTEGER NOT NULL DEFAULT 0"
            )
        if "capabilities" not in worker_columns:
            conn.execute(
                "ALTER TABLE harness_queue_workers ADD COLUMN capabilities TEXT NOT NULL DEFAULT ''"
            )
        job_columns = columns("harness_queue_jobs")
        if "capabilities" not in job_columns:
            conn.execute(
                "ALTER TABLE harness_queue_jobs ADD COLUMN capabilities TEXT NOT NULL DEFAULT ''"
            )
        metric_columns = {
            "completed": "INTEGER NOT NULL DEFAULT 0",
            "throughput_per_minute": "REAL NOT NULL DEFAULT 0",
            "latency_p50_seconds": "REAL NOT NULL DEFAULT 0",
            "latency_p95_seconds": "REAL NOT NULL DEFAULT 0",
            "execution_p50_seconds": "REAL NOT NULL DEFAULT 0",
            "failure_rate": "REAL NOT NULL DEFAULT 0",
            "slo_status": "TEXT NOT NULL DEFAULT 'idle'",
            "drained": "INTEGER NOT NULL DEFAULT 0",
        }
        existing = columns("harness_queue_metrics")
        for name, definition in metric_columns.items():
            if name not in existing:
                conn.execute(
                    f"ALTER TABLE harness_queue_metrics ADD COLUMN {name} {definition}"
                )
        conn.commit()

    # -- jobs -------------------------------------------------------------
    def enqueue(self, project_id: str, run_id: str, *, priority: int = 0,
                max_attempts: int = 3, job_id: str | None = None,
                capabilities: list[str] | None = None) -> dict:
        now = _utcnow()
        job_id = job_id or "JOB-" + uuid.uuid4().hex[:16]
        conn = self._conn()
        try:
            existing = conn.execute(
                """SELECT * FROM harness_queue_jobs
                   WHERE project_id=? AND run_id=? AND status IN ('queued','leased')
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id, run_id),
            ).fetchone()
            if existing is not None:
                return dict(existing)
            conn.execute(
                """INSERT INTO harness_queue_jobs
                   (job_id, project_id, run_id, status, priority, attempts,
                    max_attempts, created_at, updated_at, capabilities)
                   VALUES (?, ?, ?, 'queued', ?, 0, ?, ?, ?, ?)""",
                (job_id, project_id, run_id, int(priority), int(max_attempts),
                 now, now, ",".join(sorted(set(capabilities or [])))),
            )
            conn.commit()
            return self.get_job(job_id)
        finally:
            conn.close()

    def find_job(self, job_id: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM harness_queue_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            return _row(row)
        finally:
            conn.close()

    def get_job(self, job_id: str) -> dict:
        job = self.find_job(job_id)
        if job is None:
            raise HarnessQueueError(f"unknown queue job: {job_id}")
        return job

    def find_by_run(self, project_id: str, run_id: str) -> dict | None:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT * FROM harness_queue_jobs
                   WHERE project_id=? AND run_id=?
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id, run_id),
            ).fetchone()
            return _row(row)
        finally:
            conn.close()

    def claim(self, worker_id: str, *, lease_seconds: float = 300.0) -> dict | None:
        if not worker_id:
            raise HarnessQueueError("worker_id is required")
        now = _utcnow()
        expires = _after(lease_seconds)
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            worker_row = conn.execute(
                "SELECT capabilities FROM harness_queue_workers WHERE worker_id=?",
                (worker_id,),
            ).fetchone()
            worker_caps = {
                item for item in ((worker_row["capabilities"] if worker_row else "") or "")
                .split(",") if item
            }
            rows = conn.execute(
                """SELECT * FROM harness_queue_jobs
                   WHERE status='queued'
                   ORDER BY priority DESC, created_at ASC LIMIT 100"""
            ).fetchall()
            row = None
            for candidate in rows:
                required = {
                    item for item in (candidate["capabilities"] or "").split(",")
                    if item
                }
                # Declaring capabilities opts a worker into routing; workers
                # without capabilities stay generalists (backward compatible).
                if not required or not worker_caps or required <= worker_caps:
                    row = candidate
                    break
            if row is None:
                conn.commit()
                return None
            updated = conn.execute(
                """UPDATE harness_queue_jobs
                   SET status='leased', lease_owner=?, lease_expires_at=?,
                       attempts=attempts+1, started_at=COALESCE(started_at, ?),
                       updated_at=?, error=''
                   WHERE job_id=? AND status='queued'""",
                (worker_id, expires, now, now, row["job_id"]),
            )
            conn.commit()
            if updated.rowcount != 1:
                return None
            return self.get_job(row["job_id"])
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def heartbeat(self, job_id: str, worker_id: str, *,
                  lease_seconds: float = 300.0) -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            updated = conn.execute(
                """UPDATE harness_queue_jobs
                   SET lease_expires_at=?, updated_at=?
                   WHERE job_id=? AND status='leased' AND lease_owner=?""",
                (_after(lease_seconds), now, job_id, worker_id),
            )
            conn.commit()
            if updated.rowcount != 1:
                raise HarnessQueueError(
                    f"lease for {job_id} is not owned by {worker_id}"
                )
            return self.get_job(job_id)
        finally:
            conn.close()

    def complete(self, job_id: str, *, status: str = "completed",
                 error: str = "") -> dict:
        status = (status or "completed").lower()
        if status not in {"completed", "failed", "cancelled"}:
            raise HarnessQueueError(f"invalid job completion status: {status}")
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE harness_queue_jobs
                   SET status=?, finished_at=?, updated_at=?, error=?,
                       lease_owner=NULL, lease_expires_at=NULL
                   WHERE job_id=?""",
                (status, now, now, error or "", job_id),
            )
            conn.commit()
            return self.get_job(job_id)
        finally:
            conn.close()

    def fail(self, job_id: str, error: str) -> dict:
        return self.complete(job_id, status="failed", error=error)

    def requeue(self, job_id: str, error: str = "worker lease expired") -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT attempts, max_attempts FROM harness_queue_jobs WHERE job_id=?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise HarnessQueueError(f"unknown queue job: {job_id}")
            if int(row["attempts"]) >= int(row["max_attempts"]):
                return self.complete(job_id, status="failed",
                                     error=error + "; max attempts reached")
            conn.execute(
                """UPDATE harness_queue_jobs
                   SET status='queued', lease_owner=NULL, lease_expires_at=NULL,
                       updated_at=?, error=?
                   WHERE job_id=?""",
                (now, error, job_id),
            )
            conn.commit()
            return self.get_job(job_id)
        finally:
            conn.close()

    def cancel_run(self, project_id: str, run_id: str, error: str = "cancelled") -> dict | None:
        job = self.find_by_run(project_id, run_id)
        if job is None or job["status"] in {"completed", "failed", "cancelled"}:
            return job
        return self.complete(job["job_id"], status="cancelled", error=error)

    def expired_jobs(self) -> list[dict]:
        now = _utcnow()
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM harness_queue_jobs
                   WHERE status='leased' AND lease_expires_at IS NOT NULL
                     AND lease_expires_at < ?
                   ORDER BY lease_expires_at ASC""",
                (now,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def list_jobs(self, project_id: str | None = None, limit: int = 50) -> list[dict]:
        conn = self._conn()
        try:
            if project_id:
                rows = conn.execute(
                    """SELECT * FROM harness_queue_jobs WHERE project_id=?
                       ORDER BY created_at DESC LIMIT ?""",
                    (project_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM harness_queue_jobs ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    # -- workers ----------------------------------------------------------
    def register_worker(self, worker_id: str, *, hostname: str | None = None,
                        pid: int | None = None, capacity: int = 1,
                        capabilities: list[str] | None = None) -> dict:
        if not worker_id:
            raise HarnessQueueError("worker_id is required")
        now = _utcnow()
        joined = ",".join(sorted(set(capabilities or [])))
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO harness_queue_workers
                   (worker_id, hostname, pid, status, started_at, heartbeat_at,
                    capabilities)
                   VALUES (?, ?, ?, 'starting', ?, ?, ?)
                   ON CONFLICT(worker_id) DO UPDATE SET
                     status='starting', current_job_id=NULL,
                     started_at=excluded.started_at, heartbeat_at=excluded.heartbeat_at,
                     stopped_at=NULL, stop_requested=0, last_error='',
                     capabilities=excluded.capabilities""",
                (worker_id, hostname or socket.gethostname(), pid, now, now, joined),
            )
            conn.commit()
            return self.get_worker(worker_id)
        finally:
            conn.close()

    def get_worker(self, worker_id: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM harness_queue_workers WHERE worker_id=?", (worker_id,)
            ).fetchone()
            if row is None:
                raise HarnessQueueError(f"unknown worker: {worker_id}")
            return dict(row)
        finally:
            conn.close()

    def heartbeat_worker(self, worker_id: str, *, status: str = "idle",
                         current_job_id: str | None = None) -> dict:
        status = (status or "idle").lower()
        if status not in WORKER_STATUSES:
            raise HarnessQueueError(f"invalid worker status: {status}")
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO harness_queue_workers
                   (worker_id, hostname, status, current_job_id, started_at, heartbeat_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(worker_id) DO UPDATE SET
                     status=excluded.status, current_job_id=excluded.current_job_id,
                     heartbeat_at=excluded.heartbeat_at""",
                (worker_id, socket.gethostname(), status, current_job_id,
                 _utcnow(), _utcnow()),
            )
            conn.commit()
            return self.get_worker(worker_id)
        finally:
            conn.close()

    def stop_worker(self, worker_id: str, *, error: str = "") -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE harness_queue_workers
                   SET status='stopped', current_job_id=NULL, heartbeat_at=?,
                       stopped_at=?, stop_requested=1, last_error=?
                   WHERE worker_id=?""",
                (now, now, error, worker_id),
            )
            conn.commit()
            return self.get_worker(worker_id)
        finally:
            conn.close()

    def request_stop_worker(self, worker_id: str, *, reason: str = "scale-down") -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE harness_queue_workers
                   SET status='draining', current_job_id=NULL, heartbeat_at=?,
                       stop_requested=1, last_error=?
                   WHERE worker_id=? AND status IN ('starting','idle')""",
                (now, reason, worker_id),
            )
            conn.commit()
            return self.get_worker(worker_id)
        finally:
            conn.close()

    def worker_should_stop(self, worker_id: str) -> bool:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT stop_requested, status FROM harness_queue_workers WHERE worker_id=?",
                (worker_id,),
            ).fetchone()
            if row is None:
                return True
            return bool(row["stop_requested"]) or row["status"] in {"draining", "stopped"}
        finally:
            conn.close()

    def record_worker_result(self, worker_id: str, *, success: bool,
                             error: str = "") -> None:
        column = "jobs_completed" if success else "jobs_failed"
        conn = self._conn()
        try:
            conn.execute(
                f"""UPDATE harness_queue_workers
                    SET {column}={column}+1, heartbeat_at=?, last_error=?
                    WHERE worker_id=?""",
                (_utcnow(), error, worker_id),
            )
            conn.commit()
        finally:
            conn.close()

    def active_workers(self, *, stale_after_seconds: float = 600.0) -> list[dict]:
        cutoff = _after(-abs(stale_after_seconds))
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM harness_queue_workers
                   WHERE status IN ('starting','idle','busy') AND heartbeat_at >= ?
                   ORDER BY started_at ASC""",
                (cutoff,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def stale_workers(self, *, stale_after_seconds: float = 600.0) -> list[dict]:
        cutoff = _after(-abs(stale_after_seconds))
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM harness_queue_workers
                   WHERE status IN ('starting','idle','busy') AND heartbeat_at < ?""",
                (cutoff,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def record_metrics(self, controller_id: str, *, queued: int, active: int,
                       pending: int, desired: int, spawned: int,
                       recovered: int, cooldown_remaining: float,
                       completed: int = 0, throughput_per_minute: float = 0.0,
                       latency_p50_seconds: float = 0.0,
                       latency_p95_seconds: float = 0.0,
                       execution_p50_seconds: float = 0.0,
                       failure_rate: float = 0.0, slo_status: str = "idle",
                       drained: int = 0, error: str = "") -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            cursor = conn.execute(
                """INSERT INTO harness_queue_metrics
                   (controller_id, recorded_at, queued, active, pending, desired,
                    spawned, recovered, cooldown_remaining, completed,
                    throughput_per_minute, latency_p50_seconds,
                    latency_p95_seconds, execution_p50_seconds, failure_rate,
                    slo_status, drained, error)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (controller_id, now, int(queued), int(active), int(pending),
                 int(desired), int(spawned), int(recovered),
                 float(cooldown_remaining), int(completed),
                 float(throughput_per_minute), float(latency_p50_seconds),
                 float(latency_p95_seconds), float(execution_p50_seconds),
                 float(failure_rate), slo_status or "idle", int(drained),
                 error or ""),
            )
            conn.commit()
            return dict(conn.execute(
                "SELECT * FROM harness_queue_metrics WHERE id=?",
                (cursor.lastrowid,),
            ).fetchone())
        finally:
            conn.close()

    def latest_metrics(self, controller_id: str | None = None) -> dict | None:
        conn = self._conn()
        try:
            if controller_id:
                row = conn.execute(
                    """SELECT * FROM harness_queue_metrics WHERE controller_id=?
                       ORDER BY id DESC LIMIT 1""",
                    (controller_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM harness_queue_metrics ORDER BY id DESC LIMIT 1"
                ).fetchone()
            return _row(row)
        finally:
            conn.close()

    def metrics_history(self, controller_id: str | None = None,
                        limit: int = 50) -> list[dict]:
        conn = self._conn()
        try:
            if controller_id:
                rows = conn.execute(
                    """SELECT * FROM harness_queue_metrics WHERE controller_id=?
                       ORDER BY id DESC LIMIT ?""",
                    (controller_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM harness_queue_metrics ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def job_metrics(self, *, window_seconds: float = 60.0) -> dict:
        window_seconds = max(1.0, float(window_seconds))
        now_dt = datetime.now(timezone.utc)
        cutoff = (now_dt - timedelta(seconds=window_seconds)).isoformat().replace(
            "+00:00", "Z"
        )
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT status, created_at, started_at, finished_at
                   FROM harness_queue_jobs
                   WHERE finished_at IS NOT NULL AND finished_at >= ?""",
                (cutoff,),
            ).fetchall()
            started = conn.execute(
                """SELECT created_at, started_at FROM harness_queue_jobs
                   WHERE started_at IS NOT NULL AND started_at >= ?""",
                (cutoff,),
            ).fetchall()
            oldest = conn.execute(
                """SELECT MIN(created_at) AS oldest FROM harness_queue_jobs
                   WHERE status='queued'"""
            ).fetchone()
        finally:
            conn.close()

        def seconds_between(first: str, second: str) -> float | None:
            try:
                a = datetime.fromisoformat(first.replace("Z", "+00:00"))
                b = datetime.fromisoformat(second.replace("Z", "+00:00"))
                return max(0.0, (b - a).total_seconds())
            except (ValueError, TypeError):
                return None

        def percentile(values: list[float], ratio: float) -> float:
            if not values:
                return 0.0
            ordered = sorted(values)
            index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * ratio))))
            return round(float(ordered[index]), 3)

        completed = sum(1 for row in rows if row["status"] == "completed")
        failed = sum(1 for row in rows if row["status"] == "failed")
        waits = [
            value for row in started
            if row["created_at"] and row["started_at"]
            for value in [seconds_between(row["created_at"], row["started_at"])]
            if value is not None
        ]
        executions = [
            value for row in rows
            if row["started_at"] and row["finished_at"]
            for value in [seconds_between(row["started_at"], row["finished_at"])]
            if value is not None
        ]
        finished_total = completed + failed
        age = 0.0
        if oldest and oldest["oldest"]:
            value = seconds_between(oldest["oldest"], _utcnow())
            age = value or 0.0
        return {
            "window_seconds": window_seconds,
            "completed": completed,
            "failed": failed,
            "throughput_per_minute": round(completed * 60.0 / window_seconds, 3),
            "latency_p50_seconds": percentile(waits, 0.5),
            "latency_p95_seconds": percentile(waits, 0.95),
            "execution_p50_seconds": percentile(executions, 0.5),
            "failure_rate": round(failed / finished_total, 4) if finished_total else 0.0,
            "oldest_queued_seconds": round(age, 3),
        }

    def stats(self) -> dict:
        conn = self._conn()
        try:
            job_rows = conn.execute(
                "SELECT status, COUNT(*) AS count FROM harness_queue_jobs GROUP BY status"
            ).fetchall()
            jobs = {row["status"]: int(row["count"]) for row in job_rows}
            worker_rows = conn.execute(
                "SELECT status, COUNT(*) AS count FROM harness_queue_workers GROUP BY status"
            ).fetchall()
            workers = {row["status"]: int(row["count"]) for row in worker_rows}
            oldest = conn.execute(
                """SELECT MIN(created_at) AS oldest FROM harness_queue_jobs
                   WHERE status='queued'"""
            ).fetchone()
            age = 0.0
            if oldest and oldest["oldest"]:
                try:
                    created = datetime.fromisoformat(
                        oldest["oldest"].replace("Z", "+00:00")
                    )
                    age = max(0.0, (datetime.now(timezone.utc) - created).total_seconds())
                except ValueError:
                    age = 0.0
            return {
                "schema": SCHEMA,
                "jobs": {status: jobs.get(status, 0) for status in sorted(JOB_STATUSES)},
                "workers": {status: workers.get(status, 0) for status in sorted(WORKER_STATUSES)},
                "active_workers": len(self.active_workers()),
                "queue_depth": jobs.get("queued", 0),
                "oldest_queued_seconds": round(age, 2),
                "updated_at": _utcnow(),
            }
        finally:
            conn.close()