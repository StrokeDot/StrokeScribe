Written by: HENRY II · Date: 2026-12-22

# HANDOFF-022
Date: 2026-12-22 · Written by: HENRY II · Previous: HANDOFF-021

## What the owner wants
- "Create a proper intro, a Scriptoria intro like when you open the app" for StrokeScribe and MotionCraft, then push.

## Current state
- Branch proto/1.0.1-exp72 pushed to origin on the owner's request (includes the commits HANDOFF-021 listed as not
  pushed). Not merged into the dev branch: that is a release and needs the owner's OK.
- Installed (this folder is the app). Owner has not seen the intro yet.

## What I did (exact files)
- intro.py (new): opening screen copied from Scriptoria's (index.html #splash): dark screen, "STROKESCRIBE" in big
  letters with a purple line, the pen logo moves left to right like a pen writing them (1 s, same easing), soft glow.
  The white square of strokescribe_icon.png is removed when drawn. Same file is in MotionCraft.
- startup.py: QApplication is made first, the intro shows, and `app`/`engine` are imported in a background thread
  while the pen writes (start took 5-10 s with nothing on screen). The window is built, shown maximized, then the
  intro fades out (0.28 s). It is closed before any start-up error message. Skipped when STROKESCRIBE_STARTUP_TEST=1.

## Checks
- Offscreen render of the intro (half way and finished): layout, glow and the white-less pen are right.
- test_update_transaction, test_win_branding, test_windows_shell: 8 failures + 1 error, the same without this change
  (test_windows_shell expects shell-open routing that is not built yet).
- Only the owner can check: the motion is smooth on the real screen, and the window appears behind it as it fades.

## Open problems
- While the window itself is being built (2-4 s) the intro stands still with the name written (Qt cannot paint then).

## Later the same day
- Owner: "The logo of StrokeScribe is not correct." The intro had cut away the logo's white tile and used the small
  256 px icon. Now it draws assets/strokescribe_logo.png (the master the top bar uses) unchanged and sharp at the
  screen's scale, and the line and glow use the app's own purple (#9A82FF, dark theme `brand`). MotionCraft unchanged.
