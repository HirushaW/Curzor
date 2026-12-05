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

## Findings on the laptop after v3.0 (fixed)

- Media Foundation on this webcam hands out every image twice (the copy about 2 ms later, pixel-
  identical), so counting reads showed 30 fps for 15 real images. Repeats are now not counted when
  measuring (`same_image`, a sparse pixel sample) and are dropped before tracking, so they cost no
  CPU and don't give the filter zero-length steps.
- The real limit is light: with auto exposure in evening light the webcam sends 15 new images a
  second; with a short exposure it sends 30 but too dark to track. When fewer than 20 new images a
  second arrive, the camera view and the self-test say so and suggest more light on the hand.
- `time.monotonic()` on Windows ticks in 15.6 ms steps: 186 of 446 frames had dt = 0, which the
  1€ filter skips, and its speed estimate swung wildly. Every timestamp now uses
  `time.perf_counter()` (a test keeps `monotonic` out of the code).
- On this webcam, opening a second driver while the first holds the camera stops the first for
  good. "Auto" now closes each driver before trying the next, and opens the winner again only if
  an earlier one was clearly faster (10 % more new images); on a near tie the one still open is
  kept. Here both send about 15, so DirectShow is kept with no reopen. The self-test now fails the
  camera check when it opens but sends no new images, or reports an error.
