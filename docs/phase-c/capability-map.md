# Phase C (v2.0): custom gestures — capability map

Goal from PROJECT_PLAN.md §9: "A new user teaches and uses a pose and a shape in under 2 minutes;
≥ 90 % recognition on their own samples." Per-app auto profiles already shipped in Phase B.
Each module gets its own spec and PR, built in the order below. Everything stays off until used.

| Module id | Responsibility | Depends on |
|---|---|---|
| taught-poses | Teach a hand pose by holding it for 2 s (about 40 samples). Recognised with k-nearest neighbours on scale- and rotation-free finger features, with a "none" margin so unknown hands stay unknown. Saved in `poses.json`. Bindable as `dominant.pose.<name>` / `helper.pose.<name>` (fires once when held 0.4 s). Similarity warning when a new pose is too close to a built-in or taught one. | bindings |
| strokes | `$Q` point-cloud recogniser (pure, tested on synthetic strokes). Built-in templates generated in code (circle, check, zig-zag, arrows, square, triangle); letters are user-recorded. Templates in `shapes.json`. | — |
| draw-mode | (built) Draw mode: the cursor hand's index fingertip is the pen; pen down while thumb + index are pinched. On release the stroke is matched and its binding `draw.<shape>` runs. A trail overlay shows the stroke. Joins the mode menu (left), with Cancel moving to "fist at the centre". | strokes, bindings |
| teach-ui | (built) "Teach a pose…" and "Record a shape…" wizards (Settings and tray): countdown, live sample count, similarity warning, test-it step, rename/delete. Taught poses and shapes appear in the bindings editor's gesture list. | taught-poses, strokes |
| profile-files | (built) Export/import one `.curzor.json` file holding bindings, taught poses and shapes. Import is validated like `bindings.json` (bad rows dropped, size limits) and asks Replace or Merge. | taught-poses, strokes |

Build order: strokes → taught-poses → draw-mode → teach-ui → profile-files.

Deliberately not in V1: poses that move (dynamic gestures beyond swipes/knob), two-hand shapes,
cloud sharing of profiles (Curzor stays offline).
