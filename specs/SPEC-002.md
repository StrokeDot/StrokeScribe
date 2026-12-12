Written by: HENRY II · Date: 2026-12-12

# SPEC-002: Export separately (each element and the whole hand as its own video)
Date: 2026-12-12 · Written by: HENRY II · Status: agreed

## What
**Export separately…** makes one video for each element that is seen in the exported part, one for
the hand, and one for texts and stickers if there are any. All have a transparent background, the
same length and the same size: 4K, with the normal video picture in the middle. Around it there is
room, so the hand is there with its whole sleeve, also where the video would cut it.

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
- More room than 4K (about two thirds is the smallest size before the sleeve's end shows at 2560 × 1440).
- MP4 (it has no transparency).
- A single element's normal export keeps its way (no settings window).

## How it is built
- One pass of the timeline export per video (export_timeline, piece=…), so it uses the same drawing code.
- Sounds go with the hand video (or the first one when there is no hand video).

## Answers to my questions ("Yes, all four")
- Q1: what is a separate video? → one per element in the part, one for the hand, one for texts / stickers.
- Q2: size? → the same 4K size for all, the normal picture in the middle.
- Q3: where? → right-click a range or an element; also in the Export panel.
- Q4: a window with the settings first? → yes, also for the normal range export.
