# Phase C, module 5: profile files — V1

Status: built test-first. Capability map: [capability-map.md](capability-map.md).

## Objective
Move gesture set-ups between computers or share them: one `.curzor.json` file with the bindings
(all profiles and the app list), the taught poses and the user's shapes.

## Behaviour
1. Tray → **Export gestures…** writes the file (atomic write). Settings such as camera or speed are
   not included: they belong to the computer.
2. Tray → **Import gestures…** reads a file and asks **Merge** (imported profiles, poses and shapes
   replace ones with the same name; everything else is kept) or **Replace** (the imported set is all
   there is; Default is always kept, from defaults if the file has none).
3. The file is untrusted. It must be a JSON object with `"format": "curzor-profile"` and at most
   5 MB. Each part goes through the same checks as its own file (`bindings.json`, `poses.json`,
   `shapes.json`): bad rows, unsafe launch targets, bad names and bad samples are dropped. After an
   import Curzor says how many profiles, poses and shapes it took, and saves them to their files.

## Success criteria (automated)
1. Export then import (Replace) gives the same bindings, poses and shapes.
2. Merge keeps local items and lets imported ones win on a name clash.
3. Wrong format, not JSON, too big, or hostile content (unsafe launch, reserved triggers, bad
   samples) is refused or cleaned, never crashes, and never changes anything on a refused file.
4. The controller's import updates the engine and the three files.
