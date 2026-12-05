"""Runs SystemCommand actions (lock, launch, brightness) away from the pipeline thread.

The backends are injected so this is testable anywhere; ``windows_runner()`` wires the real
ones. Every argument is checked again here (defence in depth), whatever the bindings file said.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

from curzor.actions import SystemCommand
from curzor.commands import safe_launch_target

log = logging.getLogger(__name__)


def brightness_script(delta: int) -> str:
    """PowerShell for the built-in display: current brightness + delta, clamped 0..100 (WMI)."""
    d = int(delta)
    return (
        "$ErrorActionPreference='Stop';"
        "$b=(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1)"
        ".CurrentBrightness;"
        f"$n=[Math]::Max(0,[Math]::Min(100,[int]$b+({d})));"
        "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1 |"
        " Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=[uint32]1;Brightness=[byte]$n}"
        " | Out-Null"
    )


class SystemRunner:
    def __init__(self, lock: Callable[[], None], launch: Callable[[str], None],
                 brightness: Callable[[int], None]) -> None:
        self._lock, self._launch, self._brightness = lock, launch, brightness
        self._threads: list[threading.Thread] = []
        self._bright_busy = threading.Lock()

    def _bg(self, name: str, fn: Callable[[], None]) -> None:
        def run() -> None:
            try:
                fn()
            except Exception as exc:
                log.warning("%s failed: %s", name, exc)

        th = threading.Thread(target=run, name=f"curzor-{name}", daemon=True)
        self._threads = [t for t in self._threads if t.is_alive()] + [th]
        th.start()

    def run(self, cmd: SystemCommand) -> None:
        if cmd.name == "lock":
            try:
                self._lock()
            except Exception as exc:
                log.warning("lock failed: %s", exc)
        elif cmd.name == "launch":
            if not safe_launch_target(cmd.arg):
                log.warning("Refusing to launch %r", cmd.arg)
                return
            target = cmd.arg.strip()
            self._bg("launch", lambda: self._launch(target))
        elif cmd.name == "brightness":
            try:
                delta = max(-100, min(100, int(cmd.arg)))
            except ValueError:
                log.warning("Bad brightness step %r", cmd.arg)
                return
            if not self._bright_busy.acquire(blocking=False):
                return  # a change is still running; knob steps arrive faster than WMI answers

            def change() -> None:
                try:
                    self._brightness(delta)
                finally:
                    self._bright_busy.release()

            self._bg("brightness", change)
        else:
            log.warning("Unknown system command %r", cmd.name)

    def join(self, timeout: float) -> None:
        for th in list(self._threads):
            th.join(timeout)


def windows_runner() -> SystemRunner:  # pragma: no cover - needs Windows
    import ctypes
    import os
    import subprocess

    def lock() -> None:
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError(ctypes.get_last_error())

    def launch(target: str) -> None:
        os.startfile(target)  # type: ignore[attr-defined]  # ShellExecute "open"; never a shell command line

    def brightness(delta: int) -> None:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", brightness_script(delta)],
                           capture_output=True, text=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise OSError(f"this display has no WMI brightness control ({r.stderr.strip()[:200]})")

    return SystemRunner(lock, launch, brightness)
