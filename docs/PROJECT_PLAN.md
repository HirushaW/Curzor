# CURZOR — Project Plan (v0.2, redesigned for full PC control)

**Status:** Draft for review. Nothing is built yet. Building starts once this plan is approved.
**Date:** 4 December 2026 · Research: [RESEARCH.md](RESEARCH.md) (§11 covers the advanced features) · Installer: [INSTALLER.md](INSTALLER.md) · Sources: [SOURCES.md](SOURCES.md)

**What changed from v0.1:** the scope grew from "a hand mouse" to "full control of the PC with the webcam": two hands with separate roles, per-finger gestures, user-taught custom gestures, air-drawn shapes ("draw C to open Chrome"), system controls (volume, brightness, media, windows, apps), switchable modes (cursor, command, draw, keyboard, write), text input, and every timing and sensitivity value adjustable. The work is now phased: a solid mouse replacement ships first, then the advanced features are built on top of it.

---

## 1. Vision and scope

**One line:** Curzor turns any Windows webcam into a complete, offline, customisable hand-gesture controller for the whole PC.

**Design principles**
1. **Mouse first.** Moving and clicking must be excellent before anything else is added; every later feature reuses the same tracker and gesture engine.
2. **Everything is a binding.** A gesture (on a given hand, in a given mode) triggers an action. Users can change, add or remove any binding.
3. **Everything is tunable.** Speed, smoothing, timing, thresholds and cooldowns are all settings with a live test area.
4. **Safe by default.** A kill-switch hotkey, cooldowns, and confirmation for risky actions; a held mouse button is always released when the hand is lost.
5. **Offline and private.** No network code; nothing is recorded except gesture samples the user deliberately teaches, stored locally.

---

## 2. Modes

Only one mode is active at a time, which keeps the gesture vocabulary small and avoids accidental actions. The current mode is always shown in a small on-screen HUD.

| Mode | What your hands do | Typical use |
|---|---|---|
| **Cursor** (default) | Dominant hand moves the pointer; pinches click, drag, scroll | Everyday mouse replacement |
| **Command** | Poses, finger counts and swipes trigger shortcuts and system controls | Volume, brightness, media, window switching, app launch |
| **Draw** | Draw a shape in the air with the index finger; Curzor recognises it and runs its action | "C" opens Chrome, "M" opens Mail, a circle takes a screenshot |
| **Keyboard** | A Curzor on-screen keyboard appears; point at keys and pinch to type | Short text: search boxes, URLs, chat replies |
| **Write** (experimental) | Write letters in the air; recognised letters are typed | Hands-free typing; accuracy to be proven in a spike |
| **Presenter** | Swipe for next/previous slide, pinch for laser pointer | PowerPoint, PDFs, browsers |
| **Paused** | Nothing happens except the "resume" gesture | Talking, eating, typing on a real keyboard |

**Switching modes:** hold the **non-dominant hand open** for 0.6 s to open a **radial mode menu** around it, point at a mode and pinch to choose. Also: a hotkey per mode, the tray menu, and (optional) a finger-count shortcut on the non-dominant hand. All of these are bindings and can be changed.

---

## 3. Two hands, per-hand and per-finger roles

- MediaPipe tracks up to two hands (`num_hands=2`) and reports **handedness** (Left/Right) for each.
- ⚠ Verified gotcha: the current Gesture Recognizer docs say handedness refers to the *subject's* hand and **"Passing a horizontally mirrored image will invert these outputs"**, while the older MediaPipe Hands docs say handedness assumes a mirrored (selfie) image. Because the two docs disagree, Curzor will not trust the label blindly: the calibration wizard asks "raise your right hand" and stores whether to swap the labels for that camera.
- **Default roles** (swappable for left-handed users):
  - **Dominant hand** = pointer and primary actions.
  - **Other hand** = modifier and commands: e.g. hold a pinch to act as Ctrl or Shift while the dominant hand clicks; open palm opens the mode menu; finger count selects a tool.
- **Per-finger bindings:** a pinch of the thumb with each finger is a separate gesture: index, middle, ring, little × 2 hands = **8 pinch gestures**, each bindable per mode.
- **Finger-state poses:** each finger up or down gives up to 32 poses per hand; Curzor ships a curated, easy-to-make subset (finger counts 1–5, peace, rock, thumbs up/down, fist, open palm) and the user can teach more.
- **Two-hand gestures:** spread or bring hands together (zoom), rotate both hands (rotate), both palms open (pause).

---

## 4. Gesture types

| Type | Examples | How it's recognised |
|---|---|---|
| **Pinch** | thumb + any finger, either hand; quick, double, hold | Fingertip distance ÷ hand size with hysteresis and timers |
| **Static pose** | fist, open palm, peace, finger counts, thumbs up | Built-in rules on finger states, plus the user's taught poses (k-nearest-neighbour on normalised landmarks) |
| **Motion** | swipe left/right/up/down, push toward camera, pull back | Velocity of the palm centre over a short window; push/pull from apparent hand size |
| **Continuous control** | "knob": pinch and move up/down to change volume or brightness; pinch-and-drag to scroll | Pinch start sets the reference; movement changes the value smoothly |
| **Air-drawn shape** | letters (C, M, W), circle, check mark, arrow, zig-zag | Stroke captured while "pen down"; matched with a $-family recogniser ($Q or $P) against templates, many of them user-recorded |
| **Two-hand** | zoom, rotate, both palms pause | Distance and angle between the two hands |

**Taught (custom) gestures:** a "Teach a gesture" wizard records the user's own pose (hold still ~3 s, several takes, both lighting conditions if possible) or shape (draw it 3–5 times). Curzor warns when a new gesture is too similar to an existing one, and shows a confidence meter so users can test it before saving. (Why not Google's Model Maker: see RESEARCH.md §11.2.)

---

## 5. Action library

| Category | Actions | Windows mechanism (verified) |
|---|---|---|
| Mouse | move, left/right/middle click, double click, drag, scroll, horizontal scroll | `SendInput` mouse events |
| Keyboard | any key, shortcuts (Ctrl+C, Alt+Tab, Win+D…), type text | `SendInput` keyboard; text via `KEYEVENTF_UNICODE` |
| Media | play/pause, next, previous, stop, mute | Virtual keys `VK_MEDIA_PLAY_PAUSE` 0xB3, `VK_MEDIA_NEXT_TRACK` 0xB0, `VK_MEDIA_PREV_TRACK` 0xB1, `VK_MEDIA_STOP` 0xB2, `VK_VOLUME_MUTE` 0xAD |
| Volume | step up/down; set an exact level with the knob gesture | `VK_VOLUME_UP` 0xAF / `VK_VOLUME_DOWN` 0xAE; exact level via Windows Core Audio (pycaw) |
| Brightness | step or knob | Laptop panel: WMI `WmiSetBrightness` (percent); external monitors: DDC/CI Monitor Configuration API (monitor must support it) |
| Apps and files | open an app, file, folder or URL | Windows shell "open" (ShellExecute) |
| Windows | switch, snap, minimise, show desktop, task view, virtual desktops, close (with confirmation) | Standard Windows shortcuts via `SendInput` |
| Tools | screenshot (Win+Shift+S), on-screen magnifier, lock PC (with confirmation) | Windows shortcuts |
| Curzor | change mode, pause, recalibrate, switch profile | Internal |
| Macro | a sequence of the above with delays | Internal |

**Profiles:** a set of bindings. Curzor can switch profile automatically by the foreground app (e.g. a PowerPoint profile with Presenter bindings, a media-player profile with the knob on volume).

---

## 6. Everything you can tune

| Group | Settings |
|---|---|
| **Reaction / smoothing** | 1€ filter min-cutoff (steadiness) and beta (responsiveness), dead-zone |
| **Cursor** | speed/gain, active region size and position, acceleration curve, anchor point (knuckle ↔ fingertip), absolute or trackpad-style relative mode |
| **Detection** | camera, resolution, frame rate, number of hands, detection/presence/tracking confidence, eco mode (lower fps) |
| **Timing** | click window, hold-to-drag time, double-click window, dwell time, mode-menu hold time, swipe time window, confirmation frames (how many frames a pose must hold), per-action cooldown |
| **Thresholds** | pinch close/open distances per finger, swipe speed, knob sensitivity, shape match score, custom-gesture match score |
| **Per gesture** | enable/disable, which hand, which mode, bound action |
| **Safety** | kill-switch hotkey, confirm risky actions, pause when no hand for N seconds |

Every slider has a **live test panel** (camera preview with landmarks, the recognised gesture, its confidence, and a target to click), plus "reset to default".

---

## 7. Architecture

```mermaid
flowchart LR
    CAM[Webcam<br/>OpenCV capture] --> TRK[Hand tracker<br/>MediaPipe HandLandmarker<br/>up to 2 hands]
    TRK --> HS[Hand state per hand<br/>landmarks, handedness,<br/>finger states, pinch distances,<br/>velocity, size]

    subgraph REC["Recognisers"]
        R1[Pinch]
        R2[Pose rules +<br/>taught poses kNN]
        R3[Motion / swipe]
        R4[Stroke shapes<br/>$Q / $P]
        R5[Two-hand]
    end

    HS --> R1 & R2 & R3 & R4 & R5
    R1 & R2 & R3 & R4 & R5 --> EV[Gesture events<br/>hand, gesture, confidence]
    EV --> MM[Mode manager<br/>Cursor / Command / Draw /<br/>Keyboard / Write / Presenter]
    MM --> BE[Binding engine<br/>active profile, per-app,<br/>cooldowns, confirmations]
    HS --> CUR[Cursor pipeline<br/>1€ filter, mapper,<br/>DPI aware]

    subgraph ACT["Action executors"]
        A1[Mouse + keyboard<br/>SendInput]
        A2[Media + volume<br/>VK keys, Core Audio]
        A3[Brightness<br/>WMI, DDC/CI]
        A4[Launch + windows<br/>shell, shortcuts]
    end

    BE --> A1 & A2 & A3 & A4
    CUR --> A1
    A1 & A2 & A3 & A4 --> OS[Windows]

    subgraph UI["UI (PySide6)"]
        HUD[HUD: mode, gesture,<br/>stroke trail]
        KB[On-screen keyboard]
        SET[Settings, Teach-a-gesture,<br/>profiles, calibration]
        TRAY[Tray]
    end

    MM -.-> HUD
    MM -.-> KB
    CFG[(Profiles, settings,<br/>taught gestures<br/>%APPDATA%\\Curzor)] <--> SET
    CFG --> BE & REC & CUR
```

**Threads:** capture → processing (tracker, recognisers, mode manager, binding engine, executors) → Qt UI. Slow actions (brightness over DDC/CI, launching apps) run on a worker thread so they never stall tracking.

**Module layout (proposed):**
```
curzor/
  app.py, config.py
  capture.py, tracker.py
  hands.py             # per-hand state + features
  recognizers/         # pinch.py, pose.py, knn.py, motion.py, strokes.py ($Q/$P), twohand.py
  modes.py             # mode manager, radial menu logic
  bindings.py          # profiles, per-app switching, cooldowns, confirmations
  actions/             # mouse.py, keyboard.py, media.py, volume.py, brightness.py, launch.py, windows.py
  cursor/              # filters.py (1€), mapper.py
  ui/                  # hud.py, keyboard_overlay.py, settings/, teach_wizard.py, calibration.py, tray.py
models/hand_landmarker.task
tests/                 # unit tests + recorded landmark sequences
packaging/
```

---

## 8. Default gesture map (v1.0 MVP, Cursor mode, dominant hand)

Distances are divided by hand size. Thresholds are starting values to tune, all adjustable.

| Action | Gesture | Rule |
|---|---|---|
| Move | Open hand or point with index | Cursor follows index knuckle (steady while pinching) |
| Left click | Quick thumb + index pinch | Closes below 0.25, opens above 0.35, within 300 ms |
| Double click | Two quick pinches | Second within Windows double-click time |
| Drag | Hold thumb + index pinch and move | Held over 300 ms: button down until release |
| Right click | Quick thumb + middle pinch | Same hysteresis |
| Scroll | Index + middle up, move hand | Smooth wheel, vertical and horizontal |
| Clutch | Fist | Cursor freezes so you can reposition |
| Pause / resume | Open palm 1.5 s, or Ctrl+Alt+H | Camera off, tray icon changes |
| Hand lost | Hand leaves frame | After 200 ms: release buttons, freeze cursor |

**Example later-phase bindings (defaults, all changeable):**

| Mode | Hand | Gesture | Action |
|---|---|---|---|
| any | non-dominant | open palm hold 0.6 s | Mode menu |
| Command | dominant | thumb + ring pinch, move up/down | Volume knob |
| Command | dominant | thumb + little pinch, move up/down | Brightness knob |
| Command | dominant | swipe left / right | Previous / next track |
| Command | dominant | fist then open | Play / pause |
| Command | non-dominant | 3 fingers + swipe left/right | Previous / next virtual desktop |
| Command | both | hands apart / together | Zoom in / out (Ctrl + wheel) |
| Draw | dominant | draw "C" | Open Chrome |
| Draw | dominant | draw circle | Screenshot |
| Cursor | non-dominant | thumb + index hold | Hold Ctrl (e.g. Ctrl+click) |

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Moving: hand found
    Moving --> Idle: hand lost
    Moving --> Pinch: thumb+index close
    Pinch --> Moving: quick release, CLICK
    Pinch --> Dragging: held 300 ms, LEFT DOWN
    Dragging --> Moving: release, LEFT UP
    Moving --> RightPinch: thumb+middle close
    RightPinch --> Moving: release, RIGHT CLICK
    Moving --> Scrolling: two fingers up
    Scrolling --> Moving: pose ends
    Moving --> Clutch: fist
    Clutch --> Moving: hand opens
    Moving --> Paused: palm 1.5 s or hotkey
    Paused --> Moving: palm 1.5 s or hotkey
```

---

## 9. Phased roadmap

Estimates are for one developer working with Claude and will be revised after M0. Each phase ends with a usable release.

| Phase | Release | Milestones | Exit criteria | Est. |
|---|---|---|---|---|
| **A. Mouse replacement (MVP)** | **v1.0** | M0 feasibility spike (offline packaged build, fps measured) · M1 cursor movement · M2 core gestures · M3 app, settings with all tuning sliders, HUD, calibration · M4 installer · M5 test and tune | §10 targets met; installs and runs offline on clean Windows 10/11 | 6–7 weeks |
| **B. Gesture platform** | **v1.5** | Two hands with handedness roles · per-finger pinches · binding engine + profiles · mode manager + radial menu · Command mode: volume, brightness, media, windows, launch apps · swipes and knob controls · Presenter mode | Each new gesture ≥ 95 % recognised, ≤ 1 false action per 10 min | 4–5 weeks |
| **C. Custom gestures** | **v2.0** | Teach-a-pose wizard (kNN) · Draw mode with $Q/$P shapes ("draw C → Chrome") · similarity warnings · profile import/export · per-app auto profiles | A new user teaches and uses a pose and a shape in under 2 minutes; ≥ 90 % recognition on their own samples | 3–4 weeks |
| **D. Text input** | **v2.5** | Keyboard mode: Curzor on-screen keyboard, hover + pinch typing, word suggestions · Write mode spike: air-written letters with $P templates; go/no-go decision on accuracy | Keyboard: ≥ 8 words/min after practice, ≤ 5 % errors. Write mode ships only if ≥ 90 % letter accuracy | 4–6 weeks |
| **E. Polish** | **v3.0** | Accessibility (dwell click for users who can't pinch), tutorial, code signing, performance tuning, optional GPU/ONNX path if CPU is too slow | Your sign-off | 2–3 weeks |

**Total:** about 4–5 months to v3.0; **v1.0 in about 6–7 weeks** so you can use it early. Air typing will always be slower than a real keyboard; it is for short text, not essays.

---

## 10. Success metrics

- Tracking ≥ 25 fps with one hand and ≥ 20 fps with two; camera-to-cursor latency ≤ 80 ms; CPU ≤ 20 % (one hand) on a mid-range laptop. *(Targets; measured in M0.)*
- Cursor jitter ≤ 2 px with a still hand.
- Built-in gestures ≥ 95 % recognised; ≤ 1 false click per 5 min in Cursor mode.
- Fully offline: zero network connections.
- Install to first use under 2 minutes.

---

## 11. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| False clicks / accidental actions | High | High | Modes keep the active vocabulary small; hysteresis, confirmation frames, cooldowns, confirmation for risky actions, kill switch |
| Too many gestures, users can't remember them | High | Medium | Curated defaults, HUD shows what's recognised, cheat-sheet overlay, per-mode vocabularies |
| Gesture conflicts (taught gesture too close to another) | Medium | Medium | Similarity check when teaching; per-mode scoping |
| Handedness inverted by mirroring | Medium | High | Track on the un-mirrored frame; calibration confirms left/right |
| Two-hand tracking doubles CPU | Medium | Medium | Second hand optional; eco mode; measure in M0 |
| Air-writing accuracy too low | High | Medium | Separate spike with go/no-go; keyboard overlay is the reliable text path |
| Brightness unsupported on some monitors | Medium | Low | WMI for laptop panels, DDC/CI for external; grey out the action when unsupported |
| Arm fatigue | High | Medium | Small active region, clutch, hand-on-desk posture, dwell options |
| Jitter vs lag trade-off | High | Medium | 1€ filter with live tuning |
| Packaging mediapipe (no PyInstaller hook) | High | Medium | Solved first in M0 |
| mediapipe API churn | Medium | High | Pin 1.3.0 behind `tracker.py` |
| Admin windows (UIPI) can't be controlled | Certain | Low–Medium | Documented; signed `uiAccess` build later |
| Antivirus / SmartScreen | Medium | Medium | Installer, Defender scan, code signing before public release |
| Missing VC++ runtime | Medium | High | Setup embeds and installs it if missing ([INSTALLER.md](INSTALLER.md)) |
| Scope creep delays a usable app | High | High | Phase A ships first; each phase is a release |

---

## 12. Decisions for you to confirm before building

1. **Phasing:** build Phase A (mouse replacement, v1.0) first, then B → E. *(Recommended.)*
2. **Stack and installer:** Python 3.12, MediaPipe, PySide6, one offline `CurzorSetup.exe` ([INSTALLER.md](INSTALLER.md)).
3. **Modes and default gestures:** as in §2 and §8, or tell me what to change (e.g. your preferred mode-switch gesture).
4. **Repo licence:** private now; MIT or Apache-2.0 if made public.
5. **Test hardware:** which Windows laptop/webcam (and whether you have an external monitor for brightness/DDC testing).
