# Phase C, module 4: teaching wizards — V1

Status: built test-first. Capability map: [capability-map.md](capability-map.md). Depends on: taught-poses, strokes, draw-mode.

## Objective
"A new user teaches and uses a pose and a shape in under 2 minutes." One window, **Teach gestures…**
(tray menu and Settings → Gestures), with a pose tab and a shape tab.

## Teach a pose
1. Type a name (lower-case letters, digits, `_`, `-`; up to 30) and pick the hand: cursor hand or
   helper hand.
2. **Start**: 2 s to get the pose ready (countdown on screen), then 2 s of recording. The cursor is
   paused while recording, as in the other calibration windows. Curzor needs at least 20 samples
   of the chosen hand; if it saw fewer, it says so and nothing is saved.
3. Afterwards the window shows the similarity warnings (built-in fist/open/two/point, or a taught
   pose). **Save** stores the pose (replacing one with the same name), then the pose can be bound
   in Gesture bindings. Taught poses are listed with **Delete**.

## Record a shape
1. Type a name (same rule; not one of the built-in shape names). **Start** switches to Draw mode in
   recording mode: strokes are captured, nothing runs.
2. Draw the shape 3 times (pinch, draw, open). The window counts them and shows each one.
3. **Save** stores the 3 samples in `shapes.json`; the previous mode comes back. Closing the window
   or **Cancel** also ends recording and restores the mode. User shapes are listed with **Delete**.

## Success criteria (automated, offscreen)
1. A pose recording fed with synthetic frames goes countdown → recording → done, collects the chosen
   hand's samples, shows warnings, and Save emits the name and samples; too few samples can't be saved.
2. Bad, duplicate-built-in or empty names are refused with a message.
3. Shape recording collects 3 captured strokes, then Save emits them; the controller turns stroke
   capture on and restores the mode afterwards, also on cancel.
4. The controller saves poses/shapes to their files, updates the engine at once, and the new pose or
   shape appears in the bindings editor; Delete removes it.
