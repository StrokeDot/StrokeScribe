Written by: HENRY II · Date: 2026-12-11

# HANDOFF-009
Date: 2026-12-11 · Written by: HENRY II · Previous: HANDOFF-008

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6 (branch proto/1.0.1-exp72, local only).
All three are installed in the app folder (local_update.py ran; the owner clicks Restart now).
The owner has not tested the last commit (e3e9cc6) yet.

## What I did (exact files)
1. c7ff43c: Preview box (This element / Whole video / Board) is never greyed out, also with
   one element; Board works with one element. A new project still opens on Whole video, and
   the user's choice is kept after that. app.py (fill_scenes, board_mode), test_strip_add_delete.py.
2. d2fce27 + e3e9cc6: two levels for the hands (new hand_scope.py). Preview: Whole video, the
   Hand panel sets the hands of the whole video; This element sets an exception for that
   element, and the exception wins. All five hands (drawing, painting, move-in, eraser,
   resting). A line at the top of the Hand panel says which level is edited; "Use the video's
   hands" drops the element's own settings.
   - Data: project key `hand_general`; each element's settings carry `hand_own` (dict).
     Older projects: the first element's hands become the video's; what differs is the
     element's own; eraser/resting values (global before) are copied to every element at load
     (hand_scope.migrate_project).
   - scenes.GLOBAL_SETTINGS no longer holds hand_rest*/eraser_hand* (eraser picture path and
     hand_under stay global). export_hand_starts reads each element's resting hand.
   - app.py: hand_value(name,k), any_hand_rest(), eraser_tool(k), hand_rest_settings(k),
     hand_take_changes (called at the start of refresh(), so the timeline sees a change before
     its signal arrives), show_hand_values (sets controls with signals blocked, then
     hand_panel_follow()).
3. e3e9cc6 also:
   - Transform: Scale arrows step 1 (was 5); Scale/Position use schedule_refresh (40 ms) while
     dragged (studio_workspace.py).
   - Pencil first made the picture darker while painting, then lighter at the end: the grey
     pencil copy showed through see-through parts. adaptive_hand.under_pencil(painted=mask)
     now clears the pencil where colour is painted (callers: image_painting, adaptive_hand,
     contour_transition). Test: test_pencil_see_through.py.
   - Pencil first is one switch "Pencil sketch first" (w.pencil_sketch); the saved setting is
     'Off'/'On' and the sketch uses the Paint mode's route (export_job). Older projects that
     named a mode load as 'On'.
   - Paint mode picker: RouteWorker plans the route on a thread (on a copy of the element; the
     plan cache is content-keyed, so the preview finds it). 48 frames at 125 ms + 8-frame hold.
     Test: test_picker_speed.py.

## Decisions and why
- Hand exceptions: the owner agreed Q1–Q4 (two levels, exception wins, all five hands).
- An element's own setting is dropped when set equal to the video's (no separate "reset" per row).
- Picker: no modes removed; the owner may merge modes after seeing the slower preview.

## Open problems
- test_ui_control_regression (font_select hidden) fails, also at c284cee (before this session).
- test_project_lifecycle.test_cancelled_ai_replacement_never_starts_image_builder errored once
  in a per-file run, passes alone: maybe flaky.
- Running many test modules in ONE process can hang / grow to 4+ GB; run a few modules at a time.
- The drawing hand's picture (self.hand) is still per element, not part of the two levels.
- New test modules (test_hand_scope, test_pencil_see_through, test_picker_speed) are not yet in
  the CI test chain (add when shipping).

## Next steps (in order)
1. Owner tests e3e9cc6: Hand panel levels, Scale/Position, Pencil sketch, the picker.
2. On OK: push proto/1.0.1-exp72 and ship per AGENTS.md (version bump, README, CI chain).

## Key files
hand_scope.py, app.py (hand_* methods, refresh), scenes.py, paint_mode_dialog.py,
adaptive_hand.py (under_pencil), export_job.py, studio_workspace.py.
