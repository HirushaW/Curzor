"""The "raise your right hand" check: are Curzor's left/right labels the right way round?"""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from curzor.config import Settings
from curzor.hand import HandFeatures
from curzor.pipeline import FrameReport
from curzor.roles import handedness_verdict

SETTLE_S = 1.0
SAMPLE_S = 1.5


class HandednessDialog(QDialog):
    swap_requested = Signal(bool)  # the new value for tracking.swap_handedness

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - check left and right hands")
        self.settings = settings
        self.text = QLabel("Show only your RIGHT hand to the camera, palm open, and press Start.\n"
                           "Curzor checks that it calls this hand your right hand.")
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(self.start)
        self.fix_btn = QPushButton("Fix it")
        self.fix_btn.setEnabled(False)
        self.fix_btn.clicked.connect(self._fix)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(self.start_btn)
        row.addStretch(1)
        row.addWidget(self.fix_btn)
        row.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.bar)
        lay.addLayout(row)
        self.resize(460, 200)
        self.sampling = False
        self.labels: list[str] = []
        self.verdict: str | None = None
        self.step_start = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._tick)
        self.finished.connect(lambda _r: self._stop())

    def start(self) -> None:
        self.labels = []
        self.verdict = None
        self.fix_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self.sampling = True
        self.step_start = time.monotonic()
        self.text.setText("Hold your right hand up, still...")
        self.timer.start()

    def _stop(self) -> None:
        self.timer.stop()
        self.sampling = False

    def add_report(self, r: FrameReport) -> None:
        if not self.sampling or len(r.hands) != 1:  # only one hand may be in view
            return
        elapsed = time.monotonic() - self.step_start
        if SETTLE_S <= elapsed <= SETTLE_S + SAMPLE_S:
            t = self.settings.tracking
            f = HandFeatures.from_observation(r.hands[0], self.settings.camera.mirror, t.swap_handedness)
            self.labels.append(f.handedness)

    def _tick(self) -> None:
        elapsed = time.monotonic() - self.step_start
        self.bar.setValue(int(min(1.0, elapsed / (SETTLE_S + SAMPLE_S)) * 100))
        if elapsed < SETTLE_S + SAMPLE_S:
            return
        self._stop()
        self.verdict = handedness_verdict(self.labels, "Right")
        self.start_btn.setText("Again")
        self.start_btn.setEnabled(True)
        self.text.setText({
            "retry": "Curzor could not see exactly one hand clearly. Try again with only your right hand in view.",
            "ok": "All good: Curzor sees this as your right hand.",
            "unsure": "Curzor was not sure (the labels kept changing). Try again with better light, "
                      "your hand further from the edge of the picture.",
            "swap": "Curzor had your hands the wrong way round. Press Fix it to swap left and right.",
        }[self.verdict])
        self.fix_btn.setEnabled(self.verdict == "swap")

    def _fix(self) -> None:
        self.swap_requested.emit(not self.settings.tracking.swap_handedness)
        self.fix_btn.setEnabled(False)
        self.text.setText("Fixed. Press Again to check.")
