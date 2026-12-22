"""Getting started (Phase E): walks through each basic gesture and ticks it off when Curzor sees it."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout

from curzor.config import Settings
from curzor.pipeline import FrameReport
from curzor.tutorial import Tutorial, steps_for


class TutorialDialog(QDialog):
    closed = Signal()  # finished or closed: don't show it at start-up again

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - getting started")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.tutorial = Tutorial(steps_for(settings))
        self.step_label = QLabel()
        f = self.step_label.font()
        f.setPointSizeF(f.pointSizeF() * 1.3)
        f.setBold(True)
        self.step_label.setFont(f)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.list = QListWidget()
        self.list.setEnabled(False)
        self.skip_btn = QPushButton("Skip this step")
        self.skip_btn.clicked.connect(self.skip)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addWidget(self.skip_btn)
        row.addStretch(1)
        row.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.step_label)
        lay.addWidget(self.text)
        lay.addWidget(self.list, 1)
        lay.addLayout(row)
        self.resize(460, 380)
        self.finished.connect(lambda _r: self.closed.emit())
        self._render()

    def _render(self) -> None:
        tut = self.tutorial
        self.list.clear()
        for i, s in enumerate(tut.steps):
            mark = "✓" if i < tut.index else ("▶" if i == tut.index else "  ")
            self.list.addItem(f"{mark}  {s.title}")
        if tut.done:
            self.step_label.setText("All done!")
            self.text.setText("That's everything you need for everyday use. The tray menu has a gesture cheat "
                              "sheet, settings, and this guide again.")
            self.skip_btn.setEnabled(False)
        else:
            step = tut.current
            assert step is not None
            self.step_label.setText(f"Step {tut.index + 1} of {len(tut.steps)}: {step.title}")
            self.text.setText(step.text)
            self.skip_btn.setEnabled(True)

    def skip(self) -> None:
        self.tutorial.skip()
        self._render()

    def add_report(self, r: FrameReport, now: float | None = None) -> None:
        before = self.tutorial.index
        self.tutorial.feed(r.status, time.perf_counter() if now is None else now)
        if self.tutorial.index != before:
            self._render()
