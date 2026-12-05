"""Guided calibration of the active region (two corners, about ten seconds)."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from curzor.calibration import region_from_corners, robust_point
from curzor.config import Settings
from curzor.hand import HandFeatures
from curzor.pipeline import FrameReport

SETTLE_S = 1.0   # time to get the hand into place
SAMPLE_S = 1.5   # time the position is sampled for

STEPS = [
    ("Move your hand to the TOP-LEFT of the area where it feels comfortable, and hold it there.", "top_left"),
    ("Now move it to the BOTTOM-RIGHT of that comfortable area, and hold it there.", "bottom_right"),
]


class CalibrationDialog(QDialog):
    finished_region = Signal(dict)
    sampling_changed = Signal(bool)  # True while hand positions are measured (the cursor is paused then)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - calibrate the active region")
        self.settings = settings
        self.text = QLabel("Curzor will map the area your hand comfortably covers onto the whole screen.\n"
                           "The cursor pauses while your hand positions are measured. Press Start when you are ready.")
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(self.start)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(self.start_btn)
        row.addStretch(1)
        row.addWidget(self.apply_btn)
        row.addWidget(cancel)
        lay = QVBoxLayout(self)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.bar)
        lay.addLayout(row)
        self.resize(480, 220)
        self.step = -1
        self.samples: dict[str, list[tuple[float, float]]] = {}
        self.result: dict[str, float] | None = None
        self.step_start = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._tick)
        self.finished.connect(lambda _r: self._end_sampling())

    def _end_sampling(self) -> None:
        if self.timer.isActive() or self.step >= 0:
            self.timer.stop()
            self.step = -1
            self.sampling_changed.emit(False)

    def start(self) -> None:
        self.samples = {name: [] for _, name in STEPS}
        self.result = None
        self.apply_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self._begin_step(0)
        self.timer.start()
        self.sampling_changed.emit(True)

    def _begin_step(self, i: int) -> None:
        self.step = i
        self.step_start = time.perf_counter()
        self.text.setText(STEPS[i][0])

    def add_report(self, r: FrameReport) -> None:
        if self.step < 0 or not r.hands:
            return
        elapsed = time.perf_counter() - self.step_start
        if SETTLE_S <= elapsed <= SETTLE_S + SAMPLE_S:
            obs = max(r.hands, key=lambda h: h.score)
            f = HandFeatures.from_observation(obs, self.settings.camera.mirror)
            self.samples[STEPS[self.step][1]].append(f.anchor_norm(self.settings.cursor.anchor))

    def _tick(self) -> None:
        elapsed = time.perf_counter() - self.step_start
        self.bar.setValue(int(min(1.0, elapsed / (SETTLE_S + SAMPLE_S)) * 100))
        if elapsed < SETTLE_S + SAMPLE_S:
            return
        name = STEPS[self.step][1]
        if len(self.samples[name]) < 5:
            self._end_sampling()
            self.start_btn.setEnabled(True)
            self.text.setText("Curzor could not see your hand clearly. Check the camera preview and try again.")
            return
        if self.step + 1 < len(STEPS):
            self._begin_step(self.step + 1)
            return
        self._end_sampling()
        tl = robust_point(self.samples["top_left"])
        br = robust_point(self.samples["bottom_right"])
        self.result = region_from_corners(tl, br)
        self.text.setText(
            "Done. New active region: centre ({region_center_x:.2f}, {region_center_y:.2f}), "
            "size {region_width:.2f} x {region_height:.2f} of the camera image.\nPress Apply to use it."
            .format(**self.result))
        self.apply_btn.setEnabled(True)
        self.start_btn.setText("Again")
        self.start_btn.setEnabled(True)

    def _apply(self) -> None:
        if self.result:
            self.finished_region.emit(self.result)
        self.accept()
