Written by: HENRY II · Date: 2026-12-12

# HANDOFF-018
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-017

## Current state
NOT PUSHED: 64d829b, 6993c35 (Match camera), plus every commit listed in HANDOFF-016
(branch proto/1.0.1-exp72, local only). Installed (local_update.py). Owner tested 64d829b, not 6993c35 yet.

## What I did (exact files)
- studio_workspace.py match_actions, app.py match_camera_menu / match_camera(a, b): the right-click menu and the
  Camera panel button offer both directions.
- board.py match_camera: a camera move (Camera move, Pan, Show everything) between two neighbours that now have
  the same camera becomes Same page, so its icon and its time go away. Fade, Zoom in and Cut stay.
  Two elements matched before, with the move still there: matching again removes it.
- test_match_camera.py: both directions, the move goes away.

## Checks
test_match_camera, test_board, test_camera_step, test_copy_paste, test_one_timeline pass. Not run: the whole chain.

## Decisions and why
- Owner: with the same camera the move between them "should disappear". Replaces HANDOFF-017's "keeps its time".

## Open problems
- Later elements start earlier when a move goes; texts, stickers and camera clips keep their own seconds.
- See HANDOFF-017.

## Next steps (in order)
Same as HANDOFF-017.

## Key files
board.py (match_camera), app.py (match_camera), studio_workspace.py (match_actions), test_match_camera.py.
