"""Gesture cheat sheet (Phase E): what each gesture does, built from the current settings and bindings."""

from __future__ import annotations

from curzor.bindings import BindingSet, trigger_label
from curzor.commands import COMMANDS
from curzor.config import Settings

Section = tuple[str, list[tuple[str, str]]]


def cheat_sheet(s: Settings, bindings: BindingSet, profile: str) -> list[Section]:
    g = s.gestures
    cursor = [("Move your hand", "Move the cursor"),
              ("Pinch thumb + index", "Click (hold to drag)" if g.drag_enabled else "Click"),
              ("Two quick pinches", "Double-click")]
    if g.right_click_enabled:
        cursor.append(("Pinch thumb + middle", "Right click"))
    if s.scroll.enabled:
        cursor.append(("Index + middle up, move", "Scroll"))
    if g.clutch_enabled:
        cursor.append(("Fist", "Clutch: the cursor stops while you reposition your hand"))
    if g.dwell_click:
        cursor.append(("Hold the cursor still", f"Click after {g.dwell_ms / 1000:.1f} s (dwell click)"))
    if s.pause.gesture_enabled:
        cursor.append(("Open, spread hand held still", f"Pause / resume ({s.pause.hold_ms / 1000:.1f} s)"))
    cursor.append(("Ctrl+Alt+H", "Pause / resume"))
    out: list[Section] = [("Cursor mode", cursor)]
    if g.mode_menu and s.tracking.two_hands:
        out.append(("Mode menu (helper hand)", [
            ("Hold the helper hand open and still", "Open the menu"),
            ("Move it up / right / down / left, then fist", "Cursor / Presenter / Pause / Draw"),
            ("Fist without moving", "Close the menu"),
        ]))
    out.append(("Presenter mode", [("Pinch thumb + index", "Next slide"), ("Pinch thumb + middle", "Previous slide")]))
    out.append(("Keyboard mode", [("Point at a key, pinch thumb + index", "Type it"),
                                  ("Pinch thumb + middle", "Backspace"),
                                  ("Hold the pinch on ⌫", "Repeat Backspace")]))
    out.append(("Draw mode", [("Pinch and draw a shape, then open", "Run the shape's command")]))
    out.append(("Write mode (experimental)", [("Pinch and write a letter, then pause", "Type the letter"),
                                              ("A straight stroke right / left", "Space / Backspace")]))
    rows = []
    for b in bindings.profiles.get(profile, ()):
        what = COMMANDS[b.command].label if b.command in COMMANDS else b.command
        if b.arg:
            what += f": {b.arg}"
        rows.append((trigger_label(b.trigger), what))
    if rows:
        out.append((f"Your gestures ({profile} profile)", rows))
    return out
