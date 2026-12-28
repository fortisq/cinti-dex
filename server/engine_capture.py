"""Shared helpers for engine capture and frame sequences.

Engine adapters own launching and validating their player, but the frame
contract is the same for every engine:

* frames are ordered by filename and numbered from 1;
* ``at`` is ``(index - 1) / fps``;
* width/height, byte size, and SHA-256 are computed the same way.

Keeping the contract here means a new engine adapter cannot silently invent a
different indexing scheme, and the four adapters no longer carry private copies
of the timestamp, slug, hash, and PNG helpers.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import dex_util

MIN_SEQUENCE_FRAMES = 2
MAX_SEQUENCE_FRAMES = 60
MIN_SEQUENCE_FPS = 1.0
MAX_SEQUENCE_FPS = 30.0
SEQUENCE_SCHEMA = "cinti-dex.engine-sequence-capture/1"


def utcnow() -> str:
    return dex_util.utcnow()


def slug(text: str, limit: int = 40, fallback: str = "game") -> str:
    return dex_util.slug(text, limit, fallback)


def hash_file(path: Path) -> str:
    return dex_util.hash_file(path)


def png_size(data: bytes) -> tuple[int | None, int | None]:
    if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None, None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def clamp_sequence(count: int, fps: float) -> tuple[int, float]:
    return (
        max(MIN_SEQUENCE_FRAMES, min(MAX_SEQUENCE_FRAMES, int(count))),
        max(MIN_SEQUENCE_FPS, min(MAX_SEQUENCE_FPS, float(fps))),
    )


def sequence_output_dir(project_dir: str | Path) -> Path:
    """Create a unique ``screenshots/sequences/<stamp>`` directory."""
    root = Path(project_dir) / "screenshots" / "sequences"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    output_dir = root / stamp
    index = 2
    while output_dir.exists():
        output_dir = output_dir.with_name(f"{stamp}-{index}")
        index += 1
    output_dir.mkdir(parents=True)
    return output_dir


def write_sequence(output_dir: Path, result: dict) -> Path:
    """One host-side writer for the sequence envelope at ``sequence_path``."""
    path = Path(output_dir) / "sequence.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return path


def collect_frames(output_dir: str | Path, fps: float) -> list[dict]:
    """Describe ``frame-*.png`` files with the shared 1-based contract."""
    frames = []
    for index, path in enumerate(sorted(Path(output_dir).glob("frame-*.png")),
                                 start=1):
        data = path.read_bytes()
        width, height = png_size(data)
        frames.append({
            "index": index,
            "name": path.name,
            "at": round((index - 1) / float(fps), 4),
            "path": str(path),
            "width": width,
            "height": height,
            "bytes": len(data),
            "sha256": hash_file(path),
        })
    return frames