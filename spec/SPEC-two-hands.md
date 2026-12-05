# Spec: two-hands (Phase B, module 1) — V1

Status: approved 4 Dec 2026 (plan defaults); implemented in PR 4. Module `two-hands` in [capability-map.md](capability-map.md). No code until approved.

## Objective
Let Curzor follow two hands at once and give each a fixed role: the **dominant** hand drives the
cursor exactly as in v1.0, and the **helper** hand is tracked and classified but sends no input yet.
Later modules (`finger-pinches`, `motion-gestures`, `mode-menu`) read the helper hand's
position and pose. The user, Hirusha, is right-handed by default (approved assumption 1) and can swap.

Turning two-hand tracking off (the default, approved assumption 4) keeps v1.0 behaviour exactly.
That setting is also the eco option.

## Behaviour
1. **Settings** (in the `tracking` group, so they are editable in Settings and saved in settings.json):
   - `two_hands` (bool, default **off**). On: track 2 hands. Off: track 1, like v1.0.
     It replaces `num_hands`. An old settings file with `num_hands: 2` loads as `two_hands: true`.
   - `dominant_hand` ("right" | "left", default "right"). It replaces `control_hand`. Old values
     load as follows: "left" → left, and "right" or "any" → right.
2. **Role assignment** for each frame, on hands after the existing mirror and `swap_handedness` correction:
   - With one hand visible, it is the dominant hand whatever its label. One-hand use stays as easy as v1.0.
   - With two hands visible, the hand whose label matches `dominant_hand` is dominant and the other
     is the helper. If both carry the same label (a model mistake), the one nearer last frame's
     dominant hand's wrist keeps the role.
   - **No role flicker.** If the labels swap for fewer than `gestures.confirm_frames` frames while
     both hands stay put, the roles follow position continuity (nearest wrist), not the label.
3. **The engine** passes the helper to modes as `FrameContext.helper` (`HandFeatures | None`) and
   `FrameContext.helper_pose` (a stabilised `Pose`). `other_hands` is removed. `EngineStatus` gains
   `helper_present` and `helper_pose`. The pause gesture stays on the dominant hand only.
4. **Safety.** A lone hand seen right after two hands is matched to the nearer of the two
   previous wrists (added during implementation). So the helper can't take over the cursor
   because the dominant hand was missed for a frame. Once the dominant hand counts as lost
   (`hand_lost_ms`), a lone hand becomes dominant again.
   Also: Losing or gaining the helper hand never changes cursor state. A drag in progress
   survives the helper appearing, disappearing or flickering.
5. **"Raise your right hand" check.** This is a short dialog in Settings and in the tray menu. The
   user shows only their right hand for 1.5 s. If the model labels it "Left" in at least 80 % of the
   sampled frames, Curzor offers to turn on `swap_handedness`. If fewer than 5 frames have a hand,
   it asks the user to try again.
6. **HUD and preview** show both hands. The preview labels them "cursor" and "helper", and the HUD
   shows a small helper indicator with its pose.

## Tech stack
No new dependencies. Python 3.12, mediapipe 1.3.0 (`num_hands=2`), PySide6-Essentials 6.12.1.

## Commands
```
Test (Linux):   QT_QPA_PLATFORM=offscreen python -m pytest -q
Test (Windows): python -m pytest -q
Build:          powershell -ExecutionPolicy Bypass -File packaging\build.ps1
Dev run:        python -m curzor --dry-run
```

## Project structure
- `curzor/roles.py` (new): `assign_roles(hands, dominant, previous) -> Roles`, which is pure logic.
- `curzor/engine.py`, `curzor/modes.py`, `curzor/config.py`: wiring, the `FrameContext` fields and the settings migration.
- `curzor/ui/handedness_dialog.py` (new), plus `ui/controller.py`, `ui/hud.py` and `ui/preview.py`.
- Tests in `tests/test_roles.py` (new), `tests/test_engine.py`, `tests/test_config.py` and `tests/test_ui_smoke.py`.

## Code style
Same as v1.0: frozen dataclasses for data, pure functions for recognition logic, no Qt in
anything under `curzor/` except `curzor/ui/`, and timing from the frame capture timestamp.

## Testing strategy
- Test first (test-driven-development). Every behaviour above gets a failing test before code.
- Synthetic hands from `tests/handgen.py`, with a label and position given per hand. There are tests
  for label swap flicker, same-label pairs, one hand to two hands and back, and a drag while the
  helper appears and disappears.
- Real-model check: *changed during implementation.* The repo has real landmarks but no
  photos, so a composed two-hand image can't be built offline. The real tracker already runs
  with `num_hands=2` in tests and in `--self-test`. Real two-hand labelling is checked in the
  hands-on test (docs/TESTING.md, "Two hands").
- The 25-seed engine fuzz is extended with a random helper hand, and the no-stuck-button invariant still holds.
- Settings migration tests cover old files with `num_hands` and `control_hand`.
- Windows CI: the full suite, plus a self-test that runs the tracker with 2 hands.

## Boundaries
- Always: keep v1.0 behaviour identical when `two_hands` is off, run the full suite before each
  commit, and never send input from the helper hand in this module.
- Ask first: adding a dependency, changing a default that changes v1.0 behaviour, merging.
- Never: skip or weaken a test to pass CI, or push to main.

## Success criteria
1. With `two_hands` off, all v1.0 tests pass unchanged, apart from renamed settings.
2. With two synthetic hands, the cursor follows only the dominant hand. 0 clicks come from helper pinches.
3. A label swap lasting fewer than `confirm_frames` frames causes 0 role changes. A real swap of the
   hands' positions changes roles within `confirm_frames` + 1 frames.
4. 0 stuck buttons in the extended fuzz (25 seeds), and a drag survives helper flicker.
5. Old settings files migrate as described, with no exception and no data loss.
6. The handedness check offers the swap when ≥ 80 % of its frames are labelled the wrong way.
7. On Hirusha's laptop: ≥ 20 fps with two hands visible. This is measured in the hands-on test
   and can't be verified in CI, so it is reported as unverified until then.

## Changes from v1.0 behaviour
- v1.0's strict "Controlling hand: right/left" mode, which ignored the other hand completely
  even when it was alone, is gone. A lone hand always drives the cursor (unless it is the helper
  right after two hands were seen). Old settings migrate to `dominant_hand`.

## Out of scope (deferred)
- Any action from the helper hand: these come in `finger-pinches`, `motion-gestures` and `mode-menu`.
- Two cursors, or two-hand zoom and rotate gestures. These aren't in the Phase B plan.
- Automatic left/right detection without asking. The check dialog is enough for v1.5.

## Open questions
None blocking. Test hardware is still unknown, so criterion 7 waits for the hands-on test.
