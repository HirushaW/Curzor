# Phase B, module 1: two-hands

Status: built and unit-tested; waiting for review and for a hands-on test with a webcam.
Capability map: [capability-map.md](capability-map.md). Depends on: the v1.0 engine only.

## What it does

- **Two-hand mode** (Settings → Tracking, off by default). The *dominant* hand drives the cursor
  and makes every v1.0 gesture. The other hand is the *helper* hand. In this module the helper
  does nothing yet; it is tracked, given to every mode as `FrameContext.helper` together with its confirmed pose (`FrameContext.helper_pose`, also in `EngineStatus`), and shown in the
  HUD and the camera preview. Later modules (finger-pinches, mode-menu) give it its jobs.
- **Dominant hand** setting: right (default) or left.
- **"Raise your right hand" calibration** (tray menu and Settings → Tracking): Curzor looks at one
  raised right hand for 1.5 s. If the model calls it "Left", the *Swap left/right labels* setting
  is turned on for this camera; if it calls it "Right", the setting is turned off.
- **Eco option**: in two-hand mode, track one hand only. Costs as little CPU as v1.0. Only the
  dominant hand works; the helper hand should stay out of view.

With two-hand mode off, nothing changes for a v1.0 user: same hand selection, same tracker
settings, same HUD text. Old `settings.json` files load unchanged (`schema_version` stays 1,
the three new keys take their defaults).

## Settings added (group `tracking`)

| Key | Default | Meaning |
|---|---|---|
| `two_hands` | `false` | Two-hand mode on/off |
| `dominant_hand` | `"right"` | Which hand drives the cursor in two-hand mode |
| `eco_one_hand` | `false` | Two-hand mode: ask the tracker for one hand only |

`config.tracked_hands()` gives the number of hands the tracker is asked for: `num_hands` when
two-hand mode is off, otherwise 2 (or 1 with eco). In two-hand mode the v1.0 settings
*Hands to track* and *Controlling hand* are not used.

## How roles are decided (`curzor/roles.py`)

MediaPipe's Left/Right label is right most of the time but can flicker for a frame or two, and
it sometimes calls both hands the same. A cursor that jumps to the other hand, or a drag handed
to the helper, would be a false action, so `RoleTracker` uses three rules in this order.

1. **Continuity.** A hand close to where a role's hand was in the last frame keeps that role.
   A hand whose label agrees with the role may have moved up to 2.5 hand sizes. A hand whose
   label disagrees keeps the role only if it moved less than 1 hand size (a flicker on the same
   hand), or less than 0.75 if the role's hand was missing for a moment.
2. **Label.** A hand that is new takes the role its label names. If that role is taken (both
   hands called "Right"), it takes the free role. A third hand, and a hand with no label, are ignored.
3. **Correction.** A hand that reports the other role's label for 0.4 s changes role (two hands
   that both do so swap). So a wrong first guess heals itself in under half a second.

A role whose hand is missing is kept free for *Hand lost after* (200 ms by default), the same
time v1.0 already waits before it releases a drag. All timing uses the frame timestamps.

Safety rules that hold in two-hand mode (each one has a test):

- The helper hand never moves the cursor, clicks, scrolls or pauses, whatever pose it makes.
- A drag by the dominant hand is not affected by the helper hand appearing, leaving or changing pose,
  nor by a few frames of wrong labels.
- If the dominant hand leaves during a drag, the button is released after *Hand lost after*,
  even when the helper hand is still in view. The helper never inherits the drag.
- The pause gesture (open palm 1.5 s) belongs to the dominant hand only.

## Files

| File | Change |
|---|---|
| `curzor/roles.py` | new: `Roles`, `RoleTracker` |
| `curzor/config.py` | three tracking settings, `tracked_hands()` |
| `curzor/engine.py` | uses `RoleTracker` when two-hand mode is on; `EngineStatus` gains `two_hands`, `helper_present`, `dominant_index`, `helper_index` |
| `curzor/modes.py` | `FrameContext.helper` |
| `curzor/pipeline.py` | tracker gets `tracked_hands()` |
| `curzor/calibration.py` | `swap_from_labels()`, `apply_swap()` |
| `curzor/ui/handedness_dialog.py` | new: the "raise your right hand" dialog |
| `curzor/ui/controller.py`, `settings_dialog.py`, `hud.py`, `preview.py` | tray entry, button, HUD text, role labels in the preview |
| `tests/test_roles.py`, `tests/test_two_hands.py` | new; plus additions to the calibration, config, pipeline and UI tests |

## Acceptance

| Criterion | State |
|---|---|
| Two tracked hands with roles, dominant/helper switchable | done, 61 new automated tests |
| "Raise your right hand" role calibration | done (logic and dialog tested offscreen) |
| Eco option to track one hand | done |
| Ships behind its own setting; v1.0 unchanged when off | done; all 136 v1.0 tests pass unchanged |
| Risky cases never leave a button held | fuzz test, 25 random two-hand sequences in CI (400 run by hand) |
| ≥ 20 fps with two hands | **not measured**: needs a real webcam on the test laptop |
| ≤ 1 false action per 10 min | **not measured**: needs a hands-on session |
| Role decisions on live two-hand video | **not verified**: tests use synthetic hands and labels |

## Hands-on checklist (10 minutes, after the v1.0 checklist in TESTING.md)

1. Tray → **Calibrate left/right hands…**, raise your right hand only, press Start, then Apply.
   Do it twice; the answer should be the same both times.
2. Settings → Tracking → turn on **Two-hand mode**. Open the camera preview. Your right hand should
   be labelled "Dominant hand" (blue), your left "Helper hand" (green). The HUD shows "2 hands".
3. Move only the left hand, pinch with it, make a fist, hold it open: the cursor must not move or click.
4. Start a drag with the right hand. Bring the left hand in and out of view and wave it: the drag must hold.
5. During a drag, take the right hand away and leave the left one in view: the drag must end within about 0.2 s.
6. Cross your hands, bring them close together, clap once: note any moment where the labels in the
   preview swap, and how long it takes to recover.
7. Note the fps in the HUD with one hand and with two (target ≥ 20 with two). Then turn on **Eco** and note it again.
8. Set **Dominant hand** to Left and repeat steps 2 and 3 with the roles reversed.

## Known limits

- If the helper hand comes into view within about one hand size of the spot where the dominant
  hand has just disappeared (one hand covering the other), it can be taken for the dominant hand
  for up to 0.4 s, until the correction rule moves it.
- With eco on, MediaPipe chooses which single hand it tracks. If it picks the helper hand, the
  cursor does not move until that hand leaves the view.
- Three constants in `roles.py` (2.5, 1.0 / 0.75 hand sizes, 0.4 s) are first values chosen on
  synthetic data. They are not settings yet; the hands-on test should say whether they need to be.
