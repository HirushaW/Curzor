# Phase C, module 3: Draw mode — V1

Status: built test-first. Capability map: [capability-map.md](capability-map.md). Depends on: strokes, bindings.

## Objective
Draw a shape in the air with the cursor hand and run the command bound to that shape, for example
a circle opens the screenshot tool.

## Behaviour
1. **Draw** is a mode next to Cursor and Presenter. Choose it from the mode menu (move the helper
   hand **left** and make a fist) or the tray. In the menu, Cancel is now "make a fist without moving".
2. **Pen.** Pinch thumb and index on the cursor hand to put the pen down; the pen is the point
   between the two fingertips. Opening the pinch lifts the pen and ends the stroke. Draw mode never
   moves the mouse or clicks.
3. **Recognising.** When the pen lifts, the stroke is matched against the shapes (strokes module).
   It is ignored if it is shorter than 8 points or smaller than `MIN_STROKE_SIZE` (1 hand size).
   A stroke longer than `MAX_STROKE_S` (6 s) is dropped; lift the pen to start again. Losing the hand or pausing drops the stroke.
4. A recognised shape gives `DrawEvent(name)`, bound as `draw.<name>`, using the profile of the app
   in front (as in Cursor mode). The HUD shows "Drew: circle" or "Not recognised" for 1.5 s.
5. A small always-on-top pad at the bottom centre of the screen shows the stroke while drawing.
6. Default bindings: circle = screenshot tool (Win+Shift+S), check = save (Ctrl+S), zigzag = undo
   (Ctrl+Z), square = maximise window, triangle = Task view.

## Success criteria (automated)
1. Drawing a circle with the pinch held, then opening the pinch, runs the circle binding once.
   A square runs the square binding.
2. A scribble runs nothing and the HUD says "Not recognised"; a tiny stroke is ignored silently.
3. Losing the hand or pausing mid-stroke runs nothing.
4. Draw mode sends no mouse action at all.
5. The mode menu's left item switches to Draw; a fist at the centre still cancels.
6. `draw.<name>` triggers are validated; the pad builds offscreen and follows the stroke.
