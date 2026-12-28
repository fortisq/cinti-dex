"""Live playtest and TypeSafe Jev API endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import api_errors
import blueprint
import jev
import live_test

router = APIRouter(prefix="/api", tags=["live-test"])


class LiveTestRequest(BaseModel):
    seconds: int = Field(default=20, ge=3, le=live_test.MAX_SECONDS)
    record: bool = True
    policy: str = "scripted"
    bridge_url: Optional[str] = None
    headless: bool = False


def _store():
    from game_api import get_store

    return get_store()


def _fail(exc: Exception):
    # Live endpoints treat domain runtime errors (Jev/live guards)
    # as client-visible refusals; this preserves the previous contract.
    api_errors.fail(exc, extra=((RuntimeError, 400),))


@router.post("/projects/{project_id}/live-test")
def start_live_test(project_id: str, payload: LiveTestRequest | None = None):
    payload = payload or LiveTestRequest()
    try:
        return live_test.run(
            _store(), project_id,
            seconds=payload.seconds,
            record=payload.record,
            policy=payload.policy,
            bridge_url=payload.bridge_url,
            headless=payload.headless,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/live-test/latest")
def live_test_latest(project_id: str):
    try:
        project = _store().get_project(project_id)
        record = live_test.latest_record(project["directory"])
        if record is None:
            raise FileNotFoundError("no live playtest recorded")
        return record
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/live-test/recording")
def live_test_recording(project_id: str):
    try:
        project = _store().get_project(project_id)
        record = live_test.latest_record(project["directory"])
        if record is None:
            raise FileNotFoundError("no live playtest recorded")
        video = (record.get("video") or {}).get("path")
        if not video:
            raise FileNotFoundError("the latest live playtest has no recording")
        path = Path(video)
        if not path.exists():
            raise FileNotFoundError("recording file is missing")
        return FileResponse(str(path), media_type="video/mp4", filename=path.name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


@router.get("/projects/{project_id}/live-test/still")
def live_test_still(project_id: str, path: str):
    try:
        project = _store().get_project(project_id)
        root = (Path(project["directory"]) / "live-tests").resolve()
        target = (root / path).resolve()
        if root != target.parent and root not in target.parents:
            raise HTTPException(status_code=400, detail="path escapes the live-tests folder")
        if target.suffix.lower() != ".png" or not target.is_file():
            raise FileNotFoundError("still not found")
        return FileResponse(str(target), media_type="image/png")
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


class JevKeyRequest(BaseModel):
    api_key: str = Field(min_length=8, max_length=512)


@router.post("/jev/key")
def save_jev_key(payload: JevKeyRequest):
    try:
        from providers import ProviderStore

        ProviderStore().configure_provider(
            "typesafe", payload.api_key,
            base_url="https://api.typesafe.ai", label="TypeSafe Jev")
        return jev.status()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/jev/key")
def delete_jev_key():
    try:
        from providers import ProviderStore

        ProviderStore().remove_provider("typesafe")
        return jev.status()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jev/status")
def jev_status():
    return jev.status()


@router.post("/jev/check")
def jev_check():
    try:
        return jev.check()
    except jev.JevError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

