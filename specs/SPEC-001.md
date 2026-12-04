Written by: HENRY II · Date: 2026-12-04
Updated by: HENRY II · Date: 2026-12-04 · What changed: owner chose to extend the existing exp.68 resting hand (not a new one)

# SPEC-001: Hands that stay out of the camera, and the Resting hand
Date: 2026-12-04 · Written by: HENRY II · Status: agreed

## What
1. **Out-of-picture rule.** A hand parked outside the page (e.g. by a Hand motion clip) stays
   just outside whatever the camera shows, on the side it left, so a camera move never brings
   it back. When the next drawing needs it, it comes in from that edge. A hand resting on the
   page stays with the page (as now). Each Hand motion / Resting hand clip has
   "When it ends: Auto / Stays with the page / Stays out of the camera" (default Auto).
2. **Resting hand** (the owner's left hand). A new blue timeline row "Resting hand" between
   Hand and Fixed camera. Off until the owner picks its picture and adds a clip; visible only
   inside its clips. Each clip: a spot or a path (move in / move out / beyond the camera, same
   effects as the other hands), Turn in degrees (+ clockwise, − counter-clockwise, smooth,
   kept after), Carry one element (it moves/turns with the hand and stays where left),
   Layer "On top (palm down)" (default: above every picture, under the drawing hand) or
   "Under <element>" (e.g. opening a book), and "When it ends" from point 1.
   Set up in a new "Resting hand" section of the Hand panel (closed by default): picture,
   size, "Add resting hand clip".

## Why
"I prefer everything's going to be automated so I can make mass production" - but
"I want to have the power to change it manually if I want to. That's the most important rule."
The owner draws with the right hand and the left hand rests, holds the book, or moves things.

## Done when
- [ ] NewBook: after the 31 s Hand motion the hand never reappears when the camera moves (34.3 s).
- [ ] Changing that clip to "Stays with the page" brings back the old behaviour.
- [ ] Resting hand: pick a picture, add a clip at a spot -> it shows only during the clip, under
      the drawing hand.
- [ ] A clip with a path + Turn +90 moves it in from off-screen and turns it clockwise.
- [ ] Carry a sticker: it moves/turns with the hand and stays where left.
- [ ] Layer "Under <page>": the hand is drawn under that element.
- [ ] Old projects open and look the same (except the out-of-picture fix).

## Not doing
- A built-in left-hand picture (the owner will give one; until then the drawing hand mirrored).
- Keyboard shortcut for the resting hand.
- More than one resting hand, or carrying several elements in one clip.

## How it is built (owner's choice)
- Extends the existing resting hand (exp.68: the hand+ button, kind 'rest_hand' clips). Old
  clips keep working; they now sit on the blue Resting hand row in the whole video.
- A clip's path runs between its Comes in and Goes out effects; Turn and Carry follow it.

## Answers to my questions
- Q1 out rule -> yes, automatic, but always changeable by hand.
- Q2 first version -> rest at a spot, move in/out/beyond the camera, turn both ways, carry objects;
  above objects normally, under an object for cases like opening a book.
- Q3 picture -> owner picks own picture. Q4 visible -> only in its clips.
- Q5 override -> per clip. Q6 turn -> degrees. Q7 carry -> stays where left.
- Q8 layer -> per clip (On top / Under element). Q9 -> off until set, no key.
- Q10 setup -> Resting hand section in the Hand panel; blue row; clip editor like Hand motion.
