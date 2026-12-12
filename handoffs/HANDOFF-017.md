Written by: HENRY II · Date: 2026-12-12

# HANDOFF-017
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-016

## Current state
NOT PUSHED: 64d829b (Match camera), plus every commit listed in HANDOFF-016
(branch proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested it yet.

## What I did (exact files)
- board.py: match_camera(scenes, a, b): b gets a's camera. On another page b's page is placed so that its
  picture looks as it did in its own camera; on the same page the picture stays. The other elements are pinned
  where they were. A Same page join whose two cameras now differ becomes Camera move (no jump).
- studio_workspace.py: timeline: Ctrl+click (or Shift) an element = second element (dashed white edge);
  right-click menu item; Match camera button in the Camera panel with a tooltip.
- app.py: match_camera (checks, messages, undo step), second_element_changed (status line).
- test_match_camera.py (new): geometry, selection by mouse, undo / redo, save and reopen.

## Checks
- test_match_camera and 12 related test modules pass. Not run: the whole test chain.
- Copy of the owner's project: people duplicated to a new page, matched to the book: preview and export
  showed the same picture, people on the book. The copy was deleted.

## Decisions and why
- Owner: the first clicked gives the camera, the second gets it, "Yes, picture too".
- Matched: where the camera looks and how close. Not copied: Camera follow and the timeline's camera clips.
- The move before the matched element keeps its time, though the camera now stands still in it.
- Set camera's own "Match camera of" list is unchanged (it moves only the camera).

## Open problems
- Delete and Ctrl+C still act on the first selected element only.
- Moving an element to its own page with Set camera (fit_areas_to_cameras) changes the join after it without
  pinning later automatic pages: seen while reading, not changed, not tested.

## Next steps (in order)
1. Owner tests Match camera (and AI parts, HANDOFF-016). 2. On OK: push and ship per AGENTS.md;
   add test_match_camera to the test chain in both workflows (2 places each).

## Key files
board.py, app.py (match_camera), studio_workspace.py (second_scene), test_match_camera.py.
