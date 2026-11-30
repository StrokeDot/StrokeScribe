Written by: HENRY II · Date: 2026-11-30

# HANDOFF-003
Date: 2026-11-30 · Written by: HENRY II · Previous: HANDOFF-002

## What I did (exact files)
No code changed. Engine data only (details: D:\Programs\AI RECORDS\PC\handoffs\HANDOFF-062.md):
- AI engine moved: `%LOCALAPPDATA%\StrokeScribe\ai-engine` -> `D:\AI Engines\StrokeScribe-AI`
  (62 GB); junction left at the old path; old copy kept as `ai-engine.c-backup`.
- `D:\AI Engines\StrokeScribe-AI\venv\pyvenv.cfg` home/executable fixed
  `D:\StrokeScribe\runtime` -> `D:\Programs\StrokeScribe\runtime` (backup `.bak-2026-11-30`).

## Current state
- `%APPDATA%\StrokeScribe\ai_engine.json` root = `D:\AI Engines\StrokeScribe-AI` (set by owner).
- Engine venv python works: torch 2.14.1+cu130, CUDA True. App not launched; owner tests.

## Decisions and why
- Owner wants all local AI engines in `D:\AI Engines`.

## Open problems
- `create_image_dialog.change_folder` only switches the setting and does not move the engine,
  so choosing a new folder makes the app look at an empty folder (62 GB re-download).
  Possible improvement: offer to move the existing engine. Not done; owner decides.
- `install_engine` only recreates the venv if `venv\Scripts\python.exe` is missing; a venv whose
  base Python moved (pyvenv.cfg `home` gone) is not repaired. Possible improvement. Not done.

## Next steps (in order)
1. Owner tests AI image generation in StrokeScribe.
2. If OK, delete `%LOCALAPPDATA%\StrokeScribe\ai-engine.c-backup` (62 GB) with owner's OK.

## Key files
ai_engine.py (default_root, Paths, install_engine), create_image_dialog.py (change_folder)
