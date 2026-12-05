# Phase B, modules 4 and 5: bindings and commands — V1

Status: built test-first. It still needs a hands-on test on Windows.
Capability map: [capability-map.md](capability-map.md). Depends on: finger-pinches and motion-gestures.

## Objective
Turn the gesture events from finger-pinches and motion-gestures into **commands**: volume,
media keys, window management, keyboard shortcuts, launching apps, files or URLs, screen
brightness and lock. A table maps each gesture to a command. Tables are grouped into
**profiles**, and a profile can switch automatically when a given app is in front.

## Triggers
A trigger is a text name built from an event:
- `helper.pinch.ring.tap`, `helper.pinch.ring.hold`, and the same for `dominant.…`. The fingers
  are index, middle, ring and pinky. Only `tap` and `hold` can be bound.
- `helper.swipe_left`, `helper.swipe_right`, `helper.swipe_up`, `helper.swipe_down`
- `helper.knob.cw` and `helper.knob.ccw`, one per 15° knob step.

`dominant.pinch.index.*` and `dominant.pinch.middle.*` are **reserved**, because they are the
cursor's click and right click. A file that binds them has those rows dropped, with a log line.

## Commands (`curzor/commands.py`)
| id | does | risky |
|---|---|---|
| `volume.up`, `volume.down`, `volume.mute` | Windows volume keys (each step shows the Windows volume flyout) | |
| `media.play_pause`, `media.next`, `media.previous`, `media.stop` | media keys | |
| `window.minimize`, `window.maximize`, `window.snap_left`, `window.snap_right` | Win+Down, Win+Up, Win+Left, Win+Right | |
| `window.switch` | Alt+Tab | |
| `window.task_view`, `window.show_desktop` | Win+Tab, Win+D | |
| `window.close` | Alt+F4 | **yes** |
| `system.lock` | LockWorkStation (Windows does not accept Win+L as injected input) | **yes** |
| `keys` | any shortcut given as the argument, for example `ctrl+shift+t`. Up to 5 keys: ctrl, shift, alt, win, letters, digits, f1–f24, arrows, home/end/pageup/pagedown, insert/delete, backspace, tab, enter, escape, space, printscreen, and plus/minus/comma/period (the `=+`, `-_`, `,<` and `.>` keys, so `ctrl+plus` zooms in) | |
| `launch` | opens the app, file or URL in the argument (http/https URLs only; no shell commands) | |
| `brightness.up`, `brightness.down` | built-in display brightness ±10 % through WMI. Logged as unsupported where WMI has no brightness control. | |

**Risky commands need confirmation.** The first time the gesture is made, the HUD shows
"Repeat to close window" and nothing happens. Making the same gesture again within 2 s runs the
command. After a risky command runs, the same trigger is blocked for 1.5 s.

**Deviation from the plan.** Volume uses the Windows volume keys instead of pycaw. This gives
the same steps for both the knob and pinches, adds no dependency, and shows the usual Windows
volume flyout. A slider to an exact volume level isn't needed in v1.5. Brightness covers built-in
laptop screens (WMI). Brightness for external monitors (DDC/CI) is deferred, because there is no
external monitor to test with.

## Profiles and app switching (`curzor/bindings.py`)
- `bindings.json` sits next to `settings.json`. It is loaded the same robust way: bad rows are
  dropped, and a damaged file is renamed to `.corrupt` and the defaults are used instead.
- It holds a `Default` profile, a `Presenter` profile, and any profiles the user adds.
  `apps` maps an exe name (for example `powerpnt.exe`) to a profile.
- The profile is chosen for each event by the foreground window's exe name. The lookup is cached
  for 0.5 s, and unknown apps get `Default`.
- **Editable in Settings.** The "Gesture bindings…" button (Gestures tab, and the tray menu) opens a
  table with a gesture, a command and an argument on each row, a profile picker with New/Remove
  (Default can't be removed), and the app-to-profile list. Nothing changes until Save. Rows that
  would be dropped on load (unknown keys, unsafe launch target, a gesture used twice, an empty app
  name) are listed in red and Save stays disabled, so what you see is what runs. Removing a profile
  removes the apps that pointed to it.
- The HUD shows the confirm prompt in place of the gesture name, and the profile name when it isn't Default.

## Safety
- Bindings run only while Cursor mode is active. Nothing runs while paused.
- Key chords are sent as a single SendInput call, with keys pressed in order and released in
  reverse order. So no key can stay held.
- Launching runs `os.startfile` on a background thread, never a shell. Arguments that start
  with `-` or `/` are refused. URLs must be http or https.

## Success criteria (automated)
1. Each event kind maps to the trigger names above. Reserved triggers are rejected.
2. Profile selection by foreground app works, with a fallback to Default.
3. A risky command runs only on the second gesture within 2 s, and then has a 1.5 s cooldown.
4. Corrupt, partial or hostile `bindings.json` files load safely, and saving then loading gives
   the same bindings.
5. Every command builds the right key chord, and SendInput gets balanced down/up pairs. This is
   checked against the real INPUT structs on Windows CI.
6. Nothing runs while paused, and nothing runs with the gesture features off.
7. The settings dialog edits, adds and removes rows and saves them. This is tested offscreen.

## Unverified until the hands-on test
Whether each command does the right thing in real apps, WMI brightness on Hirusha's laptop,
and how fast the foreground-app switching feels.
