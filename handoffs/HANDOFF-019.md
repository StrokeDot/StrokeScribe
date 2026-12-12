Written by: HENRY II · Date: 2026-12-12

# HANDOFF-019
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-018

## Current state
NOT PUSHED: 64d829b, 6993c35 (Match camera), e659dcb (range on the ruler), plus every commit listed in HANDOFF-016
(branch proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested e659dcb yet.

## What I did (exact files)
- studio_workspace.py: with a range selected, a click or drag on the ruler between its ends moves the playhead
  (it moved the range before). Shift+drag there moves the whole range. The end handles still drag; a click on
  one without dragging moves the playhead there.
- test_export_range.py: these cases. README.md: the line about moving the range.

## Checks
test_export_range, test_ruler_keeps_choice, test_match_camera, test_tracks (4 minutes) pass. Not run: the whole chain.

## Open problems
- See HANDOFF-017 and HANDOFF-018.

## Next steps (in order)
Same as HANDOFF-017.

## Key files
studio_workspace.py (_range_grab, mousePressEvent, mouseMoveEvent, mouseReleaseEvent), test_export_range.py.
