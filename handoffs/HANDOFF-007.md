Written by: HENRY II · Date: 2026-12-04

# HANDOFF-007
Date: 2026-12-04 · Written by: HENRY II · Previous: HANDOFF-006

## What I did (exact files)
1. Test isolation fix (commit b6ab38d). The owner saw 6 "camera" projects on Home. Cause:
   test_camera_step opens a saved project, and on Windows that wrote the REAL
   %APPDATA%\StrokeScribe\recent.json (it only set XDG_CONFIG_HOME). Fix: `preflight.config_path`
   uses a temp folder when STROKESCRIBE_TEST_AUTODISCARD=1 and no STROKESCRIBE_CONFIG_DIR is set.
   I removed the 6 temp entries from the owner's recent.json; backup:
   `recent.json.bak-before-test-cleanup` next to it.
2. SPEC-001 part 2, the resting hand. The owner chose to EXTEND the exp.68 resting hand
   ("Extend it"); the spec has an Updated by line.
   - `rest_hands.py`: LAYERS gains 'element' (under one element: `under` = element uid,
     `under_k` = its number); new clips default to 'over' (On top, palm down). New:
     `window` (move time = between Comes in and Goes out), `motion` (dx, dy px, turn),
     `out_after` / `gone` (When it ends: auto / page / out), `carried` + `mark_carried`
     (`_carried` on the carried overlay), `under_element` / `goes_under`, `end_spot`,
     `previous`, `follow` (a new clip right after another carries on from it).
   - `overlays.py`: `paint(..., size=None, transform=None)` applies motion / turn / carry and
     skips a gone hand; a rest hand is never kept after its clip (state_at, shown_until).
   - `timeline_render.py`: `paint_texts` draws resting hands straight onto the screen with the
     page transform (not cut at the page edge), others as before, same order; `_page` uses
     `goes_under`.
   - `app.py`: `open_rest_hand_window` rewritten (MotionCanvas path editor, shape + speed, Turn,
     Carries, Layer + Under, When it ends); `rest_hand_items`, `fill_rest_hand_panel`,
     `choose_rest_hand_photo`, `rest_hand_size_changed`, `add_rest_hand_clip`; `add_rest_hand`
     uses the panel size and follows the clip before it (then that clip's Goes out = None);
     dragging a hand on the preview moves its path too; `mark_title_holds` calls `mark_carried`;
     `add_camera_at('rest')`; single-element layers treat 'element' as under.
   - `studio_workspace.py`: blue Resting hand row (`_rest_row`) between Hand and Fixed camera
     (whole video only); `_overlay_rect` / `_overlay_at` / painting / dragging for rest clips;
     double-click an empty spot on the row adds a clip. Hand panel: new "Resting hand" section
     (closed): picture, Size (all clips), Add resting hand clip.
   - `test_rest_hand_moves.py` (new, 13 tests).

3. Owner: "If you already see a design FOLLOW IT." Resting hand section got the header switch
   (all clips on/off) and picture like the other hands (`rest_hand_switched`). The clip window
   is now the Hand motion window itself (`HandMotionDialog` + a second column of resting-hand
   rows; `rest_hand_view` = the real video frame at the clip's start). HandMotionDialog keeps
   `self.form`, `self.form_row`, `self.help_text`, `self.ends_note`; PathCanvas previews `turn`.

4. Owner: keyframes "the same way HOW HAND IN MOTION WORK"; a keyframe remembers place, turn,
   size; resting hand only; old points become keyframes. A path point is [x, y] or
   [x, y, rotation, size factor] (`rest_hands.keyframes`, `pose_at`, `key_time`; old `turn` still
   read). The window (Hand motion's MotionCanvas): click a point -> Keyframe / Turn / Size rows;
   `canvas.place_at` makes Try / Play show the whole clip (effects, keyframes, turn, size);
   `MotionCanvas.on_select / selected / min_keys`; dragging keeps a key's turn and size.
   The window fits after it is on screen (`_fit_screen`, title bar known). Restart now: the
   Opening card follows the window size; reopen waits 400 ms.

5. Owner: no resizing, no Edit path, no separate timers (commit 4549bd6). The clip window is
   now built on `hand_ways_dialog` (the "Hand way in and back" form; `wide=True` adds a side
   column): Starts at; Comes in (time, How, Turn, Edit path, Starts: below the page / free);
   Stays (time) + Edit keyframes (Hand motion window, `edit_rest_keyframes`); Goes out (time,
   How, Turn, Edit path, Ends: below / free / Does not go out). Stored in `clip['glide']`
   (in_s, out_s, how_*, bend_*, path_in/out, start, end, from, to); old clips migrate on read
   (`rest_hands.glide_of`). `rest_hands.pose_at` renders in / stay / out. All path windows use
   `glide_path_dialog.fit_to_screen` (fits the screen, resizable). Tests: 21 in
   test_rest_hand_moves (5 new WayInStayOutTests); 62 related modules OK.

6. Owner: "the three options should have the same" (2026-12-05). Owner chose: the tick box in all
   three windows, and Hand motion on the same form.
   - `hand_ways_dialog`: `values['out']` adds a Back / Goes out tick box (not ticked greys out the way back
     and Ends; `stay_note`); returns `out_on`, `in_path`. Windows without 'out' (stickers) are unchanged.
   - Drawing hand: "Stays where it finished" moved from Ends to the tick box (still `hand_link`).
   - Resting hand: the tick box replaces Ends = Does not go out (still stored as glide end 'stay');
     `rest_hands.ENDS_WAYS` lost 'stay'. The blue clip shows the lighter in / out ramps.
   - Hand motion (`edit_hand_motion`, `motion_ways`): Starts at; Goes there (time, How, Turn, Edit
     path: red dot = where it goes, Starts); Stays; Goes back tick box (time, How, Turn, Edit path,
     Ends: back where it started / free ending); When it ends. Stored: clip in_s/out_s, `clip['ways']`
     (out, how/bend/path in/out, end), path = [where it goes] (+ [free ending]). Old clips (no 'ways')
     render as before (`frame_render._motion_state`); OK in the window converts them.
     `camera_clips.ways_data` carries it through `hand_moves` / `hand_signature` (r[16]).
   - Tests: test_hand_ways_same (new, 8); test_motion_start and test_menus_agree updated to the new
     windows (the exp.65 "an ending, not a checkbox" rule is replaced by the owner's tick box).
7. Owner's save failed: "[Errno 2] No such file ... NewBook.strokescribe.saving". Cause: Windows
   Controlled folder access (turned on 2026-12-05, PC HANDOFF-080) blocks runtime\StrokeScribe.exe from
   writing in Documents (Defender event 1123). Owner allows the app in Windows Security. `projects.save`
   now says plainly when Windows refuses a folder (`blocked_text`) or the folder is missing.
   Test: test_save_blocked (new, 3). Commit 87031ff.
8. Owner: "during transition camera, if the last reference point the hand is not there, it shouldn't
   show in the transition; if the hand appears, the hand stays where it is while the camera is moving".
   Case: Hand motion 31-34 s takes the hand past the page's right edge while the camera move to element
   3 (33.12-34.32) pans right; the page slid left and brought the hand in. Fix: `frame_render.
   hidden_by_camera_move` (options `_camera_move` = begins, ends, page place when it begins), set in
   `app.rest_hand_info` and the export (`scenes.py`). Only the waiting hand and only element-to-element
   camera moves (lay.moves); Zoom clips untouched. A hand seen at the start stays on its page spot (as
   before). Test: test_hand_camera_move (new, 3). Commit 08c043a.
9. Owner: "exactly the same error". Point 8 counted the hand picture's box (with its see-through
   margin) as seen, and used the current moment's options. Now the app (`hand_seen_at`, paints
   `rest_hand_layer` at the move start) and the export (`seen_when`, the export's waiting-hand steps
   moved into `resting`) paint the real hand at the move's start; `frame_render.hand_seen` checks real
   pixels; `_camera_move` = (begins, ends, seen). Checked on a COPY of the owner's project: hidden
   33.0-34.3 s (it showed at 33.8). 167 tests OK.
10. Owner: edit where the red dot ends; a changed path is "Custom". Owner chose: dots always draggable,
   a dragged dot makes Ends Free ending (green: Starts Free beginning, in Resting hand and Hand motion;
   drawing / sticker green dots keep their exp.39 rule); Shape says Custom, Speed stays, Turn greys out;
   picking a shape again drops the path; all hand windows (not the Hand paths overview).
   `GlidePathDialog.last_moved`, `WayStyleBox.set_custom / on_preset` (stored text unchanged),
   `hand_ways_dialog.sync_custom`. Tests: 2 new in test_hand_ways_same.
11. Trial only, no app code: Unlimited-SVG (baidu, MIT, 3B, picture → layered SVG) in
   `D:\AI Engines\StrokeScribe-AI\unlimited-svg` (own venv: torch 2.6 cu124, transformers 4.46.3;
   ComfyUI's venv untouched). trust_remote_code files read: no network/shell in eval_mode path.
   `run_test.py` (offline); folder deleted after the trial (owner). Results: 14-138 s/picture, peak 13.6 GB GPU (Wan2GP must be closed);
   named parts in back-to-front groups (headband, sun-rays...); loses small parts (door, mic boom).
   Owner's 3 detailed pictures (brain, watercolour portrait, sepia drawing): 4-20 min each, folds /
   beard / a head lost, stray lines, 1 broken SVG (duplicate attribute). Not fit for detailed art.

## Current state
NOT PUSHED: 7210a6a, 034e937, 4981f71, 9e33c4a, 38db3be, b6ab38d, a2c23d6, 11b9574, 71d6e65,
7b0d2c6, 3d10b78, ccbd572, 4549bd6, 5847c7f, fdc61a3, 87031ff, 8985c0c, 08c043a.
- Installed in the app folder with a ready note. Not launched; owner tests.
- Tests: test_rest_hand_moves 13 OK; 20 overlay/timeline/sticker/rest-hand/track modules OK
  (test_rest_hand updated: new clips are On top by default). Offscreen smoke of the window OK.
- `AGENTS.md` still has the uncommitted rules-sync change (not mine; left alone).

## Decisions and why
- Rest hand clips stay overlays (kind 'rest_hand'): every render path (preview, whole video,
  export) already draws overlays, so motion is added in one place (overlays.paint).
- One move per clip (like Hand motion). Rest-then-move = two clips; a clip added right after
  another carries on from it, so this is one click.
- Carry works on stickers / pictures / texts (not drawn elements: they live in page layouts).
- Off-page end with Auto: the hand is not drawn after its move (it went out; any camera move
  cannot bring it back). Simpler than pushing it out per camera view, same result.
- The row is whole-video only (where Hand / camera rows are). In This element the clips stay on
  the text lanes as before.

## Open problems
- When shipping: add test_local_update, test_hand_out_of_camera, test_engine_move,
  test_rest_hand_moves, test_hand_ways_same, test_save_blocked, test_hand_camera_move to the two workflow test chains (2 places each).
- Pre-existing: locked strokescribe.log error in tearDown of test_project_lifecycle / test_setup.

## Next steps (in order)
1. Owner tests: the Goes out / Back tick box in the three windows; the Hand motion window (Goes
   there's Edit path red dot, Stays, Goes back, free ending); the ramps on the blue clip.
2. Owner's OK → push branch / PR.

## Key files
rest_hands.py, overlays.py (paint), timeline_render.py (paint_texts, _page), app.py
(open_rest_hand_window and the rest_hand_* methods), studio_workspace.py (_rest_row,
section_rest_hand), specs/SPEC-001.md
