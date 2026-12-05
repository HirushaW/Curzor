# Phase D: Write mode spike — V1 (experimental)

Status: built test-first. **Go/no-go pending the hands-on test.** Capability map:
[capability-map.md](capability-map.md).

## Objective
Find out whether letters written in the air can be typed reliably enough to ship. PROJECT_PLAN.md
§9: Write mode ships only with ≥ 90 % letter accuracy. The Keyboard mode stays the reliable way to
type.

## What was built
1. **Letters** (`gestures/letters.py`): lower-case a–z as simple stroke skeletons written for
   Curzor, each also turned ±10°. A letter is one or more strokes. Each stroke is resampled on its
   own (every stroke gets at least 6 of the 48 points, so the dot of an i counts) and the points
   form one cloud matched with `$P`, so stroke order and direction don't matter. A fast
   nearest-neighbour pre-filter picks 8 templates for the full match (about 20 ms per letter).
   A letter farther than `MAX_LETTER_DISTANCE` (2.4), or with a runner-up within 3 %, is "Not
   recognised".
2. **Write mode** (`write_mode.py`, tray "Write (experimental)"): the pen is the thumb–index
   midpoint while pinched, as in Draw mode; points are kept only while the fingers are closed, so
   opening the pinch adds no tail. The letter ends after the pen is up for 0.6 s, then is typed
   with `TypeText`. One straight stroke to the right is a space, to the left Backspace. Letters
   smaller than 0.6 hand sizes, longer than 8 s, or cut short by losing the hand type nothing.
   The mouse never moves. The HUD shows "Wrote: a" / "Not recognised"; the draw pad shows the stroke.
3. **Benchmark** (`python -m curzor.write_bench`): writes every letter 40 times as a simulated
   hand (lean ±12°, uneven width and height, shear, wobble, shaky pen, any stroke order and
   direction, any size and place) and prints accuracy and confusions.

Fixed on the way (also in Draw mode): while a pinch opens, its release takes a few frames to
confirm, and the fingertip midpoint jumped meanwhile, adding a tail to every stroke.

## Findings
- Synthetic accuracy: about 97 % (tests require ≥ 95 % overall, ≥ 80 % for each letter). The
  remaining confusions are i→l (a missed dot), a→u, n→m and f→p.
- Rejection is weak: random scribbles score like real letters (their distances overlap), so a
  scribble usually types some letter. Backspace (a stroke to the left) undoes it.
- The synthetic score is an upper bound: real air-writing on a webcam is shakier and people form
  letters differently.

## Go/no-go (hands-on)
Write each letter 5 times in Write mode, in your own style, and count how many are typed right.
Ship (leave Write mode in the tray, drop "experimental") only at ≥ 90 %; otherwise keep it hidden
and rely on Keyboard mode. A likely next step if it falls short: let users record their own
letters with the shape recorder, which usually lifts `$P` accuracy a lot.

## Success criteria (automated)
1. Strokes are resampled separately (no points along a pen-up jump); bad input is refused.
2. Synthetic writing ≥ 95 % overall and ≥ 80 % per letter; 98 % of correct letters under the
   threshold.
3. Driving a simulated hand: "hi" and "cat" are typed; a two-stroke t waits for the pause; the
   line strokes are space and Backspace; tiny letters, hand loss and overlong letters type nothing;
   no mouse action ever.
