# Curzor

**Control your Windows PC with your hand, using just your webcam.**

Curzor is a free, offline Windows app. Point with your index finger and the mouse cursor follows
your fingertip. Tap your fingertip on your thumb to click. Hand tracking runs on your own computer
(Google MediaPipe): no video ever leaves it, and the app has no networking code.

## Download and start

1. Download **[CurzorSetup.exe](https://github.com/HirushaW/Curzor/releases/latest/download/CurzorSetup.exe)**
   (Windows 10 or 11, 64-bit).
2. Run it. Windows may show "Windows protected your PC" because the installer isn't signed:
   click **More info**, then **Run anyway**.
3. Curzor puts an icon on your desktop. Double-click it to start. A camera view opens so you can
   see your hand and what Curzor recognises, and a short guide walks you through the gestures.

Curzor lives in the system tray, next to the clock. Click its icon to show the camera view;
right-click it for the menu. **Ctrl+Alt+H** pauses and resumes at any time.

| Camera view | Tray menu |
|---|---|
| <img src="docs/images/camera-view.png" width="420" alt="Curzor's camera view: the tracked hand drawn as dots and lines, the active region as a dashed box, and the current gesture in large text"> | <img src="docs/images/tray-menu.png" width="210" alt="Curzor's tray menu: Show camera view, Keyboard, Pause, Mode, Getting started, Gesture cheat sheet, Add your own gesture, Settings, More, Quit"> |

_The camera view opens at start. The yellow dot is your fingertip, which steers the cursor, and
the dashed box is the part of the picture stretched over your screen. (Pictured with a simulated
hand on a plain background instead of a webcam image.)_

## Gestures

![Six gestures: point and move, tap index on thumb, tap middle on thumb, two fingers up, fist, open hand](docs/images/gestures.png)

| Do this | Get this |
|---|---|
| Point and move your hand | Move the cursor (it follows your index fingertip) |
| Tap index fingertip on thumb | Left click where you pointed (the cursor holds still during the tap) |
| Two quick taps | Double click |
| Hold the tap, move, let go | Drag |
| Tap middle fingertip on thumb | Right click |
| Index and middle finger up, move your hand | Scroll |
| Fist | Clutch: the cursor stops so you can move your hand back |
| Open, spread hand held still for 1.5 s | Pause / resume |
| Hand leaves the camera | Buttons are released and the cursor stops |

The tray menu also has:

- **Keyboard (type with your hand)**: an on-screen keyboard. Point at a key and tap to type it,
  with word suggestions.
- **Mode**: Presenter (tap for next and previous slide), Draw (draw a shape to run a command),
  and Write (experimental: write letters in the air).
- **Add your own gesture**: teach Curzor a hand pose or a drawn shape, then choose what it does
  under More, Gesture bindings.
- **Gesture cheat sheet** and **Getting started** for a reminder of everything above.

Settings can turn on two-hand mode: with finger pinches and swipes also on, the other hand
controls media, volume and windows. They also hold dwell click (hold still to click, for anyone who finds tapping hard)
and every speed, smoothing and timing value. A **Test area** tab lets you try clicks safely.

## Tips for a smooth cursor

- **Light your hand well.** In a dim room most webcams lower their frame rate to get a brighter
  picture, and the cursor gets jumpier. The camera view shows a tip when this happens.
- Sit about an arm's length from the camera, palm towards it, with your whole hand in view.
- Small movements are enough: the middle of the camera picture is stretched over the whole screen.
  **More > Calibrate active region** fits it to where your hand is comfortable.

## Known limits

- Windows doesn't let any app send input to programs running **as administrator**, so Curzor
  can't click inside those windows.
- Gesture thresholds were tuned on real hand-model output and simulations, and the camera
  timing was measured on one laptop webcam. Accuracy on your camera and lighting may differ:
  every value can be adjusted in Settings.
- The installer isn't code-signed yet, hence the SmartScreen prompt.

## For developers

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

`Curzor.exe --self-test` checks an installation (model checksum, MediaPipe, Windows input, Qt,
settings, and with `--require-camera` the camera) and writes JSON to
`%APPDATA%\Curzor\self-test.json`. Every push to `main` is tested on Linux and Windows, and the
installer is built, installed and self-tested on Windows before it is published as the download
above.

Stack: Python 3.12, MediaPipe 1.3.0 (Tasks API), OpenCV, NumPy, PySide6-Essentials, Win32
`SendInput` via ctypes, PyInstaller, Inno Setup 7.

| Document | What's in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the code is organised |
| [docs/TESTING.md](docs/TESTING.md) | What the tests and CI cover, and a hands-on checklist |
| [docs/INSTALLER.md](docs/INSTALLER.md) | Packaging, the installer and code signing |
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | Modes, gesture map and roadmap |
| [docs/RESEARCH.md](docs/RESEARCH.md), [docs/HAND_MOTION_RESEARCH.md](docs/HAND_MOTION_RESEARCH.md) | Background research |
| docs/phase-b … phase-e | The design spec of each feature |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | Licences of bundled components |

The pictures in `docs/images` are redrawn with `python tools/make_readme_images.py`.

## Licence

Curzor's own code is released under the [MIT licence](LICENSE). The hand landmark model and the
libraries bundled in the installer keep their own licences, listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
