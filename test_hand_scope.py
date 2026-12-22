"""exp.72 (the user): Preview: Whole video sets the hands of the whole video; This element sets
an exception for that element only, and the exception wins."""
import os
from tools.temp_folders import temp_folder
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ.setdefault('XDG_CONFIG_HOME', temp_folder())
os.environ.setdefault('STROKESCRIBE_PREVIEW_CACHE', temp_folder())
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


    def test_older_project_gets_the_videos_rest_and_eraser(self):
        old = {'hand_rest': False, 'eraser_hand_size': 20.}
        hand_scope.migrate_project([old], {'hand_rest': True, 'eraser_hand_size': 45.})
        self.assertEqual(old, {'hand_rest': True, 'eraser_hand_size': 45.})

    def test_export_waits_only_for_elements_with_resting_hand(self):
        import scenes
        from types import SimpleNamespace as N
        lay = N(items=[N(k=0, start=0.), N(k=1, start=2.)], moves=())
        two = [dict(state={'settings': {'hand_rest': True, 'hand_rest_travel': 1.}}),
               dict(state={'settings': {'hand_rest': False}})]
        self.assertEqual(scenes.export_hand_starts(two, lay, {}), ((0., 1.),))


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

    def test_eraser_and_rest_exception(self):
        w = self.w
        w.preview_scope.setCurrentIndex(0)                  # This element
        w.eraser_hand_size.setValue(70)
        w.hand_rest.setChecked(not w.hand_general['hand_rest'])
        w.preview_scope.setCurrentIndex(1)                  # Whole video
        self.assertAlmostEqual(w.eraser_tool()['size'], .70)
        self.assertEqual(w.hand_rest_settings()['hand_rest'], (not w.hand_general['hand_rest']))
        self.assertIn('Eraser hand', w.hand_scope_note.text())

    def test_only_hand_settings_are_the_videos(self):
        w = self.w
        w.duration.setValue(w.duration.value() + 1); w.settings_state(); w.refresh()
        self.assertEqual(set(w.hand_general) - set(hand_scope.HAND_KEYS), set())

    def test_whole_video_change_reaches_the_element(self):
        w = self.w
        w.preview_scope.setCurrentIndex(1)
        before = w.showhand.isChecked()
        w.showhand.setChecked(not before)
        self.assertEqual(w.hand_general['showhand'], (not before))
        self.assertEqual(w.settings_state()['showhand'], (not before))


if __name__ == '__main__':
    unittest.main()
