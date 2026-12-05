# Phase E (v3.0): polish — capability map

Goal from PROJECT_PLAN.md §9: accessibility (dwell click for users who can't pinch), tutorial,
code signing, performance tuning, optional GPU/ONNX path if CPU is too slow. Sign-off: Hirusha.

| Module id | Responsibility | Status |
|---|---|---|
| dwell-click | Hold the cursor still to left-click (off by default). | built, [dwell-and-eco.md](dwell-and-eco.md) |
| eco-idle | After 3 s without a hand, run the tracker only a few times a second (on by default). | built, [dwell-and-eco.md](dwell-and-eco.md) |
| tutorial | "Getting started": one live-checked step per basic gesture, shown once at start-up and from the tray. | built, [tutorial-and-cheat-sheet.md](tutorial-and-cheat-sheet.md) |
| cheat-sheet | Every gesture and binding for the current settings, from the tray. | built, [tutorial-and-cheat-sheet.md](tutorial-and-cheat-sheet.md) |
| performance | Measured: the gesture engine takes about 0.2 ms per frame with every feature on (a test keeps it under 5 ms); the MediaPipe tracker dominates. Eco-idle is the lever while idle. | measured; device numbers pending the hands-on test |
| camera-driver | Measures the webcam's real frame rate and picks DirectShow or Media Foundation, whichever delivers more (found on the device: 15 vs 30 fps). | built, [camera-driver.md](camera-driver.md) |
| signing | How to sign the app and installer, in [../INSTALLER.md](../INSTALLER.md). Needs a certificate decision from the owner. | documented |
| gpu-onnx | Not built: only worth it if the hands-on test shows the CPU path is too slow. | deferred |
