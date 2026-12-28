"""Verify a published release artifact by executing its packaged smoke test.

This complements the build-directory smoke used by RG-016: the ZIP stored in the
release directory is unpacked and the packaged executable is run directly.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
import smoke_contract
import wsl_util

SCHEMA = "cinti-dex.release-verify/1"
PLATFORMS = {"windows", "linux"}
ENGINES = {"bevy", "godot", "unreal"}


class ReleaseVerifyError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _sha256(path: Path) -> str:
    return dex_util.hash_file(path)


def engine_of(project: dict) -> str:
    return str(((project.get("blueprint") or {}).get("engine") or {})
               .get("name") or "").lower()


def _find(payload: Path, patterns: list[str]) -> Path | None:
    for pattern in patterns:
        matches = [path for path in payload.rglob(pattern) if path.is_file()]
        if matches:
            return sorted(matches, key=lambda path: len(path.parts))[0]
    return None


def _run(command: list[str], cwd: Path, env: dict,
         timeout: int) -> tuple[int, str]:
    try:
        result = subprocess.run(command, cwd=str(cwd), capture_output=True,
                                text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def _wsl_path(path: Path | str) -> str:
    return wsl_util.wsl_path(path)


def _run_wsl(script: str, cwd: Path, timeout: int) -> tuple[int, str]:
    distro = os.environ.get("DEX_WSL_DISTRO", "dexlinux")
    command = [
        "wsl.exe", "-d", distro, "--", "bash", "-lc",
        "export HOME=/root; export PATH=/usr/local/sbin:/usr/local/bin:"
        "/usr/sbin:/usr/bin:/sbin:/bin; " + script,
    ]
    try:
        result = subprocess.run(command, cwd=str(cwd), capture_output=True,
                                text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def verify(project: dict, release: dict, platform: str = "windows", *,
           runner=None, wsl_runner=None, timeout: int = 300,
           keep: bool = False) -> dict:
    engine = engine_of(project)
    if engine not in ENGINES:
        raise ReleaseVerifyError(f"unsupported release engine: {engine or 'unknown'}")
    platform = (platform or "windows").lower()
    if platform not in PLATFORMS:
        raise ReleaseVerifyError(
            f"shipped verification currently supports: {', '.join(sorted(PLATFORMS))}")
    artifact = next((item for item in (release.get("artifacts") or [])
                     if item.get("platform") == platform), None)
    if not artifact:
        raise ReleaseVerifyError(
            f"release has no {platform} artifact")
    path = Path(artifact.get("path") or "")
    if not path.exists():
        raise ReleaseVerifyError(f"release artifact not found: {path}")
    digest = _sha256(path)
    if artifact.get("sha256") and digest != artifact["sha256"]:
        raise ReleaseVerifyError(
            "release artifact SHA-256 does not match the release record")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    workspace = Path(tempfile.mkdtemp(prefix="dex-release-verify-"))
    payload = workspace / "payload"
    payload.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": SCHEMA,
        "run_id": stamp,
        "project_id": project.get("id"),
        "version": release.get("version"),
        "platform": platform,
        "engine": engine,
        "artifact": {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": digest,
        },
        "sha256_match": True,
        "executable": None,
        "exit_code": None,
        "report": None,
        "ok": False,
        "error": "",
        "duration_seconds": None,
        "started_at": _utcnow(),
        "finished_at": None,
    }
    started = time.time()
    try:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(payload)
        report_path = workspace / f"{engine}-smoke.json"
        if platform == "windows":
            if engine == "bevy":
                executable = _find(payload, ["*.exe"])
                if not executable:
                    raise ReleaseVerifyError("packaged Bevy executable not found")
                env = os.environ.copy()
                command = [str(executable), "--smoke-out", str(report_path)]
            elif engine == "godot":
                executable = _find(payload, ["*.exe"])
                if not executable:
                    raise ReleaseVerifyError("packaged Godot executable not found")
                env = os.environ.copy()
                env["DEX_SMOKE_OUT"] = str(report_path)
                command = [str(executable), "--headless", "--quit"]
            else:
                executable = _find(payload, ["*Shipping.exe", "*.exe"])
                if not executable:
                    raise ReleaseVerifyError("packaged Unreal executable not found")
                env = os.environ.copy()
                command = [
                    str(executable), "-unattended", "-nullrhi", "-nosound", "-log",
                    f"-abslog={workspace / 'unreal-smoke-ue.log'}",
                    f"-DexSmokeOut={report_path}", "-DexExitAfter=1",
                ]
            code, output = (runner or _run)(command, executable.parent, env, timeout)
        else:
            if engine == "unreal":
                raise ReleaseVerifyError(
                    "Unreal Linux packaging is not available")
            if engine == "bevy":
                executable = _find(payload, ["outpost_*"])
            else:
                executable = _find(payload, ["*.x86_64"])
            if not executable:
                raise ReleaseVerifyError(
                    f"packaged {engine} Linux executable not found")
            script = (
                f"cd {shlex.quote(_wsl_path(payload))} && "
                f"chmod +x {shlex.quote(executable.name)} && "
            )
            if engine == "bevy":
                script += (
                    f"./{shlex.quote(executable.name)} --smoke-out "
                    f"{shlex.quote(_wsl_path(report_path))}"
                )
            else:
                script += (
                    f"DEX_SMOKE_OUT={shlex.quote(_wsl_path(report_path))} "
                    f"./{shlex.quote(executable.name)} --headless --quit"
                )
            code, output = (wsl_runner or _run_wsl)(
                script, Path(project["directory"]), timeout)
        report = None
        if report_path.exists():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                report = None
        ok = bool(
            code == 0
            and report
            and report.get("engine") == engine
            and smoke_contract.core_ok(report)
        )
        if engine == "bevy":
            ok = ok and bool(
                int(report.get("animation_clips") or 0) > 0
                and int(report.get("animated_rigs") or 0) > 0)
        elif engine == "unreal":
            skeletal = int(report.get("skeletal_mesh_components") or 0)
            if skeletal:
                ok = ok and bool(
                    int(report.get("animated_rigs") or 0) >= skeletal
                    and int(report.get("retargeted_animations") or 0) > 0)
        record.update({
            "executable": str(executable.relative_to(payload)),
            "exit_code": code,
            "report": report,
            "ok": ok,
            "output_tail": (output or "")[-2000:],
        })
        if not ok:
            record["error"] = "packaged smoke did not pass"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        out_dir = (Path(project["directory"]) / "releases"
                   / str(release.get("version")) / "verification")
        out_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(record, indent=2) + "\n"
        (out_dir / f"{platform}.json").write_text(text, encoding="utf-8")
        (out_dir / f"latest-{platform}.json").write_text(text, encoding="utf-8")
        if not keep:
            shutil.rmtree(workspace, ignore_errors=True)
    if not record["ok"]:
        raise ReleaseVerifyError(record.get("error") or "packaged smoke failed")
    return record


PROBE = r"""import json
import time
import urllib.request

BASE = "http://127.0.0.1:__PORT__"
OUT = "__OUT__"


def get_state():
    try:
        return json.load(urllib.request.urlopen(BASE + "/state", timeout=3))
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def act(action):
    try:
        request = urllib.request.Request(
            BASE + "/act",
            data=json.dumps({"action": action}).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        return json.load(urllib.request.urlopen(request, timeout=3))
    except Exception:  # noqa: BLE001
        return {"ok": False}


for _ in range(120):
    state = get_state()
    if isinstance(state.get("distance_to_objective"), (int, float)):
        break
    time.sleep(1)

started = time.monotonic()
actions = []
final = None
while time.monotonic() - started < 45:
    state = get_state()
    if "error" in state:
        time.sleep(0.5)
        continue
    final = state
    player = state.get("player") if isinstance(state.get("player"), dict) else {}
    enemy = state.get("enemy") if isinstance(state.get("enemy"), dict) else {}
    quest = int(state.get("quest") or 0)
    objective = state.get("distance_to_objective")
    if player.get("dead"):
        choice = "restart"
    elif state.get("rts_selection_available") and not state.get("rts_selected"):
        choice = "select"
    elif quest == 0:
        choice = "approach" if not isinstance(objective, (int, float)) or objective > 2.0 else "interact"
    elif quest == 1:
        choice = "approach" if not isinstance(objective, (int, float)) or objective > 3.2 else "interact"
    elif enemy.get("visible", True) and not enemy.get("dead"):
        distance = state.get("distance_to_enemy")
        choice = "approach" if not isinstance(distance, (int, float)) or distance > 2.8 else "attack"
    else:
        choice = "wait"
    reply = act(choice)
    actions.append({"at": round(time.monotonic() - started, 2),
                    "choice": choice, "applied": reply.get("ok", False),
                    "quest": state.get("quest"),
                    "player_health": player.get("health"),
                    "enemy_health": enemy.get("health")})
    time.sleep(1)

with open(OUT, "w", encoding="utf-8") as handle:
    json.dump({"schema": "cinti-dex.linux-live-probe/1",
               "calls": len(actions), "actions": actions,
               "final": final}, handle, indent=2)
"""


def verify_play(project: dict, release: dict, platform: str = "linux", *,
                wsl_runner=None, port: int | None = None,
                timeout: int = 240, keep: bool = False) -> dict:
    engine = engine_of(project)
    if engine not in {"bevy", "godot"}:
        raise ReleaseVerifyError(
            f"live play verification supports Bevy/Godot, not {engine or 'unknown'}")
    platform = (platform or "linux").lower()
    if platform != "linux":
        raise ReleaseVerifyError("live play verification currently requires linux")
    artifact = next((item for item in (release.get("artifacts") or [])
                     if item.get("platform") == platform), None)
    if not artifact:
        raise ReleaseVerifyError(f"release has no {platform} artifact")
    path = Path(artifact.get("path") or "")
    if not path.exists():
        raise ReleaseVerifyError(f"release artifact not found: {path}")
    digest = _sha256(path)
    if artifact.get("sha256") and digest != artifact["sha256"]:
        raise ReleaseVerifyError(
            "release artifact SHA-256 does not match the release record")
    port = port or random.randint(8850, 8950)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    workspace = Path(tempfile.mkdtemp(prefix="dex-release-live-"))
    payload = workspace / "payload"
    payload.mkdir(parents=True, exist_ok=True)
    live_path = workspace / "live.json"
    probe_path = workspace / "probe.py"
    transcript = (Path(project["directory"]) / "releases"
                  / str(release.get("version")) / "verification"
                  / "transcripts" / "linux-live.json")
    record = {
        "schema": "cinti-dex.release-live/1",
        "run_id": stamp,
        "project_id": project.get("id"),
        "version": release.get("version"),
        "platform": "linux-live",
        "mode": "live",
        "engine": engine,
        "artifact": {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": digest,
        },
        "port": port,
        "calls": 0,
        "final": None,
        "ok": False,
        "error": "",
        "duration_seconds": None,
        "started_at": _utcnow(),
        "finished_at": None,
        "transcript_path": None,
    }
    started = time.time()
    try:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(payload)
        executable = _find(payload, ["outpost_*"] if engine == "bevy" else ["*.x86_64"])
        if not executable:
            raise ReleaseVerifyError(
                f"packaged {engine} Linux executable not found")
        probe_path.write_text(
            PROBE.replace("__PORT__", str(port)).replace(
                "__OUT__", _wsl_path(live_path)),
            encoding="utf-8")
        script = (
            f"cd {shlex.quote(_wsl_path(payload))} && "
            f"chmod +x {shlex.quote(executable.name)} && "
            f"DEX_BRIDGE_PORT={port} ./{shlex.quote(executable.name)} "
            ">/tmp/dex-release-live.log 2>&1 & PID=$!; sleep 10; "
            f"python3 {shlex.quote(_wsl_path(probe_path))}; "
            "kill $PID 2>/dev/null || true; true"
        )
        code, output = (wsl_runner or _run_wsl)(
            script, Path(project["directory"]), timeout)
        probe = None
        if live_path.exists():
            try:
                probe = json.loads(live_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                probe = None
        final = (probe or {}).get("final") or {}
        enemy = final.get("enemy") if isinstance(final.get("enemy"), dict) else {}
        enemy_dead = bool(enemy.get("dead")) or int(enemy.get("health") or 0) == 0
        record.update({
            "calls": int((probe or {}).get("calls") or 0),
            "final": final or None,
            "exit_code": code,
            "ok": bool(probe
                       and int(final.get("quest") or 0) >= 2
                       and enemy_dead
                       and int((probe or {}).get("calls") or 0) > 0),
            "output_tail": (output or "")[-2000:],
        })
        if probe:
            transcript.parent.mkdir(parents=True, exist_ok=True)
            transcript.write_text(json.dumps(probe, indent=2) + "\n",
                                  encoding="utf-8")
            record["transcript_path"] = str(transcript)
        if not record["ok"]:
            record["error"] = "live playthrough did not complete"
    except Exception as exc:  # noqa: BLE001
        record["error"] = str(exc)
    finally:
        record["finished_at"] = _utcnow()
        record["duration_seconds"] = round(time.time() - started, 2)
        out_dir = (Path(project["directory"]) / "releases"
                   / str(release.get("version")) / "verification")
        out_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(record, indent=2) + "\n"
        (out_dir / "linux-live.json").write_text(text, encoding="utf-8")
        (out_dir / "latest-linux-live.json").write_text(text, encoding="utf-8")
        if not keep:
            shutil.rmtree(workspace, ignore_errors=True)
    if not record["ok"]:
        raise ReleaseVerifyError(record.get("error") or "live playthrough failed")
    return record


def latest_record(project_dir: str | Path, version: str,
                  platform: str = "windows") -> dict | None:
    path = (Path(project_dir) / "releases" / str(version) / "verification"
            / f"{platform}.json")
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None