"""Build every window offscreen and push synthetic data through it (no camera, no display)."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from curzor.config import Settings  # noqa: E402
from curzor.engine import EngineStatus  # noqa: E402
from curzor.pipeline import FrameReport  # noqa: E402
from tests.handgen import make_hand  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield a


def report(with_frame=True):
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.4, "Right")
    frame = np.zeros((480, 640, 3), dtype=np.uint8) if with_frame else None
    return FrameReport(status=st, fps=29.7, latency_ms=41.0, frame=frame, hands=[make_hand("relaxed")])


def test_settings_dialog_edits_apply_and_repair(app):
    from curzor.ui.settings_dialog import NumberField, SettingsDialog

    dlg = SettingsDialog(Settings())
    got = []
    dlg.settings_changed.connect(got.append)
    gain = dlg.editors[("cursor", "gain")]
    assert isinstance(gain, NumberField)
    gain.spin.setValue(3.0)
    assert dlg.settings.cursor.gain == pytest.approx(3.0)
    gain.slider.setValue(gain.slider.maximum())
    assert dlg.settings.cursor.gain == pytest.approx(6.0)
    # Setting pinch_close above pinch_open is repaired and the open field follows.
    dlg.editors[("gestures", "pinch_close")].spin.setValue(0.5)
    assert dlg.settings.gestures.pinch_open > 0.5
    assert dlg.editors[("gestures", "pinch_open")].value() == pytest.approx(dlg.settings.gestures.pinch_open)
    combo = dlg.editors[("camera", "width")]
    combo.setCurrentIndex(combo.findData("1280"))
    assert dlg.settings.camera.width == 1280
    dlg.editors[("cursor", "mapping")].setCurrentIndex(1)
    assert dlg.settings.cursor.mapping == "relative"
    dlg.editors[("camera", "mirror")].setChecked(False)
    assert dlg.settings.camera.mirror is False
    dlg._emit_timer.timeout.emit()
    assert got and got[-1] == dlg.settings
    dlg._reset_all()
    assert dlg.settings == Settings()
    assert dlg.editors[("cursor", "gain")].value() == pytest.approx(1.5)


def test_every_setting_has_an_editor(app):
    from dataclasses import fields

    from curzor.config import GROUPS
    from curzor.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog(Settings())
    for g, cls in GROUPS.items():
        for f in fields(cls):
            assert (g, f.name) in dlg.editors


def test_hud_preview_calibration_render(app):
    from curzor.ui.calibration_dialog import CalibrationDialog
    from curzor.ui.hud import Hud
    from curzor.ui.preview import PreviewWindow

    hud = Hud("top_left")
    hud.show_report(report(False))
    hud.grab()
    hud.show_message("Paused", "Paused")
    hud.grab()
    pv = PreviewWindow(Settings())
    pv.show()
    pv.show_report(report())
    assert pv.image.pixmap() is not None and not pv.image.pixmap().isNull()
    pv.close()
    cal = CalibrationDialog(Settings())
    cal.start()
    cal.step_start -= 1.2  # pretend the settle time has passed
    for _ in range(10):
        cal.add_report(report(False))
    assert len(cal.samples["top_left"]) == 10
    cal.timer.stop()


def test_tray_icons(app):
    from curzor.ui.icons import make_icon

    for state in ("active", "paused", "error", "off"):
        assert not make_icon(state).isNull()


def test_controller_wires_up_without_starting_camera(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c._on_report(report())
    c._on_mode_changed("paused")
    assert c.pause_action.text().startswith("Resume")
    c._on_mode_changed("cursor")
    c.show_settings()
    c.show_preview()
    assert c.pipeline.want_frames
    c._on_report(report())
    c.preview.close()
    assert not c.pipeline.want_frames
    new = Settings().with_value("cursor", "gain", 2.0)
    c.apply_settings(new)
    assert c.engine.settings == new
    c.toggle_pause()
    assert c.engine.paused
    c.shutdown()
    assert (tmp_path / "settings.json").exists()  # pending save flushed on shutdown


def test_calibration_pauses_only_while_sampling_and_restores_state(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c.show_calibration()
    dlg = c.calibration
    assert not c.engine.paused  # Start must stay clickable by hand
    c.show_calibration()  # tray and Settings both open it: same dialog, not a second one
    assert c.calibration is dlg
    dlg.start()
    assert c.engine.paused  # paused while the hand positions are measured
    dlg.step_start -= 10  # sampling window over, no hand seen -> sampling ends
    dlg._tick()
    assert not dlg.timer.isActive()
    assert not c.engine.paused  # restored
    c.toggle_pause()  # user paused on purpose before sampling
    dlg.start()
    dlg.reject()  # cancel mid-sampling
    assert not dlg.timer.isActive()
    assert c.engine.paused  # their pause is kept
    c.shutdown()


def test_hud_shows_helper_hand(app):
    from curzor.ui.hud import Hud

    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", helper_present=True,
                      helper_pose="fist")
    hud = Hud("top_left")
    hud.show_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert "Helper: fist" in hud.detail
    hud.grab()


def test_preview_labels_cursor_and_helper_hands():
    from curzor.hand import HandFeatures
    from curzor.ui.preview import role_label

    right = HandFeatures.from_observation(make_hand(x=0.3, handedness="Right"), mirror=False)
    left = HandFeatures.from_observation(make_hand(x=0.7, handedness="Left"), mirror=False)
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", helper_present=True,
                      helper_pose="open", cursor_wrist=(0.3, 0.6), helper_wrist=(0.7, 0.6))
    assert role_label(right, st) == "cursor"
    assert role_label(left, st) == "helper"
    one = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", cursor_wrist=(0.3, 0.6))
    assert role_label(right, one) == "cursor"
    assert role_label(left, one) == ""  # tracked but no role (e.g. extra hand)


def test_handedness_check_offers_swap_and_controller_applies_it(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c.show_handedness_check()
    dlg = c.handedness
    c.show_handedness_check()
    assert c.handedness is dlg  # one dialog
    dlg.start()
    dlg.step_start -= 1.2  # settle time over
    for _ in range(12):
        dlg.add_report(FrameReport(status=report(False).status, fps=30, latency_ms=40,
                                   hands=[make_hand("open", handedness="Left")]))
    dlg.step_start -= 10
    dlg._tick()
    assert dlg.verdict == "swap" and dlg.fix_btn.isEnabled()
    dlg.fix_btn.click()
    assert c.settings.tracking.swap_handedness is True
    c.shutdown()
