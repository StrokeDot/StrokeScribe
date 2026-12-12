# StrokeScribe v1.0.0

**Current official release:** [StrokeScribe 1.0.0](https://github.com/StrokeDot/StrokeScribe/releases/tag/v1.0.0) — Windows installer (`StrokeScribe-Setup-1.0.0.exe`). Installed copies update in place with StrokeScribe's Update button.

**Earlier prototypes remain available:** [v0.5.2](https://github.com/StrokeDot/StrokeScribe/releases/tag/prototype-v0.5.2), [v0.5.1](https://github.com/StrokeDot/StrokeScribe/releases/tag/prototype-v0.5.1) and [v0.5.0](https://github.com/StrokeDot/StrokeScribe/releases/tag/prototype-v0.5.0).

A small local desktop tool for short SVG drawing overlays. Built from original application code with PySide6/Qt and svgelements; no proprietary software was reverse-engineered.

## The Exit settings come back when you pick how it goes out (v1.0.1-experimental.71)

- Choosing a "Goes out" mode (Fade out, Zigzag…) turned the Exit switch on but left its settings greyed out. They now become usable right away.
- The automatic checks that had been failing for a while pass again (three outdated tests updated, and a Windows crash at the end of one test run fixed).

## Extra hand seconds go to the right; the hand follows its path (v1.0.1-experimental.70)

- A sticker's hand now starts at the start of its clip: "To the drawing" seconds come first and the drawing after them, so adding seconds pushes the drawing and the way back later instead of earlier. If the hand needs more time than the clip lasts, the clip grows to the right. Stickers from older projects are adjusted when opened so they draw at exactly the same moment as before.
- Edit path in projects with elements on tracks used the first element's page, so the dots you dragged were in the wrong place and the hand went somewhere else. It now uses the sticker's own page.
- A camera step that starts while a Hand motion is still going now ends the motion's parking, so the hand goes back to its corner instead of staying below the middle.

## The wheel only changes what you clicked; "Back to its corner" says so (v1.0.1-experimental.69)

- **Rule for every slider, number box and list:** the mouse wheel changes it only after you click it. Otherwise the wheel scrolls the panel it is in (no more values changing while you scroll).
- The hand's ending **Back to its corner (and waits there)** (it was called "Stop and wait"). Under **Starts** and **Ends** a line says in plain words what the chosen option does.
- One name: **Hand way in and back…** for elements and stickers (the stickers' button said "Hand ways…"); the Stickers panel says "From where the hand is → back to its corner".
- The Stickers panel's number boxes are wide enough for their values ("100 %" was cut).

## A resting hand (v1.0.1-experimental.68)

- New **resting hand** (the button with a hand and a + at the end of the timeline's tools): your left hand, as a clip at the playhead. Pick its pose (**On top of the page** or **Holding from below**) and a photo of the hand from your computer: its white background is taken out and it is **mirrored** (a photo of a right hand becomes the left hand). The photo is kept inside the project; the next resting hand can use it again without choosing the file.
- Its **layer**: **Under the pictures** (every element and sticker covers it) or **Over the pictures**; either way **the writing hand is always on top of it**. Double-click its clip for its photo, pose, mirroring, layer and how it comes in and goes out (it slides in from the bottom). Drag it on the preview; Ctrl+T sizes and turns it.
- It is shown in the Whole video, the Board and the export (in its layer); a project with one element shows it in its preview too.

## The hand and the sticker draw together (v1.0.1-experimental.67)

- Fix: the hand's pen was up to 30–80 px away from where the Marker ellipse, Hook arrow, Double arrow, Magnifier and Clock were drawing, because the hand followed a simple outline while each of them is drawn its own way. Now the pen follows each sticker's own drawing (measured: within about 1 px of the new ink for every shape).
- Drawn by the hand, they are built the way one pen can draw them: the Double arrow one arm and its head, then the other; the Magnifier's glass drawn round from the handle; the Clock's face and rings appearing as the pen goes round, each numeral as the pen reaches it, then the minute hand and the hour hand. Without a hand they animate as before.

## A compact element strip: more room for the timeline (v1.0.1-experimental.66)

- The elements are one row of miniatures with the name beside each (their times are in the tooltip), and the buttons (+ Add element, Edit, Camera, ◀ ▶, Delete) are in one row. The strip takes about half the height it took, and that room goes to the timeline's tracks.

## The hand menus agree (v1.0.1-experimental.65)

From the menu audit (findings 2, 4, 6, 7):
- **Stickers panel → Hand** now only says what the sticker's hand does, in the Hand ways window's words (for example "From where the hand is → back to where the hand waits"). It is chosen in **Hand ways…** only, which now also has **Comes in from below** (Starts) and **Leaves below** (Ends); the two go together.
- **An element's Hand ways**: "Stays where it finished" is an **Ends** choice (it was a separate checkbox that greyed out Ends).
- **Back** no longer promises "its corner": where the way back ends is what **Ends** says, and its explanation says where the hand waits (its corner of the camera at that moment, or where a Hand motion left it).
- Hand panel: **Glide (default)**: the time for every drawing and sticker without its own time in Hand ways.
- Not done yet (finding 5): Through / Near the corner for stickers needs new movement for sticker hands.

## A new camera position brings the hand back to its corner; sticker hands follow the corner rule (v1.0.1-experimental.64)

- **A new camera position ends a Hand motion's parking.** A Hand motion that leaves the hand somewhere kept it there until the next drawing's hand came; a camera step (or any element without a hand that the camera moves to) did not end it, so every later sticker started and ended at that old spot. Now the hand glides back to its corner while the camera moves to the new position.
- **A sticker's hand that stops and waits goes back to where the hand waits when it finishes** (the corner of the camera at that moment, or where a Hand motion left it), like an element's hand. It no longer pins the waiting hand at the spot it started from (exp.51); only a **Free ending** leaves the hand where you put it.
- When no waiting hand is known, a sticker's hand uses the corner of the screen (Hand panel → Corner), not the corner of the sticker's page.
- From the menu audit (findings 1 and 3). The menu fixes come next.

## Camera steps found again in older projects, also with the picture switched on (v1.0.1-experimental.63)

- Fix to exp.62: a camera step saved before its mark was kept can have had its picture switched on again, so it was not found. It is now recognised by its own invisible placeholder drawing (nothing else is made of it); it gets its camera icon, and its picture and hand are off again.

## Camera steps stay camera steps after saving; a turning cursor (v1.0.1-experimental.62)

- Fix: a camera step lost its mark when the project was saved, so after opening it again it became an ordinary empty element (a blank picture, a "+", no camera icon). The mark is saved now, and projects saved before this fix get it back when they open (an element called "Camera" with its picture and hand off). A camera step always shows its camera icon.
- Over the round handle of the Ctrl+T box the mouse becomes a **turning arrow**, so it is clear that it turns the sticker, text or picture.

## Ctrl+T turns too, not only resizes (v1.0.1-experimental.61)

- The **Ctrl+T** box on the preview has a round handle above it: drag it to **turn** the chosen sticker, text or picture on top (Shift: steps of 15°). The box turns with it; corners still resize, inside still moves. One Ctrl+Z undoes a turn.
- Texts and pictures on top can now be turned (stickers already could). An element's own picture still only resizes.

## Stickers in their own window: move, turn, size, colour and shadow (v1.0.1-experimental.60)

- **Double-click a sticker** (or Stickers panel → **Window…**) to open it in its own window: the video at that moment around it (the elements, the other stickers and texts), with the sticker drawn on top exactly as in the video. Drag it to move it, drag a corner or use the mouse wheel to make it bigger or smaller, drag the round handle to **turn** it (Shift: steps of 15°; also buttons for 15° and 90°). A Moment slider shows another moment of its clip. Apply keeps the changes (one Ctrl+Z undoes them), Cancel leaves it as it was.
- **Shadow** for stickers: colour, strength, softness, distance and direction (in the window); the Stickers panel has a Shadow switch. Shadows are in the preview, the export and Set camera.

## Placing a camera: see everything around it (v1.0.1-experimental.59)

- **Set camera** shows the stickers, texts and pictures on top too (as they are at that moment), not only the elements, so a camera can be placed knowing where everything is.
- **Advanced edit on a camera step** shows the whole video where the camera has arrived (every element and sticker around it), opens on the Camera tab, and has no resize box or hand buttons (a camera has no picture). **Restore picture** is greyed out for camera steps.

## A click on the ruler keeps what is chosen (v1.0.1-experimental.58)

- Fix: while changing a sticker's settings, a click on the timeline's ruler (to move the playhead) let go of the sticker, and the element at that time (for example a camera step) looked chosen instead. The ruler now only moves the playhead: a chosen sticker, text, picture or camera clip stays chosen. A click on an empty spot of the tracks still lets go, as before.

## Ctrl+C / Ctrl+V everywhere; a new element goes at the playhead (v1.0.1-experimental.57)

- **Ctrl+C / Ctrl+V** (also Edit → Copy / Paste) copy what is chosen, in This element, Whole video and Board: an element, a text / picture / sticker / eraser on top, a camera clip or Hand motion, or lines of the element (when the line list or the preview has the keyboard; in Advanced edit too). A paste goes at the playhead; an element is pasted where a new element goes. Text fields and number boxes keep their own copy and paste. Ctrl+Z takes a paste out.
- **A new element goes where the playhead is**: after the element under the playhead (in empty time after it, it starts at the playhead). The Add… tile no longer jumps to the last element. The menu still offers **At the end (after element N)**.

## Restore camera in the Camera tab, and it now really shows the page (v1.0.1-experimental.56)

- The **Camera** tab (side panel and Advanced edit) starts with **Set camera…**, **Restore camera** and **Restore picture**; the last two act straight away.
- Fix: an element on the same page as one with a close camera keeps that camera when it has none of its own (so adding a text does not pull the camera back). Restore camera used to clear the element's camera, so the preview kept the close camera of the element before while the Set camera window showed the whole page. Restore camera (in the tab or the window) now gives the element the whole page as its own camera, exactly what the window shows. Elements you never touched work as before.
- The Set camera window opens on the camera the preview really uses.

## Restore camera; camera steps look and work like a camera (v1.0.1-experimental.55)

- Set camera (double-click an element's camera, like VideoScribe):
  - **Restore camera** puts the camera back to its default: the element where its picture is. It was "The whole page".
  - **Restore picture** puts the element's picture back where it was first, at its first size.
- A **Camera position** step:
  - Shows a camera in the element list (no picture, no "picture off" look, and its picture can't be switched on).
  - Its window shows the whole board with all your elements, and the camera starts where it was (the element before), so you just move it anywhere. There's no picture to move. Restore camera puts it back where the camera was.

## Camera positions as elements; Stickers panel fixed (v1.0.1-experimental.54)

- **+ Add element → Camera position…**: a step in the element list (shown as "Camera") with no picture and no hand. The camera travels to it like it does to a new element's page and stays for its length (stretch it on the timeline like any element). Set camera opens right away, so you can put the camera anywhere on the board, whether anything is there or not.
- **Match camera of** (in Set camera) now lists the stickers too, so a camera can frame a sticker.
- Stickers panel: the new stickers' tiles are drawn at their normal weight (the hook arrow and double arrow were blobs). Tiles show their finished sticker; the tile under the mouse plays its animation at 60 fps (no empty tiles).

## Better-looking stickers (v1.0.1-experimental.53)

- **Hook arrow** redrawn: one solid crescent, needle-sharp at the tail and full-bodied near the head, with a thick round-ended chevron for its head.
- **Marker ellipse**: a real marker or chalk texture. Grainy (light and dark specks), lumpy edges, a lighter top edge, a darker underside and a soft shadow. Each pass of the marker is its own strand, so the second loop crosses the first. It's drawn at the size it's shown, so it stays sharp in the export.
- **Clock**: big thin Roman numerals, a "railway track" ring, an ornate hour hand, a minute hand with a teardrop, a thin ticking second hand, and a rim.
- **Double arrow**: thick bars with square ends and crisp heads. **Magnifier**: a heavier ring than its handle.

## Five new stickers, an Ending that undoes them, 60 fps tiles (v1.0.1-experimental.52)

- New stickers (our own drawings), each built in stages:
  - **Marker ellipse**: a marker loop that overshoots.
  - **Magnifier**: a dot, then the handle, then the glass grows.
  - **Clock**: pops into a disc, then rings, numerals and hands; the hands keep turning.
  - **Double arrow**: grows out from the middle, then its heads.
  - **Hook arrow**: a tapered curve from the tail, then its head.
- New **Ending** setting for every sticker: *Reverse of how it appeared* (at the end of its clip it undoes itself, the same build backwards, over its draw time) or *None*. The new stickers start with Reverse; the older ones keep their behaviour unless you change it.
- The Stickers panel's tiles play their animation (build, hold, ending) at 60 frames a second while the panel is open. Exports use your export frame rate (60 fps).

## After a sticker, the hand stays where it ended (v1.0.1-experimental.51)

- When a sticker's hand finishes (the end of its yellow bar on the Hand row), the waiting hand now stays exactly where that hand ended: the point its hand is painted at, through the sticker's own page. The next Hand motion starts there (its green dot). Before, the waiting hand could jump back to an earlier spot (for example, where a Hand motion had left it) when the sticker's hand came from its corner, or when the sticker's page wasn't the element's page.
- This holds for every sticker drawn by the hand, with any ending ("Comes in and leaves" excepted, which leaves the picture).

## The Hand motion's green dot drags (v1.0.1-experimental.50)

- In the Hand motion window, the green dot can now be dragged with the mouse (Free beginning, or when a Free ending or a Hand motion put the hand there). The window used to grab only the purple points. Its points stay where they are when the green dot moves.

## The Hand motion's green dot, explained (v1.0.1-experimental.49)

- The Hand motion window says where its green dot comes from, for example "where the hand ended after the sticker Circle (Free ending)" or "where a Hand motion left the hand". When a Free ending or a Hand motion put the hand there, you can drag the dot to move that spot; nothing jumps.
- New **Starts from** row, as in the other Hand windows: *Where the hand is* (the usual) or *Free beginning* (drag the green dot). The time row is now called **Starts at**.
- **At the end**: *Goes back to where it started* (it was "Goes back to its corner"): the hand returns to the green dot. With nothing before it, that's the same spot as before.

## A Hand motion over a way back works as before (v1.0.1-experimental.48)

- Back to the way it worked before experimental.46. The way back follows its own path until the Hand motion starts. From then on the hand heads for where the Hand motion is, following the new path, and when the way back is over the waiting hand carries on along the Hand motion from the same spot. Experimental.46 made the hand stand still at the end of the drawing and then jump; that's removed.
- A sticker drawn by the hand waits for the drawing hand as it did before experimental.46. Its Hand row bar can still be dragged.
- A new test keeps this handover from changing again.

## Hand motions and stickers stay where you put them (v1.0.1-experimental.47)

- Nothing is pushed any more (that came in experimental.43). A Hand motion stays where you put it, also over the hands' lines as before, and moving it never moves anything else. Stickers aren't pushed by Hand motions either.
- Where a Hand motion or a sticker's hand starts during a drawing's way back, it still takes the hand over from where the drawing finished.
- A sticker drawn by the hand only waits for a drawing in progress (the rule from experimental.29), not for a way back.
- A sticker's bar on the Hand row can now be dragged: it moves the sticker, like dragging the sticker's own clip.
- **+ Hand motion** goes exactly at the playhead again.

## A Hand motion overrules a way back; shape and speed for Hand motions (v1.0.1-experimental.46)

- A Hand motion (or a sticker's hand) can now start during a drawing's way back. The way back is dropped: the hand waits where the drawing finished, and the Hand motion or sticker takes it from there, so there's no jump. You can drag them right up to the drawing before, with no gap. The element keeps its length, so nothing else moves. Drawings and ways in still come first.
- Adding a Hand motion while the playhead is in a drawing: it starts when the drawing ends (not after the way back).
- The Hand motion window's **How it moves** now has two boxes, like the drawing's hand. Shape: *Curve through the points* (as before) or *Straight from point to point*. Speed: Smooth, Steady, Quick start, Slow start or Overshoot. Any shape goes with any speed.

## The hand draws a circle to the end (v1.0.1-experimental.45)

- With **Hand: everything**, a sticker without an arrowhead (circle, hand-drawn circle, line, wavy line) used only 76% of its drawing time for its line, keeping the rest for an arrowhead that isn't there. The hand stopped before the end of the circle and stood still. Now the line takes the whole time. Arrows are unchanged: line first, then the two strokes of the head.

## Starts and Ends: the same choices for every hand (v1.0.1-experimental.44)

- The Hand window (for a drawing's hand and for a sticker's hand) has two new rows:
  - **Starts**: *Where the hand is* (from its last spot, the usual) or *Free beginning* (Edit path: drag the green dot). The hand waits there before (the way back before it ends there), so it never jumps.
  - **Ends** (it was "At the corner"): *Stop and wait*, *Through the corner* and *Near the corner* (drawings), or *Free ending* (Edit path: drag the red dot).
- Stickers drawn by the hand now have a Free ending too. Their red dot can be dragged in Edit path and in Hand paths. The hand stays there, and the next hand, sticker or Hand motion starts from there, in the preview and in the export.

## One hand, one thing at a time (v1.0.1-experimental.43)

- The writing hand is one hand. Hand motions and stickers drawn by the hand now wait until it's free, so they never overlap an element's hand (way in, drawing, way back) or each other. The elements stay where they are; anything overlapping moves to just after, and the status bar says what moved.
- Adding a Hand motion: at the playhead if the hand is free there, otherwise as soon as it's free. In a short gap it's made shorter to fit, instead of being pushed far away.
- A sticker's hand now starts from where the hand really is (its corner, a Free ending, or where a Hand motion left it), and goes back there when done. It no longer jumps from a fixed corner.
- When that spot is outside the picture, the sticker's hand comes in from just below the middle, and you can drag its green dot (in its Edit path and in Hand paths) to choose where it comes from.

## Less memory (v1.0.1-experimental.42)

- Ready preview frames are now kept compressed in memory: about 66 KB each instead of 2 MB. They use the same JPEG quality the disk copies already use, and lossless compression for frames with transparency. The last few frames used stay uncompressed, so scrubbing is still instant, and playing from compressed frames takes about 4 ms per frame.
- The memory limit for frames is now a sixteenth of the computer's memory, 256 MB to 1 GB. It used to be a sixth, up to 4 GB. Compressed, 1 GB still holds about 8 minutes of frames.
- Undo no longer keeps a new copy of the element being edited when it hasn't changed. With a traced drawing, 30 undo steps went from about 260 MB to about 18 MB.
- Measured with a 4-element project after pre-rendering: 1.5 GB before, 0.5 GB now.

## Hand paths: every hand way in one place (v1.0.1-experimental.41)

- **Hand paths** (the hand button at the top of the timeline, or **Hand paths…** in the Hand panel) now lists every hand way of the video in time order: each element's way to the drawing and back, the sticker hands, and the Hand motions.
- A strip at the top shows them all on one line per hand. Purple is a drawing, orange a sticker, teal a Hand motion. Click a bar to choose that way; there will be a separate line for the left hand when it comes.
- On the chosen way, drag the purple keyframes. You can also drag the green dot (where the hand comes from) and the red dot (Free ending), with the same rules as Edit path, so nothing jumps. A line above says where the dot comes from.
- **Edit this one…** keeps your changes and opens that way's own window (for a Hand motion, its Hand motion window).

## A hand from outside the picture comes in from below the middle (v1.0.1-experimental.40)

- **Edit path** always zooms out far enough to show every dot: the green start, the red end, and every keyframe, even far outside the video.
- General rule: when the hand's spot is outside the picture (for example, a Hand motion left it there), the hand comes in from just below the middle of the bottom edge and goes back there. It no longer flies in from far away, which made it look too fast.
- In that case you can drag the green dot to choose where the hand comes from. That spot is kept for this element.

## The green dot is where the hand really is, and you can move it (v1.0.1-experimental.39)

- In **Edit path** for the way in (**To the drawing**), the green dot is where the hand actually is when it starts: its corner, where the element before ended (Free ending), or where a Hand motion left it.
- A line above the picture tells you which one it is.
- When the hand was left there by a **Free ending** or by a **Hand motion that stays**, drag the green dot to move that spot. The earlier way back (or the Hand motion's last point) changes with it, so the hand never jumps. Your keyframes stay where you put them.
- When it comes from its corner, or from where a drawing finished, the dot can't be moved. The note tells you how to start somewhere else.

## Free ending: the hand lands where you put it (v1.0.1-experimental.38)

- Hand window, **At the corner**: new choice **Free ending: where you put it**. Click **Edit path** for the way back and drag the red dot to where the hand should end; the keyframes in between stay where you put them.
- The hand lands there and stays there (it doesn't go back to the corner). The next element's hand starts from that spot, and a Hand motion added later starts from it too.
- **Hand motion** goes at the playhead. With the playhead at the very end it now ends at the end of the video (it used to jump to 0). Its button text and message are shorter.

## Hand ways: shape and speed combine (v1.0.1-experimental.37)

- **How** is now two choices side by side, for each way of a hand (elements and stickers):
  **Shape** (Straight, Curve, Swoop, Circle) and **Speed** (Smooth, Steady, Quick start, Slow
  start, Overshoot), in any combination, e.g. a Curve with a Quick start. Saved projects keep their
  ways exactly as they were.

## Undo keeps the playhead; sticker path dots in the right place (v1.0.1-experimental.36)

- **Undo / redo no longer move the playhead** back (to the element's start): it stays where it
  was, like Filmora.
- **A sticker's Edit path** shows the video at the moment its line starts (or ends, for the way
  back), the sticker whole and no hand on it, and its dots go through the camera there: the red dot
  is where the hand really starts drawing (before, they were worked out without the camera).
- **No slowing down at the line**, even when the drawing is much faster than the hand's way (the
  way's speed was capped).

## The sticker hand: one movement (v1.0.1-experimental.35)

- The hand stopped where the line began (and where it ended): its way in slowed down to rest on
  the line's start, and the drawing started from rest too. Now, with How: Smooth, the hand leaves
  its corner, reaches the line at the speed it draws, draws at a steady pace and leaves at that
  speed, slowing only as it gets back: one movement. Other How choices keep their own timing.

## Fixed: a sticker drawn by the hand would not move (v1.0.1-experimental.34)

- A sticker drawn by the hand waits for the drawing hand: it was put 0.5 s after that hand,
  whatever its own way in. With a longer way in (e.g. 1.5 s) its hand still overlapped, so every
  small drag came back to the same spot. It now waits by its own way-in time, and any place after
  the other hand is kept as you put it.

## Clips snap and line up, like Filmora (v1.0.1-experimental.33)

- **Snapping:** a text or sticker dragged on the Whole video timeline (moved, or its start / end
  dragged) snaps to the playhead and to the starts and ends of the other clips: elements, texts,
  stickers and camera clips. A green line shows where. Elements now snap to texts, stickers and
  camera clips too.
- **Right-click → Line up with:** on an element, text or sticker: the playhead, or any other clip
  (the nearest first), to **Start together**, **Start when it ends** or **End together**.

## One Hand window for elements and stickers; chosen sticker hand bar (v1.0.1-experimental.32)

- A sticker's Hand window is now the same window as an element's (built by the same code, the
  same size and rows); the element's window adds its At the corner and When it finishes.
- Clicking a sticker's bar on the Hand row chooses it with a white edge, like an element's bar
  (and chooses that sticker, so its settings show in the Stickers panel).

## Sticker hand ways, like an element's (v1.0.1-experimental.31)

- A sticker drawn by the hand has its own **Hand** settings, like an element's: **To the drawing**
  and **Back** (how long each way takes), **How** (Smooth, Steady, Quick start, Slow start,
  Overshoot, Curve, Swoop, Circle), **Turn** and its own **Path** (keyframes on the video).
  Double-click its bar on the Hand row, or **Hand ways…** in the Stickers panel. Longer ways make
  its bar on the Hand row longer, and it still waits for the drawing hand.

## Sticker hand: normal size, and on the Hand row (v1.0.1-experimental.30)

- **The hand drawing a sticker was far too big:** it was drawn on the page with the sticker, so
  the camera zoomed it too. Now the sticker is on its page (the camera zooms it) and its hand is on
  the screen at the elements' hand size, its pen tip on the line.
- **The Hand row** shows each sticker drawn by the hand like an element's: its way in (faint),
  the drawing, and its way back (faint).

## Stickers drawn by the hand (v1.0.1-experimental.29)

In the Stickers panel, a chosen sticker has two new settings:
- **Appears:** **Animated** (it draws itself; the default), **Hand: outline** (the hand draws its
  main shape: a circle, a line, an arrow's line; an arrowhead pops in after) or **Hand:
  everything** (the hand draws every stroke, the arrowhead's two strokes too). The pen tip follows
  the line exactly; the hand is the drawing hand of the Hand panel, at its size.
- **Hand:** **Rests in its corner** (it comes from the resting corner and goes back; the waiting
  hand is not in the corner meanwhile, it is this hand) or **Comes in and leaves** (in from the
  bottom, then out of the picture).

A hand draws one thing at a time: a sticker drawn by the hand waits until an element's hand has
finished (its clip moves after it). A sticker that draws itself goes anywhere. Drawing only
exports leave the hand out.

## Ctrl+T: resize on the preview (v1.0.1-experimental.28)

- **Ctrl+T** (like Photoshop's Free Transform) puts a box with corner handles on the chosen text
  or sticker, or, when none is chosen, on the element's picture (in the This element preview).
  Drag a corner to make it bigger or smaller (it keeps its proportions); drag inside to move it.
  Ctrl+T again, Enter or Esc when done. Undo works as usual.

## Drawing, Effects and Stickers panels; animated stickers (v1.0.1-experimental.27)

The right rail now has three panels where Animation was:
- **Drawing** (was Animation): Drawing, Colour & painting and Line order.
- **Effects**: Move in (how the element comes in when it is not drawn), **Goes out** (every way
  out: Fade, Blur, Wipe, Zoom, Pop, Spin, Move out to a side, Eraser; a Goes out clip right after
  the element) and **Loop**. Goes out and Loop are the same settings as in the Text panel.
- **Stickers**: arrows, circles and lines that draw themselves, like Filmora's animated stickers:
  Arrow, Curved arrow, Circle, Hand-drawn circle, Line and Wavy line. Click one to put it in the
  video at the playhead; drag it in the preview to place it. Its settings: shape, colour,
  thickness, size, height, rotation, mirrored, draw time, length and how it goes out. A sticker is
  a clip on the timeline (➚) like a text, drawn as lines at the size it is shown: sharp in a
  2560 × 1440 export, and its drawing follows the clock, so it is smooth at 60 fps.

## The range can be changed; faster WebM export, same quality (v1.0.1-experimental.26)

- **The selected range can be changed, like Filmora:** drag its handles on the ruler to make it
  start earlier or end later (they snap to element starts and ends and to the playhead), or drag
  with Shift between them to move the whole range (without Shift the ruler moves the playhead). **I** / **O** set its start / end at the playhead.
- **Faster export:** the WebM is now encoded while the frames are drawn (each frame goes
  straight to FFmpeg), instead of after all frames were saved as PNGs and read back. Same encoder
  settings and the same pixels: the video is identical. A test export took 22 s instead of 41 s;
  computers with more cores gain more. PNGs are only written when Keep PNG frames, MOV or MP4
  needs them. This applies when elements have their own place on the timeline and to Export
  Selected Clip / Range; a Background row or a solid video background export as before.

## Right-click export, like Filmora: a clip or a range (v1.0.1-experimental.25)

In the Whole video timeline, right-click an element:
- **Export Selected Clip…**: that element alone, exactly as it is in the video (its own time,
  its camera and Hand motion), from its start to its end. The other elements and the texts are
  left out.
- **Select Clip Range** (key **X**): marks the element's time as a range: a shaded band across
  the timeline, with a bar on the ruler.
- **Cancel the Selected Range** (key **Shift+X**).
- **Export Selected Range…**: the whole video, but only between the range's start and end
  (everything in it, with its sounds and voiceover cut to match). Also in the right-click menu on
  an empty part of the timeline while a range is selected.

The export uses the formats and size set in the Export tab.

## Fixed: dragging an element's end pushes the rest by exactly as much (v1.0.1-experimental.24)

- **Still overlapping, then a gap between the two hands:** a dragged clip end changes the length
  0.01 s at a time, and changes under 0.02 s were skipped (but remembered), so most of a slow drag
  pushed nothing, and dragging back and forth lost different amounts each way. Every change now
  counts: 1.4 s longer moves everything after it 1.4 s, and after any back and forth the space
  between the elements (and between one hand and the next) is exactly what it was.

## Fixed: a longer element really pushes what comes after it (v1.0.1-experimental.23)

- **exp.22 did not work in the app:** it compared lengths remembered from before the change, so it
  never saw the element get longer (the next element still overlapped). The lengths are now worked
  out fresh after each change, so making an element longer or shorter moves every later element,
  Hand motion, camera and text by the same time, on any track. Dragging them afterwards is still
  free. A test now repeats it in the real window (two tracks and a Hand motion, as in the user's
  project).

## A longer element pushes what comes after it (v1.0.1-experimental.22)

- **Fixed: making an element longer made it overlap the next one.** Once elements had their own
  place on the timeline, only the hand's way in / way back pushed the rest. Now any change to an
  element's own time does: dragging its clip edge, Duration, Stay, Colour hold, Erase, the hand's
  ways, or an undo of one of these. Everything that starts after its end moves by the same time:
  the next elements with their hand in and hand out, Hand motions, cameras, texts and the end of
  the video. A shorter element pulls them back.
- **Your placement stays free:** gaps you left keep their size, something you put to overlap it
  on another track stays put, and dragging elements works as before.

## Export an element as a picture: PNG or SVG (v1.0.1-experimental.21)

- **Export picture (PNG / SVG)…** in the Export tab saves the element you are editing as a
  finished still, with no animation, so each part can be moved on its own in Filmora.
  - **PNG** with a transparent background, at the export size. By default it keeps its place in
    the video frame, so it lines up when stacked over the video; it can also be cropped to the
    picture.
  - **SVG** stays sharp at any size. A text is saved as its letter shapes in its ink colour; a line
    drawing as its lines. A painted picture's colours are not shapes, so they come as a PNG next
    to the SVG of its lines. Effects such as shadows are only in the PNG.
- Exporting one element as a video, with or without the hand, works as before: turn off
  **Export all elements as one video** and pick Drawing and hand / Drawing only.

## Fully greyed-out switched-off sections, 2K export by default (v1.0.1-experimental.20)

- **A switched-off section looks fully grey,** as in Filmora: its labels, sliders, number boxes,
  dropdowns and colour buttons. Before, they were turned off but still looked active.
- **Fixed: a section could stay grey while its switch showed On,** or the other way round. A
  project, undo or switching elements sets the switches quietly, and the sections didn't follow.
  They match their switch again now (for example Move in, after choosing a slide-in).
- **New projects export in 2K:** 2560 × 1440, 60 frames a second, Compact WebM (VP9 + alpha) at
  quality 18. Saved projects keep their own export settings.

## Fixed: the hand froze on its way back (v1.0.1-experimental.19)

- **The hand goes back to its corner again.** In experimental.18, the Opacity speed-up kept
  finished layers but didn't compare the hand's travel moment. So on its way back to the corner,
  the hand reused one frame: it jumped back or froze. Kept layers now compare every setting of
  the frame, including the hand's travel and the moment in the video, and are used only where
  the element is drawn. Opacity and Blend are still left out, so dragging Opacity stays fast.

## Faster Opacity, greyed-out switched-off sections (v1.0.1-experimental.18)

- **Changing Opacity or Blend is much faster.** While paused, the preview rendered the element
  four times on every change: the picture and the hand, twice. Opacity and Blend only mix the
  finished picture, so the picture and hand are now kept and only mixed again. Dragging the
  Opacity slider renders nothing after the first step. Painted pictures gain the most.
- **Switched-off sections are greyed out,** as in Filmora. When a section's switch is off (Ink on
  the page, Colour, Light, Outline, Shadow, Glow, Background, the hands, Drawing, Move in), its
  settings are greyed out. Switching it on brings them back.
- **Less work on every click and mouse move.** The panel icons are drawn once and kept, and the
  Ctrl+Z / Ctrl+Y watcher, which sees every event in the program, now ignores non-key events
  straight away.

## Advanced edit: every setting of an element in one window (v1.0.1-experimental.17)

- **Double-click any part of an element on the timeline** (Draw, Paint, Hand in, Hand out, Out,
  or the element itself) and it opens in **Advanced edit**, like Filmora's advanced window. The
  small windows showed only a few settings.
- **The window holds the real preview and panels,** not copies. You get the play buttons and the
  Text (for a text), Animation, Hand, Image and Camera tabs, so every setting works exactly as it
  does outside. They go back to their places when the window closes.
- **It opens on the tab of the part you clicked:** Draw opens Text (or Image for a picture),
  Paint opens Animation at Colour & painting, Hand in and Hand out open Hand with the drawing
  hand shown, and Out opens Animation.
- **Buttons at the top** open the hand's way in and back and, for pictures, Replace drawing /
  Replace colours.
- **Apply keeps the changes; Cancel puts the element back** as it was, including a Goes out clip
  made in the window.
- **Fixed:** in the single-element view, double-clicking Hand in opened the drawing's window and
  Hand out opened nothing. The clicks landed one part to the left, because Hand in was left out.
- **Fixed:** Edit Drawing Source showed the project's name (for example a text's words) above
  another element's drawing. It now names the element being edited.

## Filmora-style text settings (v1.0.1-experimental.16)

The Text panel now has the text settings you chose from Filmora.

- **Style:** Bold, Italic and Underline buttons, alignment (left, centre, right), Letter spacing
  and Line spacing. The pen paths follow the letters, and the pen underlines each line after
  writing it.
- **Effects,** each in its own section with an on/off switch, the way Filmora does it:
  - **Fill:** opacity and blur;
  - **Outline:** colour, opacity, blur and thickness;
  - **Shadow:** colour, opacity, blur and distance;
  - **Glow:** colour, intensity and range;
  - **Background:** a box behind the text, with colour, opacity, corner radius and spread.

  The effects appear with the ink as the hand writes, and the box fades in as writing starts.
  They show the same in the preview and in the export.
- **Animation:** the hand writing the text is the way in.
  - **Out:** Fade, Blur, Wipe, Zoom, Pop, Spin, Move out, or the Eraser. With several elements,
    this is the element's Goes out clip right after it on the timeline (one per element). With
    a single element, it is the element's own way out.
  - **Loop:** Float, Pulse, Sway or Breathe. The text moves gently, round and round, while it
    stays on screen, from when its writing is finished.
- **Blur out and Wipe out** are new ways out for every element, also in the timeline's Goes
  out clips.
- **Advanced:** Letter detail and Natural handwriting moved here.
- Every text element keeps its own style, effects and Loop.
- **Fixed:** after changing a text's ink colour, the finished picture sometimes kept the old
  colour.

## Fonts shown in their own style, Recent and Favorites, refined notices (v1.0.1-experimental.15)

- **Every font in the list is shown in its own style,** as in Filmora, so you can see it while
  scrolling, without downloading it first. Google fonts come with a small picture of their name;
  Ink Free and imported fonts are drawn from their own file.
- **Recent and Favorites at the top of the list.** Recent holds the last five fonts you wrote
  with. The star next to the list adds the chosen font to Favorites, or removes it.
- **Group headings.** The groups (Handwriting, Western, Script, ...) have small headings instead
  of plain divider lines.
- **More refined notices,** like "Saved New Book". A notice is only as wide as its words, has a
  small round mark (a check when something is done, "!" for a warning) instead of a coloured
  outline, and glides up as it fades in.

## Ink Free, and stronger Natural handwriting (v1.0.1-experimental.14)

- **Ink Free is in the font list** (bottom, under a divider). It comes with Windows 10 and 11, so
  the app uses the copy already on your PC: nothing is downloaded, copied or shared. If a PC
  doesn't have it, the app says so instead of trying to download it.
- **Natural handwriting is clearly visible now.** Letters tilt and change size more, each word
  sits at its own slight height and angle, lines drift more, ink strength varies more, and the
  pause between words is longer. Text stays easy to read.

## Natural handwriting, an experiment (v1.0.1-experimental.13)

A new switch in the Text panel, **Natural handwriting (experiment)**, off by default. It makes
font lettering look more like a real hand wrote it:

- **Every letter is a little different.** Each one gets a slight tilt, size and height change, so
  repeated letters are no longer identical copies.
- **Lines drift slightly** up or down, as they do on unlined paper.
- **Uneven ink.** Each letter has its own ink strength, and the ink is a little lighter here and
  there.
- **A short pause between words** while the hand writes.

The same text and font always give the same result, so the export matches the preview. The
switch is saved with each text element. It works with fonts, not the built-in pen.

## Western fonts for the journal (v1.0.1-experimental.12)

- **A new Western group in the font list** with four 1800s-style cursive fonts, chosen for the
  Arthur Morgan journal: **Homemade Apple** (quick ink hand), **Arizonia** (big flourished
  capitals), **Niconne** (bold, easy to read over video) and **Italianno** (elegant; use a
  bigger size, it comes out small). Homemade Apple moved here from Handwriting.
- They are open fonts (OFL or Apache 2.0), downloaded with their licence when you choose them,
  like the others.

## A calmer look, without the "AI look" (v1.0.1-experimental.11)

Based on two design videos ("Claude Skills for Designers: Ban AI Slop Forever" and "UI Libraries
for Claude Code: Ban the AI Look"). Their main advice: avoid purple blocks and gradients, use one
accent only where it means something, and let the type set the hierarchy.

- **Fewer purple blocks.** The open panel in the side rails is a soft highlight with a purple
  icon, not a solid purple button. Chosen tabs work the same way.
- **Muted timeline clips.** Draw, Paint, Hold and Erase bars use calmer tones, so the picture
  stands out more than the controls around it.
- **A calmer accent.** The accent is a quieter purple, used for the main action (Export), focus,
  checked boxes, sliders and the playhead. The logo keeps its purple.
- **Clearer hierarchy.** Ordinary buttons use regular-weight text. Bold is kept for titles and
  the main action.
- **No gradient on the New project tile.** It is a plain tile, and its + turns purple on hover.

## Smoother playback, nothing running while idle (v1.0.1-experimental.10)

- **Each playback frame takes about half the time.** While playing, the preview re-read every
  setting of the app up to seven times a frame, only to find the element's length again. That was
  about a quarter of the playback time. During playback it now uses the length it already
  knows. On the sample drawing, a frame went from about 27 ms to about 12 ms.
- **The timeline's Background row draws faster.** Its transparent checker pattern was drawn as
  hundreds of little squares on every frame. Now it is one tiled fill, and it looks the same.
- **Nothing ticks while the app is idle.** The play timer woke the app 30 times a second even
  when nothing was playing. Now it runs only while playing.

## Much less disk space for the preview (v1.0.1-experimental.9)

- **Pre-rendered frames are about 17 times smaller.** They were saved as raw pixels (2 MB a
  frame), and the folder could grow to 20 GB. Now an ordinary frame is a JPEG of about 120 KB.
  It still loads in about 4 ms, fast enough to play at 30 frames a second. A frame with
  transparency is packed instead.
- **The disk limit is 2 GB instead of 20 GB.** That is still about 9 minutes of pre-rendered
  video. When the limit is reached, the oldest frames are deleted first.
- **Frames from older versions are deleted.** Each version of the app keeps its frames in its
  own folder, because frames from another version are never shown. When the app starts, it
  deletes the other versions' frames, including the large raw frames left by earlier versions.
- **Preview sound files no longer pile up.** Every change made one or two new sound files in the
  temp folder, and they were never deleted. Now only the current one is kept, and leftovers are
  removed when the app starts.

## StrokeScribe in Task Manager, not "Python" (v1.0.1-experimental.8)
- The installed app now runs as its own **StrokeScribe.exe** (a copy of the private Python's pythonw.exe carrying StrokeScribe's name, description and icon), so Task Manager, the taskbar and Windows' "open with" lists show **StrokeScribe** with its icon instead of "Python".
- New installers start it from their shortcuts. An existing installation makes it on its next start and restarts through it once: no reinstall needed.

## Sound back to your own recordings (v1.0.1-experimental.7)
- The built-in pencil/eraser sounds and the stroke-following sound engine are removed: sounds are your own recordings again, played as in 1.0.0.
- **Create a sound** (AI) is removed: no sound task in the Create window or the AI tab, and no Stable Audio model in the model list.

## A real pencil sound that follows the drawing (v1.0.1-experimental.6)
- The built-in **Pencil on paper** and **Eraser** sounds are now real recordings (CC0: "pencil_write" by NachtmahrTV, "pencil_erase" by damsur; see assets/sounds/CREDITS.md), replacing the synthesized sound.
- Every recording (built-in or your own) is cleaned of its background noise (spectral gating, rumble removed), cut into its single pencil strokes, and played stroke by stroke with the hand: each back-and-forth gets its own stroke, as loud as the hand is quick, panned with it, and silence while the pen is up.

## Fixes: painting order with Sketch edges, no lag, no card while switching (v1.0.1-experimental.5)
- The painting order no longer changes with **Sketch edges** or **Graphite on paper**: the hand's route is planned on the plain ink look; the chosen look is what is shown (switching edges or ink no longer plans the route again).
- **Follow the page fold** no longer slows the preview: only the strip around the fold is reworked (about 10 ms a frame instead of a third of a second), and the fold is found on a small copy of the page. Sketch edges are worked out on a smaller copy too.
- No "Preparing brush route" card when you change something while paused (another element, a setting, the paint mode): the route is planned in the background and the window keeps working. Only Play or a scrub before it is ready waits for it.

## The drawing embedded in the page (v1.0.1-experimental.4)
Three new choices in **Ink on the page** (existing projects look the same until you pick them):
- **Ink colour › Graphite on paper**: the drawing darkens the page like graphite instead of covering it, so the page's tone, stains and grain stay in the darks; never pure black; the paper's tooth breaks the strokes slightly.
- **Edges › Sketch edges**: the drawing ends in ragged, stroke-like edges along its own pencil marks instead of a smooth photo fade.
- **Follow the page fold**: on an open book, the drawing bends into the fold and fades in the gutter (the fold is found in the page underneath).

## Hand drawing follows the traces, smooth ending (v1.0.1-experimental.3)
- **Hand drawing** follows Painter's traces (around every shape, from the edge inwards) and zigzags across them in big, clearly visible back-and-forth strokes.
- Smooth ending: faint soft edges (a vignette) appear with the nearest stroke instead of all at once after the last one.

## More hand movement, Painter's parts, pencil first then colour (v1.0.1-experimental.2)
- **Hand drawing** moves more: short quick back-and-forth strokes (a pencil-sized stroke, each at most a few strokes wide) instead of long sweeps across a part.
- **Hand drawing** draws Painter's parts in Painter's order, with the same **Parts** choice (Colour areas or AI parts) in the Paint mode window.
- **Pencil first** (Paint panel): the element is drawn in pencil first (its gray tones, by Hand drawing or another mode you choose), then the colour is painted over it by its Paint mode, in one continuous hand movement. Off by default.

## Hand drawing with real lines, built-in pencil sound (v1.0.1-experimental.1)
- New paint mode **Hand drawing — real strokes and lines**: the hand works in back-and-forth strokes, and the picture appears as lines that follow its own pencil marks (measured from the picture), growing from where the hand is, instead of an edge uncovering it. Made for pencil drawings and sketches.
- Built-in **pencil on paper** sound (Sound tab › Use the built-in pencil sounds, or choose it per row): made from the hand's own movement, it follows the speed of every stroke and goes silent when the pen lifts. Soft brush and eraser variants. Nothing is downloaded; your recordings still work.
- A prototype on top of the official 1.0.0 release, which stays available as it was.

## StrokeScribe 1.0.0 — first official release (v1.0.0)

- The first official, non-prototype StrokeScribe: everything from the 0.5.3 experimental builds (up to experimental.249), frozen and tested on Windows and Linux.
- Hand-drawn SVG and picture animation with the drawing, painting and move-in hands; a whole-video timeline with tracks (higher tracks always above), camera clips, Hand motion and an Already there element; one drawing order by track; Hand in / Hand out on the Hand row.
- Tidier interface: short labels with "?" help, one calm look, small fading notices, Ctrl+K to find any command, one "+ Add element" menu, panels that follow the selected element, Delete to remove an element (Ctrl+Z brings it back).
- Kept safe as the GitHub release **v1.0.0** with its tested installer; new prototypes (1.0.1-experimental.N) are built on top of it.

## Hand controls and preview responsiveness (v0.5.3-experimental.203)

- **Hand and Appearance controls:** numeric values and spinner arrows have more room, while narrow Transform fields retain their compact layout.
- **Hand tab:** sliders and directly editable values for drawing-hand size, pen tip X/Y, painting-hand size, move-in hand size, and move-in grip X/Y.
- **Eraser hand:** slider commits on release, reducing repeated preview processing while dragging.
- **Hand preview:** changes are grouped into fewer redraws instead of rendering on every intermediate slider value. Real-world animation responsiveness should be tested on the installed application.
- **Update in place:** use StrokeScribe's existing Update control; no separate installer is required for these source-only changes.

## Trace the order with the mouse (v0.5.3-experimental.93)

- **Line order → Trace the order**: hold the mouse down and move over the picture the way the drawing should go. Every line the cursor passes gets the next number, in that order; let go and press again anywhere to go on. Lines you never touch come after, in their present order. *Size* sets how wide an area the cursor picks up; *Turn lines to follow my path* draws a line from the end you reached first. *Start over* forgets the traced path. Works on the Painting tab too (drag over the parts in the order to paint them).
- **Fixed:** after changing the painting order (or finding AI parts), playback showed frames painted the old way while scrubbing showed the new order. Ready-made preview frames now know the painting order and the parts, so they are made again.

## Line order for drawing and painting; Move in timeline; Pre-render by the play buttons (v0.5.3-experimental.92)

- **Line order** has two tabs: **Drawing (lines)** and **Painting (parts)**. The Painting tab shows the parts Painter paints, over the colours; pick them and move them the same way, or order them automatically (big parts first, top to bottom, left to right, nearest next). Painter then paints in that order.
- Simple names (Line 1, Line 2… / Part 1, Part 2…). **Default** puts back the order it had when it came in. *Move to place* starts where the selection is, so Move never jumps to the top by surprise. Reverse, Delete, Pace and Pause for the selected lines are in the window now; the small line list in the panel is gone (one place for the order).
- **Move in**: an element that comes in with an effect has one *Move in* clip on the timeline. Moving in the whole picture has no painting or colour hold any more (only the move, then its pause); *Only the lines* is Move in + Paint.
- **Pre-render** sits next to the play buttons under the preview.

## Line order: Circle, take out of a trace, saved orders (v0.5.3-experimental.99)

- **Circle** (Line order window): draw a loop around what should come first — everything inside becomes group 1, the next loop group 2, and so on; what is not circled comes after. On the **Painting** tab a loop cuts its own part out of the picture, so only what is inside is painted together (the middle man's shoulder no longer brings the wall with it). On the **Drawing** tab a line belongs to a loop when most of it is inside. Ctrl+click in a loop removes it; *Start over* clears the loops.
- **Trace the order:** Ctrl+click a numbered line or part to take it out of the trace again.
- **Saved orders:** *Save order* keeps the current order (lines or parts, with their circles) under a name; the list switches between **Default** and your saved orders. They are saved with the project and are not lost with Ctrl+Z.

## Ink on the page, Colour and Light (v0.5.3-experimental.98)

- **Ink on the page** (Image panel, with an on/off switch): the picture becomes ink with transparency. Its own paper tone (white, grey or a whole room) becomes see-through and its lines become ink, so no square shows and the page's grain shows through the lines, on any page in StrokeScribe or in Filmora with the normal blend mode. **Edges:** *Soft edges* (the border fades) or *Oval fade* (everything around the middle fades, like an old book illustration), with *Edge fade*, *Paper removal*, *Ink strength* and *Ink colour* (dark grey like printed text, black, sepia, or the picture's own colours).
- **Colour** (Temperature, Tint, Saturation) and **Light** (Exposure, Brightness, Contrast, Highlight, Shadow, White, Black), like Filmora's panels: a switch per section and a reset button on every row.
- They apply in the preview, the pre-render and the export. Older projects look the same (all off).

## Pre-render like Filmora (v0.5.3-experimental.97)

- **Render bar over the timeline:** red where the preview is not ready yet, green where it is. Change something and only that part turns red.
- **Pre-render** opens a window like Filmora's: *Creating the preview render for smooth playback*, the frame being made (for example 268 / 1160), the estimated time left, and Cancel. Only the red parts are made; it closes by itself when everything is green.
- **The render is deleted when StrokeScribe closes**, so it takes no disk space. Tick *Keep the render after closing StrokeScribe* in the Pre-render window if you want it kept.

## Cleaner panels, Filmora-style; settings that cannot apply are greyed out (v0.5.3-experimental.96)

- **Sections that open on click.** Animation: *Drawing* (open), *Colour & painting*, *Goes out at the end* (with an on/off switch). Hand: *Drawing hand* (open), *Painting hand*, *Move-in hand*, each with an on/off switch on its header instead of a "Show while…" box. Click a header to open or close it.
- **Slimmer rail:** smaller icons and labels; the open panel has a soft highlight and an accent icon instead of a big purple block.
- **No "Program" title** over the preview.
- **Greyed out when it cannot apply** (hover to see why): with *Comes in* set to an effect, *Draw time* becomes *Move-in time*, Pen movement is greyed out, and so is painting unless only the lines move in; without colours, the painting settings; with *Goes out* Off, the out time and eraser settings.

## Undo / redo for every change (v0.5.3-experimental.95)

- **Ctrl+Y (redo) works again on Windows.** It was registered twice on the same key, so neither ran. Ctrl+Shift+Z redoes too.
- **Ctrl+Z / Ctrl+Y in a number box or a list** undo the program, not just the typing in that box (text fields such as the handwriting text keep their own typing undo).
- **Each element keeps its undo history** when you switch to another element and come back (before, switching started a new, empty history).
- **Adding, deleting and moving elements and changing a transition** can be undone, in the order the changes were made together with the settings.
- **The painting order and the AI parts** are part of undo too.
- The status line says what was undone (for example "Undone: thickness").

## Line order window; Paint mode preview pause (v0.5.3-experimental.90)

- **Line order** (Animation tab, the orange button): a big window with the drawing. Click lines to select them (click again to unselect), or drag a box around several. Selected lines are orange with their number; the others are coloured by when they are drawn (blue first, red last). Move all selected lines together: to the start, up, down, to the end or to a position. **Automatic order**: top to bottom, left to right, outlines first, nearest next (the pen travels least) or big shapes first, for all lines or only the selected ones. **Play order** shows the order line by line. Nothing changes until *Use this order* (one undo step).
- The small list's *Move up / Move down* now moves every selected line.
- **Paint mode**: no dropdown arrow (it opens the picker); the picker's preview has *Pause / Play* (or click the preview).

## Painter: real parts found by AI (v0.5.3-experimental.89)

- With **Painter** chosen, the Animation tab shows **Parts**. *Find real parts (AI)…* lets Segment Anything (Meta, Apache 2.0) find the real objects of the picture: a cushion, a speaker, the band, whatever its shading. Painter then paints them part by part. The first time it downloads the model (about 2.4 GB) into the AI engine; after that a picture takes a few seconds on the graphics card. The parts are saved with the project, so playback and export never need the AI. *Colour areas* goes back to colour parts.
- Needs the AI engine (set up once from Create image with AI).

## New paint mode: Painter (v0.5.3-experimental.88)

- **Painter — real parts, strokes follow the shape** paints the way a person would: the big parts first, then smaller parts, details last; each part is brushed around its own shape, from the edge inwards, instead of a straight back-and-forth scan. Tiny specks join the part next to them, so the hand does not hop around.
- Parts come from the picture's colour areas for now; the AI part finder (Segment Anything) comes next and will give it real objects (a cushion, the band, a speaker).
- All other paint modes are unchanged. Choose it in Paint mode (its own group in the picker).

## Paint mode picker; Right | Left under each hand (v0.5.3-experimental.87)

- **Paint mode** opens a bigger window instead of a small list: the modes in groups (Adaptive Hand Painting and Adaptive — Short up/down together; the sweeps; Brush painting at the bottom), what each one does, and a live preview of the mode on the element you are editing. The modes themselves are unchanged.
- **Hand tab:** a small *Right | Left* switch under the drawing hand and another under the painting hand (the separate "Left hand" section is gone). With *Same as drawing hand* the painting switch follows the drawing hand. Older projects keep their single setting for both hands.

## Whole video and export: colours sit on the lines again (v0.5.3-experimental.86)

- An SVG element whose colour PNG has transparent margins (the TV) looked right when editing the element but wrong in the whole video and the export: the colours were smaller and shifted against the lines. The element view cleans the colour picture and crops it to its content before fitting it to the lines; the whole video and the export used the picture uncropped. Now all three use the very same prepared picture.

## Adaptive Hand Painting paints part by part again (v0.5.3-experimental.85)

- **No more big zigzag across the whole picture.** Adaptive paints one region at a time, and for an SVG the regions are its closed shapes. Traced line drawings (for example the headset re-imported as a line SVG with its colour PNG) are mostly open lines with only the outer outline closed, so the whole picture was one region and the brush swept back and forth across all of it. Now any region bigger than 30% of the picture is split into the picture's colour areas (the same way PNG/image elements already work), so the hand paints the cushions, a speaker, the wood plate, the band… one after another.
- Drawings that already have their own closed parts, and PNG/image elements, paint exactly as before.

## Move in: only the lines, and a hand that carries the picture (v0.5.3-experimental.84)

- **Moves in** (Animation, under *Comes in*): *The whole picture* (as before), or *Only the lines, then paint the colours*. The lines come in with the effect, then the painting hand paints the colours as usual, with its brush sound.
- **Move-in hand** (Hand tab, section 3): on *Slide in from …* a hand holds the edge the picture comes from, carries it to its place, lets go and leaves the way it came. Turn it off with *Show while moving in*. The hand is a placeholder (the built-in hand) until you choose your own with *My PNG…*. Draw it coming from below (arm down); it is turned for the other sides. *Grip X / Y* says where the hand holds the picture.
- Older projects keep their slides without a hand.

## Segment pre-render; smooth Opacity and Blend (v0.5.3-experimental.83)

- **Only what you change is made again.** The preview keeps its ready-made frames per element (counted from the element's own start) and per camera move. Editing one element, or making it longer, no longer throws away the frames of the others. Before, any change discarded every ready frame of the whole video.
- **No more re-planning while playing the whole video.** The brush planner kept only 3 painting plans, so a video with more painted elements re-planned them ("Preparing scene…") again and again; it now keeps 24.
- **Pre-render** (timeline header, or View → Pre-render preview) makes every frame of the preview ready and keeps them on disk, so long videos play smoothly; click again to stop. Only changed parts need pre-rendering again.
- **Element Editor:** dragging Opacity or changing Blend mode no longer redraws the element five or six times per step (it felt stuck); the preview updates at most every 60 ms. The Image panel's Opacity, Tolerance and Edge softness sliders are throttled the same way.

## Adaptive Hand Painting restored; Hand panel rows (v0.5.3-experimental.82)

- **Adaptive Hand Painting is back to how it painted up to experimental.62.** In .63 SVG import switched to curvature-adaptive sampling (the Arthur headset went from 59,320 to 3,375 points), and Adaptive plans its brush route from those points, so the route changed. SVGs now use the original dense sampling again; only drawings that would exceed 500,000 points use the newer sampling. Verified frame by frame against .58.
- **Hand panel:** everything in the label column — Size, Built-in (Hand / Pencil / Marker), Your own (My PNG… / Library…), Show while drawing, Pen tip X/Y, Pen tip (Find / Click to set…); Paints with, Size, Show while painting; Left-handed.
- **Sound:** a red trash button removes a chosen sound.

## Image, Hand and Sound aligned like Animation (v0.5.3-experimental.81)

- **Image, Hand and Sound** use the Animation panel's layout: every label on the left in one column, every field beside it. Image: Scale, Position X, Position Y, Blend mode, Opacity and the line-art choices (Animation, Drawing style, Detail) are label-left rows. Sound: Pencil / Brush / Eraser rows with *Add sound…* and a small remove button, then Volume.

## Visible Natural pen, no clipped panels (v0.5.3-experimental.80)

- **Pen movement → Natural** is now clearly visible on every drawing: the whole drawing starts slowly, speeds up and settles at the end (on top of the gentle start and end of each line). Before, it eased only inside each line, which is invisible on line art made of thousands of tiny strokes. *Constant speed* is unchanged.
- **Auto timing** removed from the Animation panel and the Effects menu.
- **No more clipping at the scrollbar:** long file names, notes and checkbox labels can no longer push a panel wider than its column (this is what made the Image panel messy after *Apply image settings*); every panel keeps space on the right for the scrollbar.

## Panels start retracted; cleaner Hand panel (v0.5.3-experimental.79)

- Both side panels are **closed every time StrokeScribe opens**; click a rail icon to open one.
- **Hand panel:** no description text under the hand pictures; the drawing hand has its **Size (%)** right under its picture; the painting hand's **Size** shows only when it paints with a different hand (with *Same as drawing hand* it uses the drawing hand's size); section 3 is now **Left hand**.

## Text, Sound, Music, Camera on the left; Image and AI on the right (v0.5.3-experimental.78)

- **Left rail:** **Text** (handwriting and lettering), **Sound** (pencil, brush and eraser sounds), **Music** (voiceover / music track), **Camera** (camera follow).
- **Right rail:** **Image** (was Source), **AI** (new: Line art for my image, Create image from text, Edit an image, Create a sound — replaces the top-bar *Create image* button), Animation, Hand, Export.
- **Smoother closing:** a panel now keeps its layout while it slides (clipped, not re-laid out every frame), so closing is as smooth as opening.

## Panels open on click, fullscreen canvas (v0.5.3-experimental.77)

- **Panels start closed** — only the icon rails show, so the canvas is big. Click **Writing** (left) or **Source / Animation / Hand / Sound / Export** (right) and the panel **slides open toward the canvas**, pushing it over. Click the same icon again, or the panel's **✕**, and it slides shut.
- **Real icons** in the rails; the open item is highlighted. Each panel header shows its icon and a close button.
- **Fullscreen canvas:** the button at the right of the Program header, or **F11**. **Esc** (or F11) leaves it.
- **Source** shows a large preview (thumbnail, *No image loaded*, or *Handwriting element*) and a collapsible **Source settings** section with **Scale** and **Opacity sliders**.
- **Handwriting:** Letter detail slider, ink colour as swatch + hex with a picker button, and a collapsible **Fonts** section.
- Rotation, Crop / Mask, Color adjustments and the drawing-style tiles from the mockups need rendering work and will come as real features later.

## Dual-sidebar layout: Handwriting left, Source right (v0.5.3-experimental.76)

UI-only rearrangement of existing controls; the rendering engine and export output are unchanged.

- **Top bar:** the project selector and the resolution/FPS label are gone. Open, Save, Import and Batch export stay in the **File** menu; resolution and frame rate stay in **Export**. The project name remains in the window title.
- **Left — Handwriting** (icon rail: *Text*): text, lettering style/font, letter detail, ink colour, Animate lettering, font downloads/imports, and *Placement* (size and position) when a lettering element is selected. No artwork imports here.
- **Right rail — Source, Animation, Hand, Sound, Export**, one page at a time; clicking the open page's icon collapses the panel. Both sides still collapse independently and remember their width.
- **Source:** *Import SVG…* and *Import image…* (the only place for artwork imports), the selected element's card, *Transform* (size, position), *Appearance* (blend mode, opacity; paper cleanup for images), matching colours / original image, and Image to drawing (line art).
- **Element kind** (`lettering`, `svg`, `image`) is saved with each element and derived for older projects. Lettering is never shown as an imported image or given a file name; its card links back to the Handwriting panel. Blend mode for lettering stays in the Element Editor.
- **Animation:** Pen movement, Camera follow and the other drawing settings stay here; *Lines & order* moved here from the left panel.
- Checked by the Linux and Windows test suites; the real Windows look (display scaling, rail icons) still needs visual confirmation.

## Per-element appearance and paper cleanup (v0.5.3-experimental.75)

**In-app update for existing Experimental.73 installations:** Use File → Update StrokeScribe → Check for updates, then Update. This is a source-only update on the existing experimental update channel, not a Windows installer. Python requirements are unchanged. Save your project first; the transactional updater retains a rollback copy.

- **Element Editor → Appearance & Blending:** per-element Blend Mode, opacity (0–100%), optional Clean white/paper background, adjustable tolerance and edge softness.
- Blend/opacity affect only that artwork element. When multiple elements overlap, the moving drawing/painting hand is rendered as a separate normal-opacity overlay instead of sharing Multiply/Screen and other artwork modes.
- Opt-in border-connected near-white cleanup operates on a derived display image, not the original source, and does not change stroke paths or paint timing. Enclosed white areas are preserved, but very pale details connected to the outer edge can be affected if tolerance is too high.
- The Element Editor preview uses the chosen canvas backdrop for blend calculations; the main preview shows previously composed artwork. Older projects default to full opacity with cleanup OFF.
- Linux/Windows appearance and rendering checks and project-save tests were run on the candidate code. Real Windows display scaling, user artwork, and external video-editor playback still need visual confirmation.
- **Not included in this in-app source update:** the native Windows executable identity / file-association features from Experimental.74. Those require separate Windows-host deployment; this update deliberately leaves the existing executable and installation layout unchanged.

## Inspector control stability on element switches (v0.5.3-experimental.73)

Targeted repair for Inspector animation controls that could move outside the visible right panel when switching between a handwriting and image element. The shared Inspector form recalculated its width based on source-dependent settings; the Position X/Y row also demanded space for two spinboxes beside its label.

- Position X/Y now uses a full-width row with its label above both fields instead of squeezing both beside a separate label column.
- Animation form rows keep a predictable label width and no longer dynamically wrap when image-only paint options are shown or hidden.
- Existing arrows, tooltips, project settings, Hand/Sound/Export tabs, Source layouts, resizable panels and timeline remain unchanged.
- New Qt regression tests switch image/lettering Inspector settings repeatedly at 270–420px sidebar widths and desktop window sizes, checking that entire spinboxes and their increment arrows fit and receive clicks.
- Actual Windows display-scaling visual acceptance remains necessary; a passing CI suite alone does not prove the Windows layout appears perfect.

## Source panel consistency fix (v0.5.3-experimental.72)

This focused update makes the Source panel's **Image source** option use the same compact label-above-input layout as handwriting, especially when the Source sidebar is dragged narrow.

- Image source Animation / Drawing style / Detail fields are grouped with consistent spacing rather than a nested wide Qt form that could extend outside the scroll viewport and hide dropdown arrows.
- Shorten the on-screen descriptions of the long Clean background and image action buttons (their detailed tooltips and operations are preserved).
- Keep original project settings, generated artwork behavior, panel dividers, sidebar collapse, Inspector and vertical timeline.
- Add Qt tests that switch SVG/Image modes, resize the Source sidebar from 225 to 450px, verify every image control remains inside the scroll viewport, open/select each Image dropdown, and confirm settings survive mode changes.
- Windows display scaling and visual appearance still require a hands-on acceptance check.

## Critical control visibility repair (v0.5.3-experimental.71)

Targeted repair for a regression introduced in experimental.70: dropdown controls were still constructed and wired, but shared width-fitting and scroll-area changes assigned an Ignored Qt horizontal size policy to visible interactive widgets and panel content. This can collapse dropdown fields, leaving their labels visible and the row apparently empty.

- Restore appropriate Qt width hints for combo boxes, buttons, checkboxes and scroll content, with a modest minimum dropdown width.
- Use responsive form wrapping in the Inspector so normally-sized rows remain compact; preserve experimental.70 draggable/collapsible panels, independent scrolling and timeline.
- No changes to rendering, painting, AI generation, project file formats or Python requirements.
- Regression tests check actual control sizes, visibility, dropdown popup and mouse selection, as well as responsive layouts at narrow, 1920 and 2560-pixel windows.
- Visual acceptance on an actual Windows screen is still required to verify display scaling, theme, and mouse behavior.

## Responsive Studio panels (v0.5.3-experimental.70)

This update brings the tested Source / Program / Inspector layout improvements to experimental.69 installations without changing their animation, AI generation, painting, export, project data, or update dependencies.

- **Resizable Source and Inspector:** Drag the existing dividers between panels. Sidebars have bounded widths, and Program uses the remaining space.
- **Collapse / expand each sidebar:** Use the two controls in the Program header; collapsing one sidebar expands the preview while the other sidebar stays independent.
- **Remember the layout:** Source/Inspector widths and visibility are saved locally between application launches without changing project files.
- **Inspector readability:** Long labels wrap above narrow controls, dropdowns and other inputs shrink to fit, and crowded Position and Sound rows no longer require horizontal overflow.
- **Independent vertical scrolling:** Source and Inspector tabs scroll their own content, keeping the Program preview and timeline outside those scroll areas.
- Tested with targeted desktop layout regressions at 1040, 1490, 1920 and 2560-pixel window widths on Linux and Windows, plus existing regression suites. The final visual appearance at your Windows display scaling still requires an on-device check.

## AI resource awareness and diagnostics update (v0.5.3-experimental.69)

This release makes the AI resource and diagnostics improvements available as a newer update to installed experimental.68 copies. It preserves .68's drawing, painting, live blend preview, projects, models and export behavior.

- Before generation, available RAM and optional NVIDIA dedicated VRAM measurements inform an adjustable advisory warning. Choose Generate anyway or Cancel; unknown readings stay unknown and other apps are never closed.
- Generation stages distinguish startup, input preparation, model preparation, actual sampling, saving and completion/failure. Elapsed/inactivity notices never treat a long model load as a confirmed crash.
- Engine log includes captured ComfyUI output, process/start/exit diagnostics, bounded asynchronous persistent logs, Open log file and redacted Copy diagnostics.
- File → Update StrokeScribe can offer .69 to .68 installations. Save your project before updating. Installations with older, different Python requirements must use the verified full Windows installer.
- Real Qwen/FLUX GPU inference, memory-pressure responsiveness and image-quality comparison remain manual acceptance checks on a model-equipped PC.

## Adaptive vertical flicks and live blend preview (v0.5.3-experimental.68)

Experimental.68 combines the drawing/painting fixes below with AI resource awareness and diagnostics. It is available through the experimental update branch. The Windows installer is published only after the release pipeline passes its Linux/Windows checks and installation smoke test.

- **Adaptive — Short up/down strokes** now follows the original Adaptive Hand Painting region-by-region route, with rapid short vertical brush flicks along that route instead of top-to-bottom painting bands. Original Adaptive Hand Painting and other styles remain available.
- **Blend mode** now repaints the monitor as soon as you change the selector, instead of waiting for unrelated settings changes.
- Blend modes require an actual colored background or earlier artwork to show an effect. A transparent destination cannot turn white source pixels transparent. Changing modes is not equivalent to removing white paper from a PNG.
- Added tests for vertical flicks, region coverage and live Normal-vs-Multiply monitor painting. Automated tests do **not** replace checking brush appearance on your real artwork.


- **AI resource awareness:** background available RAM and NVIDIA dedicated VRAM checks, configurable advisory limits, and Generate anyway / Cancel controls. Unknown GPU measurements stay unavailable; other applications are never closed.
- **AI activity:** distinct startup, input preparation, model preparation, actual sampling, saving and completion/failure states. Loading percentages are not sampling progress. Elapsed time and inactivity notices distinguish a live engine from a confirmed exit.
- **Engine diagnostics:** captured ComfyUI output, bounded asynchronous local logs, process IDs/start/exit information, Open log file and redacted Copy diagnostics. Real Qwen/FLUX GPU responsiveness still needs testing with installed models.
- **Updating:** .66/.67 source installations use the existing update flow. Older installs with different Python requirements must use the verified full Windows installer; the updater's dependency safeguard remains intact. Existing .68 copies already contain these features and are not offered the same version number again.

## Artwork workflow review candidate (v0.5.3-experimental.64)

This branch contains a review candidate, **not an approved application update**. The official downloads and installed-app update channel are unchanged.

- **File → New Project (Ctrl+N)** explicitly starts an empty project. Save / Discard / Cancel protects unsaved work.
- File, Library and Create Image artwork share **Add to current project**, **Replace selected artwork** and **New Project** placement. Add is the first/default choice; explicit “new element” commands add without another placement prompt. A failed or cancelled import keeps existing elements.
- Generated line art retains its original image as a durable pair in the project and, when “keep imports” is enabled, in Library. Reopening or moving Library no longer depends on the external original/guide paths.
- Newly imported raster artwork defaults to **Draw, then Paint**. Choose **Drawing only** to omit painting, or keep **Paint Only**. Original-image pairing and guide alignment use the same path from each entry point.
- Supported filled SVGs retain their source and editable vector stroke order. Native SVG appearance supplies the painting phase, including black fills, compound holes and fill opacity. Uncheck “Reveal original artwork after drawing” for SVG drawing-only.
- Source SVGs keep the existing 5 MB/500,000 sampled-point limits. Native appearance surfaces are bounded to 8 million pixels and the appearance cache to 128 MiB; external resources are rejected. Original raster assets are bounded to 64 MiB each and 24 million pixels.
- Review instructions and remaining limitations: [ARTWORK_WORKFLOW_REVIEW.md](ARTWORK_WORKFLOW_REVIEW.md). Run `python render_artwork_workflow.py` to create representative alpha frames and contact sheets remotely or in a separate test installation.

## Source editors and AI memory lifecycle (v0.5.3-experimental.65)

- Painting sources can be changed repeatedly through the Inspector. Changing colors does not reset an existing drawing, project, timing, hand configuration, or other timeline elements.
- Double-click Draw or Paint on the timeline to open an editor for that source. Cancel changes nothing; successful edits remain in project history and saved/reopened projects.
- The SVG-only Brush painting choice is hidden for raster Image sources but remains available for SVG artwork.
- Create Image keeps the AI engine warm for successive generations. **Release AI memory when I close Create Image** is enabled by default and shuts down the owned background AI processes on actual dialog dismissal (not after each generation). The setting can be disabled for repeated sessions, and downloaded model weights remain on disk.
- This version preserves the experimental.64 Add/Replace/New Project workflow, AI line-art/original pairing and native SVG fills. Real model-equipped Windows RAM/VRAM behavior still needs a user-machine smoke test.

## Adaptive SVG vector import (v0.5.3-experimental.63)

- Complex original SVGs import with curvature-aware vector sampling; long straight lines use their exact endpoints. The existing 500,000-point safety limit remains in effect but unnecessary over-sampling no longer consumes it.
- Stroke order, SVG source coordinates, animation and export continue as vector-based workflows—no forced PNG conversion.
- **Historical .63 limit:** Filled SVG shapes drew as outlines. The .64 review candidate above adds native appearance painting for supported filled SVGs; advanced SVG effects still need visual review.
- Save work before updating with File → Update StrokeScribe. Existing project, model and library files are not rewritten by the SVG sampler.

## Functional model updates (v0.5.3-experimental.61)

- Create Image → Check for updates now reads installed image-model weights from the configured AI folder and compares their SHA-256 to trusted publisher metadata.
- Each model appears once. Update verifies the downloaded file before swapping it into use; the previous weights are retained as a .previous backup.
- Install/Repair use the existing engine/model download worker and license controls.
- Unknown or unavailable publisher revisions are never advertised as verified updates. A changed official checksum may not mean a newer model.
- Application updates still use File → Update StrokeScribe; this is a separate image-model feature.

## Smoother image workflow and save-before-update (v0.5.3-experimental.62)

- The model-updates drawer slides open and closed; X and Escape close it smoothly.
- Failed checks say “Couldn’t check for updates”; they never mean “no updates available”.
- Uninstalled models are clearly optional, with download sizes and no required-upgrade implication.
- The result well has an illustrated empty state. Waiting motion is refreshed smoothly, reported progress eases toward the real value, and completed images fade in using elapsed time.
- Unsaved projects offer Save and update / Update without saving / Cancel before app installation through the dialog or banner. Cancelling or failing to save blocks installation. The restart safety check remains.
- Live model verification from .61 is preserved. No animation, inference, export or dependency changes.
- Update via File → Update StrokeScribe… then restart.

## Image Generator Updates drawer (v0.5.3-experimental.60)

- Create Image or Sound (AI) now has a standalone Check for updates button and a right-side Image Generator Updates drawer.
- The drawer shows example installed models, available updates, compatible models, expandable details and model discovery.
- Manage models beside the Model dropdown opens the actual model list and existing version, license and download controls.
- Opening or closing the drawer preserves prompts, seeds, model selection and results. Previews resize with the available space.
- Escape closes the drawer first; the window close button closes the entire dialog.
- Update/Install buttons inside the new drawer are demonstration actions only. Live model-update checking and downloads are not connected.
- This experimental app update retains the tested safety/refactor baseline used for the .59 review build. Python dependencies are unchanged.
- Use File → Update StrokeScribe… for application updates. The image-generator drawer is a separate feature.

## Run on this computer

Run **Setup.cmd** once in the extracted release folder, then double-click **Launch.cmd**. The local `.venv` directory stores this prototype's dependencies. A sample drawing loads automatically. Click **Play / pause** or **Restart**.

## Set up on another Windows computer

1. Extract the project ZIP into a normal writable folder.
2. Install 64-bit Python 3.12 or newer from https://www.python.org/downloads/windows/ . Include the Python launcher. Windows Python 3.14 and Linux Python 3.12 were also exercised in automated tests.
3. Double-click **Setup.cmd**. It creates a local virtual environment and installs the pinned dependencies from PyPI. Internet is needed for this step.
4. Double-click **Launch.cmd**. Rendering and exports run locally and require no account or network service.
5. Optional MOV export: install an FFmpeg build containing `prores_ks`, following https://ffmpeg.org/download.html , and put its `bin` folder on PATH. Restart the app afterward. PNG export does not need FFmpeg.

No standalone EXE or installer is supplied. The source project and launcher are runnable after setup.

## Make an overlay

1. Import a plain SVG, or use the included house-and-sun sample. Artwork is automatically fitted and centered; the original SVG page margins are not retained.
2. Select strokes in the left list and use Move up / Move down. Separate SVG subpaths become separate strokes, preventing lines across pen lifts.
3. Set duration, speed, and thickness. Actual duration is base duration divided by speed. Time per stroke is proportional to its length; pen lifts are instantaneous.
4. Play or scrub the slider. The checkerboard indicates transparency and is never exported.
5. Optionally load your own transparent hand PNG. Set the pen tip X and Y fractions to the pen contact point inside that PNG. Example: a tip at pixel (100, 150) in a 500×600 PNG has X=0.20 and Y=0.25. Adjust hand width, or uncheck Show hand.
6. Choose resolution and frame rate. Export creates a new timestamped folder with numbered RGBA PNGs and a sequence.json file. It does not overwrite an earlier export.
7. Check the MOV option to additionally encode ProRes 4444 after the PNGs are written. The PNG sequence remains available if MOV encoding fails.

The first frame is empty and transparent. The last frame is the complete drawing. There is no extra hold at the end. Extend/freeze the final frame in your editor if desired. The hand disappears at completion. Export includes round(duration × fps) frames, with at least two frames; very short durations are quantized to this frame count.

## Text and hand limitations

- Create lettering replaces the current drawing. It uses an original, simple slanted single-line print alphabet. Lowercase becomes uppercase. This is not cursive, a font selector, or a reconstruction of a person's handwriting.
- Supported characters: A–Z, digits, spaces, line breaks, and basic punctuation. Unsupported characters are reported and skipped. Text is limited to 500 characters.
- Hand PNGs follow the active stroke with a fixed orientation. No animated hand sprites, wrist rotation, or interpolated travel between strokes. The test uses a synthetic overlay; no realistic hand asset is bundled.
- One drawing at a time. No project save/load, undo, multi-layer composition, audio, or video editing.

## SVG support and limits

Paths, straight segments, cubic/quadratic curves, arcs, and basic shapes are handled by svgelements, including ordinary group transforms. Curves are sampled densely and animated by accumulated geometric distance. This is path-following animation, not a screen-direction wipe. Sampling is an approximation, not an analytic partial Bézier renderer.

For best results, use plain SVGs with single-line strokes. Filled shapes are traced around their outlines rather than filled in. A bitmap converted to filled vector silhouettes will not automatically become natural pen strokes. SVG text should be converted to paths first (but font outlines will still be outlines). Embedded bitmaps are not traced by this app.

Complex CSS, gradients, masks, clipping, filters, nested SVG viewports, and opacity compositing are unsupported. Import warnings cover common unsupported elements, but this is not a complete SVG conformance checker. Stroke caps and joins use round styling. Imported dash patterns are not preserved. Artwork is fitted to a fixed safe area; extreme thickness and oversized hands may reach the frame edges. Large/complex SVG imports may take time on the UI thread.

## Performance

CPU preview and export use Qt's raster painter. Preview is rendered at 960 pixels wide and scaled to the window. Output is rendered at the chosen full resolution: 1920×1080, 2048×1080, or 2560×1440. No explicit GPU preview backend is implemented. Export runs in a worker thread. Cancel stops after the current PNG; already-written frames remain. Once FFmpeg encoding begins, cancellation waits for encoding to finish.

## Filmora 14

The sample ProRes MOV has been encoded and decoded with FFmpeg and its transparency verified. Import/alpha interpretation inside Filmora 14 has **not** been tested. Try `test-output/sample-1080p/animation_prores4444.mov` above a colored/video clip in Filmora and check that the background disappears. If Filmora rejects it or interprets it as opaque, keep the PNG sequence as the verified lossless source. Do not assume every editor imports PNG sequences or ProRes alpha identically.

## Tests and evidence

From a terminal in this folder after Setup.cmd:

```
.venv\Scripts\python.exe test_prototype.py
.venv\Scripts\python.exe verify_delivery.py
```

On the original computer use `..\.venv\Scripts\python.exe` instead. The verification script creates `test-output/sample-1080p` and deliberately refuses to overwrite it. Move that output aside before repeating verification.

Five automated tests cover reverse-direction geometry, transformed strokes and pen lifts, growing coverage and alpha, text/hand rendering, export sizes/cancellation/overwrite protection, and UI playback/scrubbing/reordering. The app window was also launched on Windows.

The delivery includes a 48-frame 1920×1080, 24 fps sample, a ProRes 4444 MOV, representative 2048×1080 and 2560×1440 images, a UI screenshot, a contact sheet, and machine-readable verification.json. Full-HD PNG rendering took about 2.32 seconds for the test drawing on this machine; that is a sample measurement, not a guarantee for other artwork.

## Open-source components

- PySide6 / Qt 6.10.2: https://doc.qt.io/qtforpython-6/ — LGPLv3/GPL/commercial licensing as applicable. Installed package includes upstream licensing information. No Qt binaries are redistributed in the source ZIP.
- svgelements 1.9.6: https://github.com/meerk40t/svgelements — MIT.
- Pillow 12.1.0: https://python-pillow.github.io/ — HPND; used for verification.
- FFmpeg: https://ffmpeg.org/ — optional separate installation; licensing depends on build.

The original application code and sample SVG are provided under the MIT license in LICENSE. Review dependency license obligations before redistributing a packaged executable.

## Branding

The `assets/strokescribe_icon.png` file is the StrokeScribe S/pen-nib logo with a transparent background. The Windows application uses it for its window/taskbar icon and displays it in the header of the running interface. This asset ships with the source and is loaded relative to `app.py`, so it works from either Windows launcher and from any working directory. The `.cmd` launcher file itself keeps the default Windows command-script icon; a packaged `.exe` can receive its own embedded `.ico` later.

## Final Artwork Reveal (new optional feature)

To preserve the full colors of a detailed PNG without degrading them through SVG tracing:

1. Import a **drawable stroke SVG** with **Import SVG…**. The SVG controls the hand's drawing movement, not the final colors.
2. In the left panel, click **Load original colored PNG…**. Choose the high-quality **transparent PNG** used to make the SVG.
3. Keep **Reveal PNG after drawing** enabled. Set the **Color crossfade** and **Final image hold** durations as desired (defaults: 0.4 and 0.6 seconds).
4. Press **Restart** to preview the SVG strokes, then the transition to the original PNG. Scrub through the entire timeline.
5. Export the usual alpha PNG sequence and optionally ProRes 4444 MOV. The exported final frame is the actual colored PNG rendered over transparency.

Color reveal is **off** until a PNG is loaded and does not affect traditional stroke-only exports. The original PNG is not altered or quantized; transparent external margins are cropped only for alignment. The colored artwork is aspect-fitted to the SVG's visible bounds and centered. For best alignment, both must depict the same object/view. If a traced SVG's proportions differ substantially, the reveal may shift slightly; precise registration tools are a possible later enhancement. A PNG with an opaque background will also produce an opaque background in the final artwork (use a transparent PNG for transparent video).

This feature does **not** automatically create strokes from a PNG. Use a separately traced/constructed SVG for now. Generated project ZIPs do not include the user's private colored art; load your own copy.


## Brush Painting reveal (experimental)

For **SVG drawing first, then hand-painted color**, import a drawable SVG, load the matching original colored PNG, and enable **Reveal PNG after drawing**. Choose **Brush painting** under **Reveal mode**. StrokeScribe draws the SVG first, then sweeps an invisible round brush vertically, down/up in a serpentine pattern, to reveal the original PNG without converting its shading into low-quality vectors. The last frame always shows the complete original PNG.

- **Reveal duration (seconds)** sets how long the painting sweep takes (or fade duration when Fade is selected).
- **Brush width / artwork** sets the sweep width as a fraction of the artwork width. Wider brushes mean fewer passes at the same duration.
- **Show hand during painting** independently enables the user's uploaded hand overlay to follow the moving brush. The existing **Show hand** checkbox controls the earlier SVG drawing stage only. Painting works normally with no hand uploaded.
- **Final image hold (seconds)** controls how long the finished PNG remains on screen.
- **Fade** remains available as the original alternative mode.
- Both the preview and exported PNG sequence / optional ProRes MOV use the same rendering function.

The source PNG itself remains unchanged and transparent edges are preserved. The coloring effect is an image-reveal mask (it is *not* a paint simulation); the SVG and PNG still need similar proportions for convincing alignment. During the sweep the SVG strokes are erased from painted regions. The moving hand uses the same PNG, size, and tip-anchor controls as the drawing phase, but is optional during painting.

The brush prototype is CPU-rendered with Qt and may export more slowly at 1440p. **The code is experimental and requires local visual testing.** It does not yet include precise SVG/PNG registration, variable brush angles, or physically realistic paint strokes.


## Continuous Drawing → Painting (experimental)

A third **Reveal mode** is **Continue from last stroke**, alongside Fade and Brush painting. After the last SVG path finishes, the brush-painting mask begins at that path's **actual final canvas position**, using the current **Stroke order** (including edits made with Move up/Move down). The path covers the artwork with connected, alternating vertical passes, sweeping from the starting position toward the nearer edge and then across the opposite side. No hand teleportation is introduced when moving between passes, though the brush may backtrack across the artwork. The user can choose independent hand visibility for drawing and painting. Painting works without any hand PNG.

The SVG-to-canvas projection matches the current vector renderer. If the colored PNG has proportions different from the SVG, the starting endpoint may lie outside the PNG's fitted rectangle: the painting hand travels from that exact SVG endpoint to the image edge rather than jumping. For best results, use matching PNG/SVG artwork. Color reveal still uses the unmodified original PNG, and the complete image appears after the mask finishes. Duration, width and hold are adjustable. The rendering and export use the same path generator.

This is a continuity experiment, **not** an AI-derived object-aware coloring route. It still uses a serpentine brush sweep after the start point and has not yet been visually validated on Windows.

## Stroke-guided painting (experimental)

Select **Stroke-guided painting** in the Reveal mode dropdown after loading both a stroke SVG and matching original colored PNG. This replaces the previous **Continue from last stroke** menu entry; Fade and Brush painting remain available. The previous "continue" rendering implementation stays in code for compatibility.

The new mode starts at the endpoint of the final stroke in the editable Stroke order list. It follows the last SVG path backward, then visits nearby SVG contour paths, progressively growing the PNG-color reveal outward from those paths. It is **not** a rectangular up/down brush sweep. Optional **Show hand during painting** makes the hand follow this vector route; the color effect also works without a hand. A disconnected path transfer can still produce a visible hand movement across empty space, but it does not paint during that transfer.

The original PNG is used at its original colors and alpha without vectorizing its shading. The final frame always displays the complete colored image. A reduced-resolution timing mask is cached for performance. It is geometrical approximation, **not** recognition of each headset component, and may show premature color spread or visual jumps if the stroke SVG and PNG do not align. Windows preview, PNG-sequence export, and MOV import need manual validation. The initial mask computation can take time on the CPU.

## Clean contour painting (new experimental mode)

Choose **Clean contour painting** in Reveal mode to test smoother color-animation hand movement. The existing **Stroke-guided painting** mode is preserved unchanged. The new mode starts at the last SVG stroke endpoint, then groups similarly labeled SVG paths (e.g. headset headband, left, right, microphone) before transferring to nearby paths. Transfers are pen-lifts: the painting hand is hidden during each repositioning movement. Hand visibility remains optional. A guided wavefront grows color from the SVG contours; the original colored PNG supplies every actual color.

**Temporary dark-outline artifact mitigation:** During this mode's painting phase, residual SVG strokes are clipped to the original PNG's visible alpha, rather than allowed to extend beyond the picture. This is especially useful if the tracing SVG has stray lines around the headset. The final frame is the unchanged original colored PNG. The initial line-drawing animation is untouched and may still show any stray SVG paths that exist in the source.

This is a geometry-and-label heuristic, not semantic object detection. Some path ordering or hand timing may still look unnatural. For meaningful tests set Reveal duration to 5–8 seconds and use a matching traced SVG and original transparent PNG. Python / Windows UI tests still require manual execution.

## Prototype version and versioned ZIP downloads

The current app shows **StrokeScribe — Prototype v0.5.1** in the title bar and **Prototype v0.5.1** in the header. Click **About • v0.5.0** for the release date and exact revision (when a versioned ZIP is used).

For the unmistakably named download, visit **GitHub → Releases** and select the newest **StrokeScribe Prototype** prerelease. Its asset is named `StrokeScribe-Prototype-v0.5.1.zip`, and extracting it creates a matching `StrokeScribe-Prototype-v0.5.1` folder. The included `BUILD_INFO.txt` records the release version and exact GitHub commit SHA.

**GitHub Code → Download ZIP will always use GitHub's standard branch-based name (`StrokeScribe-main.zip`).** For a version-named ZIP, use the release asset; do not confuse the two. If the GitHub Actions release workflow is unavailable, run `python package_prototype.py` from a source checkout to create `dist/StrokeScribe-Prototype-v0.5.1.zip` locally using only Python's standard library.

A new public-facing prototype version requires updating `APP_VERSION` in `version.py`. The GitHub Actions workflow packages a new release when the version file or packaging workflow changes on main. The archive contains editable Python source and Windows launch scripts (not a standalone executable); run `Setup.cmd` in each newly extracted folder before `Launch.cmd` or `Launch-headset.cmd`. Do not delete your older working prototype folder until the new one has been tested.

## Prototype v0.5.1 — Adaptive Hand Painting

This release combines the original v0.5.0 application with the **Adaptive Hand Painting** experiment developed on a separate branch and validated in GitHub Actions. It adds a color reveal based on short, shape-constrained brush strokes, adjustable stroke spacing and an optional hand that follows the painting path. The four existing reveal modes and initial SVG drawing are preserved.

The original v0.5.0 release remains independently downloadable: [StrokeScribe Prototype v0.5.0](https://github.com/StrokeDot/StrokeScribe/releases/tag/prototype-v0.5.0). For the new combined version use [Prototype v0.5.1](https://github.com/StrokeDot/StrokeScribe/releases/tag/prototype-v0.5.1).

This remains an experimental prototype. Automated tests passed on the feature branch, but the actual original-color headset PNG is not stored in this repository, so brush movement and full-color alignment need manual Windows visual testing.


## Create Image keeps your work (v0.5.3-experimental.58)

- **Each tab keeps its own prompt and its last result**: switching between Line art, Create from text, Edit and Sound loses nothing. A picture that finishes while you look at another tab waits on its own tab (and is kept in Library → Images).
- **↺ Suggested prompt** under the prompt box puts the ready-made prompt back after you tried your own words.
- **Working animation**: while the AI works, a light sweeps over the result area (over your image, dimmed), a spinner turns and the percent and time are shown; the new picture fades in when it is ready. A bigger progress bar with the percent.

## Paint like a painter, several pictures on one page (v0.5.3-experimental.57)

- **New paint modes "Top to bottom (rows)" and "Left to right (columns)"**: after the lines, the colours are brushed in band by band (like speedpainter), sweeping back and forth across the whole picture; the background is never painted. Brush width sets how wide the bands are.
- **+ On this page** (was "+ Same spot") puts the new picture in a free place on the page, like VideoScribe. With one big picture on the page, it moves to the left half to make room. When the page is full, the new picture goes to a new page and the camera moves there.

## Handwriting like a real hand (v0.5.3-experimental.56)

- **Handwriting is consistent in every font**: down strokes are always written downwards (upright and slanted fonts alike), and letters like e, o, l and w are one smooth line instead of small pieces.
- **Pen movement → Natural** now works for Google / local fonts too (slower starts and ends, a short pause between lines).
- **Choosing another font re-writes the text at once**; Letter detail is only available for real fonts (the built-in pen has no detail setting).
- **Hand tab** in three clear parts: 1 · Drawing hand (the lines), 2 · Painting hand (the colours), 3 · Both hands (left-handed).
- **+ Add element → Create an image with AI**: the element is added only when you use the picture.
- **Smoother effects**: the finished picture used by Comes in / Goes out effects is no longer drawn again on every frame.

## One timeline for the whole video (v0.5.3-experimental.55)

- **One timeline**: with two or more elements the timeline shows the whole video, element after element with the camera moves between them. Each element shows its Draw / Paint / Hold / Out parts; click an element to work on it, double-click for its settings, drag the white edges of the one you edit.
- **+ Add element** asks what the new element is: a picture or SVG, a text, something from the Library or an AI image (or a copy, if you want one).
- **Camera moves** never land on an earlier element (Pan right, then Pan left goes further left).
- **Handwriting**: letters are always sharp, the pen no longer stops at every little piece, and the rhythm is the same at any Letter detail. Letter detail applies by itself.
- **Hand tab** tidied up, with pictures of the hand that draws and the one that paints.
- **Smoother** whole-video playback with effects; the Board explains itself.

## Elements, like VideoScribe (v0.5.3-experimental.54)

- **Elements instead of "scenes":** the strip under the preview lists the elements of your video in order. Each card shows how long the element is on screen (⏱) and the camera move to the next one (➜).
- **Edit… (or double-click an element):** a window for that element only, with its own little player: how it comes in and how long, colours (painting style, paint time, colour hold), the pause, how it goes out, the camera move to the next element, and the hand. Set keeps the changes, Cancel puts everything back.
- **Comes in:** drawn by the hand, or Fade in, Pop in, Zoom in, Spin in, Slide in from a side (no hand, no pencil sound).
- **Pause after (s):** the finished element stays on screen, with or without colours.
- **Goes out:** an eraser (as before), or Fade out, Pop out, Zoom out, Spin out, Move out to a side.

## One background, 55 fonts, natural pen, left hand (v0.5.3-experimental.53)

- **One Background for everything:** the menu above the preview (Transparent, White, Dark, Whiteboard, Paper, Chalkboard, Cork, Black or any colour) is the background of the whole video: drawings, images and lettering, the preview and every export (MP4, MOV, WebM). "Lettering background" and "MP4 background" are gone. Transparent: MOV, WebM and PNG keep transparency (MP4 is then white).
- **55 free fonts** (Google Fonts, open licenses: also for commercial use), in groups: Handwriting, Script, Clean titles, Serif. A font downloads by itself the first time you use it; "Download all" gets them all at once.
- **Letter detail** (was "Glyph detail size"): how finely letters are traced into pen lines. It does not change the text size.
- **Natural pen movement** is now clearly different: each line speeds up and slows down, the pen lifts for a moment between lines, and long lines go faster than short ones.
- **Left-handed:** Hand tab → "Left-handed": the hand, the painting brush and the eraser come from the left.

## Fixes: deleting scenes, a log, calm mouse wheel (v0.5.3-experimental.52)

- **Deleting scenes:** after deleting a scene, the next delete, playing and autosave stopped working ("list index out of range"). Fixed: the scene number is updated before the next scene is loaded.
- **Log:** StrokeScribe now keeps a log with every error and its details: Help → Open log folder (or Help → Copy the log, to paste it in a bug report). When something goes wrong, the bottom line says so.
- **Mouse wheel:** the wheel scrolls the panel. Lists and number boxes change with the wheel only after you click on them.

## Overlays: pictures and titles on their own tracks (v0.5.3-experimental.51)

- **+ Picture / + Text** (Timeline header, or Edit menu): a picture (PNG, JPG, SVG) or a title appears on top of the scene at the playhead, at the same time as the hand draws, on its own track below the drawing (like a video editor).
- **Effects:** comes in with Fade, Pop (with a small bounce), Slide from left / right / top / bottom, Zoom or Spin; goes out with any of them too.
- **Timeline:** drag a clip to change when it appears (up / down: another track), drag its edges to change how long it stays. Double-click: settings. Right-click: settings, duplicate, delete. Drop a picture file on the timeline to add it there.
- **Preview:** click a picture or title to select it, drag it to move it, mouse wheel to make it bigger or smaller, double-click for its settings.
- **Settings window:** text, font, colour, bold, size, position, when it appears and for how long, the effects and their speed. Every change shows at once.
- Overlays belong to their scene (on the board they fly with the camera), are saved in the project, can be undone, and are drawn over the drawing and under the hand. SVG pictures and titles stay sharp at any size.

## The board: the camera flies between scenes (v0.5.3-experimental.50)

- **One big board, like VideoScribe:** every scene has a frame on one board. The camera shows a scene's frame while it is drawn, then flies (zooms out, moves, zooms in) to the next frame. Everything already drawn stays on the board.
- **Board view:** Preview → Board shows all frames from above. Drag a frame to move it, use the mouse wheel on it to make it bigger or smaller, double-click it to edit that scene. "Arrange in a row" puts them back next to each other.
- **Frames inside frames:** put a small frame inside a picture and the camera zooms in to draw a detail there, on top of the picture.
- **Sharp at any zoom:** pictures are drawn again at the size the camera needs (SVG lines are vectors), so zooming in never makes them blurry.
- **Show everything:** choose it under "Then" for the last scene: at the end the camera zooms out to the whole board.

## Sharp logo, rounder purple design (v0.5.3-experimental.49)

- **Sharp logo:** the logo in the app, the window and the taskbar is now made from the large 1024 px logo, and drawn with your screen's real pixels, so it is sharp at 100 %, 125 %, 150 % and 200 % screen scaling. The Windows icon (.ico) has every size from 16 to 256 px.
- **Rounder, polished design:** the logo's purple is the app's colour (buttons, Play, timeline, tabs), with the logo's purple-to-indigo gradient on the main buttons. Rounder panels, buttons, boxes, menus and preview; tabs look like rounded pills.

## Cleaner look, simple update window, pictures kept (v0.5.3-experimental.48)

- **Cleaner design:** calmer colours, no outlines around panels, buttons and boxes, and softer corners.
- **Update window:** a green ✓ "Connected to GitHub" or a red ✗ "Not connected". The key is never shown. StrokeScribe is public, so no key is needed; "Key…" opens a small pop-up only if you make the project private again. An old or wrong key no longer blocks updates.
- **Created pictures are kept:** every picture and line art made in Create image is copied into your Library → Images (Documents\StrokeScribe Library\Images), with a readable name. "Show in folder" opens it.

## Downloads: no waiting for one slow piece (v0.5.3-experimental.47)

- When a connection has nothing left to do, it takes over half of the slowest piece still downloading, so one slow piece no longer keeps the whole file waiting. Tested on the real Hugging Face servers.

## Faster AI model downloads (v0.5.3-experimental.46)

- **8 connections at once:** big model files download in pieces over 8 connections. This is much faster where one connection is slow, as Hugging Face often is from Asia.
- **Cancel works right away**, and a stopped download continues where it stopped, piece by piece (also from a download started by an older version).
- The speed shown is the current speed (last few seconds).

## Several pictures on one page, smoother playback (v0.5.3-experimental.45)

- **Several pictures on one page:** in the scene strip, click **+ Add picture**. The new picture is drawn on the same page, and the pictures before it stay there. Import its artwork, then drag it on the preview to place it. In the strip, a "+" marks a picture on the same page. You can also choose "Same page" under "Then" for any scene.
- **Move a picture:** drag it on the preview, or set Position X / Y in the Animation tab. Click "Center" to put it back.
- **Smoother playback:** while the preview is idle, StrokeScribe makes the next frames ready, so Play runs smoothly at the video's frame rate. If a frame is not ready and your computer is busy, it is drawn a little smaller while playing.
- **Clean colour picture in saved projects:** the background clean-up (fake checkerboard, faint leftovers) also works on the colour picture stored in older projects. Untick "Clean the PNG's background" to see it as saved.

## Timeline, autosave and update banner (v0.5.3-experimental.44)

- **Tabs in order of work:** Animation, Hand, Sound, Export.
- **Drag the timeline:** drag the right edge of the Draw, Paint, Hold or Erase clip to make it longer or shorter.
- **Audio lane, like a video editor:** drop a voiceover or music file on the lower row of the timeline, drag the clip to choose when it starts, right-click it to remove it.
- **Bigger timeline, smaller preview:** drag the divider above the timeline.
- **Sound when the export is finished** (Export tab, on by default).
- **Autosave every minute and recovery:** if StrokeScribe closes by accident, it offers to bring your work back at the next start.
- **File > Recent projects.**
- **Update banner:** when a new version is ready, a banner shows at the top with "What's new", "Update now" and "Later".

## Sound tab and complete transparency (v0.5.3-experimental.43)

- **Sound tab** (Inspector: Animation | Hand | Export | **Sound**): the pencil/brush/eraser sounds, Create a sound with AI, and the voiceover / music track are all here now. Also View → Sound settings.
- **Clean the PNG's background** (Animation tab, under *Load matching colored PNG…*, on by default): the matching colored PNG of an SVG gets complete transparency. A painted checkerboard ("fake transparency") or a plain sheet behind the artwork, and faint leftovers, become transparent. Only background connected to the picture's edges is removed, so white or grey parts inside the artwork stay; photos and textured paper are left alone. The note under the button says how much was cleaned. Untick it to use the PNG exactly as it is.
- The image import option is now **Clean the background (fake transparency, leftovers)** and does the same, plus the faint-pixel clean-up it did before.

## Windows installer (v0.5.3-experimental.42)

- **StrokeScribe-Setup-<version>.exe** (GitHub → Releases): a normal Windows installer with the StrokeScribe logo. It needs no Python and no Setup.cmd: a private Python with every package is included. It installs for your user only (no administrator), into `%LOCALAPPDATA%\Programs\StrokeScribe`, adds StrokeScribe to the Start menu (and the desktop if you like), and appears in *Settings → Apps* to uninstall.
- StrokeScribe starts without a console window and has its own taskbar icon. If it ever cannot start, a message box says why.
- After installing, updates come through the app (File → Update StrokeScribe…). Running a newer installer over it also works.
- Your Library, projects, settings and AI models are never touched by installing or uninstalling.

## Menu bar, no built-in sounds, check marks, quieter loading (v0.5.3-experimental.40)

- **Menu bar** like other programs: **File** (open, save, import, Library, export, batch export, update, exit), **Edit** (undo, redo, delete/reverse lines, add/delete scene), **View** (dark mode, preview background, this scene / all scenes), **Effects** (paint mode, pen movement, camera follow, erase at the end, painting hand, sounds, Hand only export, MP4 background, Auto timing, AI) and **Help** (setup, updates, about). Menu choices are the same settings as in the panels.
- **No built-in sounds**: the generated pencil/brush/eraser sounds and the export chime are gone. Sound comes only from sounds you add (Export tab or Effects menu) or make with Create sound; a tool without a sound is silent.
- **Check marks**: ticked boxes and menu choices now show a white ✓.
- **Less loading**: changing Brush width or Stroke spacing re-plans the brush quietly in the background (the last picture stays; *Updating the brush route…* on the timeline). The loading card appears only for bigger changes: a new paint mode, a new image, or choosing an eraser style.

## Update in the app (v0.5.3-experimental.39)

- **Project menu → Update StrokeScribe…**: updates this installation in place. No unzipping, no Setup.cmd. It replaces only the app's own files; your `.venv` packages, Library, projects, settings and AI models stay. New Python packages are installed only when a version needs them. The previous version is kept (**Go back to the previous version**).
- **Online**: the newest version is read from the StrokeScribe GitHub project. Because the project is private, paste a read-only GitHub key once (the window shows the steps: fine-grained token, only StrokeDot/StrokeScribe, *Contents: Read-only*). With the key saved, StrokeScribe checks at start and shows **⬆ Update to exp.NN** in the top bar when a new version is ready.
- **Offline**: **Update from a ZIP file…** uses a StrokeScribe ZIP you already downloaded.

## Create a sound with AI (v0.5.3-experimental.38)

- **✦ Create a sound with AI…** (Export tab → Sound), or **Create a sound** in the Create window: describe a sound and **Stable Audio 3 Small-SFX** (Stability AI) makes it on your PC. Ready descriptions for **Pencil**, **Brush** and **Eraser**; change the words as you like. Choose the length (8 s is plenty: it is looped while the pen moves), click **Generate**, **▶ Listen**, and **Use as pencil sound** (or brush / eraser). Not right? Generate again: every try is different.
- Download: 3.5 GB once (model 2.3 GB + text encoder 1.2 GB), in the same AI engine as Create image. It is small enough to run without a graphics card; with an NVIDIA card it is faster.
- License: Stability AI Community License — free for personal use, and for creators and businesses under US$1 million revenue a year; you own the sounds. You accept it once before the download.
- Sounds you use are kept in the Library (Audio).

## Mute button and Hand-only export (v0.5.3-experimental.37)

- **Mute button** (speaker, next to the play controls): sound on / off for the pencil, brush and eraser sounds, in the preview and in the exported video. It is the same switch as Export tab → *Pencil and brush sounds*. (A voiceover/music track is separate: remove it in the Export tab.)
- **Export tab → Export**: *Drawing and hand* (as before), **Hand only (no drawing)** or **Drawing only (no hand)**. Hand only exports just the moving hand on a transparent background (PNG, WebM, MOV), so you can lay it over your own text or picture in Filmora, for example your name in any font. The preview shows the drawing faintly so you can see what the hand writes; the export does not contain it.

## Real recorded pencil sounds (v0.5.3-experimental.36)

- **Export tab → Sound**: choose a real recording for the **Pencil**, and if you like the **Brush** and **Eraser** (MP3, WAV, M4A…). A few seconds is enough: quiet parts at the start and end are cut off, and the recording is looped from different places so it never sounds repeated. It plays only while the pen moves (louder when it moves faster), silent during pen lifts.
- **Built-in** goes back to the generated sound. Sounds are now **off by default**; choosing a recording switches them on.
- Recordings are kept in the Library (Audio), saved with the project, used by batch export and by all scenes.

## Scenes: several drawings in one video (v0.5.3-experimental.35)

The **Scenes** strip in the Timeline panel holds the drawings of one video, in order:

- **+ Add scene** adds a scene after the current one. It starts as a copy; import its own SVG or image (Import, Library or Create image). Every scene keeps its own drawing, colours, hand, timing, painting, eraser, camera and voiceover.
- Click a scene to edit it. **◀ ▶** change the order, **Delete** removes a scene.
- **Then** sets how the video moves to the next scene: *Camera move* (zoom out, travel along the board, zoom in, like VideoScribe), *Pan left/right/up/down*, *Zoom in*, *Fade* or *Cut*. **Move (s)** sets how long the move takes.
- **Preview → All scenes** plays and scrubs the whole video, with one block per scene on the timeline. (That preview has no sound; the export does.)
- **Export → Export all N scenes as one video** (on by default with several scenes): one video with every scene and the moves. Each scene's pencil sounds and voiceover play with that scene. Resolution, frame rate, formats, background and sound settings come from the scene you are editing. Uses all CPU cores.
- Scenes are saved in the project file. Batch export turns a multi-scene project into one video. Older StrokeScribe versions open such a project as the edited scene only.

## Faster export on all CPU cores (v0.5.3-experimental.34)

- Longer exports (from about 4 seconds of video) are rendered on several processor cores at once, one group of frames per core. The frames are exactly the same as before, only faster. **Export tab → Use all CPU cores (faster export)** is on by default; turn it off if you need the computer to stay quick while exporting. Batch export uses it too.
- If the fast path cannot start for some reason, the export simply runs on one core as before.
- Clicking a line on the preview now scrolls the left panel to **Lines & order**, so Delete, Reverse, pace and pause are in view.

## Pencil, marker and a painting hand (v0.5.3-experimental.33)

- **Built-in tools** (Hand tab): **Built-in hand**, **Pencil** and **Marker** buttons. Each one sets its own pen tip and a fitting size. The pencil and marker are tools on their own, without a hand.
- **Painting hand** (Hand tab → Painting hand): *Same as drawing hand*, *Built-in paint brush*, or *From Hands library* (for example your own hand holding a brush). The animation switches to it automatically when painting starts. **Painting hand size** sets its width. The brush tip is found automatically, or the tip saved in the library is used.
- Saved in projects (a library painting hand is stored inside the project file too) and used by batch export. Undo works for these settings.

## Undo everything, edit lines on the preview, timing control (v0.5.3-experimental.32)

- **Undo / Redo for everything** (Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z, and the ↶ ↷ buttons): every setting and every line change, not only the stroke order. Changing a value several times in a row counts as one step.
- **Click a line on the preview** to select it (Ctrl+click or Shift+click for more). It is outlined, with a dot where the pen starts. The **Lines & order** panel then offers **Delete** (or the Delete key), **Reverse** (draw it from the other end), **Line pace** (Very slow to Very fast) and **Pause after** (the pen rests before the next line). Drag lines in the list to change the drawing order.
- **Pen movement → Natural (ease in and out)** (Animation tab): every line starts and ends a little slower, like a real hand.
- Line changes are saved in projects and used by every export, the camera and the sound.

## Voiceover, camera follow, backgrounds and Auto timing (v0.5.3-experimental.31)

- **Voiceover / music** (Export tab): **Load audio…** (MP3, WAV, M4A, AAC, OGG, FLAC, Opus, WMA) or pick one from the new **Audio** section of the Library. Set the track volume and when it starts. It is mixed with the pencil/brush sounds into every video (and `soundtrack.wav`), cut at the end of the animation, heard in the preview, and saved in projects. **Fit animation to audio** stretches draw, paint, hold and erase times (keeping their proportions) so the video ends when the track ends.
- **Auto timing** (Animation tab): picks draw, paint, hold and erase times from how much there is to draw. With a voiceover loaded it fits them to the voiceover instead.
- **Camera follow** (Animation tab): *Gentle zoom* or *Close-up zoom*. The camera glides after the pen, then pulls back to show the whole picture at the end. Frames are rendered larger and cropped, so they stay sharp. Shown in the preview and used in every export.
- **Backgrounds**: Whiteboard, Paper, Chalkboard and Cork textures, besides White, Dark and Black, for the preview and the MP4. Transparent formats (PNG, WebM, MOV) stay transparent.

## Eraser (v0.5.3-experimental.30)

Animation tab → **Erase at the end** adds an **Erase** stage after the hold (Draw → Paint → Hold → Erase), so the picture is rubbed away and the video ends empty:

- **Zigzag (follows the shapes)** — the eraser finds where the picture actually is and scrubs back and forth over it along one route (the same planner as Zigzag sweep painting), so it never wastes time on empty areas.
- **Along the lines** — the eraser follows the drawn lines backwards, last line first; anything left between lines fades away at the very end.

Settings: erase time, eraser size, and what is shown rubbing (the built-in eraser or your pen hand). The rubbed edge is soft, the eraser makes a rubbing sound in the soundtrack, and the stage is saved in projects and used by batch export.

## Library and automatic pen tip (v0.5.3-experimental.29)

- **▤ Library** (top bar; **Hands library…** in the Hand tab): a safe home for your images, SVGs and hands, like Canva uploads. Files are *copied* into a folder you choose (default `Documents/StrokeScribe Library`, with `Images` and `Hands` sub-folders), so moving or deleting the originals is safe. Upload, drag and drop, search, rename, show in folder, and delete (deleted items go to a *Deleted items* folder, so they can be recovered). With **Keep a copy of every file I import or load** (on by default), everything you import is added automatically.
- **Automatic pen tip**: when you load a hand, StrokeScribe finds the pen tip itself (the sharpest point of the hand-and-pen shape, farthest from where the arm enters the picture) and sets Pen tip X/Y. **Find pen tip** repeats it; **Click to set…** shows the hand so you can click exactly on the tip. The tip is remembered with each hand in the library. Manual X/Y adjustment still works.

## Projects, pencil sound and batch export (v0.5.3-experimental.28)

- **Save / open projects** (project menu, Ctrl+S / Ctrl+O): one `.strokescribe` file keeps the drawing with your stroke order, the colour image, the hand and every setting. Images are stored inside the file, so it still opens if the originals move.
- **Pencil and brush sounds** (Export tab → Sound): a pencil scratch while the pen draws (silent during pen lifts, louder when it moves faster) and a soft brush sound while painting, panned with the hand. Generated to match the animation exactly; included in MP4, WebM and MOV, and saved as `soundtrack.wav` with PNG exports. You can hear it in the preview while playing.
- **Batch export** (project menu or Export tab): queue images, SVGs and projects and export them all, each into its own folder. Images and SVGs use the current settings (an SVG is coloured with `name_color.png` or `name.png` next to it); projects use their own. Failed items are reported and the batch continues; a chime plays at the end.

## Create Image: local AI models (v0.5.3-experimental.27)

**✦ Create image** (top bar, or **AI line art for this image…** in the Image source panel) runs open image models on your own PC:

- **Line art for my image** — the AI redraws your image as clean black line art; StrokeScribe lines it up with your image, traces each drawn line as one pen stroke, and paints your original colours. Best for objects (TVs, headphones, products).
- **Create from text** and **Edit an image** — new images or instruction-based edits, which you can then draw in StrokeScribe.

Models (chosen version depends on your graphics card memory and system RAM; you can override it):

| Model | License | Use |
|---|---|---|
| Qwen-Image-Edit 2511 (Alibaba) | Apache 2.0 | Line art and edits; best free editor |
| FLUX.2 [klein] 4B (Black Forest Labs) | Apache 2.0 | Fast text-to-image and edits |
| FLUX.2 [dev] (Black Forest Labs) | FLUX Non-Commercial (accept before download) | Highest quality, very large |

The first time, click **Install AI engine** (about 5 GB: ComfyUI v0.41.1 with PyTorch for NVIDIA cards, kept in its own folder that you can move to another drive), then **Download** a model (4–40 GB, resumable). The engine runs hidden on 127.0.0.1 only while you make an image and stops with the app. Nothing is sent to the internet when generating.

**Use my own line drawing…** traces a black line drawing you already have (for example from ChatGPT) over your colour image the same way.

## New look: dark and light themes (v0.5.3-experimental.26)

The Studio has a calmer, video-editor style layout: panels with title strips (Source, Program, Inspector, Timeline), a program monitor with transport buttons and a timecode underneath, and a timeline with a time ruler, coloured Draw / Paint / Hold clips and a playhead you can click or drag. **Dark mode is the default**; the ☀ / ☾ button in the top bar switches to light mode and the choice is remembered. Space plays and pauses.

While a drawing is being prepared (importing an image, applying image settings, loading an SVG, or planning a new brush route after changing the paint mode or brush settings), the monitor shows a loading card with a progress bar and the timeline is locked; it unlocks when the drawing is ready.

The hand is now drawn on its own layer after **Artwork size** is applied, so it is no longer cut off by an invisible box when the artwork is made smaller; it is only ever cropped by the real video frame.

## Zigzag sweep painting (v0.5.3-experimental.25)

**Paint mode** now offers **Brush painting**, **Adaptive Hand Painting** and the new **Zigzag sweep** (the old Fade option was removed from the menu). Zigzag sweep starts where the drawing ended and follows one logical route along the object's centre line (for a headset: one side of the band, the ear cup, across to the other cup, up the other side), scribbling colour back and forth across the shape: wide strokes on broad parts, narrow ones on thin parts. Side branches (a microphone, a handle) are painted as the route passes them, and any spot the sweep missed is touched up at the end, so every visible pixel is always painted. Image sources can choose Adaptive Hand Painting or Zigzag sweep; plain Brush painting stays SVG-only. Hand, guide-line retirement, timing and export work exactly as with Adaptive Hand Painting.

## Artist animation (v0.5.3-experimental.24)

Images now animate like a pencil artist by default (**Animation: Artist (layered)**), following lessons from a real face-drawing video: light guide shapes first, then the main lines area by area with the densest detail last and slowest, then darker accents. Strokes carry their own drawing speed (`pace`). **Standard** keeps the single-pass animation. Exported SVGs keep each layer's colour and line weight.

## Clean drawing style and SVG export (v0.5.3-experimental.23)

Line art now has two **Drawing styles**: *Clean drawing* (default), which keeps only the meaningful lines as fewer, longer, smooth strokes, the way an artist would draw it, and *Detailed (all lines)*. **Export drawing as SVG…** saves the strokes as an editable SVG plus the matching colour PNG, so any image can be polished in Inkscape and re-imported through SVG source, like a hand-made SVG. See [IMAGE_SOURCE.md](IMAGE_SOURCE.md).

## Images: Line art (v0.5.3-experimental.21+)

Imported PNG, JPEG, WebP and BMP images are turned into clean, artist-style pen strokes by **Line art**, now the only image method. A small built-in line model (TEED, MIT license, `models/teed.onnx`, run with ONNX Runtime) finds contours and inner detail lines; dark ink lines are detected directly so thick outlines become one line and pencil strokes survive; wood grain and paper texture are ignored; dense shading is left to the colour painting. Strokes are traced along line centres, joined smoothly, and drawn outline first, then long lines, then details. Detail: Low, Medium (recommended), High or Max. No Ollama or other AI download is needed.

The painting hand only visits pixels that are at least ~25% visible; nearly invisible leftovers from background removal appear together with their nearest painted area. **Clean faint background leftovers** (Image source panel) removes such pixels completely.

**Removed in experimental.22:** Auto trace, Stroke reconstruction and AI redraw (Ollama/Qwen), together with their settings. Line art replaced them with better and more consistent results. The setup window's Fast/Balanced/Quality/Max levels now set Line art detail. See [IMAGE_SOURCE.md](IMAGE_SOURCE.md).

## Experimental image sources (v0.5.2)

PNG, JPEG, WebP and BMP can now become contour animations or region-guided painted reconstructions. See [IMAGE_SOURCE.md](IMAGE_SOURCE.md) for controls, algorithm, setup and limitations. Existing SVG modes remain available. AI redraw is not implemented.

## Compact WebM (experimental .2)

StrokeScribe now offers **Compact VP9 WebM + transparency** with adjustable quality 18–42 (28 default) alongside the unchanged ProRes 4444 and transparent PNG sequence options. Encoding still uses temporary PNGs for each frame; by default these are removed *only after* successful video encoding so the saved video can be much smaller on disk. Check **Keep PNG frames alongside encoded videos** to retain the full sequence. If no video option is selected, PNG frames are always retained. FFmpeg is required for video export. Filmora may vary in how it imports external VP9 alpha; verify transparency in Filmora before relying on it. The native Filmora plugin remains a future idea.

## StrokeScribe Studio UI (experimental.3)

New source/paths sidebar, large preview monitor, task-based Animation/Hand/Export inspector, and interactive Draw/Paint/Hold timeline. All existing animation modes and exports remain. Export Animation is also available from the persistent toolbar. Refer to `IMAGE_SOURCE.md` for navigation; see the four cloud-generated workspace screenshots in `samples/studio-preview/` inside the GitHub Actions review artifact. This is an original StrokeScribe layout, not a copy of Filmora, Premiere, or VideoScribe.

## Official v0.5.2 release

Image reconstruction, compact VP9 WebM, the Studio workspace and the SVG-to-PNG line-retention repair are now bundled in official **Prototype v0.5.2**. Previous experimental.1–.4 labels refer to development snapshots only. GitHub release tags for 0.5.0 and 0.5.1 are not altered. Full image reconstruction and alpha/color-transition details and current known limitations are in [IMAGE_SOURCE.md](IMAGE_SOURCE.md).

## Optional local AI Redraw (v0.5.3 experimental)

The new third Image Source method **AI redraw (local model)** proposes meaningful object parts and drawing order using an optional Ollama vision model, then uses image segmentation and the existing adaptive painting renderer to create a plausible construction animation. It doesn't use a paid API or generate a replacement image. Auto Trace and Stroke Reconstruction remain available without AI. The model download is separate and can require several GB of disk/RAM. For exact setup steps, privacy details and limitations, read [AI_REDRAW.md](AI_REDRAW.md). The official v0.5.2 release remains unchanged.

## Experimental v0.5.3.2: handwriting fonts and artwork size

The Studio Text / Handwriting panel now supports ten recommended Google Fonts families available by optional one-click download, an editable family name field for other Google Fonts, and importing local TTF/OTF files. It estimates pen-centerline paths from font glyphs so the hand can follow them; they are still approximations rather than true author-provided single-stroke fonts. The original built-in single-line alphabet remains the default. Original font license notices are stored with every Google Fonts download; Google Fonts are open-licensed, not public domain. No font binary files are added to the app ZIP.

The right Animation panel now offers **Artwork size** 25%–200%, separate from export resolution. The whole animated artwork, painting layer and optional hand scale around the canvas center in preview *and* export. Sizes over 100% can crop the canvas. More detailed instructions: [FONTS_AND_ARTWORK_SIZE.md](FONTS_AND_ARTWORK_SIZE.md). This is an experimental branch; official v0.5.2 is unchanged.

## v0.5.3 experimental.3 — font legibility, Ollama JSON, Studio header

Fixed incomplete Google Font lettering: instead of displaying fragmented skeleton traces, the animation reveals the original font's complete character shapes in order. This is a readable typeface reveal, **not** a reconstruction of authentic pen trajectories; the built-in single-line alphabet is still recommended for genuine pen drawing. AI Redraw now retries malformed/empty local Qwen responses with a second constrained JSON request, and provides more detailed failure messages. The upper Studio toolbar now shows the current source/project and has functional stroke-order Undo/Redo, quick Help and Export Settings controls. The user's official v0.5.2 remains unchanged.

## v0.5.3 experimental.4 — TrueType pen-following and requested branding

Google Fonts now animate from **estimated centerline stroke paths** rather than simple left-to-right per-glyph wipes. Each genuine glyph pixel is revealed according to its nearest simulated stroke, so the finished text remains faithful to the actual font. An optional hand follows the path, with pen lifts between strokes. Ordinary TTF/OTF files contain outlines but no authentic writing history, so this is a best-effort path estimate; handwriting remains a visual experiment. The built-in single-line pen mode is unchanged. The Studio top-left now shows the three decorative brand circles, white **Stroke** and blue **Scribe** wordmark, and the current prototype version. The real Windows window controls are untouched. The experimental AI Redraw implementation is unchanged while its local Qwen test is pending.

### Experimental.5: deterministic one-stroke-at-a-time handwriting

The estimated font paths and the optional drawing hand now use **one shared timeline**: draw the current path, lift the pen, move to the next path, then draw it. Every original font-ink pixel is assigned to exactly one owning stroke and one time within that stroke's allotted interval, so later disconnected fragments cannot reveal simultaneously or during a pen-lift. The hand's cursor position and ink reveal derive from the same event schedule. The complete original TTF/OTF glyph appearance is retained on the final frame. Font path ordering is still an approximation—not a recovery of historical pen movement—and some complex joined glyphs may need manual correction. New regression tests check pauses and stroke order. Unrelated image reconstruction, AI Redraw, exports and official v0.5.2 are unchanged.

### v0.5.3-experimental.6 — smoother writing, ink/background colors, hand defaults

The inferred pen-tracing algorithm now filters very short redundant skeleton spurs situated next to already covered longer paths. This reduces little return twitches after a glyph has nearly finished, while independent dots and punctuation are kept. Font appearance is unchanged at the settled final frame; precise historical writing order still cannot be inferred from regular TTF/OTF files.

A new **Ink color** chooser applies to both Google Fonts and built-in single-line lettering; it updates the currently generated lettering live and is used on the next generated text. **Lettering background** offers Transparent (default), White, Black or a custom color. This choice affects actual PNG/WebM/ProRes export frames as well as the preview. Background is composited after scaling so it always covers the entire output canvas; choosing Transparent preserves alpha. Neither control recolors imported SVG drawings or image reconstruction. Studio's Hand panel defaults are now **Hand scale 0.75**, **Pen tip X 0.20**, **Pen tip Y 0.20**, with hand visibility enabled during drawing and painting. These are defaults, not a change to saved hand PNG geometry; users can adjust them.

The official v0.5.2 and AI image redraw algorithms are unchanged. New tests verify these settings, transparent/colored export pixels, and color changes after lettering has already been created.

## v0.5.3-experimental.9 — Balanced AI processing

Image Source → AI Redraw now offers **Fast**, **Balanced** (selected by default), and **Quality** AI processing profiles, independent of the Low/Medium/High contour Detail control. Balanced retains the existing 640px/8-part vision settings while using local-region OpenCV GrabCut instead of full-frame segmentation per object and keeping the local Ollama model warm for five minutes. A cached scene plan is reused when only Detail changes, and the cache now distinguishes processing profiles. [AI_PERFORMANCE.md](AI_PERFORMANCE.md) describes all settings, limitations and the CPU-only benchmark. Existing SVG, lettering, image import and output modes are unchanged. Official Prototype v0.5.2 remains available.

## Pre-UI-overhaul features (experimental.67 integration candidate — not published)

- **Line editing:** Clicking the highlighted line in the canvas again clears its selection. The detailed **Lines & order** list stays collapsed until opened; existing reverse, delete, move, pace and pause tools remain available.
- **Adaptive — Short up/down strokes:** New optional vertical zigzag brush path using the existing timed region-reveal pipeline. The original Adaptive Hand Painting, Zigzag sweep, row/column and SVG modes are preserved.
- **Blend modes:** Optional per-element Normal (default), Multiply, Darken, Color Burn, Screen, Lighten, Color Dodge and Overlay for compositing against actual background/previous artwork. Multiply can visually blend white paper into a background; it is **not** equivalent to true alpha transparency of white pixels.
- **Integration:** Combines the independently tested line/paint PR #24 and blend PR #25 atop experimental.66 AI resource diagnostics PR #23. Do not publish this candidate until its combined Windows/Linux suites pass and a user approves release.

