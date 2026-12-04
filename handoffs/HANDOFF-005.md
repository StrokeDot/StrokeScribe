Written by: HENRY II · Date: 2026-12-04

# HANDOFF-005
Date: 2026-12-04 · Written by: HENRY II · Previous: HANDOFF-004

## What I did (exact files)
Owner: "lets create an offline updater in the app, so you can install a new version and me
only has to restart the program from the program itself". Owner chose: ready note, a Help menu
item, and reopening the open project.
- `local_update.py` (new): ready note `.strokescribe-local-update.json` in the app folder.
  `python local_update.py "what changed"` writes it atomically (version from version.py).
  `newer_note(baseline)` / `read_note` (64 KB limit, one line, 200 chars).
- `app.py`: `check_local_update()` runs every 4 s (QTimer, not offscreen). A note newer than the
  app's start shows the update banner "✅ <version> was installed on this PC. <changes> Restart
  StrokeScribe to use it." with Restart now / Later. On Home (banner is hidden under it) it asks
  in a message box instead. Never restarts by itself.
  `restart_after_update` passes the open project (not when on Home) to `updater.restart`.
- `updater.py`: `restart(reopen=None)` puts it in env `STROKESCRIBE_REOPEN`; now returns the
  Popen (so the existing "close was vetoed -> terminate the new copy" code works).
- `startup.py`: reads/pops `STROKESCRIBE_REOPEN` (only an existing `.strokescribe` file) and
  opens it through `home_open`.
- `menus.py`: Help → "Restart StrokeScribe" (same save prompt).
- `test_local_update.py` (new): 7 tests. `.git/info/exclude`: `.strokescribe-local-update.json*`.

## Current state
NOT PUSHED: 7210a6a (HANDOFF-004 work), 034e937 (this work). Branch `proto/1.0.1-exp72`.
- Live in the app folder. Not launched; owner tests. The copy running now (if any) is older and
  has no watcher: restart it by hand ONCE; from then on the banner/menu work.
- Tests (run with `runtime\python.exe`; there is no .venv here): test_local_update,
  test_updater_ui_safety, test_updater, test_project_lifecycle: 42 run, 1 error
  `test_cancelled_ai_replacement_never_starts_image_builder` = locked strokescribe.log in
  tearDown; same error with my changes stashed (pre-existing).
- `AGENTS.md` still has the uncommitted rules-sync change (not mine; left alone).

## How every Henry installs a version from now on
1. Make the change in this folder, run the tests, commit locally.
2. `runtime\python.exe local_update.py "one line: what changed"` - only when all files are done.
3. Tell the owner: the banner appears; Restart now. Rollback: `git checkout <prev> -- <files>`
   and write a new note.

## Decisions and why
- Note file instead of watching files/commits: never offers a restart onto half-written files.
- Poll a tiny file every 4 s: one stat call, simpler than a folder watcher that fires on logs.
- Project passed by env var, not argv: argv[1] is already "load this SVG".
- Security: the note is only shown as text (cleaned, size-limited); it cannot run anything.
  Reopen accepts only an existing `.strokescribe` file.

## Open problems
- Venv base-Python repair (HANDOFF-003) still not done.
- When shipping: add `test_local_update` and `test_engine_move` to the test chains in
  `.github/workflows/image-source.yml` and `windows-installer.yml` (2 places each).

## Next steps (in order)
1. Owner restarts once by hand, then tests: I write a note -> banner -> Restart now -> same
   project reopens. Also Help → Restart StrokeScribe.
2. Owner's list of things to perfect.

## Key files
local_update.py, app.py (check_local_update, restart_after_update), startup.py, updater.py, menus.py
