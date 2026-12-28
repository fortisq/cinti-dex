"""Release artifact executable smoke verification.

Extracts a clean-build artifact, validates its executable format, and runs it:
- Windows: native PE player
- Linux: PE-independent ELF player inside WSL (xvfb + nographics)
- macOS: Mach-O/Info.plist/signature inspection; runtime remains blocked
  without macOS hardware and Apple signing credentials.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import clean_build

SCHEMA = "cinti-dex.artifact-smoke/1"
PLATFORMS = {"windows", "linux", "macos", "webgl"}
WSL_DISTRO = os.environ.get("DEX_WSL_DISTRO", "dexlinux")


class ArtifactSmokeError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util
import wsl_util

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def _magic(path: Path) -> str:
    with path.open("rb") as fh:
        return fh.read(8).hex()


def _extract(artifact: Path, workspace: Path) -> Path:
    target = workspace / "payload"
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(artifact) as archive:
        archive.extractall(target)
    return target


def _find_windows_exe(payload: Path) -> Path | None:
    candidates = [
        path for path in payload.glob("*.exe")
        if path.name.lower() != "unitycrashhandler64.exe"
    ]
    return candidates[0] if candidates else None


def _find_linux_binary(payload: Path) -> Path | None:
    skip_suffixes = {".so", ".data", ".js", ".wasm", ".json", ".txt", ".log"}
    candidates = []
    for path in payload.iterdir():
        if not path.is_file():
            continue
        name = path.name.lower()
        if path.suffix.lower() in skip_suffixes:
            continue
        if name.startswith("lib") or ".so." in name or name.endswith(".so"):
            continue
        if name.startswith("unitycrashhandler"):
            continue
        try:
            header = path.read_bytes()[:20]
        except OSError:
            continue
        if not header.startswith(b"\x7fELF") or len(header) < 18:
            continue
        # 2 = ET_EXEC; Unity's player entrypoint is a real executable,
        # while bundled shared libraries are ET_DYN.
        executable_type = int.from_bytes(header[16:18], "little") == 2
        candidates.append((0 if executable_type else 1, path.name, path))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][2]


def _find_macos_app(payload: Path) -> Path | None:
    apps = list(payload.glob("*.app"))
    return apps[0] if apps else None


def _macho_signature(binary: Path) -> dict:
    data = binary.read_bytes()
    result = {"signed": False, "load_commands": 0, "code_signature": False}
    if len(data) < 32:
        return result

    def thin_at(offset: int) -> dict | None:
        if offset + 28 > len(data):
            return None
        # Mach-O files are stored little-endian on modern macOS; accept both
        # byte orders so synthetic and big-endian fixtures also work.
        for order in ("little", "big"):
            magic = int.from_bytes(data[offset:offset + 4], order)
            if magic in (0xFEEDFACE, 0xFEEDFACF):
                return {"offset": offset, "order": order, "magic": magic}
        return None

    first = thin_at(0)
    if first is None:
        # Universal/fat header: magic + count, then fat_arch entries.
        big_magic = int.from_bytes(data[:4], "big")
        little_magic = int.from_bytes(data[:4], "little")
        if big_magic == 0xCAFEBABE:
            order = "big"
        elif little_magic == 0xCAFEBABE:
            order = "little"
        else:
            return result
        if len(data) < 8:
            return result
        count = int.from_bytes(data[4:8], order)
        if count == 0 or len(data) < 8 + 20:
            return result
        # fat_arch: cputype, cpusubtype, offset, size, align.
        slice_offset = int.from_bytes(data[8 + 8:8 + 12], order)
        first = thin_at(slice_offset)
        if first is None:
            return result

    offset = first["offset"]
    order = first["order"]
    is64 = first["magic"] == 0xFEEDFACF
    ncmds = int.from_bytes(data[offset + 16:offset + 20], order)
    cursor = offset + (32 if is64 else 28)
    for _ in range(min(ncmds, 4096)):
        if cursor + 8 > len(data):
            break
        cmd = int.from_bytes(data[cursor:cursor + 4], order)
        size = int.from_bytes(data[cursor + 4:cursor + 8], order)
        result["load_commands"] += 1
        if cmd == 0x1D:  # LC_CODE_SIGNATURE
            result["code_signature"] = True
            result["signed"] = True
        if size <= 0:
            break
        cursor += size
    return result


def _run_windows(exe: Path, payload: Path, timeout: int) -> dict:
    log = payload / "smoke-player.log"
    command = [str(exe), "-batchmode", "-nographics", "-quit", "-logFile", str(log)]
    started = time.time()
    try:
        process = subprocess.run(command, cwd=str(payload), capture_output=True,
                                 text=True, timeout=timeout)
        code, output = process.returncode, (process.stdout or "") + (process.stderr or "")
    except subprocess.TimeoutExpired as exc:
        code = 124
        output = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + "\nTIMEOUT"
    log_text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else output
    initialized = "Initialize engine version" in log_text or "GfxDevice" in log_text
    return {
        "execution": "runtime",
        "command": " ".join(command),
        "exit_code": code,
        "duration_seconds": round(time.time() - started, 2),
        "initialized": initialized,
        "log_tail": log_text[-1500:],
    }


def _wsl_path(path: Path) -> str:
    return wsl_util.wsl_path(path)


def _run_linux(exe: Path, payload: Path, timeout: int) -> dict:
    mounted = _wsl_path(payload)
    player = "./" + exe.name
    script = (
        "set -e; rm -rf /tmp/dex-smoke; mkdir -p /tmp/dex-smoke; "
        f"cp -r {shlex.quote(mounted + '/.')} /tmp/dex-smoke/; cd /tmp/dex-smoke; "
        f"chmod +x {shlex.quote(player)}; "
        f"set +e; timeout -k 5 {int(timeout)} xvfb-run -a {shlex.quote(player)} "
        "-batchmode -nographics "
        "-quit -logFile /tmp/dex-smoke/player.log; "
        "echo EXIT:$?; echo LOG_START; cat /tmp/dex-smoke/player.log 2>/dev/null; echo LOG_END"
    )
    command = ["wsl.exe", "-d", WSL_DISTRO, "-u", "root", "-e", "bash", "-lc", script]
    started = time.time()
    try:
        process = subprocess.run(command, capture_output=True, text=True, timeout=timeout + 120)
        output = (process.stdout or "") + (process.stderr or "")
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + "\nTIMEOUT"
        try:
            tail = subprocess.run(
                ["wsl.exe", "-d", WSL_DISTRO, "-u", "root", "-e", "bash", "-lc",
                 "cat /tmp/dex-smoke/player.log 2>/dev/null"],
                capture_output=True, text=True, timeout=30,
            )
            output += "\nLOG_START\n" + (tail.stdout or "") + "\nLOG_END"
        except (OSError, subprocess.SubprocessError):
            pass
    log_text = output
    if "LOG_START" in output and "LOG_END" in output:
        log_text = output.split("LOG_START", 1)[1].split("LOG_END", 1)[0]
    exit_code = None
    for line in output.splitlines():
        if line.startswith("EXIT:"):
            try:
                exit_code = int(line.split(":", 1)[1])
            except ValueError:
                pass
    initialized = "Initialize engine version" in log_text or "GfxDevice" in log_text
    return {
        "execution": "runtime",
        "wsl_distro": WSL_DISTRO,
        "command": " ".join(command),
        "exit_code": exit_code,
        "duration_seconds": round(time.time() - started, 2),
        "initialized": initialized,
        "log_tail": log_text[-2000:],
    }


def _macos_static(app: Path) -> dict:
    macos_dir = app / "Contents" / "MacOS"
    binaries = [path for path in macos_dir.glob("*") if path.is_file()] if macos_dir.exists() else []
    binary = binaries[0] if binaries else None
    info = app / "Contents" / "Info.plist"
    signature = _macho_signature(binary) if binary else {"signed": False, "code_signature": False,
                                                         "load_commands": 0}
    magic = _magic(binary) if binary else ""
    return {
        "execution": "blocked",
        "reason": "macOS execution and signing/notarization require macOS hardware and Apple credentials",
        "app_bundle": str(app),
        "binary": str(binary) if binary else "",
        "binary_magic": magic,
        "info_plist": info.exists(),
        "signature": signature,
    }


def run(project_dir: str | Path, platform: str, *, artifact_path=None,
        runner=None, timeout: int = 90, keep: bool = False) -> dict:
    platform = (platform or "").lower()
    if platform not in PLATFORMS:
        raise ArtifactSmokeError(f"unsupported platform: {platform}")
    project_dir = Path(project_dir)
    if artifact_path is None:
        record = clean_build.latest_record(project_dir, platform)
        if not record:
            raise ArtifactSmokeError(f"no clean-build record for {platform}")
        artifact_path = (record.get("artifact") or {}).get("path")
    artifact = Path(artifact_path or "")
    if not artifact.exists():
        raise ArtifactSmokeError(f"artifact not found: {artifact}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    root = Path(os.environ.get("DEX_SMOKE_ROOT") or tempfile.gettempdir()) / f"dex-smoke-{stamp}"
    root.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "platform": platform,
        "artifact": str(artifact),
        "artifact_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256(artifact),
        "started_at": _utcnow(),
        "finished_at": None,
        "duration_seconds": None,
        "workspace": str(root),
        "workspace_kept": keep,
        "ok": False,
        "error": "",
    }
    try:
        payload = _extract(artifact, root)
        result = {}
        if platform == "windows":
            exe = _find_windows_exe(payload)
            if not exe:
                raise ArtifactSmokeError("Windows artifact has no player exe")
            if not exe.read_bytes().startswith(b"MZ"):
                raise ArtifactSmokeError("Windows exe is not a PE executable")
            result = _run_windows(exe, payload, timeout) if runner is None else runner(exe, payload, timeout)
            result["binary"] = str(exe)
            result["magic"] = _magic(exe)
            result["ok"] = bool(result.get("initialized")) and result.get("exit_code") in (0, 124)
        elif platform == "linux":
            exe = _find_linux_binary(payload)
            if not exe:
                raise ArtifactSmokeError("Linux artifact has no player binary")
            if not exe.read_bytes().startswith(b"\x7fELF"):
                raise ArtifactSmokeError("Linux player is not an ELF executable")
            os.chmod(exe, 0o755)
            result = _run_linux(exe, payload, timeout) if runner is None else runner(exe, payload, timeout)
            result["binary"] = str(exe)
            result["magic"] = _magic(exe)
            result["ok"] = bool(result.get("initialized")) and result.get("exit_code") in (0, 124, 137)
        elif platform == "macos":
            app = _find_macos_app(payload)
            if not app:
                raise ArtifactSmokeError("macOS artifact has no .app bundle")
            result = _macos_static(app)
            result["ok"] = False
        else:
            index = payload / "index.html"
            wasm = [path for path in payload.rglob("*.wasm")]
            result = {
                "execution": "static",
                "index": index.exists(),
                "wasm": len(wasm),
                "ok": index.exists() and bool(wasm),
            }
        record.update({"result": result, "ok": bool(result.get("ok"))})
        if not record["ok"]:
            record["error"] = result.get("reason") or "artifact smoke did not pass"
    except Exception as exc:  # noqa: BLE001
        record["ok"] = False
        record["error"] = str(exc)
        record["result"] = {"execution": "failed"}
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(
            (datetime.fromisoformat(record["finished_at"].replace("Z", "+00:00"))
             - datetime.fromisoformat(record["started_at"].replace("Z", "+00:00"))).total_seconds(), 2
        )
        evidence = project_dir / "artifact-smoke" / stamp
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / f"{platform}-smoke.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        latest = project_dir / "artifact-smoke" / f"latest-{platform}.json"
        latest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if not keep:
            shutil.rmtree(root, ignore_errors=True)
    return record


def latest_record(project_dir: str | Path, platform: str) -> dict | None:
    path = Path(project_dir) / "artifact-smoke" / f"latest-{platform}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None