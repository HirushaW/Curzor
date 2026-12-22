"""Teach gestures: record a hand pose or a drawn shape (Phase C, teach-ui).

Pose: name it, pick the hand, Start -> 2 s countdown -> 2 s recording (the cursor is paused) ->
similarity warnings -> Save. Shape: name it, Start -> Draw mode records strokes without running
them -> draw it 3 times -> Save. The controller stores what is saved and updates the engine.
"""

from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from curzor.config import Settings
from curzor.gestures.strokes import BUILTIN_SHAPES
from curzor.gestures.taught import MAX_SAMPLES, PoseLibrary, sample_of, similarity_warnings, valid_pose_name
from curzor.hand import HandFeatures
from curzor.pipeline import FrameReport

COUNTDOWN_S = 2.0
POSE_SAMPLE_S = 2.0
MIN_POSE_SAMPLES = 20
SHAPE_SAMPLES = 3
NAME_RULE = "Use 1–30 lower-case letters, digits, _ or - as the name (for example: rock)."


class TeachDialog(QDialog):
    pose_taught = Signal(str, object)     # name, list of (21, 3) samples
    pose_deleted = Signal(str)
    shape_recorded = Signal(str, object)  # name, list of strokes
    shape_deleted = Signal(str)
    sampling_changed = Signal(bool)       # pose recording: pause the cursor
    capture_changed = Signal(bool)        # shape recording: Draw mode captures strokes

    def __init__(self, settings: Settings, library: PoseLibrary, user_shapes: list[str]) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - teach gestures")
        self.settings = settings
        self.library = library
        self.state = "idle"
        self.shape_state = "idle"
        self.samples: list[np.ndarray] = []
        self._hands: list[HandFeatures] = []
        self._started = 0.0
        self.shape_samples: list[list[tuple[float, float]]] = []
        self._last_capture: tuple | None = None

        tabs = QTabWidget()
        tabs.addTab(self._pose_tab(), "Teach a pose")
        tabs.addTab(self._shape_tab(), "Record a shape")
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs, 1)
        lay.addLayout(row)
        self.resize(520, 440)
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(lambda: self.tick(time.perf_counter()))
        self.finished.connect(lambda _r: self._stop_all())
        self.set_library(library)
        self.set_user_shapes(user_shapes)

    # ------------------------------------------------------------------ layout
    def _pose_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.pose_name = QLineEdit()
        self.pose_name.setPlaceholderText("rock")
        form.addRow("Name:", self.pose_name)
        self.hand_box = QComboBox()
        self.hand_box.addItem("Cursor hand", "dominant")
        self.hand_box.addItem("Helper hand (two-hand mode)", "helper")
        form.addRow("Hand:", self.hand_box)
        self.pose_msg = QLabel("Name the pose, press Start, then hold the pose still in view of the camera.")
        self.pose_msg.setWordWrap(True)
        form.addRow(self.pose_msg)
        btns = QHBoxLayout()
        self.start_pose_btn = QPushButton("Start")
        self.start_pose_btn.clicked.connect(lambda: self.start_pose())
        self.save_pose_btn = QPushButton("Save pose")
        self.save_pose_btn.setEnabled(False)
        self.save_pose_btn.clicked.connect(self.save_pose)
        btns.addWidget(self.start_pose_btn)
        btns.addWidget(self.save_pose_btn)
        btns.addStretch(1)
        form.addRow(btns)
        self.poses_list = QListWidget()
        form.addRow("Taught poses:", self.poses_list)
        delete = QPushButton("Delete selected pose")
        delete.clicked.connect(self._delete_pose)
        form.addRow("", delete)
        return w

    def _shape_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.shape_name = QLineEdit()
        self.shape_name.setPlaceholderText("letter_c")
        form.addRow("Name:", self.shape_name)
        self.shape_msg = QLabel(f"Name the shape and press Start. Then pinch thumb and index, draw the shape, "
                                f"and open the pinch. Do this {SHAPE_SAMPLES} times. Nothing runs while recording.")
        self.shape_msg.setWordWrap(True)
        form.addRow(self.shape_msg)
        btns = QHBoxLayout()
        self.start_shape_btn = QPushButton("Start")
        self.start_shape_btn.clicked.connect(self.start_shape)
        self.save_shape_btn = QPushButton("Save shape")
        self.save_shape_btn.setEnabled(False)
        self.save_shape_btn.clicked.connect(self.save_shape)
        cancel = QPushButton("Cancel recording")
        cancel.clicked.connect(self._stop_shape)
        for b in (self.start_shape_btn, self.save_shape_btn, cancel):
            btns.addWidget(b)
        btns.addStretch(1)
        form.addRow(btns)
        self.shapes_list = QListWidget()
        form.addRow("Your shapes:", self.shapes_list)
        delete = QPushButton("Delete selected shape")
        delete.clicked.connect(self._delete_shape)
        form.addRow("", delete)
        return w

    def set_library(self, library: PoseLibrary) -> None:
        self.library = library
        self.poses_list.clear()
        self.poses_list.addItems(sorted(library.samples))

    def set_user_shapes(self, names: list[str]) -> None:
        self.shapes_list.clear()
        self.shapes_list.addItems(sorted(names))

    # ------------------------------------------------------------------- poses
    def start_pose(self, now: float | None = None) -> None:
        name = self.pose_name.text().strip()
        if not valid_pose_name(name):
            self.pose_msg.setText(NAME_RULE)
            return
        self.state, self._started = "countdown", time.perf_counter() if now is None else now
        self.samples, self._hands = [], []
        self.save_pose_btn.setEnabled(False)
        self.start_pose_btn.setEnabled(False)
        self.pose_msg.setText(f"Get the pose ready... recording starts in {COUNTDOWN_S:.0f} s.")
        self.timer.start()

    def tick(self, now: float) -> None:
        if self.state == "countdown" and now - self._started >= COUNTDOWN_S:
            self.state = "recording"
            self.pose_msg.setText("Recording: hold the pose still.")
            self.sampling_changed.emit(True)
        elif self.state == "recording" and now - self._started >= COUNTDOWN_S + POSE_SAMPLE_S:
            self.state = "done"
            self.timer.stop()
            self.sampling_changed.emit(False)
            self.start_pose_btn.setEnabled(True)
            self._judge_pose()

    def _judge_pose(self) -> None:
        if len(self.samples) < MIN_POSE_SAMPLES:
            who = "helper hand" if self.hand_box.currentData() == "helper" else "cursor hand"
            self.pose_msg.setText(f"Curzor saw your {who} in only {len(self.samples)} frames. Keep it in view "
                                  "and press Start again." + (" Two-hand mode must be on for the helper hand."
                                                              if who == "helper hand" else ""))
            self.samples = []
            return
        name = self.pose_name.text().strip()
        others = PoseLibrary({n: s for n, s in self.library.samples.items() if n != name})
        warnings = similarity_warnings(others, self._hands, self.settings)
        lead = (f"Recorded {len(self.samples)} samples. "
                + ("Replaces your pose of the same name. " if name in self.library.samples else ""))
        self.pose_msg.setText(lead + (" ".join(warnings) if warnings else "Looks distinct. Press Save."))
        self.save_pose_btn.setEnabled(True)

    def save_pose(self) -> None:
        if self.state != "done" or len(self.samples) < MIN_POSE_SAMPLES:
            return
        self.pose_taught.emit(self.pose_name.text().strip(), list(self.samples))
        self.save_pose_btn.setEnabled(False)
        self.pose_msg.setText("Saved. Bind it in Gesture bindings (turn on Taught poses in Settings > Gestures).")
        self.state = "idle"

    def _delete_pose(self) -> None:
        item = self.poses_list.currentItem()
        if item is not None:
            self.pose_deleted.emit(item.text())

    # ------------------------------------------------------------------ shapes
    def start_shape(self) -> None:
        name = self.shape_name.text().strip()
        if not valid_pose_name(name):
            self.shape_msg.setText(NAME_RULE)
            return
        if name in BUILTIN_SHAPES:
            self.shape_msg.setText(f"'{name}' is a built-in shape. Choose another name.")
            return
        self.shape_state, self.shape_samples, self._last_capture = "recording", [], None
        self.save_shape_btn.setEnabled(False)
        self.start_shape_btn.setEnabled(False)
        self.shape_msg.setText(f"Draw '{name}' now: 0 of {SHAPE_SAMPLES}.")
        self.capture_changed.emit(True)

    def _stop_shape(self) -> None:
        if self.shape_state == "recording":
            self.shape_state = "idle"
            self.capture_changed.emit(False)
        self.start_shape_btn.setEnabled(True)

    def save_shape(self) -> None:
        if self.shape_state != "done" or len(self.shape_samples) < SHAPE_SAMPLES:
            return
        self.shape_recorded.emit(self.shape_name.text().strip(), list(self.shape_samples))
        self.save_shape_btn.setEnabled(False)
        self.shape_state = "idle"
        self.shape_msg.setText("Saved. Bind it in Gesture bindings, then draw it in Draw mode.")

    def _delete_shape(self) -> None:
        item = self.shapes_list.currentItem()
        if item is not None:
            self.shape_deleted.emit(item.text())

    # ------------------------------------------------------------------ frames
    def add_report(self, r: FrameReport, now: float | None = None) -> None:
        if self.state == "recording" and len(self.samples) < MAX_SAMPLES:
            idx = r.status.helper_index if self.hand_box.currentData() == "helper" else r.status.dominant_index
            if 0 <= idx < len(r.hands):
                h = HandFeatures.from_observation(r.hands[idx], self.settings.camera.mirror,
                                                  self.settings.tracking.swap_handedness)
                self.samples.append(sample_of(h))
                self._hands.append(h)
        if self.shape_state == "recording":
            key = (r.status.captured_id, r.status.captured_stroke)
            if self._last_capture is None:
                self._last_capture = key  # whatever was captured before Start doesn't count
            elif key != self._last_capture and r.status.captured_stroke:
                self._last_capture = key
                self.shape_samples.append(list(r.status.captured_stroke))
                n = len(self.shape_samples)
                self.shape_msg.setText(f"Draw '{self.shape_name.text().strip()}' now: {n} of {SHAPE_SAMPLES}.")
                if n >= SHAPE_SAMPLES:
                    self.shape_state = "done"
                    self.capture_changed.emit(False)
                    self.start_shape_btn.setEnabled(True)
                    self.save_shape_btn.setEnabled(True)
                    self.shape_msg.setText(f"Got {SHAPE_SAMPLES} drawings. Press Save.")

    def _stop_all(self) -> None:
        if self.state in ("countdown", "recording"):
            if self.state == "recording":
                self.sampling_changed.emit(False)
            self.state = "idle"
            self.timer.stop()
            self.start_pose_btn.setEnabled(True)
        self._stop_shape()
