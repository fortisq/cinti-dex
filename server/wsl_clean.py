"""Fresh WSL2 clean-machine verification for Linux build artifacts.

Each run imports a clean golden rootfs into a new WSL distribution, injects the
artifact, verifies ELF/linkage/permissions, and executes it under xvfb with the
null graphics device. The guest has automount and Windows interop disabled, so
the artifact is delivered over stdin and no host workspace is visible.

This verifies the Linux clean-build artifact on a clean guest. Compilation still
uses the host Unity editor; a Linux Unity editor image is a separate backend.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import clean_build
import smoke_contract

SCHEMA = "cinti-dex.wsl-clean/1"
TARGET = "linux"
DEFAULT_BASE = os.environ.get("DEX_WSL_CLEAN_BASE", r"G:\WSL\dexclean-base.tar.gz")
DEFAULT_BASE_TARBALL = os.environ.get(
    "DEX_WSL_BASE_TARBALL", r"G:\WSL\ubuntu-base.tar.gz"
)


class WslCleanError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util
import guest_scripts
import wsl_guest

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


class WslBackend:
    """Real WSL2 backend; replaceable for tests."""

    def __init__(self, executable: str = "wsl.exe", timeout: int = 900):
        self.executable = executable
        self.timeout = timeout

    def _run(self, args: list[str], *, input_bytes: bytes | None = None,
             timeout: int | None = None) -> tuple[int, str]:
        try:
            process = subprocess.run(
                [self.executable, *args],
                input=input_bytes,
                capture_output=True,
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            output = ""
            if exc.stdout:
                output += exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout
            return 124, output + "\nWSL_TIMEOUT"
        output = (process.stdout or b"").decode("utf-8", "replace")
        error = (process.stderr or b"").decode("utf-8", "replace")
        if error.strip():
            output += "\nSTDERR:\n" + error
        return process.returncode, output

    def create(self, name: str, root: Path, base_image: Path) -> None:
        root.mkdir(parents=True, exist_ok=True)
        code, output = self._run(
            ["--import", name, str(root), str(base_image), "--version", "2"],
            timeout=300,
        )
        if code != 0:
            raise WslCleanError(f"wsl --import failed for {name}: {output[-2000:]}")

    def inject(self, name: str, data: bytes, destination: str) -> None:
        script = f"cat > {shlex.quote(destination)}"
        code, output = self._run(
            ["-d", name, "-u", "root", "-e", "bash", "-lc", script],
            input_bytes=data,
            timeout=300,
        )
        if code != 0:
            raise WslCleanError(f"artifact injection failed: {output[-2000:]}")

    def execute(self, name: str, script: str, timeout: int = 180) -> tuple[int, str]:
        return self._run(
            ["-d", name, "-u", "root", "-e", "bash", "-lc", script],
            timeout=timeout,
        )

    def read_file(self, name: str, path: str) -> bytes:
        try:
            process = subprocess.run(
                [self.executable, "-d", name, "-u", "root", "-e", "cat", path],
                capture_output=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired as exc:
            raise WslCleanError(f"guest file read timed out: {path}") from exc
        if process.returncode != 0:
            return b""
        return process.stdout or b""

    def destroy(self, name: str, root: Path) -> None:
        self._run(["--terminate", name], timeout=60)
        self._run(["--unregister", name], timeout=120)
        shutil.rmtree(root, ignore_errors=True)


def guest_script(timeout: int = 35, executable: str | None = None) -> str:
    """Unity verify guest script (see ``guest_scripts``)."""
    return guest_scripts.build("unity", mode="wsl", timeout=timeout,
                               executable=executable)


def _parse(output: str) -> dict:
    return wsl_guest.parse_guest(output, "unity")
def prepare_base(base_path: str | Path = DEFAULT_BASE,
                 tarball: str | Path = DEFAULT_BASE_TARBALL,
                 backend: WslBackend | None = None) -> dict:
    """Create a golden rootfs with runtime dependencies and isolation config."""
    backend = backend or WslBackend(timeout=1800)
    base_path = Path(base_path)
    tarball = Path(tarball)
    if not tarball.exists():
        raise WslCleanError(f"Ubuntu base tarball not found: {tarball}")
    base_path.parent.mkdir(parents=True, exist_ok=True)
    name = "dexcleanbase-" + uuid.uuid4().hex[:8]
    root = Path(tempfile.gettempdir()) / name
    backend.create(name, root, tarball)
    try:
        install = (
            "export DEBIAN_FRONTEND=noninteractive; "
            "apt-get update -qq; "
            "apt-get install -y -qq xvfb libgl1 libglu1-mesa libxcursor1 "
            "libxrandr2 libxinerama1 libxi6 libasound2t64 libpulse0 file unzip "
            "binutils python3 >/tmp/apt.log 2>&1; "
            "printf '[automount]\\nenabled=false\\n[interop]\\nenabled=false\\n"
            "appendWindowsPath=false\\n' > /etc/wsl.conf; "
            "tail -5 /tmp/apt.log"
        )
        code, output = backend.execute(name, install, timeout=900)
        if code != 0:
            raise WslCleanError(f"base image package install failed: {output[-3000:]}")
        backend._run(["--terminate", name], timeout=60)
        export = backend._run(
            ["--export", name, str(base_path)], timeout=600
        )
        if export[0] != 0:
            raise WslCleanError(f"base image export failed: {export[1][-3000:]}")
    finally:
        backend.destroy(name, root)
    return {
        "base_image": str(base_path),
        "bytes": base_path.stat().st_size,
        "sha256": _sha256(base_path),
        "created_at": _utcnow(),
    }


def run(project_dir: str | Path, *, artifact_path=None,
        base_image: str | Path = DEFAULT_BASE,
        backend: WslBackend | None = None, keep: bool = False,
        timeout: int = 180) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        build_record = clean_build.latest_record(project_dir, TARGET)
        if build_record is None:
            raise WslCleanError("no Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise WslCleanError(f"artifact not found: {artifact}")
    base = Path(base_image)
    if not base.exists():
        raise WslCleanError(
            f"clean WSL base image not found: {base}; run wsl_clean.py --prepare-base"
        )
    if artifact.stat().st_size <= 0:
        raise WslCleanError("artifact is empty")
    backend = backend or WslBackend()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    name = "dexclean-" + uuid.uuid4().hex[:10]
    root = Path(os.environ.get("DEX_WSL_INSTANCE_ROOT", tempfile.gettempdir())) / name
    started = time.time()
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "backend": "wsl2-fresh-rootfs",
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "base_image": str(base),
        "base_image_sha256": _sha256(base),
        "distro": name,
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    try:
        backend.create(name, root, base)
        backend.inject(name, artifact.read_bytes(), "/tmp/outpost.zip")
        code, output = backend.execute(name, guest_script(
            executable=guest_scripts.executable_from_record(build_record)
        ), timeout=timeout)
        parsed = _parse(output)
        verification = {
            "artifact_ok": parsed["artifact_ok"],
            "elf": parsed["elf"],
            "ldd_exit": parsed["ldd_exit"],
            "ldd_ok": parsed["ldd_exit"] == 0,
            "run_exit": parsed["run_exit"],
            "initialized": parsed["initialized"],
            "layout": parsed["layout"],
            "animator": parsed["animator"],
            "automount_disabled": parsed["guest"].get("automount") == "false",
            "log_tail": parsed["log"][-2500:],
            "ldd_tail": parsed["ldd"][-1500:],
            "output_tail": output[-2500:] if not parsed["log"] else "",
        }
        record["guest"] = {
            "hostname": parsed["guest"].get("host"),
            "kernel": parsed["guest"].get("kernel"),
            "os": parsed["guest"].get("os"),
            "packages": parsed["guest"].get("packages"),
            "root_free_kb": parsed["guest"].get("root_free_kb"),
            "wsl_conf": parsed["guest"].get("wsl_conf"),
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
            and verification["automount_disabled"]
        )
        if not record["ok"]:
            record["error"] = "guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "wsl-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "wsl-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        if not keep:
            try:
                backend.destroy(name, root)
            except Exception:  # noqa: BLE001
                pass
    return record


def godot_guest_script(timeout: int = 60, executable: str | None = None) -> str:
    return guest_scripts.build("godot", mode="wsl", timeout=timeout,
                               executable=executable)


def _parse_godot(output: str) -> dict:
    return wsl_guest.parse_guest(output, "godot")
def run_godot(project_dir: str | Path, *, artifact_path=None,
              base_image: str | Path = DEFAULT_BASE,
              backend: WslBackend | None = None, keep: bool = False,
              timeout: int = 180) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        import godot_clean
        build_record = godot_clean.latest_record(project_dir, TARGET)
        if build_record is None:
            raise WslCleanError("no Godot Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise WslCleanError(f"artifact not found: {artifact}")
    base = Path(base_image)
    if not base.exists():
        raise WslCleanError(
            f"clean WSL base image not found: {base}; run wsl_clean.py --prepare-base"
        )
    backend = backend or WslBackend()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    name = "dexclean-" + uuid.uuid4().hex[:10]
    root = Path(os.environ.get("DEX_WSL_INSTANCE_ROOT", tempfile.gettempdir())) / name
    started = time.time()
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "engine": "godot",
        "backend": "wsl2-fresh-rootfs",
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "base_image": str(base),
        "base_image_sha256": _sha256(base),
        "distro": name,
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    try:
        backend.create(name, root, base)
        backend.inject(name, artifact.read_bytes(), "/tmp/outpost.zip")
        code, output = backend.execute(name, godot_guest_script(
            executable=guest_scripts.executable_from_record(build_record)
        ), timeout=timeout)
        parsed = _parse_godot(output)
        smoke = parsed.get("smoke") or {}
        verification = {
            "artifact_ok": parsed["artifact_ok"],
            "elf": parsed["elf"],
            "ldd_exit": parsed["ldd_exit"],
            "ldd_ok": parsed["ldd_exit"] == 0,
            "run_exit": parsed["run_exit"],
            "initialized": parsed["initialized"],
            "layout": parsed["layout"],
            "smoke_engine": smoke.get("engine"),
            "textured_surfaces": smoke.get("textured_surfaces"),
            "missing_texture_surfaces": smoke.get("missing_texture_surfaces"),
            "animation_clips": smoke.get("animation_clips"),
            "automount_disabled": parsed["automount"] == "false",
            "log_tail": parsed["log"][-2500:],
            "ldd_tail": parsed["ldd"][-1500:],
            "output_tail": output[-2500:] if not parsed["log"] else "",
        }
        record["guest"] = {
            "hostname": parsed["guest"].get("host"),
            "kernel": parsed["guest"].get("kernel"),
            "os": parsed["guest"].get("os"),
            "packages": parsed["guest"].get("packages"),
            "root_free_kb": parsed["guest"].get("root_free_kb"),
            "wsl_conf": parsed["guest"].get("wsl_conf"),
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
            and verification["automount_disabled"]
            and smoke.get("engine") == "godot"
            and smoke_contract.core_ok(smoke)
        )
        if not record["ok"]:
            record["error"] = "Godot guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "wsl-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "wsl-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        if not keep:
            try:
                backend.destroy(name, root)
            except Exception:  # noqa: BLE001
                pass
    return record


def bevy_guest_script(timeout: int = 60, executable: str | None = None) -> str:
    return guest_scripts.build("bevy", mode="wsl", timeout=timeout,
                               executable=executable)


def run_bevy(project_dir: str | Path, *, artifact_path=None,
             base_image: str | Path = DEFAULT_BASE,
             backend: WslBackend | None = None, keep: bool = False,
             timeout: int = 180) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        import bevy_clean
        build_record = bevy_clean.latest_record(project_dir, TARGET)
        if build_record is None:
            raise WslCleanError("no Bevy Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise WslCleanError(f"artifact not found: {artifact}")
    base = Path(base_image)
    if not base.exists():
        raise WslCleanError(
            f"clean WSL base image not found: {base}; run wsl_clean.py --prepare-base"
        )
    backend = backend or WslBackend()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    name = "dexclean-" + uuid.uuid4().hex[:10]
    root = Path(os.environ.get("DEX_WSL_INSTANCE_ROOT", tempfile.gettempdir())) / name
    started = time.time()
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "engine": "bevy",
        "backend": "wsl2-fresh-rootfs",
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "base_image": str(base),
        "base_image_sha256": _sha256(base),
        "distro": name,
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    try:
        backend.create(name, root, base)
        backend.inject(name, artifact.read_bytes(), "/tmp/outpost.zip")
        code, output = backend.execute(name, bevy_guest_script(
            executable=guest_scripts.executable_from_record(build_record)
        ), timeout=timeout)
        parsed = wsl_guest.parse_guest(output, "bevy")
        smoke = parsed.get("smoke") or {}
        verification = {
            "artifact_ok": parsed["artifact_ok"],
            "elf": parsed["elf"],
            "ldd_exit": parsed["ldd_exit"],
            "ldd_ok": parsed["ldd_exit"] == 0,
            "run_exit": parsed["run_exit"],
            "initialized": bool(smoke),
            "smoke_engine": smoke.get("engine"),
            "textured_surfaces": smoke.get("textured_surfaces"),
            "missing_texture_surfaces": smoke.get("missing_texture_surfaces"),
            "animation_clips": smoke.get("animation_clips"),
            "animated_rigs": smoke.get("animated_rigs"),
            "automount_disabled": parsed["automount"] == "false",
            "log_tail": parsed["log"][-2500:],
            "ldd_tail": parsed["ldd"][-1500:],
            "output_tail": output[-2500:] if not parsed["log"] else "",
        }
        record["guest"] = {
            "hostname": parsed["guest"].get("host"),
            "kernel": parsed["guest"].get("kernel"),
            "os": parsed["guest"].get("os"),
            "packages": parsed["guest"].get("packages"),
            "root_free_kb": parsed["guest"].get("root_free_kb"),
            "wsl_conf": parsed["guest"].get("wsl_conf"),
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
            and verification["automount_disabled"]
            and smoke.get("engine") == "bevy"
            and smoke_contract.core_ok(smoke)
            and int(smoke.get("animation_clips") or 0) > 0
            and int(smoke.get("animated_rigs") or 0) > 0
        )
        if not record["ok"]:
            record["error"] = "Bevy guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "wsl-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "wsl-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        if not keep:
            try:
                backend.destroy(name, root)
            except Exception:  # noqa: BLE001
                pass
    return record


def latest_record(project_dir: str | Path, target: str = TARGET) -> dict | None:
    path = Path(project_dir) / "wsl-clean" / f"latest-{target}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="WSL clean-machine verifier")
    parser.add_argument("--prepare-base", action="store_true")
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--tarball", default=DEFAULT_BASE_TARBALL)
    parser.add_argument("--project", default=None)
    parser.add_argument("--artifact", default=None)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args(argv)
    if args.prepare_base:
        print(json.dumps(prepare_base(args.base, args.tarball), indent=2))
        return 0
    if not args.project:
        parser.error("--project is required unless --prepare-base")
    record = run(args.project, artifact_path=args.artifact,
                 base_image=args.base, keep=args.keep)
    print(json.dumps(record, indent=2))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
