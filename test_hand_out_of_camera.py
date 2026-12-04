"""SPEC-001 part 1 (HENRY II, 2026-12-04): a hand parked outside the page stays out of the
camera's view (the owner's NewBook: Hand motion 31-34 s, then a camera move at 34.3 s brought
the hand back and slid it to its corner)."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import QRectF

import camera_clips
import frame_render

APP = QApplication.instance() or QApplication([])
W, H = 1600, 900
# the owner's clip: ends just past the right edge of the page, does not go back
PATH = ((0.8205, 0.9153), (0.9723, 0.9153), (1.0946, 0.6664), (1.0033, 0.4175))


def clip(ends=None, path=PATH):
    c = dict(id='m', kind=camera_clips.MOVE, start=31.0, duration=3.0, path=path, back=False,
             how='Smooth', side='Right')
    if ends:
        c['ends'] = ends
    return c


def options(c, hands=()):
    hand = QImage(200, 300, QImage.Format.Format_ARGB32)
    hand.fill(QColor('red'))
    return {'hand': hand, 'hand_scale': .18, 'anchor': (.1, .1),
            '_hand_moves': camera_clips.hand_moves([c], hands)}


def visible(rect):
    return rect.intersects(QRectF(0, 0, W, H))


class OutOfCameraTests(unittest.TestCase):
    # the camera zoomed out: the page is a smaller box in the middle of the screen
    ZOOMED_OUT = (400., 225., 800., 450.)
    CAMERA_MOVE = ((34.32, 1.2, 'camera'),)        # a camera-only element at 34.32 s

    def test_parked_outside_page_stays_out_when_camera_zooms_out(self):
        rect = frame_render.rest_rect(W, H, options(clip()), seconds=36., place=self.ZOOMED_OUT)
        self.assertFalse(visible(rect), rect)

    def test_camera_move_does_not_bring_it_back_to_its_corner(self):
        opts = options(clip(), self.CAMERA_MOVE)
        for t in (34.5, 35.0, 35.6, 40.0):
            rect = frame_render.rest_rect(W, H, opts, seconds=t, place=self.ZOOMED_OUT)
            self.assertFalse(visible(rect), (t, rect))

    def test_next_drawing_hand_still_takes_it_back(self):
        opts = options(clip(), ((38.0, 1.0),))     # a drawing's hand at 38 s
        self.assertIsNone(frame_render.hand_motion_at(opts, 40., (0, 0), None, (W, H)))

    def test_stays_with_the_page_keeps_old_behaviour(self):
        rect = frame_render.rest_rect(W, H, options(clip('page')), seconds=36., place=self.ZOOMED_OUT)
        self.assertTrue(visible(rect))
        self.assertIsNotNone(camera_clips.parked_glide(clip('page'), self.CAMERA_MOVE))

    def test_auto_on_the_page_stays_with_the_page(self):
        inside = ((0.5, 0.5), (0.6, 0.6))
        rect = frame_render.rest_rect(W, H, options(clip(path=inside)), seconds=36., place=self.ZOOMED_OUT)
        self.assertTrue(visible(rect))

    def test_stays_out_of_camera_pushes_a_page_spot_out(self):
        inside = ((0.5, 0.5), (0.9, 0.6))          # nearest edge: right
        rect = frame_render.rest_rect(W, H, options(clip('out', inside)), seconds=36., place=self.ZOOMED_OUT)
        self.assertFalse(visible(rect), rect)
        self.assertGreaterEqual(rect.x(), W)

    def test_out_side(self):
        self.assertEqual(camera_clips.out_side(clip()), 'Right')
        self.assertIsNone(camera_clips.out_side(clip('page')))
        self.assertIsNone(camera_clips.out_side(dict(clip(), back=True)))
        self.assertEqual(camera_clips.out_side(clip(path=((.5, .5), (.4, -.2)))), 'Top')
        self.assertEqual(camera_clips.out_side(clip('out', ((.5, .5), (.1, .5)))), 'Left')


if __name__ == '__main__':
    unittest.main()
