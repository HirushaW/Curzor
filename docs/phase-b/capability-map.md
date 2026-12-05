# Capability Map: Curzor Phase B (gesture platform, v1.5)

Status: module 1 (two-hands) is built on the branch `claude/phase-b-two-hands` and waits for review
and a hands-on test; see [two-hands.md](two-hands.md). The other modules are not started. The open
questions at the end are still open.

Phase B bundles several capabilities that can each be tested and shipped on their own, so each
one below gets its own small spec, plan and PR, built in the order shown.

| Module id | Responsibility | Depends on |
|---|---|---|
| two-hands | Two tracked hands with roles (dominant / helper), "raise your right hand" role calibration, eco option to track one hand | — (v1.0 engine) |
| finger-pinches | Recognise 8 pinches (thumb to each fingertip, both hands) with hysteresis and confirm frames, as named gesture events | two-hands |
| bindings | Gesture → action table, profiles, per-app auto switch (foreground exe), editable in Settings, saved in bindings.json next to settings.json (built) | finger-pinches |
| actions-system | Command actions: volume step + knob (Windows volume keys; pycaw dropped), brightness (WMI; DDC/CI deferred, logged when unsupported), media keys, window management, launch app/file/URL, with cooldowns and confirmation for risky ones (close window, lock) (built) | bindings |
| motion-gestures | Swipes and knob (rotate) controls as gesture events | two-hands |
| mode-menu | Mode manager UI: radial menu opened by the helper hand (default: hold open 0.6 s), mode always shown in HUD (built; chosen with a fist instead of a pinch) | bindings, motion-gestures |
| presenter | Presenter mode: next / previous slide, laser pointer, blank screen (built; the pointer is the mouse pointer, blank = `b` binding) | mode-menu, actions-system |

Build order: two-hands → finger-pinches, motion-gestures → bindings → actions-system → mode-menu → presenter

Phase acceptance (from the plan): each new gesture ≥ 95 % recognised; ≤ 1 false action per 10 min;
≥ 20 fps with two hands; every binding editable in Settings; mode always visible in HUD; risky
actions confirmed; all v1.0 criteria still hold.

## Assumptions (correct any of these)
1. Your right hand drives the cursor by default; the left hand is the helper (switchable).
2. The radial menu opens when the helper hand is held open for 0.6 s (the plan's default).
3. New dependencies are added only when a module needs them (pycaw for volume, a WMI / monitor
   control library for brightness), each verified on PyPI first.
4. Every module ships behind its own setting, so a v1.0 user sees no change unless they turn it on.

## Open questions
- Which laptop and webcam will you test on, and do you have an external monitor (for DDC/CI brightness)?
- Is the 0.6 s open-helper-hand gesture OK for opening the menu, or do you prefer something else?
