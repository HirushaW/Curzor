# CURZOR — Phase 1 Research Report

**Goal:** an offline Windows desktop app that uses the built-in or USB webcam to track one hand and replace the mouse: hand movement moves the cursor, and hand gestures perform click, right-click, double-click, drag and scroll.

**Research date:** 4 December 2026. Every version number below was read live from PyPI's JSON API or from the package wheel itself on that date. Every documentation claim was read from the official page on that date. See [SOURCES.md](SOURCES.md) for the full verification log, and what is still *unverified* and must be checked during the first build spike.

---

## 1. Key findings (read this first)

1. **MediaPipe is the right hand tracker.** Google's MediaPipe *Hand Landmarker* gives 21 3D landmarks per hand in real time on CPU, runs fully on-device, ships Windows x64 and ARM64 wheels, and is Apache-2.0. Latest version: **mediapipe 1.3.0 (released 3 Dec 2026)**.
2. **⚠ Most online tutorials are now broken.** Nearly every "AI virtual mouse" tutorial uses `mp.solutions.hands`. We downloaded the mediapipe 1.3.0 Windows wheel and confirmed **the legacy `mediapipe/solutions/hands` module is no longer in the package**. Curzor must use the newer **Tasks API** (`mediapipe.tasks.python.vision.HandLandmarker`), which needs a separate model file, `hand_landmarker.task` (~7.8 MB). We will bundle that file in the installer so the app works with no internet.
3. **Cursor control: call the Win32 `SendInput` API directly** (through Python `ctypes`), not `pyautogui`. `SendInput` supports absolute coordinates across all monitors (`MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK`), buttons and wheel. `pyautogui`'s last release is 0.9.54 from May 2023.
4. **Smoothing: the 1€ (One Euro) filter** (Casiez, Roussel & Vogel, CHI 2012). It removes jitter when the hand is still and keeps lag low when it moves fast. It has only two main parameters to tune.
5. **The hard part is not tracking, it's gesture design.** The known failure modes of every existing project are false clicks (the "Midas touch" problem), the cursor jumping when you pinch to click, and arm fatigue. The plan addresses each one with a gesture state machine (hysteresis + hold timers), a click-stable anchor point, and a "clutch" gesture.
6. **Packaging: one self-contained `CurzorSetup.exe`** (PyInstaller 6.22.3 one-folder build + Inno Setup 7.1.1), which also installs the Microsoft Visual C++ runtime if it's missing. The user installs nothing beforehand. Details in [INSTALLER.md](INSTALLER.md). ⚠ PyInstaller's community hooks (pyinstaller-hooks-contrib 2026.10) have a hook for OpenCV (`cv2`) but **no hook for mediapipe**, so we must collect mediapipe's native library and model files ourselves. This is the #1 item for the first technical spike.
7. **Elevated windows limit:** Windows blocks injected input into apps running at a higher integrity level (UIPI). Curzor, run normally, cannot click inside "Run as administrator" windows. This is documented by Microsoft and must be stated to users.

---

## 2. Hand tracking options

| Option | What it gives | Licence | Status (4 Dec 2026) | Verdict |
|---|---|---|---|---|
| **MediaPipe Hand Landmarker** (Tasks API) | 21 3D landmarks + handedness per hand; palm detector + landmark model in one `.task` bundle | Apache-2.0 | mediapipe **1.3.0**, Windows wheels win_amd64 + win_arm64, Python 3.9–3.14 classifiers | **Chosen** |
| MediaPipe Gesture Recognizer | Hand landmarks **plus** 7 canned gestures: Closed_Fist, Open_Palm, Pointing_Up, Thumb_Down, Thumb_Up, Victory, ILoveYou (plus "None") | Apache-2.0 | Same package; model `gesture_recognizer.task` (~8.4 MB) | Useful later for mode switching; **not** for clicks (no pinch class) |
| Legacy `mp.solutions.hands` | Same landmarks, old API | Apache-2.0 | **Not present in mediapipe 1.3.0** (verified in wheel) | Do not use |
| OpenCV only (skin colour / contours) | Rough hand blob | Apache-2.0 | — | Too fragile for lighting/backgrounds |
| Custom ONNX model + onnxruntime 1.32.0 | Anything we train | MIT | — | Only if MediaPipe fails a requirement |

**Hand Landmarker facts (official docs):**
- 21 landmarks per hand, each x, y (normalised 0–1 to image size) and z; also 21 "world" landmarks in metres; handedness.
- Running modes: `IMAGE`, `VIDEO`, `LIVE_STREAM`. In `LIVE_STREAM`, `detect_async(image, timestamp_ms)` returns immediately; the docs state that if the task is busy, **the new frame is ignored** (frames are dropped, not queued).
- Options and defaults: `num_hands=1`, `min_hand_detection_confidence=0.5`, `min_hand_presence_confidence=0.5`, `min_tracking_confidence=0.5` (also confirmed in the 1.3.0 source code).
- Google's published benchmark is for a **Pixel 6 phone** (Full FP16 model: CPU 17.12 ms, GPU 12.27 ms per frame). There is **no published Windows PC benchmark**, so Curzor's own spike must measure it.

**Landmark indices Curzor will use:** 0 wrist · 4 thumb tip · 5 index MCP (knuckle) · 8 index tip · 9 middle MCP · 12 middle tip · 16 ring tip · 20 pinky tip.

---

## 3. Existing projects (what to learn, what not to copy)

| Project | Licence | Notes |
|---|---|---|
| [Viral-Doshi/Gesture-Controlled-Virtual-Mouse](https://github.com/Viral-Doshi/Gesture-Controlled-Virtual-Mouse) | **GPL-3.0** | Most-starred (~884★) hand-gesture mouse. Last push Nov 2023. Uses legacy MediaPipe API. **Do not copy code** — GPL would force Curzor to be GPL. Ideas only. |
| [takeyamayuki/NonMouse](https://github.com/takeyamayuki/NonMouse) | Apache-2.0 | ~204★, active (pushed Aug 2026). Hand-on-desk design, uses mediapipe + pynput. Good reference for low-fatigue posture. |
| [google/project-gameface](https://github.com/google/project-gameface) | Apache-2.0 | Google's hands-free mouse using **face** gestures (MediaPipe). **Archived** (Aug 2024). Excellent reference for accessibility UX, per-gesture thresholds and a settings UI. |
| [google-ai-edge/mediapipe-samples](https://github.com/google-ai-edge/mediapipe-samples) | Apache-2.0 | Official Tasks API samples (active). The canonical code reference for the new API. |
| Many small "AI Virtual Mouse" repos (MIT etc.) | varies | Nearly all: index tip moves cursor, index–middle distance clicks, `pyautogui` output, no smoothing beyond a moving average, no packaging. Confirms the gap Curzor fills: a polished, installable, offline, tunable app. |

Star counts and dates come from the GitHub search API on 4 Dec 2026.

---

## 4. Windows cursor control

**API:** `SendInput` (user32.dll) — "Synthesizes keystrokes, mouse motions, and button clicks." Returns the number of events inserted.

- **Absolute moves:** with `MOUSEEVENTF_ABSOLUTE`, coordinates are normalised 0–65,535. Alone, that maps to the **primary monitor only**; adding `MOUSEEVENTF_VIRTUALDESK (0x4000)` maps to the **whole virtual desktop** (all monitors). Curzor uses both.
- **Wheel:** `MOUSEEVENTF_WHEEL (0x0800)` vertical, `MOUSEEVENTF_HWHEEL (0x1000)` horizontal; one notch = `WHEEL_DELTA` = 120. Smaller values give smooth scrolling in apps that support it.
- **Relative moves** (without ABSOLUTE) are affected by the user's pointer speed and acceleration settings, so Curzor uses absolute moves for predictability.
- **UIPI limit:** "Applications are permitted to inject input only into applications that are at an equal or lesser integrity level." SendInput fails silently when blocked (neither the return value nor GetLastError says why). Workarounds (running Curzor elevated, or a signed `uiAccess` build installed in Program Files) are a later decision — see risks.
- **DPI:** the process must declare per-monitor DPI awareness (Per-Monitor v2) so screen sizes and coordinates are physical pixels on mixed-scaling multi-monitor setups. *(Standard Win32 API; to be verified in the M1 spike on a mixed-DPI setup.)*

**Python libraries considered:**

| Library | Version | Licence | Verdict |
|---|---|---|---|
| `ctypes` + user32 `SendInput` | stdlib | PSF | **Chosen** — no dependency, full control |
| pywin32 | 312 | PSF | Optional helper (monitor info), not required |
| pynput | 1.8.2 | LGPL-3.0 | Alternative; adds a dependency for little gain |
| pyautogui | 0.9.54 (May 2023) | BSD | Rejected — stale, primary-monitor oriented, built-in pauses |

---

## 5. Smoothing / jitter

Raw landmarks jitter by a few pixels even with a still hand; mapped to a 1920-px screen that becomes visible shake.

- **1€ filter** — Casiez, G., Roussel, N., Vogel, D. "1€ Filter: A Simple Speed-based Low-pass Filter for Noisy Input in Interactive Systems." CHI '12, Austin, Texas, pp. 2527–2530. DOI [10.1145/2207676.2208639](https://dl.acm.org/doi/10.1145/2207676.2208639). Adaptive low-pass: the cut-off rises with speed.
- **Official tuning procedure:** set `beta = 0` and `mincutoff ≈ 1 Hz`; hold still and lower `mincutoff` until jitter is gone with acceptable lag; then move fast and raise `beta` (start ≈ 0.001, scale ×10) until lag is acceptable.
- Curzor will implement the filter itself (~40 lines), so there's no extra dependency, and expose the two parameters in Settings with a live preview.
- Extra techniques: a **dead-zone** (ignore sub-pixel motion), an **active region** (map only the central part of the camera frame to the whole screen so you don't have to reach the edges), and **freezing the cursor during a pinch** so clicks land where you aimed.

---

## 6. Gesture research summary

The detailed gesture map is in [PROJECT_PLAN.md §4](PROJECT_PLAN.md#4-gesture-map). Principles taken from the projects above and HCI practice:

1. **Pinch is the most reliable "click"**: thumb-tip-to-finger-tip distance is a clear signal. Normalise it by hand size (e.g. wrist→middle-MCP length) so it works at any distance from the camera.
2. **Hysteresis**: "press" when the distance is below one threshold, "release" only above a larger one. That prevents flicker double-clicks.
3. **Time gates**: a pinch held longer than ~250–300 ms becomes a drag; a quick pinch is a click.
4. **Clutch**: a fist (or hand out of frame) freezes the cursor so the user can reposition the hand, like lifting a mouse.
5. **Steer with a stable point**: move the cursor from the index knuckle (landmark 5) or a palm point, not the fingertip, because the fingertip moves when you pinch.
6. **Global on/off** with a keyboard hotkey and a tray toggle. The user must always be able to stop it.

---

## 7. Performance

- Webcam: 640×480 @ 30 fps is enough for landmark accuracy and keeps CPU low; the Hand Landmarker resizes internally anyway.
- Run capture, inference and output in separate threads; always process the **newest** frame and drop stale ones (latency over completeness).
- MediaPipe Python on Windows is assumed CPU-only for planning; GPU delegate support on Windows Python is **unverified**.
- **Targets to measure in the spike** (not yet proven): ≥ 25 fps tracking, ≤ 80 ms camera-to-cursor latency, ≤ 20 % CPU on a mid-range laptop.

---

## 8. Packaging for offline Windows

| Tool | Version | Licence | Notes |
|---|---|---|---|
| **PyInstaller** | 6.22.3 (Python 3.8–3.15) | GPL-2.0-or-later **with a bootloader exception** that allows distributing bundled apps under any licence | **Chosen.** One-folder mode: PyInstaller's docs say one-file is "a little slower to start up" because it unpacks to a temp folder on every launch; one-folder also keeps Qt's LGPL libraries as separate files. |
| pyinstaller-hooks-contrib | 2026.10 | — | Has `hook-cv2.py`; **no mediapipe hook** → we write our own (`--collect-all mediapipe` + bundled `.task` model). |
| Nuitka | 4.4.1 | AGPL-3.0 | Alternative compiler; heavier toolchain. Fallback only. |
| Inno Setup | 7.1.1 (28 Oct 2026) | Inno Setup licence; the site asks commercial users to buy a licence | Creates a normal `Setup.exe` with Start-menu entry and uninstaller. Set `SetupArchitecture=x64` (v7 builds 32-bit installers by default). |
| VC++ Redistributable | v14 (VS 2017–2026), `https://aka.ms/vc14/vc_redist.x64.exe` | Microsoft redistributable terms | Embedded in Setup, installed silently only if missing or older. |

Offline checklist: bundle `hand_landmarker.task`; make no network calls at run time; ship all DLLs; test on a clean Windows VM with networking disabled. Full installer plan, prerequisite analysis and release checks: [INSTALLER.md](INSTALLER.md).

---

## 9. Privacy and security

- All video is processed in memory on the device; no frames are stored or sent anywhere. Curzor will contain **no networking code** at all.
- Windows camera privacy: Settings → Privacy & security → Camera → "Let desktop apps access your camera" must be On. Curzor must detect a failed camera open and explain this.
- The webcam LED is on while tracking; the tray icon shows tracking state; Pause stops the camera, not just the cursor.
- Unsigned executables trigger SmartScreen warnings; code signing is a release-phase decision.

---

## 10. Recommended tech stack (pinned, verified 4 Dec 2026)

| Component | Package | Version | Licence |
|---|---|---|---|
| Language | CPython | **3.12** (all packages below support it; numpy 2.5 needs ≥ 3.12) | PSF |
| Hand tracking | mediapipe | 1.3.0 | Apache-2.0 |
| Model | hand_landmarker.task (float16) | pinned file + SHA-256 in repo | Apache-2.0 |
| Camera + image | opencv-contrib-python | 5.1.0.95 (**mediapipe depends on the contrib build — do not also install opencv-python**, the two conflict) | Apache-2.0 |
| Maths | numpy | 2.5.5 | BSD-3-Clause and others |
| UI (tray, settings, preview) | PySide6 | 6.12.1 | LGPL-3.0 / GPL |
| Mouse output, hotkey, DPI | ctypes → user32 | stdlib | — |
| Packaging | PyInstaller | 6.22.3 | GPL-2.0+ with bootloader exception |
| Installer | Inno Setup | 7.1.1 | see licence note above |
| Runtime | Microsoft VC++ Redistributable x64 | v14 latest | Microsoft |
