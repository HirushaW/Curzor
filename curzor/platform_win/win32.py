"""Windows integration through ctypes: SendInput, screen metrics, DPI, hotkey, single instance.

All structures use fixed-width integer types (not ctypes.wintypes.LONG, which is 8 bytes
on 64-bit Linux), so their layout can be checked on any OS: sizeof(INPUT) must be 40 on
64-bit Windows and 28 on 32-bit Windows, which the tests assert.

Microsoft documentation used (SendInput, MOUSEINPUT, GetSystemMetrics, RegisterHotKey,
SetProcessDpiAwarenessContext, CreateMutexW):
* MOUSEEVENTF_ABSOLUTE: dx/dy are normalised 0..65535; with MOUSEEVENTF_VIRTUALDESK they
  map onto the entire virtual desktop (all monitors).
* Wheel: mouseData holds the signed amount; WHEEL_DELTA = 120 per notch.
* SendInput is blocked by UIPI for higher-integrity (elevated) windows; it returns 0 and
  GetLastError does not say why.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Callable, Sequence

from curzor.actions import Action, Button, ButtonDown, ButtonUp, Click, MoveTo, Scroll
from curzor.cursor.mapper import Rect

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

# ----------------------------------------------------------------- constants
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000

ERROR_ALREADY_EXISTS = 183

# DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 is the pseudo-handle (DPI_AWARENESS_CONTEXT)-4
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4

_BUTTON_FLAGS = {
    Button.LEFT: (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    Button.RIGHT: (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    Button.MIDDLE: (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

# ----------------------------------------------------------------- structures
LONG = ctypes.c_int32
DWORD = ctypes.c_uint32
WORD = ctypes.c_uint16
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", LONG),
        ("dy", LONG),
        ("mouseData", DWORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", WORD),
        ("wScan", WORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", DWORD), ("wParamL", WORD), ("wParamH", WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", DWORD), ("u", _INPUTUNION)]


class POINT(ctypes.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


# ------------------------------------------------------------- pure helpers
def to_absolute(x: int, y: int, screen: Rect) -> tuple[int, int]:
    """Virtual-desktop pixel -> SendInput normalised 0..65535 coordinates.

    Uses ceil(p * 65536 / size), which lands exactly on pixel p if Windows maps back with
    floor(n * size / 65536), and is within one pixel under any other linear mapping. The
    Windows CI test measures the real round-trip error.
    """
    px = min(max(x - screen.left, 0), screen.width - 1)
    py = min(max(y - screen.top, 0), screen.height - 1)
    nx = -((-px * 65536) // screen.width)
    ny = -((-py * 65536) // screen.height)
    return min(nx, 65535), min(ny, 65535)


def mouse_input(dx: int = 0, dy: int = 0, data: int = 0, flags: int = 0) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dx = dx
    inp.mi.dy = dy
    inp.mi.mouseData = data & 0xFFFFFFFF  # signed wheel amount stored in a DWORD
    inp.mi.dwFlags = flags
    inp.mi.time = 0
    inp.mi.dwExtraInfo = 0
    return inp


def build_inputs(actions: Sequence[Action], screen: Rect) -> list[INPUT]:
    """Translate actions into INPUT structures (pure; testable on any OS)."""
    out: list[INPUT] = []
    for a in actions:
        if isinstance(a, MoveTo):
            nx, ny = to_absolute(a.x, a.y, screen)
            out.append(mouse_input(nx, ny, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK))
        elif isinstance(a, ButtonDown):
            out.append(mouse_input(flags=_BUTTON_FLAGS[a.button][0]))
        elif isinstance(a, ButtonUp):
            out.append(mouse_input(flags=_BUTTON_FLAGS[a.button][1]))
        elif isinstance(a, Click):
            down, up = _BUTTON_FLAGS[a.button]
            out.append(mouse_input(flags=down))
            out.append(mouse_input(flags=up))
        elif isinstance(a, Scroll):
            if a.vertical:
                out.append(mouse_input(data=a.vertical, flags=MOUSEEVENTF_WHEEL))
            if a.horizontal:
                out.append(mouse_input(data=a.horizontal, flags=MOUSEEVENTF_HWHEEL))
        else:  # pragma: no cover - exhaustive over Action
            raise TypeError(f"unknown action {a!r}")
    return out


# ---------------------------------------------------------- Windows bindings
if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    _user32.SendInput.restype = wintypes.UINT
    _user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
    _user32.GetCursorPos.restype = wintypes.BOOL
    _user32.GetDoubleClickTime.argtypes = ()
    _user32.GetDoubleClickTime.restype = wintypes.UINT
    _user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
    _user32.RegisterHotKey.restype = wintypes.BOOL
    _user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
    _user32.UnregisterHotKey.restype = wintypes.BOOL
    _user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
    _user32.GetMessageW.restype = wintypes.BOOL
    _user32.PeekMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                                     wintypes.UINT)
    _user32.PeekMessageW.restype = wintypes.BOOL
    _user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    _user32.PostThreadMessageW.restype = wintypes.BOOL
    _kernel32.GetCurrentThreadId.argtypes = ()
    _kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    _kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.CloseHandle.restype = wintypes.BOOL


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise OSError("This function needs Windows")


def virtual_screen() -> Rect:
    """The bounding rectangle of all monitors, in physical pixels (process must be DPI aware)."""
    _require_windows()
    g = _user32.GetSystemMetrics
    return Rect(g(SM_XVIRTUALSCREEN), g(SM_YVIRTUALSCREEN), max(1, g(SM_CXVIRTUALSCREEN)),
                max(1, g(SM_CYVIRTUALSCREEN)))


def cursor_position() -> tuple[int, int] | None:
    _require_windows()
    pt = POINT()
    if not _user32.GetCursorPos(ctypes.byref(pt)):
        return None
    return pt.x, pt.y


def double_click_time_ms() -> int:
    _require_windows()
    return int(_user32.GetDoubleClickTime())


def enable_per_monitor_dpi_awareness() -> str:
    """Make screen metrics and coordinates physical pixels on mixed-DPI setups.

    Qt 6 already sets Per-Monitor v2 awareness when the QApplication is created; calling
    this before Qt is harmless (Qt then logs that the awareness was already set). Returns
    which API succeeded, for the log.
    """
    if not IS_WINDOWS:
        return "not-windows"
    try:
        fn = _user32.SetProcessDpiAwarenessContext
        fn.argtypes = (ctypes.c_void_p,)
        fn.restype = ctypes.c_int
        ctypes.set_last_error(0)
        if fn(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
            return "per-monitor-v2"
        # ERROR_ACCESS_DENIED (5): awareness already set (by a manifest or earlier call).
        if ctypes.get_last_error() == 5:
            return "already-set"
    except AttributeError:
        pass
    try:
        shcore = ctypes.WinDLL("shcore")
        if shcore.SetProcessDpiAwareness(2) == 0:  # PROCESS_PER_MONITOR_DPI_AWARE
            return "per-monitor"
    except (OSError, AttributeError):
        pass
    try:
        if _user32.SetProcessDPIAware():
            return "system"
    except AttributeError:
        pass
    return "unaware"


class SendInputSink:
    """Performs actions with SendInput. Logs (once) when input is being blocked."""

    def __init__(self, screen: Callable[[], Rect] = virtual_screen) -> None:
        _require_windows()
        self._screen = screen
        self._warned_blocked = False

    def send(self, actions: Sequence[Action]) -> None:
        inputs = build_inputs(actions, self._screen())
        if not inputs:
            return
        arr = (INPUT * len(inputs))(*inputs)
        sent = _user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        if sent != len(inputs) and not self._warned_blocked:
            self._warned_blocked = True
            log.warning(
                "SendInput inserted %d of %d events (error %d). Input into windows running as "
                "administrator is blocked by Windows (UIPI).", sent, len(inputs), ctypes.get_last_error())
        elif sent == len(inputs):
            self._warned_blocked = False


class HotkeyThread(threading.Thread):
    """Registers a global hotkey and calls ``callback`` (on this thread) when it is pressed."""

    def __init__(self, modifiers: int, vk: int, callback: Callable[[], None], hotkey_id: int = 1) -> None:
        super().__init__(name="curzor-hotkey", daemon=True)
        _require_windows()
        self.modifiers = modifiers | MOD_NOREPEAT
        self.vk = vk
        self.callback = callback
        self.hotkey_id = hotkey_id
        self._ready = threading.Event()
        self._thread_id: int | None = None
        self.registered = False

    def run(self) -> None:
        msg = wintypes.MSG()
        self._thread_id = _kernel32.GetCurrentThreadId()
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)  # create the message queue
        self.registered = bool(_user32.RegisterHotKey(None, self.hotkey_id, self.modifiers, self.vk))
        if not self.registered:
            log.warning("Could not register the global hotkey (error %d); another app may be using it.",
                        ctypes.get_last_error())
        self._ready.set()
        try:
            while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                    try:
                        self.callback()
                    except Exception:
                        log.exception("hotkey callback failed")
        finally:
            if self.registered:
                _user32.UnregisterHotKey(None, self.hotkey_id)

    def start(self) -> None:
        super().start()
        self._ready.wait(timeout=5)

    def stop(self) -> None:
        if self._thread_id is not None:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self.join(timeout=2)


class SingleInstance:
    """Named mutex: a second copy of Curzor must not drive the mouse at the same time."""

    def __init__(self, name: str = "Local\\Curzor-SingleInstance") -> None:
        self.handle = None
        self.already_running = False
        if not IS_WINDOWS:
            return
        ctypes.set_last_error(0)
        self.handle = _kernel32.CreateMutexW(None, False, name)
        self.already_running = ctypes.get_last_error() == ERROR_ALREADY_EXISTS

    def release(self) -> None:
        if self.handle:
            _kernel32.CloseHandle(self.handle)
            self.handle = None
