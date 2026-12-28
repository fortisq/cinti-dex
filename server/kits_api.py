"""Kit and gameplay-module registry API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from typing import Optional

import kits

router = APIRouter(prefix="/api", tags=["kits"])


def _registry() -> kits.KitRegistry:
    return kits.KitRegistry()


@router.get("/kits")
def list_kits(kind: Optional[str] = None,
              capability: Optional[str] = None,
              engine: Optional[str] = None):
    return _registry().list(kind=kind, capability=capability, engine=engine)


@router.get("/kits/{item_id}")
def get_kit(item_id: str):
    try:
        return _registry().get(item_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"kit or module not found: {item_id}") from exc


@router.post("/kits/scan")
def scan_kits():
    return _registry().refresh()