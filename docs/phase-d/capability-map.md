# Phase D (v2.5): text input — capability map

Goal from PROJECT_PLAN.md §9: "Keyboard: ≥ 8 words/min after practice, ≤ 5 % errors. Write mode
ships only if ≥ 90 % letter accuracy." Each module gets its own spec and PR, built in the order
below. Nothing changes for a user who never opens the keyboard.

| Module id | Responsibility | Depends on |
|---|---|---|
| type-text | A `TypeText` action that types any text with `KEYEVENTF_UNICODE` (UTF-16 code units, surrogate pairs for emoji), so typing never depends on the keyboard layout. Length-limited, control characters refused. | — |
| keyboard-layout | Pure geometry of the on-screen keyboard: letter, symbol and suggestion rows, key rectangles in layout units, hit testing with hysteresis, Shift / Caps / symbol layers. The overlay draws exactly this geometry. | — |
| suggestions | Prefix completion from a built-in list of common English words, plus words typed in this session (kept in memory only, never saved). | — |
| keyboard-mode | (built) Keyboard mode: the cursor hand points at keys (its own pointer on the overlay; the mouse doesn't move), a thumb + index pinch types the key, thumb + middle is Backspace. Opened from the tray, the bindable `mode.keyboard` command, or a Close key. Overlay that never takes focus. | type-text, keyboard-layout, suggestions |
| write-spike | (built, go/no-go pending) Experimental Write mode: air-written letters (multi-stroke, grouped by a pause) matched with the `$P` recogniser against built-in letter skeletons, and a benchmark that measures letter accuracy. Off by default; the go/no-go needs the user's own samples. | strokes, type-text |

Build order: type-text → keyboard-layout → suggestions → keyboard-mode (one PR), then write-spike.

Deliberately not in V1: swipe typing over the keys, other languages' layouts, learning words across
sessions (Curzor records nothing the user did not deliberately teach), predictive next-word.
