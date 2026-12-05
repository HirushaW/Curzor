"""SendInput translation (any OS) and real Windows behaviour (Windows only)."""

import ctypes
import struct
import sys
import time

import pytest

from curzor.actions import Button, ButtonDown, ButtonUp, Click, KeyChord, MoveTo, Scroll, SystemCommand
from curzor.cursor.mapper import Rect
from curzor.platform_win import win32 as w

SCREEN = Rect(0, 0, 1920, 1080)
on_windows = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


def test_struct_sizes_match_windows_abi():
    ptr = struct.calcsize("P")
    # MOUSEINPUT: 4+4+4+4+4 (+4 padding on 64-bit) + pointer
    assert ctypes.sizeof(w.MOUSEINPUT) == (32 if ptr == 8 else 24)
    assert ctypes.sizeof(w.INPUT) == (40 if ptr == 8 else 28)
    assert w.INPUT.u.offset == (8 if ptr == 8 else 4)


def test_to_absolute_endpoints_and_monotonic():
    assert w.to_absolute(0, 0, SCREEN) == (0, 0)
    nx, ny = w.to_absolute(1919, 1079, SCREEN)
    assert nx <= 65535 and ny <= 65535 and nx > 65400 and ny > 65400
    prev = -1
    for x in range(1920):
        n, _ = w.to_absolute(x, 0, SCREEN)
        assert n > prev
        prev = n
        assert (n * 1920) // 65536 == x  # exact if Windows maps back with floor(n * width / 65536)


def test_to_absolute_virtual_desktop_offset_and_clamp():
    screen = Rect(-1920, -100, 3840, 1180)
    assert w.to_absolute(-1920, -100, screen) == (0, 0)
    assert w.to_absolute(-5000, -5000, screen) == (0, 0)
    assert w.to_absolute(99999, 99999, screen) == w.to_absolute(1919, 1079, screen)


def test_build_inputs_flags_and_wheel_sign():
    inputs = w.build_inputs(
        [MoveTo(10, 20), ButtonDown(Button.LEFT), ButtonUp(Button.LEFT), Click(Button.RIGHT),
         Scroll(vertical=-120, horizontal=30)], SCREEN)
    flags = [i.mi.dwFlags for i in inputs]
    assert flags == [
        w.MOUSEEVENTF_MOVE | w.MOUSEEVENTF_ABSOLUTE | w.MOUSEEVENTF_VIRTUALDESK,
        w.MOUSEEVENTF_LEFTDOWN, w.MOUSEEVENTF_LEFTUP,
        w.MOUSEEVENTF_RIGHTDOWN, w.MOUSEEVENTF_RIGHTUP,
        w.MOUSEEVENTF_WHEEL, w.MOUSEEVENTF_HWHEEL,
    ]
    assert all(i.type == w.INPUT_MOUSE for i in inputs)
    assert ctypes.c_int32(inputs[5].mi.mouseData).value == -120
    assert inputs[6].mi.mouseData == 30
    assert w.build_inputs([Scroll()], SCREEN) == []


def test_non_windows_calls_raise():
    if sys.platform == "win32":
        pytest.skip("Windows")
    with pytest.raises(OSError):
        w.virtual_screen()
    assert w.enable_per_monitor_dpi_awareness() == "not-windows"
    assert not w.SingleInstance().already_running


# ---------------------------------------------------------------- real Windows
@on_windows
def test_windows_metrics():
    w.enable_per_monitor_dpi_awareness()
    r = w.virtual_screen()
    assert r.width > 0 and r.height > 0
    assert 100 <= w.double_click_time_ms() <= 5000


@on_windows
def test_windows_sendinput_moves_cursor_exactly():
    """Round-trip: SendInput absolute move, then GetCursorPos. Skips if the session has no
    interactive desktop (some CI runners)."""
    w.enable_per_monitor_dpi_awareness()
    screen = w.virtual_screen()
    sink = w.SendInputSink(lambda: screen)
    start = w.cursor_position()
    if start is None:
        pytest.skip("no cursor in this session")
    targets = [(screen.left + 1, screen.top + 1), (screen.left + screen.width // 3, screen.top + screen.height // 2),
               (screen.right - 1, screen.bottom - 1), (screen.left + 123, screen.top + 77)]
    errors = []
    for x, y in targets:
        sink.send([MoveTo(x, y)])
        time.sleep(0.05)
        pos = w.cursor_position()
        if pos == start and (x, y) != start:
            pytest.skip("SendInput has no effect in this session (no interactive desktop)")
        errors.append((x, y, pos))
    worst = max(max(abs(px - x), abs(py - y)) for x, y, (px, py) in errors)
    print("SendInput round-trip:", errors)
    assert worst <= 1, errors


@on_windows
def test_windows_single_instance():
    a = w.SingleInstance("Local\\Curzor-Test-Mutex")
    b = w.SingleInstance("Local\\Curzor-Test-Mutex")
    try:
        assert not a.already_running
        assert b.already_running
    finally:
        b.release()
        a.release()


@on_windows
def test_windows_hotkey_thread_starts_and_stops():
    t = w.HotkeyThread(w.MOD_CONTROL | w.MOD_ALT | w.MOD_SHIFT, 0x7B, lambda: None, hotkey_id=77)  # Ctrl+Alt+Shift+F12
    t.start()
    t.stop()
    assert not t.is_alive()


def _keys(inputs):
    return [(i.type, i.ki.wVk, i.ki.dwFlags) for i in inputs]


def test_key_chord_presses_in_order_and_releases_in_reverse():
    inputs = w.build_inputs([KeyChord(("ctrl", "shift", "t"))], SCREEN)
    K, UP = w.INPUT_KEYBOARD, w.KEYEVENTF_KEYUP
    assert _keys(inputs) == [(K, 0x11, 0), (K, 0x10, 0), (K, 0x54, 0),
                             (K, 0x54, UP), (K, 0x10, UP), (K, 0x11, UP)]


def test_extended_keys_carry_the_extended_flag():
    inputs = w.build_inputs([KeyChord(("win", "left")), KeyChord(("volume_up",))], SCREEN)
    E, UP = w.KEYEVENTF_EXTENDEDKEY, w.KEYEVENTF_KEYUP
    assert [(v, f) for _t, v, f in _keys(inputs)] == [
        (0x5B, E), (0x25, E), (0x25, E | UP), (0x5B, E | UP), (0xAF, E), (0xAF, E | UP)]


def test_every_key_name_has_a_virtual_key_and_chords_balance():
    from curzor.commands import KEY_NAMES

    for name in KEY_NAMES:
        ins = w.build_inputs([KeyChord((name,))], SCREEN)
        assert len(ins) == 2 and ins[0].ki.wVk == ins[1].ki.wVk != 0, name
        assert not ins[0].ki.dwFlags & w.KEYEVENTF_KEYUP and ins[1].ki.dwFlags & w.KEYEVENTF_KEYUP


def test_system_commands_are_not_input():
    assert w.build_inputs([SystemCommand("lock")], SCREEN) == []


def test_unknown_key_name_raises_before_anything_is_sent():
    with pytest.raises(KeyError):
        w.build_inputs([KeyChord(("ctrl", "nosuchkey"))], SCREEN)


def test_punctuation_keys_use_the_oem_virtual_keys():
    inputs = w.build_inputs([KeyChord(("plus",)), KeyChord(("minus",)), KeyChord(("comma",)), KeyChord(("period",))],
                            SCREEN)
    assert [v for _t, v, f in _keys(inputs) if not f & w.KEYEVENTF_KEYUP] == [0xBB, 0xBD, 0xBC, 0xBE]


def test_type_text_uses_unicode_events_and_surrogate_pairs():
    from curzor.actions import TypeText

    U, UP = w.KEYEVENTF_UNICODE, w.KEYEVENTF_KEYUP
    ins = w.build_inputs([TypeText("Hé😀")], SCREEN)
    got = [(i.type, i.ki.wVk, i.ki.wScan, i.ki.dwFlags) for i in ins]
    K = w.INPUT_KEYBOARD
    assert got == [(K, 0, 0x48, U), (K, 0, 0x48, U | UP), (K, 0, 0xE9, U), (K, 0, 0xE9, U | UP),
                   (K, 0, 0xD83D, U), (K, 0, 0xD83D, U | UP), (K, 0, 0xDE00, U), (K, 0, 0xDE00, U | UP)]
    assert w.build_inputs([TypeText(""), TypeText("a\nb"), TypeText("x" * 65)], SCREEN) == []
