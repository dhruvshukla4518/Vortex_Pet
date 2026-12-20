"""Win32 foreground window and idle-time inspection without keystroke logging."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import platform
from dataclasses import dataclass

import psutil


@dataclass(frozen=True, slots=True)
class ForegroundWindowInfo:
    """Snapshot of the currently focused desktop window."""

    process_name: str
    window_title: str
    pid: int | None
    idle_seconds: int


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def get_system_idle_seconds() -> int:
    """Return seconds since the last OS mouse/keyboard input event (no content captured)."""
    if platform.system() != "Windows":
        return 0
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0
        # GetTickCount is 32-bit unsigned wrapping matching dwTime
        now_ms = kernel32.GetTickCount() & 0xFFFFFFFF
        elapsed_ms = (now_ms - info.dwTime) & 0xFFFFFFFF
        return max(0, int(elapsed_ms // 1000))
    except Exception:
        return 0


def get_foreground_window_info() -> ForegroundWindowInfo:
    """Inspect active window process name and title via Win32 API (zero keylogging)."""
    idle_sec = get_system_idle_seconds()
    if platform.system() != "Windows":
        return ForegroundWindowInfo(
            process_name="unknown",
            window_title="",
            pid=None,
            idle_seconds=idle_sec,
        )
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ForegroundWindowInfo(
                process_name="desktop",
                window_title="Desktop",
                pid=None,
                idle_seconds=idle_sec,
            )
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()

        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc_name = "unknown"
        if pid.value:
            try:
                proc_name = psutil.Process(pid.value).name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                proc_name = "unknown"

        return ForegroundWindowInfo(
            process_name=proc_name,
            window_title=title,
            pid=int(pid.value) if pid.value else None,
            idle_seconds=idle_sec,
        )
    except Exception:
        return ForegroundWindowInfo(
            process_name="unknown",
            window_title="",
            pid=None,
            idle_seconds=idle_sec,
        )
