"""exp.72 (the user): Preview: Whole video sets the hands of the whole video; This element sets
an exception for that element only, and the exception wins."""
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ.setdefault('XDG_CONFIG_HOME', tempfile.mkdtemp())
os.environ.setdefault('STROKESCRIBE_PREVIEW_CACHE', tempfile.mkdtemp())
from PySide6.QtWidgets import QApplication

import hand_scope

APP = QApplication.instance() or QApplication([])


class Rules(unittest.TestCase):
    def test_old_project_keeps_what_differs(self):
        self.assertEqual(hand_scope.own_from({'move_hand': True, 'showhand': True},
                                             {'move_hand': False, 'showhand': True}), {'move_hand': True})

    def test_element_without_own_follows_the_video(self):
        settings = {'move_hand': False, 'showhand': True, 'hand_own': {'showhand': True}}
        hand_scope.apply_to(settings, {'move_hand': True, 'showhand': False})
        self.assertEqual((settings['move_hand'], settings['showhand']), (True, True))

    def test_same_as_video_is_no_exception(self):
        own = {'move_hand': True}
        hand_scope.set_own(own, {'move_hand': False}, 'move_hand', False)
        self.assertEqual(own, {})


class OneElement(unittest.TestCase):
    def setUp(self):
        from app import Window
        from engine import import_svg
        self.w = Window(); self.w.show(); self.w.resize(1500, 950)
        self.w.set_drawing(import_svg('samples/drawing.svg'))
        self.w.fill_scenes()
        self.w.settings_state()

    def tearDown(self):
        self.w.close()

    def test_this_element_exception_wins_in_whole_video(self):
        w = self.w
        video = w.hand_general['move_hand']
        w.preview_scope.setCurrentIndex(0)                  # This element
        w.move_hand.setChecked(not video)
        self.assertEqual(w.settings_state()['move_hand'], (not video))
        w.preview_scope.setCurrentIndex(1)                  # Whole video: the video's setting shows
        self.assertEqual(w.move_hand.isChecked(), video)
        self.assertEqual(w.settings_state()['move_hand'], (not video))   # the element keeps its own
        w.preview_scope.setCurrentIndex(0)
        self.assertEqual(w.move_hand.isChecked(), (not video))
        w.hand_scope_use_video()
        self.assertEqual(w.settings_state()['move_hand'], video)

    def test_whole_video_change_reaches_the_element(self):
        w = self.w
        w.preview_scope.setCurrentIndex(1)
        before = w.showhand.isChecked()
        w.showhand.setChecked(not before)
        self.assertEqual(w.hand_general['showhand'], (not before))
        self.assertEqual(w.settings_state()['showhand'], (not before))


if __name__ == '__main__':
    unittest.main()
