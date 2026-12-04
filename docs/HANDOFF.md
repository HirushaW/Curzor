# CURZOR — Project handoff (past, present, future)

**Written:** 4 December 2026, 20:00 UTC, by Claude on the old account, at the person's request.
**For:** Claude on Hirusha's new Claude account (different computer), which continues the project from here.
**Repository:** https://github.com/HirushaW/Curzor (private; owner GitHub login `HirushaW`)

This one file is meant to be enough on its own. It summarises every earlier conversation, the verified research, the code as built, the review findings that are still open, and the remaining roadmap. Everything in it was checked against the repository, the pull requests and the CI runs on the date above. Where something has **not** been verified, it says so.

---

## 0. Note for Hirusha (how to use this file)

1. **Give the new account access to the private repo.** Either sign in to GitHub as `HirushaW` from the new Claude account (Settings → Connectors / GitHub, or https://claude.ai/connect-github), or, if the new account uses a different GitHub user, add that user as a collaborator on `HirushaW/Curzor` (GitHub → repo → Settings → Collaborators). Without this, Claude can't clone, push or open PRs.
2. **Use Claude Code, not only a plain chat.** A plain chat can read this file but can't run anything. To actually build and test, open **Claude Code** (desktop app or CLI) in a folder on the **Windows PC that has the webcam**, then upload or paste this file and say "continue the project from HANDOFF.md". Claude Code on the web also works for code and CI, but it can't use your webcam or your Windows desktop.
3. **What still needs you, the person:** live webcam testing with your hands (gestures can't be judged by Claude alone), saying "yes" before merges and installs, and the open decisions in §9.

---

## 1. Instructions for Claude (start here)

Follow these steps in order. Keep a visible checklist and report progress after each step.

### Step 1 — Load the person's skills
The person has engineering skills on their Claude account and **expects them to be used and named in every report**. Load them with the Skill tool (they may appear as `anthropic-skills:<name>` or just `<name>`):
- Always for code work: `test-driven-development`, `incremental-implementation`, `code-review-and-quality`, `debugging-and-error-recovery`, `security-and-hardening`, `doubt-driven-development`.
- Per phase as relevant: `planning-and-task-breakdown`, `spec-driven-development`, `source-driven-development`, `performance-optimization`, `ci-cd-and-automation`, `git-workflow-and-versioning`, `shipping-and-launch`, `documentation-and-adrs`, `accessibility-engineering` (Phase E), `constraint-driven-development`.
- End every report with one line: "Skills used: …". If a skill can't be found on the new account, say so instead of pretending.

### Step 2 — Get the code and check the state hasn't moved
```bash
git clone https://github.com/HirushaW/Curzor.git
cd Curzor
git fetch origin
git log --oneline -1 origin/claude/project-thread-p1jwzx   # expect c832d34 (PR 2 head)
git log --oneline -1 origin/docs/installer-plan            # expect ef464a8 (PR 1 head)
git log --oneline -1 origin/main                           # expect d0f62ba, or later if PR 1/2/handoff PR were merged
```
If PR 2's head is **not** `c832d34`, someone pushed after this handoff. Read the new commits before doing anything (an old-account session was told to stop, but check).

Set up a dev environment (Windows, Python **3.12 x64** exactly; `pyproject.toml` requires `>=3.12,<3.13`):
```powershell
git checkout claude/project-thread-p1jwzx
py -3.12 -m venv .venv; .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q          # expect: 132 passed, 1 skipped on Windows (CI result at c832d34)
```
On Linux: install `libegl1 libgles2 libgl1 libxkbcommon0 libfontconfig1` first and run with `QT_QPA_PLATFORM=offscreen`; expect `129 passed, 4 skipped`.

**Ask the person first** before installing Python, Inno Setup or other software on their computer.

### Step 3 — Apply the work-in-progress patch, then finish the review findings on PR 2
Nothing from the review is in the repo yet, but the old account left **uncommitted fixes for findings 1–3** as a patch, committed next to this file: [`docs/handoff/pr2-review-fixes-wip.patch`](handoff/pr2-review-fixes-wip.patch) (diff against `c832d34`, 9 files, +201/−30, SHA-256 `bcf46167bb6dbb845ca1bf5718d634b819588d294725ec9aa545d83f74bf4293`). **Apply it first:**
```bash
# the patch file lives on main (after the handoff PR merges) or on branch claude/project-thread-t0io96
git show origin/claude/project-thread-t0io96:docs/handoff/pr2-review-fixes-wip.patch > /tmp/pr2-fixes.patch
git checkout claude/project-thread-p1jwzx          # PR 2 branch, head c832d34
git apply --check /tmp/pr2-fixes.patch && git apply /tmp/pr2-fixes.patch
python -m pytest -q                                # FULL suite: it was never run with this patch
```
`git apply --check` against `c832d34` succeeds (checked at handoff). The old session reported that the targeted tests passed (engine 55, ui_smoke 6, pipeline 3), but **the full suite and CI have not run on it, and it has not been reviewed**. Review it with `code-review-and-quality` + `doubt-driven-development` before committing. What it does:
1. **Required finding fixed:** `Engine.update_settings` stores UI-only changes without touching gesture state; other changes are **deferred** while `Mode.busy()` is true (new method; `CursorMode` is busy in LEFT_PINCH, DRAG, RIGHT_PINCH) and applied when the gesture ends, on shutdown, or after hand loss. Regression tests in `tests/test_engine.py`.
2. **Calibration:** one reused dialog, pauses only while sampling, restores the earlier pause state (`ui/controller.py`, `ui/calibration_dialog.py`, test in `tests/test_ui_smoke.py`).
3. **Pipeline:** a fresh stop `Event` per run passed into `_run`/`_loop`; a run whose `stop()` timed out is kept as `_closing` and `start()` refuses (with a user message) while it's still alive (`pipeline.py`, tests in `tests/test_pipeline.py`).

Still to do yourself (test-driven-development: failing test first):
4. Wheel deltas below 120 (`curzor/gestures/scroll.py`, line ~65): add an optional "whole notches" setting (accumulate to multiples of 120) and a TESTING.md checklist item.
5. Hash-pin pip installs in `packaging/build.ps1` (`--require-hashes`), at least for release builds.

Then run the full suite, commit (separate commits per finding are fine), push, and confirm both CI jobs (`tests-linux`, `windows-build`) are green. Reply on the PR 2 review comments saying how each was handled. Do a self-review with `code-review-and-quality` before asking to merge.

### Step 4 — Merge (ask the person once)
PR 2 is stacked on PR 1's commits. Order: **merge PR 1 (plan v0.2) → then PR 2 (v1.0 code)** into `main`. Also merge the PR that added this file. Merging needs the person's explicit "yes"; ask once, listing what will be merged. PR 2 is a draft: mark it ready for review first.

### Step 5 — Finish Phase A (v1.0): milestone M5, test and tune
This needs the person's hands and webcam. Walk them through `docs/TESTING.md` (the 15-minute checklist), collect `%APPDATA%\Curzor\curzor.log`, and tune defaults from what they report. Measure fps, latency and CPU against §8 targets. Test the installer on a clean Windows VM without the VC++ runtime if one is available. Then tag `v1.0.0` and attach `CurzorSetup-1.0.0.exe` to a GitHub release (ask before publishing a release).

### Step 6 — Continue with Phase B, then C, D, E
Follow the roadmap in §8. For each phase: write a short spec (spec-driven-development) → break into tasks → build incrementally with tests → CI green → PR → self-review → ask to merge → hands-on test with the person. One phase = one release.

### Ground rules while doing all of this
- **Verify everything against live primary sources** (PyPI, official docs) before relying on a version or API fact. Versions below were verified on 4 Dec 2026 and may have moved.
- **"No mistakes":** never claim something works unless a test, CI run or the person confirmed it. Say plainly what is unverified.
- **Ask before** anything that needs permissions or can't be undone: installing software, using the webcam, running the installer (admin/UAC), merging, pushing to `main`, publishing a release, deleting branches.
- Don't push straight to `main`; use branches and PRs. Never disable or skip tests to get CI green.

---

## 2. The person's working rules (from earlier conversations)

- Wants the project **as complete as possible, as fast as possible**, and said "build it, no mistakes" / "do it smoothly and make no mistakes".
- Wants **everything verified** (live sources, real tests), with honest reporting of what isn't verified.
- Expects their **account skills** to be applied and **named** in each report (they were frustrated when early threads didn't use them).
- Asked that Claude **ask permission** when something needs permissions (e.g. running models locally, installing things), and otherwise keep moving.
- Did **not** answer the five plan decisions; the earlier session took the plan's recommended options (§6.2). Two are still open (§9).
- Prefers short, plain-language updates.

---

## 3. Project goal and full scope

**One line:** Curzor turns any Windows webcam into a complete, **offline**, customisable hand-gesture controller for the whole PC.

**Full scope (plan v0.2):**
- **Modes** (one active at a time, shown in a HUD): Cursor (default), Command, Draw, Keyboard, Write (experimental), Presenter, Paused. Switch via a radial menu (hold non-dominant hand open 0.6 s, point, pinch), hotkeys, tray menu, optional finger-count shortcut.
- **Two hands with roles:** dominant hand = pointer; other hand = modifier/commands (e.g. hold pinch = Ctrl/Shift). Swappable for left-handed users.
- **Per-finger gestures:** thumb + each finger × 2 hands = 8 pinch gestures, each bindable per mode. Finger-state poses (counts 1–5, peace, rock, thumbs up/down, fist, palm). Two-hand zoom/rotate/pause.
- **Gesture types:** pinch (quick/double/hold), static pose, motion (swipes, push/pull), continuous "knob" (pinch + move for volume/brightness), air-drawn shapes, two-hand.
- **Custom webcam gestures:** "Teach a gesture" wizard for poses (kNN on normalised landmarks) and shapes ($Q/$P); similarity warning; confidence meter.
- **Air-drawn shortcuts:** e.g. draw "C" → open Chrome, circle → screenshot.
- **System controls:** media keys, volume step and exact level, brightness (laptop WMI, external DDC/CI), launch apps/files/URLs, window management, screenshot, lock (with confirmation), macros, per-app profiles.
- **Keyboard / air-writing:** Curzor's own on-screen keyboard (hover + pinch), word suggestions; Write mode is a spike with a go/no-go at ≥ 90 % letter accuracy.
- **Everything tunable:** smoothing (1€ min-cutoff, beta), dead zone, speed/gain, active region, acceleration, anchor point, absolute/relative mode, camera/resolution/fps, number of hands, confidences, eco mode, all timings (click window, hold-to-drag, double-click, dwell, menu hold, swipe window, confirmation frames, cooldowns), all thresholds, per-gesture enable/hand/mode/action, safety (kill-switch hotkey, confirm risky actions, auto-pause). Each with a live test panel and reset-to-default.
- **Delivery:** one **offline single installer** `CurzorSetup.exe` containing the app, its Python runtime and libraries, the hand model, and the **Microsoft VC++ Redistributable** (installed only if missing or older). No internet needed at install or run time. Windows 10/11 x64.

**Design principles:** mouse first; everything is a binding; everything is tunable; safe by default (kill switch, cooldowns, confirmations, held button always released when the hand is lost); offline and private (no network code).

---

## 4. History so far (all on 4 December 2026)

1. **Research & plan (thread "Research and plan Curzor hand-gesture mouse"):** Phase 1 research, project plan v0.1, source log, visual plan page (`docs/plan.html`) → merged to `main` (commits `b615d4e`, `d0f62ba`).
2. **Installer plan:** checked which VC++ runtime DLLs each Windows wheel needs (DLL inspection with `pefile`), verified Inno Setup and Microsoft redistributable docs → `docs/INSTALLER.md` (commit `97c14c2`, PR 1). Corrected two earlier claims (Inno Setup is not simply "free" for commercial use; removed an unsourced antivirus claim).
3. **Scope expansion to full PC control:** the person asked for modes, two-hand/per-finger gestures, custom gestures, air-drawn shapes, system controls, keyboard/air-writing, tunable settings. Fresh research and plan v0.2 (commit `ef464a8`, PR 1). Five decisions were put to the person; unanswered.
4. **Build v1.0 (thread "Build Curzor v1.0 hand-gesture mouse"):** the person said "build it, no mistakes"; the recommended options were taken. Phase A built in PR 2 (commit `3da9e18`), then Windows CI fixed (commits `febfd15` → `c832d34`): the Inno Setup download URL was wrong, and the Windows runner had the older **Inno Setup 6** on PATH, which can't compile the script; `build.ps1` now picks Inno Setup 7 by install folder. Skills used: test-driven-development, incremental-implementation, debugging-and-error-recovery.
5. **Skills check:** the person asked whether their skills were used; the first two threads hadn't invoked them. From then on they're required.
6. **Review (thread "Review Curzor v1.0 before merge"):** review posted on PR 2 at `c832d34` (review id 6191578077) with skills code-review-and-quality, security-and-hardening, doubt-driven-development. One required fix, four smaller ones (§5.3). The build thread fixed findings 1–3 locally with tests but was stopped **before committing or pushing**; its diff is saved as `docs/handoff/pr2-review-fixes-wip.patch`.
7. **Handoff (this file):** the person is moving the project to a new Claude account and asked to stop work on the old one.

---

## 5. Current state

### 5.1 Repository and pull requests

| Item | State |
|---|---|
| `main` | `d0f62ba` — research, plan v0.1, plan page only (no code yet) |
| **PR 1** `docs/installer-plan` → `main` | Open, not draft, not merged. Head `ef464a8`. Plan v0.2 + installer plan. |
| **PR 2** `claude/project-thread-p1jwzx` → `main` | Open, **draft**, not merged. Head `c832d34`. v1.0 code; contains PR 1's commits too (shrinks once PR 1 merges). |
| Handoff PR `claude/project-thread-t0io96` → `main` | Adds this file and `docs/handoff/pr2-review-fixes-wip.patch` (no code changes). |
| CI at `c832d34` | **Green**: `tests-linux` 129 passed / 4 skipped; `windows-build` 132 passed / 1 skipped, PyInstaller build, `Curzor.exe --self-test`, Inno Setup 7 compile, silent install, self-test of installed copy, uninstall. Installer `CurzorSetup-1.0.0.exe` (~126 MB) is a CI artifact (run 47361962864). |
| Plan page artifact | https://claude.ai/artifact/MW8rrtr1c1C7rrgxvwdKFm (old account; the same content is `docs/plan.html` in the repo) |

### 5.2 What v1.0 (Phase A) does — built
Gestures (Cursor mode): move (cursor follows index knuckle); quick thumb+index pinch = left click (two quick = double click); hold pinch 0.3 s = drag; quick thumb+middle pinch = right click; index+middle up and move = scroll (further = faster); fist = clutch (cursor freezes); open, spread, still hand 1.5 s = pause/resume; **Ctrl+Alt+H** = pause/resume anytime; hand leaves camera = buttons released, cursor stops. Tray menu, HUD, camera preview with landmarks and active region, settings window generated from config metadata with a Test area, 10-second calibration, `--dry-run`, `--self-test` (writes `%APPDATA%\Curzor\self-test.json`). Two deliberate deviations from the plan, both against accidental actions: pause only counts with a spread, still hand; a pinch is ignored when the thumb rests on a curled finger.

**Verified:** unit/integration tests (1€ filter, mapping incl. negative multi-monitor origins, pinch hysteresis, poses incl. real MediaPipe 1.3.0 landmarks from photos, end-to-end gesture sequences, a 25×400-step random fuzz proving no stuck/double-pressed button, settings clamping/repair/atomic save, `INPUT` struct = 40 bytes on x64, real `SendInput` → `GetCursorPos` round trip on Windows CI, tracker with real model and pinned SHA-256, threaded pipeline with fake camera, offscreen UI smoke tests), packaged build and installer on Windows CI.
**Not verified yet:** live webcam on Windows (DirectShow), real fps/latency/CPU, whether default thresholds feel right (pinch 0.25/0.35, extension 1.15/1.0, spread 1.0, reach 0.5), mixed-DPI multi-monitor, VC++ install on a truly clean PC (CI runner already has it), SmartScreen/antivirus reaction to the unsigned installer.

### 5.3 Open review findings on PR 2 (none fixed in the repo; fixes for 1–3 exist as an uncommitted patch, see §1 Step 3)

1. **REQUIRED — any settings change releases an active drag.** `Engine.update_settings` (`curzor/engine.py` ~line 94) always calls `exit()` + `sink.release_all()` and rebuilds `CursorMode` (state IDLE, pinch detectors reset), even for UI-only changes. The settings dialog emits `settings_changed` 60 ms after every slider change (`SettingsDialog._set` → `_emit_timer` → `Controller.apply_settings` → `Pipeline.apply_settings` → `Engine.update_settings`). So dragging a settings slider *with Curzor* drops the drag; the still-held pinch is re-detected and ~`hold_to_drag_ms` later a new ButtonDown lands wherever the cursor is. Reproduced with the test `Rig`: pinch 0.5 s → ButtonDown(LEFT); `update_settings(ui.hud_corner changed)` → ButtonUp(LEFT); still pinched → new ButtonDown ~0.3 s later. Fails safe (no stuck button) but sends unintended input.
   **Fix:** compare old vs new settings. If `cursor`, `smoothing`, `gestures`, `scroll`, `pause`, `tracking` are unchanged, just store the new settings and return. If they changed while `CursorMode.state == DRAG`, defer the rebuild until the drag ends, or update components in place without `exit()`. **Regression test:** start a drag, call `update_settings` with a UI-only change, assert no ButtonUp; plus a test for a gesture-setting change during drag.
2. **Consider — calibration pause handling** (`curzor/ui/controller.py` `show_calibration` ~line 211). (a) Calibration can be opened from tray and from Settings; each creates a new non-modal dialog. Open twice → first captures `was_paused=False`, second `True`; closing them in order leaves Curzor paused although it was running. Fix: reuse a single dialog (as `show_settings` does) or keep a counter; set `WA_DeleteOnClose`. (b) The engine pauses as soon as the dialog opens, so a hands-only user can't click Start. Fix: pause when sampling starts, resume when it ends.
3. **Consider — timed-out stop then start revives the old thread** (`curzor/pipeline.py`). If `join(timeout=5)` expires, `_thread` is set to `None` while the old thread lives; `start()` then `_stop.clear()`s and both loops run (two cameras). Fix: a fresh `threading.Event` per run passed into `_run`, or keep the old thread and refuse/wait while `is_alive()`.
4. **Consider — wheel deltas below 120** (`curzor/gestures/scroll.py` ~line 65). Typical speeds emit ~10 units/event; Microsoft's WM_MOUSEWHEEL docs allow fine deltas but some older Win32 apps compute `delta / 120` and never scroll. Add an optional "whole notches" setting (accumulate to multiples of 120) and a TESTING.md checklist item.
5. **Optional — supply chain:** `requirements*.txt` pin versions but not hashes. Generate hashes (`pip-compile --generate-hashes` or `pip hash`) and install with `--require-hashes` at least in the release build; mirror the existing Authenticode check on `vc_redist.x64.exe`.

The review found no input-injection or settings-file issues; button-release safety (pause, hand loss, errors, settings change, quit, pipeline `finally`) holds; engine state is behind one `RLock`; worker threads reach Qt only through queued `Bridge` signals.

---

## 6. Verified research findings and decisions

### 6.1 Stack as built (verified on PyPI / official docs, 4 Dec 2026)

| Component | Choice | Notes |
|---|---|---|
| Language | **CPython 3.12** x64 | numpy 2.5 needs ≥ 3.12; `pyproject` pins `<3.13` |
| Hand tracking | **mediapipe 1.3.0** (released 2026-12-03), **Tasks API** `mediapipe.tasks.python.vision.HandLandmarker`, VIDEO running mode | The legacy `mp.solutions.hands` is **gone** from the package (checked inside the wheel), so most online tutorials are broken. Only `curzor/tracker.py` touches mediapipe. |
| Model | `models/hand_landmarker.task` (float16), 7,819,105 bytes, SHA-256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` | Committed in repo, loaded from local path only; checksum checked at load |
| Camera | **opencv-contrib-python 5.1.0.95** | mediapipe depends on the contrib build; **never also install `opencv-python`** |
| Maths | numpy 2.5.5 | |
| UI | **PySide6-Essentials 6.12.1** (not full PySide6, saves ~500 MB) | tray, HUD, preview, settings, calibration |
| Mouse/keyboard output | Win32 **`SendInput`** via ctypes | absolute moves with `MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK`; not pyautogui (last release 0.9.54, May 2023) |
| Smoothing | **1€ (One Euro) filter** (Casiez, Roussel & Vogel, CHI 2012) | two parameters: min-cutoff, beta |
| Packaging | **PyInstaller 6.22.3**, one-folder, `--collect-all mediapipe` | pyinstaller-hooks-contrib 2026.10 has no mediapipe hook; mediapipe imports matplotlib, so don't exclude it |
| Installer | **Inno Setup 7.1.1**, `SetupArchitecture=x64` | Inno 7 builds 32-bit installers by default. **Caveat:** Inno Setup 6 (pre-installed on GitHub's Windows runners) can't compile this script; `build.ps1` selects Inno Setup 7 by install folder. CI downloads the pinned 7.1.1 x64 installer and checks its Authenticode signature. |
| Runtime | Microsoft VC++ Redistributable x64 v14 from `https://aka.ms/vc14/vc_redist.x64.exe` | downloaded at **build** time, signature-checked, embedded; installed with `/install /quiet /norestart` only if the registry version is missing or older |
| Tests | pytest 9.2.0 | |

### 6.2 Decisions taken
1. Phasing: Phase A (mouse, v1.0) first, then B → E. *(recommended option, taken by default)*
2. Stack and one offline `CurzorSetup.exe` as above. *(taken by default)*
3. Modes and default gestures as in the plan (§2/§8 of PROJECT_PLAN.md), with the two safety deviations in §5.2. *(taken by default)*
4. Track on the **un-mirrored** frame and mirror only coordinates: MediaPipe 1.3.0 handedness flips on mirrored input (verified). Two official MediaPipe docs disagree about handedness, so Phase B calibration asks "raise your right hand" once per camera.
5. Custom poses: **own kNN in numpy**, not MediaPipe Model Maker (last release 0.2.1.4, Apr 2024, needs `tensorflow<2.16`, whose Windows wheels are only for Python 3.9–3.11 → conflicts with 3.12).
6. Air-drawn shapes: **own $Q implementation** (fallback $P) from the papers (New BSD-licensed reference). Pen-down = thumb+index pinch held (option: index only).
7. Text input: on-screen keyboard is the reliable path; air-writing is a go/no-go spike.
8. Elevated windows: Windows UIPI blocks injected input into "Run as administrator" apps; documented as a known limit (a signed `uiAccess` build is a later option).

### 6.3 Phase B+ libraries (verified 4 Dec 2026; re-check before use)
pycaw 20260927 (MIT) + comtypes 1.5.0 (MIT) for exact volume; screen-brightness-control 0.27.2 (MIT; depends on `wmi` 1.5.1 from 2020 and pywin32) **or** call WMI `WmiSetBrightness` / DDC/CI Monitor Configuration API directly; optional later onnxruntime-directml 1.24.4 (MIT) for a GPU path. Virtual keys: `VK_MEDIA_PLAY_PAUSE` 0xB3, `VK_MEDIA_NEXT_TRACK` 0xB0, `VK_MEDIA_PREV_TRACK` 0xB1, `VK_MEDIA_STOP` 0xB2, `VK_VOLUME_MUTE` 0xAD, `VK_VOLUME_UP` 0xAF, `VK_VOLUME_DOWN` 0xAE, `VK_LWIN` 0x5B. Unicode text: `KEYEVENTF_UNICODE` (0x0004), `wVk=0`, char in `wScan`.

### 6.4 Licensing notes
- Bundled: MediaPipe and model (Apache-2.0), OpenCV (Apache-2.0), NumPy (BSD-3 and others), Qt/PySide6 (**LGPL-3.0**: ship Qt as separate replaceable DLLs, which one-folder PyInstaller does), CPython (PSF), PyInstaller bootloader (GPL-2.0+ with bootloader exception, fine for distribution), VC++ runtime (Microsoft terms). See `THIRD_PARTY_NOTICES.md`.
- **Inno Setup:** its site asks **commercial** users to buy a licence. Free for now; check before selling Curzor.
- Repo licence: **undecided** (private now; MIT or Apache-2.0 suggested if made public).
- Unsigned installer → SmartScreen "unknown publisher"; code signing planned in Phase E before any public release.
- `libmediapipe.dll` imports `WININET.dll`; Curzor always passes a local model path. Prove zero network traffic in release testing (firewall log / Resource Monitor).

---

## 7. Code map (v1.0, ~3,600 lines of Python in `curzor/`)

```
camera thread ──newest frame──▶ pipeline thread ───────────────────────────▶ SendInput
 (capture.py)                   tracker.py → HandObservation (21 landmarks)
                                engine.py  → HandFeatures (hand.py), pose (gestures/pose.py),
                                             pause (gestures/pause.py) → ModeManager (modes.py)
                                             → CursorMode (cursor_mode.py): pinch, scroll, clutch,
                                               drag, 1€ filter + mapper (cursor/)
                                           → Actions (actions.py) → GuardedSink → win32.SendInputSink
Qt UI thread: tray, HUD, preview, settings, calibration (ui/) ◀── FrameReport signals
hotkey thread: Ctrl+Alt+H (platform_win/win32.py)
```
Rules: only `tracker.py` touches mediapipe and only `platform_win/win32.py` touches Win32; recognisers/modes return `Action` values and never call the OS; `GuardedSink` tracks held buttons; every setting is declared once in `config.py` (default, range, label, help) and the settings UI is generated from it; loading clamps values; time comes from the frame timestamp; mirroring applies to coordinates only. Settings are immutable and versioned (`schema_version`), stored in `%APPDATA%\Curzor`.

Extension points for later phases: `FrameContext.other_hands` (second hand), `HandFeatures.pinch_ratio()` for any finger, reusable `PinchDetector`, new `Mode` subclasses registered in `ModeManager` (their `exit()` must release what they hold), new `Action` types translated in `win32.build_inputs`, `KEYBDINPUT` already defined, profiles = another settings file.

Other files: `packaging/` (`build.ps1`, `curzor.spec`, `installer.iss`, `version_info.txt`, icon), `.github/workflows/ci.yml` (ubuntu-24.04 tests + windows-2025 build/install/self-test/uninstall), `tests/` (with `fixtures/real_hands.json`), `tools/` (fixture extraction, icon). Docs: `README.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`, `docs/PROJECT_PLAN.md`, `docs/RESEARCH.md`, `docs/INSTALLER.md`, `docs/SOURCES.md`, `docs/plan.html`.

Build commands:
```powershell
python -m curzor --dry-run   # track and show gestures, no real mouse input
python -m curzor             # real
powershell -ExecutionPolicy Bypass -File packaging\build.ps1   # dist\Curzor -> Output\CurzorSetup-1.0.0.exe
Curzor.exe --self-test       # checks model checksum, MediaPipe, Windows input, Qt, settings
```

---

## 8. Remaining roadmap with acceptance criteria

Each phase ends with a usable release. Estimates from the plan (one developer with Claude) were 6–7 weeks for A, 4–5 months total; with Claude doing most implementation, the limiting factor is the person's hands-on testing.

### Phase A — Mouse replacement → **v1.0** (built; finishing)
Remaining: fix §5.3 findings → merge PR 1 and PR 2 → M5 hands-on test and tune → clean-VM installer test → release.
**Acceptance:** tracking ≥ 25 fps one hand; camera-to-cursor latency ≤ 80 ms; CPU ≤ 20 % on a mid-range laptop; jitter ≤ 2 px with a still hand; built-in gestures ≥ 95 % recognised; ≤ 1 false click per 5 min; zero network connections; installs and runs offline on clean Windows 10/11 (with and without VC++ runtime present); install to first use < 2 min; the 10-step TESTING.md checklist passes; drag released within ~0.2 s of hand loss.

### Phase B — Gesture platform → **v1.5**
Two hands with handedness roles (+ "raise your right hand" calibration) · 8 per-finger pinches · binding engine + profiles (per-app auto switch) · mode manager + radial menu · Command mode: volume (step + knob via pycaw), brightness (WMI / DDC/CI, greyed out when unsupported), media keys, window management, launch apps/files/URLs · swipes and knob controls · Presenter mode · cooldowns and confirmations for risky actions (close window, lock).
**Acceptance:** each new gesture ≥ 95 % recognised; ≤ 1 false action per 10 min; ≥ 20 fps with two hands; every binding editable in Settings; mode always visible in HUD; risky actions confirmed; all Phase A criteria still hold.

### Phase C — Custom gestures → **v2.0**
Teach-a-pose wizard (kNN with rejection threshold, several takes) · Draw mode with $Q/$P shapes and starter templates (letters, circle, check, arrow, zig-zag) · similarity warnings · confidence meter · profile import/export · per-app auto profiles.
**Acceptance:** a new user teaches and uses one pose and one shape in under 2 minutes; ≥ 90 % recognition on their own samples; unknown poses map to "none"; taught data stays local in `%APPDATA%\Curzor`.

### Phase D — Text input → **v2.5**
Keyboard mode: Curzor on-screen keyboard (always on top, hover + pinch, word suggestions, `KEYEVENTF_UNICODE`) · Write mode spike: air-written letters with $P templates and a go/no-go decision.
**Acceptance:** keyboard ≥ 8 words/min after practice with ≤ 5 % errors; Write mode ships only if ≥ 90 % letter accuracy, otherwise it's dropped/kept experimental and the decision is written down.

### Phase E — Polish → **v3.0**
Accessibility (dwell click for users who can't pinch), first-run tutorial and cheat-sheet overlay, code signing (removes SmartScreen warning), performance tuning, eco mode, optional GPU/ONNX path if CPU is too slow, optional signed `uiAccess` build for admin windows.
**Acceptance:** the person's sign-off; signed installer; all earlier metrics still met.

### Key risks to keep in mind
False clicks (Midas touch) → modes, hysteresis, confirmation frames, cooldowns, kill switch. Gesture overload → curated defaults, HUD, cheat sheet. Handedness inversion → un-mirrored tracking + calibration. Two-hand CPU cost → second hand optional, eco mode. Air-writing accuracy → go/no-go. Arm fatigue → small active region, clutch, dwell. mediapipe API churn → pinned behind `tracker.py`. Scope creep → each phase is a release.

---

## 9. Open decisions and unknowns (ask the person when relevant)

1. **Repo licence:** keep private, or MIT / Apache-2.0 if public.
2. **Test hardware:** which Windows laptop/webcam, and whether there's an external monitor for DDC/CI brightness testing.
3. Whether to sell Curzor commercially (affects the Inno Setup licence and code-signing plans).
4. Preferred mode-switch gesture (plan default: hold non-dominant hand open 0.6 s → radial menu).

---

## 10. Gotchas learned the hard way

- mediapipe VIDEO mode **raises `ValueError` on repeated or backwards timestamps**; the tracker guards this.
- Handedness flips on mirrored input → track the raw frame, mirror coordinates only.
- Don't install `opencv-python` next to `opencv-contrib-python`.
- Don't exclude matplotlib from the PyInstaller build (mediapipe imports it).
- Linux dev/CI needs `libegl1 libgles2` (plus `libgl1 libxkbcommon0 libfontconfig1` for offscreen Qt).
- GitHub Windows runners ship **Inno Setup 6** on PATH; it can't compile `installer.iss`. Use Inno Setup 7.
- The Inno Setup `download.php` URL returned 404; CI uses the GitHub release URL for 7.1.1 and verifies the signature.
- Injected input can't reach elevated (admin) windows (UIPI).
- `SendInput` `INPUT` struct is 40 bytes on x64; wheel data is signed.
- The 1€ filter and all gesture timers use the frame capture timestamp, so behaviour is the same at 15 or 60 fps.
