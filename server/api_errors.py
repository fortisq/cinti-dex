"""One exception-to-HTTP mapping shared by every API router.

Routers pass their domain-specific (type, status) pairs through ``extra``; the
common mapping — validation, budget, missing resources, runtime failures — is
defined once here.
"""

from __future__ import annotations

from fastapi import HTTPException

import blueprint
import casting
import providers


def fail(exc: Exception, extra: tuple = ()) -> None:
    for exc_type, status in extra:
        if isinstance(exc, exc_type):
            raise HTTPException(status_code=status, detail=str(exc)) from exc
    if isinstance(exc, casting.CastBlocked):
        raise HTTPException(status_code=400, detail=exc.as_dict()) from exc
    if isinstance(exc, providers.BudgetBlocked):
        raise HTTPException(status_code=409, detail={
            "error": str(exc),
            "decision": exc.decision,
        }) from exc
    if isinstance(exc, blueprint.BlueprintValidationError):
        raise HTTPException(status_code=422, detail=exc.as_dict()) from exc
    if isinstance(exc, (KeyError, FileNotFoundError)):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise exc