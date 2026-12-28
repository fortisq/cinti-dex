"""Gameplay capability catalogue API."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException

import capabilities

router = APIRouter(prefix="/api", tags=["capabilities"])


def _registry():
    import kits
    return kits.KitRegistry()


@router.get("/capabilities")
def list_capabilities(engine: Optional[str] = None):
    document = capabilities.build(_registry())
    if engine:
        needle = engine.lower()
        filtered = []
        for item in document["capabilities"]:
            modules = [module for module in item["modules"]
                       if needle in str(module.get("engine") or "").lower()]
            if modules:
                filtered.append({**item, "modules": modules,
                                 "module_count": len(modules),
                                 "engines": sorted({str(m.get("engine") or "") for m in modules})})
        document = {**document, "capabilities": filtered,
                    "counts": {"capabilities": len(filtered),
                               "available": len(filtered),
                               "gaps": 0,
                               "modules": sum(item["module_count"] for item in filtered)}}
    return document


@router.get("/capabilities/{capability_id}")
def get_capability(capability_id: str):
    try:
        return capabilities.get(capability_id, _registry())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"capability not found: {capability_id}") from exc