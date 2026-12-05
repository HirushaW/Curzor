# Phase E: camera driver choice — V1

Status: built test-first after the on-device check on Hirusha's laptop ("USB2.0 HD UVC WebCam",
Windows 11, i5-1135G7). Through DirectShow it reported 30 fps but delivered 15; Media Foundation
delivered 30 at 640x480. At 15 fps the cursor updates half as often and lags about 33 ms more.

1. Setting `camera.backend` (Camera driver): `auto` (default), `directshow`, `media_foundation`.
2. Auto, on Windows: open with DirectShow (it opens fastest) and measure the frames it really
   delivers for 1 s. At ≥ 75 % of the asked-for rate it is kept. Otherwise Media Foundation is
   opened and measured too, and the faster one is kept (the other is closed). The winner is
   remembered until Curzor quits, so restarts after a settings change don't measure again.
3. A named driver is used as is, falling back to OpenCV's default if it can't open the camera.
4. The self-test reports the driver in use and the frame rate it measured over 2 s.

Tests: `tests/test_capture.py` (fast first driver kept, slow first loses and is closed, all slow
keeps the fastest, failed opens skipped, no probe takes the first, the winner is remembered).
