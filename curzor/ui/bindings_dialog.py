"""Edit gesture bindings: a gesture -> command table per profile, and which app picks which profile.

Nothing changes until Save. Rows that would be dropped on load (unknown keys, an unsafe launch
target, the same gesture twice in one profile) are listed in red, and Save stays disabled until
they are fixed, so what the user sees is exactly what runs.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
)

from curzor.bindings import DEFAULT, TRIGGERS, Binding, BindingSet, trigger_label
from curzor.commands import COMMANDS, build_actions

ARG_HINTS = {"keys": "e.g. ctrl+shift+t", "target": "e.g. notepad.exe, a file, or https://..."}
MAX_PROFILE_NAME = 40


class BindingsDialog(QDialog):
    saved = Signal(object)  # BindingSet

    def __init__(self, bindings: BindingSet, parent=None, extra_triggers: tuple[str, ...] = ()) -> None:
        super().__init__(parent)
        self.extra_triggers = tuple(extra_triggers)  # taught poses, drawn shapes
        self.setWindowTitle("Curzor gesture bindings")
        self.resize(760, 560)
        self._rows: dict[str, list[tuple[str, str, str]]] = {}
        self._current = DEFAULT
        self._loading = False

        lay = QVBoxLayout(self)
        intro = QLabel("Bindings work in Cursor mode, with Finger pinches or Swipes and knob turned on in "
                       "Settings > Gestures. Risky commands (close window, lock) need the gesture twice.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        top = QHBoxLayout()
        top.addWidget(QLabel("Profile:"))
        self.profile_box = QComboBox()
        self.profile_box.currentTextChanged.connect(self._profile_changed)
        top.addWidget(self.profile_box, 1)
        new_btn = QPushButton("New profile...")
        new_btn.clicked.connect(self._ask_new_profile)
        top.addWidget(new_btn)
        self.remove_profile_btn = QPushButton("Remove profile")
        self.remove_profile_btn.clicked.connect(self.remove_profile)
        top.addWidget(self.remove_profile_btn)
        lay.addLayout(top)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Gesture", "Command", "Argument"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table, 1)
        rows = QHBoxLayout()
        add = QPushButton("Add binding")
        add.clicked.connect(self.add_row)
        rows.addWidget(add)
        rem = QPushButton("Remove selected")
        rem.clicked.connect(self.remove_row)
        rows.addWidget(rem)
        rows.addStretch(1)
        lay.addLayout(rows)

        apps_box = QGroupBox("Switch profile automatically when this app is in front")
        apps_lay = QVBoxLayout(apps_box)
        self.apps = QTableWidget(0, 2)
        self.apps.setHorizontalHeaderLabels(["Program file (e.g. powerpnt.exe)", "Profile"])
        self.apps.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.apps.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.apps.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.apps.verticalHeader().setVisible(False)
        self.apps.setMaximumHeight(140)
        apps_lay.addWidget(self.apps)
        app_btns = QHBoxLayout()
        add_app = QPushButton("Add app")
        add_app.clicked.connect(lambda: self.add_app("", self._current))
        app_btns.addWidget(add_app)
        rem_app = QPushButton("Remove selected app")
        rem_app.clicked.connect(self.remove_app)
        app_btns.addWidget(rem_app)
        app_btns.addStretch(1)
        apps_lay.addLayout(app_btns)
        lay.addWidget(apps_box)

        self.problem_label = QLabel()
        self.problem_label.setWordWrap(True)
        self.problem_label.setStyleSheet("color: #c0392b;")
        lay.addWidget(self.problem_label)
        btns = QHBoxLayout()
        btns.addStretch(1)
        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self.save)
        btns.addWidget(self.save_btn)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        btns.addWidget(close)
        lay.addLayout(btns)

        self.set_bindings(bindings)

    # ------------------------------------------------------------------ model
    def set_bindings(self, b: BindingSet) -> None:
        self._loading = True
        self._rows = {name: [(x.trigger, x.command, x.arg) for x in rows] for name, rows in b.profiles.items()}
        self._rows.setdefault(DEFAULT, [])
        self.profile_box.blockSignals(True)
        self.profile_box.clear()
        self.profile_box.addItems(list(self._rows))
        self.profile_box.setCurrentText(DEFAULT)
        self.profile_box.blockSignals(False)
        self._current = DEFAULT
        self._fill_table()
        self.apps.setRowCount(0)
        for exe, prof in b.apps.items():
            self._append_app(exe, prof)
        self._loading = False
        self._validate()

    def current_bindings(self) -> BindingSet:
        self._store()
        profiles = {name: tuple(Binding(t, c, a if COMMANDS[c].arg else "") for t, c, a in rows)
                    for name, rows in self._rows.items()}
        apps: dict[str, str] = {}
        for exe, prof in self._app_rows():
            if exe and prof in profiles:
                apps[exe] = prof
        return BindingSet(profiles, apps)

    def problems(self) -> list[str]:
        self._store()
        out: list[str] = []
        for name, rows in self._rows.items():
            seen: set[str] = set()
            for i, (trig, cmd, arg) in enumerate(rows, start=1):
                where = f"{name}, row {i}"
                spec = COMMANDS[cmd]
                if trig in seen:
                    out.append(f"{where}: {trigger_label(trig)} is used twice in this profile.")
                seen.add(trig)
                if not build_actions(cmd, arg if spec.arg else ""):
                    if not arg:
                        out.append(f"{where}: {spec.label} needs an argument ({ARG_HINTS[spec.arg]}).")
                    elif spec.arg == "keys":
                        out.append(f"{where}: '{arg}' is not a shortcut Curzor knows (use names like ctrl+shift+t).")
                    else:
                        out.append(f"{where}: '{arg}' can't be opened safely (no options, only http/https links).")
        seen_exe: set[str] = set()
        for i, (exe, _prof) in enumerate(self._app_rows(), start=1):
            if not exe:
                out.append(f"App row {i}: type the program file name, e.g. powerpnt.exe.")
            elif exe in seen_exe:
                out.append(f"App row {i}: {exe} is listed twice.")
            seen_exe.add(exe)
        return out

    # ------------------------------------------------------------------ rows
    def _fill_table(self) -> None:
        was = self._loading
        self._loading = True
        self.table.setRowCount(0)
        for trig, cmd, arg in self._rows.get(self._current, []):
            self._append_row(trig, cmd, arg)
        self._loading = was
        self.remove_profile_btn.setEnabled(self._current != DEFAULT)

    def _append_row(self, trig: str, cmd: str, arg: str) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        tbox = QComboBox()
        for t in TRIGGERS + self.extra_triggers + ((trig,) if trig not in TRIGGERS + self.extra_triggers else ()):
            tbox.addItem(trigger_label(t), t)
        cbox = QComboBox()
        for cid, spec in COMMANDS.items():
            cbox.addItem(spec.label + (" (asks to repeat)" if spec.risky else ""), cid)
        edit = QLineEdit()
        self.table.setCellWidget(r, 0, tbox)
        self.table.setCellWidget(r, 1, cbox)
        self.table.setCellWidget(r, 2, edit)
        self._put(r, trig, cmd, arg)
        tbox.currentIndexChanged.connect(self._edited)
        cbox.currentIndexChanged.connect(self._edited)
        edit.textChanged.connect(self._edited)

    def _put(self, r: int, trig: str, cmd: str, arg: str) -> None:
        tbox, cbox, edit = (self.table.cellWidget(r, c) for c in range(3))
        for w in (tbox, cbox, edit):
            w.blockSignals(True)
        tbox.setCurrentIndex(max(0, tbox.findData(trig)))
        cbox.setCurrentIndex(max(0, cbox.findData(cmd)))
        self._arg_state(edit, cbox.currentData())
        edit.setText(arg if COMMANDS[cbox.currentData()].arg else "")
        for w in (tbox, cbox, edit):
            w.blockSignals(False)

    @staticmethod
    def _arg_state(edit: QLineEdit, cmd: str) -> None:
        kind = COMMANDS[cmd].arg
        edit.setEnabled(bool(kind))
        edit.setPlaceholderText(ARG_HINTS.get(kind, ""))
        if not kind:
            edit.clear()

    def _edited(self, *_a) -> None:
        if self._loading:
            return
        for r in range(self.table.rowCount()):
            self._arg_state_keep(r)
        self._validate()

    def _arg_state_keep(self, r: int) -> None:
        cbox, edit = self.table.cellWidget(r, 1), self.table.cellWidget(r, 2)
        kind = COMMANDS[cbox.currentData()].arg
        if edit.isEnabled() != bool(kind):
            edit.blockSignals(True)
            self._arg_state(edit, cbox.currentData())
            edit.blockSignals(False)

    def _table_rows(self) -> list[tuple[str, str, str]]:
        out = []
        for r in range(self.table.rowCount()):
            tbox, cbox, edit = (self.table.cellWidget(r, c) for c in range(3))
            cmd = cbox.currentData()
            out.append((tbox.currentData(), cmd, edit.text().strip() if COMMANDS[cmd].arg else ""))
        return out

    def _store(self) -> None:
        if self._current in self._rows:
            self._rows[self._current] = self._table_rows()

    def set_row(self, r: int, trig: str, cmd: str, arg: str = "") -> None:
        self._put(r, trig, cmd, arg)
        self._validate()

    def add_row(self) -> None:
        used = {t for t, _c, _a in self._table_rows()}
        trig = next((t for t in TRIGGERS + self.extra_triggers if t not in used), TRIGGERS[0])
        self._append_row(trig, "media.play_pause", "")
        self.table.selectRow(self.table.rowCount() - 1)
        self._validate()

    def remove_row(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            return
        self.table.removeRow(r)
        self._validate()

    # --------------------------------------------------------------- profiles
    def _profile_changed(self, name: str) -> None:
        if not name or name == self._current:
            return
        self._store()
        self._current = name
        self._fill_table()
        self._validate()

    def select_profile(self, name: str) -> None:
        self.profile_box.setCurrentText(name)

    def add_profile(self, name: str) -> bool:
        name = name.strip()
        if not name or len(name) > MAX_PROFILE_NAME or name.lower() in {n.lower() for n in self._rows}:
            return False
        self._store()
        self._rows[name] = []
        self.profile_box.addItem(name)
        self._refresh_app_profiles()
        self.select_profile(name)
        return True

    def _ask_new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New profile", "Profile name:")
        if ok and not self.add_profile(name):
            self.problem_label.setStyleSheet("color: #c0392b;")
            self.problem_label.setText(f"Can't add a profile called '{name.strip()}': the name is empty, "
                                       "too long or already used.")

    def remove_profile(self) -> None:
        name = self._current
        if name == DEFAULT:
            return
        del self._rows[name]
        for r in reversed(range(self.apps.rowCount())):
            if self.apps.cellWidget(r, 1).currentText() == name:
                self.apps.removeRow(r)
        self._current = DEFAULT  # so the combo change below doesn't store the removed table
        self.profile_box.blockSignals(True)
        self.profile_box.removeItem(self.profile_box.findText(name))
        self.profile_box.setCurrentText(DEFAULT)
        self.profile_box.blockSignals(False)
        self._refresh_app_profiles()
        self._fill_table()
        self._validate()

    # ------------------------------------------------------------------- apps
    def _append_app(self, exe: str, prof: str) -> None:
        r = self.apps.rowCount()
        self.apps.insertRow(r)
        edit = QLineEdit(exe)
        edit.setPlaceholderText("powerpnt.exe")
        box = QComboBox()
        box.addItems(list(self._rows))
        box.setCurrentText(prof if prof in self._rows else DEFAULT)
        self.apps.setCellWidget(r, 0, edit)
        self.apps.setCellWidget(r, 1, box)
        edit.textChanged.connect(self._edited)
        box.currentIndexChanged.connect(self._edited)

    def _refresh_app_profiles(self) -> None:
        for r in range(self.apps.rowCount()):
            box = self.apps.cellWidget(r, 1)
            cur = box.currentText()
            box.blockSignals(True)
            box.clear()
            box.addItems(list(self._rows))
            box.setCurrentText(cur if cur in self._rows else DEFAULT)
            box.blockSignals(False)

    def _app_rows(self) -> list[tuple[str, str]]:
        return [(self.apps.cellWidget(r, 0).text().strip().lower(), self.apps.cellWidget(r, 1).currentText())
                for r in range(self.apps.rowCount())]

    def add_app(self, exe: str, profile: str) -> None:
        self._append_app(exe, profile)
        self._validate()

    def remove_app(self) -> None:
        r = self.apps.currentRow()
        if r < 0:
            return
        self.apps.removeRow(r)
        self._validate()

    # ------------------------------------------------------------------- save
    def _validate(self) -> None:
        probs = self.problems()
        shown = probs[:5] + ([f"...and {len(probs) - 5} more."] if len(probs) > 5 else [])
        self.problem_label.setStyleSheet("color: #c0392b;")
        self.problem_label.setText("\n".join(shown))
        self.save_btn.setEnabled(not probs)

    def save(self) -> None:
        if self.problems():
            self._validate()
            return
        self.saved.emit(self.current_bindings())
        self.problem_label.setStyleSheet("color: #27ae60;")
        self.problem_label.setText("Saved.")

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Enter in a field must not close the dialog
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return
        super().keyPressEvent(event)
