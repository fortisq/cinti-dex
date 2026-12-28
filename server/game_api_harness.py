"""Engine status and harness-queue routes (jobs, autoscale, controller, runs).

Split from ``game_api`` so the harness surface has one owner; the router is
included by ``game_api.router`` and keeps the same /api paths.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import harness_autoscaler

from game_api_state import (
    _fail,
    configure_queue_controller,
    get_harness,
    get_queue_controller,
    get_store,
    get_unity_adapter,
)


router = APIRouter(tags=["game-templates"])


class HarnessLaunchRequest(BaseModel):
    steps: Optional[list[str]] = None


class HarnessJobRequest(BaseModel):
    steps: Optional[list[str]] = None
    start_paused: bool = False
    dispatch: str = "inline"
    launch_worker: bool = True
    priority: int = 0
    capabilities: Optional[list[str]] = None


class HarnessAutoscaleRequest(BaseModel):
    max_workers: int = 2
    min_workers: int = 0
    lease_seconds: float = 300.0


class QueueControllerRequest(BaseModel):
    interval_seconds: float = 2.0
    min_workers: int = 0
    max_workers: int = 2
    lease_seconds: float = 300.0
    cooldown_seconds: float = 10.0
    metrics_window_seconds: float = 60.0
    max_queue_latency_seconds: float = 120.0
    min_throughput_per_minute: float = 0.5
    max_failure_rate: float = 0.2
    max_idle_workers: int = 0


class HarnessCancelRequest(BaseModel):
    cancelled_by: str = "Studio Owner"


@router.get("/projects/{project_id}/unity/status")
def unity_status(project_id: str):
    try:
        return get_unity_adapter().status(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/launch")
def harness_launch(project_id: str, payload: HarnessLaunchRequest | None = None):
    payload = payload or HarnessLaunchRequest()
    try:
        return get_harness().launch(get_store(), project_id, payload.steps)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/jobs")
def harness_start_job(project_id: str, payload: HarnessJobRequest | None = None):
    payload = payload or HarnessJobRequest()
    dispatch = (payload.dispatch or "inline").lower()
    if dispatch not in {"inline", "external", "queue"}:
        raise HTTPException(status_code=400, detail=f"unknown dispatch mode: {dispatch}")
    try:
        return get_harness().start(get_store(), project_id, payload.steps,
                                   paused=payload.start_paused,
                                   dispatch=dispatch,
                                   launch_worker=payload.launch_worker,
                                   priority=payload.priority,
                                   capabilities=payload.capabilities)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/queue")
def harness_queue_status(project_id: str):
    try:
        get_store().get_project(project_id)
        return get_harness().queue_status(get_store(), project_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/queue/scheduler")
def harness_queue_scheduler(project_id: str, starvation_seconds: float = 60.0):
    try:
        get_store().get_project(project_id)
        queue = get_harness().queue(get_store())
        if hasattr(queue, "scheduler_status"):
            return queue.scheduler_status(starvation_seconds=starvation_seconds)
        return {"schema": "cinti-dex.harness-scheduler/1",
                "status": "local-sqlite", "queue": queue.stats()}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/queue/autoscale")
def harness_queue_autoscale(project_id: str,
                            payload: HarnessAutoscaleRequest | None = None):
    payload = payload or HarnessAutoscaleRequest()
    try:
        get_store().get_project(project_id)
        return get_harness().autoscale_queue(
            get_store(),
            max_workers=payload.max_workers,
            min_workers=payload.min_workers,
            lease_seconds=payload.lease_seconds,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/queue/controller/start")
def harness_queue_controller_start(project_id: str,
                                   payload: QueueControllerRequest | None = None):
    payload = payload or QueueControllerRequest()
    try:
        get_store().get_project(project_id)
        current = get_queue_controller()
        if current is not None and current.is_running():
            current.stop()
        controller = harness_autoscaler.QueueController(
            get_harness(), get_store(),
            interval_seconds=payload.interval_seconds,
            min_workers=payload.min_workers,
            max_workers=payload.max_workers,
            lease_seconds=payload.lease_seconds,
            cooldown_seconds=payload.cooldown_seconds,
            metrics_window_seconds=payload.metrics_window_seconds,
            max_queue_latency_seconds=payload.max_queue_latency_seconds,
            min_throughput_per_minute=payload.min_throughput_per_minute,
            max_failure_rate=payload.max_failure_rate,
            max_idle_workers=payload.max_idle_workers,
        )
        configure_queue_controller(controller)
        return controller.start()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/queue/controller/stop")
def harness_queue_controller_stop(project_id: str):
    try:
        get_store().get_project(project_id)
        controller = get_queue_controller()
        if controller is None:
            return {"running": False, "controller_id": None}
        return controller.stop()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/queue/controller")
def harness_queue_controller_status(project_id: str):
    try:
        get_store().get_project(project_id)
        controller = get_queue_controller()
        if controller is None:
            return {"schema": "cinti-dex.harness-autoscaler/1",
                    "running": False, "controller_id": None}
        return controller.status()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/runs/{run_id}/cancel")
def harness_cancel(project_id: str, run_id: str,
                   payload: HarnessCancelRequest | None = None):
    payload = payload or HarnessCancelRequest()
    try:
        return get_harness().cancel(get_store(), project_id, run_id,
                                    payload.cancelled_by)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/runs/{run_id}/pause")
def harness_pause(project_id: str, run_id: str):
    try:
        return get_harness().pause(get_store(), project_id, run_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.post("/projects/{project_id}/harness/runs/{run_id}/resume")
def harness_resume(project_id: str, run_id: str):
    try:
        return get_harness().resume(get_store(), project_id, run_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/runs")
def harness_runs(project_id: str):
    try:
        return {"runs": get_harness().list_runs(get_store(), project_id)}
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/runs/{run_id}")
def harness_run(project_id: str, run_id: str):
    try:
        return get_harness().get_run(get_store(), project_id, run_id)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/harness/runs/{run_id}/log")
def harness_log(project_id: str, run_id: str):
    try:
        path = get_harness().log_path(get_store(), project_id, run_id)
        return FileResponse(str(path), media_type="text/plain")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)