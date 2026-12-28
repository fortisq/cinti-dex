"""Shared ONNX model resolution and loading for optional learned metrics."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path


class ModelError(ValueError):
    pass


def resolve_path(raw: str | Path | None, default: Path, root: Path) -> Path:
    if not raw:
        return default
    path = Path(str(raw))
    if not path.is_absolute():
        path = root / path
    return path.resolve()


@lru_cache(maxsize=8)
def model_hash(path: str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@lru_cache(maxsize=4)
def session(path: str):
    try:
        import onnxruntime as ort
    except Exception as exc:  # pragma: no cover - environment dependent
        raise ModelError("onnxruntime is not installed") from exc
    if not Path(path).is_file():
        raise ModelError(f"ONNX model not found: {path}")
    return ort.InferenceSession(path, providers=["CPUExecutionProvider"])


def available(path: str | Path, provider: str) -> dict:
    """Report model/runtime availability and the model's input/output shapes."""
    path = Path(path)
    try:
        import onnxruntime as ort
        runtime = ort.__version__
        runtime_ok = True
    except Exception:  # pragma: no cover - environment dependent
        runtime = None
        runtime_ok = False
    result = {
        "provider": provider,
        "model_path": str(path),
        "model_exists": path.is_file(),
        "model_bytes": path.stat().st_size if path.is_file() else 0,
        "model_sha256": model_hash(str(path)) if path.is_file() else None,
        "runtime": runtime,
        "runtime_ok": runtime_ok,
        "available": bool(runtime_ok and path.is_file()),
    }
    if result["available"]:
        try:
            loaded = session(str(path))
            result["input"] = [
                {"name": item.name, "shape": item.shape, "type": item.type}
                for item in loaded.get_inputs()
            ]
            result["outputs"] = [
                {"name": item.name, "shape": item.shape, "type": item.type}
                for item in loaded.get_outputs()
            ]
        except Exception as exc:  # pragma: no cover - model/runtime dependent
            result["available"] = False
            result["error"] = str(exc)
    return result