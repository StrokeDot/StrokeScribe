Written by: HENRY II · Date: 2026-12-12

# HANDOFF-011
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-010

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2 (branch proto/1.0.1-exp72, local only).
Installed in the app folder (local_update.py). The owner has not tested 75042d2 yet.

## What I did (exact files)
- paint_mode_dialog.py: the Paint mode window has three layer buttons on top: Pencil sketch, Base
  layer (the Paint mode), Finishing layer. Each lists its own choices; the preview shows all layers
  together. Finished previews in memory are limited (KEEP_PREVIEWS). "Use this mode" is now "Apply".
  The chosen Paint look / Parts button is highlighted (the 'subtle' style has no checked look).
  With Hand drawing as the sketch, Parts are offered too.
- studio_workspace.py: the Pencil first and Finish with rows are hidden (the lists stay as the
  settings' holders, like Paint look); a line under them says which layers are used.
- app.py open_paint_mode_picker: passes and keeps both settings.
- Tests: test_paint_layers.py (new); test_paint_picker_hands.py no longer expects exactly 18 frames.

## Decisions and why
- All three layers are in the window (the owner said "two modes": first layer and finishing), so
  nothing about painting is left in a separate list.
- Saved names in projects are unchanged (pencil_first, paint_finish); rendering is unchanged.
- A caption beside a form label gets width 0 in these panels: add it across the row.

## Open problems
- See HANDOFF-010. test_paint_layers must also join the CI chain when shipping.
- AGENTS.md / CLAUDE.md have uncommitted changes from the rules sync (not from this session).

## Next steps (in order)
1. Owner tests the Paint mode window. 2. On OK: push and ship per AGENTS.md.

## Key files
paint_mode_dialog.py (LAYERS, show_layer, select), app.py, studio_workspace.py.
