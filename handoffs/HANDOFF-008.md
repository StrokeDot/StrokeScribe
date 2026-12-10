# HANDOFF-008
Date: 2026-12-10 · Written by: HENRY II · Previous: HANDOFF-007

## What I did (exact files)
Two fixes the owner reported with screenshots (new project, one element):
1. `app.py` `strip_plus_clicked`: every click on the strip's "Add…" chip appended ANOTHER
   "Add…" chip (a leftover copy of the fill code, there since exp.110/#283). Now it only
   gives the selection back to the edited element. The strip has exactly one "Add…".
   The fake chips were never elements, so there was nothing to "remove"; they are gone.
2. Preview box default is now "Whole video":
   - `studio_workspace.py`: the box starts on index 1 (Whole video).
   - `app.py` `fill_scenes`: with one element the (disabled) box is put on Whole video
     instead of This element. `all_scenes()` / `board_mode()` still need >1 element, so
     the one-element picture is unchanged; only the label changes.

3. Delete now works on the ONLY element (owner: "I want to change it for another one").
   `app.py` `delete_scene` + new `_empty_only_element`: the project becomes empty like a
   New Project, but texts, sounds, camera clips and settings stay; Ctrl+Z brings it back.
   Delete is greyed out only when there is no element. Test: `test_strip_add_delete.py`
   (new, 3 tests); `test_scenes.py` and `test_fixes_52.py` updated (they expected Delete
   greyed out with one element). New module still to be added to the CI test chain.

4. Commit 0f19127: `advanced_edit.py` give_back hides the Inspector tab strip again (it stayed
   after any Edit… window: "Dr… Ha… Ex… Im… AI Ef…"); `artwork_workflow.py` Image card shows
   the element's own picture (was the 192 px strip frame stretched); `library_dialog.py`
   thumbnails drawn at the screen's real pixels (blurry under Windows scaling).
5. Commit 99aa1d1, hand repertoire (owner said "Yes, all" to Q1–Q5):
   - `library.py`: HAND_KINDS (Drawing, Eraser, Resting, Move-in) saved as `kind` in the
     Hands index.json; `guess_hand_kind` from the name when none is saved; `set_kind`;
     `add(..., kind=)`; `kinds_shown` (Move-in also lists Resting).
   - `library_dialog.py`: `LibraryDialog(kind=)` lists that kind, "All hands" box, "Kind" box
     to change a hand's kind; uploads there get that kind.
   - `studio_workspace.py` + `app.py`: every hand row has Library… (opens on its kind,
     `pick_library_hand`) and My PNG… (kept in the library with that kind). Drawing keeps
     Built-in list; Painting keeps "Paints with"; Move-in: Built-in / Library… / My PNG…;
     Eraser and Resting: Library… / My PNG…. Test: test_hand_kinds.py.
   - Done: the owner's 5 hands added to the Hands library (owner's PC only, not the repo),
     from C:\Users\Alejandro\Desktop\Wedding Pictures\RDR2\Hands for thumbnail:
     Drawing: "The Greater Story" pencil, "The Truth Project" pencil, red pen (pen tips
     found automatically); Resting: "cowboy hand down0.png" (brown sleeve), "hand down 1.png"
     (black suit). That folder has 27 more hands (cowboy hand 1–8, hand down 1.1–5, Hand 1–5)
     not added: owner showed only these 5.
6. Mirror hands (owner: "every hand that is included can be mirrored to the opposite side to
   create left and right hands"): `library.py` `Library.mirror(item)` saves
   "<file> (mirrored).png" next to it (same kind, pen tip x -> 1-x, `mirror_of` in index.json;
   asking again returns that copy); `library_dialog.py` Mirror button (hands, one or more
   selected). Test in test_hand_kinds.py.
6b. Export of 2+ elements stopped at once ("'bool' object is not subscriptable"):
   the Export button's clicked(False) reached `save(span=False)`, so export_timeline read
   span[0]. Fix: `studio_workspace.py` connects via lambda; `app.py` save() drops a non-tuple
   span / bool `only`. Stopped exports now log the full traceback (`_log_export_error`).
   Commits 3076fd5, 0c02210; test_export_error_log.py. Owner confirmed: export works.
7. Known failing tests that also fail BEFORE these changes (not caused here):
   test_library (one test: temp log file locked on cleanup), test_media.test_auto_timing_buttons
   (same lock), test_ui_control_regression geometry test ("font_select" hidden).
   New test modules test_strip_add_delete, test_hand_kinds, test_export_error_log: not yet in the CI chain.

## Current state
- NOT PUSHED: 6d305f6, 0f19127, 99aa1d1, 4a68c16, 3076fd5, 0c02210 (branch proto/1.0.1-exp72). Installed locally with
  local_update.py, owner clicks Restart now.
- 34 test modules that touch the strip / Preview box: see commit message for result.

## Decisions and why
- Kept "This element" available (with 2+ elements) — the owner only asked for the default.

## Open problems
- Not checked by me in the window (owner tests looks/clicks).

## Next steps (in order)
1. Owner tests: new project → Preview says Whole video; click "Add…" several times → no
   extra chips.
2. On OK: push branch, PR into the dev branch.

## Key files
app.py (strip_plus_clicked, fill_scenes), studio_workspace.py (preview_scope).
