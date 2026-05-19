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
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
PS_SOLID = 0
NULL_BRUSH = 5
GDIPLUS_OK = 0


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


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class GDIPLUSSTARTUPINPUT(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", wintypes.BOOL),
        ("SuppressExternalCodecs", wintypes.BOOL),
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
user32.IsWindowEnabled.argtypes = (wintypes.HWND,)
user32.IsWindowEnabled.restype = wintypes.BOOL
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.EnumChildWindows.argtypes = (wintypes.HWND, WNDENUMPROC, wintypes.LPARAM)
user32.EnumChildWindows.restype = wintypes.BOOL
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.ShowWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.GetDlgCtrlID.argtypes = (wintypes.HWND,)
user32.GetDlgCtrlID.restype = ctypes.c_int

kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL

user32.GetDC.argtypes = (wintypes.HWND,)
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
user32.ReleaseDC.restype = ctypes.c_int


PNG_ENCODER_CLSID = GUID(
    0x557CF406,
    0x1A04,
    0x11D3,
    (ctypes.c_ubyte * 8)(0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E),
)

_gdi32: ctypes.WinDLL | None = None
_gdi32_ready = False
_gdiplus: ctypes.WinDLL | None = None
_gdiplus_ready = False
_gdiplus_token = ULONG_PTR()
_process_path_cache: dict[int, str | None] = {}
_element_cache: dict[str, dict[int, dict[str, Any]]] = {}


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


def colorref(red: int, green: int, blue: int) -> int:
    return red | (green << 8) | (blue << 16)


def init_gdi32() -> ctypes.WinDLL:
    global _gdi32, _gdi32_ready
    if _gdi32 is None:
        _gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    if not _gdi32_ready:
        _gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
        _gdi32.CreateCompatibleDC.restype = wintypes.HDC
        _gdi32.CreateCompatibleBitmap.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
        _gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
        _gdi32.SelectObject.argtypes = (wintypes.HDC, ctypes.c_void_p)
        _gdi32.SelectObject.restype = ctypes.c_void_p
        _gdi32.BitBlt.argtypes = (
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.DWORD,
        )
        _gdi32.BitBlt.restype = wintypes.BOOL
        _gdi32.DeleteDC.argtypes = (wintypes.HDC,)
        _gdi32.DeleteDC.restype = wintypes.BOOL
        _gdi32.DeleteObject.argtypes = (ctypes.c_void_p,)
        _gdi32.DeleteObject.restype = wintypes.BOOL
        _gdi32.CreatePen.argtypes = (ctypes.c_int, ctypes.c_int, wintypes.DWORD)
        _gdi32.CreatePen.restype = ctypes.c_void_p
        _gdi32.GetStockObject.argtypes = (ctypes.c_int,)
        _gdi32.GetStockObject.restype = ctypes.c_void_p
        _gdi32.Ellipse.argtypes = (
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        )
        _gdi32.Ellipse.restype = wintypes.BOOL
        _gdi32.MoveToEx.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
        _gdi32.MoveToEx.restype = wintypes.BOOL
        _gdi32.LineTo.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
        _gdi32.LineTo.restype = wintypes.BOOL
        _gdi32_ready = True
    return _gdi32


def init_gdiplus() -> ctypes.WinDLL:
    global _gdiplus, _gdiplus_ready, _gdiplus_token
    if _gdiplus is None:
        _gdiplus = ctypes.WinDLL("gdiplus", use_last_error=True)
    if not _gdiplus_ready:
        _gdiplus.GdiplusStartup.argtypes = (
            ctypes.POINTER(ULONG_PTR),
            ctypes.POINTER(GDIPLUSSTARTUPINPUT),
            ctypes.c_void_p,
        )
        _gdiplus.GdiplusStartup.restype = ctypes.c_uint32
        _gdiplus.GdipCreateBitmapFromHBITMAP.argtypes = (
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        )
        _gdiplus.GdipCreateBitmapFromHBITMAP.restype = ctypes.c_uint32
        _gdiplus.GdipSaveImageToFile.argtypes = (
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(GUID),
            ctypes.c_void_p,
        )
        _gdiplus.GdipSaveImageToFile.restype = ctypes.c_uint32
        _gdiplus.GdipDisposeImage.argtypes = (ctypes.c_void_p,)
        _gdiplus.GdipDisposeImage.restype = ctypes.c_uint32

        startup_input = GDIPLUSSTARTUPINPUT(1, None, False, False)
        token = ULONG_PTR()
        status = _gdiplus.GdiplusStartup(ctypes.byref(token), ctypes.byref(startup_input), None)
        if status != GDIPLUS_OK:
            raise RuntimeError(f"GdiplusStartup failed with status {status}")
        _gdiplus_token = token
        _gdiplus_ready = True
    return _gdiplus


def gdiplus_check(status: int, action: str) -> None:
    if status != GDIPLUS_OK:
        raise RuntimeError(f"{action} failed with GDI+ status {status}")


def bitmap_to_png_bytes(bitmap: ctypes.c_void_p) -> bytes:
    gdiplus = init_gdiplus()
    image = ctypes.c_void_p()
    gdiplus_check(gdiplus.GdipCreateBitmapFromHBITMAP(bitmap, None, ctypes.byref(image)), "GdipCreateBitmapFromHBITMAP")
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            output_path = tmp.name
        try:
            gdiplus_check(
                gdiplus.GdipSaveImageToFile(image, output_path, ctypes.byref(PNG_ENCODER_CLSID), None),
                "GdipSaveImageToFile",
            )
            with open(output_path, "rb") as handle:
                return handle.read()
        finally:
            try:
                os.remove(output_path)
            except OSError:
                pass
    finally:
        gdiplus.GdipDisposeImage(image)


def draw_cursor_pen(dc: wintypes.HDC, color: int, width: int, x: int, y: int, half: int) -> None:
    gdi32 = init_gdi32()
    pen = gdi32.CreatePen(PS_SOLID, width, color)
    fail_if_false(pen, "CreatePen")
    old_pen = gdi32.SelectObject(dc, pen)
    try:
        gdi32.Ellipse(dc, x - half, y - half, x + half, y + half)
        gdi32.MoveToEx(dc, x - half, y, None)
        gdi32.LineTo(dc, x + half, y)
        gdi32.MoveToEx(dc, x, y - half, None)
        gdi32.LineTo(dc, x, y + half)
    finally:
        if old_pen:
            gdi32.SelectObject(dc, old_pen)
        gdi32.DeleteObject(pen)


def draw_cursor_overlay(dc: wintypes.HDC, region: dict[str, int], cursor: dict[str, int], cursor_size: int) -> None:
    x = int(cursor["x"]) - int(region["x"])
    y = int(cursor["y"]) - int(region["y"])
    if x < 0 or y < 0 or x >= int(region["width"]) or y >= int(region["height"]):
        return

    gdi32 = init_gdi32()
    null_brush = gdi32.GetStockObject(NULL_BRUSH)
    old_brush = gdi32.SelectObject(dc, null_brush)
    half = max(4, min(48, int(cursor_size) // 2))
    try:
        draw_cursor_pen(dc, colorref(0, 0, 0), 5, x, y, half)
        draw_cursor_pen(dc, colorref(255, 255, 255), 3, x, y, half)
        draw_cursor_pen(dc, colorref(0, 120, 255), 2, x, y, half)
    finally:
        if old_brush:
            gdi32.SelectObject(dc, old_brush)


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


def process_path(pid: int) -> str | None:
    if pid in _process_path_cache:
        return _process_path_cache[pid]

    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        _process_path_cache[pid] = None
        return None
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            value = buffer.value
        else:
            value = None
        _process_path_cache[pid] = value
        return value
    finally:
        kernel32.CloseHandle(handle)


def process_name(pid: int) -> str | None:
    path = process_path(pid)
    if not path:
        return None
    return os.path.basename(path)


def normalize_hwnd(value: Any) -> wintypes.HWND:
    if isinstance(value, int):
        return wintypes.HWND(value)
    text = str(value).strip()
    if text.lower().startswith("0x"):
        return wintypes.HWND(int(text, 16))
    return wintypes.HWND(int(text))


def hwnd_int(hwnd: wintypes.HWND | int) -> int:
    value = getattr(hwnd, "value", hwnd)
    return int(value or 0)


def hwnd_to_hex(hwnd: wintypes.HWND | int) -> str:
    return hex(hwnd_int(hwnd))


def rect_is_useful(bounds: dict[str, int]) -> bool:
    return bounds["width"] > 0 and bounds["height"] > 0


def element_role(class_name: str) -> str:
    normalized = class_name.casefold()
    if "button" in normalized:
        return "button"
    if normalized in {"edit", "richedit20w", "richedit50w"} or "edit" in normalized:
        return "text_field"
    if "combobox" in normalized:
        return "combo_box"
    if "listview" in normalized or "listbox" in normalized:
        return "list"
    if "treeview" in normalized:
        return "tree"
    if "tab" in normalized:
        return "tab_group"
    if "toolbar" in normalized:
        return "toolbar"
    if normalized == "static":
        return "text"
    if "menu" in normalized:
        return "menu"
    return "control"


def element_actions(role: str) -> list[str]:
    actions = ["click"]
    if role in {"text_field", "combo_box"}:
        actions.extend(["set_value", "type_text"])
    if role in {"list", "tree", "toolbar", "tab_group"}:
        actions.append("scroll")
    return actions


def window_info(hwnd: wintypes.HWND) -> dict[str, Any]:
    rect = RECT()
    fail_if_false(user32.GetWindowRect(hwnd, ctypes.byref(rect)), "GetWindowRect")
    pid = wintypes.DWORD()
    thread_id = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    pid_value = int(pid.value)
    return {
        "hwnd": hwnd_to_hex(hwnd),
        "title": window_text(hwnd),
        "className": window_class_name(hwnd),
        "pid": pid_value,
        "processId": pid_value,
        "processName": process_name(pid_value),
        "processPath": process_path(pid_value),
        "threadId": int(thread_id),
        "visible": bool(user32.IsWindowVisible(hwnd)),
        "enabled": bool(user32.IsWindowEnabled(hwnd)),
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


def list_apps(visible_only: bool = True, limit: int = 50) -> list[dict[str, Any]]:
    grouped: dict[int, dict[str, Any]] = {}
    for window in list_windows(visible_only=visible_only, include_untitled=False, limit=200):
        pid = int(window.get("pid") or 0)
        if not pid:
            continue
        app = grouped.setdefault(
            pid,
            {
                "name": window.get("processName") or window.get("title") or f"pid:{pid}",
                "processId": pid,
                "pid": pid,
                "processName": window.get("processName"),
                "processPath": window.get("processPath"),
                "running": True,
                "windows": [],
            },
        )
        app["windows"].append(
            {
                "hwnd": window["hwnd"],
                "title": window.get("title", ""),
                "className": window.get("className", ""),
                "bounds": window.get("bounds"),
                "visible": window.get("visible", False),
            }
        )

    apps = list(grouped.values())
    apps.sort(key=lambda item: (str(item.get("name") or "").casefold(), int(item.get("pid") or 0)))
    return apps[: max(1, min(100, limit))]


def window_matches_query(window: dict[str, Any], query: str) -> bool:
    needle = query.casefold()
    process = str(window.get("processName") or "")
    process_stem = os.path.splitext(process)[0]
    haystacks = [
        str(window.get("title") or ""),
        str(window.get("className") or ""),
        process,
        process_stem,
        str(window.get("processPath") or ""),
    ]
    return any(needle in value.casefold() for value in haystacks if value)


def find_window(args: dict[str, Any], *, allow_active_default: bool = False) -> wintypes.HWND:
    if "hwnd" in args and args["hwnd"] not in (None, ""):
        return normalize_hwnd(args["hwnd"])

    if allow_active_default and not any(key in args for key in ("app", "pid", "processId", "titleContains")):
        hwnd = user32.GetForegroundWindow()
        if hwnd:
            return wintypes.HWND(hwnd)

    windows = list_windows(visible_only=True, include_untitled=True, limit=200)
    pid = args.get("pid", args.get("processId"))
    if pid not in (None, ""):
        target_pid = int(pid)
        windows = [window for window in windows if int(window.get("pid") or 0) == target_pid]

    title_contains = str(args.get("titleContains", "")).strip()
    if title_contains:
        needle = title_contains.casefold()
        windows = [window for window in windows if needle in str(window.get("title") or "").casefold()]

    app = str(args.get("app", "")).strip()
    if app:
        windows = [window for window in windows if window_matches_query(window, app)]

    if not windows:
        selector = {key: args.get(key) for key in ("app", "pid", "processId", "titleContains", "hwnd") if key in args}
        raise ValueError(f"No visible window matched {selector}")

    def score(window: dict[str, Any]) -> tuple[int, int]:
        title = str(window.get("title") or "")
        bounds = window.get("bounds") or {}
        area = int(bounds.get("width") or 0) * int(bounds.get("height") or 0)
        titled = 1 if title else 0
        return (titled, area)

    windows.sort(key=score, reverse=True)
    return normalize_hwnd(windows[0]["hwnd"])


def activate_window(hwnd: wintypes.HWND) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.1)
    user32.SetForegroundWindow(hwnd)


def clamp_region_to_virtual_screen(bounds: dict[str, int]) -> dict[str, int]:
    screen = get_virtual_screen()
    left = max(bounds["left"], screen["x"])
    top = max(bounds["top"], screen["y"])
    right = min(bounds["right"], screen["x"] + screen["width"])
    bottom = min(bounds["bottom"], screen["y"] + screen["height"])
    if right <= left or bottom <= top:
        return screen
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


def control_element(hwnd: wintypes.HWND, index: int) -> dict[str, Any]:
    rect = RECT()
    fail_if_false(user32.GetWindowRect(hwnd, ctypes.byref(rect)), "GetWindowRect")
    bounds = rect_to_dict(rect)
    class_name = window_class_name(hwnd)
    role = "window" if index == 0 else element_role(class_name)
    name = window_text(hwnd)
    center = {
        "x": bounds["left"] + max(0, bounds["width"]) // 2,
        "y": bounds["top"] + max(0, bounds["height"]) // 2,
    }
    return {
        "elementIndex": index,
        "element_index": index,
        "hwnd": hwnd_to_hex(hwnd),
        "name": name,
        "role": role,
        "className": class_name,
        "controlId": int(user32.GetDlgCtrlID(hwnd)),
        "enabled": bool(user32.IsWindowEnabled(hwnd)),
        "visible": bool(user32.IsWindowVisible(hwnd)),
        "bounds": bounds,
        "center": center,
        "actions": element_actions(role),
    }


def enumerate_window_elements(
    root_hwnd: wintypes.HWND,
    *,
    max_elements: int = 100,
    include_invisible: bool = False,
    include_empty: bool = False,
) -> list[dict[str, Any]]:
    max_elements = max(1, min(500, max_elements))
    elements: list[dict[str, Any]] = []

    def maybe_add(hwnd: wintypes.HWND) -> None:
        if len(elements) >= max_elements:
            return
        if not include_invisible and not user32.IsWindowVisible(hwnd):
            return
        try:
            candidate = control_element(hwnd, len(elements))
        except RuntimeError:
            return
        if not rect_is_useful(candidate["bounds"]):
            return
        if not include_empty and candidate["elementIndex"] != 0 and not candidate["name"]:
            class_name = str(candidate.get("className") or "").casefold()
            if not any(token in class_name for token in ("button", "edit", "combo", "list", "tree", "tab", "toolbar")):
                return
        elements.append(candidate)

    maybe_add(root_hwnd)

    @WNDENUMPROC
    def callback(hwnd: wintypes.HWND, _data: wintypes.LPARAM) -> bool:
        maybe_add(hwnd)
        return len(elements) < max_elements

    user32.EnumChildWindows(root_hwnd, callback, 0)
    _element_cache[hwnd_to_hex(root_hwnd)] = {int(item["elementIndex"]): item for item in elements}
    return elements


def get_window_state(
    args: dict[str, Any],
    *,
    include_screenshot: bool = True,
    cache_elements: bool = True,
) -> dict[str, Any]:
    hwnd = find_window(args, allow_active_default=True)
    if bool(args.get("activate", False)):
        activate_window(hwnd)
        time.sleep(0.1)

    window = window_info(hwnd)
    elements = enumerate_window_elements(
        hwnd,
        max_elements=int(args.get("maxElements", 100)),
        include_invisible=bool(args.get("includeInvisible", False)),
        include_empty=bool(args.get("includeEmpty", False)),
    )
    if not cache_elements:
        _element_cache.pop(window["hwnd"], None)

    state: dict[str, Any] = {
        "window": window,
        "app": {
            "name": window.get("processName") or window.get("title"),
            "processName": window.get("processName"),
            "processPath": window.get("processPath"),
            "processId": window.get("pid"),
            "pid": window.get("pid"),
        },
        "elements": elements,
        "elementCount": len(elements),
        "cursor": get_cursor(),
    }
    if include_screenshot:
        region = clamp_region_to_virtual_screen(window["bounds"])
        state["screenshot"] = {
            "mimeType": "image/png",
            "region": region,
            "cursorOverlay": bool(args.get("includeCursor", True)),
        }
    return state


def format_element_line(element: dict[str, Any]) -> str:
    name = str(element.get("name") or "").replace("\n", " ").strip()
    if len(name) > 120:
        name = name[:117] + "..."
    bounds = element.get("bounds") or {}
    center = element.get("center") or {}
    label = f' "{name}"' if name else ""
    return (
        f"[{element['elementIndex']}] {element.get('role', 'control')}{label} "
        f"class={element.get('className') or ''} "
        f"center=({center.get('x')},{center.get('y')}) "
        f"bounds=({bounds.get('left')},{bounds.get('top')},{bounds.get('width')}x{bounds.get('height')})"
    )


def format_app_state_text(state: dict[str, Any]) -> str:
    window = state["window"]
    lines = [
        "Windows app state",
        f"Window: {window.get('title') or '(untitled)'}",
        f"Process: {window.get('processName') or 'unknown'} pid={window.get('pid')} hwnd={window.get('hwnd')}",
        f"Class: {window.get('className') or 'unknown'}",
        "Elements:",
    ]
    lines.extend(format_element_line(element) for element in state.get("elements", []))
    return "\n".join(lines)


def resolve_element(args: dict[str, Any]) -> tuple[wintypes.HWND, dict[str, Any]]:
    if "elementIndex" not in args and "element_index" not in args:
        raise ValueError("elementIndex is required for element-targeted actions")
    index = int(args.get("elementIndex", args.get("element_index")))
    root_hwnd = find_window(args, allow_active_default=True)
    root_key = hwnd_to_hex(root_hwnd)
    cached = _element_cache.get(root_key, {})
    if index not in cached:
        elements = enumerate_window_elements(
            root_hwnd,
            max_elements=int(args.get("maxElements", 100)),
            include_invisible=bool(args.get("includeInvisible", False)),
            include_empty=bool(args.get("includeEmpty", False)),
        )
        cached = {int(item["elementIndex"]): item for item in elements}
    if index not in cached:
        raise ValueError(f"elementIndex {index} was not found for window {root_key}")
    return root_hwnd, cached[index]


def move_to_element(element: dict[str, Any]) -> None:
    center = element.get("center") or {}
    set_cursor(int(center["x"]), int(center["y"]))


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
    left = int(region["x"])
    top = int(region["y"])
    width = int(region["width"])
    height = int(region["height"])
    cursor_size = max(8, min(96, int(cursor_size)))

    gdi32 = init_gdi32()
    screen_dc = user32.GetDC(None)
    fail_if_false(screen_dc, "GetDC")
    mem_dc = None
    bitmap = None
    old_bitmap = None
    try:
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        fail_if_false(mem_dc, "CreateCompatibleDC")

        bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
        fail_if_false(bitmap, "CreateCompatibleBitmap")

        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)
        fail_if_false(old_bitmap, "SelectObject")

        if not gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, left, top, SRCCOPY | CAPTUREBLT):
            fail_if_false(
                gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, left, top, SRCCOPY),
                "BitBlt",
            )

        if cursor is not None:
            draw_cursor_overlay(mem_dc, region, cursor, cursor_size)

        fail_if_false(gdi32.SelectObject(mem_dc, old_bitmap), "SelectObject")
        old_bitmap = None
        return bitmap_to_png_bytes(bitmap)
    finally:
        if old_bitmap and mem_dc:
            gdi32.SelectObject(mem_dc, old_bitmap)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if mem_dc:
            gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)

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


def tool_list_apps(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "apps": list_apps(
            visible_only=bool(args.get("visibleOnly", True)),
            limit=int(args.get("limit", 50)),
        ),
        "activeWindow": get_active_window(),
    }


def tool_get_app_state(args: dict[str, Any]) -> dict[str, Any]:
    include_screenshot = bool(args.get("includeScreenshot", True))
    include_cursor = bool(args.get("includeCursor", True))
    cursor_size = max(8, min(96, int(args.get("cursorSize", 28))))
    state = get_window_state(args, include_screenshot=include_screenshot)
    content: list[dict[str, Any]] = [{"type": "text", "text": format_app_state_text(state)}]

    if include_screenshot:
        region = state["screenshot"]["region"]
        cursor = get_cursor()
        cursor_visible = (
            include_cursor
            and region["x"] <= cursor["x"] < region["x"] + region["width"]
            and region["y"] <= cursor["y"] < region["y"] + region["height"]
        )
        png = capture_screenshot_png(region, cursor if include_cursor else None, cursor_size)
        encoded = base64.b64encode(png).decode("ascii")
        state["screenshot"].update(
            {
                "bytes": len(png),
                "cursor": cursor,
                "cursorOverlay": include_cursor,
                "cursorOverlayVisible": cursor_visible,
                "cursorOverlaySize": cursor_size if include_cursor else 0,
            }
        )
        content.append({"type": "image", "data": encoded, "mimeType": "image/png"})

    return content_result(content, state)


def tool_focus_app(args: dict[str, Any]) -> dict[str, Any]:
    hwnd = find_window(args, allow_active_default=False)
    activate_window(hwnd)
    time.sleep(max(0, min(2000, int(args.get("waitMs", 100)))) / 1000)
    return {"focused": True, "window": window_info(hwnd), "activeWindow": get_active_window()}


def tool_move_cursor(args: dict[str, Any]) -> dict[str, Any]:
    set_cursor(int(args["x"]), int(args["y"]))
    return get_cursor()


def tool_click(args: dict[str, Any]) -> dict[str, Any]:
    target: dict[str, Any] | None = None
    if "elementIndex" in args or "element_index" in args:
        root_hwnd, target = resolve_element(args)
        activate_window(root_hwnd)
        move_to_element(target)
    elif "x" in args and "y" in args:
        set_cursor(int(args["x"]), int(args["y"]))
    click_button(args.get("button", "left"), bool(args.get("double", False)))
    return {"cursor": get_cursor(), "clicked": True, "element": target}


def tool_perform_secondary_action(args: dict[str, Any]) -> dict[str, Any]:
    target: dict[str, Any] | None = None
    if "elementIndex" in args or "element_index" in args:
        root_hwnd, target = resolve_element(args)
        activate_window(root_hwnd)
        move_to_element(target)
    elif "x" in args and "y" in args:
        set_cursor(int(args["x"]), int(args["y"]))
    click_button("right", False)
    return {"cursor": get_cursor(), "secondaryAction": True, "element": target}


def tool_drag(args: dict[str, Any]) -> dict[str, Any]:
    drag_args = dict(args)
    if "fromElementIndex" in drag_args:
        from_args = dict(args)
        from_args["elementIndex"] = from_args.pop("fromElementIndex")
        root_hwnd, element = resolve_element(from_args)
        activate_window(root_hwnd)
        move_to_element(element)
    elif "fromX" in args and "fromY" in args:
        set_cursor(int(args["fromX"]), int(args["fromY"]))

    if "toElementIndex" in drag_args:
        to_args = dict(args)
        to_args["elementIndex"] = to_args.pop("toElementIndex")
        root_hwnd, element = resolve_element(to_args)
        activate_window(root_hwnd)
        center = element["center"]
        drag_args["toX"] = center["x"]
        drag_args["toY"] = center["y"]
    if "toX" not in drag_args or "toY" not in drag_args:
        raise ValueError("drag requires toX/toY or toElementIndex")
    drag_to_value(
        int(drag_args["toX"]),
        int(drag_args["toY"]),
        args.get("button", "left"),
        int(args.get("durationMs", 250)),
        int(args.get("steps", 20)),
    )
    return {"cursor": get_cursor(), "dragged": True}


def tool_scroll(args: dict[str, Any]) -> dict[str, Any]:
    target: dict[str, Any] | None = None
    if "elementIndex" in args or "element_index" in args:
        root_hwnd, target = resolve_element(args)
        activate_window(root_hwnd)
        move_to_element(target)
    elif "x" in args and "y" in args:
        set_cursor(int(args["x"]), int(args["y"]))
    if "amount" not in args and "clicks" not in args:
        raise ValueError("scroll requires amount or clicks")
    amount = int(args.get("amount", args.get("clicks")))
    horizontal = bool(args.get("horizontal", False))
    flag = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    send_inputs([mouse_input(flag, amount * 120)])
    return {"cursor": get_cursor(), "scrolled": amount, "element": target}


def tool_type_text(args: dict[str, Any]) -> dict[str, Any]:
    target: dict[str, Any] | None = None
    if "elementIndex" in args or "element_index" in args:
        root_hwnd, target = resolve_element(args)
        activate_window(root_hwnd)
        move_to_element(target)
        click_button("left", False)
    elif any(key in args for key in ("app", "hwnd", "pid", "processId", "titleContains")):
        activate_window(find_window(args, allow_active_default=True))
    type_text_value(str(args.get("text", "")), int(args.get("intervalMs", 0)))
    return {"typed": len(str(args.get("text", ""))), "element": target}


def tool_set_value(args: dict[str, Any]) -> dict[str, Any]:
    target: dict[str, Any] | None = None
    if "elementIndex" in args or "element_index" in args:
        root_hwnd, target = resolve_element(args)
        activate_window(root_hwnd)
        move_to_element(target)
        click_button("left", False)
    elif any(key in args for key in ("app", "hwnd", "pid", "processId", "titleContains")):
        activate_window(find_window(args, allow_active_default=True))
    if bool(args.get("clear", True)):
        hotkey_value(["ctrl", "a"])
    type_text_value(str(args.get("text", "")), int(args.get("intervalMs", 0)))
    return {"set": len(str(args.get("text", ""))), "element": target}


def tool_press_key(args: dict[str, Any]) -> dict[str, Any]:
    if any(key in args for key in ("app", "hwnd", "pid", "processId", "titleContains")):
        activate_window(find_window(args, allow_active_default=True))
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
    if any(key in args for key in ("app", "hwnd", "pid", "processId", "titleContains")):
        activate_window(find_window(args, allow_active_default=True))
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


APP_SELECTOR_PROPERTIES: dict[str, Any] = {
    "app": {
        "type": "string",
        "description": "Window/app selector matched against title, class, process name, or executable path.",
    },
    "hwnd": {"type": "string", "description": "Top-level window handle, e.g. 0x123456."},
    "pid": {"type": "integer", "description": "Process id. Alias: processId."},
    "processId": {"type": "integer", "description": "Process id. Alias: pid."},
    "titleContains": {"type": "string", "description": "Substring matched against the window title."},
}

ELEMENT_SELECTOR_PROPERTIES: dict[str, Any] = {
    **APP_SELECTOR_PROPERTIES,
    "elementIndex": {
        "type": "integer",
        "description": "Element index from get_app_state. Alias: element_index.",
    },
    "element_index": {
        "type": "integer",
        "description": "Element index from get_app_state. Alias: elementIndex.",
    },
}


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
    "list_apps": (
        "List running visible desktop apps grouped by process, with their top-level windows.",
        {
            "type": "object",
            "properties": {
                "visibleOnly": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "default": 50},
            },
            "additionalProperties": False,
        },
        tool_list_apps,
    ),
    "get_app_state": (
        "Get an app/window state snapshot: window metadata, indexed child controls, and a window screenshot.",
        {
            "type": "object",
            "properties": {
                **APP_SELECTOR_PROPERTIES,
                "activate": {
                    "type": "boolean",
                    "description": "Bring the matched window to the foreground before capturing state.",
                    "default": False,
                },
                "includeScreenshot": {"type": "boolean", "default": True},
                "includeCursor": {"type": "boolean", "default": True},
                "cursorSize": {"type": "integer", "default": 28},
                "maxElements": {
                    "type": "integer",
                    "description": "Maximum indexed controls to return, clamped to 1-500.",
                    "default": 100,
                },
                "includeInvisible": {"type": "boolean", "default": False},
                "includeEmpty": {
                    "type": "boolean",
                    "description": "Include unnamed child controls that are normally hidden from the compact element list.",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
        tool_get_app_state,
    ),
    "focus_app": (
        "Bring a matched app/window to the foreground.",
        {
            "type": "object",
            "properties": {
                **APP_SELECTOR_PROPERTIES,
                "waitMs": {"type": "integer", "default": 100},
            },
            "additionalProperties": False,
        },
        tool_focus_app,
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
        "Click at the current cursor, x/y, or an elementIndex from get_app_state.",
        {
            "type": "object",
            "properties": {
                **ELEMENT_SELECTOR_PROPERTIES,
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
    "perform_secondary_action": (
        "Right-click at the current cursor, x/y, or an elementIndex from get_app_state.",
        {
            "type": "object",
            "properties": {
                **ELEMENT_SELECTOR_PROPERTIES,
                "x": {"type": "integer"},
                "y": {"type": "integer"},
            },
            "additionalProperties": False,
        },
        tool_perform_secondary_action,
    ),
    "drag": (
        "Drag from the current cursor, fromX/fromY, or fromElementIndex to toX/toY or toElementIndex.",
        {
            "type": "object",
            "properties": {
                **APP_SELECTOR_PROPERTIES,
                "fromX": {"type": "integer"},
                "fromY": {"type": "integer"},
                "toX": {"type": "integer"},
                "toY": {"type": "integer"},
                "fromElementIndex": {"type": "integer"},
                "toElementIndex": {"type": "integer"},
                "button": {"type": "string", "enum": ["left"], "default": "left"},
                "durationMs": {"type": "integer", "default": 250},
                "steps": {"type": "integer", "default": 20},
            },
            "additionalProperties": False,
        },
        tool_drag,
    ),
    "scroll": (
        "Scroll at the current cursor, x/y, or an elementIndex from get_app_state. Positive amount scrolls up; negative scrolls down.",
        {
            "type": "object",
            "properties": {
                **ELEMENT_SELECTOR_PROPERTIES,
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "amount": {"type": "integer"},
                "clicks": {"type": "integer"},
                "horizontal": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        tool_scroll,
    ),
    "type_text": (
        "Type Unicode text into the focused control or an elementIndex from get_app_state.",
        {
            "type": "object",
            "properties": {
                **ELEMENT_SELECTOR_PROPERTIES,
                "text": {"type": "string"},
                "intervalMs": {"type": "integer", "default": 0},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        tool_type_text,
    ),
    "set_value": (
        "Click/focus a target control, optionally clear it, and type a replacement value.",
        {
            "type": "object",
            "properties": {
                **ELEMENT_SELECTOR_PROPERTIES,
                "text": {"type": "string"},
                "clear": {"type": "boolean", "default": True},
                "intervalMs": {"type": "integer", "default": 0},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        tool_set_value,
    ),
    "press_key": (
        "Press a single key one or more times. Supports letters, digits, arrows, enter, tab, escape, delete, function keys, and common modifiers.",
        {
            "type": "object",
            "properties": {
                **APP_SELECTOR_PROPERTIES,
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
                **APP_SELECTOR_PROPERTIES,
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
                    "version": "0.5.0",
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
