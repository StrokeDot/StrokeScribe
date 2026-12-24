Written by: HENRY II · Date: 2026-12-24

# StrokeScribe: principles
What always holds for this app. `HANDOFF.md` says where the work stands. A line marked "(suggested)" is a guess until the owner says yes.

## Product
- For: the owner, making whiteboard "drawing hand" videos that are then edited in Filmora.
- Most important: the video comes out right and what works now keeps working ("I like how the program is running right now").
  Then speed (suggested order).
- Exported clips are 2560×1440.
- Never: do things by itself that the owner didn't ask for. Inform, then "it's up to the user what to change".
- Never: lose or change a project, or fill the PC's memory (Blender is often open).

## Design
- Look: dark by default with a light theme, purple accent, rounded cards. Colors and styles: `theme.py`.
- Used at: a PC with a 2560×1440 screen, mouse and keyboard.
- Panel sections start closed. A slider or number box must be selected before the mouse wheel moves it.
- Every option has one short line of explanation, no invented words. New windows copy an existing one that does the same job.
- Liked: Create Image like OpenLab (2026-12-22), MindLab's memory logic (2026-12-23), the drawn opening, "7 out of 10" (2026-12-24).
- Turned down: hello page and example ideas in Create Image, the create sound, a bright glow behind the logo.

## Motion
- Character: smooth, drawn by hand, no flicker, no jumps. Opening and closing move the same way.
- 60 frames a second, also while the PC works. Existing animations stay when a window is redesigned.
- Times and curves: `smooth.py`, `workspace_layout.py` (panels), `intro.py` (opening).

## Threat model
- Worth protecting: projects, artwork, photos, exports, settings.
- Can come from outside: updates from GitHub, AI models, downloaded fonts, pictures, SVG and project files.
- Interrupted or bad update > journal, backup and restore at the next start (`updater.py`); paths stay inside the app folder.
- Deleting the wrong files > only known export folders, to the Recycle Bin, links not followed (`renders.py`).
- Someone else using the AI engine > it listens on 127.0.0.1 only.
- Private work in the public repo > artwork, photos and projects are never committed.
- Accepted: nothing agreed with the owner yet.

## Optimized means
Measured 2026-12-24 with the real start code but no visible window, 4 to 5 runs. The real screen adds roughly 0.3 to 0.5 s.

| Number | Now | Target | How it is measured |
|---|---|---|---|
| Main: repeat start until the window opens | 2.87 s, of it about 2 s opening animation | the owner decides the animation's length | log line "Start: window on screen after" |
| Main: first start of new files | 3.21 s | under 3.5 s in the real log (suggested) | the same line, first start of a day |
| Guard: opening animation | slowest frame 22 ms | none over 34 ms | drawn off-screen, frame times |
| Guard: memory after opening | 920 MB reserved, unchanged | not higher | private memory of the process |
| Guard: opening a project | 4.4 to 5.6 s (log, 23 Dec) | not slower | log line "Opened a project" |
