Written by: HENRY II · Date: 2026-12-12

# HANDOFF-021
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-020

## Current state
NOT PUSHED: 1d347db (this change), aa7bdcf (Export separately), e659dcb, 6993c35, 64d829b, plus every commit listed in
HANDOFF-016 (branch proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested 1d347db yet.

## What I did (exact files)
- separate_export.py: every video has the resolution of the Export panel (no 4K). ROOM = 1.5: only the hand is drawn
  1.5 times smaller, around the middle, so its sleeve fits. The window says: hand at 150%, the others at 100%.
- scenes.py export_timeline: `canvas` now means how much more than the video the frame shows, not a bigger frame.
- studio_workspace.py (button's text), comments in timeline_render.py and frame_render.py, SPEC-002, test_separate_export.py.

## Checks
- Copy of the owner's project (deleted after): 3 WebM of 2560 x 1440. 13.2-26.7 s, one frame a second, hand enlarged
  to 150% by Qt and stacked: 13 of 14 frames match the normal video (at most 0.4% of pixels differ visibly, from the
  enlarging). The first is in the camera move, where elements 1 and 2 pass by (no video for them).
- One second at 60 fps: 15 s, the normal range export 11.5 s.
- test_separate_export, test_export_range and 7 hand / eraser / UI modules pass. Not run: the whole chain, Filmora.

## Decisions and why
- One resolution for all: the owner says Filmora's export sometimes crashed with clips matched to the project's resolution.
- The hand at 150% is a little softer (enlarged in Filmora); at 100% it is as sharp as drawn.

## Open problems
- As in HANDOFF-020 (pictures still cut at the video's edge; a hand parked just outside may show in the room).

## Next steps (in order)
1. Owner tries it in Filmora. 2. On OK: push and ship per AGENTS.md; add test_match_camera and test_separate_export to
   the test chain in both workflows (2 places each).

## Key files
specs/SPEC-002.md, separate_export.py, scenes.py (export_timeline), timeline_render.py, test_separate_export.py.
