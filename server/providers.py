"""
Cinti DEX - provider vault, routing, and budget enforcement.

- API keys are encrypted at rest with Windows DPAPI (default) or Fernet on
  other platforms. Plaintext keys never leave the server, never appear in
  API responses, and are redacted from connection-test errors.
- Provider routing maps planner/designer/coder/image/3D/audio roles to a
  provider and model, with free-preview, paid, or local modes.
- Budget enforcement reserves spend inside a SQLite transaction, so parallel
  jobs cannot overshoot a hard cap. Settle or void each reservation.

See docs/GAME_TEMPLATE_PLAN.md section 12 and docs/PHASE1_IMPLEMENTATION.md.
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import time
import os
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import atlas_client
import claude_cli
import database
import model_catalog

BUDGET_CATEGORIES = ("text", "image", "model3d", "audio", "code")
MODES = ("free_preview", "paid", "local", "subscription")
KEYLESS_AUTH = ("none", "cli")  # nothing for DEX to store
CATALOG_TTL_SECONDS = 600.0
ATLAS_SCHEMA_PREFIX = "https://static.atlascloud.ai/model/schema/"
# Claude's thinking counts against max_tokens, so a caller's answer budget needs
# room on top of it, and deeper thinking needs a longer wait.
ANTHROPIC_EFFORT_ROOM = {  # effort: (extra tokens, minimum timeout seconds)
    "low": (4000, 120.0), "medium": (8000, 180.0), "high": (16000, 300.0),
    "xhigh": (24000, 600.0), "max": (32000, 900.0),
}
PROVIDER_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
# Pictures shown to a model. Some hosts refuse an inline picture above 180 KB of
# base64, so a busy one is saved a little softer instead.
IMAGE_MAX_SIDE = 1024
IMAGE_MAX_BYTES = 130_000
IMAGE_TOKENS = 2_600  # the most one picture of this size counts as, for budget checks

DEFAULT_PROVIDERS: dict[str, dict] = {
    "nvidia": {"label": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1", "auth": "bearer"},
    "atlascloud": {"label": "AtlasCloud", "base_url": "https://api.atlascloud.ai/v1", "auth": "bearer"},
    "openai": {"label": "OpenAI", "base_url": "https://api.openai.com/v1", "auth": "bearer"},
    "anthropic": {"label": "Anthropic", "base_url": "https://api.anthropic.com/v1", "auth": "anthropic"},
    "claude-cli": {"label": "Claude CLI (your Claude plan)", "base_url": "local:claude", "auth": "cli"},
    "openrouter": {"label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "auth": "bearer"},
    "typesafe": {"label": "TypeSafe Jev", "base_url": "https://api.typesafe.ai", "auth": "bearer"},
    "local": {"label": "Local (Ollama / llama.cpp)", "base_url": "http://127.0.0.1:11434/v1", "auth": "none"},
}

DEFAULT_ROUTES: dict[str, dict] = {
    "planner": {
        "provider": "nvidia", "model": "nvidia/nemotron-3-ultra-550b-a55b", "mode": "free_preview",
        "approved": True, "fallback": [{"provider": "local", "model": "qwen2.5-32b-instruct", "mode": "local"}],
    },
    "designer": {
        "provider": "nvidia", "model": "nvidia/nemotron-3-ultra-550b-a55b", "mode": "free_preview",
        "approved": True, "fallback": [],
    },
    "vision_critic": {
        "provider": "nvidia", "model": "nvidia/nemotron-3.5-super-vl-120b-a12b", "mode": "free_preview",
        "approved": True, "fallback": [],
    },
    "coder": {
        "provider": "nvidia", "model": "poolside/laguna-xs-2.1", "mode": "free_preview",
        "approved": True, "fallback": [],
    },
    "image_generator": {
        "provider": "atlascloud", "model": "black-forest-labs/flux-3/text-to-image",
        "mode": "paid", "approved": True, "fallback": [],
    },
    "model_3d": {
        "provider": "nvidia", "model": "microsoft/trellis",
        "mode": "free_preview", "approved": True,
        "fallback": [{"provider": "atlascloud",
                      "model": "meshy-v7.1/text-to-3d", "mode": "paid"}],
    },
    "audio": {
        "provider": "atlascloud", "model": "elevenlabs/music-v2.5/text-to-music",
        "mode": "paid", "approved": True, "fallback": [],
    },
    "sfx_generator": {
        "provider": "atlascloud", "model": "elevenlabs/sfx-v3/text-to-sound-effects",
        "mode": "paid", "approved": True, "fallback": [],
    },
}

RETIRED_MODELS = {
    "meta/llama-3.3-70b-instruct",
    "meta/llama-3.2-90b-vision-instruct",
    "qwen/qwen2.5-coder-32b-instruct",
}


from dex_util import utcnow as _utcnow

def normalize_usage(usage: dict | None) -> dict:
    """One usage shape for every provider response."""
    usage = usage or {}
    prompt = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion = int(
        usage.get("completion_tokens") or usage.get("output_tokens") or 0
    )
    total = int(usage.get("total_tokens") or (prompt + completion))
    return {
        "prompt_tokens": max(0, prompt),
        "completion_tokens": max(0, completion),
        "total_tokens": max(0, total),
    }


def cost_usd(usage: dict | None, mode: str | None,
             price_per_1m: float | None = None) -> float:
    """Price a completion; free/preview routes cost zero."""
    if str(mode or "").lower() in ("free_preview", "local", "subscription"):
        return 0.0
    if price_per_1m is None:
        price_per_1m = price_per_1m_usd()
    tokens = normalize_usage(usage)["total_tokens"]
    return round(tokens / 1_000_000 * price_per_1m, 8)


def price_per_1m_usd() -> float:
    try:
        return float(os.environ.get("DEX_PROVIDER_PRICE_PER_1M_USD") or 0.0)
    except (TypeError, ValueError):
        return 0.0


# ---------------------------------------------------------------------------
# Encryption at rest
# ---------------------------------------------------------------------------

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise RuntimeError("DPAPI is only available on Windows")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_DATA_BLOB),
    ]
    fn.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    buffer = ctypes.create_string_buffer(data)
    blob_in = _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    blob_out = _DATA_BLOB()
    description = ctypes.c_wchar_p("Cinti DEX provider key") if protect else None
    ok = fn(ctypes.byref(blob_in), description, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise OSError(ctypes.get_last_error(), "DPAPI operation failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def _fernet_path() -> Path:
    root = Path(os.environ.get("DEX_PROJECTS_ROOT") or (Path(__file__).resolve().parent.parent / "projects"))
    return root.parent / "providers" / ".vault.key"


def _fernet():
    try:
        from cryptography.fernet import Fernet
    except Exception as exc:  # pragma: no cover - platform dependent
        raise RuntimeError("cryptography is required for encrypted keys on this platform") from exc
    path = _fernet_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        key = path.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        path.write_bytes(key)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return Fernet(key)


def encryption_mode() -> str:
    if os.name == "nt":
        return "dpapi"
    try:
        import cryptography  # noqa: F401
        return "fernet"
    except Exception:  # pragma: no cover
        return "unavailable"


ENCRYPTION_MODE = encryption_mode()
ENCRYPTION_AVAILABLE = ENCRYPTION_MODE in ("dpapi", "fernet")


def encrypt_secret(plaintext: str) -> str:
    data = plaintext.encode("utf-8")
    if ENCRYPTION_MODE == "dpapi":
        return "dpapi:" + base64.b64encode(_dpapi(data, True)).decode("ascii")
    if ENCRYPTION_MODE == "fernet":
        return "fernet:" + base64.b64encode(_fernet().encrypt(data)).decode("ascii")
    raise RuntimeError("no encrypted key store is available on this platform")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        raise ValueError("empty ciphertext")
    if ciphertext.startswith("dpapi:"):
        raw = base64.b64decode(ciphertext.split(":", 1)[1])
        return _dpapi(raw, False).decode("utf-8")
    if ciphertext.startswith("fernet:"):
        raw = base64.b64decode(ciphertext.split(":", 1)[1])
        return _fernet().decrypt(raw).decode("utf-8")
    raise ValueError("unknown key ciphertext format")


# ---------------------------------------------------------------------------
# HTTP helper (injectable for tests)
# ---------------------------------------------------------------------------

def _default_http_get(url: str, headers: dict, timeout: float = 10.0) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise RuntimeError(str(exc.reason)) from exc


def _default_http_post(url: str, headers: dict, body: bytes,
                       timeout: float = 60.0) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise RuntimeError(str(exc.reason)) from exc


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise urllib.error.URLError("redirect refused (provider credentials are never forwarded)")


_OPENER = urllib.request.build_opener(_NoRedirect)


def _redact(text: str, secret: str | None) -> str:
    if secret:
        text = text.replace(secret, "***")
    return text[:500]


# ---------------------------------------------------------------------------
# Pictures in a conversation
# ---------------------------------------------------------------------------

def image_part(provider: str, path: str | Path) -> dict:
    """One picture as a content block for ``complete()``, in this provider's shape.

    Put it in a message next to text blocks: ``{"type": "text", "text": "..."}``
    is the same for every provider. A file that is missing or not a picture
    raises OSError.
    """
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        picture = ImageOps.exif_transpose(source).convert("RGB")
    picture.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
    for quality in (85, 70, 55, 40):
        buffer = io.BytesIO()
        picture.save(buffer, "JPEG", quality=quality)
        if buffer.tell() <= IMAGE_MAX_BYTES:
            break
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    if DEFAULT_PROVIDERS.get(provider, {}).get("auth") in ("anthropic", "cli"):
        return {"type": "image", "source": {
            "type": "base64", "media_type": "image/jpeg", "data": data}}
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + data}}


def _split_content(content: Any, before: int = 0) -> tuple[str, list[dict]]:
    """A message's text, with "[picture 1]" where a picture was, and the pictures.

    ``before`` is how many pictures earlier messages had, so numbers go on.
    """
    if not isinstance(content, list):
        return str(content or ""), []
    texts, pictures = [], []
    for block in content:
        if block.get("type") == "text":
            texts.append(str(block.get("text") or ""))
        else:
            pictures.append(block)
            texts.append(f"[picture {before + len(pictures)}]")
    return "\n\n".join(texts), pictures


def _cli_picture_runner(pictures: list[dict]) -> claude_cli.Runner:
    """Hand the prompt to the Claude CLI together with pictures.

    Only its streaming input takes pictures.
    """
    def run(command: list[str], stdin: str, timeout: float, env: dict,
            cwd: str) -> tuple[int, str, str]:
        if "-p" not in command:  # the sign-in check
            return claude_cli._run(command, stdin, timeout, env, cwd)
        message = {"type": "user", "message": {
            "role": "user", "content": [*pictures, {"type": "text", "text": stdin}]}}
        return claude_cli._run([*command, "--input-format", "stream-json"],
                               json.dumps(message) + "\n", timeout, env, cwd)
    return run


def _3d_output_urls(value) -> list[str]:
    """Extract downloadable URLs from the several 3D output shapes providers use."""
    urls: list[str] = []

    def add(item) -> None:
        if isinstance(item, str) and item.startswith(("http://", "https://")):
            if item not in urls:
                urls.append(item)
        elif isinstance(item, dict):
            for key in ("url", "uri", "output", "download_url", "glb", "gltf",
                        "fbx", "obj", "zip"):
                candidate = item.get(key)
                if isinstance(candidate, str) and candidate.startswith(("http://", "https://")):
                    if candidate not in urls:
                        urls.append(candidate)

    if isinstance(value, (list, tuple)):
        for item in value:
            add(item)
    elif isinstance(value, dict):
        for item in value.values():
            add(item)
    else:
        add(value)
    return urls


# ---------------------------------------------------------------------------
# Budget decisions (pure)
# ---------------------------------------------------------------------------

def _num(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
        return out if out >= 0 else default
    except (TypeError, ValueError):
        return default


def evaluate_budget(blueprint: dict, *, role: str, category: str,
                    estimated_cost: float, spent: dict | None = None,
                    provider_override: str | None = None,
                    model_override: str | None = None) -> dict:
    """Return a budget decision. Pure; does not touch the ledger."""
    if category not in BUDGET_CATEGORIES:
        return {"allowed": False, "code": "bad_category",
                "message": f"category must be one of {', '.join(BUDGET_CATEGORIES)}",
                "warnings": [], "remaining": {}}
    spent = spent or {}
    total_spent = _num(spent.get("total"))
    by_category = {k: _num(v) for k, v in (spent.get("by_category") or {}).items()}
    by_provider = {k: _num(v) for k, v in (spent.get("by_provider") or {}).items()}
    cost = _num(estimated_cost)
    warnings: list[str] = []

    production = (blueprint or {}).get("production") or {}
    budget = production.get("budget") or {}
    routes = ((production.get("providers") or {}).get("roles") or {})
    route = routes.get(role) or {}
    if not route:
        return {"allowed": False, "code": "unrouted_role",
                "message": f"role '{role}' has no provider route", "warnings": [], "remaining": {}}

    provider = provider_override or route.get("provider") or "unknown"
    model = model_override or route.get("model") or "unknown"
    mode = route.get("mode") or "paid"
    paid_enabled = budget.get("paid_jobs_enabled") is True
    project_caps = budget.get("project") or {}
    category_caps = (budget.get("categories") or {}).get(category) or {}
    provider_caps = (budget.get("providers") or {}).get(provider) or project_caps

    if cost <= 0:
        return {
            "allowed": True, "code": "free",
            "message": f"{role} uses {provider} with no billable estimate",
            "warnings": [], "provider": provider, "model": model, "mode": mode,
            "remaining": {
                "project": _num(project_caps.get("hard_cap")),
                "category": _num(category_caps.get("hard_cap")),
            },
        }

    if mode in ("free_preview", "local", "subscription"):
        warnings.append(f"{role} is routed as {mode}; a nonzero estimate is treated as paid")
    if not paid_enabled:
        return {"allowed": False, "code": "paid_disabled",
                "message": "paid jobs are disabled for this project; set hard caps and enable paid jobs first",
                "warnings": warnings, "provider": provider, "mode": mode, "remaining": {}}

    project_hard = _num(project_caps.get("hard_cap"))
    category_hard = _num(category_caps.get("hard_cap"))
    provider_hard = _num(provider_caps.get("hard_cap"))
    project_soft = _num(project_caps.get("soft_cap"))
    category_soft = _num(category_caps.get("soft_cap"))

    checks = {
        "project": project_hard - total_spent - cost,
        "category": category_hard - by_category.get(category, 0.0) - cost,
        "provider": provider_hard - by_provider.get(provider, 0.0) - cost,
    }
    if project_hard <= 0:
        return {"allowed": False, "code": "hard_cap_unset",
                "message": "project hard cap must be greater than zero for paid jobs",
                "warnings": warnings, "provider": provider, "mode": mode, "remaining": checks}
    if category_hard <= 0:
        return {"allowed": False, "code": "hard_cap_unset",
                "message": f"category '{category}' hard cap must be greater than zero for paid jobs",
                "warnings": warnings, "provider": provider, "mode": mode, "remaining": checks}
    for scope, remaining in checks.items():
        if remaining < 0:
            return {"allowed": False, "code": "hard_cap",
                    "message": f"{scope} hard cap would be exceeded by {abs(remaining):.2f}",
                    "warnings": warnings, "provider": provider, "mode": mode, "remaining": checks}

    if project_soft > 0 and total_spent + cost > project_soft:
        warnings.append("project soft cap exceeded; job is allowed but will alert")
    if category_soft > 0 and by_category.get(category, 0.0) + cost > category_soft:
        warnings.append("category soft cap exceeded; job is allowed but will alert")

    return {
        "allowed": True, "code": "allowed",
        "message": f"within caps; estimated {cost:.2f}",
        "warnings": warnings, "provider": provider, "model": model, "mode": mode,
        "remaining": checks,
    }


class BudgetBlocked(RuntimeError):
    def __init__(self, decision: dict):
        super().__init__(decision.get("message", "budget blocked"))
        self.decision = decision


class ProviderError(RuntimeError):
    """``cost_usd``: 0 when nothing was asked or the service turned it away, None when nobody knows."""

    def __init__(self, message: str = "", *, cost_usd: float | None = None, usage: dict | None = None):
        super().__init__(message)
        self.cost_usd, self.usage = cost_usd, usage


# ---------------------------------------------------------------------------
# Provider store
# ---------------------------------------------------------------------------

# Small questions that nobody sets anything for: how long the owner lets the writer of the code think is no word about them.
QUICK_ROLES = ("picture_judge",)


class ProviderStore:
    """Registry, encrypted keys, routes, and the spend ledger."""

    def __init__(self, db_path: str | Path | None = None,
                 http_get: Callable[[str, dict, float], tuple[int, bytes]] | None = None,
                 http_post: Callable[[str, dict, bytes, float], tuple[int, bytes]] | None = None):
        self.db_path = db_path
        self.http_get = http_get or _default_http_get
        self.http_post = http_post or _default_http_post
        self._catalogs: dict[str, tuple[float, str, list[dict]]] = {}
        self._schemas: dict[str, list[dict]] = {}
        database.init_game_tables(db_path)
        self._seed_defaults()

    def _conn(self) -> sqlite3.Connection:
        return database.get_conn(self.db_path)

    def _seed_defaults(self) -> None:
        now = _utcnow()
        conn = self._conn()
        try:
            for provider, spec in DEFAULT_PROVIDERS.items():
                conn.execute(
                    """INSERT OR IGNORE INTO provider_registry
                       (provider, label, base_url, key_ciphertext, created_at, updated_at)
                       VALUES (?, ?, ?, NULL, ?, ?)""",
                    (provider, spec["label"], spec["base_url"], now, now),
                )
            for role, route in DEFAULT_ROUTES.items():
                conn.execute(
                    """INSERT OR IGNORE INTO provider_routes
                       (role, provider, model, mode, approved, fallback_json, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (role, route["provider"], route["model"], route["mode"],
                     1 if route.get("approved", True) else 0,
                     json.dumps(route.get("fallback") or []), now),
                )
            # Retired NVIDIA models must not leave existing routes permanently
            # broken after an upgrade.
            retired = {
                "meta/llama-3.3-70b-instruct": "nvidia/nemotron-3-ultra-550b-a55b",
                "meta/llama-3.2-90b-vision-instruct": "nvidia/nemotron-3.5-super-vl-120b-a12b",
                "qwen/qwen2.5-coder-32b-instruct": "poolside/laguna-xs-2.1",
            }
            for old_model, new_model in retired.items():
                conn.execute(
                    "UPDATE provider_routes SET model=?, updated_at=? WHERE model=?",
                    (new_model, now, old_model),
                )
            # Old non-text defaults pointed at models the providers do not
            # expose. Move them to the AtlasCloud generation catalog.
            route_migrations = {
                "black-forest-labs/flux.1-dev": (
                    "atlascloud", "black-forest-labs/flux-3/text-to-image", "paid"),
                "stable-audio-open-1.0": (
                    "atlascloud", "elevenlabs/music-v2.5/text-to-music", "paid"),
            }
            for old_model, (provider, new_model, mode) in route_migrations.items():
                conn.execute(
                    """UPDATE provider_routes
                       SET provider=?, model=?, mode=?, updated_at=?
                       WHERE model=?""",
                    (provider, new_model, mode, now, old_model),
                )
            conn.commit()
        finally:
            conn.close()

    # -- providers and keys ------------------------------------------------
    def list_providers(self) -> list[dict]:
        conn = self._conn()
        try:
            rows = {r["provider"]: dict(r) for r in conn.execute(
                "SELECT * FROM provider_registry"
            ).fetchall()}
        finally:
            conn.close()
        out = []
        for provider, spec in DEFAULT_PROVIDERS.items():
            row = rows.get(provider, {})
            cli = claude_cli.status() if spec["auth"] == "cli" else None
            out.append({
                "provider": provider,
                "label": row.get("label") or spec["label"],
                "base_url": row.get("base_url") or spec["base_url"],
                "configured": cli["ready"] if cli else bool(row.get("key_ciphertext")),
                **({"message": cli["message"]} if cli else {}),
                "requires_key": spec["auth"] not in KEYLESS_AUTH,
                "auth": spec["auth"],
                "updated_at": row.get("updated_at"),
            })
        for provider, row in rows.items():
            if provider in DEFAULT_PROVIDERS:
                continue
            out.append({
                "provider": provider,
                "label": row.get("label") or provider,
                "base_url": row.get("base_url"),
                "configured": bool(row.get("key_ciphertext")),
                "requires_key": True,
                "auth": "bearer",
                "updated_at": row.get("updated_at"),
            })
        return out

    def configure_provider(self, provider: str, api_key: str,
                           base_url: str | None = None,
                           label: str | None = None) -> dict:
        if not PROVIDER_RE.match(provider or ""):
            raise ValueError("invalid provider id")
        spec = DEFAULT_PROVIDERS.get(provider, {})
        if spec.get("auth") == "cli":
            raise ValueError(f"DEX stores nothing for the Claude CLI; {claude_cli.SIGN_IN}")
        requires_key = spec.get("auth", "bearer") not in KEYLESS_AUTH
        if requires_key and not (api_key or "").strip():
            raise ValueError("api_key is required")
        url = (base_url or spec.get("base_url") or "").strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("base_url must be http(s)")
        ciphertext = encrypt_secret(api_key.strip()) if (api_key or "").strip() else None
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO provider_registry
                   (provider, label, base_url, key_ciphertext, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(provider) DO UPDATE SET
                     label=excluded.label, base_url=excluded.base_url,
                     key_ciphertext=COALESCE(excluded.key_ciphertext, provider_registry.key_ciphertext),
                     updated_at=excluded.updated_at""",
                (provider, label or spec.get("label") or provider, url, ciphertext, now, now),
            )
            conn.commit()
        finally:
            conn.close()
        return next(p for p in self.list_providers() if p["provider"] == provider)

    def remove_provider(self, provider: str) -> None:
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE provider_registry SET key_ciphertext = NULL, updated_at = ? WHERE provider = ?",
                (_utcnow(), provider),
            )
            conn.commit()
        finally:
            conn.close()

    def get_key(self, provider: str) -> str | None:
        """Internal only. Never expose this through an API or log."""
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT key_ciphertext FROM provider_registry WHERE provider = ?",
                (provider,),
            ).fetchone()
        finally:
            conn.close()
        if not row or not row["key_ciphertext"]:
            return None
        return decrypt_secret(row["key_ciphertext"])

    def has_key(self, provider: str) -> bool:
        """True when a key is stored, without decrypting it."""
        if not provider:
            return False
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT key_ciphertext FROM provider_registry WHERE provider = ?",
                (provider,),
            ).fetchone()
        finally:
            conn.close()
        return bool(row and row["key_ciphertext"])

    def is_configured(self, provider: str) -> bool:
        if not provider:
            return False
        spec = DEFAULT_PROVIDERS.get(provider, {})
        if spec.get("auth") == "cli":
            cli = claude_cli.status()  # a PC too busy to say so does not mean that nobody is signed in
            return bool(cli["ready"] or cli.get("unsure"))
        if spec.get("auth", "bearer") == "none":
            return True
        return bool(self.get_key(provider))

    def resolve_route(self, role: str, document: dict | None = None) -> dict:
        """Effective route: blueprint override, retired fallback, key state."""
        routes = self.get_routes()
        route = routes.get(role) or {}
        blueprint_route = ((((document or {}).get("production") or {})
                            .get("providers") or {}).get("roles") or {}).get(role) or {}
        provider = blueprint_route.get("provider") or route.get("provider") or ""
        model = blueprint_route.get("model") or route.get("model")
        if model in RETIRED_MODELS:
            # Old project blueprints pinned models that providers have retired.
            provider = route.get("provider") or provider
            model = route.get("model") or model
        mode = model_catalog.billing_mode(
            provider, blueprint_route.get("mode") or route.get("mode") or "paid", model)
        configured = self.is_configured(provider)
        return {
            "role": role,
            "provider": provider or None,
            "model": model,
            "mode": mode,
            "configured": configured,
            "reason": ("" if configured
                       else f"{provider or role} key is not configured"),
        }

    def _provider_row(self, provider: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM provider_registry WHERE provider = ?", (provider,)
            ).fetchone()
        finally:
            conn.close()
        if row:
            return dict(row)
        spec = DEFAULT_PROVIDERS.get(provider)
        if not spec:
            raise KeyError(provider)
        return {"provider": provider, "label": spec["label"], "base_url": spec["base_url"],
                "key_ciphertext": None, "auth": spec["auth"]}

    def _headers(self, provider: str, key: str | None) -> dict:
        spec = DEFAULT_PROVIDERS.get(provider, {})
        auth = spec.get("auth", "bearer")
        common = {"User-Agent": "CintiDEX/1.0", "Accept": "application/json"}
        if auth == "anthropic":
            return {"x-api-key": key or "", "anthropic-version": "2023-06-01",
                    **common}
        if auth == "none":
            return common
        return {"Authorization": f"Bearer {key or ''}", **common}

    def _models_url(self, provider: str) -> str:
        row = self._provider_row(provider)
        spec = DEFAULT_PROVIDERS.get(provider, {})
        base = (row.get("base_url") or spec.get("base_url", "")).rstrip("/")
        if provider == "typesafe" and not base.endswith("/v1"):
            base += "/v1"
        if provider == "atlascloud":
            # AtlasCloud's detailed catalog lists text, image, 3D, audio, and
            # video models; /v1/models only lists text.
            return "https://api.atlascloud.ai/api/v1/models"
        return base + "/models" + ("?limit=1000" if provider == "anthropic" else "")

    def _models_request(self, provider: str) -> tuple[bool, int, int, str]:
        row = self._provider_row(provider)
        spec = DEFAULT_PROVIDERS.get(provider, {})
        requires_key = spec.get("auth", "bearer") not in KEYLESS_AUTH
        key = self.get_key(provider)
        if requires_key and not key:
            return False, 0, 0, "key not configured"
        url = self._models_url(provider)
        try:
            status, body = self.http_get(url, self._headers(provider, key), 10.0)
        except Exception as exc:  # noqa: BLE001 - error text is redacted
            return False, 0, 0, _redact(f"connection failed: {exc}", key)
        text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
        models: list = []
        try:
            payload = json.loads(text)
            if isinstance(payload, dict):
                models = payload.get("data") or payload.get("models") or []
        except Exception:
            models = []
        count = len(models) if isinstance(models, list) else 0
        if 200 <= status < 300:
            return True, status, count, f"connected; {count} model(s) discovered"
        return False, status, count, _redact(f"HTTP {status}: {text[:300]}", key)

    def test_connection(self, provider: str) -> dict:
        if provider == "claude-cli":
            # Only a real reply proves the sign-in still works: the CLI reports
            # "logged in" even after its session has expired.
            claude_cli.status(refresh=True)
            try:
                claude_cli.complete([{"role": "user", "content": "Reply with OK."}],
                                    model="haiku", effort="low")
            except claude_cli.ClaudeCliError as exc:
                return {"provider": provider, "ok": False, "status": 0,
                        "model_count": 0, "message": str(exc)}
            if claude_cli.resting():
                return {"provider": provider, "ok": False, "status": 0,
                        "model_count": 0, "message": claude_cli.resting()}
            return {"provider": provider, "ok": True, "status": 200, "model_count": 0,
                    "message": "replied; uses your Claude plan's limits, not API billing"}
        ok, status, count, message = self._models_request(provider)
        return {"provider": provider, "ok": ok, "status": status,
                "model_count": count, "message": message}

    def _cli_catalog(self) -> list[dict]:
        """The CLI cannot list models, so reuse Anthropic's list when a key exists."""
        entries: list[dict] = []
        if self.has_key("anthropic"):
            try:
                entries = self.catalog("anthropic")
            except Exception:  # noqa: BLE001 - fall back to the built-in list
                entries = []
        return model_catalog.cli_entries(entries)

    def discover_models(self, provider: str) -> dict:
        if provider == "claude-cli":
            entries = self._cli_catalog()
            self._catalogs[provider] = (
                time.monotonic(), str(self._provider_row(provider).get("updated_at")), entries)
            return {"provider": provider, "models": [e["id"] for e in entries],
                    "catalog": entries}
        row = self._provider_row(provider)
        spec = DEFAULT_PROVIDERS.get(provider, {})
        requires_key = spec.get("auth", "bearer") not in KEYLESS_AUTH
        key = self.get_key(provider)
        if requires_key and not key:
            raise ValueError("key not configured")
        url = self._models_url(provider)
        status, body = self.http_get(url, self._headers(provider, key), 10.0)
        text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
        if not 200 <= status < 300:
            raise RuntimeError(_redact(f"HTTP {status}: {text[:300]}", key))
        payload = json.loads(text) if text else {}
        models = payload.get("data") or payload.get("models") or [] if isinstance(payload, dict) else []
        ids = []
        for model in models if isinstance(models, list) else []:
            if isinstance(model, dict):
                mid = model.get("id") or model.get("name") or model.get("model")
                if mid:
                    ids.append(str(mid))
        catalog = model_catalog.build(provider, models)
        self._catalogs[provider] = (time.monotonic(), str(row.get("updated_at")), catalog)
        return {"provider": provider, "models": ids, "catalog": catalog}

    def catalog(self, provider: str, *, refresh: bool = False) -> list[dict]:
        """Picker entries for a provider, cached briefly."""
        cached = self._catalogs.get(provider)
        stamp = str(self._provider_row(provider).get("updated_at"))
        if (not refresh and cached and cached[1] == stamp
                and time.monotonic() - cached[0] < CATALOG_TTL_SECONDS):
            return cached[2]
        return self.discover_models(provider)["catalog"]

    def model_settings(self, provider: str, model: str) -> dict:
        """Settings one model accepts, as reported by its provider."""
        entry = next((e for e in self.catalog(provider) if e["id"] == model), None)
        if entry is None:
            raise ValueError(f"{provider} does not list the model '{model}'")
        settings = entry["settings"]
        url = entry.get("schema_url") or ""
        if url.startswith(ATLAS_SCHEMA_PREFIX):
            if url not in self._schemas:
                # Public file: no credentials are sent.
                status, body = self.http_get(url, {"User-Agent": "CintiDEX/1.0"}, 10.0)
                if not 200 <= status < 300:
                    raise RuntimeError(f"settings schema HTTP {status}")
                self._schemas[url] = model_catalog.settings_from_schema(json.loads(body))
            settings = self._schemas[url]
        return {"provider": provider, "model": model, "settings": settings}

    def _route_for(self, role: str, provider: str, model: str) -> dict:
        """The saved route for this exact model: the role's own, else any role's.

        Guided Create can run a model that was picked for another role, so its
        settings and billing mode must follow the model, not the role.
        """
        routes = self.get_routes()
        candidates = [routes.get(role) or {}, *routes.values()]
        return next((r for r in candidates
                     if r.get("provider") == provider and r.get("model") == model), {})

    def _media_options(self, role: str, provider: str, model: str) -> dict:
        options = self._route_for(role, provider, model).get("options") or {}
        return {k: v for k, v in options.items() if k not in ("effort", "speed")}

    # -- text completion ---------------------------------------------------
    def complete(self, role: str, messages: list[dict], *, max_tokens: int = 1200,
                 temperature: float = 0.4, timeout: float = 90.0,
                 provider: str | None = None, model: str | None = None, effort: str | None = None) -> dict:
        """One server-side text completion for a routed role.

        Keys never leave the server. Redirects are refused so an Authorization
        header cannot be forwarded to another host. Supports OpenAI-compatible
        chat completions, Anthropic's Messages API and the Claude CLI. A
        message's content is text, or a list of text blocks and ``image_part``s.
        ``effort``: how long Claude on the plan thinks about it, unless the owner set that himself.
        """
        routes = self.get_routes()
        route = routes.get(role)
        if not route and not provider:
            raise ProviderError(f"role '{role}' has no provider route", cost_usd=0.0)
        route = route or {}
        provider = provider or route.get("provider") or "unknown"
        model = model or route.get("model") or ""
        if not model:
            raise ProviderError(f"role '{role}' has no model", cost_usd=0.0)
        if provider == "claude-cli":
            return self._complete_cli(role, messages, model, timeout, effort)
        row = self._provider_row(provider)
        spec = DEFAULT_PROVIDERS.get(provider, {})
        requires_key = spec.get("auth", "bearer") not in KEYLESS_AUTH
        key = self.get_key(provider)
        if requires_key and not key:
            raise ProviderError(f"{provider} key is not configured", cost_usd=0.0)
        base = (row.get("base_url") or spec.get("base_url") or "").rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise ProviderError(f"{provider} has no valid base URL", cost_usd=0.0)
        headers = {**self._headers(provider, key), "Content-Type": "application/json"}
        anthropic = spec.get("auth") == "anthropic"
        matched = self._route_for(role, provider, model)
        options = matched.get("options") or {}
        mode = model_catalog.billing_mode(provider, matched.get("mode") or route.get("mode"), model)
        if anthropic:
            system = "\n".join(
                _split_content(message.get("content"))[0] for message in messages
                if message.get("role") == "system"
            )
            chat = [
                {"role": message.get("role"), "content": message.get("content")}
                for message in messages
                if message.get("role") in ("user", "assistant")
            ]
            while chat and chat[0]["role"] == "assistant":
                chat.pop(0)  # the API requires the first turn to be the user's
            effort = options.get("effort")
            room, floor = ANTHROPIC_EFFORT_ROOM[effort or "medium"]
            timeout = max(float(timeout), floor)
            # No temperature: current Claude models reject it.
            payload = {
                "model": model,
                "max_tokens": max_tokens + room,
                "messages": chat,
            }
            if effort:
                payload["output_config"] = {"effort": effort}
            if options.get("speed") == "fast" and model_catalog.supports_fast(provider, model):
                payload["speed"] = "fast"
            if system:
                payload["system"] = system
            url = base + "/messages"
        else:
            payload = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            url = base + "/chat/completions"
        try:
            status, raw = self.http_post(url, headers, json.dumps(payload).encode("utf-8"),
                                         timeout)
            if status == 429 and payload.pop("speed", None):
                # Fast mode has its own rate limit; standard speed still works.
                status, raw = self.http_post(
                    url, headers, json.dumps(payload).encode("utf-8"), timeout)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(_redact(f"provider unreachable: {exc}", key)) from None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        if not 200 <= status < 300:
            raise ProviderError(_redact(f"provider HTTP {status}: {text[:500]}", key),
                                cost_usd=0.0 if 400 <= status < 500 else None)
        try:
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except ValueError:
            raise ProviderError("provider returned invalid JSON") from None
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        choices = [item for item in data.get("choices") or [] if isinstance(item, dict)]
        if anthropic:
            blocks = data.get("content") or []
            output = "".join(
                str(block.get("text") or "") for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
        else:
            message = choices[0].get("message") if choices else {}
            output = str(message.get("content") or "") if isinstance(message, dict) else ""
        truncated = (data.get("stop_reason") == "max_tokens" if anthropic else
                     bool(choices) and choices[0].get("finish_reason") == "length")
        # None when DEX does not know this model's price or how much it wrote.
        cost = model_catalog.text_cost(
            provider, model, usage,
            str(usage.get("speed") or payload.get("speed") or "standard")) if any(
                usage.get(key) is not None for key in ("input_tokens", "output_tokens")) else None
        # From here on the service has worked for its money, also when the answer is of no use.
        if anthropic and data.get("stop_reason") == "refusal":
            category = (data.get("stop_details") or {}).get("category") or "unspecified"
            raise ProviderError(f"{model} declined this request (category: {category})",
                                cost_usd=cost, usage=usage)
        if not output.strip():
            raise ProviderError(
                f"{model} used its whole token allowance thinking; choose a lower strength"
                if truncated else "provider returned an empty completion",
                cost_usd=cost, usage=usage)
        return {
            "text": output,
            "provider": provider,
            "model": model,
            "mode": mode,
            "usage": usage,
            "cost_usd": cost,
            "options": options,
            "status": status,
            "truncated": truncated,
        }

    def _complete_cli(self, role: str, messages: list[dict], model: str,
                      timeout: float, effort: str | None = None) -> dict:
        options = self._route_for(role, "claude-cli", model).get("options") or {}
        if effort and role in QUICK_ROLES:
            options = {**options, "effort": effort}
        pictures: list[dict] = []
        plain = []
        for message in messages:
            text, found = _split_content(message.get("content"), len(pictures))
            pictures += found
            plain.append({**message, "content": text})
        extra = {"runner": _cli_picture_runner(pictures)} if pictures else {}
        try:
            done = claude_cli.complete(plain, model=model, effort=options.get("effort") or effort,
                                       timeout=timeout, **extra)
        except claude_cli.ClaudeCliError as exc:
            raise ProviderError(str(exc), cost_usd=0.0) from None
        if not done["text"].strip():
            raise ProviderError("provider returned an empty completion", cost_usd=done.get("extra_usd") or 0.0)
        return {"text": done["text"], "provider": "claude-cli", "model": model,
                "mode": "subscription", "usage": done["usage"], "cost_usd": done.get("extra_usd") or 0.0,
                "api_equivalent_usd": done["api_equivalent_usd"],
                "options": options, "status": 200, "truncated": done["stop_reason"] == "max_tokens"}

    # -- image generation --------------------------------------------------
    def generate_image(self, prompt: str, *, role: str = "image_generator",
                       count: int = 1, aspect_ratio: str = "16:9",
                       resolution: str = "1k", model: str | None = None,
                       provider: str | None = None, timeout: float = 180.0) -> dict:
        """Generate images through AtlasCloud's model_run/prediction API."""
        routes = self.get_routes()
        route = routes.get(role) or {}
        provider = provider or route.get("provider") or "unknown"
        model = model or route.get("model") or ""
        if provider != "atlascloud":
            raise ProviderError(
                f"image generation is not implemented for provider '{provider}'")
        if not model:
            raise ProviderError(f"role '{role}' has no image model")
        key = self.get_key(provider)
        if not key:
            raise ProviderError(f"{provider} key is not configured")
        headers = {**self._headers(provider, key), "Content-Type": "application/json"}
        base = "https://api.atlascloud.ai"
        payload = {
            "model": model,
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "enable_prompt_expansion": False,
            "output_format": "png",
            "safety_tolerance": 2,
            **self._media_options(role, provider, model),
        }
        outputs: list[str] = []
        request_ids: list[str] = []
        for _ in range(max(1, min(8, int(count)))):
            status, raw = self.http_post(
                base + "/api/v1/model/generateImage", headers,
                json.dumps(payload).encode("utf-8"), timeout)
            text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            if not 200 <= status < 300:
                raise ProviderError(_redact(f"image HTTP {status}: {text[:500]}", key))
            try:
                envelope = json.loads(text)
            except json.JSONDecodeError:
                raise ProviderError("image provider returned invalid JSON") from None
            data = envelope.get("data") if isinstance(envelope, dict) else None
            data = data if isinstance(data, dict) else envelope
            request_id = str(data.get("id") or "")
            if request_id:
                request_ids.append(request_id)
            def fail(msg):
                raise ProviderError(_redact(msg, key))

            def fetch(rid):
                rs, rr = self.http_get(base + f"/api/v1/model/prediction/{rid}",
                                       self._headers(provider, key), 30.0)
                rt = rr.decode("utf-8", errors="replace") if isinstance(rr, bytes) else str(rr)
                if not 200 <= rs < 300:
                    raise ProviderError(_redact(f"image poll HTTP {rs}: {rt[:500]}", key))
                return json.loads(rt)

            data = atlas_client.poll(fetch, data, request_id,
                                     label="image generation",
                                     success={"completed"}, failure={"failed"},
                                     interval=2.0, timeout=timeout, floor=10.0, fail=fail)
            found = data.get("outputs") or []
            outputs.extend(str(url) for url in found if url)
        if not outputs:
            raise ProviderError("image provider returned no image URLs")
        return {
            "provider": provider,
            "model": model,
            "outputs": outputs,
            "request_ids": request_ids,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "status": "completed",
        }

    # -- 3D generation -----------------------------------------------------
    def generate_3d(self, prompt: str, *, role: str = "model_3d",
                    mode: str = "full", geometry_resolution: str = "standard",
                    texture_resolution: str = "2k",
                    output_format: tuple[str, ...] | list[str] = ("glb",),
                    should_remesh: bool = False,
                    target_polycount: int | None = None,
                    model: str | None = None,
                    provider: str | None = None,
                    timeout: float = 900.0) -> dict:
        """Generate a 3D mesh through AtlasCloud's async model endpoint.

        AtlasCloud routes text-to-3D models through the same
        ``/api/v1/model/generateImage`` submit endpoint and the normal
        prediction poll endpoint. The configured ``model_3d`` route decides
        which provider/model is used.
        """
        routes = self.get_routes()
        route = routes.get(role) or DEFAULT_ROUTES.get(role) or {}
        provider = provider or route.get("provider") or "unknown"
        model = model or route.get("model") or ""
        if not model:
            raise ProviderError(f"role '{role}' has no 3D model")
        if provider == "nvidia":
            if "trellis" not in model.lower():
                raise ProviderError(
                    "NVIDIA 3D route supports TRELLIS models only")
            key = self.get_key(provider)
            if not key:
                raise ProviderError("nvidia key is not configured")
            headers = {**self._headers(provider, key),
                       "Content-Type": "application/json"}
            text_prompt = str(prompt or "").strip()
            if not text_prompt:
                raise ProviderError("a 3D prompt is required")
            payload = {
                "mode": "text",
                "prompt": text_prompt[:77],
                "output_format": "glb",
                "seed": 0,
            }
            status, raw = self.http_post(
                "https://ai.api.nvidia.com/v1/genai/microsoft/trellis",
                headers, json.dumps(payload).encode("utf-8"), 300.0)
            body = (raw.decode("utf-8", errors="replace")
                    if isinstance(raw, bytes) else str(raw))
            if not 200 <= status < 300:
                raise ProviderError(_redact(
                    f"TRELLIS HTTP {status}: {body[:500]}", key))
            try:
                envelope = json.loads(body)
            except json.JSONDecodeError:
                raise ProviderError("TRELLIS returned invalid JSON") from None
            artifacts = (envelope.get("artifacts")
                         or (envelope.get("data") or {}).get("artifacts")
                         or [])
            if not artifacts:
                raise ProviderError("TRELLIS returned no artifacts")
            artifact = artifacts[0]
            finish = str(artifact.get("finishReason") or "").upper()
            if finish and finish != "SUCCESS":
                raise ProviderError(f"TRELLIS stopped with {finish}")
            encoded = str(artifact.get("base64") or "")
            if encoded.startswith("data:"):
                encoded = encoded.split(",", 1)[-1]
            if not encoded:
                raise ProviderError("TRELLIS returned an empty mesh")
            try:
                content = base64.b64decode(encoded)
            except Exception as exc:  # noqa: BLE001
                raise ProviderError(f"TRELLIS mesh decode failed: {exc}") from exc
            return {
                "provider": "nvidia",
                "model": model,
                "outputs": [],
                "content": [content],
                "request_ids": [],
                "status": "completed",
                "encoding": "base64",
            }
        if provider != "atlascloud":
            raise ProviderError(
                f"3D generation is not implemented for provider '{provider}'")
        key = self.get_key(provider)
        if not key:
            raise ProviderError(f"{provider} key is not configured")
        headers = {**self._headers(provider, key), "Content-Type": "application/json"}
        base = "https://api.atlascloud.ai"
        payload = {
            "model": model,
            "prompt": prompt,
            "mode": mode,
            "geometry_resolution": geometry_resolution,
            "should_remesh": bool(should_remesh),
            "topology": "triangle",
            "texture_resolution": texture_resolution,
            "output_format": list(output_format),
        }
        if target_polycount:
            payload["target_polycount"] = int(target_polycount)
        payload.update(self._media_options(role, provider, model))
        status, raw = self.http_post(
            base + "/api/v1/model/generateImage", headers,
            json.dumps(payload).encode("utf-8"), 180.0)
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        if not 200 <= status < 300:
            raise ProviderError(_redact(f"3D HTTP {status}: {text[:500]}", key))
        try:
            envelope = json.loads(text)
        except json.JSONDecodeError:
            raise ProviderError("3D provider returned invalid JSON") from None
        data = envelope.get("data") if isinstance(envelope, dict) else None
        data = data if isinstance(data, dict) else envelope
        request_id = str(data.get("id") or "")
        request_ids = [request_id] if request_id else []
        def fail(msg):
            raise ProviderError(_redact(msg, key))

        def fetch(rid):
            rs, rr = self.http_get(base + f"/api/v1/model/prediction/{rid}",
                                   self._headers(provider, key), 30.0)
            rt = rr.decode("utf-8", errors="replace") if isinstance(rr, bytes) else str(rr)
            if not 200 <= rs < 300:
                raise ProviderError(_redact(f"3D poll HTTP {rs}: {rt[:500]}", key))
            try:
                return json.loads(rt)
            except json.JSONDecodeError:
                raise ProviderError("3D poll returned invalid JSON") from None

        data = atlas_client.poll(fetch, data, request_id,
                                 label="3D generation",
                                 success={"completed", "succeeded", "success"},
                                 failure={"failed", "error", "cancelled", "canceled"},
                                 interval=3.0, timeout=timeout, floor=30.0, fail=fail)
        outputs = _3d_output_urls(data.get("outputs") or data.get("output"))
        if not outputs:
            raise ProviderError("3D provider returned no output URLs")
        return {
            "provider": provider,
            "model": model,
            "outputs": outputs,
            "request_ids": request_ids,
            "status": "completed",
            "mode": mode,
            "output_format": list(output_format),
        }

    # -- audio generation --------------------------------------------------
    def generate_audio(self, prompt: str, *, role: str = "sfx_generator",
                       duration_seconds: float = 5.0,
                       output_format: str = "mp3",
                       model: str | None = None,
                       provider: str | None = None,
                       timeout: float = 180.0) -> dict:
        """Generate audio through AtlasCloud's asynchronous generateAudio API."""
        routes = self.get_routes()
        route = routes.get(role) or DEFAULT_ROUTES.get(role) or {}
        provider = provider or route.get("provider") or "unknown"
        model = model or route.get("model") or ""
        if provider != "atlascloud":
            raise ProviderError(
                f"audio generation is not implemented for provider '{provider}'")
        if not model:
            raise ProviderError(f"role '{role}' has no audio model")
        key = self.get_key(provider)
        if not key:
            raise ProviderError(f"{provider} key is not configured")
        headers = {**self._headers(provider, key), "Content-Type": "application/json"}
        base = "https://api.atlascloud.ai"
        duration = max(1.0, min(22.0, float(duration_seconds or 5.0)))

        options = self._media_options(role, provider, model)

        def submit(field: str) -> tuple[int, str]:
            body = {"model": model, field: prompt,
                    "duration_seconds": duration,
                    "output_format": output_format, **options}
            status, raw = self.http_post(
                base + "/api/v1/model/generateAudio", headers,
                json.dumps(body).encode("utf-8"), timeout)
            text = (raw.decode("utf-8", errors="replace")
                    if isinstance(raw, bytes) else str(raw))
            return status, text

        status, text = submit("prompt")
        if status in (400, 422) and "text" in text.lower():
            # ElevenLabs sound-effect models call the description ``text``.
            status, text = submit("text")
        if not 200 <= status < 300:
            raise ProviderError(_redact(f"audio HTTP {status}: {text[:500]}", key))
        try:
            envelope = json.loads(text)
        except json.JSONDecodeError:
            raise ProviderError("audio provider returned invalid JSON") from None
        data = envelope.get("data") if isinstance(envelope, dict) else None
        data = data if isinstance(data, dict) else envelope
        request_id = str(data.get("id") or "")
        def fail(msg):
            raise ProviderError(_redact(msg, key))

        def fetch(rid):
            rs, rr = self.http_get(base + f"/api/v1/model/prediction/{rid}",
                                   self._headers(provider, key), 30.0)
            rt = rr.decode("utf-8", errors="replace") if isinstance(rr, bytes) else str(rr)
            if not 200 <= rs < 300:
                raise ProviderError(_redact(f"audio poll HTTP {rs}: {rt[:500]}", key))
            return json.loads(rt)

        data = atlas_client.poll(fetch, data, request_id,
                                 label="audio generation",
                                 success={"completed"}, failure={"failed"},
                                 interval=2.0, timeout=timeout, floor=10.0, fail=fail)
        outputs = [str(url) for url in (data.get("outputs") or []) if url]
        if not outputs:
            raise ProviderError("audio provider returned no audio URLs")
        return {
            "provider": provider,
            "model": model,
            "outputs": outputs,
            "request_ids": [request_id] if request_id else [],
            "duration_seconds": duration,
            "status": "completed",
        }

    # -- routing -----------------------------------------------------------    # -- routing -----------------------------------------------------------
    def get_routes(self) -> dict:
        conn = self._conn()
        try:
            rows = conn.execute("SELECT * FROM provider_routes ORDER BY role").fetchall()
        finally:
            conn.close()
        out = {}
        for row in rows:
            out[row["role"]] = {
                "provider": row["provider"],
                "model": row["model"],
                "mode": model_catalog.billing_mode(row["provider"], row["mode"], row["model"]),
                "approved": bool(row["approved"]),
                "fallback": json.loads(row["fallback_json"] or "[]"),
                "options": json.loads(row["options_json"] or "{}"),
            }
        return out

    def set_routes(self, routes: dict) -> dict:
        if not isinstance(routes, dict) or not routes:
            raise ValueError("routes must be a non-empty object")
        known_providers = {p["provider"] for p in self.list_providers()}
        now = _utcnow()
        conn = self._conn()
        try:
            for role, route in routes.items():
                if not isinstance(route, dict):
                    raise ValueError(f"route '{role}' must be an object")
                provider = route.get("provider")
                model = route.get("model")
                mode = route.get("mode")
                if provider not in known_providers:
                    raise ValueError(f"unknown provider '{provider}' for role '{role}'")
                if not isinstance(model, str) or not model.strip():
                    raise ValueError(f"model is required for role '{role}'")
                if mode not in MODES:
                    raise ValueError(f"mode for role '{role}' must be one of {', '.join(MODES)}")
                fallback = route.get("fallback") or []
                if not isinstance(fallback, list):
                    raise ValueError("fallback must be a list")
                try:
                    options = model_catalog.validate_options(route.get("options"))
                except ValueError as exc:
                    raise ValueError(f"role '{role}': {exc}") from None
                conn.execute(
                    """INSERT INTO provider_routes
                       (role, provider, model, mode, approved, fallback_json, updated_at,
                        options_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(role) DO UPDATE SET
                         provider=excluded.provider, model=excluded.model,
                         mode=excluded.mode, approved=excluded.approved,
                         fallback_json=excluded.fallback_json,
                         updated_at=excluded.updated_at,
                         options_json=excluded.options_json""",
                    (role, provider, model.strip(),
                     model_catalog.billing_mode(provider, mode, model.strip()),
                     1 if route.get("approved", True) else 0,
                     json.dumps(fallback), now, json.dumps(options)),
                )
            conn.commit()
        finally:
            conn.close()
        return self.get_routes()

    # -- spend ledger ------------------------------------------------------
    def _summary(self, conn: sqlite3.Connection, project_id: str) -> dict:
        rows = conn.execute(
            """SELECT category, provider,
                      CASE WHEN actual_cost IS NOT NULL THEN actual_cost
                           WHEN status = 'reserved' THEN estimated_cost
                           ELSE 0 END AS cost
               FROM spend_ledger
               WHERE project_id = ?
                 AND (status IN ('reserved', 'completed')
                      OR (status = 'failed' AND actual_cost IS NOT NULL))""",
            (project_id,),
        ).fetchall()
        total = 0.0
        by_category: dict[str, float] = {}
        by_provider: dict[str, float] = {}
        for row in rows:
            cost = float(row["cost"] or 0)
            total += cost
            by_category[row["category"]] = by_category.get(row["category"], 0.0) + cost
            by_provider[row["provider"]] = by_provider.get(row["provider"], 0.0) + cost
        return {"total": round(total, 6), "by_category": by_category, "by_provider": by_provider}

    def spend_summary(self, project_id: str) -> dict:
        conn = self._conn()
        try:
            return self._summary(conn, project_id)
        finally:
            conn.close()

    def list_spend(self, project_id: str) -> dict:
        conn = self._conn()
        try:
            rows = conn.execute(
                """SELECT * FROM spend_ledger WHERE project_id = ?
                   ORDER BY id DESC""",
                (project_id,),
            ).fetchall()
            summary = self._summary(conn, project_id)
        finally:
            conn.close()
        return {"entries": [dict(r) for r in rows], "summary": summary}

    def reserve(self, blueprint: dict, *, project_id: str, job_id: str,
                role: str, category: str, estimated_cost: float,
                note: str = "", provider_override: str | None = None,
                model_override: str | None = None) -> dict:
        if not job_id or not isinstance(job_id, str):
            raise ValueError("job_id is required")
        estimated = _num(estimated_cost)
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM spend_ledger WHERE project_id = ? AND job_id = ?",
                (project_id, job_id),
            ).fetchone()
            if existing:
                raise ValueError(f"job '{job_id}' already has a reservation")
            spent = self._summary(conn, project_id)
            decision = evaluate_budget(
                blueprint, role=role, category=category,
                estimated_cost=estimated, spent=spent,
                provider_override=provider_override,
                model_override=model_override,
            )
            if not decision.get("allowed"):
                conn.rollback()
                raise BudgetBlocked(decision)
            route = (((blueprint or {}).get("production") or {}).get("providers") or {}).get("roles", {}).get(role) or {}
            conn.execute(
                """INSERT INTO spend_ledger
                   (project_id, job_id, role, provider, model, category,
                    estimated_cost, actual_cost, status, note, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 'reserved', ?, ?, ?)""",
                (project_id, job_id, role, decision.get("provider") or provider_override or route.get("provider") or "unknown",
                 model_override or route.get("model") or "unknown", category, estimated, note, now, now),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return {"decision": decision, "job_id": job_id,
                "status": "reserved", "estimated_cost": estimated}

    def settle(self, project_id: str, job_id: str, actual_cost: float,
               status: str = "completed", note: str = "") -> dict:
        if status not in ("completed", "failed", "void"):
            raise ValueError("status must be completed, failed, or void")
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM spend_ledger WHERE project_id = ? AND job_id = ?",
                (project_id, job_id),
            ).fetchone()
            if not row:
                raise KeyError(job_id)
            cost = _num(actual_cost)
            if status == "void":
                cost = 0.0
            conn.execute(
                """UPDATE spend_ledger
                   SET actual_cost = ?, status = ?, note = ?, updated_at = ?
                   WHERE project_id = ? AND job_id = ?""",
                (cost, status, note, _utcnow(), project_id, job_id),
            )
            conn.commit()
        finally:
            conn.close()
        return {"job_id": job_id, "status": status, "actual_cost": cost,
                "summary": self.spend_summary(project_id)}

    def void(self, project_id: str, job_id: str, note: str = "") -> dict:
        return self.settle(project_id, job_id, 0.0, status="void", note=note)


ProviderHttp = Callable[[str, dict, float], tuple[int, bytes]]