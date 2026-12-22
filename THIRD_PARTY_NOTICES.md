# Third-party software in Curzor

Curzor's own code is under the MIT licence (LICENSE). The installer also bundles the following
components, which are not covered by that licence: each is used under its own.

| Component | Version | Licence | Source |
|---|---|---|---|
| MediaPipe (incl. `libmediapipe.dll`) | 1.3.0 | Apache-2.0 | https://github.com/google-ai-edge/mediapipe |
| Hand Landmarker model (`hand_landmarker.task`, float16) | SHA-256 `fbc2a300…cde1` | Apache-2.0 | https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker |
| OpenCV (opencv-contrib-python) | 5.1.0.95 | Apache-2.0 | https://github.com/opencv/opencv-python |
| NumPy | 2.5.5 | BSD-3-Clause (and bundled licences) | https://numpy.org |
| Qt for Python (PySide6-Essentials, shiboken6) | 6.12.1 | LGPL-3.0 | https://www.qt.io/qt-for-python — the Qt libraries are shipped as separate, replaceable DLLs |
| Matplotlib, Pillow and other dependencies pulled in by MediaPipe | as installed | PSF-based / HPND / BSD | see each package |
| CPython | 3.12 | PSF License | https://www.python.org |
| PyInstaller bootloader | 6.22.3 | GPL-2.0-or-later with bootloader exception | https://pyinstaller.org |
| Microsoft Visual C++ Redistributable (x64) | v14 | Microsoft software licence terms | https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist |

The installer is built with Inno Setup 7 (https://jrsoftware.org/isinfo.php).
