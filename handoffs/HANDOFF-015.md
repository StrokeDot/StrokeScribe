Written by: HENRY II · Date: 2026-12-12

# HANDOFF-015
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-014

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2, b987337, f70427d, dc48323, cd902ae (branch
proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested cd902ae yet.

## What I did (exact files)
- adaptive_hand.py: SKETCH_STRENGTH .4 and BASE_STRENGTH .5 over a sketch, for every look: the drawing
  stands at about 40%, 70%, 100% after each layer. Measured on a copy of the owner's project: darkness
  13 -> 24 -> 36, never lighter.
- adaptive_hand.py: removed the airbrush fade and the ink wash (look_alpha, wash_picture, INK_*).
  Smooth and Ink are the looks of d08f07a again (LOOK_EDGE, soft_paint_alpha). Only addition: they
  also work in Hand drawing, where the look was ignored.
- paint_mode_dialog.py, studio_workspace.py: texts of the looks. Tests: test_adaptive.py,
  test_pencil_see_through.py (even steps; no long fades).

## Decisions and why
- The owner rejected both the full dark sketch and the fading looks. This replaces HANDOFF-014's "full sketch".

## Open problems
- In Hand drawing, Classic and Smooth look almost the same (its lines are already round).
- Full test suite not run. See HANDOFF-010 / 011 (CI chain, AGENTS.md / CLAUDE.md sync changes).

## Next steps (in order)
1. Owner tests. 2. On OK: push and ship per AGENTS.md.

## Key files
adaptive_hand.py (SKETCH_STRENGTH, BASE_STRENGTH, LOOK_EDGE, under_pencil), paint_mode_dialog.py.
