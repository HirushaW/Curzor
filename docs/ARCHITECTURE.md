# Curzor architecture (v1.0)

```
camera thread ──newest frame──▶ pipeline thread ──────────────────────────────▶ SendInput
 (capture.py)                   tracker.py  → HandObservation (21 landmarks)
                                engine.py   → HandFeatures (hand.py), pose (gestures/pose.py),
                                              hand roles in two-hand mode (roles.py),
                                              pause gesture (gestures/pause.py)
                                            → ModeManager (modes.py) → active Mode
                                              CursorMode (cursor_mode.py): pinch, scroll,
                                              clutch, drag, 1€ filter + mapper (cursor/)
                                            → gesture events (gestures/finger_pinch.py, gestures/motion.py)
                                              → bindings.Dispatcher (profile by foreground app) → commands.py
                                            → Actions (actions.py) → GuardedSink → win32.SendInputSink
                                              (SystemCommand → system_runner.py: lock, launch, brightness)
Qt UI thread: tray, HUD, preview, settings, calibration (ui/)  ◀── FrameReport signals
hotkey thread: Ctrl+Alt+H (platform_win/win32.py)
```

## Rules the code follows

1. **Only `tracker.py` touches the mediapipe API**, and only `platform_win/win32.py` touches Win32. Everything between them is pure Python + numpy and is unit-tested on any OS.
2. **Recognisers and modes return `Action` values** (`MoveTo`, `ButtonDown`, `ButtonUp`, `Click`, `Scroll`); they never call the OS. A `GuardedSink` remembers held buttons and releases them on pause, hand loss, settings change, errors and shutdown, so a stuck mouse button is impossible by construction (fuzz-tested).
3. **Every setting is declared once** in `config.py` with its default, range, label and help text. The settings window is generated from that metadata, and loading clamps every value, so a damaged settings file can't break the app.
4. **Time comes from the frame's capture timestamp**, so filters and gesture timers behave the same at 15 or 60 fps.
5. **Mirroring is applied to coordinates, never to the image fed to MediaPipe**, because MediaPipe's handedness flips when the image is mirrored (verified on 1.3.0).

## Where later phases plug in

| Phase (PROJECT_PLAN.md §9) | Extension point |
|---|---|
| B: two hands (built, [phase-b/two-hands.md](phase-b/two-hands.md)) | `roles.RoleTracker` names the dominant and the helper hand when two-hand mode is on; modes get the helper as `FrameContext.helper` |
| B: finger pinches, swipes, knob (built) | `FingerPinches` and `MotionGestures` add `FingerEvent` / `MotionEvent` values to `FrameContext.events`; they send no input |
| B: bindings and commands (built, [phase-b/bindings-and-commands.md](phase-b/bindings-and-commands.md)) | `bindings.Dispatcher` turns events into `KeyChord` / `SystemCommand` actions in Cursor mode only; profiles live in `bindings.json` next to `settings.json` |
| B: mode menu and Presenter (built, [phase-b/mode-menu-and-presenter.md](phase-b/mode-menu-and-presenter.md)) | `gestures/mode_menu.ModeMenu` reads the helper hand and returns a choice; `PresenterMode` wraps `CursorMode` and turns its clicks into slide keys. More modes are new `Mode` subclasses registered in `ModeManager`; `exit()` must release what it holds |
| C: air-drawn shapes (built, [phase-c/strokes.md](phase-c/strokes.md), [phase-c/draw-mode.md](phase-c/draw-mode.md)) | `gestures/strokes.Recognizer` ($P/$Q point clouds); `DrawMode` records pinch strokes and hands `DrawEvent`s to the bindings through `Mode.take_events()`; `ui/teach_dialog.py` records poses and shapes (`Engine.capture_strokes`) |
| C: taught poses (built, [phase-c/taught-poses.md](phase-c/taught-poses.md)) | `gestures/taught.PoseLibrary` (kNN) and `TaughtPoseDetector` add `PoseEvent`s; triggers `<role>.pose.<name>`; samples in `poses.json` |
| D: Keyboard mode (built, [phase-d/keyboard-mode.md](phase-d/keyboard-mode.md)) | `keyboard_mode.KeyboardMode` steers its own pointer over the geometry in `keyboard_layout.py` (the mouse never moves) and emits `TypeText` (sent with `KEYEVENTF_UNICODE`) and `KeyChord`s; `suggestions.Suggester` completes words from `words.py` plus this session's words (memory only). `mode.keyboard` is a `SystemCommand("mode")` the engine handles and never sends. `ui/keyboard_overlay.py` draws it without taking focus. |
| D: Write mode spike (experimental, [phase-d/write-spike.md](phase-d/write-spike.md)) | `gestures/letters.LetterRecognizer` matches multi-stroke letters with `$P` (each stroke resampled on its own); `write_mode.WriteMode` types them with `TypeText`; `write_bench.py` measures accuracy. |
| E: polish (built, [phase-e/capability-map.md](phase-e/capability-map.md)) | Dwell click lives in `CursorMode`; `pipeline.IdleThrottle` skips frames while no hand is seen; `tutorial.py` and `cheatsheet.py` are pure logic read by `ui/tutorial_dialog.py` and `ui/cheatsheet_dialog.py`. |
| C: gesture files (built, [phase-c/profile-files.md](phase-c/profile-files.md)) | `profile_file.py`: bindings + taught poses + user shapes in one `.curzor.json`, validated with the same loaders as their own files |
