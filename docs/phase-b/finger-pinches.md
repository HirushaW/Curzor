# Phase B, module 2: finger-pinches — V1

Status: built test-first in PR 4 and unit-tested. It still needs a hands-on test with a webcam.
Capability map: [capability-map.md](capability-map.md). Depends on: two-hands.

## Objective
Recognise the 8 thumb pinches (thumb to the index, middle, ring and little fingertip, on the
dominant and the helper hand) as named **gesture events**. The `bindings` module will map those
events to actions. This module sends **no mouse or keyboard input** itself.

## Behaviour
1. Setting `gestures.finger_pinches` (default **off**, approved assumption 4). With it off, no
   events are produced and v1.0 is unchanged.
2. Each hand has one `FingerPinches` recogniser, with one hysteresis `PinchDetector` per finger.
   It uses the same `pinch_close`, `pinch_open` and `confirm_frames` settings as the v1.0 click.
3. **One finger at a time.** A finger can start a pinch only if:
   - it is the nearest fingertip to the thumb, and
   - its ratio is at most `CLEAR_WINNER` (0.6) times the next-nearest finger's, and
   - its tip is away from the palm (`pinch_min_reach`, the v1.0 guard against a thumb resting on
     a curled finger), and
   - no other finger on that hand is pinched.
   Neighbouring fingers often both come close to the thumb, so this stops a ring pinch from
   also firing a middle pinch.
4. **Events** are `FingerEvent(role, finger, kind)`, where role is "dominant" or "helper":
   - `down` when the pinch is confirmed, and `up` when it opens.
   - `tap`, together with `up`, when it was held for less than `gestures.hold_to_drag_ms`.
   - `hold`, once, when it has been held that long.
   - `cancel` instead of `up` when the hand is lost, when it jumps more than one hand size in a frame
     (most likely a different hand took the role), or when Curzor pauses.
     A cancelled pinch never counts as a tap.
5. Events reach modes as `FrameContext.events`. On the dominant hand in Cursor mode, the
   index and middle pinches stay the v1.0 click and right click. Their events are still emitted,
   and the bindings module must not bind them in Cursor mode.
6. The HUD and the preview show the pinch that is currently held, for example "Helper: ring pinch".

## Success criteria (automated)
1. With the setting off, no events are produced, and every v1.0 and two-hands test passes unchanged.
2. Each of the 8 pinches, held for 0.15 s on a synthetic hand, gives exactly `down`, `tap` and `up`
   for that role and finger, and nothing for any other finger.
3. Held for 1 s, a pinch gives `down`, then `hold` once, then `up`, and no `tap`.
4. A ring pinch where the middle fingertip is also near the thumb gives only ring events.
5. A fist with the thumb over the fingers, or a thumb resting on a curled finger, gives no events.
6. Losing the hand mid-pinch gives `cancel` and no `tap`. Pausing does the same.
7. Helper pinches never click, and dominant ring and little-finger pinches never click.
8. The 25-seed two-hand fuzz also checks that every `down` is followed by exactly one `up` or `cancel`.

## Found while building
- A ring pinch on the cursor hand also fired v1.0's right click, because the middle fingertip
  sits inside the click threshold too. With this module on, Cursor mode now clicks only when index
  or middle is the clear nearest of all four fingertips. With the module off, v1.0 is unchanged.
- The fuzz test found that shutdown, a settings rebuild, or a pause just before shutdown could
  leave a pinch without its `cancel`. All three now cancel.

## Unverified until the hands-on test
Real-hand reliability for the ring and little-finger pinches (target ≥ 95 % recognised), and
false events per 10 minutes. The 0.6 clear-winner factor is a first value chosen on synthetic data.

## Out of scope
Binding events to actions (module `bindings`), double-pinch, and two-finger pinches.
