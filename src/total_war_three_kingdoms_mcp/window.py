"""Client-area capture and short, single-use input leases for one foreground game."""

from __future__ import annotations

import ctypes
import io
import os
import secrets
import time
from dataclasses import dataclass

from PIL import Image

WINDOW_ERRORS = (RuntimeError, OSError, ValueError)
if os.name == "nt":
    import pywintypes

    WINDOW_ERRORS += (pywintypes.error,)


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    left: int
    top: int
    width: int
    height: int


@dataclass(frozen=True)
class Frame:
    target: Target
    token: str
    expires: float
    width: int
    height: int

    def point(self, x: int, y: int) -> tuple[int, int]:
        if (
            type(x) is not int
            or type(y) is not int
            or not (0 <= x < self.width and 0 <= y < self.height)
        ):
            raise ValueError("Point outside the last image. Use image pixels, origin at top left.")
        t = self.target
        return (
            t.left + (2 * x + 1) * t.width // (2 * self.width),
            t.top + (2 * y + 1) * t.height // (2 * self.height),
        )


class Controller:
    """Injectable backend. Every mutation must consume a fresh foreground snapshot."""

    def __init__(self, backend, commands, *, ttl=30, clock=time.monotonic):
        self.backend = backend
        self.commands = commands
        self.clock = clock
        self.ttl = ttl
        self.frame = None

    def capture(self):
        self.frame = None
        target = self.backend.target()
        image = self.backend.capture(target)
        if image.size != (target.width, target.height) or self.backend.target() != target:
            raise RuntimeError("Target changed during capture. Observe again.")
        image.thumbnail((1600, 1080), Image.Resampling.LANCZOS)
        if max(high - low for low, high in image.convert("RGB").getextrema()) < 4:
            raise RuntimeError("Blank game image. Try borderless windowed mode or --visible-capture.")
        data = io.BytesIO()
        image.convert("RGB").save(data, "JPEG", quality=90, subsampling=0)
        f = Frame(target, secrets.token_hex(12), self.clock() + self.ttl, *image.size)
        self.frame = f
        return {
            "frame_id": f.token,
            "width": f.width,
            "height": f.height,
            "expires_in_seconds": self.ttl,
            "coordinates": "image pixels from top left",
        }, data.getvalue()

    def _take(self, token):
        f, self.frame = self.frame, None
        if not f or not token or token != f.token or self.clock() >= f.expires:
            raise ValueError("Missing, expired or already used frame. Observe again.")
        if self.backend.target() != f.target:
            raise RuntimeError("The foreground game, process or window geometry changed.")
        return f

    def command(self, frame_id, name):
        if name not in self.commands:
            raise ValueError("Unknown command. Read capabilities first.")
        f = self._take(frame_id)
        for chord in self.commands[name]:
            self.backend.chord(f.target, chord)
        return {"sent": name, "verified": False, "next": "observe"}

    def click(self, frame_id, x, y, button):
        if button not in ("left", "right"):
            raise ValueError("Unsupported button.")
        f = self._take(frame_id)
        self.backend.pointer(f.target, f.point(x, y), button)
        return {"sent": "click", "verified": False, "next": "observe"}

    def drag(self, frame_id, x, y, end_x, end_y):
        f = self._take(frame_id)
        self.backend.pointer(f.target, f.point(x, y), "left", f.point(end_x, end_y))
        return {"sent": "drag", "verified": False, "next": "observe"}


def virtual_key(key):
    specials = {
        "ctrl": 17,
        "shift": 16,
        "space": 32,
        "esc": 27,
        "home": 36,
        "enter": 13,
        "tab": 9,
        ".": 190,
        ",": 188,
        "backspace": 8,
        "pause": 19,
        "left": 37,
        "up": 38,
        "right": 39,
        "down": 40,
    }
    if key in specials:
        return specials[key]
    if key in {f"f{i}" for i in range(1, 13)}:
        return 111 + int(key[1:])
    if len(key) == 1 and key.isascii() and key.isalnum():
        return ord(key.upper())
    raise ValueError("Unmapped key in profile")


class Windows:
    def __init__(self, exes, visible_capture=False):
        self.exes = {e.casefold() for e in exes}
        self.visible = visible_capture
        if os.name == "nt":
            import win32api
            import win32gui
            import win32process

            self.api, self.gui, self.proc = win32api, win32gui, win32process

    def target(self):
        if os.name != "nt":
            raise RuntimeError("Foreground control requires Windows.")
        # Per-monitor V2: use physical pixels even when monitors have mixed DPI.
        set_dpi = ctypes.windll.user32.SetThreadDpiAwarenessContext
        set_dpi.restype = ctypes.c_void_p
        if not set_dpi(ctypes.c_void_p(-4)):
            raise RuntimeError("Cannot establish physical-pixel DPI mode.")
        hwnd = self.gui.GetForegroundWindow()
        if not hwnd or self.gui.IsIconic(hwnd) or not self.gui.IsWindowVisible(hwnd):
            raise RuntimeError("Bring the game to the foreground first.")
        _, pid = self.proc.GetWindowThreadProcessId(hwnd)
        h = self.api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = ctypes.c_ulong(len(buf))
            if not ctypes.windll.kernel32.QueryFullProcessImageNameW(
                ctypes.c_void_p(int(h)), 0, buf, ctypes.byref(size)
            ):
                raise RuntimeError("Cannot verify foreground executable.")
        finally:
            h.Close()
        if os.path.basename(buf.value).casefold() not in self.exes:
            raise RuntimeError("Expected game is not in the foreground. No desktop fallback.")
        _, _, w, h = self.gui.GetClientRect(hwnd)
        if w < 320 or h < 200 or w * h > 34_000_000:
            raise RuntimeError("Unsupported window size.")
        return Target(hwnd, pid, *self.gui.ClientToScreen(hwnd, (0, 0)), w, h)

    def _check(self, t, point=None):
        if self.target() != t:
            raise RuntimeError("Game lost focus or moved. Action stopped.")
        # Stop on physical modifier keys and F12. Ignore keys we ourselves press
        # only while emitting the key-down part of an already validated chord.
        if any(self.api.GetAsyncKeyState(v) & 0x8000 for v in (16, 17, 18, 91, 92, 123)):
            raise RuntimeError("Modifier or F12 held. Action stopped.")
        if point is not None and self.gui.WindowFromPoint(point) != t.hwnd:
            raise RuntimeError("Game point obscured or outside the window.")

    def capture(self, t):
        if self.visible:
            # Explicit opt-in for games that render black via PrintWindow.
            self._check(t)
            for u in range(5):
                for v in range(5):
                    point = (t.left + u * (t.width - 1) // 4, t.top + v * (t.height - 1) // 4)
                    if self.gui.WindowFromPoint(point) != t.hwnd:
                        raise RuntimeError("Uncover the entire game window first.")
        # A top-down 32-bit DIB. Never copy pixels outside the client rectangle.
        import struct

        header = struct.pack("<IiiHHIIiiII", 40, t.width, -t.height, 1, 32, 0, 0, 0, 0, 0, 0)
        dib = ctypes.windll.gdi32.CreateDIBSection
        dib.restype = ctypes.c_void_p
        bits = ctypes.c_void_p()
        mem = self.gui.CreateCompatibleDC(0)
        try:
            bmp = dib(ctypes.c_void_p(mem), header, 0, ctypes.byref(bits), None, 0)
            if not bmp or not bits.value:
                raise RuntimeError("Cannot allocate a capture buffer.")
            try:
                old = self.gui.SelectObject(mem, bmp)
                try:
                    # PW_CLIENTONLY | PW_RENDERFULLCONTENT
                    if self.visible:
                        source = self.gui.GetDC(0)
                        try:
                            self._check(t)
                            if not ctypes.windll.gdi32.BitBlt(
                                ctypes.c_void_p(mem),
                                0,
                                0,
                                t.width,
                                t.height,
                                ctypes.c_void_p(source),
                                t.left,
                                t.top,
                                0x00CC0020,
                            ):
                                raise RuntimeError("Cannot capture the game rectangle.")
                        finally:
                            self.gui.ReleaseDC(0, source)
                    elif not ctypes.windll.user32.PrintWindow(
                        ctypes.c_void_p(t.hwnd), ctypes.c_void_p(mem), 3
                    ):
                        raise RuntimeError("Game rejected PrintWindow. Try --visible-capture.")
                    ctypes.windll.gdi32.GdiFlush()
                    raw = ctypes.string_at(bits, t.width * t.height * 4)
                    return Image.frombytes("RGB", (t.width, t.height), raw, "raw", "BGRX", 0, 1)
                finally:
                    self.gui.SelectObject(mem, old)
            finally:
                self.gui.DeleteObject(bmp)
        finally:
            self.gui.DeleteDC(mem)

    def chord(self, t, chord):
        keys = [virtual_key(k) for k in chord.split("+")]
        self._check(t)
        pressed = []
        try:
            for vk in keys:
                if self.gui.GetForegroundWindow() != t.hwnd:
                    raise RuntimeError("Game lost focus.")
                scan = self.api.MapVirtualKey(vk, 0)
                flags = 1 if vk in (36, 37, 38, 39, 40) else 0
                self.api.keybd_event(vk, scan, flags, 0)
                pressed.append((vk, scan, flags))
            time.sleep(0.045)
        finally:
            for vk, scan, flags in reversed(pressed):
                self.api.keybd_event(vk, scan, flags | 2, 0)
        time.sleep(0.08)

    def pointer(self, t, point, button, end=None):
        self._check(t, point)
        if end is not None:
            self._check(t, end)
        if any(self.api.GetAsyncKeyState(k) & 0x8000 for k in (1, 2)):
            raise RuntimeError("Release mouse buttons before dispatch.")
        self.api.SetCursorPos(point)
        time.sleep(0.04)
        self._check(t, point)
        if self.gui.GetCursorPos() != point:
            raise RuntimeError("Cursor did not reach the requested point.")
        down, up = (2, 4) if button == "left" else (8, 16)
        self.api.mouse_event(down, 0, 0, 0, 0)
        try:
            time.sleep(0.04)
            if end is not None:
                for i in range(1, 13):
                    p = tuple(a + (b - a) * i // 12 for a, b in zip(point, end))
                    self._check(t, p)
                    self.api.SetCursorPos(p)
                    time.sleep(0.018)
                    if self.gui.GetCursorPos() != p:
                        raise RuntimeError("Unexpected cursor movement. Drag interrupted.")
                self._check(t, end)
        finally:
            self.api.mouse_event(up, 0, 0, 0, 0)
