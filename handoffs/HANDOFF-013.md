Written by: HENRY II · Date: 2026-12-12

# HANDOFF-013
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-012

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2, b987337, f70427d (branch
proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested f70427d yet.

## Why the owner saw no change after HANDOFF-012
1. Preview frames kept on disk are named by APP_VERSION, and a local update keeps the version:
   frames drawn by the old code could be shown again. preview_cache._VERSION now includes a stamp
   of the program files.
2. HANDOFF-012 was checked on a colour test picture. The owner's art is black and white pencil
   drawing: the grey sketch was nearly identical to the finished picture, so nothing painted over
   it (and no Paint look) could show.

## What I did (exact files)
- adaptive_hand.py: SKETCH_STRENGTH .5 (light sketch); Smooth edge wider (.05); Ink starts as a
  blurred wash (wash_picture) that turns into the sharp lines; under_pencil adds sketch + wash +
  paint so they always share each point; it uses the picture as shown (display_image); errors
  there are logged, not hidden. _colour_mask split out of adaptive_paint_mask.
- image_painting.py, contour_transition.py: pass display_image.
- test_pencil_see_through.py: LayersOnPencilArt, InstalledFixesShow.
- On a copy of the owner's project, darkness goes 16 (sketch) > 28 (base) > 36 (done); before 32 > 34 > 36.

## Decisions and why
- The sketch is lighter than before for every project with a pencil sketch: without that, the
  layers cannot show on black and white art. One number to change: SKETCH_STRENGTH.

## Open problems
- See HANDOFF-010 / 011 (CI chain, AGENTS.md / CLAUDE.md sync changes).

## Next steps (in order)
1. Owner tests. 2. On OK: push and ship per AGENTS.md.

## Key files
adaptive_hand.py, preview_cache.py, image_painting.py, contour_transition.py.
