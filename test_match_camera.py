"""Match camera (the user): two elements selected, the second one gets the camera of the first one
and its picture comes along; the other elements stay where they were."""
import copy
import json
import os
import tempfile
from tools.temp_folders import temp_folder
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ.setdefault('XDG_CONFIG_HOME', temp_folder())
os.environ.setdefault('STROKESCRIBE_PREVIEW_CACHE', temp_folder())
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import board
from test_copy_paste import Base, pump

A = 9 / 16


def seen(page, view):
    """Where a page is inside what the camera shows (shares of the picture)."""
    return ((page[0] - view[0]) / view[2], (page[1] - view[1]) / view[2], page[2] / view[2])


class MatchTests(unittest.TestCase):
    def near(self, a, b):
        for p, q in zip(a, b): self.assertAlmostEqual(p, q, places=6)

    def test_other_page_the_picture_comes_along_and_the_rest_stays(self):
        s = [dict(transition='Camera move', board=dict(view=[.1, .05, .5])),
             dict(transition='Same page', board=dict(view=[1.2, 0., .8])),
             dict(transition='Camera move'), dict(transition='Cut')]
        f0 = board.frames(s, A); v0 = board.views(s, f0)
        self.assertTrue(board.match_camera(s, 0, 1, A))
        f1 = board.frames(s, A); v1 = board.views(s, f1)
        self.near(v1[1], v0[0])
        self.near(seen(f1[1], v1[1]), seen(f0[1], v0[1]))          # it looks as in its own camera
        for j in (0, 2, 3):
            self.near(f1[j], f0[j]); self.near(v1[j], v0[j])
        json.dumps(s)                                               # it can be saved

    def test_same_page_the_picture_stays(self):
        s = [dict(transition='Same page'), dict(transition='Same page'),
             dict(transition='Cut', board=dict(view=[.1, 0., .4]))]
        f0 = board.frames(s, A); v0 = board.views(s, f0)
        self.assertTrue(board.match_camera(s, 2, 0, A))
        f1 = board.frames(s, A); v1 = board.views(s, f1)
        for p, q in zip(f1, f0): self.near(p, q)
        self.near(v1[0], v0[2]); self.near(v1[1], v0[1])
        self.assertEqual(s[0]['transition'], 'Camera move')         # the camera goes there, no jump

    def test_the_move_between_them_goes_away(self):
        for a, b in ((1, 2), (2, 1)):                               # either way round
            s = [dict(transition='Camera move'), dict(transition='Camera move'),
                 dict(transition='Camera move'), dict(transition='Cut')]
            f0 = board.frames(s, A)
            self.assertTrue(board.match_camera(s, a, b, A))
            self.assertEqual([x['transition'] for x in s], ['Camera move', 'Same page', 'Camera move', 'Cut'])
            f1 = board.frames(s, A)
            for j in (0, a, 3): self.near(f1[j], f0[j])
            self.near(f1[b], f0[a])
        # matched before, with the move still there: matching again takes it away
        s[1]['transition'] = 'Camera move'
        self.assertTrue(board.match_camera(s, 2, 1, A))
        self.assertEqual(s[1]['transition'], 'Same page')
        s[1]['transition'] = 'Fade'                                 # an effect the user chose stays
        self.assertFalse(board.match_camera(s, 2, 1, A))

    def test_already_the_same_changes_nothing(self):
        s = [dict(transition='Same page'), dict(transition='Cut')]
        before = copy.deepcopy(s)
        self.assertFalse(board.match_camera(s, 0, 1, A))
        self.assertEqual(s, before)


class WindowTests(Base):
    def block(self, k, mods=Qt.KeyboardModifier.NoModifier):
        tl = self.w.stage_timeline
        p = tl._item_rect(next(i for i in tl.items if i[0] == k)).center()
        QTest.mouseClick(tl, Qt.MouseButton.LeftButton, mods, QPoint(round(p.x()), round(p.y()))); pump()

    def views(self):
        return board.views(self.w.scenes, self.w.board_frames(), self.w.edited_place())

    def test_select_two_match_undo_save(self):
        w = self.w
        w.refresh(); pump()
        self.block(0)
        self.assertEqual(w.scene_index, 0)
        w.match_camera_button.click()                               # one element only: a message
        self.assertIn('two elements', w.status.text())
        self.block(2, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual((w.scene_index, w.stage_timeline.second_scene), (0, 2))
        before = self.views()
        self.assertNotEqual(tuple(before[0]), tuple(before[2]))
        from PySide6.QtWidgets import QMenu
        menu = QMenu(); w.stage_timeline.match_actions(menu)
        self.assertEqual([x.text()[14:] for x in menu.actions()],
                         ['element 3 gets the camera of element 1', 'element 1 gets the camera of element 3'])
        menu.actions()[0].trigger(); pump()
        after = self.views()
        self.assertTrue(board.same_view(after[0], after[2]))
        self.assertTrue(board.same_view(after[1], before[1]))
        world = w.preview_world(320, 180)                           # what the preview draws with
        self.assertTrue(board.same_view(world.views[0], world.views[2]))
        with tempfile.TemporaryDirectory() as d:                    # saved and opened again
            w.project_path = os.path.join(d, 'x.strokescribe')
            self.assertIsNot(w.save_project(), False)
            w.open_project(w.project_path); pump()
        again = self.views()
        self.assertTrue(board.same_view(again[0], again[2]))

    def test_undo_and_a_plain_click_lets_go(self):
        w = self.w
        w.refresh(); pump()
        self.block(0); self.block(1, Qt.KeyboardModifier.ControlModifier)
        before = self.views()
        self.assertEqual(len(w.timeline_layout().moves), 2)
        self.assertTrue(w.match_camera(1, 0)); pump()               # the other way round
        self.assertEqual(len(w.timeline_layout().moves), 1)         # its camera icon is gone
        self.assertEqual(w.scene_transition.currentText(), 'Same page')
        w.undo(); pump()
        for p, q in zip(self.views(), before): self.assertTrue(board.same_view(p, q))
        w.redo(); pump()
        self.assertTrue(board.same_view(*self.views()[:2]))
        self.block(0); self.block(1, Qt.KeyboardModifier.ControlModifier); self.block(0)
        self.assertIsNone(w.stage_timeline.second_scene)


del Base                                                            # its own tests run in their own file

if __name__ == '__main__':
    unittest.main(verbosity=2)
