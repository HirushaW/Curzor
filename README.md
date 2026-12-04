# CURZOR

**Control your whole Windows PC with your hands — just your webcam.**

Curzor is a planned offline Windows desktop app. It uses the laptop or PC webcam and on-device hand tracking (Google MediaPipe) to move the cursor with your hand, and gestures to click, right-click, double-click, drag and scroll. No video ever leaves your computer.

## Status

**Phase 1: research and planning (plan v0.2, full PC control) — awaiting review.** No application code yet.

| Document | What's in it |
|---|---|
| [docs/RESEARCH.md](docs/RESEARCH.md) | Research report: hand-tracking options, existing projects, Windows cursor APIs, smoothing, gestures, packaging, privacy, tech stack |
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | Architecture diagram, gesture map, state machine, milestones, risks, success metrics |
| [docs/INSTALLER.md](docs/INSTALLER.md) | Packaging and installer plan: one offline `CurzorSetup.exe`, prerequisites (VC++ runtime), build pipeline, release checks |
| [docs/SOURCES.md](docs/SOURCES.md) | Verification log: every version, licence and doc fact with its source and date |

## Planned stack

Python 3.12 · mediapipe 1.3.0 · opencv-contrib-python 5.1.0.95 · numpy 2.5.5 · PySide6 6.12.1 · Win32 `SendInput` via ctypes · PyInstaller 6.22.3 · Inno Setup 7.1.1 · Microsoft VC++ Redistributable (bundled)
