# Testing Curzor

## Automated (runs in CI on every push)

`python -m pytest` — 523 tests on any OS, plus 4 that run only on Windows:

| Area | What is checked |
|---|---|
| 1€ filter | Formula, convergence, jitter reduction, lag reduction with beta, bad timestamps |
| Mapping | Active region, screen corners, multi-monitor negative origins, dead zone, relative mode, clutch |
| Pinch | Hysteresis (no flicker between thresholds), confirmation frames, guards |
| Poses | Synthetic hands, and **real MediaPipe 1.3.0 landmarks** from sample photos (victory → scroll pose, pointing → point, curled fingers → fist) |
| Gestures end-to-end | Move, click, double-click snapping, drag, right click, scroll, clutch, pause/resume, hand lost mid-drag, brief tracking drop-outs, fist and "thumb resting on a curled finger" never click |
| Safety | 25 random gesture sequences × 400 steps: never a double press, never a click while held, every press released |
| Settings | Clamping, invalid values, contradictory values repaired, atomic save, corrupt file recovery |
| Windows input | `INPUT` struct layout (40 bytes on x64), absolute coordinate maths, flags, signed wheel values |
| Tracker | Real model loads, pinned SHA-256, repeated/backwards timestamps handled |
| Pipeline | Threaded loop with a fake camera + real tracker; settings restart; camera error path |
| UI | Every window built offscreen; every setting has an editor; edits apply and repair |
| Two-hand mode (Phase B) | Role decisions (labels, flicker, same label twice, drop-outs, correction), helper hand never acts, drags survive the helper and are released when the dominant hand leaves, left/right calibration, 25 random two-hand sequences. Hands-on steps: [phase-b/two-hands.md](phase-b/two-hands.md) |
| Finger pinches, swipes, knob (Phase B) | Each finger on each hand, clear-winner rule, tap vs hold, cursor-hand ring/little pinches never click, swipe directions, slow/diagonal/return movements ignored, knob steps and wobble, cancels on pause, settings change and shutdown |
| Bindings and commands (Phase B) | Trigger names, reserved click pinches refused, every command's key chord (checked against the real `INPUT` structs), unsafe launch targets and bad shortcuts refused, per-app profiles with fallback, risky commands need a repeat within 2 s then a 1.5 s cooldown, hostile/corrupt `bindings.json`, nothing runs while paused or in other modes, the bindings editor (edit, add, remove, profiles, apps, problems block Save) |
| Mode menu and Presenter (Phase B) | Menu opens only for a still, open helper hand and never while paused; each direction + fist chooses; cancel, centre, timeout, hand loss and pause change nothing; helper events and bindings are dropped while it is open; the choosing fist never becomes knob steps; Presenter pinches are slide keys and never mouse buttons, Presenter profile in any app; 20 random sequences |
| Shapes (Phase C) | Each built-in shape redrawn 200 times with jitter, ±15° lean, any size, either direction: ≥ 95 % right; random scribbles and straight lines rejected; resampling; user shapes; damaged shape files |
| Taught poses (Phase C) | Features don't change with position, size or turn; taught poses recognised ≥ 95 % and other hands rejected ≥ 95 % (noisy synthetic hands); 3-of-5 neighbour rule; one event per hold; nothing while paused or with the setting off; similarity warnings; hostile `poses.json` |
| Draw mode (Phase C) | Circle and square strokes drawn with the pinch run their bindings once; scribbles say "Not recognised"; tiny and overlong strokes are dropped; hand loss and pause drop the stroke; no mouse action ever; menu left = Draw; recording captures strokes without running them |
| Teaching wizards (Phase C) | Pose recording (countdown, recording, enough samples of the chosen hand, warnings, Save), name rules, shape recording (3 captures, built-in names refused), controller saves files, updates the engine and the bindings editor, restores the mode, Delete |
| Gesture files (Phase C) | Export/import round trip, Merge vs Replace, a file without Default never overwrites yours, wrong/huge/hostile files refused or cleaned, a refused file changes nothing |
| Keyboard mode (Phase D) | `TypeText` → `KEYEVENTF_UNICODE` events with surrogate pairs, control characters and overlong text refused; every key inside the keyboard, no overlaps, every key centre hits its key, hysteresis at borders; Shift once / Caps / symbols; suggestions (prefix, frequency, session words first, case kept); a simulated hand aims at keys and pinches to type "hi " and complete "about"; long pinch = one key, Backspace repeat capped at 30; middle pinch = Backspace; hand loss and fist type nothing; no mouse action ever; Close and `mode.keyboard` return to the previous mode |
| Write mode spike (Phase D) | Strokes resampled separately; synthetic writing ≥ 95 % overall and ≥ 80 % per letter; a simulated hand writes "hi" and "cat"; multi-stroke letters wait for the pause; space/Backspace strokes; tiny, overlong and interrupted letters type nothing; no stroke tail when the pinch opens (also Draw mode) |
| Dwell click and eco idle (Phase E) | One dwell click per stop where the cursor rests; none on appearing, after clutch or hand loss; tremor within the radius; Presenter never dwell-clicks; idle throttle full rate for 3 s, then ~10 fps, full rate as soon as a hand returns; engine < 5 ms per frame with every feature on |
| Getting started and cheat sheet (Phase E) | Steps follow the settings; each step ticks off only on its own gesture (click counters, not labels); counters restarting don't count; skip; dialog turns itself off; cheat sheet follows settings and bindings |
| Camera driver (Phase E) | Auto keeps a driver that delivers ≥ 75 % of the asked-for fps, else measures the other and keeps the faster (closing the slower); failed opens skipped; the winner is remembered across restarts |

The Windows CI job also: runs the Windows-only tests (real `SendInput` → `GetCursorPos` round trip, hotkey thread, single-instance mutex, screen metrics), builds the PyInstaller app, runs `Curzor.exe --self-test`, compiles `CurzorSetup.exe` with Inno Setup 7, **installs it silently, self-tests the installed copy, and uninstalls it**. The installer is uploaded as a build artifact.

## Not verifiable without a person, a webcam and Windows

These need the hands-on checklist below (plan milestone M5):

- Real webcam capture on Windows (DirectShow), frame rate and CPU use, camera-to-cursor latency.
- Whether the default thresholds (pinch 0.25/0.35, extension 1.15/1.0, spread 1.0, reach 0.5) feel right with a live hand. They are adjustable in Settings and the preview shows the live pinch values.
- Mixed-DPI multi-monitor behaviour, and the Visual C++ install path on a truly clean PC (the CI runner already has the runtime).
- SmartScreen/antivirus reaction to the unsigned installer.

## Hands-on checklist (15 minutes)

1. Install `CurzorSetup-1.0.0.exe`; start Curzor; the tray icon and the HUD (bottom right) appear.
2. Right-click the tray icon → **Camera preview**: your hand has a skeleton, the dashed box is the active region.
3. **Calibrate active region…**, then move: the cursor should reach all four screen edges without stretching.
4. Settings → **Test area**: 20 clicks, 5 double clicks, 5 right clicks, drag the slider, scroll the text. Note any missed or extra clicks.
5. Make a fist and move: the cursor must stay still. Open your hand: it follows again.
6. Hold an open, spread hand still for 1.5 s: HUD shows Paused. Repeat to resume. Press Ctrl+Alt+H: pauses/resumes.
7. Start a drag and pull your hand out of view: the drag must end (button released) within about 0.2 s.
8. Leave it running with your hands on the keyboard for 5 minutes: count accidental clicks (target ≤ 1).
9. Scroll in an older Win32 app too (for example Notepad on an older Windows build, a game, or an old
   installer's licence box). If it does not scroll, turn on Settings → **Scroll in whole wheel notches** and try again.
   Also drag a slider in the Settings window with Curzor itself: the drag must not let go while values change.
10. Note the fps/latency shown in the HUD and CPU use in Task Manager.
11. Uninstall from Settings → Apps.

### Finger pinches (Phase B, Settings → Gestures → *Finger pinches for commands*)

1. Turn on two-hand mode and finger pinches, then open the camera preview.
2. On each hand, pinch the thumb to the index, middle, ring and little finger, 10 times each. The
   preview shows "… pinch: ring" and so on. Count misses and wrong fingers (target ≥ 95 % right).
3. Cursor hand ring and little-finger pinches must never click or right-click.
4. Hold a helper pinch, then pause with Ctrl+Alt+H: the pinch display clears.

### Swipes and knob (Phase B, Settings → Gestures → *Swipes and knob (helper hand)*)

1. With two-hand mode on, swipe your left hand quickly left, right, up and down, 10 times each.
   The HUD shows "Helper: swipe left" and so on for 1 s. Count misses and wrong directions.
2. Move your left hand around normally for 2 minutes without swiping on purpose. Count the false swipes (target: none).
3. Make a fist with your left hand and turn it like a volume knob. The HUD shows "knob" steps. Small wobbles give nothing.

### Bindings and commands (Phase B, Settings → Gestures → *Gesture bindings…*)

With two-hand mode, finger pinches and swipes on (the Default profile is already filled in):

1. Play a song or video. Helper index pinch = play/pause, middle = next, ring = previous, little = mute.
2. Turn the helper fist like a knob: the Windows volume flyout moves one step per 15°.
3. Helper swipe left/right in a browser = back/forward. Swipe up = Task view, swipe down = show desktop.
4. Bind a helper hold to *Close window*. Make it once: the HUD says "Repeat to close window" and
   nothing closes. Make it again within 2 s: the window closes. Wait 3 s between two: nothing closes.
5. Bind *Brightness up/down* and check the laptop screen changes (the log says so if WMI has no brightness control).
6. Open PowerPoint and start a slide show: the HUD shows "Presenter", and helper swipes change slides.
7. Bind *Open app, file or URL* to `notepad.exe`: Notepad opens once per gesture.

### Mode menu and Presenter mode (Phase B, Settings → Gestures → *Mode menu (helper hand)*)

1. With two-hand mode on, hold your left hand open and still: after about 0.6 s a menu appears in
   the middle of the screen. Move the hand right until *Presenter* lights up, then make a fist.
   The HUD says "Presenter".
2. In a slide show, pinch thumb + index to go forward and thumb + middle to go back, 20 times
   each. Count misses and double steps. Nothing on the slide is ever clicked.
3. Open the menu again, move up to *Cursor*, make a fist and keep it while turning the hand: the
   volume must not change.
4. Open the menu and wait 4 s, or drop the hand: it closes and nothing changes.
5. Count how often the menu opens when you didn't mean it to over 10 minutes of normal use (target: none).

### Teach a pose and a shape (Phase C, tray → *Teach gestures…*). Target: under 2 minutes

1. Pose tab: name it `rock`, Start, make a rock sign (index and little finger up) and hold it.
   The window says how many samples it took and warns if it is like a built-in pose. Save.
2. Turn on *Taught poses* in Settings → Gestures, bind *Cursor hand: taught pose 'rock'* to a
   command, and make the pose: the command runs once per hold.
3. Shape tab: name it `letter_c`, Start, and draw a C three times with the pinch. Save, bind
   *Draw: letter_c*, switch to Draw mode and draw a C.

### Draw mode (Phase C)

1. Choose *Draw* from the mode menu (helper hand left, fist) or the tray.
2. Pinch thumb and index and draw a circle the size of your hand, then open the pinch: the
   screenshot tool opens and the HUD says "Drew: circle". The pad at the bottom shows the stroke.
3. Draw a check, zigzag, square and triangle, 10 times each, and count misses (target ≥ 90 %).
4. Scribble: the HUD says "Not recognised" and nothing happens.

### Keyboard mode (Phase D, tray → Mode → *Keyboard*). Target: ≥ 8 words/min, ≤ 5 % errors

1. Click into Notepad, then open Keyboard mode. The keyboard appears at the bottom; Notepad keeps
   the focus. Move your hand: the yellow dot moves over the keys, the mouse doesn't.
2. Point at keys and pinch thumb + index: each pinch types one key. Thumb + middle is Backspace.
   Hold the pinch on ⌫ to delete several.
3. Type "the quick brown fox" with Shift for the T, using a suggestion at least once. Time a
   20-word sentence after a few minutes' practice and count mistakes.
4. Press Close: you are back in the mode you came from.

### Write mode spike (Phase D, tray → Mode → *Write (experimental)*): the go/no-go

1. In Notepad, pinch and write a lower-case letter about the size of your hand, then open the pinch
   and wait half a second: the letter is typed and the HUD says "Wrote: a". A dot (i, j) is its own
   short pinch. A straight stroke to the right is a space, to the left Backspace.
2. Write each letter a–z five times and count how many come out right. Write mode ships only at
   ≥ 90 %.

### Dwell click, eco idle, getting started (Phase E)

1. Turn on *Dwell click* (Settings → Gestures). Move onto a desktop icon and hold still: the HUD
   counts up and it clicks once. Hold still longer: no second click. Is 0.8 s comfortable?
2. Put your hand down for 5 s and watch the HUD fps drop to about 10; raise it again: the cursor
   responds at once and the fps goes back up.
3. Tray → *Getting started…*: each step ticks off as you do it. Tray → *Gesture cheat sheet…*
   lists your gestures.
4. Note the HUD fps and Task Manager CPU while moving the cursor (and with two-hand mode on).

### Acceptance protocol (from the hand-motion research, docs/HAND_MOTION_RESEARCH.md §6)

Most of the research's Phase B advice is already built: actions fire on pinch state changes only,
held buttons and keys are released and filters reset when the hand is lost, roles don't depend on
the Left/Right label, the helper's mode-menu hold is separate from the cursor hand's pause palm,
swipes are discrete events with a "none" outcome, and pinches need confirmation frames. These
steps measure what only a real webcam can show:

1. **Weakest fingers first:** with finger pinches on, do 20 thumb–ring and 20 thumb–little
   pinches on each hand and count misses and wrong fingers (bar: ≥ 95 %). If releases chatter,
   widen the gap between *Pinch closes below* and *Pinch opens above*.
2. **False actions:** with Curzor running (not paused), spend 10 minutes each typing on the real
   keyboard, talking with your hands, and drinking. Count every click, key or command Curzor sent
   (watch the HUD and the screen). Bar: ≤ 1 false click per 5 minutes in Cursor mode.
3. **Edge-on palm:** turn the hand sideways to the camera while pinching and moving; note any
   wrong pinch or jump (if it is common, Curzor should trust gestures less when the palm faces
   sideways).
4. **Smoothing:** set *Responsiveness (beta)* to 0 and *Steadiness* to about 1 Hz, hold still and
   lower *Steadiness* until the jitter is gone, then move fast and raise *Responsiveness* until the
   lag is gone. Report the two values you ended with.

Report anything off together with `%APPDATA%\Curzor\curzor.log`.

## Fingertip cursor (docs/phase-e/fingertip-cursor.md), by hand

1. Point and move slowly across the screen: the cursor follows the index fingertip without
   visible shaking when you stop. Reach all four edges and corners without the hand leaving the
   camera view.
2. Tap index fingertip to thumb on 20 small targets (for example the window close buttons):
   the cursor holds still during each tap and each click lands on its target.
3. Do 10 very quick taps: each one clicks once.
4. Hold the tap and drag a window: it starts without jumping and follows the hand.
