"""Docker clean-machine runtime verification for Linux artifacts.

Each run starts a fresh container from a golden Ubuntu rootfs image, streams the
Linux clean-build artifact into the container over stdin, checks ELF/linkage,
and runs the player under xvfb. No host directories are bind-mounted and the
container has no network.

The golden image is imported from the WSL clean-machine rootfs so the Docker and
WSL backends share the same verified runtime dependencies. Compilation is still
host-side until a Docker image with a licensed Unity Linux editor is available.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import clean_build
import smoke_contract

SCHEMA = "cinti-dex.docker-clean/1"
TARGET = "linux"
DEFAULT_IMAGE = os.environ.get("DEX_DOCKER_CLEAN_IMAGE", "cinti-dex/linux-clean-runtime:24.04")
DEFAULT_ROOTFS = os.environ.get("DEX_DOCKER_CLEAN_ROOTFS", r"G:\WSL\dexclean-base.tar.gz")
WSL_DISTRO = os.environ.get("DEX_DOCKER_WSL_DISTRO", "dexlinux")


class DockerCleanError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util
import guest_scripts
import wsl_guest
import wsl_util

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def wsl_path(path: Path) -> str:
    return wsl_util.wsl_path(path)


class DockerBackend:
    def __init__(self, distro: str = WSL_DISTRO, timeout: int = 900):
        self.distro = distro
        self.timeout = timeout

    def ensure_daemon(self) -> None:
        for attempt in range(30):
            try:
                process = subprocess.run(
                    ["wsl.exe", "-d", self.distro, "-u", "root", "docker", "info"],
                    capture_output=True, timeout=60,
                )
            except subprocess.TimeoutExpired:
                process = None
            if process is not None and process.returncode == 0:
                return
            if attempt == 0:
                subprocess.run(
                    ["wsl.exe", "-d", self.distro, "-u", "root",
                     "/usr/local/bin/start-docker.sh"],
                    capture_output=True, timeout=60,
                )
            time.sleep(1)
        raise DockerCleanError("Docker daemon did not become ready")

    def _run(self, args: list[str], *, input_bytes: bytes | None = None,
             timeout: int | None = None) -> tuple[int, str]:
        command = ["wsl.exe", "-d", self.distro, "-u", "root", "docker", *args]
        try:
            process = subprocess.run(
                command, input=input_bytes, capture_output=True,
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            out = ""
            if exc.stdout:
                out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout
            return 124, out + "\nDOCKER_TIMEOUT"
        output = (process.stdout or b"").decode("utf-8", "replace")
        error = (process.stderr or b"").decode("utf-8", "replace")
        if error.strip():
            output += "\nSTDERR:\n" + error
        return process.returncode, output

    def image_info(self, image: str) -> dict | None:
        code, output = self._run(
            ["image", "inspect", "--format",
             "{{.Id}}|{{.Size}}|{{index .Config.Labels \"cinti-dex.rootfs-sha256\"}}", image],
            timeout=120,
        )
        if code != 0:
            return None
        parts = output.strip().split("|")
        return {"id": parts[0], "bytes": int(parts[1]) if len(parts) > 1 else 0,
                "rootfs_sha256": parts[2] if len(parts) > 2 else ""}

    def ensure_image(self, image: str, rootfs: Path) -> dict:
        existing = self.image_info(image)
        if existing:
            return existing
        if not rootfs.exists():
            raise DockerCleanError(f"golden rootfs not found: {rootfs}")
        code, output = self._run(
            ["import", "--change",
             f"LABEL cinti-dex.rootfs-sha256={_sha256(rootfs)}", wsl_path(rootfs), image],
            timeout=900,
        )
        if code != 0:
            raise DockerCleanError(f"docker import failed: {output[-3000:]}")
        info = self.image_info(image)
        if info is None:
            raise DockerCleanError("docker image not inspectable after import")
        return info

    def run_container(self, image: str, tar_bytes: bytes, script: str,
                      timeout: int = 180) -> tuple[int, str]:
        args = [
            "run", "--rm", "-i",
            "--network", "none",
            "--memory", "4g",
            "--cpus", "4",
            "--tmpfs", "/tmp:rw,exec,size=1g",
            "--tmpfs", "/root:rw,exec,size=256m",
            image, "/bin/bash", "-lc",
            "rm -rf /tmp/dexbundle; mkdir -p /tmp/dexbundle; "
            "tar -xzf - -C /tmp/dexbundle; bash /tmp/dexbundle/verify.sh",
        ]
        return self._run(args, input_bytes=tar_bytes, timeout=timeout)


def guest_script(timeout: int = 60, executable: str | None = None) -> str:
    return guest_scripts.build("unity", mode="docker", timeout=timeout,
                               executable=executable)

def _parse(output: str) -> dict:
    return wsl_guest.parse_guest(output, "unity")
def _artifact_tar(artifact: Path, script: str,
                   arcname: str = "outpost-7-linux.zip") -> bytes:
    import io
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        archive.add(artifact, arcname=arcname)
        data = script.encode("utf-8")
        info = tarfile.TarInfo("verify.sh")
        info.size = len(data)
        info.mode = 0o755
        archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def run(project_dir: str | Path, *, artifact_path=None,
        image: str = DEFAULT_IMAGE, rootfs: str | Path = DEFAULT_ROOTFS,
        backend: DockerBackend | None = None, keep: bool = False,
        timeout: int = 60) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        build_record = clean_build.latest_record(project_dir, TARGET)
        if build_record is None:
            raise DockerCleanError("no Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise DockerCleanError(f"artifact not found: {artifact}")
    backend = backend or DockerBackend()
    getattr(backend, "ensure_daemon", lambda: None)()
    info = backend.ensure_image(image, Path(rootfs))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "backend": "docker-clean-runtime",
        "image": image,
        "image_id": info.get("id"),
        "image_bytes": info.get("bytes"),
        "rootfs_sha256": info.get("rootfs_sha256"),
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    started = time.time()
    try:
        script = guest_script(
            timeout, executable=guest_scripts.executable_from_record(build_record)
        )
        code, output = backend.run_container(
            image, _artifact_tar(artifact, script), script,
            timeout=timeout + 120,
        )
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
            "no_host_mount": parsed["guest"].get("automount") == "false",
            "network_interfaces": parsed["guest"].get("network"),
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
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["no_host_mount"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
        )
        if not record["ok"]:
            record["error"] = "Docker guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "docker-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "docker-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
    return record


def godot_guest_script(timeout: int = 90, executable: str | None = None) -> str:
    return guest_scripts.build("godot", mode="docker", timeout=timeout,
                               executable=executable)

def _parse_godot(output: str) -> dict:
    return wsl_guest.parse_guest(output, "godot")
def run_godot(project_dir: str | Path, *, artifact_path=None,
              image: str = DEFAULT_IMAGE, rootfs: str | Path = DEFAULT_ROOTFS,
              backend: DockerBackend | None = None,
              timeout: int = 90) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        import godot_clean
        build_record = godot_clean.latest_record(project_dir, TARGET)
        if build_record is None:
            raise DockerCleanError("no Godot Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise DockerCleanError(f"artifact not found: {artifact}")
    backend = backend or DockerBackend()
    getattr(backend, "ensure_daemon", lambda: None)()
    info = backend.ensure_image(image, Path(rootfs))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "engine": "godot",
        "backend": "docker-clean-runtime",
        "image": image,
        "image_id": info.get("id"),
        "image_bytes": info.get("bytes"),
        "rootfs_sha256": info.get("rootfs_sha256"),
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    started = time.time()
    try:
        script = godot_guest_script(
            timeout, executable=guest_scripts.executable_from_record(build_record)
        )
        code, output = backend.run_container(
            image, _artifact_tar(artifact, script, arcname=artifact.name),
            script, timeout=timeout + 120,
        )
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
            "no_host_mount": parsed["guest"].get("automount") == "false",
            "network_interfaces": parsed["guest"].get("network"),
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
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["no_host_mount"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
            and smoke.get("engine") == "godot"
            and smoke_contract.core_ok(smoke)
        )
        if not record["ok"]:
            record["error"] = "Godot Docker guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "docker-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "docker-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
    return record


def bevy_guest_script(timeout: int = 90, executable: str | None = None) -> str:
    return guest_scripts.build("bevy", mode="docker", timeout=timeout,
                               executable=executable)

def run_bevy(project_dir: str | Path, *, artifact_path=None,
             image: str = DEFAULT_IMAGE, rootfs: str | Path = DEFAULT_ROOTFS,
             backend: DockerBackend | None = None,
             timeout: int = 90) -> dict:
    project_dir = Path(project_dir)
    artifact = Path(artifact_path) if artifact_path else None
    build_record = None
    if artifact is None:
        import bevy_clean
        build_record = bevy_clean.latest_record(project_dir, TARGET)
        if build_record is None:
            raise DockerCleanError("no Bevy Linux clean-build record")
        artifact = Path((build_record.get("artifact") or {}).get("path") or "")
    if not artifact.exists():
        raise DockerCleanError(f"artifact not found: {artifact}")
    backend = backend or DockerBackend()
    getattr(backend, "ensure_daemon", lambda: None)()
    info = backend.ensure_image(image, Path(rootfs))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": TARGET,
        "engine": "bevy",
        "backend": "docker-clean-runtime",
        "image": image,
        "image_id": info.get("id"),
        "image_bytes": info.get("bytes"),
        "rootfs_sha256": info.get("rootfs_sha256"),
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "ok": False,
        "error": "",
        "guest": {},
        "verification": {},
    }
    started = time.time()
    try:
        script = bevy_guest_script(
            timeout, executable=guest_scripts.executable_from_record(build_record)
        )
        code, output = backend.run_container(
            image, _artifact_tar(artifact, script, arcname=artifact.name),
            script, timeout=timeout + 120,
        )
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
            "no_host_mount": parsed["guest"].get("automount") == "false",
            "network_interfaces": parsed["guest"].get("network"),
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
        }
        record["verification"] = verification
        record["ok"] = bool(
            code == 0
            and verification["artifact_ok"]
            and verification["elf"]
            and verification["ldd_ok"]
            and verification["no_host_mount"]
            and verification["run_exit"] in (0, 124, 137)
            and verification["initialized"]
            and smoke.get("engine") == "bevy"
            and smoke_contract.core_ok(smoke)
            and int(smoke.get("animation_clips") or 0) > 0
            and int(smoke.get("animated_rigs") or 0) > 0
        )
        if not record["ok"]:
            record["error"] = "Bevy Docker guest verification did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        evidence = project_dir / "docker-clean" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        (project_dir / "docker-clean" / "latest-linux.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
    return record


def latest_record(project_dir: str | Path, target: str = TARGET) -> dict | None:
    path = Path(project_dir) / "docker-clean" / f"latest-{target}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Docker clean-machine verifier")
    parser.add_argument("--project", required=True)
    parser.add_argument("--artifact", default=None)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--rootfs", default=DEFAULT_ROOTFS)
    args = parser.parse_args(argv)
    record = run(args.project, artifact_path=args.artifact, image=args.image,
                 rootfs=args.rootfs)
    print(json.dumps(record, indent=2))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
