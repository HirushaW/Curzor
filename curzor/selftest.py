"""`Curzor.exe --self-test`: prove a build works without a person in front of it.

Checks the bundled model (size + SHA-256), loads it in MediaPipe and runs a detection,
checks the Windows input structures and screen metrics, the settings file round-trip, that
the Qt libraries load, and optionally the camera. Results are written as JSON to a file
(the windowed .exe has no console) and to stdout when there is one. Exit code 0 = pass.
"""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable


def run_self_test(out_path: Path | None, require_camera: bool = False) -> int:
    from curzor import __version__

    results: dict[str, Any] = {"version": __version__, "python": sys.version.split()[0],
                               "platform": platform.platform(), "frozen": bool(getattr(sys, "frozen", False)),
                               "checks": {}}
    ok_all = True

    def check(name: str, fn: Callable[[], Any], required: bool = True) -> None:
        nonlocal ok_all
        t = time.perf_counter()
        try:
            detail = fn()
            results["checks"][name] = {"ok": True, "detail": detail, "ms": round((time.perf_counter() - t) * 1000)}
        except Exception as exc:
            results["checks"][name] = {"ok": False, "required": required, "error": f"{type(exc).__name__}: {exc}",
                                       "trace": traceback.format_exc(limit=5)}
            if required:
                ok_all = False

    from curzor import paths

    def model() -> str:
        problem = paths.verify_model(paths.model_path())
        if problem:
            raise RuntimeError(problem)
        return str(paths.model_path())

    def tracker() -> dict:
        import numpy as np

        from curzor.tracker import HandTracker

        with HandTracker(paths.model_path(), num_hands=2) as tr:
            blank = np.zeros((480, 640, 3), dtype=np.uint8)
            t = time.perf_counter()
            hands = tr.detect(blank, 0)
            hands2 = tr.detect(blank, 0)  # repeated timestamp must be handled
            ms = (time.perf_counter() - t) * 1000 / 2
        if hands or hands2:
            raise RuntimeError("found a hand in a black image")
        return {"ms_per_frame_blank": round(ms, 1)}

    def win_input() -> dict:
        import ctypes

        from curzor.platform_win import win32

        if sys.platform != "win32":
            return {"skipped": "not Windows"}
        size = ctypes.sizeof(win32.INPUT)
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        if size != expected:
            raise RuntimeError(f"sizeof(INPUT)={size}, expected {expected}")
        dpi = win32.enable_per_monitor_dpi_awareness()
        r = win32.virtual_screen()
        return {"sizeof_INPUT": size, "dpi": dpi, "virtual_screen": [r.left, r.top, r.width, r.height],
                "double_click_ms": win32.double_click_time_ms()}

    def settings_roundtrip() -> str:
        from curzor.config import Settings, load_settings, save_settings

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            s = Settings().with_value("cursor", "gain", 2.0)
            save_settings(s, p)
            if load_settings(p) != s:
                raise RuntimeError("settings did not round-trip")
        return "ok"

    def qt() -> str:
        from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401

        return QtCore.qVersion()

    def camera() -> dict:
        from curzor.capture import Camera

        cam = Camera(0, 640, 480, 30)
        cam.open()
        try:
            got = cam.latest(0, timeout=3.0)
            if got is None:
                raise RuntimeError("no frame within 3 s")
            seq, start, n = got[0], time.perf_counter(), 0
            while time.perf_counter() - start < 2.0:  # the frame rate the camera really delivers
                nxt = cam.latest(seq, timeout=1.0)
                if nxt is not None:
                    seq, n = nxt[0], n + 1
            fps = round(n / (time.perf_counter() - start), 1)
            if cam.error or fps <= 0:
                raise RuntimeError(cam.error or "the camera opened but sent no new images for 2 s")
            from curzor.pipeline import low_light_hint

            out = {"frame_shape": list(got[2].shape), "backend": cam.backend, "fps": fps}
            if low_light_hint(fps):
                out["hint"] = low_light_hint(fps)
            return out
        finally:
            cam.close()

    check("model_file", model)
    check("hand_tracker", tracker)
    check("windows_input", win_input)
    check("settings", settings_roundtrip)
    check("qt", qt)
    check("camera", camera, required=require_camera)
    results["passed"] = ok_all

    text = json.dumps(results, indent=2)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        try:
            print(text)
        except OSError:
            pass
    return 0 if ok_all else 1
