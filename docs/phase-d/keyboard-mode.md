# Phase D: Keyboard mode — V1

Status: built test-first (30 tests, guards mutation-checked: the repeat cap, the
hysteresis, hand loss and mode commands never being sent). It still needs a hands-on test with a webcam. Capability map: [capability-map.md](capability-map.md). Covers the modules
type-text, keyboard-layout, suggestions and keyboard-mode.

## Objective
Type short text (a search box, a URL, a chat reply) with one hand: point at a key on Curzor's own
on-screen keyboard and pinch. Target: ≥ 8 words/min after practice with ≤ 5 % errors.

## Typing text (type-text)
1. New action `TypeText(text)`. On Windows each UTF-16 code unit becomes a key down and key up with
   `KEYEVENTF_UNICODE` (wVk 0, wScan = code unit). A character outside the BMP is sent as its two
   surrogate code units. All of a `TypeText` goes out in one `SendInput` call.
2. `TypeText` refuses (sends nothing for) empty text, text over `MAX_TEXT` (64) characters, and any
   control character (category Cc, which includes newline and tab). Enter and Tab are `KeyChord`s.

## The keyboard (keyboard-layout)
1. Layout units: the keyboard is 10 units wide; each row is 1 unit high. Rows from the top:
   - suggestion row: three equal keys (empty when there is no suggestion);
   - `q w e r t y u i o p`;
   - `a s d f g h j k l` (offset by half a key);
   - `Shift z x c v b n m Backspace` (Shift and Backspace 1.5 units);
   - `?123  ,  Space  .  ←  →  Enter  Close` (Space 3 units, `?123` and Enter 1.25, the arrows 0.75, the rest 1).
2. The symbols layer (after `?123`, which reads `ABC` there) replaces the three letter rows with
   `1 2 3 4 5 6 7 8 9 0` / `@ # & - + ( ) / '` / `Shift ? ! " : ; _ * Backspace`.
3. Shift: one tap capitalises the next letter only; two taps within 0.5 s turn Caps on; a third tap
   turns it off. Shift and Caps don't change symbols.
4. Hit test with hysteresis: the hovered key stays hovered while the pointer is inside it grown by
   `HYSTERESIS` (0.15 units) on every side; otherwise the key under the pointer is hovered (none in
   a gap or outside the keyboard). An empty suggestion key is never hovered.

## Suggestions
1. The current word is the letters typed since the last space, punctuation, Enter, arrow key or
   mode entry. Backspace removes its last letter (when the word is empty, Backspace forgets nothing
   it doesn't know: the word stays empty).
2. With at least one letter typed, the suggestion row shows up to three words that start with the
   current word (case-insensitive), most common first, never the current word itself. Words typed
   in this session (completed by a space, punctuation or Enter, 2+ letters) rank first, most recent first.
   They are kept in memory only and forgotten when Curzor quits.
3. Choosing a suggestion types the rest of the word, keeping the case the user started with (all
   capitals if Caps is on or they typed 2+ letters all in capitals, else lower case), followed by a space.
4. The built-in list is about 1,000 common English words, written for Curzor (no external list).

## Keyboard mode
1. Opened from the tray Mode menu ("Keyboard"), or by the new command `mode.keyboard` ("Show or
   hide the keyboard") bound to any gesture. The Default profile binds it to
   `helper.pinch.pinky.hold`. In Keyboard mode `mode.keyboard` and the Close key return to the mode
   that was active before (Cursor if that was paused). The mode menu works as before.
2. Pointer: the cursor hand's anchor (the Cursor mode setting) is mapped through the active region
   onto the keyboard, with the same smoothing and absolute/relative mapping as the cursor. The mouse
   is never moved; the overlay draws the pointer. A fist clutches (relative mapping repositions).
3. A thumb + index pinch types the hovered key when the pinch is confirmed (the same pinch
   detector and guards as a click: not in a fist, finger reach, clear winner with finger pinches on).
   The pointer freezes during the pinch, so pinching can't slide onto a neighbour key. Holding the
   pinch on Backspace repeats it after 0.5 s, every 0.1 s, at most 30 times per pinch; no other key
   repeats.
4. A thumb + middle pinch is Backspace (one per pinch), wherever the pointer is.
5. Keyboard mode sends no mouse action at all, and only `TypeText` and `KeyChord` (which can't leave
   a key held). Letters, digits and symbols are `TypeText`; Space is `TypeText(" ")`; Backspace,
   Enter and the arrows are `KeyChord`s.
6. Hand lost: the pointer and hover disappear, the pinch is reset, nothing is typed. Pause works as
   in every mode. Leaving the mode resets Shift, the symbols layer and the current word.
7. Bindings run in Keyboard mode with the app's profile, as in Cursor mode.
8. The overlay sits at the bottom centre of the primary screen's work area, 60 % of its width
   (at most 1100 px); it is always on top, never takes focus and lets clicks through, so the text
   goes to the window the user was typing in. It shows the hovered key, the pointer, Shift/Caps and
   flashes the typed key. The HUD shows "Keyboard".

## Success criteria (automated)
1. `TypeText` builds one key down and up per UTF-16 code unit with `KEYEVENTF_UNICODE`, a surrogate
   pair for an emoji, nothing for empty, overlong or control-character text.
2. Every key's rectangle is inside the keyboard, keys in a row don't overlap, and the centre of
   every key hit-tests to that key; a pointer moving across a key border switches only after the
   hysteresis margin.
3. Shift capitalises one letter, double Shift is Caps until the next tap; symbols are unchanged.
4. Suggestions: prefix match, frequency order, session words first, the current word excluded,
   case kept; choosing one types the rest plus a space.
5. Keyboard mode, driven by synthetic hands: pointing at "h", "i" and pinching types `h`, `i`; a
   pinch is one key however long it's held (except Backspace repeat); a middle pinch is one
   Backspace; no mouse action is ever produced; the hand lost mid-pinch types nothing more.
6. `mode.keyboard` toggles Keyboard mode and returns to the previous mode; the Close key too.
7. The overlay and tray item build offscreen and follow the engine state.

## Unverified until the hands-on test
Words per minute and error rate (target ≥ 8 wpm, ≤ 5 %), whether 60 % of the screen width is big
enough to aim at, and whether typing on the pinch press (rather than release) feels right.
