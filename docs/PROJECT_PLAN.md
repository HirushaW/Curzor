# CURZOR — Project Plan (v0.1, for review)

**Status:** Draft for review. Nothing is built yet. Building starts once this plan is approved.
**Date:** 4 December 2026 · Research basis: [RESEARCH.md](RESEARCH.md) · Sources: [SOURCES.md](SOURCES.md)

---

## 1. Vision and scope

**One line:** Curzor turns any Windows laptop or PC webcam into a hand-gesture mouse that works fully offline.

**v1.0 in scope**
- Move the cursor with one hand, across all monitors.
- Left click, double click, right click, drag-and-drop, vertical and horizontal scroll.
- Clutch (freeze cursor to reposition hand) and pause/resume.
- Tray app with settings, sensitivity/smoothing sliders, live camera preview with landmarks, and a 30-second calibration.
- Left- or right-hand use.
- One self-contained Windows installer (`CurzorSetup.exe`): bundles Python, MediaPipe, the model and the Visual C++ runtime, so the user installs nothing first; works with networking disabled. See [INSTALLER.md](INSTALLER.md).

**Out of scope for v1.0** (candidates for v1.x): two-hand gestures, custom user-trained gestures, keyboard shortcuts by gesture (Alt-Tab, media keys), on-screen keyboard, macOS/Linux, controlling elevated (admin) windows.

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Input
        CAM[Webcam<br/>OpenCV VideoCapture<br/>640x480 @ 30 fps]
    end

    subgraph Core["Curzor core (Python 3.12)"]
        CAP[Capture thread<br/>keeps newest frame only]
        TRK[Tracker<br/>MediaPipe HandLandmarker<br/>hand_landmarker.task bundled]
        FEAT[Feature extractor<br/>normalised distances,<br/>finger up/down, anchor point]
        GSM[Gesture state machine<br/>hysteresis + timers<br/>MOVE / CLICK / DRAG / SCROLL / CLUTCH]
        FILT[1€ filter<br/>+ dead-zone]
        MAP[Cursor mapper<br/>active region → virtual desktop<br/>Per-Monitor DPI v2]
        OUT[Win32 output<br/>ctypes SendInput]
    end

    subgraph UI["UI (PySide6)"]
        TRAY[Tray icon<br/>on / pause / quit]
        SET[Settings + calibration]
        PREV[Preview overlay<br/>landmarks, state, fps]
    end

    CFG[(config.json<br/>%APPDATA%\\Curzor)]
    HK[Global hotkey<br/>RegisterHotKey]
    OS[Windows<br/>cursor + apps]

    CAM --> CAP --> TRK --> FEAT --> GSM
    FEAT --> FILT --> MAP --> OUT --> OS
    GSM -- click / drag / scroll events --> OUT
    GSM -- freeze during pinch / clutch --> FILT
    TRK -. landmarks .-> PREV
    GSM -. state .-> PREV
    CFG <--> SET
    CFG --> FEAT & GSM & FILT & MAP
    HK --> TRAY
    TRAY -- pause stops camera --> CAP
```

**Data flow per frame (target ≤ 80 ms end-to-end):** capture → landmarks → features (pinch distances, which fingers are up, anchor point) → (a) gesture state machine decides events, (b) anchor point is smoothed and mapped to screen → `SendInput`.

**Threads:** capture thread, processing thread (tracker + features + state machine + output), Qt UI thread. Queues hold at most one frame so we always work on the newest frame.

**Tracker mode:** start with `VIDEO` mode called from the processing thread (simple and deterministic, with monotonically increasing timestamps). Compare with `LIVE_STREAM` in the M0 spike and keep whichever has lower latency.

**Module layout (proposed):**
```
curzor/
  app.py            # entry point, Qt app, tray
  capture.py        # camera thread
  tracker.py        # MediaPipe wrapper
  features.py       # landmark maths
  gestures.py       # state machine
  filters.py        # One Euro filter, dead-zone
  mapper.py         # frame → screen, monitors, DPI
  win_input.py      # SendInput, hotkey (ctypes)
  config.py         # load/save settings
  ui/               # settings, preview, calibration
models/hand_landmarker.task
tests/
packaging/curzor.spec, installer.iss
```

---

## 3. Cursor mapping

1. **Anchor point** = index-finger knuckle (landmark 5) blended with the index tip (8); configurable. The knuckle barely moves when you pinch, so clicks don't drag the cursor.
2. **Mirror** the image horizontally so moving the hand right moves the cursor right.
3. **Active region:** a rectangle in the middle of the camera frame (default 60 % × 60 %, adjustable during calibration) is mapped to the full virtual desktop. Small hand movements cover the whole screen.
4. **1€ filter** on x and y (defaults to tune in M1: `mincutoff ≈ 1.0`, `beta ≈ 0.007`, `dcutoff = 1.0`), then a 1–2 px dead-zone.
5. **Output:** absolute `SendInput` with `MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK`, coordinates normalised to 0–65,535 over the virtual desktop.

---

## 4. Gesture map

Distances are normalised by hand size (wrist → middle knuckle). Thresholds are starting values to tune in M2, all adjustable in Settings.

| # | Action | Gesture | Detection rule | Mouse output |
|---|---|---|---|---|
| 1 | **Move** | Hand open or index finger pointing | Hand present, no pinch, not a fist | Cursor follows anchor point |
| 2 | **Left click** | Quick **thumb + index** pinch | Thumb–index distance < 0.25 (press) then > 0.35 (release) within 300 ms | Left down + up |
| 3 | **Double click** | Two quick thumb + index pinches | Second click within Windows' double-click time (`GetDoubleClickTime`) | Two clicks (Windows detects the double click) |
| 4 | **Drag** | **Hold** thumb + index pinch and move | Pinch held > 300 ms | Left down → move → left up on release |
| 5 | **Right click** | Quick **thumb + middle** pinch | Thumb–middle distance with the same hysteresis | Right down + up |
| 6 | **Scroll** | **Index + middle** fingers up together (✌), move hand up/down or left/right | Two fingers extended, ring + pinky folded; velocity of anchor | Wheel / horizontal wheel, smooth (fractions of 120) |
| 7 | **Clutch** | **Fist** | All fingertips folded | Cursor freezes; reposition hand; open hand to continue |
| 8 | **Pause / resume** | **Open palm held 1.5 s** facing camera, or hotkey **Ctrl + Alt + H** | Timer on Open_Palm pose | Tracking off/on (tray icon changes) |
| 9 | **Lost hand** | Hand leaves frame | No detection for > 200 ms | Release any held button, freeze cursor |

**Safety rules:** a held button is always released if the hand is lost or tracking is paused. The cursor is frozen while a pinch is closing, so clicks land where you aimed.

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Moving: hand detected
    Moving --> Idle: hand lost > 200 ms
    Moving --> PinchPending: thumb-index < press threshold
    PinchPending --> Moving: released < 300 ms / emit CLICK
    PinchPending --> Dragging: held > 300 ms / LEFT DOWN
    Dragging --> Moving: released / LEFT UP
    Dragging --> Idle: hand lost / LEFT UP
    Moving --> RightPinch: thumb-middle < press threshold
    RightPinch --> Moving: released / emit RIGHT CLICK
    Moving --> Scrolling: index + middle up
    Scrolling --> Moving: pose ends
    Moving --> Clutch: fist
    Clutch --> Moving: hand opens
    Moving --> Paused: open palm 1.5 s or hotkey
    Paused --> Moving: open palm 1.5 s or hotkey
```

---

## 5. Milestones

Durations are estimates for one developer working with Claude; they will be revised after M0.

| Milestone | Deliverable | Exit criteria | Est. |
|---|---|---|---|
| **M0 — Feasibility spike** | Script: webcam → mediapipe 1.3.0 Tasks API → landmarks drawn; minimal PyInstaller one-folder build of it | Runs on your Windows machine **offline**; fps and latency measured; packaged exe finds the model and native libs | 2–3 days |
| **M1 — Cursor movement** | Capture/process threads, anchor point, active region, 1€ filter, multi-monitor DPI-aware `SendInput` | Smooth cursor on 1 and 2 monitors; jitter < 2 px when still; latency measured | 1 week |
| **M2 — Gestures** | Feature extractor + state machine: click, double click, right click, drag, scroll, clutch, pause, hotkey | Each gesture ≥ 95 % success and < 1 false click per 5 min of normal movement in a scripted test | 1–1.5 weeks |
| **M3 — App and UI** | PySide6 tray app, settings, preview overlay, calibration wizard, config file, left-hand mode | A new user can run it from source, calibrate and use it without reading docs | 1 week |
| **M4 — Packaging** | PyInstaller spec, mediapipe collection, Inno Setup 7.1.1 installer with embedded VC++ runtime, licences bundled | Clean Windows 10 and 11 VMs with network disabled, with and without the VC++ runtime: install, run, upgrade, uninstall all work | 3–4 days |
| **M5 — Test and tune** | Unit tests (features, filter, state machine on recorded landmark sequences), user trials in different lighting | Targets in §7 met; known-issues list written | 1 week |
| **M6 — Release v1.0** | GitHub release with Setup.exe, README, user guide | You sign off | 1–2 days |

---

## 6. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| False clicks ("Midas touch") | High | High | Hysteresis, hold timers, cursor freeze during pinch, per-user thresholds from calibration |
| Cursor jitter / lag trade-off | High | Medium | 1€ filter with live tuning, dead-zone, active region |
| Poor lighting / busy background | Medium | High | Calibration screen shows tracking confidence; guidance on lighting; tune `min_*_confidence` |
| Arm fatigue ("gorilla arm") | High | Medium | Small active region, clutch, support a hand-resting-on-desk posture (as NonMouse does) |
| mediapipe API changes (8 releases since July 2026; legacy API removed) | Medium | High | Pin `mediapipe==1.3.0`, wrap it behind `tracker.py`, upgrade deliberately |
| PyInstaller has no mediapipe hook | High | Medium | Solve in M0; custom hook / `--collect-all mediapipe`; test packaged build early |
| Can't control elevated (admin) windows — UIPI | Certain | Low–Medium | Document it; v1.x option: signed build with `uiAccess` installed in Program Files |
| Antivirus / SmartScreen flags unsigned exe | Medium | Medium | Installer, Defender scan per release, code signing before public release |
| Missing Visual C++ runtime on user PCs | Medium | High | Setup embeds the official Redistributable and installs it only if missing/older; app-local DLLs as fallback |
| Camera busy (Teams/Zoom) or blocked by privacy setting | Medium | Medium | Detect failure, clear message with the exact Windows setting to change |
| Mixed-DPI multi-monitor mapping errors | Medium | Medium | Per-Monitor v2 DPI awareness; test on a 100 % + 150 % setup in M1 |
| Licence contamination from GPL examples | Low | High | Don't copy GPL code (e.g. Gesture-Controlled-Virtual-Mouse); our stack is Apache/MIT/BSD/LGPL |
| CPU load on low-end laptops | Medium | Medium | 640×480 input, frame dropping, optional 15 fps "eco" mode |

---

## 7. Success metrics (v1.0)

- Tracking ≥ 25 fps; camera-to-cursor latency ≤ 80 ms; CPU ≤ 20 % on a mid-range laptop.
- Cursor jitter ≤ 2 px with a still hand.
- Each gesture ≥ 95 % recognised; ≤ 1 false click per 5 minutes.
- Fully offline: zero network connections (checked with Windows Resource Monitor / firewall log).
- Install-to-first-use under 2 minutes.

---

## 8. Decisions for you to confirm before building

1. **Language/stack:** Python 3.12 + MediaPipe + PySide6 + PyInstaller (recommended), as in RESEARCH.md §10.
2. **Gesture map:** §4 as proposed, or changes you want.
3. **Installer approach:** one self-contained `CurzorSetup.exe` that also installs the VC++ runtime if missing (recommended, [INSTALLER.md](INSTALLER.md)).
4. **Repo visibility and licence** for Curzor itself (suggest: private now, MIT or Apache-2.0 if made public).
5. **Test hardware:** which Windows laptop/webcam you'll test on (affects M0 numbers).
