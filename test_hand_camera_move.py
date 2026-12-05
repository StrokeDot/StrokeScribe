"""HENRY II, 2026-12-05 (the owner: during a camera move, a hand that was not there when it began
must not show; one that was there stays where it is). The owner's case: a Hand motion takes the
hand out past the right edge of the page while the camera pans right; the page slid left and
brought the hand in from the edge. Only the see-through margin of the hand's picture was inside
the screen when the move began: that does not count as seen."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])
W, H = 200, 100
PAGE_BEFORE = (0., 0., W, H)           # when the move begins, the page fills the screen
PAGE_NOW = (-120., 0., W, H)           # the camera panned right: the page slid left


def hand():
    """A hand picture whose right quarter is the hand; the rest is see-through."""
    img = QImage(40, 40, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    for x in range(30, 40):
        for y in range(40):
            img.setPixelColor(x, y, QColor('red'))
    return img


def options(spot, move=None):
    return dict(hand=hand(), hand_scale=.2, anchor=(0., 0.), _wait_tip=spot, _camera_move=move)


def layer(o, seconds, place):
    from frame_render import paint_rest_hand
    frame = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    frame.fill(0)
    return paint_rest_hand(frame, o, seconds, place)


def seen(o, seconds, place):
    from frame_render import hand_seen
    return hand_seen(layer(o, seconds, place))


class HandDuringCameraMove(unittest.TestCase):
    def test_only_its_see_through_margin_inside_is_not_seen(self):
        self.assertFalse(seen(options((.98, .5)), 10., PAGE_BEFORE))     # the owner's case
        self.assertTrue(seen(options((.7, .5)), 10., PAGE_BEFORE))

    def test_not_seen_when_it_began_stays_unseen(self):
        self.assertTrue(seen(options((.98, .5)), 10.6, PAGE_NOW))        # it popped in (the bug)
        self.assertFalse(seen(options((.98, .5), (10., 11.2, False)), 10.6, PAGE_NOW))

    def test_seen_when_it_began_stays_on_its_spot(self):
        self.assertTrue(seen(options((.7, .5), (10., 11.2, True)), 10.6, (-60., 0., W, H)))

    def test_after_the_move_as_before(self):
        self.assertTrue(seen(options((.98, .5), (10., 11.2, False)), 11.5, PAGE_NOW))


if __name__ == '__main__':
    unittest.main()
