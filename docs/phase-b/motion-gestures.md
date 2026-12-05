# Phase B, module 3: motion-gestures — V1

Status: built test-first in PR 4. It still needs a hands-on test with a webcam.
Capability map: [capability-map.md](capability-map.md). Depends on: two-hands.

## Objective
Recognise **swipes** and a **knob** (turn a fist) as gesture events. The `bindings` module will
map them to actions, for example next and previous slide, or volume up and down. Like
finger-pinches, this module sends no input itself.

## Behaviour
1. Setting `gestures.motion_gestures` (default **off**). It works on the **helper hand** only,
   so it needs two-hand mode. The cursor hand moves all the time, so swipes on it would fire by
   accident. Presenter mode may enable dominant-hand swipes later.
2. **Swipe.** The helper's palm centre moves at least `SWIPE_DISTANCE` (1.5 hand sizes) within
   `SWIPE_WINDOW` (0.3 s), mostly along one axis (main axis ≥ 2 × the other). This gives
   `swipe_left`, `swipe_right`, `swipe_up` or `swipe_down`, in the user's (mirrored) view.
   After a swipe there is a `SWIPE_COOLDOWN` (0.5 s), so the return movement does not fire the
   opposite swipe. A fist never swipes, because a fist is the knob.
3. **Knob.** Make a fist with the helper hand and turn it like a dial. Every `KNOB_STEP`
   (15°) of roll gives one `knob` event with `value` +1 (clockwise in the user's view) or −1.
   A small wobble under one step gives nothing. Opening the hand ends the knob.
4. Events are `MotionEvent(role, kind, value)`. They are added to `FrameContext.events`
   next to the finger-pinch events. Hand loss and pause reset everything, and no event fires
   from movement that started before the hand was lost.
5. The HUD shows the last motion event for 1 s, for example "Helper: swipe left".

## Success criteria (automated)
1. With the setting off, or with two-hand mode off, there are no motion events, and all earlier
   tests pass unchanged.
2. A fast helper movement of 2 hand sizes to the user's left in 0.2 s gives exactly one
   `swipe_left`. The same works for right, up and down.
3. A slow movement (2 hand sizes in 1.5 s), a diagonal movement, and a move-and-return within the
   cooldown give no extra swipes.
4. Fast movement of the cursor hand gives no swipe.
5. Turning the helper fist 50° clockwise gives exactly three `knob +1` events, and turning it back
   gives −1 events. A ±10° wobble gives nothing.
6. A helper fist that moves fast gives no swipe, and an open helper hand that turns gives no knob.

## Unverified until the hands-on test
Whether the constants (1.5 hand sizes, 0.3 s, 15°) feel right, and how many false swipes come
from normal helper-hand movement in 10 minutes (target ≤ 1).
