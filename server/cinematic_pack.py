"""Local cinematic delivery packs.

A pack is a project-local, hash-manifested copy of a rendered cinematic:
MP4, captions, poster, contact sheet, evidence, spec, and optional beats.
It is deliberately manual: no NAS upload and no automatic publishing.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import cinematic

SCHEMA = "cinti-dex.cinematic-pack/1"
PACK_FILES = (
    "final.mp4", "captions.srt", "poster.png", "contact-sheet.png",
    "evidence.json", "cinematic.json", "beats.json",
)


class PackError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow

def _root(project_dir: Path) -> Path:
    return (project_dir / "delivery" / "cinematics").resolve()


def _safe_project_path(project_dir: Path, cinematic_dir: Path) -> Path:
    project = project_dir.resolve()
    source = cinematic_dir.resolve()
    cinematics = (project / "cinematics").resolve()
    if source != cinematics and cinematics not in source.parents:
        raise PackError("cinematic directory is outside the project")
    if not source.is_dir():
        raise PackError(f"cinematic directory not found: {source}")
    return source


def _manifest_file(pack: Path) -> Path:
    return pack / "manifest.json"


def _file_checks(pack: Path, manifest: dict) -> list[dict]:
    checks = []
    for item in manifest.get("files") or []:
        path = pack / str(item.get("name") or "")
        exists = path.is_file()
        size = path.stat().st_size if exists else None
        digest = cinematic._hash_file(path) if exists else None
        checks.append({
            "name": item.get("name"),
            "bytes": size,
            "sha256": digest,
            "expected_bytes": item.get("bytes"),
            "expected_sha256": item.get("sha256"),
            "match": bool(exists and size == item.get("bytes")
                          and digest == item.get("sha256")),
        })
    return checks


def _existing(pack: Path, video_sha: str) -> dict | None:
    path = _manifest_file(pack)
    if not path.is_file():
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if manifest.get("video", {}).get("sha256") != video_sha:
        return None
    checks = _file_checks(pack, manifest)
    if not checks or not all(item["match"] for item in checks):
        return None
    return manifest


def build_pack(project_dir: str | Path, cinematic_dir: str | Path, *,
               pack_id: str | None = None) -> dict:
    project = Path(project_dir).resolve()
    source = _safe_project_path(project, Path(cinematic_dir))
    video = source / "final.mp4"
    evidence_path = source / "evidence.json"
    if not video.is_file():
        raise PackError(f"cinematic has no final.mp4: {source}")
    if not evidence_path.is_file():
        raise PackError(f"cinematic has no evidence.json: {source}")
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PackError(f"evidence.json is invalid: {exc}") from exc
    spec = {}
    spec_path = source / "cinematic.json"
    if spec_path.is_file():
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            spec = {}
    video_sha = cinematic._hash_file(video)
    root = _root(project)
    root.mkdir(parents=True, exist_ok=True)
    base = pack_id or ("PACK-" + source.name + "-" + video_sha[:12])
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-._")[:100] or "PACK"
    pack = root / source.name / base
    existing = _existing(pack, video_sha) if pack.is_dir() else None
    if existing:
        return {
            "manifest": existing,
            "path": str(pack),
            "reused": True,
        }
    index = 2
    while pack.exists():
        pack = root / source.name / f"{base}-{index}"
        index += 1
    pack.mkdir(parents=True, exist_ok=False)
    files = []
    for name in PACK_FILES:
        path = source / name
        if not path.is_file():
            continue
        destination = pack / name
        shutil.copy2(path, destination)
        files.append({
            "name": name,
            "source": str(path),
            "bytes": destination.stat().st_size,
            "sha256": cinematic._hash_file(destination),
        })
    video_info = evidence.get("video") or {}
    manifest = {
        "schema": SCHEMA,
        "id": pack.name,
        "project_id": spec.get("project_id") or project.name,
        "cinematic_id": source.name,
        "title": spec.get("title") or evidence.get("title") or source.name,
        "type": spec.get("type") or "cinematic",
        "created_at": _utcnow(),
        "source_dir": str(source),
        "delivery_dir": str(pack),
        "video": {
            "file": "final.mp4",
            "bytes": video.stat().st_size,
            "sha256": video_sha,
            "duration_seconds": video_info.get("duration_seconds"),
            "video_tracks": video_info.get("video_tracks"),
            "audio_tracks": video_info.get("audio_tracks"),
        },
        "evidence": {
            "file": "evidence.json",
            "schema": evidence.get("schema"),
            "ok": bool(evidence.get("ok")),
            "sha256": cinematic._hash_file(evidence_path),
        },
        "files": files,
        "publishing": {
            "status": "not_published",
            "note": "Manual review only. No NAS upload and no automatic platform publish.",
        },
        "nas_offload": False,
    }
    manifest_path = _manifest_file(pack)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    readme = pack / "README.md"
    readme.write_text(
        f"# {manifest['title']}\n\n"
        f"Local cinematic delivery pack `{manifest['id']}`.\n\n"
        f"- Video: `final.mp4` ({manifest['video']['bytes']} B)\n"
        f"- Video SHA-256: `{video_sha}`\n"
        f"- Evidence: `evidence.json`\n"
        f"- Manifest: `manifest.json`\n\n"
        "This pack is local-only. Review licences and evidence before posting. "
        "No NAS upload and no automatic publish are performed.\n",
        encoding="utf-8",
    )
    manifest["manifest_path"] = str(manifest_path)
    return {"manifest": manifest, "path": str(pack), "reused": False}


def list_packs(project_dir: str | Path, cinematic_id: str | None = None) -> list[dict]:
    root = _root(Path(project_dir))
    if not root.is_dir():
        return []
    items = []
    for path in root.glob("*/*/manifest.json"):
        if cinematic_id and path.parent.parent.name != cinematic_id:
            continue
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        items.append({
            "id": manifest.get("id"),
            "cinematic_id": manifest.get("cinematic_id"),
            "title": manifest.get("title"),
            "type": manifest.get("type"),
            "created_at": manifest.get("created_at"),
            "path": str(path.parent),
            "manifest_path": str(path),
            "video": manifest.get("video"),
            "files": len(manifest.get("files") or []),
            "file_names": [item.get("name") for item in manifest.get("files") or []],
            "publishing": manifest.get("publishing"),
        })
    items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return items


def load_pack(project_dir: str | Path, pack_id: str) -> dict:
    root = _root(Path(project_dir))
    if not re.match(r"^[A-Za-z0-9._-]+$", pack_id or ""):
        raise PackError("invalid pack id")
    for path in root.glob(f"*/{pack_id}/manifest.json"):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PackError(f"pack manifest is invalid: {exc}") from exc
    raise FileNotFoundError(f"cinematic pack not found: {pack_id}")


def verify_pack(project_dir: str | Path, pack_id: str) -> dict:
    root = _root(Path(project_dir))
    manifest = load_pack(project_dir, pack_id)
    pack = Path(manifest.get("delivery_dir") or "").resolve()
    if pack != root and root not in pack.parents:
        raise PackError("pack directory is outside the project")
    if not pack.is_dir():
        raise PackError(f"pack directory not found: {pack}")
    checks = _file_checks(pack, manifest)
    return {
        "manifest": manifest,
        "path": str(pack),
        "ok": bool(checks) and all(item["match"] for item in checks),
        "files": checks,
    }