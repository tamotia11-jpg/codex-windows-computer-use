#!/usr/bin/env python3
"""
Dependency-free MCP server for Windows desktop control.

The server speaks the small subset of MCP needed by Codex:
initialize, tools/list, tools/call, and notifications/initialized.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from typing import Any, Callable


if os.name != "nt":
    raise SystemExit("windows-computer-use only runs on Windows.")


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_EXTENDEDKEY = 0x0001
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
MONITORINFOF_PRIMARY = 0x00000001
CCHDEVICENAME = 32


ULONG_PTR = wintypes.WPARAM


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", INPUTUNION),
    ]


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * CCHDEVICENAME),
    ]


MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL,
    wintypes.HMONITOR,
    wintypes.HDC,
    ctypes.POINTER(RECT),
    wintypes.LPARAM,
)
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.EnumDisplayMonitors.argtypes = (
    wintypes.HDC,
    ctypes.POINTER(RECT),
    MONITORENUMPROC,
    wintypes.LPARAM,
)
user32.EnumDisplayMonitors.restype = wintypes.BOOL
user32.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW))
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(RECT))
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL


KEY_ALIASES = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "shift": VK_SHIFT,
    "ctrl": VK_CONTROL,
    "control": VK_CONTROL,
    "alt": VK_MENU,
    "option": VK_MENU,
    "win": VK_LWIN,
    "windows": VK_LWIN,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "printscreen": 0x2C,
}

for i in range(1, 25):
    KEY_ALIASES[f"f{i}"] = 0x6F + i


EXTENDED_KEY_VKS = {
    0x21,  # page up
    0x22,  # page down
    0x23,  # end
    0x24,  # home
    0x25,  # left
    0x26,  # up
    0x27,  # right
    0x28,  # down
    0x2D,  # insert
    0x2E,  # delete
    0x5B,  # left Windows
    0x5C,  # right Windows
}


def fail_if_false(result: Any, action: str) -> None:
    if not result:
        code = ctypes.get_last_error()
        raise RuntimeError(f"{action} failed with Windows error {code}")


def send_inputs(inputs: list[INPUT]) -> None:
    array_type = INPUT * len(inputs)
    sent = user32.SendInput(len(inputs), array_type(*inputs), ctypes.sizeof(INPUT))
    if sent != len(inputs):
        code = ctypes.get_last_error()
        raise RuntimeError(f"SendInput sent {sent}/{len(inputs)} inputs; Windows error {code}")


def mouse_input(flags: int, data: int = 0, dx: int = 0, dy: int = 0) -> INPUT:
    item = INPUT()
    item.type = 0
    item.union.mi = MOUSEINPUT(dx, dy, data, flags, 0, 0)
    return item


def key_input(vk: int, key_up: bool = False) -> INPUT:
    item = INPUT()
    item.type = 1
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_KEY_VKS else 0
    if key_up:
        flags |= KEYEVENTF_KEYUP
    item.union.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return item


def unicode_key_input(char: str, key_up: bool = False) -> INPUT:
    item = INPUT()
    item.type = 1
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if key_up else 0)
    item.union.ki = KEYBDINPUT(0, ord(char), flags, 0, 0)
    return item


def get_virtual_screen() -> dict[str, int]:
    return {
        "x": user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        "y": user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        "width": user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        "height": user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    }


def rect_to_dict(rect: RECT) -> dict[str, int]:
    left = int(rect.left)
    top = int(rect.top)
    right = int(rect.right)
    bottom = int(rect.bottom)
    return {
        "x": left,
        "y": top,
        "width": right - left,
        "height": bottom - top,
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
    }


def point_in_virtual_screen(x: int, y: int) -> bool:
    screen = get_virtual_screen()
    return (
        screen["x"] <= x < screen["x"] + screen["width"]
        and screen["y"] <= y < screen["y"] + screen["height"]
    )


def validate_screen_point(x: int, y: int) -> None:
    if not point_in_virtual_screen(x, y):
        screen = get_virtual_screen()
        raise ValueError(
            f"point ({x}, {y}) is outside the virtual screen "
            f"{screen['x']},{screen['y']} {screen['width']}x{screen['height']}"
        )


def get_monitors() -> list[dict[str, Any]]:
    monitors: list[dict[str, Any]] = []

    @MONITORENUMPROC
    def callback(
        monitor: wintypes.HMONITOR,
        _hdc: wintypes.HDC,
        _rect: ctypes.POINTER(RECT),
        _data: wintypes.LPARAM,
    ) -> bool:
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        fail_if_false(user32.GetMonitorInfoW(monitor, ctypes.byref(info)), "GetMonitorInfoW")
        monitors.append(
            {
                "index": len(monitors),
                "device": str(info.szDevice).rstrip("\x00"),
                "primary": bool(info.dwFlags & MONITORINFOF_PRIMARY),
                "bounds": rect_to_dict(info.rcMonitor),
                "workArea": rect_to_dict(info.rcWork),
            }
        )
        return True

    fail_if_false(user32.EnumDisplayMonitors(None, None, callback, 0), "EnumDisplayMonitors")
    return monitors


def get_cursor() -> dict[str, int]:
    point = POINT()
    fail_if_false(user32.GetCursorPos(ctypes.byref(point)), "GetCursorPos")
    return {"x": int(point.x), "y": int(point.y)}


def set_cursor(x: int, y: int) -> None:
    validate_screen_point(int(x), int(y))
    fail_if_false(user32.SetCursorPos(int(x), int(y)), "SetCursorPos")


def window_text(hwnd: wintypes.HWND) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def window_class_name(hwnd: wintypes.HWND) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def window_info(hwnd: wintypes.HWND) -> dict[str, Any]:
    rect = RECT()
    fail_if_false(user32.GetWindowRect(hwnd, ctypes.byref(rect)), "GetWindowRect")
    pid = wintypes.DWORD()
    thread_id = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {
        "hwnd": hex(int(hwnd)),
        "title": window_text(hwnd),
        "className": window_class_name(hwnd),
        "pid": int(pid.value),
        "threadId": int(thread_id),
        "visible": bool(user32.IsWindowVisible(hwnd)),
        "bounds": rect_to_dict(rect),
    }


def get_active_window() -> dict[str, Any]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"hwnd": None}
    return window_info(hwnd)


def list_windows(visible_only: bool = True, include_untitled: bool = False, limit: int = 50) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    limit = max(1, min(200, limit))

    @WNDENUMPROC
    def callback(hwnd: wintypes.HWND, _data: wintypes.LPARAM) -> bool:
        if len(windows) >= limit:
            return True
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        title = window_text(hwnd)
        if not include_untitled and not title:
            return True
        try:
            info = window_info(hwnd)
        except RuntimeError:
            return True
        windows.append(info)
        return True

    fail_if_false(user32.EnumWindows(callback, 0), "EnumWindows")
    return windows


def vk_for_key(key: str) -> int:
    normalized = key.strip().lower()
    if normalized in KEY_ALIASES:
        return KEY_ALIASES[normalized]
    if len(normalized) == 1:
        code = user32.VkKeyScanW(normalized)
        if code == -1:
            raise ValueError(f"Unsupported key: {key}")
        return code & 0xFF
    raise ValueError(f"Unsupported key: {key}")


def click_button(button: str = "left", double: bool = False) -> None:
    buttons = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }
    if button not in buttons:
        raise ValueError("button must be left, right, or middle")
    down, up = buttons[button]
    inputs: list[INPUT] = []
    repetitions = 2 if double else 1
    for _ in range(repetitions):
        inputs.extend([mouse_input(down), mouse_input(up)])
    send_inputs(inputs)


def type_text_value(text: str, interval_ms: int = 0) -> None:
    for char in text:
        send_inputs([unicode_key_input(char), unicode_key_input(char, True)])
        if interval_ms > 0:
            time.sleep(interval_ms / 1000)


def press_key_value(key: str, presses: int = 1, interval_ms: int = 25) -> None:
    vk = vk_for_key(key)
    presses = max(1, min(1000, presses))
    interval_ms = max(0, min(5000, interval_ms))
    for _ in range(presses):
        send_inputs([key_input(vk), key_input(vk, True)])
        if interval_ms > 0:
            time.sleep(interval_ms / 1000)


def hotkey_value(keys: list[str]) -> None:
    if not keys:
        raise ValueError("keys must contain at least one key")
    vks = [vk_for_key(key) for key in keys]
    inputs = [key_input(vk) for vk in vks]
    inputs.extend(key_input(vk, True) for vk in reversed(vks))
    send_inputs(inputs)


def drag_to_value(x: int, y: int, button: str = "left", duration_ms: int = 250, steps: int = 20) -> None:
    if button != "left":
        raise ValueError("drag currently supports the left button only")
    validate_screen_point(int(x), int(y))
    start = get_cursor()
    steps = max(1, min(100, steps))
    duration_ms = max(0, min(30000, duration_ms))
    send_inputs([mouse_input(MOUSEEVENTF_LEFTDOWN)])
    for step in range(1, steps + 1):
        ratio = step / steps
        nx = round(start["x"] + (x - start["x"]) * ratio)
        ny = round(start["y"] + (y - start["y"]) * ratio)
        set_cursor(nx, ny)
        if duration_ms > 0:
            time.sleep(duration_ms / steps / 1000)
    send_inputs([mouse_input(MOUSEEVENTF_LEFTUP)])


def normalize_screenshot_region(args: dict[str, Any]) -> dict[str, int]:
    region_keys = ("x", "y", "width", "height")
    provided = [key for key in region_keys if key in args]
    screen = get_virtual_screen()
    if not provided:
        return screen
    if len(provided) != len(region_keys):
        raise ValueError("screenshot region requires x, y, width, and height together")

    x = int(args["x"])
    y = int(args["y"])
    width = int(args["width"])
    height = int(args["height"])
    if width <= 0 or height <= 0:
        raise ValueError("screenshot width and height must be positive")
    validate_screen_point(x, y)
    validate_screen_point(x + width - 1, y + height - 1)
    return {"x": x, "y": y, "width": width, "height": height}


def capture_screenshot_png(
    region: dict[str, int],
    cursor: dict[str, int] | None = None,
    cursor_size: int = 28,
) -> bytes:
    # PowerShell gives us a dependency-free bridge to System.Drawing without
    # requiring Pillow or writing GDI bitmap encoding code by hand.
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        output_path = tmp.name

    escaped = output_path.replace("'", "''")
    left = int(region["x"])
    top = int(region["y"])
    width = int(region["width"])
    height = int(region["height"])
    cursor_x = int(cursor["x"]) if cursor is not None else 0
    cursor_y = int(cursor["y"]) if cursor is not None else 0
    draw_cursor = "$true" if cursor is not None else "$false"
    cursor_size = max(8, min(96, int(cursor_size)))
    script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bitmap = New-Object System.Drawing.Bitmap {width}, {height}
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen({left}, {top}, 0, 0, $bitmap.Size)
if ({draw_cursor}) {{
    $cursorX = {cursor_x} - {left}
    $cursorY = {cursor_y} - {top}
    if ($cursorX -ge 0 -and $cursorX -lt {width} -and $cursorY -ge 0 -and $cursorY -lt {height}) {{
        $size = {cursor_size}
        $half = [Math]::Floor($size / 2)
        $blackPen = New-Object System.Drawing.Pen ([System.Drawing.Color]::Black), 5
        $whitePen = New-Object System.Drawing.Pen ([System.Drawing.Color]::White), 3
        $accentPen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(255, 0, 120, 255)), 2
        $shadowBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(130, 0, 0, 0))
        $graphics.FillEllipse($shadowBrush, $cursorX - $half + 2, $cursorY - $half + 2, $size, $size)
        $graphics.DrawEllipse($blackPen, $cursorX - $half, $cursorY - $half, $size, $size)
        $graphics.DrawEllipse($whitePen, $cursorX - $half, $cursorY - $half, $size, $size)
        $graphics.DrawLine($blackPen, $cursorX - $half, $cursorY, $cursorX + $half, $cursorY)
        $graphics.DrawLine($blackPen, $cursorX, $cursorY - $half, $cursorX, $cursorY + $half)
        $graphics.DrawLine($accentPen, $cursorX - $half, $cursorY, $cursorX + $half, $cursorY)
        $graphics.DrawLine($accentPen, $cursorX, $cursorY - $half, $cursorX, $cursorY + $half)
        $blackPen.Dispose()
        $whitePen.Dispose()
        $accentPen.Dispose()
        $shadowBrush.Dispose()
    }}
}}
$bitmap.Save('{escaped}', [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bitmap.Dispose()
"""
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        with open(output_path, "rb") as handle:
            return handle.read()
    finally:
        try:
            os.remove(output_path)
        except OSError:
            pass


def content_text(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    return [{"type": "text", "text": value}]


def content_result(content: list[dict[str, Any]], structured: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"_mcpContent": content}
    if structured is not None:
        result["_structuredContent"] = structured
    return result


def tool_get_screen_info(_: dict[str, Any]) -> dict[str, Any]:
    return {
        "virtualScreen": get_virtual_screen(),
        "monitors": get_monitors(),
        "cursor": get_cursor(),
        "activeWindow": get_active_window(),
    }


def tool_get_cursor_position(_: dict[str, Any]) -> dict[str, Any]:
    return get_cursor()


def tool_screenshot(args: dict[str, Any]) -> dict[str, Any]:
    region = normalize_screenshot_region(args)
    cursor = get_cursor()
    include_cursor = bool(args.get("includeCursor", True))
    cursor_size = max(8, min(96, int(args.get("cursorSize", 28))))
    cursor_visible = (
        include_cursor
        and region["x"] <= cursor["x"] < region["x"] + region["width"]
        and region["y"] <= cursor["y"] < region["y"] + region["height"]
    )
    png = capture_screenshot_png(region, cursor if include_cursor else None, cursor_size)
    encoded = base64.b64encode(png).decode("ascii")
    metadata = {
        "mimeType": "image/png",
        "bytes": len(png),
        "region": region,
        "cursor": cursor,
        "cursorOverlay": include_cursor,
        "cursorOverlayVisible": cursor_visible,
        "cursorOverlaySize": cursor_size if include_cursor else 0,
        "activeWindow": get_active_window(),
    }

    output_format = str(args.get("format", "image")).lower()
    if "format" not in args and bool(args.get("asDataUri", False)):
        output_format = "datauri"
    if output_format in {"image", "mcp_image"}:
        return content_result(
            [
                {"type": "image", "data": encoded, "mimeType": "image/png"},
                {"type": "text", "text": json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))},
            ],
            metadata,
        )
    if output_format in {"datauri", "data_uri"} or args.get("asDataUri", False):
        return {
            "mimeType": "image/png",
            "dataUri": f"data:image/png;base64,{encoded}",
            **metadata,
        }
    if output_format != "base64":
        raise ValueError("format must be image, dataUri, or base64")
    return {
        "mimeType": "image/png",
        "base64": encoded,
        **metadata,
    }


def tool_get_active_window(_: dict[str, Any]) -> dict[str, Any]:
    return get_active_window()


def tool_list_windows(args: dict[str, Any]) -> dict[str, Any]:
    visible_only = bool(args.get("visibleOnly", True))
    include_untitled = bool(args.get("includeUntitled", False))
    limit = int(args.get("limit", 50))
    title_contains = str(args.get("titleContains", "")).casefold()
    windows = list_windows(visible_only, include_untitled, limit)
    if title_contains:
        windows = [item for item in windows if title_contains in item.get("title", "").casefold()]
    return {"windows": windows}


def tool_move_cursor(args: dict[str, Any]) -> dict[str, Any]:
    set_cursor(int(args["x"]), int(args["y"]))
    return get_cursor()


def tool_click(args: dict[str, Any]) -> dict[str, Any]:
    if "x" in args and "y" in args:
        set_cursor(int(args["x"]), int(args["y"]))
    click_button(args.get("button", "left"), bool(args.get("double", False)))
    return {"cursor": get_cursor(), "clicked": True}


def tool_drag(args: dict[str, Any]) -> dict[str, Any]:
    if "fromX" in args and "fromY" in args:
        set_cursor(int(args["fromX"]), int(args["fromY"]))
    drag_to_value(
        int(args["toX"]),
        int(args["toY"]),
        args.get("button", "left"),
        int(args.get("durationMs", 250)),
        int(args.get("steps", 20)),
    )
    return {"cursor": get_cursor(), "dragged": True}


def tool_scroll(args: dict[str, Any]) -> dict[str, Any]:
    if "x" in args and "y" in args:
        set_cursor(int(args["x"]), int(args["y"]))
    if "amount" not in args and "clicks" not in args:
        raise ValueError("scroll requires amount or clicks")
    amount = int(args.get("amount", args.get("clicks")))
    horizontal = bool(args.get("horizontal", False))
    flag = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    send_inputs([mouse_input(flag, amount * 120)])
    return {"cursor": get_cursor(), "scrolled": amount}


def tool_type_text(args: dict[str, Any]) -> dict[str, Any]:
    type_text_value(str(args.get("text", "")), int(args.get("intervalMs", 0)))
    return {"typed": len(str(args.get("text", "")))}


def tool_press_key(args: dict[str, Any]) -> dict[str, Any]:
    press_key_value(
        str(args["key"]),
        int(args.get("presses", 1)),
        int(args.get("intervalMs", 25)),
    )
    return {"pressed": args["key"]}


def tool_hotkey(args: dict[str, Any]) -> dict[str, Any]:
    keys = args.get("keys", [])
    if not isinstance(keys, list):
        raise ValueError("keys must be an array")
    hotkey_value([str(key) for key in keys])
    return {"hotkey": keys}


def tool_open_start_menu(_: dict[str, Any]) -> dict[str, Any]:
    # Ctrl+Esc is the legacy Start shortcut and works even when the Win key is intercepted.
    hotkey_value(["ctrl", "esc"])
    return {"opened": "start"}


def tool_wait(args: dict[str, Any]) -> dict[str, Any]:
    milliseconds = max(0, min(300000, int(args.get("milliseconds", 500))))
    time.sleep(milliseconds / 1000)
    return {"waitedMilliseconds": milliseconds}


ToolHandler = Callable[[dict[str, Any]], dict[str, Any]]


TOOLS: dict[str, tuple[str, dict[str, Any], ToolHandler]] = {
    "get_screen_info": (
        "Get virtual screen bounds and current cursor position.",
        {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        tool_get_screen_info,
    ),
    "get_cursor_position": (
        "Get the current cursor position in virtual-screen coordinates.",
        {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        tool_get_cursor_position,
    ),
    "screenshot": (
        "Capture the full virtual screen or a rectangular region as PNG. Returns MCP image content by default.",
        {
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "Left edge of the region to capture."},
                "y": {"type": "integer", "description": "Top edge of the region to capture."},
                "width": {"type": "integer", "description": "Region width in pixels."},
                "height": {"type": "integer", "description": "Region height in pixels."},
                "format": {
                    "type": "string",
                    "enum": ["image", "dataUri", "base64"],
                    "description": "Output encoding. Defaults to MCP image content.",
                    "default": "image",
                },
                "asDataUri": {
                    "type": "boolean",
                    "description": "Legacy alias for format=dataUri when format is omitted.",
                    "default": False,
                },
                "includeCursor": {
                    "type": "boolean",
                    "description": "Draw a high-contrast cursor marker into the screenshot. Defaults to true.",
                    "default": True,
                },
                "cursorSize": {
                    "type": "integer",
                    "description": "Cursor marker diameter in pixels, clamped to 8-96. Defaults to 28.",
                    "default": 28,
                },
            },
            "additionalProperties": False,
        },
        tool_screenshot,
    ),
    "get_active_window": (
        "Get the current foreground window title, class, process id, and bounds.",
        {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        tool_get_active_window,
    ),
    "list_windows": (
        "List top-level desktop windows with titles, classes, process ids, and bounds.",
        {
            "type": "object",
            "properties": {
                "visibleOnly": {"type": "boolean", "default": True},
                "includeUntitled": {"type": "boolean", "default": False},
                "titleContains": {"type": "string"},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
        tool_list_windows,
    ),
    "move_cursor": (
        "Move the cursor to absolute virtual-screen coordinates.",
        {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        tool_move_cursor,
    ),
    "click": (
        "Click at the current cursor position, or move to x/y and click.",
        {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {
                    "type": "string",
                    "enum": ["left", "right", "middle"],
                    "default": "left",
                },
                "double": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        tool_click,
    ),
    "drag": (
        "Drag from the current cursor position or fromX/fromY to toX/toY.",
        {
            "type": "object",
            "properties": {
                "fromX": {"type": "integer"},
                "fromY": {"type": "integer"},
                "toX": {"type": "integer"},
                "toY": {"type": "integer"},
                "button": {"type": "string", "enum": ["left"], "default": "left"},
                "durationMs": {"type": "integer", "default": 250},
                "steps": {"type": "integer", "default": 20},
            },
            "required": ["toX", "toY"],
            "additionalProperties": False,
        },
        tool_drag,
    ),
    "scroll": (
        "Scroll at the current cursor position, or move to x/y and scroll. Positive amount scrolls up; negative scrolls down.",
        {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "amount": {"type": "integer"},
                "clicks": {"type": "integer"},
                "horizontal": {"type": "boolean", "default": False},
            },
            "anyOf": [{"required": ["amount"]}, {"required": ["clicks"]}],
            "additionalProperties": False,
        },
        tool_scroll,
    ),
    "type_text": (
        "Type Unicode text into the focused control.",
        {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "intervalMs": {"type": "integer", "default": 0},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        tool_type_text,
    ),
    "press_key": (
        "Press a single key one or more times. Supports letters, digits, arrows, enter, tab, escape, delete, function keys, and common modifiers.",
        {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "presses": {"type": "integer", "default": 1},
                "intervalMs": {"type": "integer", "default": 25},
            },
            "required": ["key"],
            "additionalProperties": False,
        },
        tool_press_key,
    ),
    "hotkey": (
        "Press a key combination, e.g. ['ctrl', 'l'] or ['alt', 'tab'].",
        {
            "type": "object",
            "properties": {
                "keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                }
            },
            "required": ["keys"],
            "additionalProperties": False,
        },
        tool_hotkey,
    ),
    "open_start_menu": (
        "Open the Windows Start/Search menu using the reliable Ctrl+Esc shortcut.",
        {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        tool_open_start_menu,
    ),
    "wait": (
        "Wait for UI transitions or app work.",
        {
            "type": "object",
            "properties": {
                "milliseconds": {"type": "integer", "default": 500}
            },
            "additionalProperties": False,
        },
        tool_wait,
    ),
}


def tool_descriptions() -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "description": description,
            "inputSchema": schema,
        }
        for name, (description, schema, _) in TOOLS.items()
    ]


def write_message(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def success(request_id: Any, result: dict[str, Any]) -> None:
    write_message({"jsonrpc": "2.0", "id": request_id, "result": result})


def error(request_id: Any, code: int, message: str) -> None:
    write_message({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})


def handle_request(request: dict[str, Any]) -> None:
    method = request.get("method")
    request_id = request.get("id")
    params = request.get("params") or {}

    if method == "initialize":
        success(
            request_id,
            {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "windows-computer-use",
                    "version": "0.3.0",
                },
            },
        )
        return

    if method == "notifications/initialized":
        return

    if method == "tools/list":
        success(request_id, {"tools": tool_descriptions()})
        return

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name not in TOOLS:
            error(request_id, -32602, f"Unknown tool: {name}")
            return
        try:
            result = TOOLS[name][2](args)
            if "_mcpContent" in result:
                payload = {"content": result["_mcpContent"], "isError": False}
                if "_structuredContent" in result:
                    payload["structuredContent"] = result["_structuredContent"]
                success(request_id, payload)
            else:
                success(request_id, {"content": content_text(result), "isError": False})
        except Exception as exc:
            success(request_id, {"content": content_text(f"{type(exc).__name__}: {exc}"), "isError": True})
        return

    if request_id is not None:
        error(request_id, -32601, f"Method not found: {method}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            error(None, -32700, f"Parse error: {exc}")
            continue
        handle_request(request)


if __name__ == "__main__":
    main()
