<p align="center">
  <img src="docs/images/banner.svg" alt="Curzor: control your Windows PC with your hand. Just a webcam, no extra hardware, fully offline." width="100%">
</p>

<p align="center">
  <a href="https://github.com/HirushaW/Curzor/releases/latest/download/CurzorSetup.exe"><img src="https://img.shields.io/badge/Download-CurzorSetup.exe-2563eb?style=for-the-badge&logo=windows&logoColor=white" alt="Download CurzorSetup.exe"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-3.0.0-1e1b4b" alt="Version 3.0.0">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/works-offline-059669" alt="Works offline">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-ffc400" alt="MIT licence"></a>
</p>

<p align="center"><img src="docs/images/how-it-works.svg" alt="How it works: the webcam sees your hand, hand tracking finds 21 points on your PC, Curzor recognises the gesture, and the mouse moves, clicks or types" width="100%"></p>

## ⬇️ Get started in 3 steps

| 1. Download | 2. Install | 3. Start |
|:---:|:---:|:---:|
| [**CurzorSetup.exe**](https://github.com/HirushaW/Curzor/releases/latest/download/CurzorSetup.exe) | Run it. If Windows warns you: **More info → Run anyway** | Double-click **Curzor** on your desktop |

## ✋ Gestures

<p align="center"><img src="docs/images/gestures.png" alt="Six gestures: point and move, tap index on thumb to click, tap middle on thumb to right-click, two fingers up to scroll, fist to clutch, open hand held still to pause" width="100%"></p>

**Ctrl+Alt+H** pauses at any time. Two quick taps double-click, and holding a tap drags.

## ✨ What it can do

<p align="center"><img src="docs/images/features.svg" alt="Features: fingertip cursor, tap to click, scroll and right-click, on-screen keyboard, your own gestures, offline and private" width="100%"></p>

## 🖥️ The app

<table>
  <tr>
    <td align="center"><img src="docs/images/camera-view.png" width="420" alt="Camera view: the tracked hand, the steering fingertip as a yellow dot, the active region as a dashed box, and the current gesture in large text"></td>
    <td align="center"><img src="docs/images/tray-menu.png" width="220" alt="Tray menu: Show camera view, Keyboard, Pause, Mode, Getting started, Gesture cheat sheet, Add your own gesture, Settings, More, Quit"></td>
  </tr>
  <tr>
    <td align="center"><b>Camera view</b>: see what Curzor sees</td>
    <td align="center"><b>Tray menu</b>: next to the clock</td>
  </tr>
</table>

<sub>The banner, diagrams and gesture chart are illustrations. The app windows are real, shown with a simulated hand instead of a webcam picture.</sub>

## 💡 Tips

- 💡 **Light your hand well.** In dim light webcams slow down, and the cursor gets jumpy.
- 📏 Sit about an arm's length away, palm towards the camera.
- 🎯 **More → Calibrate active region** fits the cursor area to where your hand is comfortable.

<details>
<summary><b>Known limits</b></summary>

- Windows doesn't let any app control programs running **as administrator**, so Curzor can't click inside them.
- Tuned on hand-model output, simulations and one laptop webcam. Your camera and lighting may need small changes in Settings.
- The installer isn't code-signed yet, hence the SmartScreen prompt.

</details>

<details>
<summary><b>For developers</b></summary>

```powershell
# Windows, Python 3.12 x64
py -3.12 -m venv .venv; .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.lock
python -m pytest            # tests
python -m curzor --dry-run  # tracks and shows gestures, never touches the real mouse
python -m curzor

# Installer (PyInstaller + Inno Setup 7): Output\CurzorSetup-<version>.exe
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

- `Curzor.exe --self-test` checks an installation and writes JSON to `%APPDATA%\Curzor\self-test.json`.
- Every push to `main` is tested on Linux and Windows. The installer is built, installed and self-tested on Windows, then published as the download above.
- Stack: Python 3.12, MediaPipe 1.3.0, OpenCV, NumPy, PySide6-Essentials, Win32 `SendInput`, PyInstaller, Inno Setup 7.
- Docs: [architecture](docs/ARCHITECTURE.md) · [testing](docs/TESTING.md) · [installer](docs/INSTALLER.md) · [plan](docs/PROJECT_PLAN.md) · [research](docs/RESEARCH.md) · [hand-motion research](docs/HAND_MOTION_RESEARCH.md) · feature specs in `docs/phase-b` … `docs/phase-e`.
- Pictures in `docs/images` are redrawn with `python tools/make_readme_images.py`.

</details>

## 📄 Licence

Curzor's own code is released under the [MIT licence](LICENSE). The hand landmark model and the bundled libraries keep their own licences ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
