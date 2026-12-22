Written by: HENRY II · Date: 2026-12-22

# HANDOFF-024
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-023

## What the owner wants
- Pre-render (for smooth playback) "100 times faster", with proof that it really is faster. Chose the safe
  set ("I thought option A"); parallel rendering (option B) waits until they see these numbers.
- Faster video export "without losing the quality", no 100× target ("I understand the limitations").
- "Keep the render after closing StrokeScribe" "never worked… It never saved it, and I have to re-render
  every time that I enter."
- Short, plain reports without option letters to look up.

## Current state
- NOT PUSHED: 4639975, c38c9c6, d18cb83, f625662 (branch proto/1.0.1-exp73, made from exp72). Live in this folder; not
  started by me. Uncommitted, not mine: AGENTS.md, CLAUDE.md, "Mario Portrait 3.png".

## What I did (exact files)
- adaptive_hand.py: plan keys hash once (`_PlanKey`; walking `_CACHE` re-hashed every huge key, 2–4 ms a
  look); `_last_strokes` (last brush stroke found once per plan); `_pencil_layer` (pencil picture's fixed
  parts once per picture); `qimage` doesn't copy an RGBA picture to convert it.
- preview_cache.py: a frame is packed once for disk and memory (`_prepacked`, `_write_packed`, same files);
  `put(..., later=True)` (Pre-render only) packs and writes on one thread of its own; `flush()` waits.
- app.py: one timeline layout per pre-render frame (`_layout_frame`); pre-render flushes before "finished";
  closing with Keep on flushes. Keep-the-render fix: `_rev_hold` in apply_project/_enter_scene/current_rev.
- Root cause of Keep the render: while an element loads, "Preparing scene…" processes events, the render
  bar asks for the element's fingerprint, the half-loaded element looks changed and gets a new revision,
  so its kept frames never match again (also when switching elements).
- tools/bench_prerender.py, tools/bench_export.py: timing, cProfile, pixel comparison.
- test_prerender_window.py: test_kept_render_is_found_after_reopening (old code 31/97 ready, now 97/97).

## Proof (this PC, copy of NewImageForTesting, median of 3 fresh processes)
| | Before | After | |
|---|---|---|---|
| Pre-render, owner project, 822 frames | 133.9 s (6.1 fps) | 54.1 s (15.2 fps) | 2.5× |
| Pre-render, sample drawing, 181 frames | 11.0 s | 6.7 s | 1.6× |
| Export, owner project, WebM VP9 alpha 2560×1440, 1643 frames (1 run each) | 270.7 s | 198.4 s | 1.4× |
| Keep the render: frames ready after close + reopen | 407 / 822 | 822 / 822 | |
- Pre-render frames: 0 pixels different from a fresh old-code run (both projects). The old code itself
  varied by up to 7/255 in 8 frames between its own runs (first run builds the brush plan, later runs load it).
- Export: both videos decode to 1643 identical frames (framemd5).

## Checks
- run_tests.py --each: prerender_window, segment_cache, packed_frames, scenes, inspector_scene_switch,
  timeline_autosave, project_lifecycle, project_leave_decisions, undo_everywhere, board, camera_step,
  one_timeline, tracks, studio, workspace_layout, menus, render_pipeline_smoke, element_kinds,
  dual_sidebar, pencil_see_through, hand_drawing, adaptive(_parts), paint_layers, playback_cost,
  performance, pages_playback: all OK.
- test_ui_control_regression fails the same way on the old code (font_select hidden): pre-existing.
- My parallel timing runs ran the PC out of memory once (crash). One heavy job at a time from now on.

## Export, idea 1 (owner: "start the idea one"): less wasted full-size picture work
- board.py `put(..., in_place=True)`: the 6 callers in timeline_render.py give their picture up, so it is
  painted into instead of copied (a 2560×1440 copy per element per frame).
- image_painting.py `original_frame`: the finished original at a place and size is made once (last 3 kept),
  callers get a shared copy.
- Export of the owner project copy, alternating runs: before 214.3 / 187.3 / 224.4 s, after 167.2 / 195.6 /
  191.0 s: median 214 → 191 s (about 11%, less than the 15–25% I estimated: the copies moved to Qt's
  copy-on-paint). Decoded video: 1643 frames identical to the old code's. 24 related test modules OK.
- Single export runs vary ±15% on this PC; compare medians of alternating runs.

## Export on several cores (owner: "Finish multi-core export"), f625662
- scenes.py `_timeline_frames` (frame n of the whole video from the project alone); `export_timeline` asks
  parallel_export.timeline_parallel first, draws what is left on one core. frame_writer: rgba_bytes/write_rgba.
- Workers = min(cores-2, 6, half the free memory / 2 GB); fewer than 2 or under 120 frames: one core.
  STROKESCRIBE_EXPORT_WORKERS=1 turns it off. Workers get the app's brush plans (same strokes).
  4 frames per chunk, at most workers+2 waiting, written strictly in order.
- Owner project copy (1643 frames, 2560x1440 WebM): 191 s -> 119 / 105 s with 6 workers; 1643 decoded frames
  identical (framemd5). All StrokeScribe processes peaked at 4.8 GB (about 0.6-0.8 GB a worker).
- Tests OK: test_speed (incl. 1 core vs 2 workers identical PNGs, cancel), tracks, one_timeline, scenes,
  export_range, separate_export, element_export, export_error_log, render_pipeline_smoke, camera_step,
  projects_sound_batch, webm, stream_encode, studio; export_range/separate_export/one_timeline also with
  workers forced on.
- A worker that fails after frames are written stops the export with its error (one core only if nothing
  was written yet).

## Open
- Parallel pre-render (option B): waiting for the owner.
- Kept frames are still wiped by any app update (version folder) and need the project saved (element IDs).

## Rollback
- `git revert f625662 d18cb83 c38c9c6 4639975` (newest first); multi-core only: STROKESCRIBE_EXPORT_WORKERS=1.
