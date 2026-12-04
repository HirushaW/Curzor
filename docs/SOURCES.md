# CURZOR — Source verification log

All checks performed live on **4 December 2026**. "Verified" means read directly from the primary source that day, not from memory or a blog.

## Package versions and licences (PyPI JSON API, `https://pypi.org/pypi/<name>/json`)

| Package | Latest version | Released | Licence (from PyPI metadata) | Windows | Status |
|---|---|---|---|---|---|
| mediapipe | 1.3.0 | 2026-12-03 | Apache 2.0 | win_amd64, win_arm64 wheels | Verified |
| opencv-contrib-python | 5.1.0.95 | 2026-11-17 | Apache 2.0 | yes | Verified |
| opencv-python | 5.1.0.95 | 2026-11-17 | Apache 2.0 | yes | Verified (not used; conflicts with contrib) |
| numpy | 2.5.5 | 2026-11-15 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0; requires Python ≥ 3.12 | yes | Verified |
| PySide6 | 6.12.1 | 2026-12-01 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; Python 3.10–3.15 | yes | Verified |
| pyinstaller | 6.22.3 | 2026-09-12 | GPLv2-or-later with special exception for bundled apps; Python 3.8–3.15 | yes | Verified |
| pyinstaller-hooks-contrib | 2026.10 | — | — | — | Verified: contains `hook-cv2.py`, **no mediapipe hook** |
| nuitka | 4.4.1 | 2026-12-01 | AGPL-3.0 | yes | Verified |
| pynput | 1.8.2 | 2026-05-12 | LGPLv3 | yes | Verified |
| pyautogui | 0.9.54 | 2023-05-24 | BSD | yes | Verified |
| pywin32 | 312 | 2026-06-04 | PSF | yes | Verified |
| pystray | 0.19.5 | 2023-09-17 | LGPLv3 | yes | Verified (not used; Qt tray instead) |
| onnxruntime | 1.32.0 | 2026-11-13 | MIT | yes | Verified |

mediapipe release history (PyPI): 0.10.31 (2025-12-18) … 0.10.35 (2026-04-27), 1.0.0 (2026-07-27), 1.0.1, 1.1.0, 1.1.1, 1.2.0, 1.2.2, 1.2.3, 1.3.0 (2026-12-03).

## Wheel inspection (mediapipe-1.3.0-py3-none-win_amd64.whl)

- SHA-256 of wheel: `33fc43feb0c4d7d4afbf585493fc6061eb33a202fc2b759d798593f87f44dd93`
- Contains `mediapipe/tasks/python/vision/hand_landmarker.py` and `gesture_recognizer.py`.
- Does **not** contain `mediapipe/python/solutions/hands` (legacy API gone).
- Does **not** bundle any `.task` model file.
- `HandLandmarkerOptions` defaults in source: `running_mode=IMAGE`, `num_hands=1`, `min_hand_detection_confidence=0.5`, `min_hand_presence_confidence=0.5`, `min_tracking_confidence=0.5`. Methods: `detect`, `detect_for_video`, `detect_async`.
- Declared dependencies: absl-py, certifi, numpy, sounddevice, flatbuffers, **opencv-contrib-python**, matplotlib.

## Model files (Google Cloud Storage, HTTP 200)

| Model | URL | Size | SHA-256 |
|---|---|---|---|
| hand_landmarker.task (float16) | https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task | 7,819,105 bytes | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` |
| gesture_recognizer.task (float16) | https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/latest/gesture_recognizer.task | 8,373,440 bytes | — |

Note: the URL says `latest`, so the file can change. Curzor will commit the exact file (or pin its hash) at M0.

## Documentation pages read

| Source | Facts used |
|---|---|
| [MediaPipe Hand Landmarker overview](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker) | 21 3D landmarks + world landmarks + handedness; IMAGE/VIDEO/LIVE_STREAM; option defaults; Pixel 6 benchmark CPU 17.12 ms / GPU 12.27 ms |
| [Hand Landmarker Python guide](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/python) | `from mediapipe.tasks.python import vision`; `detect_async(image, timestamp_ms)` with `result_callback`; busy task ignores new frames |
| [Gesture Recognizer overview](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer) | Canned gestures: None, Closed_Fist, Open_Palm, Pointing_Up, Thumb_Down, Thumb_Up, Victory, ILoveYou |
| [SendInput (Microsoft Learn)](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput) | Synthesises mouse input; returns events inserted; subject to UIPI, failures not reported |
| [MOUSEINPUT (Microsoft Learn)](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-mouseinput) | Absolute 0–65,535; VIRTUALDESK 0x4000 maps to whole desktop; WHEEL 0x0800, HWHEEL 0x1000, WHEEL_DELTA 120 |
| [1€ Filter project page (Casiez)](https://gery.casiez.net/1euro/) | Parameters mincutoff and beta; tuning procedure; citation CHI '12 pp. 2527–2530, DOI 10.1145/2207676.2208639 |

## Installer and prerequisites (added 4 Dec 2026)

| Source | Facts used |
|---|---|
| [Latest supported VC++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) | v14 covers Visual Studio 2017–2026; X64 permalink `https://aka.ms/vc14/vc_redist.x64.exe`; supports Windows 10 and 11 |
| [Redistributing Visual C++ files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) | Switches `/install /quiet /passive /norestart`; registry `...\VisualStudio\14.0\VC\Runtimes\x64` with `Major/Minor/Bld/Rbld/Version`; skip if a newer version is installed; app-local DLLs "not recommend[ed]" for servicing reasons |
| [Inno Setup downloads](https://jrsoftware.org/isdl.php) | Current version 7.1.1 (2026-10-28); commercial users asked to buy a licence |
| [Inno Setup 7 release notes](https://jrsoftware.org/files/is7-whatsnew.htm) | v7 builds 32-bit installers by default; `SetupArchitecture=x64` for 64-bit |
| [PyInstaller operating modes](https://pyinstaller.org/en/stable/operating-mode.html) | One-file is "a little slower to start up"; unpacks to `_MEIxxxxxx` temp folder |
| [PyInstaller usage](https://pyinstaller.org/en/stable/usage.html) | `--collect-all`, `--add-data SOURCE:DEST`, `--windowed/--noconsole` |
| Local `pefile` inspection of Windows wheels | mediapipe 1.3.0 and opencv-contrib 5.1.0.95 import no VC++ runtime DLLs; numpy 2.5.5 imports vcruntime140/_1; PySide6 6.12.1 bundles its own msvcp140/vcruntime140/concrt140; `libmediapipe.dll` imports WININET.dll |

Corrections made after these checks: RESEARCH.md previously said one-folder builds cause "fewer antivirus false positives" (not stated by PyInstaller's docs, removed) and called Inno Setup simply "free" (the site asks commercial users to buy a licence).

## Advanced features (added 4 Dec 2026, scope expansion)

| Source | Facts used |
|---|---|
| PyPI: mediapipe-model-maker | 0.2.1.4, released 2024-04-22, requires `tensorflow<2.16,>=2.10`, `tensorflow-addons` |
| PyPI: tensorflow 2.15.1 | Windows wheels for cp39, cp310, cp311 only |
| PyPI: pycaw / comtypes / screen-brightness-control / wmi / scikit-learn / onnxruntime-directml | 20260927 MIT · 1.5.0 MIT · 0.27.2 MIT · 1.5.1 (2020) MIT · 1.9.1 BSD-3 (not used) · 1.24.4 MIT |
| [$-family recognizers](https://depts.washington.edu/acelab/proj/dollar/index.html), [$P page](https://depts.washington.edu/acelab/proj/dollar/pdollar.html) | $1 UIST '07 pp. 159–168; $P ICMI '12 pp. 273–280; $Q MobileHCI '18 Art. 23; "142× faster" claim for $Q; New BSD License |
| [Gesture Recognizer docs](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer) | Handedness = subject's hands; "Passing a horizontally mirrored image will invert these outputs" |
| [Legacy MediaPipe Hands docs](https://github.com/google-ai-edge/mediapipe/blob/master/docs/solutions/hands.md) | Handedness "assuming the input image is mirrored"; `max_num_hands` default 2; superseded by Hand Landmarker (Mar 2023) |
| [Virtual-Key Codes](https://learn.microsoft.com/windows/win32/inputdev/virtual-key-codes) | VK_VOLUME_MUTE 0xAD, DOWN 0xAE, UP 0xAF, MEDIA_NEXT 0xB0, PREV 0xB1, STOP 0xB2, PLAY_PAUSE 0xB3, LWIN 0x5B |
| [KEYBDINPUT](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-keybdinput) | KEYEVENTF_UNICODE 0x0004; wScan = Unicode char, wVk must be 0; sent as VK_PACKET |
| [WmiSetBrightness](https://learn.microsoft.com/en-us/windows/win32/wmicoreprov/wmisetbrightness-method-in-class-wmimonitorbrightnessmethods) | `WmiSetBrightness(uint32 Timeout, uint8 Brightness)`, seconds and percent, root\wmi |
| [Monitor Configuration](https://learn.microsoft.com/en-us/windows/win32/monitor/monitor-configuration) | Uses DDC/CI to send commands to the monitor |

Not yet verified (spikes): two-hand fps on a Windows laptop; air-writing letter accuracy; which monitors respond to DDC/CI; whether WMI brightness works on the test laptop.

## GitHub reference projects (GitHub search API)

| Repo | Stars | Licence | Last push | Archived |
|---|---|---|---|---|
| google-ai-edge/mediapipe | 38,021 | Apache-2.0 | 2026-12-04 | no |
| google-ai-edge/mediapipe-samples | 2,910 | Apache-2.0 | 2026-12-03 | no |
| Viral-Doshi/Gesture-Controlled-Virtual-Mouse | 884 | GPL-3.0 | 2023-11-13 | no |
| google/project-gameface | 631 | Apache-2.0 | 2024-08-30 | **yes** |
| takeyamayuki/NonMouse | 204 | Apache-2.0 | 2026-08-27 | no |

## Not yet verified (to check in the M0/M1 spike, on Windows)

- Real fps / latency / CPU of mediapipe 1.3.0 on a Windows laptop (Google publishes only Pixel 6 numbers).
- Whether `LIVE_STREAM` or `VIDEO` mode gives lower latency in practice.
- GPU delegate availability for mediapipe Python on Windows (assume CPU).
- Exact PyInstaller recipe for mediapipe 1.x native libraries.
- Per-Monitor v2 DPI behaviour on a mixed-scaling multi-monitor setup.
- Gesture thresholds in §4 of the plan (starting values, need tuning).
- Which registry view the x64 VC++ Redistributable writes to on a clean machine (installer will check both).
- Installer and installed size, cold-start time.
- One source could not be opened: the HAL record of the 1€ paper (bot protection). The citation is confirmed from the author's own page instead.
