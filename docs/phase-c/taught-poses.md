# Phase C, module 2: taught poses — V1

Status: built test-first. Capability map: [capability-map.md](capability-map.md). Depends on: bindings.

## Objective
Let the user teach Curzor a hand pose of their own (for example "rock", "thumbs up", "three
fingers") and bind it to a command, with a warning when it is too close to a pose Curzor already
knows.

## Behaviour
1. **Features.** Each hand is described by 17 numbers that don't change with the hand's size,
   position or turn: each finger's straightness (4), thumb-to-fingertip distances (4), the
   distances between neighbouring fingertips (3), how far each fingertip is from the palm centre
   (4), and how far the thumb tip is from the index and little-finger knuckles (2). All are divided
   by the hand size.
2. **Samples.** A taught pose keeps its samples as hand landmarks (centred on the wrist, divided by
   the hand size), so the features can be improved later without re-teaching. Teaching records about
   40 samples (2 s). Stored in `poses.json` next to `settings.json`, loaded robustly: bad samples
   dropped, at most 30 poses × 200 samples, names are 1–30 letters, digits, `_` or `-`.
3. **Recognition** is k-nearest neighbours (k = 5) in feature space. A hand is a taught pose only
   if at least 3 of its 5 nearest samples belong to that pose **and** their mean distance is within
   the pose's radius: 3 × the typical distance between that pose's own samples, but at least
   `MIN_RADIUS`. Anything else is "no taught pose", so ordinary hands don't fire.
4. **Events.** Setting `gestures.taught_poses` (default **off**). A pose held for 0.4 s gives one
   `PoseEvent(role, name)`; it fires again only after the hand has left that pose. It works on the
   cursor hand and, in two-hand mode, the helper hand. Bindable as `dominant.pose.<name>` and
   `helper.pose.<name>`.
5. **Similarity warnings** when teaching: if 30 % or more of the new samples are recognised as an
   existing taught pose, or most of them are a built-in pose (fist = clutch, open hand = pause,
   two fingers = scroll, pointing), the wizard says which one and suggests a different pose.

## Success criteria (automated)
1. Features are equal (within 1e-6) for the same hand moved, scaled and turned in the image plane.
2. Teaching "point" and "two" from 40 noisy synthetic samples each: fresh noisy samples of each are
   recognised ≥ 95 % of the time; relaxed, open and fist hands are "no taught pose" ≥ 95 %.
3. Holding a taught pose 0.4 s gives exactly one event; holding it 3 s still one; leaving and
   returning gives a second. Nothing while paused or with the setting off.
4. A binding `helper.pose.rock` runs its command; trigger names are validated (bad names refused).
5. Teaching a pose that is really a fist warns about the built-in fist; teaching a copy of a taught
   pose warns about that pose; a distinct pose gives no warning.
6. Damaged, hostile or oversized `poses.json` files load safely; save then load gives the same poses.
