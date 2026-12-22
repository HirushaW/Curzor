"""Settings window, generated from the metadata in config.py.

Every change applies immediately (so you can feel it while moving your hand) and is saved
to disk shortly after. A "Test area" tab has targets to try clicks, double clicks, right
clicks, dragging and scrolling without risking anything in other apps.
"""

from __future__ import annotations

from dataclasses import fields
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from curzor import __version__
from curzor.config import GROUP_TITLES, GROUPS, Settings

CHOICE_LABELS = {
    "absolute": "Absolute (region = screen)",
    "relative": "Relative (like a trackpad)",
    "index_tip": "Index fingertip (recommended)",
    "index_knuckle": "Index knuckle (moves least when you tap)",
    "palm_center": "Palm centre",
    "any": "Any hand",
    "right": "Right hand",
    "left": "Left hand",
    "top_left": "Top left",
    "top_right": "Top right",
    "bottom_left": "Bottom left",
    "bottom_right": "Bottom right",
}


class NumberField(QWidget):
    """A slider and a spin box kept in sync."""

    changed = Signal(object)

    def __init__(self, value: float, lo: float, hi: float, step: float, is_int: bool, unit: str) -> None:
        super().__init__()
        self.lo, self.hi, self.step, self.is_int = lo, hi, step or (1 if is_int else 0.01), is_int
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(1, round((hi - lo) / self.step)))
        if is_int:
            self.spin: QSpinBox | QDoubleSpinBox = QSpinBox()
            self.spin.setRange(int(lo), int(hi))
            self.spin.setSingleStep(int(self.step))
        else:
            self.spin = QDoubleSpinBox()
            decimals = max(0, len(f"{self.step:.6f}".rstrip("0").split(".")[1]))
            self.spin.setDecimals(decimals)
            self.spin.setRange(lo, hi)
            self.spin.setSingleStep(self.step)
        if unit:
            self.spin.setSuffix(f" {unit}")
        self.spin.setMinimumWidth(96)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        self._syncing = False
        self.set_value(value)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def set_value(self, value: float) -> None:
        self._syncing = True
        self.spin.setValue(value)
        self.slider.setValue(round((value - self.lo) / self.step))
        self._syncing = False

    def value(self) -> Any:
        return self.spin.value()

    def _from_slider(self, pos: int) -> None:
        if self._syncing:
            return
        v = self.lo + pos * self.step
        v = int(round(v)) if self.is_int else round(v, 6)
        self._syncing = True
        self.spin.setValue(v)
        self._syncing = False
        self.changed.emit(self.spin.value())

    def _from_spin(self, v: float) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.slider.setValue(round((v - self.lo) / self.step))
        self._syncing = False
        self.changed.emit(v)


class TestArea(QWidget):
    """Safe targets for trying gestures."""

    def __init__(self) -> None:
        super().__init__()
        self.clicks = self.doubles = self.rights = 0
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Try your gestures here. Nothing on this tab changes any setting."))
        self.button = QPushButton("Click me (thumb + index pinch)")
        self.button.setMinimumHeight(56)
        self.button.clicked.connect(self._clicked)
        self.button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.button.customContextMenuRequested.connect(self._right)
        lay.addWidget(self.button)
        self.counts = QLabel()
        lay.addWidget(self.counts)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        lay.addWidget(QLabel("Drag this slider (hold the pinch, move, release):"))
        lay.addWidget(self.slider)
        lay.addWidget(QLabel("Scroll this text (index + middle finger up, move hand up/down):"))
        text = QPlainTextEdit("\n".join(f"Line {i}: scroll me with two fingers." for i in range(1, 201)))
        text.setReadOnly(True)
        lay.addWidget(text, 1)
        self._update()

    def _clicked(self) -> None:
        self.clicks += 1
        self._update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.doubles += 1
        self._update()
        super().mouseDoubleClickEvent(event)

    def _right(self, _pos) -> None:
        self.rights += 1
        self._update()

    def _update(self) -> None:
        self.counts.setText(f"Clicks: {self.clicks}    Right clicks: {self.rights}    "
                            f"Double clicks on the background: {self.doubles}")


class SettingsDialog(QDialog):
    settings_changed = Signal(object)
    calibrate_requested = Signal()
    handedness_requested = Signal()
    bindings_requested = Signal()
    teach_requested = Signal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.setWindowTitle(f"Curzor {__version__} - Settings")
        self.settings = settings
        self.editors: dict[tuple[str, str], QWidget] = {}
        self.tabs = QTabWidget()
        for group in GROUPS:
            self.tabs.addTab(self._group_tab(group), GROUP_TITLES[group])
        self.test_area = TestArea()
        self.tabs.addTab(self.test_area, "Test area")

        hint = QLabel("Ctrl+Alt+H pauses or resumes Curzor at any time. Changes apply immediately.")
        hint.setWordWrap(True)
        reset_tab = QPushButton("Reset this tab")
        reset_tab.clicked.connect(self._reset_tab)
        reset_all = QPushButton("Reset everything")
        reset_all.clicked.connect(self._reset_all)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addWidget(reset_tab)
        buttons.addWidget(reset_all)
        buttons.addStretch(1)
        buttons.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs, 1)
        lay.addWidget(hint)
        lay.addLayout(buttons)
        self.resize(640, 620)

        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(60)  # coalesce slider drags
        self._emit_timer.timeout.connect(lambda: self.settings_changed.emit(self.settings))

    def _group_tab(self, group: str) -> QWidget:
        cls = GROUPS[group]
        inner = QWidget()
        form = QFormLayout(inner)
        current = getattr(self.settings, group)
        for f in fields(cls):
            m = f.metadata
            value = getattr(current, f.name)
            if isinstance(value, bool):
                ed: QWidget = QCheckBox()
                ed.setChecked(value)
                ed.toggled.connect(lambda v, g=group, k=f.name: self._set(g, k, v))
            elif m["choices"]:
                ed = QComboBox()
                for c in m["choices"]:
                    ed.addItem(CHOICE_LABELS.get(c, c), c)
                ed.setCurrentIndex(max(0, ed.findData(str(value))))
                is_int = isinstance(value, int)
                ed.currentIndexChanged.connect(
                    lambda _i, g=group, k=f.name, e=ed, n=is_int: self._set(g, k, int(e.currentData()) if n else e.currentData()))
            else:
                ed = NumberField(value, m["min"], m["max"], m["step"], isinstance(value, int), m["unit"])
                ed.changed.connect(lambda v, g=group, k=f.name: self._set(g, k, v))
            if m["help"]:
                ed.setToolTip(m["help"])
            label = QLabel(m["label"])
            if m["help"]:
                label.setToolTip(m["help"])
            form.addRow(label, ed)
            self.editors[(group, f.name)] = ed
        if group == "cursor":
            btn = QPushButton("Calibrate the active region...")
            btn.clicked.connect(self.calibrate_requested.emit)
            form.addRow("", btn)
        if group == "tracking":
            btn = QPushButton("Calibrate left/right hands...")
            btn.setToolTip("Raise your right hand: Curzor checks whether it mixes up left and right.")
            btn.clicked.connect(self.handedness_requested.emit)
            form.addRow("", btn)
        if group == "gestures":
            btn = QPushButton("Gesture bindings...")
            btn.setToolTip("Choose what each finger pinch, swipe and knob turn does, per app.")
            btn.clicked.connect(self.bindings_requested.emit)
            form.addRow("", btn)
            teach = QPushButton("Teach gestures...")
            teach.setToolTip("Teach your own hand poses and drawn shapes.")
            teach.clicked.connect(self.teach_requested.emit)
            form.addRow("", teach)
        scroll = QScrollArea()
        scroll.setWidget(inner)
        scroll.setWidgetResizable(True)
        return scroll

    def _set(self, group: str, key: str, value: Any) -> None:
        try:
            new = self.settings.with_value(group, key, value)
        except (TypeError, ValueError):
            return
        self.settings = new
        self._sync_editors()  # invariant repairs (e.g. pinch thresholds) show up in the UI
        self._emit_timer.start()

    def set_settings(self, settings: Settings) -> None:
        self.settings = settings
        self._sync_editors()

    def _sync_editors(self) -> None:
        for (group, key), ed in self.editors.items():
            v = getattr(getattr(self.settings, group), key)
            ed.blockSignals(True)
            try:
                if isinstance(ed, QCheckBox):
                    ed.setChecked(v)
                elif isinstance(ed, QComboBox):
                    ed.setCurrentIndex(max(0, ed.findData(str(v))))
                elif isinstance(ed, NumberField):
                    if ed.value() != v:
                        ed.set_value(v)
            finally:
                ed.blockSignals(False)

    def _reset_tab(self) -> None:
        idx = self.tabs.currentIndex()
        groups = list(GROUPS)
        if idx >= len(groups):
            return
        group = groups[idx]
        defaults = getattr(Settings(), group)
        s = self.settings
        for f in fields(GROUPS[group]):
            s = s.with_value(group, f.name, getattr(defaults, f.name))
        self.settings = s
        self._sync_editors()
        self.settings_changed.emit(self.settings)

    def _reset_all(self) -> None:
        self.settings = Settings()
        self._sync_editors()
        self.settings_changed.emit(self.settings)
