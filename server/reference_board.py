"""Reference Board: generate, review, and approve visual references.

References are intentionally separate from final game assets. They establish
look, UI tone, and composition before DEX casting or final asset generation.
"""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
import urllib.request
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image

SCHEMA = "cinti-dex.reference-board/1"
BOARD_DIR = "reference-board"
UNIT_COST_USD = 0.02
ASPECT_RATIOS = ("auto", "21:9", "2:1", "16:9", "3:2", "7:5", "4:3",
                  "5:4", "1:1", "4:5", "3:4", "5:7", "2:3", "9:16", "1:2")
RESOLUTIONS = ("768sq", "1k", "2k", "4k")


class ReferenceBoardError(ValueError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _slug(value: str, limit: int = 42) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (cleaned or "reference")[:limit]


def _sha256(data: bytes) -> str:
    return dex_util.hash_bytes(data)


def _download(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "CintiDEX/1.0", "Accept": "image/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


class ReferenceBoardStore:
    def __init__(self, project_dir: str | Path):
        self.project_dir = Path(project_dir)
        self.root = self.project_dir / BOARD_DIR
        self.path = self.root / "board.json"

    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema": SCHEMA, "boards": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ReferenceBoardError(f"reference board could not be read: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("boards"), list):
            raise ReferenceBoardError("reference board has an invalid shape")
        return data

    def _save(self, data: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def list(self, limit: int = 20) -> list[dict]:
        boards = self._load()["boards"]
        boards = sorted(boards, key=lambda item: item.get("created_at") or "",
                        reverse=True)
        return boards[:max(1, min(100, int(limit)))]

    def latest(self) -> dict | None:
        boards = self.list(limit=1)
        return boards[0] if boards else None

    def get(self, board_id: str) -> dict:
        for board in self._load()["boards"]:
            if board.get("id") == board_id:
                return board
        raise KeyError(board_id)

    def add(self, board: dict) -> dict:
        data = self._load()
        data["boards"].append(board)
        self._save(data)
        return board

    def image_path(self, board_id: str, image_id: str) -> Path:
        board = self.get(board_id)
        image = next((item for item in board.get("images") or []
                      if item.get("id") == image_id), None)
        if image is None:
            raise KeyError(image_id)
        path = (self.root / board_id / str(image.get("filename") or "")).resolve()
        root = (self.root / board_id).resolve()
        if root != path.parent and root not in path.parents:
            raise ReferenceBoardError("reference image path escapes the board directory")
        if not path.is_file():
            raise FileNotFoundError(str(path))
        return path

    def approve(self, board_id: str, image_id: str, approved_by: str) -> dict:
        approved_by = (approved_by or "").strip()
        if not approved_by:
            raise ReferenceBoardError("approved_by is required")
        data = self._load()
        for board in data["boards"]:
            if board.get("id") != board_id:
                continue
            found = False
            for image in board.get("images") or []:
                if image.get("id") == image_id:
                    image["status"] = "approved"
                    found = True
                else:
                    image["status"] = "alternative"
            if not found:
                raise KeyError(image_id)
            board["status"] = "approved"
            board["approved_by"] = approved_by
            board["approved_at"] = _utcnow()
            self._save(data)
            return board
        raise KeyError(board_id)


def generate_references(blueprint_store, provider_store, project_id: str, prompt: str, *,
                        count: int = 3, aspect_ratio: str = "16:9",
                        resolution: str = "1k", estimated_cost: float | None = None,
                        downloader=None) -> dict:
    prompt = (prompt or "").strip()
    if not prompt:
        raise ReferenceBoardError("prompt is required")
    count = max(1, min(4, int(count)))
    if aspect_ratio not in ASPECT_RATIOS:
        raise ReferenceBoardError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in RESOLUTIONS:
        raise ReferenceBoardError(f"unsupported resolution: {resolution}")
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    project_dir = Path(project["directory"])
    unit_cost = UNIT_COST_USD
    estimate = (float(estimated_cost) if estimated_cost is not None
                else round(unit_cost * count, 6))
    if estimate <= 0:
        raise ReferenceBoardError("estimated_cost must be greater than zero")
    board_id = f"REFS-{_slug(project_id)}-{uuid.uuid4().hex[:8]}"
    revision = int(project.get("revision") or document.get("revision") or 0)
    job_id = f"references-{_slug(project_id)}-{uuid.uuid4().hex[:8]}"
    budget_document = deepcopy(document)
    active_route = provider_store.get_routes().get("image_generator")
    if active_route:
        budget_document.setdefault("production", {}).setdefault(
            "providers", {}).setdefault("roles", {})["image_generator"] = active_route
    reservation = provider_store.reserve(
        budget_document, project_id=project_id, job_id=job_id,
        role="image_generator", category="image", estimated_cost=estimate,
        note=f"reference board: {prompt[:120]}",
    )
    try:
        generated = provider_store.generate_image(
            prompt, count=count, aspect_ratio=aspect_ratio, resolution=resolution)
    except Exception:
        try:
            provider_store.settle(project_id, job_id, 0.0, status="failed",
                                  note="reference board image generation failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    board_dir = project_dir / BOARD_DIR / board_id
    board_dir.mkdir(parents=True, exist_ok=True)
    downloader = downloader or _download
    images: list[dict] = []
    try:
        for index, url in enumerate(generated.get("outputs") or [], start=1):
            raw = downloader(url)
            if not raw:
                raise ReferenceBoardError(f"reference image {index} was empty")
            with Image.open(BytesIO(raw)) as image:
                width, height = image.size
                path = board_dir / f"image-{index:02d}.png"
                image.convert("RGB").save(path, format="PNG")
            images.append({
                "id": f"ref-{index:02d}",
                "filename": path.name,
                "url": url,
                "bytes": path.stat().st_size,
                "sha256": _sha256(path.read_bytes()),
                "width": width,
                "height": height,
                "status": "draft",
            })
        if not images:
            raise ReferenceBoardError("image provider returned no reference images")
    except Exception:
        try:
            provider_store.settle(project_id, job_id, estimate, status="failed",
                                  note="reference board download failed")
        except Exception:  # noqa: BLE001
            pass
        raise

    board = {
        "schema": SCHEMA,
        "id": board_id,
        "project_id": project_id,
        "revision": revision,
        "prompt": prompt,
        "provider": generated.get("provider"),
        "model": generated.get("model"),
        "aspect_ratio": aspect_ratio,
        "resolution": resolution,
        "request_ids": generated.get("request_ids") or [],
        "status": "draft",
        "created_at": _utcnow(),
        "approved_at": None,
        "approved_by": None,
        "cost_usd": estimate,
        "budget": reservation.get("decision") if reservation else None,
        "images": images,
    }
    store = ReferenceBoardStore(project_dir)
    store.add(board)
    if reservation is not None:
        provider_store.settle(project_id, job_id, estimate, status="completed",
                              note=f"reference board: {prompt[:120]}")
    return board