"""Small, safe provider smoke checks for the configured model routes.

Only text roles are exercised. Image, 3D, and audio roles are reported as
skipped because a chat completion is not a valid generation smoke test. Paid
routes are skipped unless the caller explicitly opts in.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import providers

SCHEMA = "cinti-dex.provider-smoke/1"
TEXT_ROLES = ("planner", "designer", "vision_critic", "coder")
NON_TEXT_ROLES = ("image_generator", "model_3d", "audio")
ALL_ROLES = TEXT_ROLES + NON_TEXT_ROLES


from dex_util import utcnow as _utcnow

def _role_prompt(role: str) -> str:
    if role == "coder":
        return "Return exactly the word OK. Do not add code fences or explanation."
    if role == "vision_critic":
        return "Return exactly the word OK. This is a text-only route smoke check."
    return "Return exactly the word OK."


def smoke(store: providers.ProviderStore, *, roles: list[str] | None = None,
          include_paid: bool = False, timeout: float = 45.0) -> dict:
    routes = store.get_routes()
    selected = [str(role) for role in (roles or TEXT_ROLES)]
    results: list[dict] = []
    catalogs: dict[str, tuple[list[str] | None, str]] = {}
    for role in selected:
        route = routes.get(role)
        provider_name = (route or {}).get("provider")
        model = (route or {}).get("model")
        mode = (route or {}).get("mode") or "paid"
        base = {
            "role": role,
            "provider": provider_name,
            "model": model,
            "mode": mode,
        }
        if route is None:
            results.append({
                **base, "status": "skipped", "latency_ms": None,
                "reason": "role has no configured route",
            })
            continue
        if mode == "paid" and not include_paid and role not in NON_TEXT_ROLES:
            results.append({
                **base, "status": "skipped", "latency_ms": None,
                "reason": "paid route; smoke requires include_paid=true",
            })
            continue
        if not store.is_configured(provider_name or ""):
            results.append({
                **base, "status": "skipped", "latency_ms": None,
                "reason": f"{provider_name or 'provider'} key is not configured",
            })
            continue
        started = time.perf_counter()
        if role in NON_TEXT_ROLES:
            key = provider_name or ""
            if role == "model_3d" and key == "nvidia" and "trellis" in str(model).lower():
                results.append({
                    **base, "status": "listed", "check": "endpoint",
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "reason": "TRELLIS build.nvidia.com preview endpoint; generation is not executed by this smoke check",
                })
                continue
            if key not in catalogs:
                try:
                    discovered = store.discover_models(key)
                    catalogs[key] = (list(discovered.get("models") or []), "")
                except Exception as exc:  # noqa: BLE001
                    catalogs[key] = (None, str(exc)[:500])
            models, error = catalogs[key]
            if models is None:
                results.append({
                    **base, "status": "fail", "check": "catalog",
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "reason": f"model catalog unavailable: {error}",
                })
            elif model in models:
                results.append({
                    **base, "status": "listed", "check": "catalog",
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "reason": "model is listed; generation is not executed by this smoke check",
                })
            else:
                results.append({
                    **base, "status": "fail", "check": "catalog",
                    "latency_ms": int((time.perf_counter() - started) * 1000),
                    "reason": f"model is not listed by the provider ({len(models)} models discovered)",
                })
            continue
        try:
            completion = store.complete(
                role,
                [{"role": "user", "content": _role_prompt(role)}],
                max_tokens=96,
                temperature=0.0,
                timeout=max(5.0, float(timeout)),
                provider=provider_name,
                model=model,
            )
            results.append({
                **base,
                "status": "pass", "check": "text",
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "observed_model": completion.get("model"),
                "output_chars": len(completion.get("text") or ""),
                "usage": completion.get("usage") or {},
                "reason": "",
            })
        except Exception as exc:  # noqa: BLE001
            results.append({
                **base,
                "status": "fail", "check": "text",
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "reason": str(exc)[:500],
            })
    summary = {
        "tested": len([item for item in results if item["status"] != "skipped"]),
        "passed": len([item for item in results if item["status"] == "pass"]),
        "failed": len([item for item in results if item["status"] == "fail"]),
        "listed": len([item for item in results if item["status"] == "listed"]),
        "skipped": len([item for item in results if item["status"] == "skipped"]),
    }
    return {
        "schema": SCHEMA,
        "checked_at": _utcnow(),
        "include_paid": bool(include_paid),
        "summary": summary,
        "results": results,
    }