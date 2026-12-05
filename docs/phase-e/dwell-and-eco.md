# Phase E: dwell click and eco idle — V1

Status: built test-first (guards mutation-checked). Needs the hands-on test.

## Dwell click
1. Settings (Gestures): `dwell_click` (off), `dwell_ms` (800 ms), `dwell_radius_px` (25 px).
2. In Cursor mode, after the cursor has moved farther than the radius, holding it within the
   radius for `dwell_ms` left-clicks once where the cursor is (no jump). It clicks again only after
   another move farther than the radius.
3. No dwell click when the hand first appears and stays still, after a pinch, during or after a
   clutch or scroll (each needs a new move first), or across hand loss. Pinches keep working.
4. Presenter mode never dwell-clicks (a click there would change slides).
5. The HUD shows "Dwell click 60%" and fills its progress ring.

## Eco idle
1. Settings (Tracking): `eco_idle` (on), `eco_idle_fps` (10).
2. After 3 s with no hand (neither role) the pipeline skips frames so the tracker runs at most
   `eco_idle_fps` times a second; the first frame that sees a hand restores the full rate. A hand is
   therefore picked up within about 1/`eco_idle_fps` s.

## Success criteria (automated)
Dwell: off never clicks; one click per stop, where the cursor rests; no click on appearing, after a
clutch, after hand loss; tremor within the radius still clicks and a real move re-arms; progress
reported; Presenter never dwell-clicks. Eco: full rate for the first 3 s, then about 10 fps, full
rate again as soon as a hand is seen; off processes every frame.
