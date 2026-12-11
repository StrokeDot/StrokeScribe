Written by: HENRY II · Date: 2026-12-11

# HANDOFF-010
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-009

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b (branch proto/1.0.1-exp72, local only).
All installed in the app folder (local_update.py). The owner has not tested 287c9fc / 03bff1b yet.

## What I did (exact files)
1. 287c9fc: the owner disliked the "Pencil sketch first" switch: it rendered at zero width (a
   blank row) and removed the pencil pass's own mode they liked (Hand drawing pencil + Painter
   colour). Pencil first is a visible dropdown again: Off, Same as Paint mode, then the modes.
   export_job.pencil_mode(); 'On' (saved for a few hours) loads as Same as Paint mode.
   Lesson: bare QCheckBox rows get width 0 in these panels (tidy_side_page Ignored policy);
   use a dropdown or a section switch like the rest of the panel.
   Ink appearance vs Smooth brush: LOOK_EDGE smooth (.02, 0), ink (.07, .2); before they differed
   by ~3/255. Test in test_pencil_see_through.py.
2. 03bff1b: Finish with (setting paint_finish: Off / Zigzag / Top to bottom / Left to right).
   adaptive_hand._pencil_plan now builds pencil + colour + finish passes; plan_passes() gives
   each pass's progress; with a finish the colour is laid in at FINISH_STRENGTH (.6) and the
   sweep adds the rest. PENCIL_SHARE and FINISH_SHARE are 1/3. The option travels inside the
   pencil_first render option as '<pencil>+<finish>' (apply_pencil parses it), so every render
   path (preview, export, hand route, picker) gets it without new plumbing.
   Tests: test_finish_sweep.py; test_hand_drawing updated to the third.

## Open problems
- test_project_lifecycle.test_cancelled_ai_replacement_never_starts_image_builder: tearDown
  cannot delete its temp strokescribe.log (Windows file lock) when it runs first. Test-only.
- test_ui_control_regression font_select fails since before this session.
- See HANDOFF-009 for the rest (CI chain needs the new test modules when shipping:
  test_hand_scope, test_pencil_see_through, test_picker_speed, test_finish_sweep).

## Next steps (in order)
1. Owner tests: Pencil first modes, Finish with, Ink vs Smooth, the picker.
2. On OK: push and ship per AGENTS.md.

## Key files
adaptive_hand.py (_pencil_plan, plan_passes, adaptive_paint_mask, LOOK_EDGE), export_job.py,
studio_workspace.py (Colour & painting rows).
