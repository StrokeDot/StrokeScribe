Written by: HENRY II · Date: 2026-12-12

# HANDOFF-020
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-019

## Current state
NOT PUSHED: 64d829b, 6993c35 (Match camera), e659dcb (range on the ruler), aa7bdcf (Export separately, SPEC-002),
plus every commit listed in HANDOFF-016 (branch proto/1.0.1-exp72, local only).
Installed (local_update.py). Owner has not tested aa7bdcf yet.

## What I did (exact files)
- separate_export.py (new): canvas_size, parts_of (which videos), export (one export_timeline pass per part), ask (the
  settings window, also used by the normal range export).
- scenes.py export_timeline(piece, canvas, sound): one part on a picture `canvas` times the video.
- timeline_render.py: _page(piece=...), compose_piece, still_key (a finished picture at rest is drawn once).
- frame_render.py video_box / option _canvas; overlays.py, stickers.py, board.py: small parameters for the above.
- app.py: export_separately, save(parts), export_range asks first. studio_workspace.py: menu items, Export panel button.
- test_separate_export.py (new), test_export_range.py.

## Checks
- Copy of the owner's project, 13.2-26.7 s, one frame a second: the three parts stacked = the normal video,
  13 of 14 frames identical. The first is in the camera move, where elements 1 and 2 pass by (they get no video).
- One second at 60 fps, WebM: 3 separate videos 21 s, the normal range export 11 s. Copy and exports deleted.
- 36 related test modules pass. Not run: the whole chain, and the videos in Filmora.

## Decisions and why
- Sounds go with the hand video only, so they do not play several times.
- An element that is only seen during a camera move gets no video.

## Open problems
- The pictures are still cut where the video ends (a book sliding in comes out of that edge); only the hand goes on.
- A hand parked just outside the video by a Hand motion clip can show, then go, in the extra room.
- 4K: below about two thirds (2560 x 1440) or half (1920 x 1080) of the normal size the sleeve's end shows.

## Next steps (in order)
1. Owner tries the videos in Filmora. 2. On OK: push and ship per AGENTS.md; add test_match_camera and
   test_separate_export to the test chain in both workflows (2 places each).

## Key files
specs/SPEC-002.md, separate_export.py, timeline_render.py, scenes.py (export_timeline), test_separate_export.py.
