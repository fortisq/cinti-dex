"""Headless browser smoke test for a built Unity WebGL folder.

Serves the build over localhost, launches Chrome/Edge headless with SwiftShader,
waits for createUnityInstance, captures a screenshot over CDP, and validates that
the frame is rendered rather than a blank loading page.
"""

from __future__ import annotations

import base64
import functools
import http.server
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
import websocket
from PIL import Image

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


class BrowserSmokeError(RuntimeError):
    pass


def find_browser(explicit: str | Path | None = None) -> Path:
    if explicit:
        path = Path(explicit)
        if path.exists():
            return path
        raise BrowserSmokeError(f"browser not found: {explicit}")
    env = os.environ.get("DEX_BROWSER_PATH") or os.environ.get("CHROME_PATH")
    if env and Path(env).exists():
        return Path(env)
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).exists():
            return Path(candidate)
    raise BrowserSmokeError("Chrome or Edge not found for WebGL smoke test")


def browser_executable(name: str) -> Path:
    lowered = name.lower()
    candidates = {
        "chrome": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ],
        "edge": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
    }
    for candidate in candidates.get(lowered, []):
        if Path(candidate).exists():
            return Path(candidate)
    raise BrowserSmokeError(f"{name} browser not installed")


def available_browser_names() -> list[str]:
    names = []
    for name in ("chrome", "edge"):
        try:
            browser_executable(name)
            names.append(name)
        except BrowserSmokeError:
            continue
    return names


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass

    def handle_error(self, request, client_address):
        # Browsers close asset connections during teardown; those are benign.
        pass


def _serve(directory: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def _http_json(url: str, timeout: float = 2.0):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _wait_debug_target(debug_port: int, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            targets = _http_json(f"http://127.0.0.1:{debug_port}/json/list")
            for target in targets:
                if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
                    return target
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(0.3)
    raise BrowserSmokeError(f"browser debug target unavailable: {last_error}")


class _CDP:
    def __init__(self, ws_url: str):
        self.ws = websocket.create_connection(ws_url, timeout=10)
        self.next_id = 1
        self.events: list[dict] = []

    def send(self, method: str, params: dict | None = None):
        message_id = self.next_id
        self.next_id += 1
        self.ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == message_id:
                if "error" in message:
                    raise BrowserSmokeError(f"{method}: {message['error']}")
                return message.get("result", {})
            if "method" in message:
                self.events.append(message)

    def evaluate(self, expression: str):
        result = self.send("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        })
        return result.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass


def summarize_png(path: Path) -> dict:
    with Image.open(path) as image:
        image = image.convert("RGB")
        pixels = np.asarray(image, dtype=np.uint8)
        return {
            "width": image.width,
            "height": image.height,
            "mean": round(float(pixels.mean()), 3),
            "std": round(float(pixels.std()), 3),
            "unique_colors": int(len(np.unique(pixels.reshape(-1, 3), axis=0))),
            "bytes": path.stat().st_size,
        }


def frame_looks_rendered(metrics: dict) -> bool:
    return metrics.get("std", 0) >= 2.0 and metrics.get("unique_colors", 0) >= 50


def _dispatch_key(cdp, key: str, code: str, vk: int, down: bool, text: str | None = None):
    params = {
        "type": "keyDown" if down else "keyUp",
        "key": key,
        "code": code,
        "windowsVirtualKeyCode": vk,
        "nativeVirtualKeyCode": vk,
    }
    if text is not None:
        params["text"] = text
    cdp.send("Input.dispatchKeyEvent", params)


def _read_state(cdp) -> dict:
    return cdp.evaluate("window.dexState || null") or {}


def _run_input_assertions(cdp) -> dict:
    cdp.evaluate(
        "(() => { const c = document.querySelector('#unity-canvas');"
        " if (c) { c.focus(); } window.focus(); return true; })()"
    )
    before = _read_state(cdp)
    _dispatch_key(cdp, "w", "KeyW", 87, True)
    time.sleep(2.6)
    _dispatch_key(cdp, "w", "KeyW", 87, False)
    time.sleep(0.3)
    after_move = _read_state(cdp)
    _dispatch_key(cdp, " ", "Space", 32, True, " ")
    _dispatch_key(cdp, " ", "Space", 32, False)
    time.sleep(0.6)
    after_attack = _read_state(cdp)

    dx = float(after_move.get("x", 0.0)) - float(before.get("x", 0.0))
    dz = float(after_move.get("z", 0.0)) - float(before.get("z", 0.0))
    moved = (dx * dx + dz * dz) ** 0.5
    attacks_before = int(before.get("attacks", 0) or 0)
    attacks_after = int(after_attack.get("attacks", 0) or 0)
    enemy_before = int(before.get("enemyHealth", 0) or 0)
    enemy_after = int(after_attack.get("enemyHealth", 0) or 0)
    enemy_dead = bool(after_attack.get("enemyDead"))
    ok = moved >= 1.0 and attacks_after > attacks_before and (
        enemy_after < enemy_before or enemy_dead
    )
    return {
        "ok": ok,
        "moved_distance": round(moved, 3),
        "dx": round(dx, 3),
        "dz": round(dz, 3),
        "attacks_before": attacks_before,
        "attacks_after": attacks_after,
        "enemy_health_before": enemy_before,
        "enemy_health_after": enemy_after,
        "enemy_dead": enemy_dead,
        "before": before,
        "after_move": after_move,
        "after_attack": after_attack,
        "keys": ["W hold 2.6s", "Space"],
    }


def _wait_for_dex_state(cdp, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = _read_state(cdp)
        if state:
            return state
        time.sleep(0.25)
    return {}


def smoke_test(build_dir: str | Path, screenshot_path: str | Path, *,
               timeout: int = 120, browser_path: str | Path | None = None) -> dict:
    build_dir = Path(build_dir)
    screenshot_path = Path(screenshot_path)
    if not (build_dir / "index.html").exists():
        raise BrowserSmokeError(f"WebGL build has no index.html: {build_dir}")
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    browser = find_browser(browser_path)
    server, http_port = _serve(build_dir)
    debug_port = _free_port()
    profile = Path(tempfile.mkdtemp(prefix="dex-webgl-profile-"))
    url = f"http://127.0.0.1:{http_port}/index.html"
    command = [
        str(browser),
        "--headless=new",
        f"--remote-debugging-port={debug_port}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--hide-scrollbars",
        "--mute-audio",
        "--enable-unsafe-swiftshader",
        "--use-angle=swiftshader",
        "--window-size=1280,720",
        url,
    ]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = time.time()
    cdp = None
    events: list[dict] = []
    try:
        target = _wait_debug_target(debug_port)
        cdp = _CDP(target["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Log.enable")
        cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1280, "height": 720, "deviceScaleFactor": 1, "mobile": False,
        })
        cdp.send("Page.navigate", {"url": url})
        deadline = time.time() + timeout
        state = {}
        while time.time() < deadline:
            state = cdp.evaluate(
                "(() => { const canvas = document.querySelector('#unity-canvas');"
                " const loading = document.querySelector('#unity-loading');"
                " return { ready: !!window.unityInstance, title: document.title,"
                " canvas: !!canvas, loading: loading ? loading.textContent : null,"
                " canvasWidth: canvas ? canvas.width : 0,"
                " canvasHeight: canvas ? canvas.height : 0 }; })()"
            ) or {}
            loading = state.get("loading") or ""
            if loading.startswith("Failed"):
                raise BrowserSmokeError("Unity loader failed: " + loading)
            if state.get("ready"):
                break
            time.sleep(0.5)
        else:
            raise BrowserSmokeError(
                f"Unity did not load within {timeout}s: {json.dumps(state)[:500]}"
            )
        time.sleep(2.0)
        initial_state = _wait_for_dex_state(cdp)
        input_result = {
            "ok": False,
            "error": "window.dexState unavailable (diagnostics bridge not loaded)",
        }
        if initial_state:
            try:
                input_result = _run_input_assertions(cdp)
            except Exception as exc:  # noqa: BLE001
                input_result = {"ok": False, "error": str(exc)}
        state = cdp.evaluate(
            "(() => { const c = document.querySelector('#unity-canvas');"
            " const gl = c ? (c.getContext('webgl2') || c.getContext('webgl')) : null;"
            " return { title: document.title, canvasWidth: c ? c.width : 0,"
            " canvasHeight: c ? c.height : 0, hasContext: !!gl,"
            " renderer: gl ? gl.getParameter(gl.VERSION) : null }; })()"
        ) or state
        captured = cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        screenshot_path.write_bytes(base64.b64decode(captured["data"]))
        events = list(cdp.events)
        metrics = summarize_png(screenshot_path)
        console_errors = []
        console_warnings = []
        for event in events:
            method = event.get("method")
            params = event.get("params") or {}
            if method == "Runtime.exceptionThrown":
                console_errors.append(str(params)[:300])
            elif method == "Log.entryAdded":
                entry = params.get("entry") or {}
                if entry.get("level") == "error":
                    console_errors.append(str(entry.get("text"))[:300])
                elif entry.get("level") == "warning":
                    console_warnings.append(str(entry.get("text"))[:300])
            elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
                args = params.get("args") or []
                console_errors.append(" ".join(str(a.get("value", "")) for a in args)[:300])
        rendered = frame_looks_rendered(metrics)
        return {
            "ok": bool(state.get("hasContext")) and rendered and bool(input_result.get("ok")),
            "browser": str(browser),
            "url": url,
            "title": state.get("title") or "",
            "unity_loaded": True,
            "webgl_version": state.get("renderer"),
            "canvas_width": state.get("canvasWidth"),
            "canvas_height": state.get("canvasHeight"),
            "screenshot_path": str(screenshot_path),
            "screenshot": metrics,
            "input": input_result,
            "console_errors": console_errors[-10:],
            "console_warnings": console_warnings[-10:],
            "duration_seconds": round(time.time() - started, 2),
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, BrowserSmokeError):
            raise
        raise BrowserSmokeError(str(exc)) from exc
    finally:
        if cdp is not None:
            try:
                cdp.send("Browser.close")
            except Exception:  # noqa: BLE001
                pass
            cdp.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        server.shutdown()
        shutil.rmtree(profile, ignore_errors=True)


def smoke_matrix(build_dir: str | Path, screenshot_path: str | Path, *,
                 timeout: int = 120, browsers: list[str] | None = None,
                 runner=None) -> dict:
    """Run the smoke test in Chrome and Edge and aggregate the matrix."""
    build_dir = Path(build_dir)
    screenshot_path = Path(screenshot_path)
    selected = list(browsers or available_browser_names())
    if not selected:
        raise BrowserSmokeError("no Chrome/Edge browser installed for the matrix")
    runner = runner or smoke_test
    results: list[dict] = []
    for name in selected:
        candidate = screenshot_path.with_name(
            f"{screenshot_path.stem}-{name}{screenshot_path.suffix}"
        )
        try:
            result = runner(build_dir, candidate, timeout=timeout,
                            browser_path=browser_executable(name))
        except BrowserSmokeError as exc:
            result = {"ok": False, "error": str(exc), "screenshot_path": str(candidate)}
        result["browser_name"] = name
        results.append(result)

    passed = sum(1 for result in results if result.get("ok"))
    primary = next((result for result in results if result.get("ok")), results[0])
    matrix_ok = passed == len(results) and len(results) >= 2
    summary = {
        key: primary.get(key)
        for key in (
            "browser", "url", "title", "unity_loaded", "webgl_version",
            "canvas_width", "canvas_height", "screenshot_path", "screenshot",
            "console_errors", "console_warnings", "duration_seconds", "checked_at",
        )
    }
    summary.update({
        "ok": matrix_ok,
        "matrix_ok": matrix_ok,
        "input": primary.get("input"),
        "browsers": [
            {
                "name": result.get("browser_name"),
                "ok": bool(result.get("ok")),
                "title": result.get("title"),
                "webgl_version": result.get("webgl_version"),
                "canvas_width": result.get("canvas_width"),
                "canvas_height": result.get("canvas_height"),
                "screenshot_path": result.get("screenshot_path"),
                "input": result.get("input"),
                "error": result.get("error"),
            }
            for result in results
        ],
        "browsers_passed": passed,
        "browsers_required": len(results),
        "matrix_required": 2,
    })
    return summary