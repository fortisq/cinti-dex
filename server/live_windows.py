"""Windows helpers for live playtests: windows, focus, keys, and stills.

Used by the OBS recorder and the live-test runner. Stdlib ctypes + Pillow only.
"""

from __future__ import annotations

import ctypes
import io
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

AttachThreadInput = user32.AttachThreadInput

EnumWindows = user32.EnumWindows
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
GetWindowThreadProcessId = user32.GetWindowThreadProcessId
GetWindowTextLengthW = user32.GetWindowTextLengthW
GetWindowTextW = user32.GetWindowTextW
IsWindowVisible = user32.IsWindowVisible
PostMessageW = user32.PostMessageW
ShowWindow = user32.ShowWindow
SetForegroundWindow = user32.SetForegroundWindow
BringWindowToTop = user32.BringWindowToTop
GetForegroundWindow = user32.GetForegroundWindow
GetWindowRect = user32.GetWindowRect
keybd_event = user32.keybd_event
GetWindowDC = user32.GetWindowDC
ReleaseDC = user32.ReleaseDC
PrintWindow = user32.PrintWindow

WM_CLOSE = 0x0010
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_RETURN = 0x0D
KEYEVENTF_KEYUP = 0x0002
SW_RESTORE = 9
PW_RENDERFULLCONTENT = 2

KEYS = {
    "w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44,
    "space": 0x20, "shift": 0x10, "escape": 0x1B,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "f": 0x46, "e": 0x45, "q": 0x51,
}


def windows_for(pid: int, *, visible_only: bool = True) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []

    def callback(hwnd, _):
        owner = wintypes.DWORD()
        GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid:
            return True
        if visible_only and not IsWindowVisible(hwnd):
            return True
        length = GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title:
            found.append((int(hwnd), title))
        return True

    EnumWindows(EnumWindowsProc(callback), 0)
    return found


def wait_for_window(pid: int, *, timeout: float = 60.0,
                    skip: tuple[str, ...] = ("Default IME", "MSCTFIME UI")) -> tuple[int, str] | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for hwnd, title in windows_for(pid):
            if any(token.lower() in title.lower() for token in skip):
                continue
            return hwnd, title
        time.sleep(0.5)
    return None


def focus_window(hwnd: int) -> bool:
    try:
        ShowWindow(hwnd, SW_RESTORE)
        target_thread = GetWindowThreadProcessId(hwnd, None)
        current_thread = kernel32.GetCurrentThreadId()
        attached = False
        if target_thread and target_thread != current_thread:
            attached = bool(AttachThreadInput(current_thread, target_thread, True))
        BringWindowToTop(hwnd)
        SetForegroundWindow(hwnd)
        if attached:
            AttachThreadInput(current_thread, target_thread, False)
        return GetForegroundWindow() == hwnd
    except Exception:  # noqa: BLE001
        return False


def press_key(key: str, *, hold: float = 0.08) -> bool:
    vk = KEYS.get(key.lower())
    if vk is None:
        return False
    keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    return True


SetCursorPos = user32.SetCursorPos
ClientToScreen = user32.ClientToScreen
mouse_event = user32.mouse_event
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def click_at(hwnd: int, x: int, y: int, *, hold: float = 0.12,
             shift: bool = False) -> bool:
    """Click a client coordinate in a window using the desktop mouse."""
    if not focus_window(hwnd):
        return False
    point = wintypes.POINT(int(x), int(y))
    if not ClientToScreen(hwnd, ctypes.byref(point)):
        return False
    if not SetCursorPos(point.x, point.y):
        return False
    if shift:
        keybd_event(0x10, 0, 0, 0)
        time.sleep(0.05)
    mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(hold)
    mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if shift:
        time.sleep(0.05)
        keybd_event(0x10, 0, KEYEVENTF_KEYUP, 0)
    return True


def post_close(hwnd: int) -> None:
    PostMessageW(hwnd, WM_CLOSE, 0, 0)


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def post_enter(hwnd: int) -> None:
    PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0)
    PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0)


# Messages to one window: they need no focus and leave the real mouse and keyboard alone.
WM_MOUSEMOVE = 0x0200
MORE_KEYS = {"ctrl": 0x11, "tab": 0x09, "enter": VK_RETURN, "esc": 0x1B, "back": 0x08}


def post_key(hwnd: int, key: str, hold: float = 0.1) -> bool:
    """Press a key ("W", "1", "space", "F5") in this window only."""
    name = key.lower()
    code = KEYS.get(name) or MORE_KEYS.get(name)
    if code is None and len(name) == 1 and name.isalnum():
        code = ord(name.upper())
    if code is None and name[:1] == "f" and name[1:].isdigit() and 1 <= int(name[1:]) <= 12:
        code = 0x6F + int(name[1:])
    if code is None:
        return False
    detail = 1 | (user32.MapVirtualKeyW(code, 0) << 16) | (1 << 24 if name in ("up", "down", "left", "right") else 0)
    PostMessageW(hwnd, WM_KEYDOWN, code, detail)
    time.sleep(hold)
    PostMessageW(hwnd, WM_KEYUP, code, detail | 0xC0000000)
    return True


def post_click(hwnd: int, x: int, y: int, *, right: bool = False, hold: float = 0.06) -> None:
    """Click at a point inside this window only."""
    down, up, held = (0x0204, 0x0205, 2) if right else (0x0201, 0x0202, 1)
    where = (int(y) << 16) | (int(x) & 0xFFFF)
    PostMessageW(hwnd, WM_MOUSEMOVE, 0, where)
    PostMessageW(hwnd, down, held, where)
    time.sleep(hold)
    PostMessageW(hwnd, WM_MOUSEMOVE, held, where)
    PostMessageW(hwnd, up, 0, where)


def post_move(hwnd: int, x: int, y: int) -> None:
    """The pointer is here, for this window only."""
    PostMessageW(hwnd, WM_MOUSEMOVE, 0, (int(y) << 16) | (int(x) & 0xFFFF))


def post_drag(hwnd: int, start: tuple[int, int], end: tuple[int, int], *, button: str = "left", steps: int = 12,
              hold: float = 0.4) -> None:
    """Hold a button and pull the pointer from one point of this window to another."""
    down, up, held = {"left": (0x0201, 0x0202, 1), "right": (0x0204, 0x0205, 2), "middle": (0x0207, 0x0208, 0x10)}[button]

    def at(part: float) -> int:
        x, y = (round(a + (b - a) * part) for a, b in zip(start, end))
        return (y << 16) | (x & 0xFFFF)
    PostMessageW(hwnd, WM_MOUSEMOVE, 0, at(0))
    PostMessageW(hwnd, down, held, at(0))
    for step in range(1, steps + 1):
        time.sleep(hold / steps)
        PostMessageW(hwnd, WM_MOUSEMOVE, held, at(step / steps))
    PostMessageW(hwnd, up, 0, at(1))


def post_wheel(hwnd: int, x: int, y: int, notches: int) -> None:
    """Turns the wheel over a point of this window: up when positive."""
    corner = wintypes.POINT(int(x), int(y))
    user32.ClientToScreen(hwnd, ctypes.byref(corner))
    where = ((corner.y & 0xFFFF) << 16) | (corner.x & 0xFFFF)
    for _ in range(abs(notches)):
        PostMessageW(hwnd, 0x020A, ((120 if notches > 0 else -120) & 0xFFFF) << 16, where)
        time.sleep(0.05)


def post_keys_together(hwnd: int, keys: list[str], hold: float = 0.2) -> bool:
    """Holds all of them down at once, one after the other as fingers do, and lets go of them."""
    codes = [KEYS.get(key.lower()) or MORE_KEYS.get(key.lower()) or (ord(key.upper()) if len(key) == 1 and key.isalnum() else None) for key in keys]
    if None in codes:
        return False
    details = [1 | (user32.MapVirtualKeyW(code, 0) << 16) for code in codes]
    for code, detail in zip(codes, details):
        PostMessageW(hwnd, WM_KEYDOWN, code, detail)
        time.sleep(0.05)
    time.sleep(hold)
    for code, detail in zip(reversed(codes), reversed(details)):
        PostMessageW(hwnd, WM_KEYUP, code, detail | 0xC0000000)
    return True


def client_size(hwnd: int) -> tuple[int, int]:
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    return max(1, rect.right), max(1, rect.bottom)


def capture_window_png(hwnd: int, path: Path) -> dict | None:
    """PrintWindow a window into a PNG. Returns {width,height,bytes} or None."""
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001
        return None
    rect = wintypes.RECT()
    # A program that hangs never answers PrintWindow, and whoever asks waits for minutes with it.
    if user32.IsHungAppWindow(hwnd) or not GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    hdc = GetWindowDC(hwnd)
    if not hdc:
        return None
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    mem = gdi32.CreateCompatibleDC(hdc)
    gdi32.SelectObject(mem, bmp)
    try:
        ok = PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)
        if not ok:
            gdi32.BitBlt(mem, 0, 0, width, height, hdc, 0, 0, 0x00CC0020)
        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        header.biWidth = width
        header.biHeight = -height
        header.biPlanes = 1
        header.biBitCount = 32
        header.biCompression = 0
        length = width * height * 4
        buffer = ctypes.create_string_buffer(length)
        got = gdi32.GetDIBits(mem, bmp, 0, height, buffer,
                              ctypes.byref(header), 0)
        if not got:
            return None
        image = Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1)
        rgb = image.convert("RGB")
        out = io.BytesIO()
        rgb.save(out, format="PNG")
        data = out.getvalue()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        try:
            from PIL import ImageStat

            luminance = rgb.convert("L")
            stat = ImageStat.Stat(luminance)
            mean = round(stat.mean[0], 2)
            stddev = round(stat.stddev[0], 2)
            top = min(40, max(0, height // 8))
            client = luminance.crop((0, top, width, height))
            client_stat = ImageStat.Stat(client)
            client_mean = round(client_stat.mean[0], 2)
            client_stddev = round(client_stat.stddev[0], 2)
        except Exception:  # noqa: BLE001
            mean = None
            stddev = None
            client_mean = None
            client_stddev = None
        return {"path": str(path), "width": width, "height": height,
                "bytes": len(data), "mean": mean, "stddev": stddev,
                "client_mean": client_mean, "client_stddev": client_stddev,
                "client_flat": client_stddev is not None and client_stddev < 8.0}
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        ReleaseDC(hwnd, hdc)