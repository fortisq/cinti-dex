"""OBS Studio control for DEX live playtests.

Creates an additive ``DexLive`` OBS profile + scene collection (game capture of
the running game window), starts OBS with ``--startrecording``, stops it cleanly,
and inspects the recorded MP4 (duration and track types) as evidence.
"""

from __future__ import annotations

import configparser
import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import live_windows

DEFAULT_OBS = Path(r"C:/Program Files/obs-studio/bin/64bit/obs64.exe")
PROFILE = "DexLive"
COLLECTION = "DexLive"
SCENE = "Game"
SOURCE = "DEX Game Capture"
COLLECTION_VERSION = 553648128
VIDEO_SUFFIXES = {".mp4", ".mkv", ".mov", ".flv", ".ts", ".m4v"}
OBS_MAIN_MARKERS = ("OBS ",)
OBS_CONFIRM_TITLE = "Active Outputs"


class ObsError(RuntimeError):
    pass


def obs_root() -> Path:
    override = os.environ.get("DEX_OBS_CONFIG")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA", "")) / "obs-studio"


def find_obs() -> Path | None:
    for candidate in (
        Path(os.environ.get("DEX_OBS_PATH") or ""),
        DEFAULT_OBS,
        Path(r"C:/Program Files (x86)/obs-studio/bin/64bit/obs64.exe"),
    ):
        if candidate and candidate.is_file():
            return candidate
    return None


def obs_running() -> bool:
    try:
        output = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "obs64.exe" in (output.stdout or "").lower()


def _ini_escape(path: Path) -> str:
    return str(path).replace("\\", "\\\\")


def _write_user_ini(root: Path) -> None:
    """Ensure FirstRun=false without rewriting the rest of the user's user.ini."""
    path = root / "user.ini"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "[General]\n"
            "FirstRun=false\n"
            "\n"
            "[Basic]\n"
            f"Profile={PROFILE}\n"
            f"ProfileDir={PROFILE}\n"
            f"SceneCollection={COLLECTION}\n"
            f"SceneCollectionFile={COLLECTION}.json\n"
            "ConfigOnNewProfile=true\n",
            encoding="utf-8",
        )
        return
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    found = False
    section = None
    out = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
        if section == "General" and stripped.lower().startswith("firstrun="):
            out.append("FirstRun=false")
            found = True
        else:
            out.append(line)
    if not found:
        if "[General]" not in (line.strip() for line in out):
            out.insert(0, "[General]")
            out.insert(1, "FirstRun=false")
        else:
            index = next(i for i, line in enumerate(out) if line.strip() == "[General]")
            out.insert(index + 1, "FirstRun=false")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _write_profile(root: Path, output_dir: Path, size: tuple[int, int] = (1280, 720),
                   fps: int = 30) -> Path:
    profile_dir = root / "basic" / "profiles" / PROFILE
    profile_dir.mkdir(parents=True, exist_ok=True)
    width, height = size
    text = f"""[General]
Name={PROFILE}

[Output]
Mode=Simple

[SimpleOutput]
FilePath={_ini_escape(output_dir)}
RecFormat2=mp4
RecQuality=Stream
RecAudioEncoder=aac
RecTracks=1
UseAdvanced=false
VBitrate=6000
ABitrate=160
Preset=veryfast

[Video]
BaseCX={width}
BaseCY={height}
OutputCX={width}
OutputCY={height}
FPSType=0
FPSCommon={fps}
ScaleType=bicubic
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial

[Audio]
SampleRate=48000
ChannelSetup=Stereo
"""
    path = profile_dir / "basic.ini"
    path.write_text(text, encoding="utf-8")
    return path


def _collection(name: str, window: str, fallback_window: str | None = None,
                capture: str = "monitor") -> dict:
    game_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"dex-live:{name}:{window}"))
    if capture == "game":
        source_id = "game_capture"
        settings = {
            "capture_mode": "window",
            "window": window,
            "priority": 2,
            "capture_cursor": True,
            "capture_overlays": False,
            "anti_cheat_hook": True,
            "hook_rate": 1,
            "capture_audio": True,
        }
    elif capture == "window":
        source_id = "window_capture"
        settings = {"method": 2, "window": window, "cursor": True, "force_sdr": False}
    else:
        source_id = "monitor_capture"
        settings = {"capture_cursor": True, "method": 2}
    sources = [{
        "prev_ver": COLLECTION_VERSION,
        "name": SOURCE,
        "uuid": game_uuid,
        "id": source_id,
        "versioned_id": source_id,
        "settings": settings,
        "mixers": 1,
        "sync": 0,
        "flags": 0,
        "volume": 1.0,
        "balance": 0.5,
        "enabled": True,
        "muted": False,
        "hotkeys": {},
        "private_settings": {},
    }]
    if capture == "game" and fallback_window:
        sources.append({
            "prev_ver": COLLECTION_VERSION,
            "name": SOURCE + " Fallback",
            "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"dex-live:{name}:fallback")),
            "id": "game_capture",
            "versioned_id": "game_capture",
            "settings": {**settings, "window": fallback_window, "priority": 1},
            "mixers": 1, "sync": 0, "flags": 0, "volume": 1.0, "balance": 0.5,
            "enabled": True, "muted": False, "hotkeys": {}, "private_settings": {},
        })
    items = [
        {
            "name": source["name"],
            "source_uuid": source["uuid"],
            "id": index + 1,
            "visible": True,
            "locked": False,
            "rot": 0.0,
            "align": 5,
            "bounds_type": 2,
            "bounds_align": 0,
            "pos": {"x": 0.0, "y": 0.0},
            "scale": {"x": 1.0, "y": 1.0},
            "bounds": {"x": 1280.0, "y": 720.0},
        }
        for index, source in enumerate(sources)
    ]
    return {
        "name": name,
        "sources": sources + [{
            "prev_ver": COLLECTION_VERSION,
            "name": SCENE,
            "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"dex-live:{name}:scene")),
            "id": "scene",
            "versioned_id": "scene",
            "settings": {"id_counter": len(items), "custom_size": False, "items": items},
            "mixers": 0, "sync": 0, "flags": 0, "volume": 1.0, "balance": 0.5,
            "enabled": True, "muted": False,
            "hotkeys": {"OBSBasic.SelectScene": []},
            "deinterlace_mode": 0, "deinterlace_field_order": 0,
            "monitoring_type": 0, "monitoring_enabled": False,
            "canvas_uuid": "6c69626f-6273-4c00-9d88-c5136d61696e",
            "private_settings": {},
        }],
        "groups": [],
        "scene_order": [{"name": SCENE}],
        "current_scene": SCENE,
        "current_program_scene": SCENE,
        "canvases": [],
        "current_transition": "Fade",
        "transition_duration": 300,
        "transitions": [],
        "quick_transitions": [
            {"name": "Cut", "duration": 300, "hotkeys": [], "id": 1, "fade_to_black": False},
            {"name": "Fade", "duration": 300, "hotkeys": [], "id": 2, "fade_to_black": False},
            {"name": "Fade", "duration": 300, "hotkeys": [], "id": 3, "fade_to_black": True},
        ],
        "saved_projectors": [],
        "preview_locked": False,
        "scaling_enabled": False,
        "scaling_level": -69,
        "scaling_off_x": 0.0,
        "scaling_off_y": 0.0,
        "virtual-camera": {"type2": 3},
        "modules": {"scripts-tool": []},
        "version": 2,
    }


def prepare(root: Path | None = None, *, output_dir: Path, window: str,
            fallback_window: str | None = None,
            capture: str = "monitor",
            size: tuple[int, int] = (1280, 720), fps: int = 30) -> dict:
    root = Path(root or obs_root())
    _write_user_ini(root)
    profile = _write_profile(root, Path(output_dir), size=size, fps=fps)
    scenes = root / "basic" / "scenes"
    scenes.mkdir(parents=True, exist_ok=True)
    collection_path = scenes / f"{COLLECTION}.json"
    collection_path.write_text(json.dumps(_collection(COLLECTION, window, fallback_window,
                                                      capture=capture),
                                          indent=4), encoding="utf-8")
    sentinel = root / ".sentinel"
    moved = []
    if sentinel.is_dir():
        for item in sentinel.iterdir():
            target = Path(output_dir) / "obs-sentinel"
            target.mkdir(parents=True, exist_ok=True)
            try:
                item.replace(target / item.name)
                moved.append(item.name)
            except OSError:
                pass
    return {"root": str(root), "profile": str(profile),
            "collection": str(collection_path), "moved_sentinel": moved}


def clear_sentinels(root: Path | None = None) -> list[str]:
    """Remove OBS run markers left by a forced stop.

    OBS shows a two-minute safe-mode dialog before it parses command-line
    arguments when any marker remains. The live-test runner owns the OBS
    process and has already refused to start when OBS is open, so these
    markers are stale by definition.
    """
    sentinel = Path(root or obs_root()) / ".sentinel"
    removed: list[str] = []
    if not sentinel.is_dir():
        return removed
    for item in list(sentinel.iterdir()):
        for _attempt in range(5):
            try:
                item.unlink()
                removed.append(item.name)
                break
            except OSError:
                time.sleep(0.2)
    return removed


def _videos(folder: Path) -> set[Path]:
    try:
        return {path for path in folder.iterdir()
                if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES}
    except OSError:
        return set()


def launch(obs: Path, *, extra_args: list[str] | None = None,
           env: dict | None = None) -> subprocess.Popen:
    cleared = clear_sentinels()
    if cleared:
        print(f"OBS cleared {len(cleared)} stale run marker(s)")
    args = [
        str(obs), "--profile", PROFILE, "--collection", COLLECTION,
        "--scene", SCENE, "--startrecording", "--minimize-to-tray",
        "--disable-shutdown-check",
    ] + list(extra_args or [])
    return subprocess.Popen(
        args, cwd=str(obs.parent), env=env or os.environ.copy(),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def stop(process: subprocess.Popen, *, timeout: float = 45.0) -> dict:
    """Close OBS, answer "Active Outputs", wait for exit. Returns stop details."""
    pid = process.pid
    asked = False
    answered = 0
    deadline = time.monotonic() + timeout
    while process.poll() is None and time.monotonic() < deadline:
        for hwnd, title in live_windows.windows_for(pid, visible_only=False):
            if title == OBS_CONFIRM_TITLE and answered < 3:
                live_windows.post_enter(hwnd)
                answered += 1
            elif any(marker in title for marker in OBS_MAIN_MARKERS) and not asked:
                live_windows.post_close(hwnd)
                asked = True
        time.sleep(0.5)
    if process.poll() is None:
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T"], capture_output=True,
                           timeout=20)
            process.wait(timeout=15)
            how = "taskkill"
        except (OSError, subprocess.SubprocessError):
            process.kill()
            how = "forced"
    elif asked:
        how = "closed"
    else:
        how = "exited"
    return {"how": how, "exit_code": process.poll(), "answered_dialogs": answered}


def wait_for_recording(folder: Path, before: set[Path], *, timeout: float = 30.0) -> Path | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        new = sorted(_videos(folder) - before, key=lambda p: p.stat().st_mtime, reverse=True)
        if new:
            return new[0]
        time.sleep(0.5)
    return None


def wait_settled(path: Path, *, quiet: float = 3.0, timeout: float = 90.0) -> tuple[int, bool]:
    last, since = -1, time.monotonic()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            size = -1
        if size != last:
            last, since = size, time.monotonic()
        elif time.monotonic() - since >= quiet:
            return size, True
        time.sleep(0.5)
    return last, False


def _boxes(data: bytes, start: int, end: int, depth: int = 0):
    offset = start
    while offset + 8 <= end and depth < 8:
        size = int.from_bytes(data[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        header = 8
        if size == 1 and offset + 16 <= end:
            size = int.from_bytes(data[offset + 8:offset + 16], "big")
            header = 16
        elif size == 0:
            size = end - offset
        if size < header:
            break
        yield kind.decode("latin-1"), offset + header, min(offset + size, end), offset
        offset += size


def inspect_video(path: Path) -> dict:
    """Read an MP4/MOV's duration and track types without ffprobe."""
    info = {"path": str(path), "bytes": path.stat().st_size,
            "duration_seconds": None, "video_tracks": 0, "audio_tracks": 0}
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        if size <= 96 * 1024 * 1024:
            handle.seek(0)
            data = handle.read()
        else:
            tail = 32 * 1024 * 1024
            handle.seek(size - tail)
            data = handle.read()
    moov = _find_box(data, 0, len(data), "moov")
    if moov is None:
        return info
    mvhd = _find_box(data, moov[0], moov[1], "mvhd")
    if mvhd is not None:
        start = mvhd[0]
        version = data[start]
        if version == 0:
            timescale = int.from_bytes(data[start + 12:start + 16], "big")
            duration = int.from_bytes(data[start + 16:start + 20], "big")
        else:
            timescale = int.from_bytes(data[start + 20:start + 24], "big")
            duration = int.from_bytes(data[start + 24:start + 32], "big")
        if timescale:
            info["duration_seconds"] = round(duration / timescale, 2)
    for kind, start, end, _offset in _boxes(data, moov[0], moov[1], depth=1):
        if kind != "trak":
            continue
        handler = _find_box(data, start, end, "hdlr")
        if handler is None:
            continue
        handler_type = data[handler[0] + 8:handler[0] + 12].decode("latin-1", "ignore")
        if handler_type == "vide":
            info["video_tracks"] += 1
        elif handler_type == "soun":
            info["audio_tracks"] += 1
    return info


def _find_box(data: bytes, start: int, end: int, name: str, depth: int = 0):
    if depth > 6:
        return None
    for kind, body_start, body_end, offset in _boxes(data, start, end, depth=depth):
        if kind == name:
            return body_start, body_end
        if kind in ("moov", "trak", "mdia", "minf", "stbl", "udta", "edts"):
            found = _find_box(data, body_start, body_end, name, depth + 1)
            if found is not None:
                return found
    return None


def newest_log(root: Path | None = None) -> Path | None:
    logs = Path(root or obs_root()) / "logs"
    try:
        files = sorted((p for p in logs.glob("*.txt")), key=lambda p: p.stat().st_mtime)
    except OSError:
        return None
    return files[-1] if files else None


def _free_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def enable_websocket(root: Path | None = None) -> dict:
    """Turn on OBS's built-in WebSocket server for this run; returns restore info."""
    import secrets

    root = Path(root or obs_root())
    path = root / "plugin_config" / "obs-websocket" / "config.json"
    backup = path.read_text(encoding="utf-8") if path.exists() else None
    port = _free_port()
    password = secrets.token_urlsafe(18)
    payload = {
        "alerts_enabled": False,
        "auth_required": True,
        "first_load": False,
        "server_enabled": True,
        "server_password": password,
        "server_port": port,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return {"port": port, "password": password, "path": str(path), "backup": backup}


def restore_websocket(info: dict | None) -> None:
    if not info:
        return
    path = Path(info.get("path") or "")
    if not path:
        return
    backup = info.get("backup")
    try:
        if backup is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(backup, encoding="utf-8")
    except OSError:
        pass


def _screenshot_stats(raw: bytes) -> dict:
    """Mean/stddev of a frame; a flat frame is not real captured gameplay."""
    try:
        import io

        from PIL import Image, ImageStat

        luminance = Image.open(io.BytesIO(raw)).convert("L")
        stat = ImageStat.Stat(luminance)
        mean = round(stat.mean[0], 2)
        stddev = round(stat.stddev[0], 2)
        return {
            "mean": mean,
            "stddev": stddev,
            "black": mean < 8.0,
            "flat": stddev < 2.0,
        }
    except Exception:  # noqa: BLE001
        return {"mean": None, "stddev": None, "black": None, "flat": None}


def _websocket_call(port: int, password: str, request_type: str,
                    request_data: dict | None = None, *,
                    timeout: float = 7.0) -> tuple[dict, dict]:
    """One OBS WebSocket v5 request; returns (requestStatus, responseData)."""
    import base64
    import hashlib

    import websocket

    ws = websocket.create_connection(f"ws://127.0.0.1:{port}", timeout=timeout)
    try:
        hello = json.loads(ws.recv())
        auth = (hello.get("d") or {}).get("authentication") or {}
        token = None
        if auth.get("challenge"):
            digest = base64.b64encode(
                hashlib.sha256((password + auth["salt"]).encode()).digest()).decode()
            token = base64.b64encode(
                hashlib.sha256((digest + auth["challenge"]).encode()).digest()).decode()
        identify = {"rpcVersion": 1}
        if token:
            identify["authentication"] = token
        ws.send(json.dumps({"op": 1, "d": identify}))
        ws.recv()  # Identified
        payload = {
            "requestType": request_type,
            "requestId": "dex-request",
        }
        if request_data is not None:
            payload["requestData"] = request_data
        ws.send(json.dumps({"op": 6, "d": payload}))
        while True:
            reply = json.loads(ws.recv())
            body = reply.get("d") or {}
            if body.get("requestId") == "dex-request":
                return body.get("requestStatus") or {}, body.get("responseData") or {}
    finally:
        try:
            ws.close()
        except Exception:  # noqa: BLE001
            pass


def websocket_stop_recording(port: int, password: str, *,
                             timeout: float = 7.0) -> dict:
    """Stop the active OBS recording through the WebSocket API."""
    status, _ = _websocket_call(port, password, "StopRecord", timeout=timeout)
    return status


def websocket_capture(port: int, password: str, source: str, path: Path,
                      *, timeout: float = 7.0) -> dict:
    """Ask OBS for a still of its capture source (proves the capture is not black)."""
    _, data = _websocket_call(
        port, password, "GetSourceScreenshot",
        {
            "sourceName": source,
            "imageFormat": "png",
            "imageWidth": 640,
            "imageHeight": 360,
        },
        timeout=timeout,
    )
    image = data.get("imageData") or ""
    if "," in image:
        image = image.split(",", 1)[1]
    import base64

    raw = base64.b64decode(image)
    if not raw:
        raise ObsError("OBS returned an empty screenshot")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    stats = _screenshot_stats(raw)
    return {"path": str(path), "bytes": len(raw), **stats}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")