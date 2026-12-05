"""Ties the app together: tray icon, HUD, windows, hotkey, settings and the pipeline."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon

from curzor import __version__
from curzor.actions import InputSink, RecordingSink
from curzor.bindings import ROLES, BindingSet, Dispatcher, load_bindings, save_bindings
from curzor.gestures.strokes import BUILTIN_SHAPES, Recognizer, builtin_templates, load_shapes, save_shapes
from curzor.gestures.taught import PoseLibrary, load_poses, save_poses
from curzor.calibration import apply_region, apply_swap
from curzor.config import Settings, save_settings
from curzor.cursor.mapper import Rect
from curzor.engine import Engine
from curzor.pipeline import FrameReport, Pipeline
from curzor.profile_file import SUFFIX, GestureSet, ProfileError, merge, read_profile, summary, write_profile
from curzor.ui.bindings_dialog import BindingsDialog
from curzor.ui.calibration_dialog import CalibrationDialog
from curzor.ui.draw_pad import DrawPad
from curzor.ui.handedness_dialog import HandednessDialog
from curzor.ui.hud import Hud
from curzor.ui.icons import make_icon
from curzor.ui.cheatsheet_dialog import CheatSheetDialog
from curzor.ui.keyboard_overlay import KeyboardOverlay
from curzor.ui.tutorial_dialog import TutorialDialog
from curzor.ui.mode_menu_overlay import ModeMenuOverlay
from curzor.ui.preview import PreviewWindow
from curzor.ui.settings_dialog import SettingsDialog
from curzor.ui.teach_dialog import TeachDialog

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
HOTKEY_TEXT = "Ctrl+Alt+H"
MODE_TITLES = {"cursor": "Cursor", "presenter": "Presenter", "draw": "Draw", "keyboard": "Keyboard",
               "write": "Write (experimental)", "paused": "Paused"}


class Bridge(QObject):
    """Signals emitted from worker threads; Qt delivers them on the UI thread."""

    report = Signal(object)
    error = Signal(str)
    hotkey = Signal()
    mode_changed = Signal(str)


class LoggingSink(RecordingSink):
    """--dry-run: log actions instead of moving the real mouse."""

    def send(self, actions):  # type: ignore[override]
        for a in actions:
            if type(a).__name__ != "MoveTo":
                log.info("dry-run action: %s", a)


def qt_virtual_screen() -> Rect:
    screen = QGuiApplication.primaryScreen()
    g = screen.virtualGeometry()
    return Rect(g.x(), g.y(), max(1, g.width()), max(1, g.height()))


class Controller(QObject):
    def __init__(self, app: QApplication, settings: Settings, settings_path: Path, model_path: Path,
                 dry_run: bool = False) -> None:
        super().__init__()
        self.app = app
        self.settings = settings
        self.settings_path = settings_path
        self.bridge = Bridge()
        self.hotkey_thread = None

        self.bindings_path = settings_path.with_name("bindings.json")
        bindings = load_bindings(self.bindings_path)
        self.poses_path = settings_path.with_name("poses.json")
        poses = PoseLibrary(load_poses(self.poses_path))
        self.shapes_path = settings_path.with_name("shapes.json")
        all_shapes = load_shapes(self.shapes_path)
        self.user_shapes = {n: s for n, s in all_shapes.items() if n not in BUILTIN_SHAPES}
        shapes = Recognizer(all_shapes)
        sink: InputSink
        if IS_WINDOWS:
            from curzor.platform_win import win32
            from curzor.system_runner import windows_runner

            screen, cursor_pos, dbl = win32.virtual_screen, win32.cursor_position, win32.double_click_time_ms
            sink = LoggingSink() if dry_run else win32.SendInputSink(screen, system=windows_runner())
            dispatcher = Dispatcher(bindings, foreground_app=win32.foreground_exe)
        else:
            screen, cursor_pos, dbl = qt_virtual_screen, None, 500
            sink = LoggingSink()
            dispatcher = Dispatcher(bindings)
            log.warning("Not on Windows: mouse output is disabled (dry run).")

        self.engine = Engine(settings, sink, screen=screen, cursor_pos=cursor_pos, system_double_click_ms=dbl,
                             on_mode_change=self.bridge.mode_changed.emit, dispatcher=dispatcher,
                             poses=poses, shapes=shapes)
        self.pipeline = Pipeline(settings, self.engine, model_path, on_report=self.bridge.report.emit,
                                 on_error=self.bridge.error.emit)
        self.bridge.report.connect(self._on_report)
        self.bridge.error.connect(self._on_error)
        self.bridge.hotkey.connect(self.toggle_pause)
        self.bridge.mode_changed.connect(self._on_mode_changed)

        self.hud = Hud(settings.ui.hud_corner)
        self.menu_overlay = ModeMenuOverlay()
        self.draw_pad = DrawPad()
        self.keyboard_overlay = KeyboardOverlay()
        self.preview: PreviewWindow | None = None
        self.settings_dialog: SettingsDialog | None = None
        self.calibration: CalibrationDialog | None = None
        self.handedness: HandednessDialog | None = None
        self.bindings_dialog: BindingsDialog | None = None
        self.teach_dialog: TeachDialog | None = None
        self.tutorial_dialog: TutorialDialog | None = None
        self.cheat_sheet: CheatSheetDialog | None = None
        self._mode_before_capture: str | None = None
        self._paused_before_calibration: bool | None = None
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(800)
        self._save_timer.timeout.connect(self._save)

        self._build_tray()
        self._start_hotkey()
        self.app.aboutToQuit.connect(self.shutdown)

    # ------------------------------------------------------------------- set-up
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_icon("active"), self)
        menu = QMenu()
        self.status_action = QAction("Starting...", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()
        # Everyday things first; set-up and rarely used items live under "More".
        menu.addAction("Show camera view", self.show_preview)
        self.keyboard_action = QAction("Keyboard (type with your hand)", menu)
        self.keyboard_action.setCheckable(True)
        self.keyboard_action.triggered.connect(self.toggle_keyboard)
        menu.addAction(self.keyboard_action)
        self.pause_action = QAction(f"Pause ({HOTKEY_TEXT})", menu)
        self.pause_action.triggered.connect(self.toggle_pause)
        menu.addAction(self.pause_action)
        mode_menu = menu.addMenu("Mode")
        self.mode_actions: dict[str, QAction] = {}
        for name, title in MODE_TITLES.items():
            if name == "paused":
                continue
            act = QAction(title, mode_menu)
            act.setCheckable(True)
            act.setChecked(name == "cursor")
            act.triggered.connect(lambda _checked=False, n=name: self.set_mode(n))
            mode_menu.addAction(act)
            self.mode_actions[name] = act
        menu.addSeparator()
        menu.addAction("Getting started...", self.show_tutorial)
        menu.addAction("Gesture cheat sheet...", self.show_cheat_sheet)
        menu.addAction("Add your own gesture...", self.show_teach)
        menu.addAction("Settings...", self.show_settings)
        more = menu.addMenu("More")
        self.camera_action = QAction("Turn camera off", more)
        self.camera_action.triggered.connect(self.toggle_camera)
        more.addAction(self.camera_action)
        more.addAction("Calibrate active region...", self.show_calibration)
        more.addAction("Calibrate left/right hands...", self.show_handedness)
        more.addAction("Gesture bindings (what each gesture does)...", self.show_bindings)
        more.addAction("Export gestures...", self._ask_export)
        more.addAction("Import gestures...", self._ask_import)
        more.addAction("About Curzor", self.show_about)
        menu.addSeparator()
        menu.addAction("Quit", self.app.quit)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(f"Curzor {__version__}")
        self.tray.activated.connect(self._tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _start_hotkey(self) -> None:
        if not IS_WINDOWS:
            return
        from curzor.platform_win import win32

        self.hotkey_thread = win32.HotkeyThread(win32.MOD_CONTROL | win32.MOD_ALT, ord("H"), self.bridge.hotkey.emit)
        self.hotkey_thread.start()
        if not self.hotkey_thread.registered:
            self.tray.showMessage("Curzor", f"The {HOTKEY_TEXT} hotkey is used by another app. "
                                  "Use the tray menu to pause.", QSystemTrayIcon.MessageIcon.Warning)

    def start(self) -> None:
        if self.settings.ui.show_hud:
            self.hud.show()
        self.pipeline.start()
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_settings()  # no tray: give the user a window to control the app
        else:
            self.tray.showMessage("Curzor is running",
                                  f"Pinch thumb and index to click. {HOTKEY_TEXT} pauses. "
                                  "Right-click this icon for settings.", QSystemTrayIcon.MessageIcon.Information, 4000)
        if self.settings.ui.show_preview:
            self.show_preview()
        if self.settings.ui.show_tutorial:
            self.show_tutorial()

    # -------------------------------------------------------------------- slots
    def _on_report(self, r: FrameReport) -> None:
        if self.settings.ui.show_hud:
            self.hud.show_report(r)
        if self.preview is not None and self.preview.isVisible():
            self.preview.show_report(r)
        if self.calibration is not None and self.calibration.isVisible():
            self.calibration.add_report(r)
        if self.handedness is not None and self.handedness.isVisible():
            self.handedness.add_report(r)
        if self.teach_dialog is not None and self.teach_dialog.isVisible():
            self.teach_dialog.add_report(r)
        if self.tutorial_dialog is not None and self.tutorial_dialog.isVisible():
            self.tutorial_dialog.add_report(r)
        self.menu_overlay.show_state(r.status.menu_open, r.status.menu_highlight)
        self.draw_pad.show_stroke(r.status.stroke)
        self.keyboard_overlay.show_view(r.status.keyboard)
        self.status_action.setText(f"{r.status.mode_title}: {r.status.gesture}  ({r.fps:.0f} fps)")

    def _on_error(self, message: str) -> None:
        log.error(message)
        self.tray.setIcon(make_icon("error"))
        self.camera_action.setText("Turn camera on")
        self.hud.show_message("Stopped", "Camera problem")
        QMessageBox.warning(None, "Curzor", message)

    def _on_mode_changed(self, mode: str) -> None:
        paused = mode == "paused"
        self.tray.setIcon(make_icon("paused" if paused else "active"))
        self.pause_action.setText(f"{'Resume' if paused else 'Pause'} ({HOTKEY_TEXT})")
        for name, act in self.mode_actions.items():
            act.setChecked(name == mode)
        self.keyboard_action.setChecked(mode == "keyboard")
        title = MODE_TITLES.get(mode, mode.title())
        self.hud.show_message(title, "Paused" if paused else f"{title} mode")
        if paused:
            self.menu_overlay.show_state(False, "")
        if mode != "keyboard":
            self.keyboard_overlay.show_view(None)

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_preview()  # a click on the icon shows what Curzor sees

    # ------------------------------------------------------------------ actions
    def toggle_pause(self) -> None:
        self.engine.toggle_pause()

    def set_mode(self, name: str) -> None:
        self.engine.set_mode(name)
        current = self.engine.modes.current_name  # a click on the current mode must leave it ticked
        for n, act in self.mode_actions.items():
            act.setChecked(n == current)

    def toggle_keyboard(self) -> None:
        """Open the on-screen keyboard (Keyboard mode), or close it back to Cursor mode."""
        self.set_mode("cursor" if self.engine.modes.current_name == "keyboard" else "keyboard")
        self.keyboard_action.setChecked(self.engine.modes.current_name == "keyboard")

    def toggle_camera(self) -> None:
        if self.pipeline.running:
            self.pipeline.stop()
            self.camera_action.setText("Turn camera on")
            self.tray.setIcon(make_icon("off"))
            self.hud.show_message("Off", "Camera off")
        else:
            self.camera_action.setText("Turn camera off")
            self.tray.setIcon(make_icon("paused" if self.engine.paused else "active"))
            self.pipeline.start()

    def show_preview(self) -> None:
        if self.preview is None:
            self.preview = PreviewWindow(self.settings)
            self.preview.closed.connect(lambda: setattr(self.pipeline, "want_frames", False))
        self.pipeline.want_frames = True
        self.preview.settings = self.settings
        self.preview.show()
        self.preview.raise_()
        self.preview.activateWindow()

    def show_settings(self) -> None:
        if self.settings_dialog is None:
            self.settings_dialog = SettingsDialog(self.settings)
            self.settings_dialog.settings_changed.connect(self.apply_settings)
            self.settings_dialog.calibrate_requested.connect(self.show_calibration)
            self.settings_dialog.handedness_requested.connect(self.show_handedness)
            self.settings_dialog.bindings_requested.connect(self.show_bindings)
            self.settings_dialog.teach_requested.connect(self.show_teach)
        else:
            self.settings_dialog.set_settings(self.settings)
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def show_calibration(self) -> None:
        # One dialog, reused: it can be opened from the tray and from Settings. The cursor is
        # paused only while hand positions are measured, so Start/Apply stay clickable by hand.
        if self.calibration is None:
            dlg = CalibrationDialog(self.settings)
            dlg.finished_region.connect(lambda region: self.apply_settings(apply_region(self.settings, region)))
            dlg.sampling_changed.connect(self._calibration_sampling)
            self.calibration = dlg
        else:
            self.calibration.settings = self.settings
        self.calibration.show()
        self.calibration.raise_()
        self.calibration.activateWindow()

    def show_handedness(self) -> None:
        # "Raise your right hand": works out whether this camera needs the left/right labels swapped.
        if self.handedness is None:
            dlg = HandednessDialog()
            dlg.finished_swap.connect(lambda swap: self.apply_settings(apply_swap(self.settings, swap)))
            dlg.sampling_changed.connect(self._calibration_sampling)
            self.handedness = dlg
        self.handedness.show()
        self.handedness.raise_()
        self.handedness.activateWindow()

    def show_bindings(self) -> None:
        if self.bindings_dialog is None:
            dlg = BindingsDialog(self.engine.dispatcher.bindings, extra_triggers=self._extra_triggers())
            dlg.saved.connect(self.apply_bindings)
            self.bindings_dialog = dlg
        elif not self.bindings_dialog.isVisible():  # reopened: show what is in use, not stale edits
            self.bindings_dialog.extra_triggers = self._extra_triggers()
            self.bindings_dialog.set_bindings(self.engine.dispatcher.bindings)
        self.bindings_dialog.show()
        self.bindings_dialog.raise_()
        self.bindings_dialog.activateWindow()

    # ------------------------------------------------------------ help
    def show_tutorial(self) -> None:
        """Getting started: a fresh walk-through in Cursor mode, each time it is opened."""
        if self.tutorial_dialog is not None and self.tutorial_dialog.isVisible():
            self.tutorial_dialog.raise_()
            return
        if self.engine.modes.current_name != "cursor":
            self.set_mode("cursor")
        dlg = TutorialDialog(self.settings)
        dlg.closed.connect(self._tutorial_closed)
        self.tutorial_dialog = dlg
        dlg.show()
        dlg.raise_()

    def _tutorial_closed(self) -> None:
        if self.settings.ui.show_tutorial:
            self.apply_settings(self.settings.with_value("ui", "show_tutorial", False))

    def show_cheat_sheet(self) -> None:
        if self.cheat_sheet is None:
            self.cheat_sheet = CheatSheetDialog()
        d = self.engine.dispatcher
        self.cheat_sheet.set_content(self.settings, d.bindings, d.profile_name or "Default")
        self.cheat_sheet.show()
        self.cheat_sheet.raise_()
        self.cheat_sheet.activateWindow()

    # ------------------------------------------------------------ teaching
    def show_teach(self) -> None:
        if self.teach_dialog is None:
            dlg = TeachDialog(self.settings, self.engine._poses, list(self.user_shapes))
            dlg.pose_taught.connect(self._pose_taught)
            dlg.pose_deleted.connect(self._pose_deleted)
            dlg.shape_recorded.connect(self._shape_recorded)
            dlg.shape_deleted.connect(self._shape_deleted)
            dlg.sampling_changed.connect(self._calibration_sampling)
            dlg.capture_changed.connect(self._capture_strokes)
            self.teach_dialog = dlg
        self.teach_dialog.settings = self.settings
        self.teach_dialog.show()
        self.teach_dialog.raise_()
        self.teach_dialog.activateWindow()

    def _store_poses(self, samples: dict) -> None:
        lib = PoseLibrary(samples)
        self.engine.set_poses(lib)
        if self.teach_dialog is not None:
            self.teach_dialog.set_library(lib)
        try:
            save_poses(lib.samples, self.poses_path)
        except OSError as exc:
            log.exception("Could not save taught poses")
            QMessageBox.warning(None, "Curzor", f"The pose is in use but could not be saved:\n{exc}")

    def _pose_taught(self, name: str, samples: list) -> None:
        self._store_poses({**self.engine._poses.samples, name: samples})
        if not self.settings.gestures.taught_poses:  # teaching a pose means you want it recognised
            self.apply_settings(self.settings.with_value("gestures", "taught_poses", True))

    def _pose_deleted(self, name: str) -> None:
        self._store_poses({n: s for n, s in self.engine._poses.samples.items() if n != name})

    def _store_shapes(self) -> None:
        shapes = {**builtin_templates(), **self.user_shapes}
        self.engine.set_shapes(Recognizer(shapes))
        if self.teach_dialog is not None:
            self.teach_dialog.set_user_shapes(list(self.user_shapes))
        try:
            save_shapes(shapes, self.shapes_path)
        except OSError as exc:
            log.exception("Could not save shapes")
            QMessageBox.warning(None, "Curzor", f"The shape is in use but could not be saved:\n{exc}")

    def _shape_recorded(self, name: str, samples: list) -> None:
        self.user_shapes[name] = [list(map(tuple, s)) for s in samples]
        self._store_shapes()

    def _shape_deleted(self, name: str) -> None:
        self.user_shapes.pop(name, None)
        self._store_shapes()

    def _capture_strokes(self, on: bool) -> None:
        if on:
            if self._mode_before_capture is None:
                cur = self.engine.modes.current_name
                self._mode_before_capture = self.engine.modes.resume_to if cur == "paused" else cur
            self.engine.set_mode("draw")
            self.engine.capture_strokes(True)
        else:
            self.engine.capture_strokes(False)
            if self._mode_before_capture is not None:
                self.engine.set_mode(self._mode_before_capture)
                self._mode_before_capture = None

    # ------------------------------------------------------- profile files
    def _gesture_set(self) -> GestureSet:
        return GestureSet(self.engine.dispatcher.bindings, dict(self.engine._poses.samples), dict(self.user_shapes))

    def export_profile(self, path: Path) -> None:
        write_profile(self._gesture_set(), path)

    def import_profile(self, path: Path, replace: bool) -> str:
        """Returns a message for the user. A refused file changes nothing."""
        try:
            imported = read_profile(path)
        except ProfileError as exc:
            return str(exc)
        g = merge(self._gesture_set(), imported, replace)
        self.apply_bindings(g.bindings)
        if self.bindings_dialog is not None and not self.bindings_dialog.isVisible():
            self.bindings_dialog.set_bindings(g.bindings)
        self._store_poses(g.poses)
        self.user_shapes = {n: [list(map(tuple, s)) for s in ss] for n, ss in g.shapes.items()}
        self._store_shapes()
        return f"Imported {summary(imported)}."

    def _ask_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(None, "Export gestures", f"my-gestures{SUFFIX}",
                                              f"Curzor gestures (*{SUFFIX})")
        if not path:
            return
        try:
            self.export_profile(Path(path))
        except OSError as exc:
            QMessageBox.warning(None, "Curzor", f"Could not export: {exc}")

    def _ask_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(None, "Import gestures", "", f"Curzor gestures (*{SUFFIX});;All files (*)")
        if not path:
            return
        box = QMessageBox(QMessageBox.Icon.Question, "Import gestures",
                          "Merge keeps your gestures and adds the file's (the file wins on a name clash). "
                          "Replace uses only the file's.")
        merge_btn = box.addButton("Merge", QMessageBox.ButtonRole.AcceptRole)
        replace_btn = box.addButton("Replace", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() not in (merge_btn, replace_btn):
            return
        QMessageBox.information(None, "Curzor", self.import_profile(Path(path), box.clickedButton() is replace_btn))

    def _extra_triggers(self) -> tuple[str, ...]:
        poses = tuple(f"{role}.pose.{name}" for name in self.engine._poses.samples for role in ROLES)
        shapes = tuple(dict.fromkeys(f"draw.{name}" for name, _ in self.engine._shapes.templates))
        return poses + shapes

    def apply_bindings(self, bindings: BindingSet) -> None:
        self.engine.set_bindings(bindings)
        try:
            save_bindings(bindings, self.bindings_path)
        except OSError as exc:
            log.exception("Could not save bindings")
            QMessageBox.warning(None, "Curzor", f"The bindings are in use but could not be saved:\n{exc}")

    def _calibration_sampling(self, active: bool) -> None:
        if active:
            if self._paused_before_calibration is None:
                self._paused_before_calibration = self.engine.paused
            self.engine.set_paused(True)
        elif self._paused_before_calibration is not None:
            self.engine.set_paused(self._paused_before_calibration)
            self._paused_before_calibration = None

    def show_about(self) -> None:
        QMessageBox.information(
            None, "About Curzor",
            f"Curzor {__version__}\n\nControl the mouse with hand gestures, fully offline. "
            "No video leaves this computer.\n\n"
            "Move: open hand. Click: thumb + index pinch. Drag: hold the pinch. Right click: thumb + middle pinch. "
            "Scroll: index + middle up, move hand. Clutch: fist. Pause: hold an open, spread hand still, "
            f"or press {HOTKEY_TEXT}.\n\n"
            "Two-hand mode: hold your other hand open and still for the mode menu (Cursor, Presenter, Draw, Pause); "
            "move it toward a mode and make a fist. In Presenter mode, thumb + index is next slide and "
            "thumb + middle is previous slide. In Draw mode, pinch and draw a shape (circle, check, zigzag, "
            "square, triangle) to run its command.\n\n"
            "Windows does not let Curzor control windows that run as administrator.")

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.pipeline.apply_settings(settings)
        self.hud.set_corner(settings.ui.hud_corner)
        self.hud.setVisible(settings.ui.show_hud)
        if self.preview is not None:
            self.preview.settings = settings
        if self.settings_dialog is not None and self.settings_dialog.settings != settings:
            self.settings_dialog.set_settings(settings)
        self._save_timer.start()

    def _save(self) -> None:
        try:
            save_settings(self.settings, self.settings_path)
        except OSError:
            log.exception("Could not save settings")

    def shutdown(self) -> None:
        log.info("Shutting down")
        try:
            self.pipeline.stop()
        finally:
            self.engine.shutdown()
            if self.hotkey_thread is not None:
                self.hotkey_thread.stop()
            if self._save_timer.isActive():
                self._save_timer.stop()
                self._save()
            self.menu_overlay.hide()
            self.draw_pad.hide()
            self.keyboard_overlay.hide()
            self.tray.hide()
