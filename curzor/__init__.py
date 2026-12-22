"""Curzor: control the Windows mouse with webcam hand gestures, fully offline."""

import os

# Must be set before OpenCV is imported. With OpenCV's Media Foundation "hardware transforms" on,
# opening some webcams takes 20-30 s (about 5 s per property set); off, under 1 s at the same
# 30 fps and CPU use. Measured on the target laptop: docs/phase-e/camera-driver.md.
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")

__version__ = "3.0.0"
APP_NAME = "Curzor"
