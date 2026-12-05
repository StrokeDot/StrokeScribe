"""HENRY II, 2026-12-05 (the owner: during a camera move, a hand that was not there when it began
must not show; one that was there stays where it is). The owner's case: a Hand motion takes the
hand out past the right edge of the page while the camera pans right; the page slid left and
brought the hand in from the edge."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])
W, H = 200, 100


def hand():
    img = QImage(40, 40, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor('red'))
    return img


def options(spot, move=None):
    o = dict(hand=hand(), hand_scale=.2, anchor=(0., 0.), _wait_tip=spot)
    if move:
        o['_camera_move'] = move
    return o


def painted(o, seconds, place):
    from frame_render import paint_rest_hand
    frame = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    frame.fill(0)
    out = paint_rest_hand(frame, o, seconds, place)
    return any(out.pixelColor(x, y).alpha() for x in range(0, W, 4) for y in range(0, H, 4))


class HandDuringCameraMove(unittest.TestCase):
    PAGE_BEFORE = (0., 0., W, H)           # when the move begins, the page fills the screen
    PAGE_NOW = (-120., 0., W, H)           # the camera panned right: the page slid left

    def test_not_seen_when_it_began_stays_unseen(self):
        o = options((1.05, .5), (10., 11.2, self.PAGE_BEFORE))           # just past the right edge
        self.assertFalse(painted(o, 10.6, self.PAGE_NOW))

    def test_seen_when_it_began_stays_on_its_spot(self):
        o = options((.7, .5), (10., 11.2, self.PAGE_BEFORE))
        self.assertTrue(painted(o, 10.6, (-60., 0., W, H)))

    def test_after_the_move_as_before(self):
        o = options((1.05, .5), (10., 11.2, self.PAGE_BEFORE))
        self.assertTrue(painted(o, 11.5, self.PAGE_NOW))
        self.assertTrue(painted(options((1.05, .5)), 10.6, self.PAGE_NOW))   # no move given: as before


if __name__ == '__main__':
    unittest.main()
