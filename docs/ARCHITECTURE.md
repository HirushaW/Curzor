# Curzor architecture (v1.0, plus Phase B work in progress)

```
camera thread ──newest frame──▶ pipeline thread ──────────────────────────────▶ SendInput
 (capture.py)                   tracker.py  → HandObservation (21 landmarks)
                                engine.py   → HandFeatures (hand.py), roles (roles.py: dominant
                                              hand + helper hand), pose (gestures/pose.py),
                                              pause gesture (gestures/pause.py)
                                            → ModeManager (modes.py) → active Mode
                                              CursorMode (cursor_mode.py): pinch, scroll,
                                              clutch, drag, 1€ filter + mapper (cursor/)
                                            → Actions (actions.py) → GuardedSink → win32.SendInputSink
Qt UI thread: tray, HUD, preview, settings, calibration (ui/)  ◀── FrameReport signals
hotkey thread: Ctrl+Alt+H (platform_win/win32.py)
```

## Rules the code follows

0. **Two hands (Phase B, `spec/SPEC-two-hands.md`).** With *Track two hands* on, `roles.py` decides which hand drives the cursor (the dominant hand) and which is the helper. Roles follow the physical hand, not a flickering left/right label. The helper reaches modes as `FrameContext.helper` / `helper_pose` and sends no input yet. A lone hand right after two were seen is matched to the nearer of the two, so the helper never takes over the cursor because the dominant hand was missed for a frame.

1. **Only `tracker.py` touches the mediapipe API**, and only `platform_win/win32.py` touches Win32. Everything between them is pure Python + numpy and is unit-tested on any OS.
2. **Recognisers and modes return `Action` values** (`MoveTo`, `ButtonDown`, `ButtonUp`, `Click`, `Scroll`); they never call the OS. A `GuardedSink` remembers held buttons and releases them on pause, hand loss, settings change, errors and shutdown, so a stuck mouse button is impossible by construction (fuzz-tested).
3. **Every setting is declared once** in `config.py` with its default, range, label and help text. The settings window is generated from that metadata, and loading clamps every value, so a damaged settings file can't break the app.
4. **Time comes from the frame's capture timestamp**, so filters and gesture timers behave the same at 15 or 60 fps.
5. **Mirroring is applied to coordinates, never to the image fed to MediaPipe**, because MediaPipe's handedness flips when the image is mirrored (verified on 1.3.0).

## Where later phases plug in

| Phase (PROJECT_PLAN.md §9) | Extension point |
|---|---|
| B: two hands, per-finger pinches | `FrameContext.other_hands` already carries every non-controlling hand; `HandFeatures.pinch_ratio()` works for any finger; `PinchDetector` is reusable per finger |
| B: modes, radial menu, Command/Presenter | New `Mode` subclasses registered in `ModeManager`; `exit()` must release what it holds |
| B: system controls | New `Action` types (keys, media, volume) + their translation in `win32.build_inputs` / new executors |
| C: taught poses, air-drawn shapes | New recognisers next to `gestures/pose.py`, fed the same `HandFeatures` |
| D: keyboard / writing | `KEYBDINPUT` is already defined in `win32.py`; a Keyboard mode emits key actions |
| profiles | `Settings` is immutable and versioned (`schema_version`), so a profile is just another settings file |
