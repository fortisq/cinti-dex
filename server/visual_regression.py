"""Visual regression comparison for headless screenshots.

Compares a candidate capture against an approved reference image and writes an
amplified difference image. Used by the Unity adapter and the release gate.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

import learned_perceptual
import learned_segmentation
import dex_util

DEFAULT_MAX_MEAN_DIFF = 2.0
DEFAULT_PIXEL_THRESHOLD = 12
DEFAULT_MAX_PCT_DIFF = 1.0
DEFAULT_MIN_SSIM = 0.90
DEFAULT_MAX_HISTOGRAM_DISTANCE = 0.20
DEFAULT_MAX_DHASH_DISTANCE = 16
REFERENCE_DIR = "references"
REFERENCE_IMAGE = "screenshot.png"
REFERENCE_META = "reference.json"
REFERENCE_SETS_DIR = "sets"
SETTINGS_SCHEMA = "cinti-dex.visual-settings/6"
SETTINGS_FILE = "visual-settings.json"
SEMANTICS_FILE = "visual-semantics.json"
SEMANTICS_SCHEMA = "cinti-dex.visual-semantics/1"


def default_instances() -> dict:
    return {
        "enabled": False,
        "max_instances": 12,
        "min_instance_pct": 0.05,
        "max_instance_pct": 10.0,
        "min_iou": 0.3,
        "min_instance_ssim": 0.90,
        "max_center_shift_pct": 2.0,
        "max_missing": 0,
        "max_new": 0,
        "provider": "classical",
        "threshold": 0.5,
        "model_path": "",
        "min_mask_iou": 0.85,
        "max_mask_pct_delta": 5.0,
        "semantics": {
            "enabled": False,
            "min_confidence": 0.45,
        },
    }


def default_settings() -> dict:
    return {
        "schema": SETTINGS_SCHEMA,
        "pixel_threshold": DEFAULT_PIXEL_THRESHOLD,
        "max_mean_diff": DEFAULT_MAX_MEAN_DIFF,
        "max_pct_diff": DEFAULT_MAX_PCT_DIFF,
        "min_ssim": DEFAULT_MIN_SSIM,
        "max_histogram_distance": DEFAULT_MAX_HISTOGRAM_DISTANCE,
        "max_dhash_distance": DEFAULT_MAX_DHASH_DISTANCE,
        "max_changed_objects": 8,
        "max_largest_object_pct": 5.0,
        "masks": [],
        "image_masks": [],
        "objects": [],
        "instances": default_instances(),
        "reference": "",
        "perceptual": {
            "enabled": False,
            "provider": "clip",
            "model_path": "",
            "min_similarity": 0.97,
        },
    }


class VisualRegressionError(ValueError):
    pass


def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def _resolve_image_mask(item: dict, project_dir: Path) -> Path:
    raw = item.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise VisualRegressionError("image mask path is required")
    path = Path(raw)
    if not path.is_absolute():
        path = project_dir / path
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise VisualRegressionError(f"image mask not found: {path}") from exc
    base = project_dir.resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise VisualRegressionError(
            f"image mask must be inside the project directory: {raw}"
        ) from exc
    return resolved


def _image_mask_values(path: Path) -> np.ndarray:
    try:
        with Image.open(path) as image:
            has_alpha = "A" in image.getbands()
            if has_alpha:
                alpha = np.asarray(image.getchannel("A"))
                # Use alpha only when the image actually contains transparency;
                # a fully opaque RGBA image should fall back to luminance.
                if alpha.size and int(alpha.min()) < 255:
                    return alpha > 0
            return np.asarray(image.convert("L")) > 127
    except OSError as exc:
        raise VisualRegressionError(f"image mask could not be read: {path}: {exc}") from exc


def _mask_array(masks: list[dict] | None, width: int, height: int,
                image_masks: list[dict] | None = None,
                project_dir: str | Path | None = None) -> tuple[np.ndarray, list[dict]]:
    keep = np.ones((height, width), dtype=bool)
    for item in masks or []:
        if not isinstance(item, dict):
            continue
        x = float(item.get("x", 0))
        y = float(item.get("y", 0))
        w = float(item.get("width", 0))
        h = float(item.get("height", 0))
        if item.get("normalized"):
            x, w = x * width, w * width
            y, h = y * height, h * height
        x0 = max(0, min(width, int(round(x))))
        y0 = max(0, min(height, int(round(y))))
        x1 = max(0, min(width, int(round(x + w))))
        y1 = max(0, min(height, int(round(y + h))))
        if x1 > x0 and y1 > y0:
            keep[y0:y1, x0:x1] = False

    details: list[dict] = []
    if image_masks:
        if project_dir is None:
            raise VisualRegressionError("project_dir is required for image masks")
        base = Path(project_dir)
        for index, item in enumerate(image_masks):
            if not isinstance(item, dict):
                continue
            path = _resolve_image_mask(item, base)
            values = _image_mask_values(path)
            if values.shape != (height, width):
                values = np.asarray(
                    Image.fromarray(values.astype(np.uint8) * 255).resize(
                        (width, height), Image.Resampling.NEAREST
                    )
                ) > 127
            if item.get("invert"):
                values = ~values
            keep &= ~values
            details.append({
                "name": item.get("name") or f"image-mask-{index}",
                "path": str(path),
                "sha256": _sha256(path),
                "covered_pct": round(float(values.mean() * 100.0), 4),
            })
    return keep, details


def _gray_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.float64)


def _box_mean(values: np.ndarray, radius: int) -> np.ndarray:
    window = radius * 2 + 1
    padded = np.pad(values, ((radius, radius), (radius, radius)), mode="reflect")
    cumulative = padded.cumsum(axis=0).cumsum(axis=1)
    cumulative = np.pad(cumulative, ((1, 0), (1, 0)))
    total = (cumulative[window:, window:] - cumulative[:-window, window:]
             - cumulative[window:, :-window] + cumulative[:-window, :-window])
    return total / float(window * window)


def _ssim(reference: np.ndarray, candidate: np.ndarray, keep: np.ndarray) -> float:
    radius = 3
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    mu_ref = _box_mean(reference, radius)
    mu_cand = _box_mean(candidate, radius)
    mu_ref_sq = mu_ref * mu_ref
    mu_cand_sq = mu_cand * mu_cand
    mu_cross = mu_ref * mu_cand
    sigma_ref = _box_mean(reference * reference, radius) - mu_ref_sq
    sigma_cand = _box_mean(candidate * candidate, radius) - mu_cand_sq
    sigma_cross = _box_mean(reference * candidate, radius) - mu_cross
    numerator = (2.0 * mu_cross + c1) * (2.0 * sigma_cross + c2)
    denominator = (mu_ref_sq + mu_cand_sq + c1) * (sigma_ref + sigma_cand + c2)
    ssim_map = numerator / np.maximum(denominator, 1e-12)
    return float(np.clip(ssim_map[keep].mean(), -1.0, 1.0))


def _histogram_distance(reference: np.ndarray, candidate: np.ndarray) -> float:
    ref_hist, _ = np.histogram(reference, bins=64, range=(0.0, 255.0))
    cand_hist, _ = np.histogram(candidate, bins=64, range=(0.0, 255.0))
    ref_total = max(int(ref_hist.sum()), 1)
    cand_total = max(int(cand_hist.sum()), 1)
    ref_prob = ref_hist.astype(np.float64) / ref_total
    cand_prob = cand_hist.astype(np.float64) / cand_total
    return float(0.5 * np.abs(ref_prob - cand_prob).sum())


def _dhash(gray: np.ndarray) -> str:
    image = Image.fromarray(np.clip(gray, 0, 255).astype(np.uint8), mode="L")
    small = np.asarray(image.resize((9, 8), Image.Resampling.LANCZOS))
    bits = small[:, 1:] > small[:, :-1]
    value = 0
    for bit in bits.flatten():
        value = (value << 1) | int(bool(bit))
    return f"{value:016x}"


def _hamming(left: str, right: str) -> int:
    return (int(left, 16) ^ int(right, 16)).bit_count()


def _rect_region(item: dict, width: int, height: int) -> tuple[np.ndarray, tuple[int, int, int, int] | None]:
    mask = np.zeros((height, width), dtype=bool)
    x = float(item.get("x", 0))
    y = float(item.get("y", 0))
    w = float(item.get("width", 0))
    h = float(item.get("height", 0))
    if item.get("normalized"):
        x, w = x * width, w * width
        y, h = y * height, h * height
    x0 = max(0, min(width, int(round(x))))
    y0 = max(0, min(height, int(round(y))))
    x1 = max(0, min(width, int(round(x + w))))
    y1 = max(0, min(height, int(round(y + h))))
    if x1 <= x0 or y1 <= y0:
        return mask, None
    mask[y0:y1, x0:x1] = True
    return mask, (x0, y0, x1, y1)


def _object_region(item: dict, width: int, height: int,
                   project_dir: Path | None) -> tuple[np.ndarray, tuple[int, int, int, int], str]:
    raw = item.get("mask") or item.get("path")
    if raw:
        if project_dir is None:
            raise VisualRegressionError("project_dir is required for object masks")
        path = _resolve_image_mask({"path": raw, "invert": item.get("invert", False)},
                                   project_dir)
        values = _image_mask_values(path)
        if values.shape != (height, width):
            values = np.asarray(
                Image.fromarray(values.astype(np.uint8) * 255).resize(
                    (width, height), Image.Resampling.NEAREST
                )
            ) > 127
        if item.get("invert"):
            values = ~values
        points = np.argwhere(values)
        if points.size == 0:
            raise VisualRegressionError(f"object mask is empty: {raw}")
        y0, x0 = points.min(axis=0)
        y1, x1 = points.max(axis=0) + 1
        return values, (int(x0), int(y0), int(x1), int(y1)), str(path)
    mask, bbox = _rect_region(item, width, height)
    if bbox is None:
        raise VisualRegressionError("object region is empty")
    return mask, bbox, "rect"


def _changed_objects(changed_mask: np.ndarray, per_pixel: np.ndarray,
                     cell: int | None = None) -> list[dict]:
    height, width = changed_mask.shape
    if cell is None:
        cell = max(4, min(16, min(height, width) // 8))
    rows = (height + cell - 1) // cell
    cols = (width + cell - 1) // cell
    active = np.zeros((rows, cols), dtype=bool)
    for row in range(rows):
        y0, y1 = row * cell, min(height, (row + 1) * cell)
        for col in range(cols):
            x0, x1 = col * cell, min(width, (col + 1) * cell)
            active[row, col] = bool(changed_mask[y0:y1, x0:x1].any())
    seen = np.zeros_like(active)
    objects: list[dict] = []
    for row in range(rows):
        for col in range(cols):
            if not active[row, col] or seen[row, col]:
                continue
            stack = [(row, col)]
            seen[row, col] = True
            cells: list[tuple[int, int]] = []
            while stack:
                r, c = stack.pop()
                cells.append((r, c))
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols and active[nr, nc] and not seen[nr, nc]:
                        seen[nr, nc] = True
                        stack.append((nr, nc))
            ys = [r for r, _ in cells]
            xs = [c for _, c in cells]
            x0 = min(xs) * cell
            y0 = min(ys) * cell
            x1 = min(width, (max(xs) + 1) * cell)
            y1 = min(height, (max(ys) + 1) * cell)
            region = changed_mask[y0:y1, x0:x1]
            changed_pixels = int(region.sum())
            if changed_pixels == 0:
                continue
            objects.append({
                "bbox": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                "changed_pixels": changed_pixels,
                "changed_pixels_pct": round(changed_pixels / float(width * height) * 100.0, 4),
                "area_pct": round((x1 - x0) * (y1 - y0) / float(width * height) * 100.0, 4),
                "mean_abs_diff": round(float(per_pixel[y0:y1, x0:x1][region].mean()), 4),
            })
    objects.sort(key=lambda item: item["changed_pixels"], reverse=True)
    return objects[:20]


def _detect_instances_classical(image: Image.Image, config: dict) -> list[dict]:
    width, height = image.size
    scale = max(1, int(np.ceil(max(width, height) / 320.0)))
    small = image.resize((max(1, width // scale), max(1, height // scale)),
                         Image.Resampling.BILINEAR)
    rgb = np.asarray(small, dtype=np.float64)
    gray = np.asarray(small.convert("L"), dtype=np.float64)
    h, w = gray.shape
    margin = max(2, int(w * 0.08))
    background = np.median(
        np.concatenate([rgb[:, :margin, :], rgb[:, -margin:, :]], axis=1),
        axis=1,
    )
    color_distance = np.linalg.norm(rgb - background[:, None, :], axis=2)
    local = _box_mean(gray, 3)
    contrast = np.abs(gray - local)
    score = color_distance + 0.5 * contrast
    threshold = max(25.0, float(np.percentile(score, 90)))
    mask = score > threshold
    cell = max(2, min(6, min(h, w) // 40))
    rows = (h + cell - 1) // cell
    cols = (w + cell - 1) // cell
    active = np.zeros((rows, cols), dtype=bool)
    for row in range(rows):
        y0, y1 = row * cell, min(h, (row + 1) * cell)
        for col in range(cols):
            x0, x1 = col * cell, min(w, (col + 1) * cell)
            active[row, col] = bool(mask[y0:y1, x0:x1].any())
    seen = np.zeros_like(active)
    instances: list[dict] = []
    min_pct = float(config.get("min_instance_pct", 0.05))
    max_pct = float(config.get("max_instance_pct", 10.0))
    for row in range(rows):
        for col in range(cols):
            if not active[row, col] or seen[row, col]:
                continue
            stack = [(row, col)]
            seen[row, col] = True
            cells: list[tuple[int, int]] = []
            while stack:
                r, c = stack.pop()
                cells.append((r, c))
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols and active[nr, nc] and not seen[nr, nc]:
                            seen[nr, nc] = True
                            stack.append((nr, nc))
            ys = [r for r, _ in cells]
            xs = [c for _, c in cells]
            sx0 = min(xs) * cell
            sy0 = min(ys) * cell
            sx1 = min(w, (max(xs) + 1) * cell)
            sy1 = min(h, (max(ys) + 1) * cell)
            bw = sx1 - sx0
            bh = sy1 - sy0
            if bw <= 0 or bh <= 0:
                continue
            bbox_pct = bw * bh / float(w * h) * 100.0
            if bbox_pct < min_pct or bbox_pct > max_pct:
                continue
            aspect = bw / float(bh)
            if aspect < 0.1 or aspect > 10.0:
                continue
            local_mask = mask[sy0:sy1, sx0:sx1]
            fill = float(local_mask.mean()) if local_mask.size else 0.0
            if fill < 0.05:
                continue
            x0 = sx0 * scale
            y0 = sy0 * scale
            x1 = min(width, sx1 * scale)
            y1 = min(height, sy1 * scale)
            values = score[sy0:sy1, sx0:sx1][local_mask]
            mean_score = float(values.mean()) if values.size else 0.0
            mean_rgb = rgb[sy0:sy1, sx0:sx1][local_mask].mean(axis=0)
            std_rgb = rgb[sy0:sy1, sx0:sx1][local_mask].std(axis=0)
            instances.append({
                "bbox": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                "area_pct": round(bbox_pct, 4),
                "fill_pct": round(fill * 100.0, 4),
                "score": round(mean_score, 3),
                "centroid": [round((x0 + x1) / 2.0, 2), round((y0 + y1) / 2.0, 2)],
                "mean_rgb": [round(float(v), 2) for v in mean_rgb],
                "std_rgb": [round(float(v), 2) for v in std_rgb],
            })
    instances.sort(key=lambda item: item["score"] * (item["area_pct"] ** 0.5), reverse=True)
    limit = max(1, int(config.get("max_instances", 12)))
    instances = instances[:limit]
    for index, item in enumerate(instances, start=1):
        item["id"] = f"auto-{index}"
    return instances


def _detect_instances(image: Image.Image, config: dict,
                      segmented: dict | None = None) -> list[dict]:
    provider = str(config.get("provider") or "classical").lower()
    if provider in ("u2netp", "onnx", "learned"):
        try:
            return learned_segmentation.detect_instances(
                image, config, segmented=segmented)
        except learned_segmentation.SegmentationError as exc:
            raise VisualRegressionError(f"learned segmentation unavailable: {exc}") from exc
    return _detect_instances_classical(image, config)


def _bbox_iou(left: list[int], right: list[int]) -> float:
    lx, ly, lw, lh = left
    rx, ry, rw, rh = right
    x0 = max(lx, rx)
    y0 = max(ly, ry)
    x1 = min(lx + lw, rx + rw)
    y1 = min(ly + lh, ry + rh)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    intersection = (x1 - x0) * (y1 - y0)
    union = lw * lh + rw * rh - intersection
    return float(intersection) / float(union) if union > 0 else 0.0


def _match_instances(reference: list[dict], candidate: list[dict],
                     ref_gray: np.ndarray, cand_gray: np.ndarray,
                     config: dict) -> dict:
    min_iou = float(config.get("min_iou", 0.3))
    min_ssim = float(config.get("min_instance_ssim", 0.90))
    max_shift = float(config.get("max_center_shift_pct", 2.0))
    height, width = ref_gray.shape
    diagonal = max(1.0, float(np.hypot(width, height)))
    used: set[int] = set()
    matches: list[dict] = []
    missing: list[dict] = []
    for ref in reference:
        best_index = None
        best_iou = 0.0
        for index, cand in enumerate(candidate):
            if index in used:
                continue
            iou = _bbox_iou(ref["bbox"], cand["bbox"])
            if iou > best_iou:
                best_iou = iou
                best_index = index
        if best_index is None or best_iou < min_iou:
            missing.append(ref)
            continue
        used.add(best_index)
        cand = candidate[best_index]
        x, y, w, h = ref["bbox"]
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(width, int(x + w))
        y1 = min(height, int(y + h))
        if x1 - x0 < 2 or y1 - y0 < 2:
            region_ssim = 1.0
        else:
            keep = np.ones((y1 - y0, x1 - x0), dtype=bool)
            region_ssim = _ssim(ref_gray[y0:y1, x0:x1],
                                cand_gray[y0:y1, x0:x1], keep)
        dx = cand["centroid"][0] - ref["centroid"][0]
        dy = cand["centroid"][1] - ref["centroid"][1]
        shift_pct = float(np.hypot(dx, dy)) / diagonal * 100.0
        color_diff = float(np.abs(np.asarray(ref["mean_rgb"])
                                  - np.asarray(cand["mean_rgb"])).mean())
        ref_label = ref.get("semantic_label") or None
        cand_label = cand.get("semantic_label") or None
        if (ref_label in (None, "unknown")
                or cand_label in (None, "unknown")):
            label_match = None
        else:
            label_match = bool(ref_label == cand_label)
        status = "pass" if (
            best_iou >= min_iou
            and region_ssim >= min_ssim
            and shift_pct <= max_shift
        ) else "fail"
        matches.append({
            "reference_id": ref["id"],
            "candidate_id": cand["id"],
            "bbox": ref["bbox"],
            "candidate_bbox": cand["bbox"],
            "iou": round(best_iou, 4),
            "ssim": round(region_ssim, 6),
            "center_shift_pct": round(shift_pct, 4),
            "mean_color_diff": round(color_diff, 4),
            "reference_label": ref_label,
            "candidate_label": cand_label,
            "label_match": label_match,
            "status": status,
        })
    new = [cand for index, cand in enumerate(candidate) if index not in used]
    failures = [item["reference_id"] for item in matches if item["status"] != "pass"]
    label_mismatches = [
        f"{item['reference_label']}->{item['candidate_label']}"
        for item in matches if item.get("label_match") is False
    ]
    return {
        "matches": matches,
        "missing": missing,
        "new": new,
        "failures": failures,
        "label_mismatches": label_mismatches,
    }


def _object_results(reference: Image.Image, candidate: Image.Image,
                    ref_gray: np.ndarray, cand_gray: np.ndarray,
                    keep: np.ndarray, objects: list[dict] | None,
                    settings: dict, project_dir: str | Path | None) -> list[dict]:
    if not objects:
        return []
    base = Path(project_dir) if project_dir is not None else None
    ref_pixels = np.asarray(reference, dtype=np.int16)
    cand_pixels = np.asarray(candidate, dtype=np.int16)
    difference = np.abs(ref_pixels - cand_pixels).max(axis=2)
    results: list[dict] = []
    for index, item in enumerate(objects):
        if not isinstance(item, dict):
            continue
        name = item.get("name") or f"object-{index}"
        try:
            region, bbox, source = _object_region(item, reference.width,
                                                  reference.height, base)
        except VisualRegressionError as exc:
            results.append({"name": name, "status": "fail", "required": True,
                            "error": str(exc)})
            continue
        effective = region & keep
        if not effective.any():
            results.append({"name": name, "status": "fail", "required": True,
                            "error": "object region is fully masked",
                            "bbox": list(bbox)})
            continue
        mean_diff = float(difference[effective].mean())
        changed_pct = float((difference[effective] > int(settings["pixel_threshold"])).mean() * 100.0)
        ssim_value = _ssim(ref_gray, cand_gray, effective)
        histogram = _histogram_distance(ref_gray[effective], cand_gray[effective])
        x0, y0, x1, y1 = bbox
        ref_hash = _dhash(ref_gray[y0:y1, x0:x1])
        cand_hash = _dhash(cand_gray[y0:y1, x0:x1])
        dhash_distance = _hamming(ref_hash, cand_hash)
        std_ref = float(ref_gray[effective].std())
        std_cand = float(cand_gray[effective].std())
        min_std = float(item.get("min_std", 0.0))
        limits = {
            "min_ssim": float(item.get("min_ssim", settings["min_ssim"])),
            "max_mean_diff": float(item.get("max_mean_diff", settings["max_mean_diff"])),
            "max_pct_diff": float(item.get("max_pct_diff", settings["max_pct_diff"])),
            "max_histogram_distance": float(item.get(
                "max_histogram_distance", settings["max_histogram_distance"])),
            "max_dhash_distance": int(item.get(
                "max_dhash_distance", settings["max_dhash_distance"])),
            "min_std": min_std,
        }
        required = bool(item.get("required", True))
        status = "pass" if (
            mean_diff <= limits["max_mean_diff"]
            and changed_pct <= limits["max_pct_diff"]
            and ssim_value >= limits["min_ssim"]
            and histogram <= limits["max_histogram_distance"]
            and dhash_distance <= limits["max_dhash_distance"]
            and std_ref >= min_std
            and std_cand >= min_std
        ) else "fail"
        results.append({
            "name": name,
            "required": required,
            "status": status,
            "source": source,
            "bbox": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
            "coverage_pct": round(float(region.mean() * 100.0), 4),
            "mean_abs_diff": round(mean_diff, 4),
            "changed_pixels_pct": round(changed_pct, 4),
            "ssim": round(ssim_value, 6),
            "histogram_distance": round(histogram, 6),
            "dhash_distance": dhash_distance,
            "std_reference": round(std_ref, 4),
            "std_candidate": round(std_cand, 4),
            "limits": limits,
        })
    return results


def compare_images(
    reference: str | Path,
    candidate: str | Path,
    *,
    diff_path: str | Path | None = None,
    pixel_threshold: int = DEFAULT_PIXEL_THRESHOLD,
    max_mean_diff: float = DEFAULT_MAX_MEAN_DIFF,
    max_pct_diff: float = DEFAULT_MAX_PCT_DIFF,
    min_ssim: float = DEFAULT_MIN_SSIM,
    max_histogram_distance: float = DEFAULT_MAX_HISTOGRAM_DISTANCE,
    max_dhash_distance: int = DEFAULT_MAX_DHASH_DISTANCE,
    max_changed_objects: int = 8,
    max_largest_object_pct: float = 5.0,
    masks: list[dict] | None = None,
    image_masks: list[dict] | None = None,
    objects: list[dict] | None = None,
    instance_settings: dict | None = None,
    project_dir: str | Path | None = None,
    reference_name: str | None = None,
    perceptual_settings: dict | None = None,
) -> dict:
    reference = Path(reference)
    candidate = Path(candidate)
    if not reference.exists():
        raise VisualRegressionError(f"reference image not found: {reference}")
    if not candidate.exists():
        raise VisualRegressionError(f"candidate image not found: {candidate}")
    try:
        ref_image = Image.open(reference).convert("RGB")
        cand_image = Image.open(candidate).convert("RGB")
    except OSError as exc:
        raise VisualRegressionError(f"image could not be read: {exc}") from exc

    resized = cand_image.size != ref_image.size
    if resized:
        cand_image = cand_image.resize(ref_image.size, Image.Resampling.BILINEAR)

    ref_pixels = np.asarray(ref_image, dtype=np.int16)
    cand_pixels = np.asarray(cand_image, dtype=np.int16)
    difference = np.abs(ref_pixels - cand_pixels)
    keep, image_mask_details = _mask_array(
        masks, ref_image.width, ref_image.height,
        image_masks=image_masks, project_dir=project_dir,
    )
    if not keep.any():
        raise VisualRegressionError("masks cover the entire image")
    masked = ~keep
    mean_abs_diff = float(difference[keep].mean())
    per_pixel = difference.max(axis=2)
    changed_ratio = float((per_pixel[keep] > pixel_threshold).mean() * 100.0)
    ref_gray = _gray_array(ref_image)
    cand_gray = _gray_array(cand_image)
    # Ignored regions must not affect perceptual metrics. Replace them with the
    # reference so SSIM/dHash see an exact match there while kept pixels remain
    # the real candidate.
    cand_eval = np.where(keep, cand_gray, ref_gray)
    ssim_value = _ssim(ref_gray, cand_eval, keep)
    histogram_distance = _histogram_distance(ref_gray[keep], cand_gray[keep])
    ref_hash = _dhash(ref_gray)
    cand_hash = _dhash(cand_eval)
    dhash_distance = _hamming(ref_hash, cand_hash)
    changed_mask = (per_pixel > pixel_threshold) & keep
    change_objects = _changed_objects(changed_mask, per_pixel)
    largest_object_pct = max(
        (item["area_pct"] for item in change_objects), default=0.0
    )
    object_results = _object_results(
        ref_image, cand_image, ref_gray, cand_eval, keep,
        objects, {
            "pixel_threshold": pixel_threshold,
            "max_mean_diff": max_mean_diff,
            "max_pct_diff": max_pct_diff,
            "min_ssim": min_ssim,
            "max_histogram_distance": max_histogram_distance,
            "max_dhash_distance": max_dhash_distance,
        }, project_dir,
    )
    object_failures = [
        item["name"] for item in object_results
        if item.get("required", True) and item.get("status") != "pass"
    ]
    instance_result: dict = {"enabled": False}
    instances_ok = True
    learned_result: dict = {"enabled": False}
    learned_ok = True
    semantics_result: dict = {"enabled": False}
    semantics_ok = True
    if instance_settings and instance_settings.get("enabled"):
        selected_provider = str(instance_settings.get("provider") or "classical").lower()
        ref_segmented = cand_segmented = None
        if selected_provider in ("u2netp", "onnx", "learned"):
            try:
                ref_segmented = learned_segmentation.segment(
                    ref_image, instance_settings)
                cand_segmented = learned_segmentation.segment(
                    cand_image, instance_settings)
                learned_result = learned_segmentation.mask_metrics(
                    ref_segmented, cand_segmented, instance_settings)
                learned_result["enabled"] = True
                learned_ok = bool(learned_result.get("ok"))
            except learned_segmentation.SegmentationError as exc:
                raise VisualRegressionError(
                    f"learned metrics unavailable: {exc}") from exc
        reference_instances = _detect_instances(
            ref_image, instance_settings, segmented=ref_segmented)
        candidate_instances = _detect_instances(
            cand_image, instance_settings, segmented=cand_segmented)
        semantics_config = instance_settings.get("semantics") or {}
        if semantics_config.get("enabled"):
            semantics_result = {
                "enabled": True,
                "reference_name": _reference_key(reference_name) or "default",
                "path": str(semantics_path(project_dir, reference_name)) if project_dir is not None else None,
                "min_confidence": float(semantics_config.get("min_confidence", 0.45)),
            }
            semantics_model = (load_semantics(project_dir, reference_name)
                               if project_dir is not None else None)
            if semantics_model is None:
                semantics_result["error"] = (
                    "no learned semantic labels; label the reference first")
                semantics_ok = False
            elif semantics_model.get("reference_sha256") != _sha256(reference):
                semantics_result["error"] = (
                    "reference changed since semantics were learned; re-learn labels")
                semantics_ok = False
            elif (semantics_model.get("provider")
                  and semantics_model.get("provider") != selected_provider):
                semantics_result["error"] = (
                    f"semantics were learned with {semantics_model.get('provider')}; "
                    f"re-learn with {selected_provider}")
                semantics_ok = False
            else:
                reference_instances = learned_segmentation.classify_instances(
                    reference_instances, semantics_model,
                    ref_image.width, ref_image.height,
                    float(semantics_config.get("min_confidence", 0.45)))
                candidate_instances = learned_segmentation.classify_instances(
                    candidate_instances, semantics_model,
                    ref_image.width, ref_image.height,
                    float(semantics_config.get("min_confidence", 0.45)))
                reference_counts: dict[str, int] = {}
                for item in reference_instances:
                    label = item.get("semantic_label") or "unknown"
                    reference_counts[label] = reference_counts.get(label, 0) + 1
                candidate_counts: dict[str, int] = {}
                for item in candidate_instances:
                    label = item.get("semantic_label") or "unknown"
                    candidate_counts[label] = candidate_counts.get(label, 0) + 1
                semantics_result.update({
                    "model": {
                        "provider": semantics_model.get("provider"),
                        "labels": semantics_model.get("labels"),
                        "reference_sha256": semantics_model.get("reference_sha256"),
                        "approved_by": semantics_model.get("approved_by"),
                        "created_at": semantics_model.get("created_at"),
                    },
                    "reference_labels": reference_counts,
                    "candidate_labels": candidate_counts,
                })
        matched = _match_instances(
            reference_instances, candidate_instances,
            ref_gray, cand_eval, instance_settings,
        )
        max_missing = int(instance_settings.get("max_missing", 0))
        max_new = int(instance_settings.get("max_new", 0))
        if semantics_result.get("enabled") and "error" not in semantics_result:
            missing_labels = [
                item.get("semantic_label")
                for item in matched["missing"]
                if item.get("semantic_label") not in (None, "unknown")
            ]
            semantic_failures = (
                [f"{label} missing" for label in missing_labels]
                + list(matched.get("label_mismatches") or [])
            )
            semantics_result["failures"] = semantic_failures
            semantics_result["ok"] = not semantic_failures
            semantics_ok = not semantic_failures
        elif semantics_result.get("enabled"):
            semantics_result["failures"] = [semantics_result.get("error")]
            semantics_result["ok"] = False
        instances_ok = (
            len(matched["missing"]) <= max_missing
            and len(matched["new"]) <= max_new
            and not matched["failures"]
            and semantics_ok
        )
        model_info = (learned_segmentation.available(instance_settings)
                      if selected_provider in ("u2netp", "onnx", "learned")
                      else None)
        instance_result = {
            "enabled": True,
            "provider": selected_provider,
            "model": model_info,
            "learned": learned_result,
            "semantics": semantics_result,
            "config": dict(instance_settings),
            "reference": reference_instances,
            "candidate": candidate_instances,
            "matches": matched["matches"],
            "missing": matched["missing"],
            "new": matched["new"],
            "failures": matched["failures"],
            "label_mismatches": matched.get("label_mismatches") or [],
            "max_missing": max_missing,
            "max_new": max_new,
            "ok": instances_ok,
        }
    perceptual_result: dict = {"enabled": False}
    perceptual_ok = True
    if perceptual_settings and perceptual_settings.get("enabled"):
        try:
            perceptual_result = learned_perceptual.compare(
                reference, candidate, perceptual_settings)
        except learned_perceptual.PerceptualError as exc:
            raise VisualRegressionError(
                f"perceptual metric unavailable: {exc}") from exc
        perceptual_result["enabled"] = True
        perceptual_ok = bool(perceptual_result.get("ok"))
    status = "pass" if (
        mean_abs_diff <= max_mean_diff
        and changed_ratio <= max_pct_diff
        and ssim_value >= min_ssim
        and histogram_distance <= max_histogram_distance
        and dhash_distance <= max_dhash_distance
        and len(change_objects) <= max_changed_objects
        and largest_object_pct <= max_largest_object_pct
        and not object_failures
        and instances_ok
        and learned_ok
        and semantics_ok
        and perceptual_ok
    ) else "fail"

    written_diff = None
    if diff_path is not None:
        diff_path = Path(diff_path)
        diff_path.parent.mkdir(parents=True, exist_ok=True)
        amplified = ImageChops.difference(ref_image, cand_image).point(
            lambda value: min(255, value * 4)
        )
        amplified.save(diff_path)
        written_diff = str(diff_path)

    return {
        "status": status,
        "reference_path": str(reference),
        "candidate_path": str(candidate),
        "reference_sha256": _sha256(reference),
        "candidate_sha256": _sha256(candidate),
        "width": ref_image.width,
        "height": ref_image.height,
        "resized_candidate": resized,
        "mean_abs_diff": round(mean_abs_diff, 4),
        "changed_pixels_pct": round(changed_ratio, 4),
        "ssim": round(ssim_value, 6),
        "histogram_distance": round(histogram_distance, 6),
        "dhash_reference": ref_hash,
        "dhash_candidate": cand_hash,
        "dhash_distance": dhash_distance,
        "changed_objects": change_objects,
        "changed_object_count": len(change_objects),
        "largest_object_pct": round(largest_object_pct, 4),
        "objects": object_results,
        "object_failures": object_failures,
        "instances": instance_result,
        "learned": learned_result,
        "semantics": semantics_result,
        "perceptual": perceptual_result,
        "pixel_threshold": pixel_threshold,
        "max_mean_diff": max_mean_diff,
        "max_pct_diff": max_pct_diff,
        "min_ssim": min_ssim,
        "max_histogram_distance": max_histogram_distance,
        "max_dhash_distance": max_dhash_distance,
        "max_changed_objects": max_changed_objects,
        "max_largest_object_pct": max_largest_object_pct,
        "masks": masks or [],
        "image_masks": image_mask_details,
        "masked_pixels_pct": round(float(masked.mean() * 100.0), 4),
        "diff_path": written_diff,
    }


def _reference_key(name: str | None) -> str:
    raw = str(name or "").strip().lower()
    if raw in ("", "default", "legacy"):
        return ""
    if not re.match(r"^[a-z0-9][a-z0-9._-]{0,63}$", raw):
        raise VisualRegressionError(
            "reference name must start with a letter or digit and contain "
            "only lowercase letters, digits, dots, underscores, or hyphens")
    return raw


def reference_paths(project_dir: str | Path,
                    name: str | None = None) -> tuple[Path, Path]:
    folder = Path(project_dir) / REFERENCE_DIR
    key = _reference_key(name)
    if not key:
        return folder / REFERENCE_IMAGE, folder / REFERENCE_META
    set_dir = folder / REFERENCE_SETS_DIR / key
    return set_dir / REFERENCE_IMAGE, set_dir / REFERENCE_META


def latest_screenshot(project_dir: str | Path, include_webgl: bool = False,
                      prefix: str | None = None) -> Path | None:
    folder = Path(project_dir) / "screenshots"
    if not folder.exists():
        return None
    shots = sorted(
        (
            path for path in folder.glob("*.png")
            if not path.name.endswith("-diff.png")
            and (include_webgl or not path.name.startswith("webgl-"))
            and (not prefix or path.name.startswith(str(prefix)))
        ),
        key=lambda path: path.stat().st_mtime,
    )
    return shots[-1] if shots else None


def approve_reference(project_dir: str | Path, source: str | Path,
                      approved_by: str, *, name: str | None = None,
                      platform: str = "", variant: str = "",
                      screenshot_prefix: str = "") -> dict:
    """Copy a screenshot to the selected reference and record named approval."""
    source = Path(source)
    if not source.exists():
        raise VisualRegressionError(f"source screenshot not found: {source}")
    if not approved_by or not approved_by.strip():
        raise VisualRegressionError("approved_by is required")
    key = _reference_key(name)
    reference, meta_path = reference_paths(project_dir, key)
    reference.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, reference)
    try:
        with Image.open(reference) as image:
            width, height = image.size
    except OSError as exc:
        raise VisualRegressionError(f"reference image could not be read: {exc}") from exc
    data = {
        "schema": "cinti-dex.visual-reference/1",
        "name": key or "default",
        "platform": str(platform or "").strip(),
        "variant": str(variant or "").strip(),
        "screenshot_prefix": str(screenshot_prefix or "").strip(),
        "approved_by": approved_by.strip(),
        "approved_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_screenshot": str(source),
        "reference_path": str(reference),
        "sha256": _sha256(reference),
        "bytes": reference.stat().st_size,
        "width": width,
        "height": height,
    }
    meta_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def load_reference(project_dir: str | Path,
                   name: str | None = None) -> dict | None:
    reference, meta_path = reference_paths(project_dir, name)
    if not reference.exists():
        return None
    data: dict = {}
    if meta_path.exists():
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
    data.setdefault("name", _reference_key(name) or "default")
    data.setdefault("reference_path", str(reference))
    data.setdefault("sha256", _sha256(reference))
    data.setdefault("bytes", reference.stat().st_size)
    return data


def list_references(project_dir: str | Path) -> list[dict]:
    folder = Path(project_dir) / REFERENCE_DIR
    settings = load_settings(project_dir)
    selected = _reference_key(settings.get("reference"))
    names: list[str] = []
    if (folder / REFERENCE_IMAGE).is_file():
        names.append("default")
    set_root = folder / REFERENCE_SETS_DIR
    if set_root.is_dir():
        for path in sorted(set_root.iterdir()):
            if path.is_dir() and (path / REFERENCE_IMAGE).is_file():
                names.append(path.name)
    items = []
    for name in names:
        key = "" if name == "default" else name
        data = load_reference(project_dir, key)
        if data is None:
            continue
        data["name"] = name
        data["selected"] = (key == selected) if selected else (name == "default")
        data["semantics_available"] = semantics_path(project_dir, key).is_file()
        items.append(data)
    return items


def select_reference(project_dir: str | Path, name: str | None) -> dict:
    key = _reference_key(name)
    reference, _ = reference_paths(project_dir, key)
    if not reference.is_file():
        raise FileNotFoundError(f"visual reference not found: {key or 'default'}")
    settings = load_settings(project_dir)
    settings["reference"] = key
    save_settings(project_dir, settings)
    return load_settings(project_dir)


def delete_reference(project_dir: str | Path, name: str | None) -> bool:
    key = _reference_key(name)
    if not key:
        raise VisualRegressionError("the default reference cannot be deleted")
    reference, meta_path = reference_paths(project_dir, key)
    if not reference.is_file() and not meta_path.is_file():
        raise FileNotFoundError(f"visual reference not found: {key}")
    reference.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)
    settings = load_settings(project_dir)
    if _reference_key(settings.get("reference")) == key:
        settings["reference"] = ""
        save_settings(project_dir, settings)
    parent = reference.parent
    try:
        parent.rmdir()
    except OSError:
        pass
    return True


def reference_context(project_dir: str | Path) -> dict:
    settings = load_settings(project_dir)
    name = _reference_key(settings.get("reference"))
    reference, meta_path = reference_paths(project_dir, name)
    meta = load_reference(project_dir, name) or {}
    return {
        "name": name or "default",
        "reference": reference,
        "meta_path": meta_path,
        "meta": meta,
        "settings": settings,
        "screenshot_prefix": str(meta.get("screenshot_prefix") or ""),
        "include_webgl": bool(
            str(meta.get("platform") or "").lower() == "webgl"
            or str(meta.get("screenshot_prefix") or "").startswith("webgl-")),
    }


def settings_path(project_dir: str | Path) -> Path:
    return Path(project_dir) / SETTINGS_FILE


def validate_settings(settings: dict, project_dir: str | Path | None = None) -> list[str]:
    if not isinstance(settings, dict):
        return ["visual settings must be an object"]
    problems: list[str] = []
    reference = settings.get("reference", "")
    if not isinstance(reference, str):
        problems.append("reference must be a string")
    else:
        try:
            _reference_key(reference)
        except VisualRegressionError as exc:
            problems.append(str(exc))
    perceptual = settings.get("perceptual", {})
    if not isinstance(perceptual, dict):
        problems.append("perceptual must be an object")
    else:
        if "enabled" in perceptual and not isinstance(perceptual["enabled"], bool):
            problems.append("perceptual enabled must be boolean")
        provider = perceptual.get("provider", "clip")
        if provider not in ("clip",):
            problems.append("perceptual provider must be clip")
        model_path = perceptual.get("model_path", "")
        if not isinstance(model_path, str):
            problems.append("perceptual model_path must be a string")
        minimum = perceptual.get("min_similarity", 0.97)
        if (not isinstance(minimum, (int, float))
                or isinstance(minimum, bool) or not 0 <= minimum <= 1):
            problems.append("perceptual min_similarity must be a number 0..1")
    pixel = settings.get("pixel_threshold", DEFAULT_PIXEL_THRESHOLD)
    if not isinstance(pixel, int) or isinstance(pixel, bool) or not 0 <= pixel <= 255:
        problems.append("pixel_threshold must be an integer 0..255")
    mean = settings.get("max_mean_diff", DEFAULT_MAX_MEAN_DIFF)
    if not isinstance(mean, (int, float)) or isinstance(mean, bool) or mean < 0:
        problems.append("max_mean_diff must be a non-negative number")
    pct = settings.get("max_pct_diff", DEFAULT_MAX_PCT_DIFF)
    if not isinstance(pct, (int, float)) or isinstance(pct, bool) or not 0 <= pct <= 100:
        problems.append("max_pct_diff must be a number 0..100")
    ssim = settings.get("min_ssim", DEFAULT_MIN_SSIM)
    if not isinstance(ssim, (int, float)) or isinstance(ssim, bool) or not 0 <= ssim <= 1:
        problems.append("min_ssim must be a number 0..1")
    histogram = settings.get("max_histogram_distance", DEFAULT_MAX_HISTOGRAM_DISTANCE)
    if (not isinstance(histogram, (int, float)) or isinstance(histogram, bool)
            or not 0 <= histogram <= 1):
        problems.append("max_histogram_distance must be a number 0..1")
    dhash = settings.get("max_dhash_distance", DEFAULT_MAX_DHASH_DISTANCE)
    if not isinstance(dhash, int) or isinstance(dhash, bool) or not 0 <= dhash <= 64:
        problems.append("max_dhash_distance must be an integer 0..64")
    max_objects = settings.get("max_changed_objects", 8)
    if not isinstance(max_objects, int) or isinstance(max_objects, bool) or max_objects < 0:
        problems.append("max_changed_objects must be a non-negative integer")
    max_largest = settings.get("max_largest_object_pct", 5.0)
    if (not isinstance(max_largest, (int, float)) or isinstance(max_largest, bool)
            or not 0 <= max_largest <= 100):
        problems.append("max_largest_object_pct must be a number 0..100")
    masks = settings.get("masks", [])
    if not isinstance(masks, list):
        problems.append("masks must be a list")
    else:
        for index, mask in enumerate(masks):
            if not isinstance(mask, dict):
                problems.append(f"mask {index} must be an object")
                continue
            for key in ("x", "y", "width", "height"):
                value = mask.get(key)
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    problems.append(f"mask {index} {key} must be a number")
            if isinstance(mask.get("width"), (int, float)) and mask.get("width") <= 0:
                problems.append(f"mask {index} width must be positive")
            if isinstance(mask.get("height"), (int, float)) and mask.get("height") <= 0:
                problems.append(f"mask {index} height must be positive")
            if "normalized" in mask and not isinstance(mask["normalized"], bool):
                problems.append(f"mask {index} normalized must be boolean")
    image_masks = settings.get("image_masks", [])
    if not isinstance(image_masks, list):
        problems.append("image_masks must be a list")
    else:
        base = Path(project_dir) if project_dir is not None else None
        for index, item in enumerate(image_masks):
            if not isinstance(item, dict):
                problems.append(f"image mask {index} must be an object")
                continue
            path = item.get("path")
            if not isinstance(path, str) or not path.strip():
                problems.append(f"image mask {index} path must be a non-empty string")
                continue
            if "name" in item and not isinstance(item["name"], str):
                problems.append(f"image mask {index} name must be a string")
            if "invert" in item and not isinstance(item["invert"], bool):
                problems.append(f"image mask {index} invert must be boolean")
            if base is not None:
                try:
                    _resolve_image_mask(item, base)
                except VisualRegressionError as exc:
                    problems.append(f"image mask {index}: {exc}")
    objects = settings.get("objects", [])
    if not isinstance(objects, list):
        problems.append("objects must be a list")
    else:
        for index, item in enumerate(objects):
            if not isinstance(item, dict):
                problems.append(f"object {index} must be an object")
                continue
            if "name" in item and not isinstance(item["name"], str):
                problems.append(f"object {index} name must be a string")
            if "required" in item and not isinstance(item["required"], bool):
                problems.append(f"object {index} required must be boolean")
            raw = item.get("mask") or item.get("path")
            if raw:
                if not isinstance(raw, str) or not raw.strip():
                    problems.append(f"object {index} mask must be a non-empty string")
                elif project_dir is not None:
                    try:
                        base = Path(project_dir)
                        path = _resolve_image_mask({"path": raw}, base)
                        values = _image_mask_values(path)
                        if not values.any():
                            raise VisualRegressionError("object mask is empty")
                    except VisualRegressionError as exc:
                        problems.append(f"object {index}: {exc}")
            else:
                for key in ("x", "y", "width", "height"):
                    value = item.get(key)
                    if not isinstance(value, (int, float)) or isinstance(value, bool):
                        problems.append(f"object {index} {key} must be a number")
                if isinstance(item.get("width"), (int, float)) and item.get("width") <= 0:
                    problems.append(f"object {index} width must be positive")
                if isinstance(item.get("height"), (int, float)) and item.get("height") <= 0:
                    problems.append(f"object {index} height must be positive")
                if "normalized" in item and not isinstance(item["normalized"], bool):
                    problems.append(f"object {index} normalized must be boolean")
            for key in ("min_ssim", "max_histogram_distance"):
                value = item.get(key)
                if value is not None and (not isinstance(value, (int, float))
                                          or isinstance(value, bool)
                                          or not 0 <= value <= 1):
                    problems.append(f"object {index} {key} must be a number 0..1")
            for key in ("max_mean_diff", "max_pct_diff", "min_std"):
                value = item.get(key)
                if value is not None and (not isinstance(value, (int, float))
                                          or isinstance(value, bool) or value < 0):
                    problems.append(f"object {index} {key} must be a non-negative number")
            if "max_pct_diff" in item and isinstance(item["max_pct_diff"], (int, float)) \
                    and item["max_pct_diff"] > 100:
                problems.append(f"object {index} max_pct_diff must be 0..100")
            value = item.get("max_dhash_distance")
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)
                                      or not 0 <= value <= 64):
                problems.append(f"object {index} max_dhash_distance must be an integer 0..64")
    instances = settings.get("instances", default_instances())
    if not isinstance(instances, dict):
        problems.append("instances must be an object")
    else:
        if "enabled" in instances and not isinstance(instances["enabled"], bool):
            problems.append("instances enabled must be boolean")
        max_instances = instances.get("max_instances", 12)
        if (not isinstance(max_instances, int) or isinstance(max_instances, bool)
                or not 1 <= max_instances <= 100):
            problems.append("instances max_instances must be an integer 1..100")
        min_pct = instances.get("min_instance_pct", 0.05)
        max_pct = instances.get("max_instance_pct", 10.0)
        for name, value in (("min_instance_pct", min_pct), ("max_instance_pct", max_pct)):
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not 0 <= value <= 100):
                problems.append(f"instances {name} must be a number 0..100")
        if (isinstance(min_pct, (int, float)) and isinstance(max_pct, (int, float))
                and min_pct >= max_pct):
            problems.append("instances min_instance_pct must be less than max_instance_pct")
        for name in ("min_iou", "min_instance_ssim"):
            value = instances.get(name, 0.3 if name == "min_iou" else 0.90)
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not 0 <= value <= 1):
                problems.append(f"instances {name} must be a number 0..1")
        shift = instances.get("max_center_shift_pct", 2.0)
        if (not isinstance(shift, (int, float)) or isinstance(shift, bool)
                or not 0 <= shift <= 100):
            problems.append("instances max_center_shift_pct must be a number 0..100")
        for name in ("max_missing", "max_new"):
            value = instances.get(name, 0)
            if (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                problems.append(f"instances {name} must be a non-negative integer")
        provider = instances.get("provider", "classical")
        if provider not in ("classical", "u2netp", "onnx", "learned"):
            problems.append("instances provider must be classical, u2netp, onnx, or learned")
        threshold = instances.get("threshold", 0.5)
        if (not isinstance(threshold, (int, float)) or isinstance(threshold, bool)
                or not 0 <= threshold <= 1):
            problems.append("instances threshold must be a number 0..1")
        model_path = instances.get("model_path", "")
        if not isinstance(model_path, str):
            problems.append("instances model_path must be a string")
        min_mask_iou = instances.get("min_mask_iou", 0.85)
        if (not isinstance(min_mask_iou, (int, float)) or isinstance(min_mask_iou, bool)
                or not 0 <= min_mask_iou <= 1):
            problems.append("instances min_mask_iou must be a number 0..1")
        max_mask_delta = instances.get("max_mask_pct_delta", 5.0)
        if (not isinstance(max_mask_delta, (int, float))
                or isinstance(max_mask_delta, bool)
                or not 0 <= max_mask_delta <= 100):
            problems.append("instances max_mask_pct_delta must be a number 0..100")
        semantics = instances.get("semantics", {})
        if not isinstance(semantics, dict):
            problems.append("instances semantics must be an object")
        else:
            if "enabled" in semantics and not isinstance(semantics["enabled"], bool):
                problems.append("instances semantics enabled must be boolean")
            confidence = semantics.get("min_confidence", 0.45)
            if (not isinstance(confidence, (int, float))
                    or isinstance(confidence, bool)
                    or not 0 <= confidence <= 1):
                problems.append("instances semantics min_confidence must be a number 0..1")
    return problems


def load_settings(project_dir: str | Path) -> dict:
    path = settings_path(project_dir)
    settings = default_settings()
    if path.exists():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VisualRegressionError(f"visual settings could not be parsed: {exc}") from exc
        if not isinstance(stored, dict):
            raise VisualRegressionError("visual settings must be an object")
        settings.update(stored)
        settings["schema"] = SETTINGS_SCHEMA
    problems = validate_settings(settings, project_dir)
    if problems:
        raise VisualRegressionError("visual settings invalid: " + "; ".join(problems))
    return settings


def save_settings(project_dir: str | Path, settings: dict) -> Path:
    problems = validate_settings(settings, project_dir)
    if problems:
        raise VisualRegressionError("; ".join(problems))
    document = default_settings()
    document.update(settings)
    document["schema"] = SETTINGS_SCHEMA
    if isinstance(document.get("reference"), str):
        document["reference"] = _reference_key(document["reference"])
    path = settings_path(project_dir)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def semantics_path(project_dir: str | Path,
                   reference_name: str | None = None) -> Path:
    key = _reference_key(reference_name)
    if not key:
        return Path(project_dir) / SEMANTICS_FILE
    return (Path(project_dir) / REFERENCE_DIR / REFERENCE_SETS_DIR / key
            / SEMANTICS_FILE)


def load_semantics(project_dir: str | Path,
                   reference_name: str | None = None) -> dict | None:
    path = semantics_path(project_dir, reference_name)
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VisualRegressionError(
            f"visual semantics could not be parsed: {exc}") from exc
    if not isinstance(document, dict):
        raise VisualRegressionError("visual semantics must be an object")
    return document


def learn_semantics(project_dir: str | Path, reference: str | Path,
                    labels: dict, instance_settings: dict,
                    approved_by: str,
                    reference_name: str | None = None) -> dict:
    if not str(approved_by or "").strip():
        raise VisualRegressionError("approved_by is required")
    reference = Path(reference)
    if not reference.is_file():
        raise VisualRegressionError(f"reference image not found: {reference}")
    if not instance_settings.get("enabled"):
        raise VisualRegressionError(
            "enable auto instances before learning semantic labels")
    try:
        with Image.open(reference) as image:
            image = image.convert("RGB")
            instances = _detect_instances(image, instance_settings)
            model = learned_segmentation.learn_semantics(
                image, labels, instance_settings, instances=instances)
    except OSError as exc:
        raise VisualRegressionError(
            f"reference image could not be read: {exc}") from exc
    model.update({
        "schema": SEMANTICS_SCHEMA,
        "reference_sha256": _sha256(reference),
        "reference_path": str(reference),
        "reference_name": _reference_key(reference_name) or "default",
        "approved_by": str(approved_by).strip(),
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    })
    path = semantics_path(project_dir, reference_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
    return model


def compare_with_settings(project_dir: str | Path, reference: str | Path,
                          candidate: str | Path, *,
                          diff_path: str | Path | None = None,
                          disable_semantics: bool = False) -> dict:
    settings = load_settings(project_dir)
    instance_settings = dict(settings.get("instances", default_instances()))
    if disable_semantics:
        semantics = dict(instance_settings.get("semantics") or {})
        semantics["enabled"] = False
        instance_settings["semantics"] = semantics
    return compare_images(
        reference, candidate,
        diff_path=diff_path,
        pixel_threshold=settings["pixel_threshold"],
        max_mean_diff=settings["max_mean_diff"],
        max_pct_diff=settings["max_pct_diff"],
        min_ssim=settings["min_ssim"],
        max_histogram_distance=settings["max_histogram_distance"],
        max_dhash_distance=settings["max_dhash_distance"],
        max_changed_objects=settings.get("max_changed_objects", 8),
        max_largest_object_pct=settings.get("max_largest_object_pct", 5.0),
        masks=settings["masks"],
        image_masks=settings.get("image_masks", []),
        objects=settings.get("objects", []),
        instance_settings=instance_settings,
        project_dir=project_dir,
        reference_name=settings.get("reference") or None,
        perceptual_settings=settings.get("perceptual", {}),
    )