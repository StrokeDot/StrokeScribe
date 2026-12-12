Written by: HENRY II · Date: 2026-12-12

# HANDOFF-012
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-011

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2, b987337 (branch proto/1.0.1-exp72,
local only). Installed in the app folder (local_update.py). The owner has not tested b987337 yet.

## What I did (exact files)
1. Lighter picture from sketch to base layer (adaptive_hand.under_pencil): the pencil was removed
   by the paint mask and then also drawn under the 60% paint, so the paper showed through. Both are
   now added (Plus), so the picture stays as solid as the sketch. Test: NeverLighter.
2. Paint looks (adaptive_hand.look_alpha, replaces soft_paint_alpha): Hand drawing ignored the look
   and Classic / Smooth differed only at the brush. Looks now shape the whole paint edge, sized by
   the picture: Smooth = wide soft edge; Ink = blotchy bleeding edge, pale when fresh, deepens.
   About 8 ms / 21 ms per 1280 px frame. The pencil sketch always stays crisp. Test: LooksDiffer.
   Projects saved with Smooth or Ink will look different from before.
3. Simple / Advanced in the Paint mode window (paint_mode_dialog.set_advanced, extra_layers).
   Simple = one layer. Advanced = the three layers. Opens in Advanced when the element uses them.
   Applying in Simple turns the sketch and the finishing layer off.

## Open problems
- Without a sketch, the base layer before a finishing layer is still 60% on the paper (by design).
- See HANDOFF-010 / 011 (CI chain needs the new test modules; AGENTS.md / CLAUDE.md sync changes).

## Next steps (in order)
1. Owner tests. 2. On OK: push and ship per AGENTS.md.

## Key files
adaptive_hand.py, paint_mode_dialog.py, app.py (open_paint_mode_picker), studio_workspace.py.
