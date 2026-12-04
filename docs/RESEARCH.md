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

---

## 11. Advanced features research (added 4 Dec 2026, scope expansion)

The scope now covers full PC control: two hands, per-finger gestures, custom gestures taught through the webcam, air-drawn shapes, system controls, modes, and text input. The redesigned plan is [PROJECT_PLAN.md](PROJECT_PLAN.md) v0.2.

### 11.1 Two hands and handedness
- The Hand Landmarker tracks several hands (`num_hands`, default 1; set to 2) and returns handedness per hand.
- Current Gesture Recognizer docs: "Left and Right handedness correspond to the subject's hands, not the viewer. Passing a horizontally mirrored image will invert these outputs."
- The older MediaPipe Hands docs (archived on GitHub) instead say handedness is determined "assuming the input image is mirrored" and tell apps to swap it otherwise.
- **Conclusion:** the two official docs disagree, so Curzor calibrates it: "raise your right hand" once per camera, and swaps the labels if needed.

### 11.2 Custom gestures taught through the webcam
- **Google's route, MediaPipe Model Maker, is not suitable for in-app training.** PyPI shows `mediapipe-model-maker` last released **0.2.1.4 on 22 Apr 2024**, requiring `tensorflow<2.16` and `tensorflow-addons`; TensorFlow 2.15.1 has Windows wheels **only for Python 3.9–3.11**. That conflicts with our Python 3.12 / numpy 2.5 stack and would add a very large TensorFlow runtime to the installer.
- **Chosen approach:** Curzor's own lightweight classifier on hand landmarks. The user holds a pose for a few seconds (several takes); each frame's 21 landmarks are normalised (wrist at origin, scaled by palm size, rotation-aligned) and stored; recognition is k-nearest-neighbour in numpy with a rejection threshold so unknown poses map to "none". Training is instant (it just stores samples), works offline, and needs no new dependency.
- The built-in Gesture Recognizer (Closed_Fist, Open_Palm, Pointing_Up, Thumb_Down, Thumb_Up, Victory, ILoveYou) stays an optional extra signal.

### 11.3 Air-drawn shapes ("draw C to open Chrome") and air-writing
- **$-family recognisers** (University of Washington ACE Lab), all designed to need few templates and no training, distributed under the **New BSD License**:
  - **$1** — unistroke; Wobbrock, Wilson & Li, UIST '07, pp. 159–168; "only about 100 lines of code".
  - **$P** — point clouds, so stroke number, order and direction don't matter; Vatavu, Anthony & Wobbrock, ICMI '12, pp. 273–280 (Outstanding Paper Award).
  - **$Q** — "super-quick" version of $P for low-resource devices, described as "142× faster and slightly more accurate"; MobileHCI '18, Article 23.
- **Chosen:** $Q (fallback $P), implemented in Python by us from the papers. Users record 3–5 examples of each shape; Curzor ships starter templates (letters, circle, check, arrow, zig-zag).
- **Pen up/down in the air:** there is no surface, so a stroke needs a clear start/end signal: default "pinch to draw" (thumb + index held = pen down), with "index finger only" as an option.
- **Air-writing text:** feasible for single letters with per-user templates, but accuracy across a full alphabet is unproven. It is a Phase D spike with a go/no-go threshold (≥ 90 % letter accuracy). An on-screen keyboard is the reliable text path.

### 11.4 Keyboard and text output
- Keys and shortcuts: `SendInput` keyboard events with virtual-key codes.
- Text: `KEYEVENTF_UNICODE` (0x0004) sends a Unicode character in `wScan` with `wVk = 0`; it arrives as `VK_PACKET`. This types any character, independent of keyboard layout.
- On-screen keyboard: Curzor draws its own always-on-top keyboard (hover to highlight, pinch to press), so it works in every mode and can show word suggestions.

### 11.5 System controls
| Control | Mechanism | Verified detail |
|---|---|---|
| Media keys | virtual keys | `VK_MEDIA_PLAY_PAUSE` 0xB3, `VK_MEDIA_NEXT_TRACK` 0xB0, `VK_MEDIA_PREV_TRACK` 0xB1, `VK_MEDIA_STOP` 0xB2 |
| Volume step / mute | virtual keys | `VK_VOLUME_UP` 0xAF, `VK_VOLUME_DOWN` 0xAE, `VK_VOLUME_MUTE` 0xAD (shows the Windows volume flyout) |
| Volume exact level | Windows Core Audio via **pycaw** 20260927 (MIT, Python ≥ 3.10) + **comtypes** 1.5.0 (MIT) | Needed for the smooth "knob" gesture |
| Brightness (laptop panel) | WMI `WmiMonitorBrightnessMethods.WmiSetBrightness(Timeout, Brightness%)`, namespace `root\wmi` | Returns 0 on success |
| Brightness (external monitor) | Monitor Configuration API, which "use[s] the Display Data Channel Command Interface (DDC/CI)" | Works only on monitors that support DDC/CI |
| Both, in one library | **screen-brightness-control** 0.27.2 (MIT; Windows 10/11 classifiers) | Depends on `wmi` 1.5.1 (last release 2020) and pywin32; alternatively we call WMI/DDC-CI directly |
| Launch apps, files, URLs | Windows shell "open" (`os.startfile` / ShellExecute) | Standard |
| Window management | Standard shortcuts (Alt+Tab, Win+arrows, Win+D, Win+Tab, Win+Ctrl+←/→) via `SendInput` | `VK_LWIN` 0x5B |

### 11.6 Updated stack additions (verified 4 Dec 2026)
| Purpose | Package | Version | Licence | Phase |
|---|---|---|---|---|
| Exact volume | pycaw | 20260927 | MIT | B |
| COM for pycaw | comtypes | 1.5.0 | MIT | B |
| Brightness | screen-brightness-control | 0.27.2 | MIT | B |
| Custom poses | numpy only (own kNN) | — | — | C |
| Shapes | own $Q/$P implementation | — | from New BSD-licensed reference | C |
| *Rejected* | mediapipe-model-maker 0.2.1.4 | needs TensorFlow < 2.16 (Python ≤ 3.11) | Apache-2.0 | — |
| *Optional later* | onnxruntime-directml 1.24.4 (MIT) | GPU path via DirectML if CPU is too slow | MIT | E |
