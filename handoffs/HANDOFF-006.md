Written by: HENRY II · Date: 2026-12-04

# HANDOFF-006
Date: 2026-12-04 · Written by: HENRY II · Previous: HANDOFF-005

## What I did (exact files)
Owner: the hand parked off-screen by a Hand motion came back when the camera moved (NewBook,
Hand motion 31-34 s, camera-only element at 34.32 s), and wants a Resting hand (left hand).
Agreed in 10 questions -> `specs/SPEC-001.md` (status agreed).
- Part 1 DONE (commit 9e33c4a): `camera_clips.py` `ENDS`, `out_side(clip)`; `parked_until` ignores
  camera entries and `parked_glide` returns None for a hand parked out; `out` added to
  `hand_moves` and `hand_signature` (index 15). `frame_render.py` `_motion_state` (pos, side);
  `hand_motion_at` wraps it; `rest_rect` pushes a parked-out hand just outside the screen (only
  when it would be seen). `glide_path_dialog.py` HandMotionDialog row "When it ends"
  (Auto / Stays with the page / Stays out of the camera) + one-line note; `app.py` saves
  clip['ends'] (missing = auto). `test_hand_out_of_camera.py` 7 tests (failed first, pass now).
- Cause found: exp.161 pins the waiting hand to the page; exp.64 `parked_glide` slid it back to its
  corner during the camera move ("move weirdly").

## Current state
NOT PUSHED: 7210a6a, 034e937, 4981f71, 9e33c4a (+ this handoff commit).
- Installed in the folder; ready note written (banner "Restart now"). Owner tests.
- Tests: 22 hand/camera modules, 145 tests OK (+ test_hand_out_of_camera).

## Decisions and why
- Push out only when visible (no jump at the clip end); the other coordinate stays page-mapped.
- A back-going clip keeps the earlier parked-out side (it returns to where it was).

## Open problems / found
- A resting hand ALREADY EXISTS (exp.68): `rest_hands.py`, app.py `add_rest_hand`,
  `open_rest_hand_window`, timeline button `add_rest_hand_button` (studio_workspace.py ~4400).
  It is a "picture on top" clip in `titles` (kind 'rest_hand'): photo cut out + mirrored, pose,
  layer under/over (always under the writing hand), comes in/goes out effects, Ctrl+T turn.
  SPEC-001 part 2 must extend it, not rebuild. Asked the owner (waiting for the answer).
- Missing vs SPEC-001: own blue row between Hand and Fixed camera, path motion / move beyond the
  camera, turn over time, carry one element, "Under <element>", out-of-camera rule for it.

## Next steps (in order)
1. Owner tests part 1 (NewBook at 34 s; Hand motion clip -> When it ends).
2. Owner's answer on extending exp.68's resting hand; then update SPEC-001 ("Updated by").
3. Build part 2 in steps: row -> path+turn -> carry -> under element.

## Key files
camera_clips.py, frame_render.py (_motion_state, rest_rect), glide_path_dialog.py, rest_hands.py
