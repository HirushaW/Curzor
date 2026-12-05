# CURZOR

**Control your Windows PC with your hands, using just your webcam.**

Curzor is an offline Windows desktop app. It uses the laptop or USB webcam and on-device hand tracking (Google MediaPipe) to move the cursor with your hand, and gestures to click, right-click, double-click, drag and scroll. No video ever leaves your computer, and the app contains no networking code.

## Status

**v1.0 (Phase A, mouse replacement): built, unit-tested and CI-built; needs hands-on testing on a real Windows PC with a webcam.** See [docs/TESTING.md](docs/TESTING.md) for exactly what is and isn't verified.

**Phase B (gesture platform, v1.5): started.** Module 1 of 7, two-hand mode with a dominant and a helper hand, is built and unit-tested and is off by default. See [docs/phase-b/capability-map.md](docs/phase-b/capability-map.md).

## Gestures (Cursor mode)

| Do this | Get this |
|---|---|
| Point and move your hand | Move the cursor (it follows your index fingertip) |
| Tap index fingertip on thumb | Left click, where you pointed: the cursor holds still during the tap (two quick taps = double click) |
| Hold the tap (0.3 s), move, release | Drag |
| Tap middle fingertip on thumb | Right click |
| Index + middle finger up, move hand up/down/sideways | Scroll (further = faster) |
| Fist | Clutch: the cursor freezes so you can reposition your hand |
| Open, spread, still hand for 1.5 s | Pause / resume |
| **Ctrl+Alt+H** | Pause / resume, at any time |
| Hand leaves the camera | Buttons are released and the cursor stops |

Every value (speed, smoothing, pinch thresholds, timings, active region…) is adjustable in **Settings** (right-click the tray icon), with a **Test area** tab to try gestures safely, a **camera preview** that shows what Curzor sees, and a 10-second **calibration** of the active region.

## Build and run

```powershell
# Development (Windows, Python 3.12 x64)
py -3.12 -m venv .venv; .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.lock
python -m pytest            # unit + integration tests
python -m curzor --dry-run  # track and show gestures without touching the real mouse
python -m curzor            # the real thing

# Installer: dist\Curzor (PyInstaller) -> Output\CurzorSetup-1.0.0.exe (Inno Setup 7)
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

`Curzor.exe --self-test` checks an installation (model checksum, MediaPipe, Windows input, Qt, settings) and writes JSON to `%APPDATA%\Curzor\self-test.json`.

## Documents

| Document | What's in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the code is organised and where later phases plug in |
| [docs/phase-b/](docs/phase-b/capability-map.md) | Phase B capability map and the spec of each module built from it |
| [docs/TESTING.md](docs/TESTING.md) | What the tests cover, what CI verifies on Windows, and the hands-on test checklist |
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | Plan v0.2: modes, gesture map, roadmap (phases A–E), risks |
| [docs/RESEARCH.md](docs/RESEARCH.md) | Research report and pinned stack |
| [docs/HAND_MOTION_RESEARCH.md](docs/HAND_MOTION_RESEARCH.md) | What a webcam can measure of hand motion, lessons from robotics and HCI, gesture recommendations by phase |
| [docs/INSTALLER.md](docs/INSTALLER.md) | Packaging and installer plan |
| [docs/SOURCES.md](docs/SOURCES.md) | Verification log of versions, licences and documentation facts |

## Stack

Python 3.12 · mediapipe 1.3.0 (Tasks API) · opencv-contrib-python 5.1.0.95 · numpy 2.5.5 · PySide6-Essentials 6.12.1 · Win32 `SendInput` via ctypes · PyInstaller 6.22.3 · Inno Setup 7 · Microsoft VC++ Redistributable (bundled)

## Known limits

- Windows blocks injected input into apps running **as administrator** (UIPI), so Curzor can't click inside those windows.
- Thresholds were checked on real MediaPipe output from sample photos and on synthetic hands, but have not yet been tuned on a live webcam (milestone M5).
