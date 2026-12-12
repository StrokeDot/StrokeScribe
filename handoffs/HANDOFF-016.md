Written by: HENRY II · Date: 2026-12-12

# HANDOFF-016
Date: 2026-12-12 · Written by: HENRY II · Previous: HANDOFF-015

## Current state
NOT PUSHED: c7ff43c, d2fce27, e3e9cc6, 287c9fc, 03bff1b, 75042d2, b987337, f70427d, dc48323, cd902ae, 709ecd1
(branch proto/1.0.1-exp72, local only). Installed (local_update.py). Owner has not tested cd902ae or 709ecd1 yet.

## What I did (exact files)
- ai_parts.py: found parts are kept on this PC by the picture's content (config folder ai-parts, last 40);
  load_found / keep_found. A search stops after 10 minutes with a message. No stdin for the worker.
- app.py find_ai_parts: loads kept parts first; shows the seconds; errors are shown and logged (closing
  the progress box counted as "canceled" and hid them); a changed picture says so.
  set_ai_parts(None) (Colour areas) keeps the old parts first.
- paint_mode_dialog.py: an unfinished other preview no longer blocks Pause / Play.
- test_ai_parts.py: kept parts load without a search; a failed search says so.

## Checks (copy of the owner's project)
- First search 18.8 s including the preview, the second time 1.1 s.
- Colour areas 132 parts, AI parts 164. Mid-painting up to 14% of the frame differs (blank margins included).

## Open problems
- The owner's own hang was NOT reproduced (the search worked every time here, also under StrokeScribe.exe).
  Every silent dead end found was removed; if it happens again, the message / log should say why.
- Colour areas and AI parts clearly draw in a different order (seen in frames): AI goes object by object
- See HANDOFF-010 / 011 / 015.

## Next steps (in order)
1. Owner tests AI parts. 2. On OK: push and ship per AGENTS.md.

## Key files
ai_parts.py, app.py (find_ai_parts, set_ai_parts), paint_mode_dialog.py (set_parts), painter_paint.py.
