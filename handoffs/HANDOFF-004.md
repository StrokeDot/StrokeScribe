Written by: HENRY II · Date: 2026-11-30

# HANDOFF-004
Date: 2026-11-30 · Written by: HENRY II · Previous: HANDOFF-003

## What I did (exact files)
Owner: "Yes, fix it" - the AI window's "Change folder…" button now offers to move the engine.
- `ai_engine.py`: new `folder_has_files()`, `move_engine()` (section "moving the engine folder").
  Copies every file into `<new>.moving-xxxxxxxx` next to the target, checks each size, then
  renames the staging folder to the target and deletes the old folder. Refuses: links/junctions,
  target inside source (or vice versa), target with files, not enough free space (+1 GB).
  Cancel/failure deletes the staging folder; old engine untouched.
- `create_image_dialog.py`: `AIWorker._move`; `change_folder` asks "Move the AI engine?"
  (Move everything / Use an empty folder / Cancel) when the old folder has files and the new
  one is empty; `_use_engine_folder`, `on_engine_moved` (setting saved only after success; tells
  the owner if old leftovers could not be deleted); `refresh` disables "Change folder…" while busy.
- `test_engine_move.py`: 7 tests (move + empty dirs, empty target ok, non-empty target refused,
  nested refused, cancel keeps old + no staging, same folder no-op, folder_has_files).

## Current state
- Branch `proto/1.0.1-exp72` (from docs/henry-rules, which contains the dev branch). NOT PUSHED.
  Commit hash in the commit after this file (see `git log -1`).
- Live in the app folder already (StrokeScribe runs from this folder). Not launched; owner tests.
- `AGENTS.md` has an uncommitted rules-sync change that is not mine; left alone.
- Tests: test_engine_move 7/7 OK. test_ai + test_image_generator_updates + test_source_ai_lifecycle:
  39 run, 1 error `test_ai.CreateImageWindowTests.test_main_window_traces_a_line_drawing` =
  tearDown PermissionError on a locked strokescribe.log; same error on the code before my change
  (pre-existing, Windows file lock).

## Decisions and why
- Ask, never move automatically (owner rule: no automatic behaviour).
- Size check per file instead of SHA-256: a 62 GB engine would take very long to hash twice.
- Old folder deleted only after the new one is complete, so a crash never leaves no engine.

## Open problems
- `install_engine` still does not repair a venv whose base Python moved (pyvenv.cfg `home`
  missing); see HANDOFF-003. Not done.
- When shipping: bump APP_VERSION, README section, add `test_engine_move` to the test chains in
  `.github/workflows/image-source.yml` and `windows-installer.yml` (2 places each).

## Next steps (in order)
1. Owner tests: AI window -> Change folder… -> pick an empty folder -> "Move everything";
   progress shows GB; afterwards the engine shows "installed" with the new folder.
   (Rollback: `git checkout 7af513c -- ai_engine.py create_image_dialog.py`.)
2. Owner OK -> push branch, PR to the dev branch (only with OK).
3. Delete `%LOCALAPPDATA%\StrokeScribe\ai-engine.c-backup` (62 GB) after owner confirms AI works.

## Key files
ai_engine.py, create_image_dialog.py, test_engine_move.py
