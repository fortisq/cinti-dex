"""Storage and claim side of the local cinematic queue.

Jobs, schedules, leases, and terminal transitions live here; rendering and
publishing live in :mod:`cinematic_queue_run`.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cinematic_publish
import database
from cinematic_queue_common import (ACTIVE_STATUSES, SCHEMA, TERMINAL_STATUSES,
                                    CinematicQueueError, _iso, _utcnow)


class CinematicQueueStoreMixin:
    # -- storage ----------------------------------------------------------
    def _conn(self):
        conn = database.get_conn(self.db_path)
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init(self) -> None:
        conn = self._conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cinematic_jobs (
                    job_id           TEXT PRIMARY KEY,
                    project_id       TEXT NOT NULL,
                    cinematic_id     TEXT NOT NULL,
                    kind             TEXT NOT NULL DEFAULT 'render',
                    status           TEXT NOT NULL DEFAULT 'queued',
                    priority         INTEGER NOT NULL DEFAULT 0,
                    attempts         INTEGER NOT NULL DEFAULT 0,
                    max_attempts     INTEGER NOT NULL DEFAULT 2,
                    scheduled_at     TEXT NOT NULL,
                    created_at       TEXT NOT NULL,
                    updated_at       TEXT NOT NULL,
                    started_at       TEXT,
                    finished_at      TEXT,
                    heartbeat_at     TEXT,
                    worker_id        TEXT,
                    renderer         TEXT,
                    samples          INTEGER,
                    timeout          INTEGER NOT NULL DEFAULT 7200,
                    voice            INTEGER NOT NULL DEFAULT 1,
                    music            INTEGER NOT NULL DEFAULT 1,
                    pack             INTEGER NOT NULL DEFAULT 0,
                    pack_path        TEXT,
                    pack_status      TEXT NOT NULL DEFAULT '',
                    pack_id          TEXT,
                    platform         TEXT,
                    account          TEXT,
                    approved_by      TEXT,
                    approved_at      TEXT,
                    approval_note    TEXT,
                    receipt_path     TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    progress         REAL NOT NULL DEFAULT 0,
                    stage            TEXT NOT NULL DEFAULT 'queued',
                    frames_rendered  INTEGER NOT NULL DEFAULT 0,
                    frames_expected  INTEGER,
                    budget_job_id    TEXT,
                    budget_json      TEXT NOT NULL DEFAULT '',
                    evidence_path    TEXT,
                    video_path       TEXT,
                    video_bytes      INTEGER,
                    video_sha256     TEXT,
                    result_json      TEXT NOT NULL DEFAULT '',
                    error            TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_cinematic_jobs_due
                    ON cinematic_jobs(status, priority, scheduled_at, created_at);
                CREATE INDEX IF NOT EXISTS idx_cinematic_jobs_project
                    ON cinematic_jobs(project_id, created_at);
                """
            )
            conn.commit()
            columns = {row[1] for row in conn.execute(
                "PRAGMA table_info(cinematic_jobs)")}
            for name, definition in (
                ("pack", "INTEGER NOT NULL DEFAULT 0"),
                ("pack_path", "TEXT"),
                ("pack_status", "TEXT NOT NULL DEFAULT ''"),
                ("kind", "TEXT NOT NULL DEFAULT 'render'"),
                ("pack_id", "TEXT"),
                ("platform", "TEXT"),
                ("account", "TEXT"),
                ("approved_by", "TEXT"),
                ("approved_at", "TEXT"),
                ("approval_note", "TEXT"),
                ("receipt_path", "TEXT"),
            ):
                if name not in columns:
                    conn.execute(
                        f"ALTER TABLE cinematic_jobs ADD COLUMN {name} {definition}")
            conn.commit()
        finally:
            conn.close()

    # -- public jobs ------------------------------------------------------
    def enqueue(
        self,
        project_id: str,
        cinematic_id: str,
        *,
        scheduled_at: Any = None,
        priority: int = 0,
        renderer: str | None = None,
        samples: int | None = None,
        timeout: int = 7200,
        voice: bool = True,
        music: bool = True,
        pack: bool = False,
        max_attempts: int = 2,
        job_id: str | None = None,
    ) -> dict:
        project_id = str(project_id or "").strip()
        cinematic_id = str(cinematic_id or "").strip()
        if not project_id or not cinematic_id:
            raise CinematicQueueError("project_id and cinematic_id are required")
        now = _utcnow()
        scheduled = _iso(scheduled_at)
        conn = self._conn()
        try:
            existing = conn.execute(
                """SELECT * FROM cinematic_jobs
                   WHERE project_id=? AND cinematic_id=? AND kind='render'
                     AND status IN ('queued','running')
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id, cinematic_id),
            ).fetchone()
            if existing is not None:
                existing = dict(existing)
                if pack and not existing.get("pack"):
                    conn.execute(
                        "UPDATE cinematic_jobs SET pack=1, updated_at=? WHERE job_id=?",
                        (now, existing["job_id"]),
                    )
                    conn.commit()
                    existing["pack"] = 1
                    existing["updated_at"] = now
                return existing
            job_id = job_id or "CJOB-" + uuid.uuid4().hex[:16]
            conn.execute(
                """INSERT INTO cinematic_jobs
                   (job_id, project_id, cinematic_id, status, priority,
                    attempts, max_attempts, scheduled_at, created_at, updated_at,
                    renderer, samples, timeout, voice, music, pack)
                   VALUES (?, ?, ?, 'queued', ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id, project_id, cinematic_id, int(priority),
                    max(1, int(max_attempts)), scheduled, now, now,
                    renderer, samples, int(timeout), 1 if voice else 0,
                    1 if music else 0, 1 if pack else 0,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get(job_id)

    def get(self, job_id: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM cinematic_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
            if row is None:
                raise KeyError(job_id)
            return dict(row)
        finally:
            conn.close()

    def enqueue_publish(
        self,
        project_id: str,
        cinematic_id: str,
        pack_id: str,
        *,
        platform: str = cinematic_publish.LOCAL_PLATFORM,
        account: str = "",
        approved_by: str,
        approval_note: str,
        scheduled_at: Any = None,
        priority: int = 0,
        timeout: int = 600,
        max_attempts: int = 1,
        job_id: str | None = None,
    ) -> dict:
        project_id = str(project_id or "").strip()
        cinematic_id = str(cinematic_id or "").strip()
        pack_id = str(pack_id or "").strip()
        if not project_id or not cinematic_id or not pack_id:
            raise CinematicQueueError(
                "project_id, cinematic_id, and pack_id are required")
        platform = str(platform or "").strip()
        if platform not in cinematic_publish.PLATFORMS:
            raise CinematicQueueError(f"unknown publish platform: {platform}")
        approved_by = str(approved_by or "").strip()
        approval_note = str(approval_note or "").strip()
        if not approved_by:
            raise CinematicQueueError("a named approver is required")
        if len(approval_note) < 3:
            raise CinematicQueueError(
                "an approval note of at least 3 characters is required")
        now = _utcnow()
        scheduled = _iso(scheduled_at)
        conn = self._conn()
        try:
            existing = conn.execute(
                """SELECT * FROM cinematic_jobs
                   WHERE project_id=? AND kind='publish' AND pack_id=?
                     AND platform=? AND status IN ('queued','running')
                   ORDER BY created_at DESC LIMIT 1""",
                (project_id, pack_id, platform),
            ).fetchone()
            if existing is not None:
                return dict(existing)
            job_id = job_id or "PJOB-" + uuid.uuid4().hex[:16]
            conn.execute(
                """INSERT INTO cinematic_jobs
                   (job_id, project_id, cinematic_id, kind, status, priority,
                    attempts, max_attempts, scheduled_at, created_at, updated_at,
                    timeout, voice, music, pack_id, platform, account,
                    approved_by, approved_at, approval_note)
                   VALUES (?, ?, ?, 'publish', 'queued', ?, 0, ?, ?, ?, ?, ?, 0, 0,
                           ?, ?, ?, ?, ?, ?)""",
                (
                    job_id, project_id, cinematic_id, int(priority),
                    max(1, int(max_attempts)), scheduled, now, now,
                    int(timeout), pack_id, platform, account,
                    approved_by, now, approval_note,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get(job_id)

    def list(self, project_id: str | None = None, limit: int = 50) -> list[dict]:
        conn = self._conn()
        try:
            if project_id:
                rows = conn.execute(
                    """SELECT * FROM cinematic_jobs WHERE project_id=?
                       ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                    (project_id, max(1, int(limit))),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM cinematic_jobs
                       ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                    (max(1, int(limit)),),
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def stats(self, project_id: str | None = None) -> dict:
        jobs = self.list(project_id=project_id, limit=10000)
        counts: dict[str, int] = {}
        for job in jobs:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        active = [job for job in jobs if job["status"] in ACTIVE_STATUSES]
        next_due = None
        queued = sorted(
            (job for job in jobs if job["status"] == "queued"),
            key=lambda item: item.get("scheduled_at") or "",
        )
        if queued:
            next_due = queued[0].get("scheduled_at")
        return {
            "schema": SCHEMA,
            "counts": counts,
            "total": len(jobs),
            "active": len(active),
            "next_due": next_due,
            "worker_running": bool(self._thread and self._thread.is_alive()),
        }

    def update(self, job_id: str, **fields: Any) -> dict:
        allowed = {
            "status", "priority", "attempts", "started_at", "finished_at",
            "heartbeat_at", "worker_id", "progress", "stage",
            "frames_rendered", "frames_expected", "budget_job_id",
            "budget_json", "evidence_path", "video_path", "video_bytes",
            "video_sha256", "result_json", "error", "cancel_requested",
            "scheduled_at", "renderer", "samples", "timeout", "voice", "music",
            "pack", "pack_path", "pack_status", "kind", "pack_id", "platform",
            "account", "approved_by", "approved_at", "approval_note",
            "receipt_path",
        }
        clean = {key: value for key, value in fields.items() if key in allowed}
        if not clean:
            return self.get(job_id)
        clean["updated_at"] = _utcnow()
        assignments = ", ".join(f"{key}=?" for key in clean)
        values = list(clean.values()) + [job_id]
        conn = self._conn()
        try:
            cursor = conn.execute(
                f"UPDATE cinematic_jobs SET {assignments} WHERE job_id=?",
                values,
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise KeyError(job_id)
        finally:
            conn.close()
        return self.get(job_id)

    def heartbeat(self, job_id: str) -> None:
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE cinematic_jobs SET heartbeat_at=?, updated_at=? WHERE job_id=?",
                (_utcnow(), _utcnow(), job_id),
            )
            conn.commit()
        finally:
            conn.close()

    # -- claims -----------------------------------------------------------
    def recover_stale(self, stale_seconds: float = 900.0) -> int:
        cutoff = (
            datetime.now(timezone.utc).timestamp() - max(10.0, float(stale_seconds))
        )
        cutoff_iso = datetime.fromtimestamp(cutoff, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ"
        )
        now = _utcnow()
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM cinematic_jobs
                   WHERE status='running'
                     AND (heartbeat_at IS NULL OR heartbeat_at < ?)""",
                (cutoff_iso,),
            ).fetchall()
            changed = 0
            for row in rows:
                job = dict(row)
                retry = int(job.get("attempts") or 0) < int(job.get("max_attempts") or 1)
                status = "queued" if retry else "failed"
                if job.get("budget_job_id"):
                    try:
                        self._providers().settle(
                            job["project_id"], job["budget_job_id"], 0.0,
                            status="failed",
                            note="worker heartbeat expired; reservation released",
                        )
                    except Exception:  # noqa: BLE001 - recovery must continue
                        pass
                conn.execute(
                    """UPDATE cinematic_jobs
                       SET status=?, stage=?, worker_id=NULL, heartbeat_at=NULL,
                           updated_at=?, finished_at=?,
                           budget_job_id=NULL, budget_json='',
                           error=?
                       WHERE job_id=?""",
                    (
                        status, "retry" if retry else "failed", now,
                        None if retry else now,
                        "worker heartbeat expired; job recovered", job["job_id"],
                    ),
                )
                changed += 1
            conn.commit()
            return changed
        finally:
            conn.close()

    def claim_next(self, worker_id: str | None = None) -> dict | None:
        self.recover_stale()
        now = _utcnow()
        worker = worker_id or self.worker_id
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            running = conn.execute(
                "SELECT 1 FROM cinematic_jobs WHERE status='running' LIMIT 1"
            ).fetchone()
            if running is not None:
                conn.commit()
                return None
            row = conn.execute(
                """SELECT * FROM cinematic_jobs
                   WHERE status='queued' AND scheduled_at <= ?
                   ORDER BY priority DESC, scheduled_at ASC, created_at ASC, rowid ASC
                   LIMIT 1""",
                (now,),
            ).fetchone()
            if row is None:
                conn.commit()
                return None
            conn.execute(
                """UPDATE cinematic_jobs
                   SET status='running', started_at=?, heartbeat_at=?,
                       updated_at=?, worker_id=?, stage='starting',
                       progress=0, attempts=attempts+1, error=''
                   WHERE job_id=?""",
                (now, now, now, worker, row["job_id"]),
            )
            conn.commit()
            return self.get(row["job_id"])
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def complete(self, job_id: str, evidence: dict) -> dict:
        video = evidence.get("video") or {}
        frames = evidence.get("frames") or {}
        video_path = video.get("path")
        evidence_path = None
        if video_path:
            evidence_path = str(Path(video_path).parent / "evidence.json")
        result = {
            "schema": evidence.get("schema"),
            "ok": bool(evidence.get("ok")),
            "video": {
                "path": video_path,
                "bytes": video.get("bytes"),
                "sha256": video.get("sha256"),
                "duration_seconds": video.get("duration_seconds"),
                "video_tracks": video.get("video_tracks"),
                "audio_tracks": video.get("audio_tracks"),
            },
            "frames": frames or None,
            "generated_at": evidence.get("generated_at"),
        }
        return self.update(
            job_id,
            status="completed",
            progress=100.0,
            stage="completed",
            finished_at=_utcnow(),
            heartbeat_at=_utcnow(),
            evidence_path=evidence_path,
            video_path=video_path,
            video_bytes=video.get("bytes"),
            video_sha256=video.get("sha256"),
            **({
                "frames_rendered": frames.get("rendered"),
                "frames_expected": frames.get("expected"),
            } if frames else {}),
            result_json=json.dumps(result),
            error="",
        )

    def fail(self, job_id: str, error: str, *, retry: bool = True) -> dict:
        job = self.get(job_id)
        can_retry = retry and int(job.get("attempts") or 0) < int(
            job.get("max_attempts") or 1
        )
        now = _utcnow()
        return self.update(
            job_id,
            status="queued" if can_retry else "failed",
            stage="retry" if can_retry else "failed",
            worker_id=None,
            heartbeat_at=None,
            finished_at=None if can_retry else now,
            error=str(error)[:4000],
        )

    def cancel(self, job_id: str) -> dict:
        job = self.get(job_id)
        if job["status"] in TERMINAL_STATUSES:
            return job
        if job["status"] == "running":
            return self.update(job_id, cancel_requested=1,
                               error="cancel requested; the active render will finish")
        return self.update(
            job_id,
            status="cancelled",
            stage="cancelled",
            finished_at=_utcnow(),
            error="",
        )

    def retry(self, job_id: str) -> dict:
        job = self.get(job_id)
        if job["status"] == "running":
            raise CinematicQueueError("cannot retry a running job")
        return self.update(
            job_id,
            status="queued",
            attempts=0,
            scheduled_at=_utcnow(),
            started_at=None,
            finished_at=None,
            heartbeat_at=None,
            worker_id=None,
            progress=0.0,
            stage="queued",
            cancel_requested=0,
            budget_job_id=None,
            budget_json="",
            evidence_path=None,
            video_path=None,
            video_bytes=None,
            video_sha256=None,
            frames_rendered=0,
            frames_expected=None,
            result_json="",
            error="",
        )
