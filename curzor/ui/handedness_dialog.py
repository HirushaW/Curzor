"""Guided left/right calibration: "raise your right hand" (about three seconds)."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from curzor.calibration import swap_from_labels
from curzor.pipeline import FrameReport

SETTLE_S = 1.0   # time to get the hand into place
SAMPLE_S = 1.5   # time the label is sampled for

INTRO = ("Curzor needs to know which of your hands is which.\n"
         "Raise your RIGHT hand only, palm toward the camera, and keep your left hand out of view.\n"
         "The cursor pauses while Curzor looks. Press Start when you are ready.")


class HandednessDialog(QDialog):
    finished_swap = Signal(bool)     # the new value for "swap left/right labels"
    sampling_changed = Signal(bool)  # True while the hand is being looked at (the cursor is paused then)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - calibrate left/right hands")
        self.text = QLabel(INTRO)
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
        self.sampling = False
        self.labels: list[str] = []
        self.two_hand_frames = 0
        self.result: bool | None = None
        self.step_start = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._tick)
        self.finished.connect(lambda _r: self._end_sampling())

    def _end_sampling(self) -> None:
        if self.timer.isActive() or self.sampling:
            self.timer.stop()
            self.sampling = False
            self.sampling_changed.emit(False)

    def start(self) -> None:
        self.labels = []
        self.two_hand_frames = 0
        self.result = None
        self.apply_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.text.setText("Raise your RIGHT hand only and hold it still...")
        self.step_start = time.perf_counter()
        self.sampling = True
        self.timer.start()
        self.sampling_changed.emit(True)

    def add_report(self, r: FrameReport) -> None:
        if not self.sampling or not r.hands:
            return
        elapsed = time.perf_counter() - self.step_start
        if SETTLE_S <= elapsed <= SETTLE_S + SAMPLE_S:
            if len(r.hands) == 1:
                self.labels.append(r.hands[0].handedness)  # the model's own label, before any swap
            else:
                self.two_hand_frames += 1

    def _tick(self) -> None:
        elapsed = time.perf_counter() - self.step_start
        self.bar.setValue(int(min(1.0, elapsed / (SETTLE_S + SAMPLE_S)) * 100))
        if elapsed < SETTLE_S + SAMPLE_S:
            return
        self._end_sampling()
        self.start_btn.setText("Again")
        self.start_btn.setEnabled(True)
        self.result = swap_from_labels(self.labels, raised="Right")
        if self.result is None:
            if self.two_hand_frames > len(self.labels):
                self.text.setText("Curzor saw two hands. Keep your left hand out of view and try again.")
            else:
                self.text.setText("Curzor could not see your right hand clearly. "
                                  "Check the camera preview and try again.")
            return
        if self.result:
            self.text.setText("Done. This camera shows your hands the other way round, so Curzor will swap "
                              "the left/right labels.\nPress Apply to use it.")
        else:
            self.text.setText("Done. Curzor already tells your hands apart correctly, so no swap is needed.\n"
                              "Press Apply to use it.")
        self.apply_btn.setEnabled(True)

    def _apply(self) -> None:
        if self.result is not None:
            self.finished_swap.emit(self.result)
        self.accept()
