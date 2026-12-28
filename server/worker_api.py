"""Token-protected API for remote harness workers.

    GET  /api/worker/jobs/{job_id}/bundle
    POST /api/worker/jobs/{job_id}/result

The API snapshots the project and SQLite database for a queued job; the worker
executes it and uploads the completed run directory back. The worker token is
read from ``DEX_WORKER_TOKEN`` on both sides and never returned by the API.
"""

from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

import worker_bundle

router = APIRouter(prefix="/api/worker", tags=["worker-transfer"])
TOKEN_HEADER = "X-DEX-Worker-Token"


def _require_token(request: Request) -> str:
    expected = (os.environ.get("DEX_WORKER_TOKEN") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="worker transfer is not configured")
    supplied = (request.headers.get(TOKEN_HEADER) or "").strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="invalid worker token")
    return expected


def _job(job_id: str) -> dict:
    from game_api import get_harness, get_store

    try:
        job = get_harness().queue(get_store()).find_job(job_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"queue unavailable: {exc}") from exc
    if job is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
    return job


@router.get("/jobs/{job_id}/bundle")
def worker_bundle_endpoint(job_id: str, request: Request):
    _require_token(request)
    job = _job(job_id)
    from game_api import get_store

    try:
        data = worker_bundle.build_bundle_bytes(get_store(), job)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=409, detail=f"bundle unavailable: {exc}") from exc
    return Response(
        content=data,
        media_type="application/gzip",
        headers={"Content-Disposition": f'attachment; filename="{job_id}.tar.gz"'},
    )


@router.post("/jobs/{job_id}/result")
async def worker_result_endpoint(job_id: str, request: Request):
    _require_token(request)
    job = _job(job_id)
    from game_api import get_store

    body = await request.body()
    if not body:
        raise HTTPException(status_code=400, detail="empty result body")
    try:
        project = get_store().get_project(job["project_id"])
        record = await run_in_threadpool(
            worker_bundle.import_run_result, project["directory"], job["project_id"], job["run_id"], body
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=409, detail=f"result rejected: {exc}") from exc
    return {
        "ok": True,
        "job_id": job_id,
        "project_id": job["project_id"],
        "run_id": job["run_id"],
        "status": record.get("status"),
        "worker_id": record.get("worker_id"),
    }