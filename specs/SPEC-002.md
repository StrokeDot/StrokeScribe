Written by: HENRY II · Date: 2026-12-12
Updated by: HENRY II · Date: 2026-12-12 · What changed: every video has the project's resolution, not 4K; the hand is drawn smaller in its own

# SPEC-002: Export separately (each element and the whole hand as its own video)
Date: 2026-12-12 · Written by: HENRY II · Status: agreed

## What
**Export separately…** makes one video for each element that is seen in the exported part, one for
the hand, and one for texts and stickers if there are any. All have a transparent background, the
same length and the resolution of the video (2560 × 1440), because in Filmora clips of another
resolution made its export crash sometimes. The hand is drawn at two thirds of its size in its video:
the room around it holds its whole sleeve. In Filmora: the hand at 150%, the others at 100%.

## Why
"If I have to change the size of the hand, of the image, of the book or whatever [in Filmora], it will
require me to minimize it, and the hand now get a sleeve cut because it was exported in a different
dimension." "It's tailor-made for my needs."

## Done when
- [ ] Right-click a range or an element, or the Export panel: Export separately… opens a small window.
- [ ] The window shows resolution, frame rate, format, the size of the videos and the list of videos;
      they can be changed there (each video can be unticked).
- [ ] The normal range export shows the same settings first.
- [ ] Book + drawing + hand stacked (drawing on Multiply when the app blends it so) look like the video.
- [ ] The hand goes on past the edge of the normal video picture.

## Not doing
- More room for the sleeve (its end shows when everything is below about two thirds of the normal size).
- MP4 (it has no transparency).
- A single element's normal export keeps its way (no settings window).

## How it is built
- One pass of the timeline export per video (export_timeline, piece=…), so it uses the same drawing code.
- Sounds go with the hand video (or the first one when there is no hand video).

## Answers to my questions ("Yes, all four")
- Q1: what is a separate video? → one per element in the part, one for the hand, one for texts / stickers.
- Q2: size? → first 4K for all; changed by the owner: all 2560 × 1440, the hand drawn smaller inside ("Yes, do it that way").
- Q3: where? → right-click a range or an element; also in the Export panel.
- Q4: a window with the settings first? → yes, also for the normal range export.
