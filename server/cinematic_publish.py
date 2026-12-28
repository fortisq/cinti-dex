"""Approval-gated cinematic publishing.

The only enabled destination is a local review export. YouTube and TikTok are
recognised but blocked until credentials and a real upload adapter are
configured. Nothing is uploaded to a NAS or a platform silently.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cinematic_pack

SCHEMA = "cinti-dex.cinematic-publish/1"
LOCAL_PLATFORM = "local_review"
PLATFORMS: dict[str, dict[str, Any]] = {
    "local_review": {
        "label": "Local review",
        "enabled": True,
        "credential_env": None,
        "note": "Copies the approved pack into a local review folder; no public upload.",
    },
    "youtube": {
        "label": "YouTube",
        "enabled": False,
        "credential_env": "DEX_YOUTUBE_TOKEN",
        "note": "Requires OAuth credentials and an upload adapter.",
    },
    "tiktok": {
        "label": "TikTok",
        "enabled": False,
        "credential_env": "DEX_TIKTOK_TOKEN",
        "note": "Requires a developer app, credentials, and an upload adapter.",
    },
}


class PublishError(RuntimeError):
    pass


class PublishBlocked(PublishError):
    pass


from dex_util import utcnow as _utcnow

def _root(project_dir: Path) -> Path:
    return (project_dir / "delivery" / "published").resolve()


def _safe_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip()).strip("-._")


def platform_status() -> list[dict]:
    items = []
    for platform_id, spec in PLATFORMS.items():
        env = spec.get("credential_env")
        items.append({
            "id": platform_id,
            "label": spec["label"],
            "enabled": bool(spec["enabled"]),
            "credential_env": env,
            "credentials_configured": bool(os.environ.get(env)) if env else None,
            "note": spec["note"],
        })
    return items


def _validate(job: dict) -> tuple[str, dict]:
    platform = str(job.get("platform") or "")
    spec = PLATFORMS.get(platform)
    if spec is None:
        raise PublishBlocked(f"unknown publish platform: {platform}")
    pack_id = _safe_id(str(job.get("pack_id") or ""))
    if not pack_id:
        raise PublishBlocked("pack_id is required")
    approved_by = str(job.get("approved_by") or "").strip()
    if not approved_by:
        raise PublishBlocked("a named approver is required")
    note = str(job.get("approval_note") or "").strip()
    if len(note) < 3:
        raise PublishBlocked("an approval note of at least 3 characters is required")
    return platform, spec


def _load_receipt(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return receipt if isinstance(receipt, dict) else None


def _copy_pack(source: Path, destination: Path, manifest: dict) -> list[dict]:
    files = []
    names = [item.get("name") for item in manifest.get("files") or []]
    names.extend(name for name in ("manifest.json", "README.md")
                 if (source / name).is_file())
    for name in names:
        if not name:
            continue
        src = source / name
        if not src.is_file():
            raise PublishError(f"pack file is missing: {name}")
        dst = destination / name
        shutil.copy2(src, dst)
        files.append({
            "name": name,
            "bytes": dst.stat().st_size,
            "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
        })
    return files


def execute(project_dir: str | Path, job: dict) -> dict:
    project = Path(project_dir).resolve()
    platform, spec = _validate(job)
    pack_id = _safe_id(str(job.get("pack_id") or ""))
    verified = cinematic_pack.verify_pack(project, pack_id)
    manifest = verified["manifest"]
    if not verified["ok"]:
        raise PublishError("pack hash verification failed before publish")
    cinematic_id = str(job.get("cinematic_id") or "")
    if cinematic_id and str(manifest.get("cinematic_id")) != cinematic_id:
        raise PublishError("pack does not belong to the requested cinematic")
    if platform != LOCAL_PLATFORM:
        env = spec.get("credential_env")
        if env and not os.environ.get(env):
            raise PublishBlocked(
                f"{spec['label']} credentials are not configured ({env})")
        raise PublishBlocked(
            f"{spec['label']} upload adapter is not implemented; "
            "only local_review is enabled")

    root = _root(project)
    destination = root / platform / pack_id
    existing = _load_receipt(destination / "receipt.json")
    if (existing
            and existing.get("pack", {}).get("sha256")
            == (manifest.get("video") or {}).get("sha256")
            and existing.get("job_id") == str(job.get("job_id") or "")):
        existing["receipt_path"] = str(destination / "receipt.json")
        return existing

    index = 2
    while destination.exists():
        destination = root / platform / f"{pack_id}-{index}"
        index += 1
    temp = destination.with_name(destination.name + ".tmp-" + uuid.uuid4().hex[:8])
    temp.mkdir(parents=True, exist_ok=False)
    try:
        files = _copy_pack(Path(verified["path"]), temp, manifest)
        manifest_path = Path(verified["path"]) / "manifest.json"
        manifest_sha = (hashlib.sha256(manifest_path.read_bytes()).hexdigest()
                        if manifest_path.is_file() else None)
        approved_at = str(job.get("approved_at") or _utcnow())
        receipt = {
            "schema": SCHEMA,
            "id": "PUB-" + destination.name,
            "job_id": str(job.get("job_id") or ""),
            "project_id": str(job.get("project_id") or project.name),
            "cinematic_id": str(manifest.get("cinematic_id") or cinematic_id),
            "pack_id": pack_id,
            "pack_path": str(verified["path"]),
            "pack": {
                "schema": manifest.get("schema"),
                "video_bytes": (manifest.get("video") or {}).get("bytes"),
                "sha256": (manifest.get("video") or {}).get("sha256"),
                "manifest_sha256": manifest_sha,
            },
            "platform": platform,
            "platform_label": spec["label"],
            "account": str(job.get("account") or "local"),
            "approval": {
                "approved_by": str(job.get("approved_by") or ""),
                "approved_at": approved_at,
                "note": str(job.get("approval_note") or ""),
            },
            "status": "published_local",
            "created_at": _utcnow(),
            "delivery_dir": str(destination),
            "files": files,
            "nas_offload": False,
            "note": "Local review export only; no public upload or platform post.",
        }
        receipt_path = temp / "receipt.json"
        receipt_path.write_text(json.dumps(receipt, indent=2) + "\n",
                                encoding="utf-8")
        temp.rename(destination)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    receipt["receipt_path"] = str(destination / "receipt.json")
    return receipt


def list_receipts(project_dir: str | Path, cinematic_id: str | None = None) -> list[dict]:
    root = _root(Path(project_dir))
    if not root.is_dir():
        return []
    items = []
    for path in root.glob("*/*/receipt.json"):
        receipt = _load_receipt(path)
        if not receipt:
            continue
        if cinematic_id and receipt.get("cinematic_id") != cinematic_id:
            continue
        receipt["receipt_path"] = str(path)
        items.append(receipt)
    items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return items


def load_receipt(project_dir: str | Path, receipt_id: str) -> dict:
    root = _root(Path(project_dir))
    if not re.match(r"^[A-Za-z0-9._-]+$", receipt_id or ""):
        raise PublishError("invalid receipt id")
    for path in root.glob("*/*/receipt.json"):
        receipt = _load_receipt(path)
        if not receipt:
            continue
        if receipt_id in (receipt.get("id"), path.parent.name):
            receipt["receipt_path"] = str(path)
            return receipt
    raise FileNotFoundError(f"publish receipt not found: {receipt_id}")