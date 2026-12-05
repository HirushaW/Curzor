# Phase B, modules 6 and 7: mode menu and Presenter mode — V1

Status: built test-first (bug found and fixed on the way: choosing a mode reset the pose
filter, which let the choosing fist turn into knob steps). It still needs a hands-on test with a webcam.
Capability map: [capability-map.md](capability-map.md). Depends on: bindings, motion-gestures.

## Objective
Switch between modes by hand, and add a **Presenter** mode for slide shows. The current mode is
always shown in the HUD.

## Mode menu
1. Setting `gestures.mode_menu` (default **off**). It needs two-hand mode, because the menu is
   opened and driven by the **helper hand**. `gestures.mode_menu_hold_ms` (default 600 ms).
2. **Open.** Hold the helper hand open and spread (the `OPEN` pose) and nearly still for
   `mode_menu_hold_ms`. The stillness test is the pause gesture's, applied to the helper hand.
   The menu doesn't open while paused (resume is the cursor hand's palm or Ctrl+Alt+H, as before).
3. **Choose.** The menu has four items around the point where it opened:
   up = **Cursor**, right = **Presenter**, down = **Pause**, left = **Cancel** (Phase C replaced it with **Draw**; a fist without moving cancels). Moving the helper
   palm at least `MENU_SELECT_DISTANCE` (0.8 hand sizes) from that point highlights the item in
   that direction; nearer than that highlights nothing. **Making a fist** with the helper hand
   chooses the highlighted item. A fist with nothing highlighted closes the menu without a change.
4. **Close without a change** on: a fist at the centre, Cancel, the helper hand lost, pause, or
   `MENU_TIMEOUT_S` (4 s) without choosing.
5. While the menu is open, the cursor hand keeps moving the cursor and clicking, but no binding
   runs, and the helper hand's pinches, swipes and knob steps are ignored. After the menu closes,
   helper motion and pinch events stay ignored until the helper hand leaves the fist, so the fist
   that chose an item never turns into knob steps.
6. A small always-on-top overlay (it never takes focus or clicks) shows the four items and the
   highlight, in the middle of the primary screen. The tray menu also gets a "Mode" submenu.

**Deviation from the plan.** The plan said "point at a mode and pinch to choose". V1 chooses with a
fist instead: a fist is the most reliable pose (no finger needs to be told apart), and it works
without the finger-pinches setting. Pointing is replaced by moving the whole helper hand toward
the item, which is easier to see on a webcam than a finger direction.

## Presenter mode
1. The cursor hand moves the pointer as in Cursor mode (the audience sees it), and the fist clutch
   still works.
2. A **thumb + index pinch = next slide** (Right arrow, sent when the pinch opens), a quick
   **thumb + middle pinch = previous slide** (Left arrow). There are no mouse clicks, drags or scrolling in Presenter mode,
   so nothing on the slide can be clicked or dragged by accident.
3. Bindings run in Presenter mode with the **Presenter** profile, whatever app is in front (so
   helper swipes change slides, and helper ring pinch blanks the screen with `b`). If the user
   removed the Presenter profile, Default is used.
4. Presenter mode is chosen from the mode menu or the tray. Pause and resume return to it.

## Success criteria (automated)
1. With `mode_menu` off, or two-hand mode off, a still open helper hand never opens a menu, and all
   earlier tests pass unchanged.
2. A still open helper hand for 0.6 s opens the menu; a moving one doesn't; the menu never opens
   while paused.
3. Moving the helper right by 1 hand size and making a fist switches to Presenter; up switches to
   Cursor; down pauses; left, centre, timeout, hand loss and pause close without a change.
4. While the menu is open, bindings don't run and helper events are dropped; the choosing fist
   gives no knob steps afterwards.
5. In Presenter mode an index pinch sends exactly one Right key and a middle pinch one Left key,
   with no mouse button at all; holding the pinch never starts a drag; the scroll pose never scrolls.
6. Bindings in Presenter mode use the Presenter profile even when another app is in front.
7. The overlay and the tray Mode submenu build offscreen and follow the engine state.

## Unverified until the hands-on test
Whether 0.6 s and 0.8 hand sizes feel right, and whether the next/previous pinches are reliable
enough for a live talk.
