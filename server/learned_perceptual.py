"""Optional local CLIP perceptual distance for visual regression.

The model is the MIT-licensed Xenova CLIP ViT-B/32 vision encoder export
(``vision_model_quantized.onnx``). It is CPU-only and optional: importing this
module does not require onnxruntime until the adapter is used.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

import onnx_model

DEFAULT_MODEL = (Path(__file__).resolve().parent / "models"
                 / "clip-vit-base-patch32-vision-quantized.onnx")
DEFAULT_SIZE = 224
DEFAULT_MIN_SIMILARITY = 0.97
CLIP_MEAN = np.asarray([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
CLIP_STD = np.asarray([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)


class PerceptualError(ValueError):
    pass


def _model_path(config: dict | None = None) -> Path:
    return onnx_model.resolve_path(
        (config or {}).get("model_path") or "",
        DEFAULT_MODEL,
        Path(__file__).resolve().parent.parent,
    )


def _model_hash(path: str) -> str:
    return onnx_model.model_hash(path)


def _session(path: str):
    try:
        return onnx_model.session(path)
    except onnx_model.ModelError as exc:
        raise PerceptualError(
            "onnxruntime is not installed; install it to enable CLIP metrics"
            if "onnxruntime" in str(exc)
            else f"CLIP model not found: {path}"
        ) from exc


def available(config: dict | None = None) -> dict:
    return onnx_model.available(_model_path(config), "clip")


def _tensor(image: Image.Image, size: int) -> np.ndarray:
    image = image.convert("RGB")
    width, height = image.size
    scale = size / float(max(1, min(width, height)))
    resized = image.resize(
        (max(size, int(round(width * scale))),
         max(size, int(round(height * scale)))),
        Image.Resampling.BICUBIC,
    )
    left = max(0, (resized.width - size) // 2)
    top = max(0, (resized.height - size) // 2)
    crop = resized.crop((left, top, left + size, top + size))
    array = np.asarray(crop, dtype=np.float32) / 255.0
    array = (array - CLIP_MEAN) / CLIP_STD
    return np.transpose(array, (2, 0, 1))[None, :, :, :].astype(np.float32)


def embedding(image: Image.Image, config: dict | None = None) -> np.ndarray:
    config = config or {}
    path = _model_path(config)
    session = _session(str(path))
    input_meta = session.get_inputs()[0]
    shape = input_meta.shape or []
    size = (shape[2] if len(shape) > 2 and isinstance(shape[2], int)
            else int(config.get("size", DEFAULT_SIZE)))
    outputs = session.run(None, {
        input_meta.name: _tensor(image, size),
    })
    if not outputs:
        raise PerceptualError("CLIP model returned no outputs")
    vector = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vector))
    if norm <= 0:
        raise PerceptualError("CLIP model returned an empty embedding")
    return vector / norm


def compare(reference: str | Path, candidate: str | Path,
            config: dict | None = None) -> dict:
    config = config or {}
    path = _model_path(config)
    if not path.is_file():
        raise PerceptualError(f"CLIP model not found: {path}")
    try:
        with Image.open(reference) as image:
            ref_vector = embedding(image, config)
        with Image.open(candidate) as image:
            cand_vector = embedding(image, config)
    except OSError as exc:
        raise PerceptualError(f"image could not be read: {exc}") from exc
    similarity = float(np.dot(ref_vector, cand_vector))
    similarity = max(-1.0, min(1.0, similarity))
    min_similarity = float(config.get("min_similarity", DEFAULT_MIN_SIMILARITY))
    return {
        "provider": "clip",
        "model": {
            "path": str(path),
            "sha256": _model_hash(str(path)),
            "bytes": path.stat().st_size,
        },
        "cosine_similarity": round(similarity, 6),
        "distance": round(1.0 - similarity, 6),
        "min_similarity": min_similarity,
        "ok": bool(similarity >= min_similarity),
    }