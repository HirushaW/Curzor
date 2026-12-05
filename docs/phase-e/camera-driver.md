# Phase E: camera driver choice — V1

Status: built test-first after the on-device check on Hirusha's laptop ("USB2.0 HD UVC WebCam",
Windows 11, i5-1135G7). Through DirectShow it reported 30 fps but delivered 15; Media Foundation
delivered 30 at 640x480. At 15 fps the cursor updates half as often and lags about 33 ms more.

1. Setting `camera.backend` (Camera driver): `auto` (default), `directshow`, `media_foundation`.
2. Auto, on Windows: open with Media Foundation and measure the frames it really delivers for
   1 s. At ≥ 75 % of the asked-for rate it is kept. Otherwise DirectShow is opened and measured
   too, and the faster one is kept (the other is closed). The winner is
   remembered until Curzor quits, so restarts after a settings change don't measure again.
3. A named driver is used as is, falling back to OpenCV's default if it can't open the camera.
4. Curzor sets `OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS=0` before OpenCV loads (a value already
   set is kept). On the laptop, Media Foundation then opens in about 0.7 s instead of 22-27 s
   (about 7 s to create, then about 5.5 s for each of width, height and fps), with the same
   30 fps and about 6.8 % CPU. Before this, the first start through "auto" took 27-28 s.
5. The self-test reports the driver in use and the frame rate it measured over 2 s.

Tests: `tests/test_capture.py` (fast first driver kept, slow first loses and is closed, all slow
keeps the fastest, failed opens skipped, no probe takes the first, the winner is remembered, Media Foundation
first, the OpenCV variable set and a user value kept).
