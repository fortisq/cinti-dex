"""Short frame-sequence visual regression.

A sequence is an ordered set of PNG frames stored under
``references/sequences/<name>/``. The first adapter consumes the stills from the
latest local playtest, so motion can be reviewed without inventing a new capture
pipeline. Comparisons use the project's normal visual thresholds per frame plus
motion-energy and correlation checks.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import engine_capture
import visual_regression

SCHEMA = "cinti-dex.visual-sequence/1"
COMPARISON_SCHEMA = "cinti-dex.visual-sequence-comparison/1"
MIN_FRAMES = engine_capture.MIN_SEQUENCE_FRAMES
MAX_FRAMES = engine_capture.MAX_SEQUENCE_FRAMES
MAX_MOTION_DELTA = 2.0
MIN_MOTION_CORRELATION = 0.8


class SequenceError(ValueError):
    pass


from dex_util import utcnow as _utcnow

def _name(value: str) -> str:
    raw = str(value or "").strip().lower()
    if not re.match(r"^[a-z0-9][a-z0-9._-]{0,63}$", raw):
        raise SequenceError(
            "sequence name must start with a letter or digit and contain only "
            "lowercase letters, digits, dots, underscores, or hyphens")
    return raw


def _root(project_dir: str | Path) -> Path:
    return Path(project_dir).resolve() / "references" / "sequences"


def sequence_dir(project_dir: str | Path, name: str) -> Path:
    return _root(project_dir) / _name(name)


def _resolve_frame(project_dir: str | Path, raw: str | Path) -> Path:
    project = Path(project_dir).resolve()
    path = Path(raw)
    if not path.is_absolute():
        path = project / path
    path = path.resolve()
    if path != project and project not in path.parents:
        raise SequenceError(f"frame path escapes the project: {raw}")
    if path.suffix.lower() != ".png":
        raise SequenceError(f"sequence frames must be PNG: {raw}")
    if not path.is_file():
        raise SequenceError(f"sequence frame not found: {raw}")
    return path


def _frame_info(path: Path, source: str | None = None) -> dict:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise SequenceError(f"sequence frame could not be read: {path}") from exc
    width, height = engine_capture.png_size(data)
    if width is None:
        raise SequenceError(f"sequence frame is not a PNG: {path}")
    return {
        "source": source or str(path),
        "sha256": engine_capture.hash_file(path),
        "bytes": len(data),
        "width": width,
        "height": height,
    }


def latest_live_frames(project_dir: str | Path) -> list[Path]:
    project = Path(project_dir).resolve()
    record_path = project / "live-tests" / "latest.json"
    if not record_path.is_file():
        raise SequenceError("no latest playtest record with stills")
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SequenceError(f"latest playtest record is invalid: {exc}") from exc
    base = project / "live-tests"
    frames = []
    for still in record.get("stills") or []:
        rel = (still or {}).get("rel")
        if not rel:
            continue
        path = (base / rel).resolve()
        if path != project and project not in path.parents:
            continue
        if path.is_file() and path.suffix.lower() == ".png":
            frames.append(path)
    if len(frames) < MIN_FRAMES:
        raise SequenceError(
            f"latest playtest has {len(frames)} usable still(s); "
            f"at least {MIN_FRAMES} are required")
    return frames[:MAX_FRAMES]


def approve_sequence(project_dir: str | Path, name: str, frames: list[str] | None,
                     approved_by: str, *, platform: str = "",
                     variant: str = "", fps: float | None = None) -> dict:
    if not str(approved_by or "").strip():
        raise SequenceError("approved_by is required")
    if frames:
        paths = [_resolve_frame(project_dir, item) for item in frames]
    else:
        paths = latest_live_frames(project_dir)
    if not MIN_FRAMES <= len(paths) <= MAX_FRAMES:
        raise SequenceError(
            f"sequence needs {MIN_FRAMES}..{MAX_FRAMES} frames, got {len(paths)}")
    directory = sequence_dir(project_dir, name)
    temp = directory.with_name(directory.name + ".tmp")
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True, exist_ok=False)
    files = []
    try:
        for index, path in enumerate(paths, start=1):
            target = temp / f"frame-{index:04d}.png"
            shutil.copy2(path, target)
            info = _frame_info(target)
            info.update({"index": index, "name": target.name,
                         "source_path": str(path)})
            files.append(info)
        if fps is not None and float(fps) <= 0:
            raise SequenceError("fps must be positive")
        metadata = {
            "schema": SCHEMA,
            "name": _name(name),
            "platform": str(platform or "").strip(),
            "variant": str(variant or "").strip(),
            "fps": float(fps) if fps is not None else None,
            "frame_count": len(files),
            "approved_by": str(approved_by).strip(),
            "approved_at": _utcnow(),
            "reference_dir": str(directory),
            "frames": files,
        }
        (temp / "sequence.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        if directory.exists():
            shutil.rmtree(directory)
        temp.rename(directory)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return metadata


def load_sequence(project_dir: str | Path, name: str) -> dict:
    path = sequence_dir(project_dir, name) / "sequence.json"
    if not path.is_file():
        raise FileNotFoundError(f"visual sequence not found: {name}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SequenceError(f"visual sequence is invalid: {exc}") from exc
    if not isinstance(document, dict):
        raise SequenceError("visual sequence must be an object")
    document.setdefault("reference_path", str(path.parent))
    return document


def list_sequences(project_dir: str | Path) -> list[dict]:
    root = _root(project_dir)
    if not root.is_dir():
        return []
    items = []
    for path in sorted(root.glob("*/sequence.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(document, dict):
            continue
        document.setdefault("reference_path", str(path.parent))
        items.append(document)
    items.sort(key=lambda item: item.get("approved_at") or "", reverse=True)
    return items


def delete_sequence(project_dir: str | Path, name: str) -> bool:
    directory = sequence_dir(project_dir, name)
    if not directory.is_dir():
        raise FileNotFoundError(f"visual sequence not found: {name}")
    shutil.rmtree(directory)
    return True


def _motion_energy(paths: list[Path]) -> list[float]:
    if len(paths) < 2:
        return []
    arrays = []
    size = None
    for path in paths:
        with Image.open(path) as image:
            image = image.convert("RGB")
            if size is None:
                size = image.size
            elif image.size != size:
                image = image.resize(size, Image.Resampling.BILINEAR)
            arrays.append(np.asarray(image, dtype=np.int16))
    return [
        float(np.abs(arrays[index] - arrays[index - 1]).mean())
        for index in range(1, len(arrays))
    ]


def _correlation(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        return 0.0
    if not left:
        return 1.0
    a = np.asarray(left, dtype=np.float64)
    b = np.asarray(right, dtype=np.float64)
    if float(a.std()) == 0.0 or float(b.std()) == 0.0:
        return 1.0 if np.allclose(a, b) else 0.0
    value = float(np.corrcoef(a, b)[0, 1])
    return max(-1.0, min(1.0, value))


def compare_sequence(project_dir: str | Path, name: str,
                     candidate_frames: list[str] | None = None) -> dict:
    metadata = load_sequence(project_dir, name)
    directory = sequence_dir(project_dir, name)
    reference_paths = [directory / str(item.get("name"))
                       for item in metadata.get("frames") or []]
    for path in reference_paths:
        if not path.is_file():
            raise SequenceError(f"reference frame is missing: {path.name}")
    if candidate_frames:
        candidates = [_resolve_frame(project_dir, item)
                      for item in candidate_frames]
    else:
        candidates = latest_live_frames(project_dir)
    count_match = len(reference_paths) == len(candidates)
    diff_dir = directory / "latest-diffs"
    shutil.rmtree(diff_dir, ignore_errors=True)
    diff_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for index in range(min(len(reference_paths), len(candidates))):
        diff_path = diff_dir / f"frame-{index + 1:04d}.png"
        comparison = visual_regression.compare_with_settings(
            project_dir, reference_paths[index], candidates[index],
            diff_path=diff_path, disable_semantics=True)
        results.append({
            "index": index + 1,
            "reference": str(reference_paths[index]),
            "candidate": str(candidates[index]),
            "status": comparison["status"],
            "mean_abs_diff": comparison["mean_abs_diff"],
            "changed_pixels_pct": comparison["changed_pixels_pct"],
            "ssim": comparison["ssim"],
            "dhash_distance": comparison["dhash_distance"],
            "learned": comparison.get("learned"),
            "diff_path": comparison.get("diff_path"),
        })
    frame_failures = [item["index"] for item in results
                      if item["status"] != "pass"]
    reference_motion = _motion_energy(reference_paths)
    candidate_motion = _motion_energy(candidates)
    reference_mean = (sum(reference_motion) / len(reference_motion)
                      if reference_motion else 0.0)
    candidate_mean = (sum(candidate_motion) / len(candidate_motion)
                      if candidate_motion else 0.0)
    motion_delta = abs(reference_mean - candidate_mean)
    motion_correlation = _correlation(reference_motion, candidate_motion)
    motion_ok = (motion_delta <= MAX_MOTION_DELTA
                 and motion_correlation >= MIN_MOTION_CORRELATION)
    status = "pass" if (count_match and not frame_failures and motion_ok) else "fail"
    return {
        "schema": COMPARISON_SCHEMA,
        "name": metadata.get("name"),
        "status": status,
        "reference_count": len(reference_paths),
        "candidate_count": len(candidates),
        "frame_count_match": count_match,
        "frame_failures": frame_failures,
        "frames": results,
        "motion": {
            "reference_steps": [round(value, 4) for value in reference_motion],
            "candidate_steps": [round(value, 4) for value in candidate_motion],
            "reference_mean": round(reference_mean, 4),
            "candidate_mean": round(candidate_mean, 4),
            "delta": round(motion_delta, 4),
            "correlation": round(motion_correlation, 4),
            "max_delta": MAX_MOTION_DELTA,
            "min_correlation": MIN_MOTION_CORRELATION,
            "ok": motion_ok,
        },
        "approved_by": metadata.get("approved_by"),
        "approved_at": metadata.get("approved_at"),
        "platform": metadata.get("platform", ""),
        "variant": metadata.get("variant", ""),
        "fps": metadata.get("fps"),
        "diff_dir": str(diff_dir),
    }