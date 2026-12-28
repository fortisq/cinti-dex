"""External harness worker.

Two modes:

    python harness_worker.py --project-id <project> --run-id <run>
    python harness_worker.py --queue --worker-id <id> --max-jobs 1

The first executes a specific dispatched run. The second claims jobs from the
durable SQLite queue, renews its lease while running, and exits when no work is
available or the job budget is exhausted.

The store root/db default to the same DEX environment variables as the API.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import blueprint  # noqa: E402
import harness  # noqa: E402
import worker_client  # noqa: E402


def _run_one(runner: harness.HarnessRunner, store, project_id: str, run_id: str,
             worker_id: str) -> dict:
    return runner.execute_external(
        store, project_id, run_id, worker_id=worker_id
    )


def _run_queued_job(runner: harness.HarnessRunner, store, job: dict,
                    worker_id: str) -> dict:
    api_url = (os.environ.get("DEX_WORKER_API_URL") or "").strip()
    if not api_url:
        return _run_one(runner, store, job["project_id"], job["run_id"], worker_id)
    token = (os.environ.get("DEX_WORKER_TOKEN") or "").strip()
    work = Path(tempfile.mkdtemp(prefix="dex-worker-"))
    try:
        bundle = worker_client.fetch_bundle(
            api_url, token, job["job_id"], work)
        print("WORKER_BUNDLE job=" + job["job_id"] +
              " project=" + bundle["manifest"]["project_id"] +
              " run=" + bundle["manifest"]["run_id"], flush=True)
        bundle_store = blueprint.BlueprintStore(
            root=bundle["projects"], db_path=bundle["db"])
        record = _run_one(runner, bundle_store, job["project_id"],
                          job["run_id"], worker_id)
        uploaded = worker_client.upload_result(
            api_url, token, job["job_id"], bundle["project_dir"], job["run_id"])
        print("WORKER_UPLOAD job=" + job["job_id"] +
              " status=" + str(uploaded.get("status")) +
              " worker=" + str(uploaded.get("worker_id")), flush=True)
        return record
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _queue_main(args, store, runner: harness.HarnessRunner) -> int:
    worker_id = args.worker_id or f"queue:{socket.gethostname()}:{os.getpid()}"
    worker_capabilities = [
        item.strip() for item in (args.capabilities or "").split(",") if item.strip()
    ]
    queue = runner.queue(store)
    queue.register_worker(worker_id, pid=os.getpid(),
                          capabilities=worker_capabilities)
    remote = bool((os.environ.get("DEX_WORKER_API_URL") or "").strip())
    print("WORKER_CAPABILITIES worker=" + worker_id + " " +
          (",".join(worker_capabilities) or "any"), flush=True)
    processed = 0
    failures = 0
    limit = int(args.max_jobs)
    try:
        while limit == 0 or processed < limit:
            if queue.worker_should_stop(worker_id):
                break
            if remote:
                job = queue.claim(worker_id, lease_seconds=args.lease_seconds)
            else:
                job = runner.claim_queue_job(
                    store, worker_id, lease_seconds=args.lease_seconds
                )
            if job is None:
                if limit == 0:
                    queue.heartbeat_worker(worker_id, status="idle", current_job_id=None)
                    if queue.worker_should_stop(worker_id):
                        break
                    time.sleep(max(0.5, float(args.idle_timeout)))
                    continue
                break
            processed += 1
            queue.heartbeat_worker(worker_id, status="busy",
                                   current_job_id=job["job_id"])
            stop = threading.Event()

            def beat() -> None:
                interval = max(1.0, float(args.lease_seconds) / 3.0)
                while not stop.wait(interval):
                    try:
                        queue.heartbeat(job["job_id"], worker_id,
                                        lease_seconds=args.lease_seconds)
                        queue.heartbeat_worker(worker_id, status="busy",
                                               current_job_id=job["job_id"])
                    except Exception:  # noqa: BLE001
                        break

            heartbeat = threading.Thread(target=beat, name="dex-lease", daemon=True)
            heartbeat.start()
            try:
                record = _run_queued_job(runner, store, job, worker_id)
                success = record.get("status") == "success"
                # Local workers share the queue with execute_external, which
                # already completes the job; remote workers run against a
                # bundle copy, so the server-side job is completed here.
                if remote:
                    queue.complete(
                        job["job_id"],
                        status="completed" if success else "failed",
                        error="" if success else (record.get("error") or "run failed"),
                    )
                queue.record_worker_result(
                    worker_id, success=success,
                    error="" if success else (record.get("error") or "run failed"),
                )
                if not success:
                    failures += 1
                print(
                    "WORKER_JOB status=" + str(record.get("status")) +
                    " job=" + job["job_id"] +
                    " run=" + job["run_id"] +
                    " worker=" + worker_id,
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                failures += 1
                queue.complete(job["job_id"], status="failed", error=str(exc))
                queue.record_worker_result(worker_id, success=False, error=str(exc))
                print("WORKER_JOB_FAILED job=" + job["job_id"] + " " + str(exc),
                      flush=True)
            finally:
                stop.set()
                heartbeat.join(timeout=5)
                if queue.worker_should_stop(worker_id):
                    break
                queue.heartbeat_worker(worker_id, status="idle", current_job_id=None)
    finally:
        queue.stop_worker(worker_id)
    print("WORKER_FINISHED mode=queue worker=" + worker_id +
          " processed=" + str(processed) + " failed=" + str(failures), flush=True)
    return 0 if failures == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEX external harness worker")
    parser.add_argument("--project-id", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--projects-root", default=None)
    parser.add_argument("--db-path", default=None)
    parser.add_argument("--queue", action="store_true",
                        help="claim jobs from the durable harness queue")
    parser.add_argument("--worker-id", default=None)
    parser.add_argument("--lease-seconds", type=float, default=300.0)
    parser.add_argument("--max-jobs", type=int, default=1,
                        help="0 means run until stopped or idle timeout")
    parser.add_argument("--idle-timeout", type=float, default=30.0)
    parser.add_argument("--capabilities", default=os.environ.get("DEX_WORKER_CAPABILITIES", ""),
                        help="comma-separated worker capabilities, e.g. artifact,echo")
    args = parser.parse_args(argv)
    store = blueprint.BlueprintStore(root=args.projects_root, db_path=args.db_path)
    worker_id = args.worker_id or f"external:{socket.gethostname()}:{os.getpid()}"
    runner = harness.HarnessRunner()
    if args.queue:
        return _queue_main(args, store, runner)
    if not args.project_id or not args.run_id:
        parser.error("--project-id and --run-id are required without --queue")
    try:
        record = _run_one(runner, store, args.project_id, args.run_id, worker_id)
    except Exception as exc:  # noqa: BLE001
        print("WORKER_FAILED " + str(exc), flush=True)
        return 1
    print(
        "WORKER_FINISHED status=" + str(record.get("status")) +
        " worker=" + worker_id +
        " progress=" + str((record.get("progress") or {}).get("percent")) + "%",
        flush=True,
    )
    return 0 if record.get("status") == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())