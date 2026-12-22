Written by: HENRY II · Date: 2026-12-22

# HANDOFF-025
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-024

## What the owner wants
- "StrokeScribe's image generator works badly, and its editing logic most of all." OpenLab
  (D:\Programs\OpenLab) does it well: how the editor launches, how it is used, how results flow.
  Bring OpenLab's approach into StrokeScribe, in StrokeScribe's own look. Same engine
  (D:\AI Engines\StrokeScribe-AI), never changed or updated from here.

## Current state
- NOT PUSHED: 4639975, c38c9c6, d18cb83, f625662, ed91746 (exp73), e578576 + this handoff (branch
  proto/1.0.1-exp74, made from exp73). Live in this folder. Not mine, left uncommitted: AGENTS.md,
  CLAUDE.md, "Mario Portrait 3.png".
- Not tested by the owner yet. Rollback: `git switch proto/1.0.1-exp73`.

## What I did (exact files)
- create_image_dialog.py (Create Image window):
  - Pictures shown as small thumbnails with a ×, added by "+ Add image…", paste (Ctrl+V, also in the
    prompt box) or drop on the window (`InputImages`, `PromptEdit`, `image_files`). A pasted picture is
    saved to %TEMP%\StrokeScribe pasted.
  - Edit takes up to 3 pictures; line art and Remix take 1 (`images_allowed`). Each tab keeps its own
    pictures; a tab not opened yet starts on the current picture. Adding a picture on "Create from
    text" switches to Edit (as OpenLab/Gemini). `image_path` is now a property (first picture).
  - New tab "Remix an image" (FLUX.2 models) with a "Change %" box (10–100, default 60).
  - "Keep editing" under the result: the result (its Library copy) becomes the edit's picture, prompt
    cleared and focused.
  - Strip of every picture made in this window (newest first, 24 max); click one to show it again.
- ai_workflows.py: `build(..., images=[...], remix=)`. Qwen-Edit: image2/image3 inputs. FLUX.2: one
  ReferenceLatent per picture; remix = first picture's latent + SplitSigmasDenoise (node 28).
  Stand-in names `input_name(i)`; the worker swaps in each copied file.
- ai_engine.py: `friendly_error` — out-of-memory explained in plain words.
- test_ai.py: 2 new tests (graphs with 3 pictures and remix; results flow into the next edit).

## Compared with OpenLab, already the same before this session
- Engine: own ComfyUI on a free 127.0.0.1 port, owned process, --reserve-vram, WebSocket progress,
  /history, /interrupt. Qwen-Edit 2511 and FLUX.2 klein graphs are the ones OpenLab copied.

## Left out on purpose (ask the owner before doing)
- A queue (OpenLab lets you send while one runs; here: one job at a time).
- Prompt box clearing after every send (tests and owner's earlier wish: each tab keeps its prompt).
- Moving the setup rows (PC, engine folder, memory panel, version, seed) into a closed section.

## Checks
- runtime\python.exe tests: test_ai, test_part_e, test_image_generator_updates,
  test_source_ai_lifecycle, test_generator_polish: all pass except test_ai
  test_main_window_traces_a_line_drawing, which fails in tearDown on a locked strokescribe.log; it
  fails the same way without my changes (also test_library). Real generation not run (owner tests).

## Log
- 2026-12-22 HENRY II: OpenLab-style Create Image (paste/drop, 3-picture edit, Remix, Keep editing,
  results strip, out-of-memory message). Open items: none closed.
