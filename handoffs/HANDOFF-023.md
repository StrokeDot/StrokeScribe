Written by: HENRY II · Date: 2026-12-22

# HANDOFF-023
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-022

## What the owner wants
- Both apps should look better. MotionCraft "is very basic" (more freedom there); StrokeScribe is "more refined
  already", so only careful polish here, no behaviour change. For StrokeScribe the owner said "base the decision on
  my history" (careful, look-only).

## Current state
- Pushed on the owner's OK: e00b496 (branch proto/1.0.1-exp72). Not merged into the dev branch (that is a release).
- Live in this folder (it is the app). Not started by me; the owner checks it with Launch.cmd.

## What I did (exact files)
- studio_workspace.py: on the timeline row, the word "Preview" now sits level with its dropdown (it sat higher):
  the label gets the dropdown's height and is centred. The footer progress bar is named `footerProgress`.
  The "Video background (…)" label on the transparent checker strip has a light rounded backing so it reads.
- theme.py: `QProgressBar#footerProgress` has a transparent track, so the empty grey bar in the bottom-right corner
  is gone while nothing runs; it still fills during export/pre-render.

## Checks
- Hidden render of the Studio (Windows platform plugin, WA_DontShowOnScreen, throwaway settings) before/after:
  all three changes show as intended, nothing else moved.
- tools/select_tests.py for the two files → 19 modules, all passed.
- Owner to check: the timeline row ("Preview" level), bottom-right corner while idle and during an export, and
  the background strip label.

## Rollback
- `git revert e00b496`.
