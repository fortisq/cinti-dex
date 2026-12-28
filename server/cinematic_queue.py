"""Local cinematic render queue with optional scheduling.

The queue is intentionally local: jobs, specs, frames, audio, and evidence stay
under the project on this workstation. SQLite serializes jobs so two Blender or
ffmpeg renders do not compete for the same GPU/CPU. No NAS or remote worker is
involved.

The facade is assembled from two mixins: :class:`CinematicQueueStoreMixin`
(jobs, leases, terminal transitions) and :class:`CinematicQueueRunMixin`
(render, audio budget, publish, background worker). Public API and CLI remain
:class:`LocalCinematicQueue` and the module-level helpers below.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import cinematic
import cinematic_social
from cinematic_queue_common import (ACTIVE_STATUSES, DEFAULT_MUSIC_USD,
                                    DEFAULT_TTS_USD, SCHEMA, SOCIAL_TYPES,
                                    TERMINAL_STATUSES, CinematicQueueError,
                                    _env_float, _iso, _project_store, _row,
                                    _utcnow)
from cinematic_queue_run import CinematicQueueRunMixin
from cinematic_queue_store import CinematicQueueStoreMixin

__all__ = [
    "CinematicQueueError", "LocalCinematicQueue", "SCHEMA", "ACTIVE_STATUSES",
    "TERMINAL_STATUSES", "SOCIAL_TYPES", "configure_queue", "get_queue",
    "run_due", "main",
]


class LocalCinematicQueue(CinematicQueueStoreMixin, CinematicQueueRunMixin):
    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        project_store: Any | None = None,
        provider_store: Any | None = None,
        render_fn: Callable[..., dict] | None = None,
        social_fn: Callable[..., dict] | None = None,
        autostart: bool | None = None,
        poll_seconds: float = 2.0,
    ):
        self.db_path = Path(db_path) if db_path is not None else None
        self.project_store = project_store
        self.provider_store = provider_store
        self.render_fn = render_fn or cinematic.render
        self.social_fn = social_fn or cinematic_social.assemble
        self.poll_seconds = max(0.2, float(poll_seconds))
        if autostart is None:
            autostart = os.environ.get("DEX_CINEMATIC_QUEUE_AUTOSTART", "1") != "0"
        self.autostart = bool(autostart)
        self.worker_id = (
            f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
        )
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._init()


_queue: LocalCinematicQueue | None = None
_queue_lock = threading.Lock()


def get_queue() -> LocalCinematicQueue:
    global _queue
    with _queue_lock:
        if _queue is None:
            _queue = LocalCinematicQueue()
        queue = _queue
    if queue.autostart:
        queue.start_worker()
    return queue


def configure_queue(queue: LocalCinematicQueue | None = None) -> None:
    global _queue
    with _queue_lock:
        _queue = queue


def run_due(limit: int | None = None) -> list[dict]:
    return LocalCinematicQueue(autostart=False).process_due(limit=limit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cinti DEX local cinematic queue")
    sub = parser.add_subparsers(dest="command", required=True)

    p_enqueue = sub.add_parser("enqueue", help="queue a cinematic render")
    p_enqueue.add_argument("--project", required=True)
    p_enqueue.add_argument("--cinematic", required=True)
    p_enqueue.add_argument("--at", default=None,
                           help="ISO time; omitted means now")
    p_enqueue.add_argument("--priority", type=int, default=0)
    p_enqueue.add_argument("--renderer", default=None)
    p_enqueue.add_argument("--samples", type=int, default=None)
    p_enqueue.add_argument("--timeout", type=int, default=7200)
    p_enqueue.add_argument("--no-voice", action="store_true")
    p_enqueue.add_argument("--no-music", action="store_true")
    p_enqueue.add_argument("--pack", action="store_true")

    p_run = sub.add_parser("run-due", help="run all due jobs once")
    p_run.add_argument("--limit", type=int, default=0)

    p_worker = sub.add_parser("worker", help="run a local worker loop")
    p_worker.add_argument("--interval", type=float, default=2.0)

    p_list = sub.add_parser("list", help="list jobs")
    p_list.add_argument("--project", default=None)
    p_list.add_argument("--limit", type=int, default=50)

    p_show = sub.add_parser("show", help="show a job and its log tail")
    p_show.add_argument("job_id")

    p_cancel = sub.add_parser("cancel", help="cancel a queued job")
    p_cancel.add_argument("job_id")

    p_retry = sub.add_parser("retry", help="retry a job")
    p_retry.add_argument("job_id")

    args = parser.parse_args(argv)
    queue = LocalCinematicQueue(autostart=False)

    if args.command == "enqueue":
        job = queue.enqueue(
            args.project, args.cinematic,
            scheduled_at=args.at, priority=args.priority,
            renderer=args.renderer, samples=args.samples,
            timeout=args.timeout, voice=not args.no_voice,
            music=not args.no_music, pack=args.pack,
        )
        print(json.dumps(job, indent=2))
        return 0
    if args.command == "run-due":
        jobs = queue.process_due(limit=args.limit or None)
        print(json.dumps(jobs, indent=2))
        return 0 if all(job["status"] in TERMINAL_STATUSES for job in jobs) else 1
    if args.command == "worker":
        queue.autostart = True
        queue.poll_seconds = max(0.2, args.interval)
        queue.start_worker()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            queue.stop_worker()
        return 0
    if args.command == "list":
        print(json.dumps(queue.list(args.project, args.limit), indent=2))
        return 0
    if args.command == "show":
        job = queue.get(args.job_id)
        print(json.dumps({**job, "log_tail": queue.log_tail(args.job_id)}, indent=2))
        return 0
    if args.command == "cancel":
        print(json.dumps(queue.cancel(args.job_id), indent=2))
        return 0
    if args.command == "retry":
        print(json.dumps(queue.retry(args.job_id), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
