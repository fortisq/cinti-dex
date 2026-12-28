"""TypeSafe System One (Jev) client used by AI live playtests.

The API key is read from ``TYPESAFE_API_KEY`` on the server only, sent in the
Authorization header, never returned to the portal, never written to disk, and
never inherited by game/OBS child processes (see ``child_env``).

API shape (docs.typesafe.ai):
    POST https://api.typesafe.ai/v1/systemone
    {"model": "jev-latest", "state": <json/text>,
     "questions": {"decision": {"type": "choice", "instructions": ..., "criteria": {...}}}}
    -> {"answers": {"decision": <one of the criteria>}, "usage": {"input_tokens": n}}
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

API = os.environ.get("TYPESAFE_API_URL") or "https://api.typesafe.ai"
MODEL = os.environ.get("TYPESAFE_MODEL") or "jev-latest"
PRICE_PER_INPUT_TOKEN = 42 / 1e9  # USD
MAX_CHOICES = 255


class JevError(RuntimeError):
    pass


_SECRET = [""]


def redact(text: str) -> str:
    secret = _SECRET[0]
    return text.replace(secret, "<redacted>") if secret else text


def api_key() -> str | None:
    value = (os.environ.get("TYPESAFE_API_KEY") or "").strip()
    if not value:
        try:
            from providers import ProviderStore

            value = (ProviderStore().get_key("typesafe") or "").strip()
        except Exception:  # noqa: BLE001
            value = ""
    if not value:
        return None
    if not re.fullmatch(r"[\x21-\x7e]{8,512}", value):
        raise JevError("TYPESAFE_API_KEY is malformed (printable ASCII without spaces)")
    _SECRET[0] = value
    return value


def child_env(extra: dict | None = None) -> dict:
    env = {key: value for key, value in os.environ.items()
           if key.upper() != "TYPESAFE_API_KEY"}
    env.update(extra or {})
    return env


def status() -> dict:
    try:
        key = api_key()
        error = None
    except JevError as exc:
        key, error = None, str(exc)
    return {
        "configured": bool(key),
        "model": MODEL,
        "api": API,
        "key_length": len(key) if key else 0,
        "error": error,
        "price_per_million_input_tokens": round(PRICE_PER_INPUT_TOKEN * 1e6, 4),
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise urllib.error.URLError("redirect refused (the key is never sent elsewhere)")


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http(method: str, url: str, body: dict | None = None, *, timeout: float = 10.0,
          key: str | None = None) -> tuple[int, dict, bytes]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    with _OPENER.open(request, timeout=timeout) as response:
        return response.status, dict(response.headers), response.read()


def check() -> dict:
    key = api_key()
    if not key:
        raise JevError("TYPESAFE_API_KEY is not set")
    try:
        status_code, headers, raw = _http("GET", f"{API}/v1/models", key=key, timeout=10)
    except urllib.error.HTTPError as error:
        raise JevError(f"Jev HTTP {error.code}: {redact(error.read()[:200].decode('utf-8', 'replace'))}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise JevError(f"Jev unreachable: {redact(type(error).__name__)}") from None
    payload = json.loads(raw or b"{}")
    entries = payload.get("data") or payload.get("models") or []
    models = [
        entry.get("id") or entry.get("name")
        for entry in entries if isinstance(entry, dict) and (entry.get("id") or entry.get("name"))
    ]
    return {"ok": True, "status": status_code, "models": models,
            "request_id": headers.get("x-typesafe-request-id")}


def decide(state, choices: dict[str, str], *, instructions: str | None = None,
           key: str | None = None) -> dict:
    """One typed decision. ``choices`` maps action id -> human description."""
    if not choices:
        raise JevError("choices must not be empty")
    if len(choices) > MAX_CHOICES:
        raise JevError(f"too many choices ({len(choices)} > {MAX_CHOICES})")
    key = key or api_key()
    if not key:
        raise JevError("TYPESAFE_API_KEY is not set")
    text = instructions or (
        "You are playing a third-person action game as an automated QA player. "
        "Pick the action that makes progress: approach the objective, avoid standing still, "
        "attack enemies when close, and explore when the objective is unclear."
    )
    body = {
        "model": MODEL,
        "state": state,
        "questions": {
            "decision": {
                "type": "choice",
                "instructions": text,
                "criteria": dict(choices),
            }
        },
    }
    charged = 0
    for attempt in range(3):
        started = time.perf_counter()
        try:
            status_code, headers, raw = _http("POST", f"{API}/v1/systemone", body,
                                              timeout=15, key=key)
        except urllib.error.HTTPError as error:
            text_error = redact(error.read()[:300].decode("utf-8", "replace"))
            if (error.code in (429, 529) or error.code >= 500) and attempt < 2:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise JevError(f"Jev HTTP {error.code}: {text_error}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise JevError(f"Jev unreachable: {redact(type(error).__name__)}") from None
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        payload = json.loads(raw or b"{}")
        tokens = (payload.get("usage") or {}).get("input_tokens")
        charged += int(tokens) if isinstance(tokens, int) else 0
        raw_answer = (payload.get("answers") or {}).get("decision")
        confidence = None
        probabilities = None
        if isinstance(raw_answer, dict):
            # TypeSafe Jev returns a typed answer object, e.g.
            # {"type": "choice", "choice": "approach", "confidence": 0.85,
            #  "probabilities": {"approach": 0.9, ...}}
            answer = (raw_answer.get("choice") or raw_answer.get("answer")
                      or raw_answer.get("value"))
            confidence = raw_answer.get("confidence")
            probabilities = raw_answer.get("probabilities")
        else:
            answer = raw_answer
        if answer not in choices:
            raise JevError(f"Jev answered with an unknown choice: {raw_answer!r}")
        return {
            "choice": answer,
            "confidence": confidence,
            "probabilities": probabilities,
            "tokens": int(tokens) if isinstance(tokens, int) else None,
            "cost_usd": round(charged * PRICE_PER_INPUT_TOKEN, 8),
            "model": payload.get("model") or MODEL,
            "latency_ms": latency_ms,
            "request_id": headers.get("x-typesafe-request-id"),
        }
    raise JevError("Jev kept returning retryable errors")