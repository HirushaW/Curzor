"""Gesture cheat sheet window (Phase E): every gesture and what it does, for the current settings."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QPushButton, QTextBrowser, QVBoxLayout

from curzor.bindings import BindingSet
from curzor.cheatsheet import cheat_sheet
from curzor.config import Settings


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class CheatSheetDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Curzor - gesture cheat sheet")
        self.view = QTextBrowser()
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.view, 1)
        lay.addWidget(close)
        self.resize(560, 640)

    def set_content(self, settings: Settings, bindings: BindingSet, profile: str) -> None:
        parts = []
        for title, rows in cheat_sheet(settings, bindings, profile):
            parts.append(f"<h3>{_esc(title)}</h3><table cellspacing='4'>")
            parts += [f"<tr><td><b>{_esc(g)}</b></td><td>{_esc(w)}</td></tr>" for g, w in rows]
            parts.append("</table>")
        self.view.setHtml("".join(parts))
