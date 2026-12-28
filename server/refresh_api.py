"""DEX refresh API: manifests, registry, capabilities, asset scan."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import dex_refresh

router = APIRouter(prefix="/api", tags=["dex-refresh"])


class RefreshRequest(BaseModel):
    generate: bool = True
    scan: bool = True


class WatchRequest(BaseModel):
    interval_seconds: Optional[int] = Field(default=None, ge=10, le=86400)


@router.get("/dex/refresh/status")
def refresh_status():
    return dex_refresh.status()


@router.get("/dex/refresh/last")
def refresh_last():
    state = dex_refresh._read_state()
    if state is None:
        raise HTTPException(status_code=404, detail="no DEX refresh recorded")
    return state


@router.post("/dex/refresh")
def refresh_now(payload: RefreshRequest | None = None):
    payload = payload or RefreshRequest()
    return dex_refresh.run(generate=payload.generate, scan=payload.scan,
                           trigger="api")


@router.post("/dex/refresh/watch")
def start_watch(payload: WatchRequest | None = None):
    payload = payload or WatchRequest()
    return dex_refresh.start_watcher(payload.interval_seconds)


@router.delete("/dex/refresh/watch")
def stop_watch():
    return dex_refresh.stop_watcher()