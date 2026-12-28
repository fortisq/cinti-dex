"""
Cinti DEX - Blender normalisation runner.

Runs the headless normalisation script before Unity import and returns the
validation report. Tests inject a fake runner; the live pilot uses the installed
Blender executable.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

TEMPLATE = Path(__file__).resolve().parent / "blender_templates" / "normalize_model.py"


class NormalisationError(RuntimeError):
    pass


def _version_from_path(path: Path) -> str | None:
    match = re.search(r"blender[-_ ]?(\d+\.\d+(?:\.\d+)?)", path.as_posix(), re.I)
    if match:
        return match.group(1)
    match = re.search(r"(\d+\.\d+\.\d+)", path.as_posix())
    return match.group(1) if match else None


class BlenderNormalizer:
    def __init__(self, blender_path: str | Path | None = None,
                 runner: Callable[[list[str], int], tuple[int, str]] | None = None,
                 timeout: int = 900):
        self.blender_path = Path(blender_path) if blender_path else None
        self.runner = runner or self._run
        self.timeout = timeout

    def detect_blender(self) -> tuple[Path | None, str | None]:
        if self.blender_path and self.blender_path.exists():
            return self.blender_path, _version_from_path(self.blender_path)
        for env_name in ("BLENDER_PATH", "BLENDER"):
            value = os.environ.get(env_name)
            if value and Path(value).exists():
                path = Path(value)
                return path, _version_from_path(path)
        candidates: list[Path] = []
        patterns = [
            Path("C:/Program Files/Blender Foundation").glob("Blender */blender.exe"),
            (Path.home() / "Tools").glob("*/blender-*/blender.exe"),
            Path("G:/Engines").glob("Blender*/blender.exe"),
        ]
        for pattern in patterns:
            candidates.extend(p for p in pattern if p.exists())
        found = shutil.which("blender")
        if found:
            candidates.append(Path(found))
        if not candidates:
            return None, None
        candidates.sort(key=lambda p: _version_from_path(p) or "", reverse=True)
        path = candidates[0]
        return path, _version_from_path(path)

    def _run(self, command: list[str], timeout: int) -> tuple[int, str]:
        try:
            process = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
            return process.returncode, (process.stdout or "") + (process.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "TIMEOUT"

    def normalize(self, source: str | Path, output: str | Path, *,
                  role: str, target_height: float, report_path: str | Path,
                  static_mesh: bool = False, as_made: bool = False,
                  longest: float = 0.0, lay: str = "",
                  animations: list[str | Path] | None = None) -> dict:
        source = Path(source)
        output = Path(output)
        report_path = Path(report_path)
        if not source.exists():
            raise NormalisationError(f"source model not found: {source}")
        blender, version = self.detect_blender()
        if not blender:
            raise NormalisationError("Blender executable not found")
        output.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            str(blender),
            "-b",
            "--factory-startup",
            "--python", str(TEMPLATE),
            "--",
            "--input", str(source),
            "--output", str(output),
            "--role", role,
            "--target-height", str(target_height),
            "--report", str(report_path),
        ]
        if static_mesh:
            command.append("--static")
        if as_made:
            command.append("--as-made")
        if longest:                              # a card, a rug: measured by its longest side, see cast_flat
            command.extend(["--target-longest", str(longest)])
        if lay:
            command.extend(["--lay", lay])
        for animation in animations or []:
            command.extend(["--animation", str(animation)])
        started = time.time()
        code, log = self.runner(command, self.timeout)
        duration = round(time.time() - started, 2)
        if not report_path.exists():
            raise NormalisationError(
                f"Blender produced no report (exit {code}): {log[-1500:]}"
            )
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["duration_seconds"] = duration
        report["blender_path"] = str(blender)
        report["detected_version"] = version
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if code != 0 or report.get("status") != "pass" or not output.exists():
            raise NormalisationError(
                report.get("error") or f"normalisation failed (exit {code}): {log[-1200:]}"
            )
        return report