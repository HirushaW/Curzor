# Phase E: fingertip cursor, tap freeze, edges, smoothing, simpler menu — V1

Status: built test-first after Hirusha tried v3.0 on the laptop (old 15 fps build). Feedback: the
cursor should follow the index fingertip, not the palm; tapping index to thumb should click with
the cursor held still; the cursor was not smooth, lagged and did not reach the screen edges; the
camera view was not shown; keyboard and custom gestures were hard to find.

1. Steering point default `index_tip`. The research (HAND_MOTION_RESEARCH.md) notes the fingertip
   is the noisiest landmark and moves when you tap, so items 2 to 4 compensate for that.
2. Tap freeze. While moving, Curzor keeps the last 0.4 s of cursor positions with the thumb-to-
   finger gap. When a tap is confirmed it walks back while the gap was still widening (changes
   under 0.02 hand sizes are noise): that frame is where the finger began to bend. The cursor is
   put back there at once and held until the tap ends; the click lands there. Without this the
   bend moved the cursor about 250 px in the tests.
3. Drag with the fingertip: the drag starts at the aim, and an offset keeps the bent fingertip from
   making the cursor jump; it is cleared on release.
4. Quick taps: a touch below 0.6 x "pinch closes below" presses in one frame (a fast tap can last
   one frame); a lighter touch still needs the confirmation frames.
5. Edges: the active region reaches 4 % past each screen edge and the result is clamped after
   smoothing, so edges and corners are reached within 0.3 s instead of creeping. Region default
   centre y 0.40, 0.50 x 0.45, higher than before: the fingertip is above the hand, and the whole
   hand must stay in view to reach the bottom of the screen.
6. Smoothing: the 1€ filter ignores speeds under `jitter_speed` (200 px/s) when choosing its
   cutoff, so tracking noise on a still hand no longer opens the filter up (0 = the published
   filter). Defaults min_cutoff 0.8 Hz, beta 0.02, dead zone 2 px. In a simulation with fingertip-
   sized noise, shaking at rest drops by over 20 % with no more lag on a slow aiming move. Real
   hands still need the hands-on check in TESTING.md.
7. Settings from v1 (schema 1) are moved to these defaults where they were still at the old
   defaults; values the user changed are kept.
8. UI: the camera view opens at start (setting "Show the camera preview at start-up") and when the
   tray icon is clicked, with the current gesture in large text. The tray menu leads with Show
   camera view, Keyboard (type with your hand), Pause and Mode, then Getting started, the cheat
   sheet, Add your own gesture and Settings; set-up items are under More. Teaching a pose turns
   recognition of taught poses on.

Tests: `tests/test_fingertip.py`, `tests/test_ui_smoke.py` (tray menu, camera view at start).
