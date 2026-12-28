"""Local learned segmentation for visual-regression object discovery.

The default model is U^2-Netp (salient-object segmentation), stored at
``server/models/u2netp.onnx``. It is CPU-only and optional: importing this
module never requires onnxruntime; the dependency is loaded when the adapter is
actually used.
"""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import onnx_model

DEFAULT_MODEL = Path(__file__).resolve().parent / "models" / "u2netp.onnx"
DEFAULT_THRESHOLD = 0.5
INPUT_SIZE = 320
MEAN = np.asarray([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.asarray([0.229, 0.224, 0.225], dtype=np.float32)
SEMANTIC_LABELS = ("player", "enemy", "pickup", "hud", "other")
SEMANTICS_SCHEMA = "cinti-dex.visual-semantics-model/1"


class SegmentationError(ValueError):
    pass


def _model_path(config: dict | None = None) -> Path:
    raw = (os.environ.get("DEX_SEGMENTATION_MODEL")
           or (config or {}).get("model_path") or "")
    return onnx_model.resolve_path(
        raw, DEFAULT_MODEL, Path(__file__).resolve().parent.parent)


def _model_hash(path: str) -> str:
    return onnx_model.model_hash(path)


def _session(path: str):
    try:
        return onnx_model.session(path)
    except onnx_model.ModelError as exc:
        raise SegmentationError(
            "onnxruntime is not installed; install it to enable learned segmentation"
            if "onnxruntime" in str(exc)
            else f"segmentation model not found: {path}"
        ) from exc


def available(config: dict | None = None) -> dict:
    """Return model/runtime availability without loading a session twice."""
    return onnx_model.available(_model_path(config), "u2netp")


def _preprocess(image: Image.Image, size: int) -> tuple[np.ndarray, np.ndarray]:
    small = image.convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
    rgb = np.asarray(small, dtype=np.float32) / 255.0
    normalized = (rgb - MEAN) / STD
    tensor = np.transpose(normalized, (2, 0, 1))[None, :, :, :]
    return tensor.astype(np.float32), rgb


def segment(image: Image.Image, config: dict | None = None) -> dict:
    """Return a full-size boolean mask and model metadata."""
    config = config or {}
    threshold = float(config.get("threshold", DEFAULT_THRESHOLD))
    if not 0.0 <= threshold <= 1.0:
        raise SegmentationError("segmentation threshold must be between 0 and 1")
    path = _model_path(config)
    session = _session(str(path))
    input_meta = session.get_inputs()[0]
    shape = input_meta.shape or []
    height = shape[2] if len(shape) > 2 and isinstance(shape[2], int) else INPUT_SIZE
    width = shape[3] if len(shape) > 3 and isinstance(shape[3], int) else INPUT_SIZE
    # U^2-Netp is square; keep the model contract even if another model is used.
    size = int(height if height == width else INPUT_SIZE)
    tensor, rgb_small = _preprocess(image, size)
    outputs = session.run(None, {input_meta.name: tensor})
    if not outputs:
        raise SegmentationError("segmentation model returned no outputs")
    probs = np.asarray(outputs[0], dtype=np.float32)
    while probs.ndim > 2:
        probs = probs[0]
    while probs.ndim > 2:
        probs = probs[0]
    if probs.ndim != 2:
        raise SegmentationError(f"unexpected segmentation output shape: {probs.shape}")
    mask_small = probs >= threshold
    mask = np.asarray(
        Image.fromarray((mask_small.astype(np.uint8) * 255)).resize(
            image.size, Image.Resampling.NEAREST
        )
    ) > 0
    return {
        "mask": mask,
        "small_mask": mask_small,
        "probs": probs,
        "rgb_small": rgb_small,
        "threshold": threshold,
        "model": {
            "provider": "u2netp",
            "path": str(path),
            "sha256": _model_hash(str(path)),
            "bytes": path.stat().st_size,
            "input_size": size,
        },
    }


def _components(mask: np.ndarray) -> list[dict]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out: list[dict] = []
    for y in range(height):
        for x in range(width):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            points: list[tuple[int, int]] = []
            while stack:
                cy, cx = stack.pop()
                points.append((cy, cx))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        ny, nx = cy + dy, cx + dx
                        if (0 <= ny < height and 0 <= nx < width
                                and mask[ny, nx] and not seen[ny, nx]):
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            ys = [point[0] for point in points]
            xs = [point[1] for point in points]
            out.append({
                "x0": min(xs), "y0": min(ys),
                "x1": max(xs) + 1, "y1": max(ys) + 1,
                "pixels": len(points),
                "points": points,
            })
    return out


def detect_instances(image: Image.Image, config: dict | None = None,
                     *, segmented: dict | None = None) -> list[dict]:
    """Segment salient objects and return visual-regression instance records."""
    config = config or {}
    segmented = segmented or segment(image, config)
    mask = segmented["small_mask"]
    probs = segmented["probs"]
    rgb = segmented["rgb_small"]
    full_width, full_height = image.size
    mask_height, mask_width = mask.shape
    sx = full_width / float(mask_width)
    sy = full_height / float(mask_height)
    min_pct = float(config.get("min_instance_pct", 0.05))
    max_pct = float(config.get("max_instance_pct", 10.0))
    limit = max(1, int(config.get("max_instances", 12)))
    instances: list[dict] = []
    for component in _components(mask):
        x0, y0, x1, y1 = (component["x0"], component["y0"],
                          component["x1"], component["y1"])
        bw, bh = x1 - x0, y1 - y0
        if bw <= 0 or bh <= 0:
            continue
        fx0, fy0 = int(round(x0 * sx)), int(round(y0 * sy))
        fx1, fy1 = int(round(x1 * sx)), int(round(y1 * sy))
        bbox_pct = (fx1 - fx0) * (fy1 - fy0) / float(full_width * full_height) * 100.0
        if bbox_pct < min_pct or bbox_pct > max_pct:
            continue
        aspect = bw / float(bh)
        if aspect < 0.1 or aspect > 10.0:
            continue
        fill = component["pixels"] / float(bw * bh)
        if fill < 0.05:
            continue
        points = component["points"]
        component_mask = np.zeros_like(mask, dtype=bool)
        for py, px in points:
            component_mask[py, px] = True
        values = probs[component_mask]
        mean_score = float(values.mean()) if values.size else 0.0
        mean_rgb = rgb[component_mask].mean(axis=0) if component_mask.any() else np.zeros(3)
        std_rgb = rgb[component_mask].std(axis=0) if component_mask.any() else np.zeros(3)
        instances.append({
            "bbox": [int(fx0), int(fy0), int(fx1 - fx0), int(fy1 - fy0)],
            "area_pct": round(bbox_pct, 4),
            "fill_pct": round(fill * 100.0, 4),
            "mask_pct": round(component["pixels"] / float(mask_width * mask_height) * 100.0, 4),
            "score": round(mean_score, 3),
            "centroid": [round((fx0 + fx1) / 2.0, 2), round((fy0 + fy1) / 2.0, 2)],
            "mean_rgb": [round(float(value) * 255.0, 2) for value in mean_rgb],
            "std_rgb": [round(float(value) * 255.0, 2) for value in std_rgb],
            "source": "u2netp",
        })
    instances.sort(key=lambda item: item["score"] * (item["area_pct"] ** 0.5), reverse=True)
    instances = instances[:limit]
    for index, item in enumerate(instances, start=1):
        item["id"] = f"learned-{index}"
    return instances


def instance_features(instance: dict, width: int, height: int) -> list[float]:
    """Return a normalized appearance/position feature vector for an instance."""
    x, y, w, h = [float(value) for value in (instance.get("bbox") or [0, 0, 1, 1])]
    width = max(1.0, float(width))
    height = max(1.0, float(height))
    cx = min(1.0, max(0.0, (x + w / 2.0) / width))
    cy = min(1.0, max(0.0, (y + h / 2.0) / height))
    bw = min(1.0, max(0.0, w / width))
    bh = min(1.0, max(0.0, h / height))
    fill = min(1.0, max(0.0, float(instance.get("fill_pct") or 0.0) / 100.0))
    score = min(1.0, max(0.0, float(instance.get("score") or 0.0)))
    mean = [min(1.0, max(0.0, float(value) / 255.0))
            for value in (instance.get("mean_rgb") or [0, 0, 0])[:3]]
    std = [min(1.0, max(0.0, float(value) / 255.0))
           for value in (instance.get("std_rgb") or [0, 0, 0])[:3]]
    while len(mean) < 3:
        mean.append(0.0)
    while len(std) < 3:
        std.append(0.0)
    return [cx, cy, bw, bh, fill, score, *mean, *std]


def learn_semantics(image: Image.Image, labels: dict, config: dict | None = None,
                    *, instances: list[dict] | None = None) -> dict:
    """Learn prototype samples from labeled salient instances on a reference."""
    config = config or {}
    if not isinstance(labels, dict) or not labels:
        raise SegmentationError("labels must be a non-empty object")
    instances = instances if instances is not None else detect_instances(image, config)
    by_id = {str(item.get("id")): item for item in instances}
    samples = []
    counts: dict[str, int] = {}
    for instance_id, raw_label in labels.items():
        instance_id = str(instance_id)
        if instance_id not in by_id:
            raise SegmentationError(f"unknown instance id: {instance_id}")
        label = str(raw_label or "").strip().lower()
        if label not in SEMANTIC_LABELS:
            raise SegmentationError(
                f"unknown semantic label: {raw_label}; "
                f"expected one of {', '.join(SEMANTIC_LABELS)}")
        instance = by_id[instance_id]
        samples.append({
            "label": label,
            "instance_id": instance_id,
            "bbox": instance["bbox"],
            "mean_rgb": instance.get("mean_rgb") or [],
            "std_rgb": instance.get("std_rgb") or [],
            "score": instance.get("score"),
            "features": instance_features(instance, image.width, image.height),
        })
        counts[label] = counts.get(label, 0) + 1
    if not samples:
        raise SegmentationError("no labeled instances were found")
    return {
        "schema": SEMANTICS_SCHEMA,
        "provider": str(config.get("provider") or "u2netp"),
        "labels": counts,
        "samples": samples,
        "reference_size": [image.width, image.height],
        "config": {
            "threshold": float(config.get("threshold", DEFAULT_THRESHOLD)),
            "min_instance_pct": float(config.get("min_instance_pct", 0.05)),
            "max_instance_pct": float(config.get("max_instance_pct", 10.0)),
            "max_instances": int(config.get("max_instances", 12)),
        },
    }


def classify_instances(instances: list[dict], model: dict | None, width: int,
                       height: int, min_confidence: float = 0.45) -> list[dict]:
    """Attach nearest-prototype semantic labels to detected instances."""
    samples = list((model or {}).get("samples") or [])
    result = []
    for instance in instances:
        item = dict(instance)
        if not samples:
            item.update({"semantic_label": "unknown", "semantic_confidence": 0.0,
                         "semantic_distance": None, "semantic_source": "prototype"})
            result.append(item)
            continue
        features = np.asarray(instance_features(item, width, height), dtype=np.float64)
        best = None
        best_distance = float("inf")
        for sample in samples:
            sample_features = np.asarray(sample.get("features") or [], dtype=np.float64)
            if sample_features.shape != features.shape:
                continue
            distance = float(np.linalg.norm(features - sample_features))
            if distance < best_distance:
                best_distance = distance
                best = sample
        if best is None:
            item.update({"semantic_label": "unknown", "semantic_confidence": 0.0,
                         "semantic_distance": None, "semantic_source": "prototype"})
            result.append(item)
            continue
        confidence = max(0.0, min(1.0, 1.0 - best_distance / 2.0))
        label = str(best.get("label") or "unknown")
        item.update({
            "semantic_label": label if confidence >= min_confidence else "unknown",
            "semantic_confidence": round(confidence, 3),
            "semantic_distance": round(best_distance, 4),
            "semantic_nearest": label,
            "semantic_source": "prototype",
        })
        result.append(item)
    return result


def mask_metrics(reference: dict, candidate: dict, config: dict | None = None) -> dict:
    """Compare two learned saliency masks as a perceptual metric."""
    config = config or {}
    ref_mask = np.asarray(reference["mask"], dtype=bool)
    cand_mask = np.asarray(candidate["mask"], dtype=bool)
    if ref_mask.shape != cand_mask.shape:
        raise SegmentationError("segmentation masks must have the same shape")
    ref_area = int(ref_mask.sum())
    cand_area = int(cand_mask.sum())
    intersection = int(np.logical_and(ref_mask, cand_mask).sum())
    union = int(np.logical_or(ref_mask, cand_mask).sum())
    iou = 1.0 if union == 0 else intersection / float(union)
    precision = (intersection / float(cand_area) if cand_area
                 else (1.0 if ref_area == 0 else 0.0))
    recall = (intersection / float(ref_area) if ref_area
              else (1.0 if cand_area == 0 else 0.0))
    ref_probs = np.asarray(reference.get("probs", []), dtype=np.float32)
    cand_probs = np.asarray(candidate.get("probs", []), dtype=np.float32)
    if ref_probs.shape == cand_probs.shape and ref_probs.size:
        probability_delta = float(np.abs(ref_probs - cand_probs).mean())
    else:
        probability_delta = None
    ref_pct = float(ref_mask.mean() * 100.0)
    cand_pct = float(cand_mask.mean() * 100.0)
    pct_delta = abs(ref_pct - cand_pct)
    min_iou = float(config.get("min_mask_iou", 0.85))
    max_pct_delta = float(config.get("max_mask_pct_delta", 5.0))
    return {
        "provider": "u2netp",
        "mask_iou": round(iou, 6),
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "reference_mask_pct": round(ref_pct, 4),
        "candidate_mask_pct": round(cand_pct, 4),
        "mask_pct_delta": round(pct_delta, 4),
        "mean_probability_delta": (round(probability_delta, 6)
                                   if probability_delta is not None else None),
        "min_mask_iou": min_iou,
        "max_mask_pct_delta": max_pct_delta,
        "ok": bool(iou >= min_iou and pct_delta <= max_pct_delta),
    }