# Phase C, module 1: strokes — V1

Status: built test-first. Capability map: [capability-map.md](capability-map.md).

## Objective
Recognise a shape drawn in the air (a list of fingertip points) against templates, with the
`$Q` family's point-cloud matching (Vatavu, Anthony and Wobbrock 2018), so Draw mode can run a
command per shape. Pure Python and numpy; sends no input.

## Behaviour
1. A stroke is resampled to 32 evenly spaced points, scaled so its larger side is 1 (aspect kept)
   and moved so its centroid is at the origin. Point clouds ignore drawing direction and start
   point, so a circle drawn either way matches.
2. Matching is the greedy cloud match with weights, tried from several start points in both
   directions (as in $P/$Q); the smallest distance wins.
3. **Rejection.** A stroke is unknown if its best distance is above `MAX_DISTANCE` (1.25: redrawn
   shapes scored at most 1.0 and random scribbles at least 1.35 in calibration), or if the best
   and second-best shapes are nearly tied (`MIN_MARGIN`). Strokes shorter than `MIN_POINTS` points
   or smaller than `MIN_SIZE` (in hand sizes, checked by Draw mode) are ignored.
4. **Built-in templates** are generated in code: circle, check, triangle, square, zigzag, each also
   turned ±10° and ±20° (point clouds aren't rotation-invariant: without these a leaning square was
   read as a circle 59 % of the time). Users add
   their own (for example letters) later, with several samples per shape.
5. Templates are stored in `shapes.json` (name → list of samples, each a list of [x, y]), loaded
   robustly: bad samples are dropped, at most 50 shapes × 20 samples × 256 points. Names follow the
   taught-pose rule (1–30 lower-case letters, digits, `_`, `-`), because they become `draw.<name>`
   triggers, and can't reuse a built-in name.

## Success criteria (automated)
1. Each built-in shape, redrawn with noise (2 % jitter), rotated up to ±15°, scaled, moved and drawn
   in either direction, is recognised correctly ≥ 95 % of the time over 200 random tries per shape.
2. Random scribbles are rejected ≥ 90 % of the time; a straight line is rejected.
3. Resampling gives exactly 32 points with even spacing; degenerate strokes (a dot, one point,
   NaN) are rejected without errors.
4. A user template added with 3 samples is recognised, and saving then loading templates gives the
   same result; damaged files load safely.

## Limits
Matching takes about 1 ms per template sample on the dev box, so 50 user shapes × 20 samples would
take about a second at the end of a stroke. If that shows up in practice, add $Q's lower-bound
early abandoning.
