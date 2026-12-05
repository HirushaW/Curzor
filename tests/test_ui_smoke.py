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


def test_two_hand_hud_and_preview(app):
    from curzor.ui.hud import Hud, hands_text
    from curzor.ui.preview import PreviewWindow

    assert [hands_text(d, h) for d, h in ((True, True), (True, False), (False, True), (False, False))] == \
        ["2 hands", "dominant", "helper only", "no hands"]
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right",
                      two_hands=True, helper_present=True, dominant_index=1, helper_index=0)
    hands = [make_hand("fist", x=0.75, handedness="Left"), make_hand("relaxed", x=0.35),
             make_hand("relaxed", x=0.5, y=0.9, handedness="Left")]
    r = FrameReport(status=st, fps=24.0, latency_ms=55.0, frame=np.zeros((480, 640, 3), dtype=np.uint8), hands=hands)
    hud = Hud("top_left")
    hud.show_report(r)
    assert hud.detail.endswith("2 hands")
    hud.grab()
    hud.show_report(report(False))  # v1.0 mode: the line is as before
    assert "hand" not in hud.detail
    pv = PreviewWindow(Settings())
    pv.show()
    pv.show_report(r)
    assert "Helper: yes" in pv.info.text()
    assert not pv.image.pixmap().isNull()
    pv.close()


def test_handedness_dialog_decides_and_reports(app):
    from curzor.ui.handedness_dialog import SAMPLE_S, SETTLE_S, HandednessDialog

    def run(hands_per_frame, frames=20):
        dlg = HandednessDialog()
        got, sampling = [], []
        dlg.finished_swap.connect(got.append)
        dlg.sampling_changed.connect(sampling.append)
        dlg.start()
        dlg.step_start -= SETTLE_S + 0.1  # pretend the settle time has passed
        for _ in range(frames):
            dlg.add_report(FrameReport(status=report(False).status, fps=30, latency_ms=40, hands=hands_per_frame))
        dlg.step_start -= SAMPLE_S
        dlg._tick()
        assert sampling == [True, False] and not dlg.timer.isActive()
        return dlg, got

    dlg, got = run([make_hand(handedness="Left")])  # the raised right hand is called "Left"
    assert dlg.result is True and dlg.apply_btn.isEnabled()
    dlg._apply()
    assert got == [True]
    dlg, got = run([make_hand(handedness="Right")])
    assert dlg.result is False
    dlg._apply()
    assert got == [False]
    dlg, got = run([make_hand(handedness="Right"), make_hand(handedness="Left", x=0.8)])
    assert dlg.result is None and not dlg.apply_btn.isEnabled() and "two hands" in dlg.text.text()
    dlg, got = run([])
    assert dlg.result is None and "could not see" in dlg.text.text()


def test_controller_handedness_calibration_applies_swap_and_pauses_while_sampling(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c.show_settings()
    c.settings_dialog.handedness_requested.emit()  # the button on the Tracking tab
    dlg = c.handedness
    assert dlg is not None and dlg.isVisible() and not c.engine.paused
    c.show_handedness()
    assert c.handedness is dlg
    dlg.start()
    assert c.engine.paused
    dlg.reject()
    assert not c.engine.paused
    dlg.finished_swap.emit(True)
    assert c.settings.tracking.swap_handedness is True and c.engine.settings.tracking.swap_handedness is True
    c.apply_settings(c.settings.with_value("tracking", "two_hands", True))
    assert c.engine.roles is not None
    c.shutdown()


# ------------------------------------------------------------------ bindings (Phase B, modules 4-5)
def test_controller_loads_bindings_next_to_settings_and_saves_edits(app, tmp_path):
    from curzor import paths
    from curzor.bindings import Binding, BindingSet, load_bindings, save_bindings
    from curzor.ui.controller import Controller

    custom = BindingSet({"Default": (Binding("helper.pinch.ring.tap", "keys", "ctrl+z"),)})
    save_bindings(custom, tmp_path / "bindings.json")
    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    assert c.engine.dispatcher is not None
    assert c.engine.dispatcher.bindings == custom
    c.show_settings()
    c.settings_dialog.bindings_requested.emit()  # the button on the Gestures tab
    dlg = c.bindings_dialog
    assert dlg is not None and dlg.isVisible()
    new = BindingSet({"Default": (Binding("helper.swipe_up", "window.maximize"),)})
    dlg.saved.emit(new)
    assert c.engine.dispatcher.bindings == new
    assert load_bindings(tmp_path / "bindings.json") == new
    c.shutdown()


def test_settings_dialog_has_bindings_button(app):
    from PySide6.QtWidgets import QPushButton

    from curzor.ui.settings_dialog import SettingsDialog

    dlg = SettingsDialog(Settings())
    got = []
    dlg.bindings_requested.connect(lambda: got.append(1))
    buttons = [b for b in dlg.findChildren(QPushButton) if b.text().startswith("Gesture bindings")]
    assert len(buttons) == 1
    buttons[0].click()
    assert got == [1]


def test_bindings_dialog_edits_adds_removes_and_saves(app):
    from curzor.bindings import DEFAULT, Binding, default_bindings
    from curzor.ui.bindings_dialog import BindingsDialog

    dlg = BindingsDialog(default_bindings())
    out = []
    dlg.saved.connect(out.append)
    assert dlg.profile_box.findText(DEFAULT) >= 0 and dlg.profile_box.findText("Presenter") >= 0
    assert dlg.table.rowCount() == len(default_bindings().profiles[DEFAULT])
    # edit row 0: ring tap -> keys ctrl+shift+t
    dlg.set_row(0, "helper.pinch.index.tap", "keys", "ctrl+shift+t")
    # remove the last row, add a new one
    n = dlg.table.rowCount()
    dlg.table.selectRow(n - 1)
    dlg.remove_row()
    assert dlg.table.rowCount() == n - 1
    dlg.add_row()
    dlg.set_row(dlg.table.rowCount() - 1, "dominant.pinch.ring.hold", "window.close", "")
    assert dlg.problems() == []
    dlg.save()
    b = out[-1]
    rows = b.profiles[DEFAULT]
    assert rows[0] == Binding("helper.pinch.index.tap", "keys", "ctrl+shift+t")
    assert Binding("dominant.pinch.ring.hold", "window.close") in rows
    assert all(r.trigger != "draw.triangle" for r in rows)  # the removed (last) row
    assert b.profiles["Presenter"] == default_bindings().profiles["Presenter"]  # untouched
    assert b.apps == {"powerpnt.exe": "Presenter"}


def test_bindings_dialog_reports_problems_and_refuses_to_save(app):
    from curzor.bindings import default_bindings
    from curzor.ui.bindings_dialog import BindingsDialog

    dlg = BindingsDialog(default_bindings())
    out = []
    dlg.saved.connect(out.append)
    dlg.set_row(0, "helper.pinch.index.tap", "keys", "ctrl+notakey")
    dlg.set_row(1, "helper.pinch.index.tap", "media.next", "")  # same gesture twice
    dlg.add_row()
    dlg.set_row(dlg.table.rowCount() - 1, "dominant.pinch.ring.tap", "launch", "-rf")
    probs = dlg.problems()
    assert len(probs) == 3
    assert not dlg.save_btn.isEnabled()
    dlg.save()
    assert out == []


def test_bindings_dialog_profiles_and_apps(app):
    from curzor.bindings import DEFAULT, default_bindings
    from curzor.ui.bindings_dialog import BindingsDialog

    dlg = BindingsDialog(default_bindings())
    out = []
    dlg.saved.connect(out.append)
    dlg.add_profile("Photo editing")
    assert dlg.profile_box.currentText() == "Photo editing" and dlg.table.rowCount() == 0
    dlg.add_row()
    dlg.set_row(0, "helper.knob.cw", "keys", "ctrl+plus")
    dlg.add_app(" Photoshop.EXE ", "Photo editing")
    dlg.select_profile(DEFAULT)
    assert not dlg.remove_profile_btn.isEnabled()  # Default can't be removed
    dlg.remove_profile()
    assert dlg.profile_box.findText(DEFAULT) >= 0 and DEFAULT in dlg.current_bindings().profiles
    dlg.select_profile("Presenter")
    dlg.remove_profile()
    dlg.save()
    b = out[-1]
    assert "Presenter" not in b.profiles
    assert b.apps == {"photoshop.exe": "Photo editing"}  # powerpnt row went with its profile
    assert b.profiles["Photo editing"][0].command == "keys"
    assert dlg.add_profile("Default") is False and dlg.add_profile("  ") is False


def test_hud_shows_confirm_prompt_and_profile(app):
    from curzor.ui.hud import Hud

    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right",
                      command_prompt="Repeat to close window", profile="Presenter")
    hud = Hud()
    hud.show_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert hud.gesture == "Repeat to close window"
    assert "Presenter" in hud.detail
    st2 = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", profile="Default")
    hud.show_report(FrameReport(status=st2, fps=30.0, latency_ms=40.0))
    assert hud.gesture == "Move" and "Default" not in hud.detail


def test_bindings_dialog_argument_field_follows_the_command(app):
    from curzor.bindings import default_bindings
    from curzor.ui.bindings_dialog import BindingsDialog

    dlg = BindingsDialog(default_bindings())
    cbox, edit = dlg.table.cellWidget(0, 1), dlg.table.cellWidget(0, 2)
    assert not edit.isEnabled()  # play/pause takes no argument
    cbox.setCurrentIndex(cbox.findData("keys"))  # as if picked by hand
    assert edit.isEnabled() and "needs an argument" in dlg.problems()[0] and not dlg.save_btn.isEnabled()
    edit.setText("ctrl+plus")
    assert dlg.problems() == [] and dlg.save_btn.isEnabled()
    cbox.setCurrentIndex(cbox.findData("volume.mute"))
    assert not edit.isEnabled() and edit.text() == ""
    dlg.save()
    assert dlg.problem_label.text() == "Saved."


# ------------------------------------------------------------------ mode menu and Presenter (Phase B)
def test_mode_menu_overlay_follows_engine_state(app):
    from curzor.ui.mode_menu_overlay import ModeMenuOverlay

    ov = ModeMenuOverlay()
    ov.show_state(False, "")
    assert not ov.isVisible()
    ov.show_state(True, "presenter")
    assert ov.isVisible() and ov.highlight == "presenter"
    ov.grab()  # paints without errors
    ov.show_state(True, "")
    assert ov.highlight == ""
    ov.show_state(False, "")
    assert not ov.isVisible()


def test_controller_mode_submenu_and_overlay(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    assert [a.text() for a in c.mode_actions.values()] == ["Cursor", "Presenter", "Draw", "Keyboard", "Write (experimental)"]
    c.mode_actions["presenter"].trigger()
    assert c.engine.modes.current_name == "presenter"
    c._on_mode_changed("presenter")
    assert c.mode_actions["presenter"].isChecked() and not c.mode_actions["cursor"].isChecked()
    assert c.hud.mode == "Presenter"
    st = EngineStatus("presenter", "Presenter", "Move", True, "other", 0.0, "Right",
                      menu_open=True, menu_highlight="cursor")
    c._on_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert c.menu_overlay.isVisible() and c.menu_overlay.highlight == "cursor"
    c._on_report(report(False))
    assert not c.menu_overlay.isVisible()
    c.mode_actions["cursor"].trigger()
    assert c.engine.modes.current_name == "cursor"
    c.mode_actions["cursor"].trigger()  # clicking the ticked mode again keeps it ticked
    assert c.mode_actions["cursor"].isChecked() and not c.mode_actions["presenter"].isChecked()
    c.shutdown()


def test_hud_shows_menu_opening_progress(app):
    from curzor.ui.hud import Hud

    hud = Hud()
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", menu_progress=0.5)
    hud.show_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert hud.progress == 0.5


def test_taught_poses_load_and_appear_in_bindings_editor(app, tmp_path):
    from curzor import paths
    from curzor.bindings import Binding, BindingSet, save_bindings
    from curzor.gestures.taught import sample_of, save_poses
    from curzor.hand import HandFeatures
    from curzor.ui.controller import Controller

    s = sample_of(HandFeatures.from_observation(make_hand("point"), mirror=False))
    save_poses({"rock": [s] * 5}, tmp_path / "poses.json")
    save_bindings(BindingSet({"Default": (Binding("helper.pose.gone", "media.next"),)}), tmp_path / "bindings.json")
    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    assert set(c.engine._poses.samples) == {"rock"}
    c.show_bindings()
    box = c.bindings_dialog.table.cellWidget(0, 0)
    items = [box.itemData(i) for i in range(box.count())]
    assert "helper.pose.rock" in items and "dominant.pose.rock" in items
    assert box.currentData() == "helper.pose.gone"  # a binding for a deleted pose still shows as it is
    c.shutdown()



# ------------------------------------------------------------------ Draw mode (Phase C)
def test_draw_pad_hud_and_shapes_in_editor(app, tmp_path):
    from curzor import paths
    from curzor.gestures.strokes import save_shapes
    from curzor.ui.controller import Controller
    from curzor.ui.draw_pad import DrawPad
    from curzor.ui.hud import Hud

    pad = DrawPad()
    pad.show_stroke([])
    assert not pad.isVisible()
    pad.show_stroke([(0.0, 0.0), (1.0, 0.5), (0.5, 1.0)])
    assert pad.isVisible() and len(pad.points) == 3
    pad.grab()
    pad.show_stroke([])
    assert not pad.isVisible()

    hud = Hud()
    st = EngineStatus("draw", "Draw", "Pinch to draw", True, "other", 0.0, "Right", last_shape="Drew: circle")
    hud.show_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert hud.gesture == "Drew: circle"

    ell = [[0, i / 10] for i in range(11)] + [[i / 10, 1] for i in range(1, 8)]
    save_shapes({"ell": [ell]}, tmp_path / "shapes.json")
    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    names = {n for n, _ in c.engine._shapes.templates}
    assert "ell" in names and "circle" in names
    c.show_bindings()
    box = c.bindings_dialog.table.cellWidget(0, 0)
    items = [box.itemData(i) for i in range(box.count())]
    assert "draw.ell" in items and "draw.circle" in items
    c.engine.set_mode("draw")
    st = EngineStatus("draw", "Draw", "Drawing", True, "other", 0.0, "Right", stroke=((0.0, 0.0), (1.0, 1.0)))
    c._on_report(FrameReport(status=st, fps=30.0, latency_ms=40.0))
    assert c.draw_pad.isVisible()
    c._on_report(report(False))
    assert not c.draw_pad.isVisible()
    c.shutdown()


# ------------------------------------------------------------------ teaching wizards (Phase C)
def _hand_report(pose, n_hands=1, dominant=0, helper=-1, captured=(0, ())):
    hands = [make_hand(pose)] + [make_hand("relaxed", x=0.8, handedness="Left")] * (n_hands - 1)
    st = EngineStatus("cursor", "Cursor", "Move", True, "other", 0.0, "Right", dominant_index=dominant,
                      helper_index=helper, captured_id=captured[0], captured_stroke=captured[1])
    return FrameReport(status=st, fps=30.0, latency_ms=40.0, hands=hands)


def test_teach_pose_flow(app):
    from curzor.gestures.taught import PoseLibrary
    from curzor.ui.teach_dialog import COUNTDOWN_S, POSE_SAMPLE_S, TeachDialog

    dlg = TeachDialog(Settings(), PoseLibrary({}), [])
    got, sampling = [], []
    dlg.pose_taught.connect(lambda n, s: got.append((n, s)))
    dlg.sampling_changed.connect(sampling.append)
    dlg.pose_name.setText("Bad Name")
    dlg.start_pose(now=0.0)
    assert dlg.state == "idle" and "name" in dlg.pose_msg.text().lower()
    dlg.pose_name.setText("rock")
    dlg.start_pose(now=0.0)
    assert dlg.state == "countdown"
    dlg.add_report(_hand_report("fist"), now=0.5)
    assert dlg.samples == []  # nothing recorded during the countdown
    dlg.tick(now=COUNTDOWN_S + 0.01)
    assert dlg.state == "recording" and sampling == [True]
    for i in range(45):
        dlg.add_report(_hand_report("fist"), now=COUNTDOWN_S + 0.02 + i * 0.04)
    dlg.tick(now=COUNTDOWN_S + POSE_SAMPLE_S + 0.1)
    assert dlg.state == "done" and sampling == [True, False]
    assert len(dlg.samples) == 45
    assert "fist" in dlg.pose_msg.text().lower()  # the built-in fist warning
    assert dlg.save_pose_btn.isEnabled()
    dlg.save_pose()
    assert got and got[0][0] == "rock" and len(got[0][1]) == 45


def test_teach_pose_needs_enough_samples_of_the_chosen_hand(app):
    from curzor.gestures.taught import PoseLibrary
    from curzor.ui.teach_dialog import COUNTDOWN_S, POSE_SAMPLE_S, TeachDialog

    dlg = TeachDialog(Settings(), PoseLibrary({}), [])
    dlg.pose_name.setText("three")
    dlg.hand_box.setCurrentIndex(dlg.hand_box.findData("helper"))
    dlg.start_pose(now=0.0)
    dlg.tick(now=COUNTDOWN_S + 0.01)
    for i in range(45):  # only a dominant hand is seen
        dlg.add_report(_hand_report("two"), now=COUNTDOWN_S + 0.02 + i * 0.04)
    dlg.tick(now=COUNTDOWN_S + POSE_SAMPLE_S + 0.1)
    assert dlg.state == "done" and len(dlg.samples) == 0
    assert not dlg.save_pose_btn.isEnabled() and "helper" in dlg.pose_msg.text().lower()


def test_record_shape_flow(app):
    from curzor.gestures.taught import PoseLibrary
    from curzor.ui.teach_dialog import TeachDialog

    dlg = TeachDialog(Settings(), PoseLibrary({}), ["ell"])
    got, capture = [], []
    dlg.shape_recorded.connect(lambda n, s: got.append((n, s)))
    dlg.capture_changed.connect(capture.append)
    dlg.shape_name.setText("circle")  # built-in name
    dlg.start_shape()
    assert not capture and "built-in" in dlg.shape_msg.text().lower()
    dlg.shape_name.setText("zed")
    dlg.start_shape()
    assert capture == [True] and dlg.shape_state == "recording"
    stroke = tuple((float(i), float(i % 5)) for i in range(20))
    dlg.add_report(_hand_report("relaxed", captured=(0, ())))
    for k in (1, 1, 2, 3):  # the same capture reported twice counts once
        dlg.add_report(_hand_report("relaxed", captured=(k, stroke)))
    assert len(dlg.shape_samples) == 3 and dlg.shape_state == "done" and capture == [True, False]
    dlg.save_shape()
    assert got[0][0] == "zed" and len(got[0][1]) == 3
    assert [dlg.shapes_list.item(i).text() for i in range(dlg.shapes_list.count())] == ["ell"]


def test_controller_teach_saves_and_updates_engine(app, tmp_path):
    from curzor import paths
    from curzor.gestures.strokes import load_shapes
    from curzor.gestures.taught import load_poses, sample_of
    from curzor.hand import HandFeatures
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c.show_teach()
    dlg = c.teach_dialog
    s = sample_of(HandFeatures.from_observation(make_hand("pinch_pinky"), mirror=False))
    dlg.pose_taught.emit("rock", [s] * 25)
    assert "rock" in load_poses(tmp_path / "poses.json") and "rock" in c.engine._poses.samples
    c.engine.set_mode("presenter")
    dlg.capture_changed.emit(True)
    assert c.engine.modes.current_name == "draw" and c.engine.modes.modes["draw"].capture_only
    dlg.capture_changed.emit(False)
    assert c.engine.modes.current_name == "presenter" and not c.engine.modes.modes["draw"].capture_only
    ell = [(0.0, i / 10) for i in range(11)] + [(i / 10, 1.0) for i in range(1, 8)]
    dlg.shape_recorded.emit("ell", [ell] * 3)
    assert "ell" in load_shapes(tmp_path / "shapes.json")
    assert "ell" in {n for n, _ in c.engine._shapes.templates}
    c.show_bindings()
    box = c.bindings_dialog.table.cellWidget(0, 0)
    items = [box.itemData(i) for i in range(box.count())]
    assert "helper.pose.rock" in items and "draw.ell" in items
    dlg.pose_deleted.emit("rock")
    dlg.shape_deleted.emit("ell")
    assert "rock" not in load_poses(tmp_path / "poses.json") and "ell" not in load_shapes(tmp_path / "shapes.json")
    c.shutdown()


def test_controller_export_and_import_gestures(app, tmp_path):
    from curzor import paths
    from curzor.bindings import Binding, BindingSet, load_bindings
    from curzor.gestures.strokes import load_shapes
    from curzor.gestures.taught import load_poses, sample_of
    from curzor.hand import HandFeatures
    from curzor.profile_file import GestureSet, write_profile
    from curzor.ui.controller import Controller

    a = tmp_path / "a"
    c = Controller(app, Settings(), a / "settings.json", paths.model_path(), dry_run=True)
    out = tmp_path / "mine.curzor.json"
    c.export_profile(out)
    assert out.exists()
    s = sample_of(HandFeatures.from_observation(make_hand("pinch_pinky"), mirror=False))
    ell = [(0.0, i / 10) for i in range(11)] + [(i / 10, 1.0) for i in range(1, 8)]
    other = GestureSet(BindingSet({"Games": (Binding("helper.swipe_up", "keys", "space"),)}),
                       {"rock": [s] * 5}, {"ell": [ell] * 2})
    f = tmp_path / "games.curzor.json"
    write_profile(other, f)
    msg = c.import_profile(f, replace=False)
    assert "1 binding profile" in msg
    assert "Games" in c.engine.dispatcher.bindings.profiles and "Default" in c.engine.dispatcher.bindings.profiles
    assert "rock" in c.engine._poses.samples and "ell" in {n for n, _ in c.engine._shapes.templates}
    assert "Games" in load_bindings(a / "bindings.json").profiles
    assert "rock" in load_poses(a / "poses.json") and "ell" in load_shapes(a / "shapes.json")
    bad = tmp_path / "bad.curzor.json"
    bad.write_text("nope", encoding="utf-8")
    before = c.engine.dispatcher.bindings
    assert "isn't" in c.import_profile(bad, replace=True)
    assert c.engine.dispatcher.bindings is before  # a refused file changes nothing
    c.shutdown()


def test_keyboard_overlay_follows_the_view(app):
    from curzor.keyboard_layout import keys_for
    from curzor.keyboard_mode import KeyboardView
    from curzor.ui.keyboard_overlay import KeyboardOverlay

    ov = KeyboardOverlay()
    ov.show_view(None)
    assert not ov.isVisible()
    q = next(k for k in keys_for("letters") if k.value == "q")
    ov.show_view(KeyboardView("letters", "caps", q, (0.5, 1.5), ("hello", "help"), None))
    assert ov.isVisible() and ov.view.hovered == q
    ov.grab()
    ov.show_view(KeyboardView("symbols", "off", None, None, (), q))
    ov.grab()
    ov.show_view(None)
    assert not ov.isVisible()


def test_hud_shows_dwell_progress(app):
    from dataclasses import replace

    from curzor.ui.hud import Hud

    hud = Hud("bottom_right")
    r = report(False)
    hud.show_report(replace(r, status=replace(r.status, pause_progress=0.0, dwell_progress=0.6)))
    assert hud.gesture == "Dwell click 60%" and hud.progress == 0.6
    hud.grab()


def test_tutorial_dialog_ticks_steps_and_turns_itself_off(app, tmp_path):
    from dataclasses import replace

    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    c.set_mode("draw")
    c.show_tutorial()
    assert c.engine.modes.current_name == "cursor"  # the guide is about Cursor mode
    dlg = c.tutorial_dialog
    assert dlg.isVisible() and dlg.step_label.text().startswith("Step 1 of 7")
    r = report(False)
    for k in range(40):
        dlg.add_report(r, now=k / 30)
    assert dlg.step_label.text().startswith("Step 2 of 7")
    dlg.skip()
    assert dlg.tutorial.current.key == "click"
    dlg.add_report(replace(r, status=replace(r.status, clicks=0)), now=2.0)
    dlg.add_report(replace(r, status=replace(r.status, clicks=1)), now=2.1)
    assert dlg.tutorial.current.key == "right_click"
    for _ in range(6):
        dlg.skip()
    assert dlg.step_label.text() == "All done!" and not dlg.skip_btn.isEnabled()
    dlg.close()
    assert c.settings.ui.show_tutorial is False
    c.show_cheat_sheet()
    html = c.cheat_sheet.view.toPlainText()
    assert "Cursor mode" in html and "Play / pause" in html and "Keyboard mode" in html
    c.shutdown()


def test_tray_menu_is_short_and_keyboard_and_own_gestures_are_easy_to_find(app, tmp_path):
    from curzor import paths
    from curzor.ui.controller import Controller

    c = Controller(app, Settings(), tmp_path / "settings.json", paths.model_path(), dry_run=True)
    top = [a.text() for a in c._menu.actions() if a.text()]
    assert top[1:4] == ["Show camera view", "Keyboard (type with your hand)", "Pause (Ctrl+Alt+H)"]
    assert "Add your own gesture..." in top and "More" in top
    assert len(top) <= 11
    c.keyboard_action.trigger()
    assert c.engine.modes.current_name == "keyboard" and c.keyboard_action.isChecked()
    c.keyboard_action.trigger()
    assert c.engine.modes.current_name == "cursor" and not c.keyboard_action.isChecked()
    c._tray_activated(QtWidgets.QSystemTrayIcon.ActivationReason.Trigger)  # clicking the icon
    assert c.preview is not None and c.preview.isVisible() and c.pipeline.want_frames
    c.preview.show_report(report())
    assert c.preview.gesture.text() == "Cursor: Move"
    c.preview.close()
    c._pose_taught("thumbs up", [make_hand("fist").landmarks] * 3)
    assert c.settings.gestures.taught_poses  # teaching a pose turns recognition on
    c.shutdown()


def test_camera_view_opens_at_start_unless_turned_off(app, tmp_path, monkeypatch):
    from curzor import paths
    from curzor.ui.controller import Controller

    for show in (True, False):
        s = Settings().with_value("ui", "show_preview", show).with_value("ui", "show_tutorial", False)
        c = Controller(app, s, tmp_path / "settings.json", paths.model_path(), dry_run=True)
        monkeypatch.setattr(c.pipeline, "start", lambda: None)
        c.start()
        assert (c.preview is not None and c.preview.isVisible()) is show
        if c.preview is not None:
            c.preview.close()
        c.shutdown()
