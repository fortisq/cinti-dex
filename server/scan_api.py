"""Scan endpoints: synchronous scan, background scan, and progress."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

import database
import scanner

router = APIRouter(prefix="/api", tags=["scan"])


@router.post("/scan")
def run_scan():
    result = scanner.scan_assets()
    return result


@router.post("/scan/start")
def start_scan():
    if not scanner.start_scan():
        raise HTTPException(status_code=409, detail="a scan is already running")
    return {"started": True, "progress": scanner.get_progress()}


@router.get("/scan/progress")
def scan_progress():
    return {"progress": scanner.get_progress(), "last_scan": database.get_last_scan()}


@router.get("/scan/status")
def scan_status():
    return {"last_scan": database.get_last_scan()}