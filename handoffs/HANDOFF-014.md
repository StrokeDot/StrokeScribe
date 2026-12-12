Written by: HENRY II · Date: 2026-12-12

# HANDOFF-014
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-013

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2, b987337, f70427d, dc48323 (branch
proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested dc48323 yet.

## What I did (exact files)
- adaptive_hand.py: Classic keeps the full-strength sketch again. Compared with d08f07a on a copy of
  the owner's project (Painter, Hand drawing, Zigzag): without a sketch, and during the sketch,
  identical; later only the "never lighter" fix differs.
- Ink: longer, blurrier wash (INK_SOAK, INK_BLUR), darker rim (INK_RIM), the wet ink hides the
  sketch under it, base layer at INK_BASE .8. Smooth brush: the sketch comes up softly too.
  SKETCH_STRENGTH .5 is for Smooth and Ink only.
- paint_mode_dialog.py: one line explains the chosen Paint look (LOOK_ABOUT).
- test_pencil_see_through.py: Classic keeps the full sketch; looks must differ by 15% of the picture.

## Open problems
- In Advanced, Classic on black and white art shows little change after the sketch (that is the
  original Classic: "mostly drawing").
- See HANDOFF-010 / 011 (CI chain, AGENTS.md / CLAUDE.md sync changes).

## Next steps (in order)
1. Owner tests. 2. On OK: push and ship per AGENTS.md. Do not change Classic without being asked.

## Key files
adaptive_hand.py (look_alpha, under_pencil, the INK_ / SKETCH_ numbers), paint_mode_dialog.py.
