"""Entry point.

    Curzor.exe                      run normally (tray app)
    Curzor.exe --dry-run            track and show gestures, but never touch the real mouse
    Curzor.exe --self-test [--self-test-out FILE] [--require-camera]
    Curzor.exe --reset-settings     start with default settings (the old file is kept as .bak)
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
from pathlib import Path

from curzor import APP_NAME, __version__


def setup_logging(log_file: Path | None, verbose: bool = False) -> None:
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            fh = logging.handlers.RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
            fh.setFormatter(fmt)
            root.addHandler(fh)
        except OSError:
            pass
    if sys.stderr is not None:  # None in the windowed .exe
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog=APP_NAME, description="Control the mouse with hand gestures.")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    p.add_argument("--dry-run", action="store_true", help="never move or click the real mouse")
    p.add_argument("--self-test", action="store_true", help="check the installation and exit")
    p.add_argument("--self-test-out", type=Path, default=None, help="write self-test JSON here")
    p.add_argument("--require-camera", action="store_true", help="self-test fails without a camera")
    p.add_argument("--reset-settings", action="store_true", help="start with default settings")
    p.add_argument("--verbose", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    from curzor import paths

    if args.self_test:
        setup_logging(None, args.verbose)
        from curzor.selftest import run_self_test

        out = args.self_test_out or (paths.config_dir() / "self-test.json")
        return run_self_test(out, require_camera=args.require_camera)

    setup_logging(paths.log_path(), args.verbose)
    log = logging.getLogger("curzor")
    log.info("%s %s starting (Python %s)", APP_NAME, __version__, sys.version.split()[0])

    if sys.platform == "win32":
        from curzor.platform_win import win32

        instance = win32.SingleInstance()
        if instance.already_running:
            _message_box("Curzor is already running. Look for its icon in the system tray.")
            return 0
        log.info("DPI awareness: %s", win32.enable_per_monitor_dpi_awareness())
    else:
        instance = None

    problem = paths.verify_model(paths.model_path())
    if problem:
        log.error(problem)
        _message_box(f"Curzor's hand model is missing or damaged. Please reinstall Curzor.\n\n{problem}")
        return 2

    from curzor.config import Settings, load_settings

    settings_file = paths.settings_path()
    if args.reset_settings and settings_file.exists():
        try:
            settings_file.replace(settings_file.with_suffix(".json.bak"))
        except OSError:
            pass
    settings = Settings() if args.reset_settings else load_settings(settings_file)

    from PySide6.QtWidgets import QApplication

    from curzor.ui.controller import Controller
    from curzor.ui.icons import make_icon

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)  # closing a window keeps the tray app running
    app.setWindowIcon(make_icon("active"))

    controller = Controller(app, settings, settings_file, paths.model_path(), dry_run=args.dry_run)

    def excepthook(exc_type, exc, tb):
        log.critical("Unhandled error", exc_info=(exc_type, exc, tb))
        try:
            controller.engine.shutdown()  # never leave a mouse button held down
        except Exception:
            pass

    sys.excepthook = excepthook
    controller.start()
    try:
        return app.exec()
    finally:
        controller.engine.shutdown()
        if instance is not None:
            instance.release()
        log.info("Stopped")


def _message_box(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40)
    elif sys.stderr is not None:
        print(text, file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
