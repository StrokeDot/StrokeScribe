"""HENRY II, 2026-12-05 (the owner: the three Hand windows the same): Hand way in and back,
Hand motion and Resting hand each have a Goes out / back tick box; a Hand motion goes there (its
own time, way and path), stays and goes back (or a free ending) or stays where it went."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtWidgets import QApplication, QWidget

APP = QApplication.instance() or QApplication([])
PLACE, SIZE = (0., 0., 100., 100.), (100, 100)


def move(**kw):
    m = dict(start=0., duration=4., how='Steady', path=((1., 0.),), back=False, until=None,
             ways=dict(in_s=1., out_s=1., out=True, how_in='Steady', how_out='Steady', end=None))
    m['ways'].update(kw.pop('ways', {}))
    m.update(kw)
    return m


def at(m, t):
    from frame_render import hand_motion_at
    return hand_motion_at(dict(_hand_moves=(m,)), t, (0., 0.), PLACE, SIZE)


class HandMotionWays(unittest.TestCase):
    def test_goes_there_stays_and_goes_back(self):
        m = move(back=True)
        x, y = at(m, .5)
        self.assertAlmostEqual(x, 50., delta=1); self.assertAlmostEqual(y, 0., delta=1)
        self.assertEqual(at(m, 2.), (100., 0.))                   # stays there
        self.assertAlmostEqual(at(m, 3.5)[0], 50., delta=1)       # on its way back
        self.assertIsNone(at(m, 5.))                              # back where it started (its corner)

    def test_does_not_go_back(self):
        m = move(ways=dict(out=False))
        self.assertEqual(at(m, 3.9), (100., 0.))                  # no way back at the end of the clip
        self.assertEqual(at(m, 9.), (100., 0.))                   # stays where it went

    def test_free_ending(self):
        m = move(path=((1., 0.), (0., 1.)), ways=dict(end='free'))
        self.assertAlmostEqual(at(m, 3.5)[0], 50., delta=1); self.assertAlmostEqual(at(m, 3.5)[1], 50., delta=1)
        self.assertEqual(at(m, 9.), (0., 100.))                   # waits at the red dot

    def test_old_clips_move_as_before(self):
        m = move(path=((.5, 0.), (1., 0.)), line='straight')
        m.pop('ways')
        self.assertAlmostEqual(at(m, 2.)[0], 50., delta=1)        # through its points over the whole clip

    def test_ways_go_through_the_render_options(self):
        import camera_clips, frame_render
        clip = dict(id='m1', kind=camera_clips.MOVE, start=0., duration=4., in_s=1., out_s=1., path=[[1., 0.]],
                    back=False, how='Steady', ways=dict(out=False, how_in='Steady', path_in=[[.5, .2]]))
        sig = camera_clips.hand_signature([clip])
        moves = frame_render._moves_of(dict(hand_away=sig))
        self.assertEqual(moves[0]['ways']['out'], False)
        self.assertEqual(moves[0]['ways']['path_in'], ((.5, .2),))
        self.assertEqual(camera_clips.hand_moves([clip])[0]['ways']['in_s'], 1.)


class GoesOutTickBox(unittest.TestCase):
    def dialog(self, **values):
        import app
        owner = QWidget()
        base = dict(go=1., back=1., how_in='Smooth', how_out='Smooth', paths={})
        base.update(values)
        ui = app.Window.hand_ways_dialog(owner, 'test', base, lambda *a: False)
        self.addCleanup(owner.deleteLater)
        return ui

    def test_not_ticked_greys_the_way_back(self):
        ui = self.dialog(out=False)
        self.assertFalse(ui['out_on'].isChecked())
        self.assertFalse(ui['back'].isEnabled()); self.assertFalse(ui['ends'].isEnabled())
        ui['out_on'].setChecked(True)
        self.assertTrue(ui['back'].isEnabled()); self.assertTrue(ui['out_path'].isEnabled())

    def test_windows_without_it_are_as_before(self):
        ui = self.dialog()
        self.assertIsNone(ui['out_on'])
        self.assertTrue(ui['back'].isEnabled())

    def test_a_changed_path_is_custom(self):
        # the owner: change the path in Edit path and its shape says Custom (the speed stays)
        ui = self.dialog(how_out='Curve + Steady', paths={'out': [(.5, -.2)]})
        how = ui['how_out']
        self.assertEqual(how.shape.currentText(), 'Custom')
        self.assertEqual(how.speed.currentText(), 'Steady')
        self.assertEqual(how.currentText(), 'Curve + Steady')            # stored as before
        self.assertFalse(ui['bend_out'].isEnabled())                      # Turn bends presets only
        self.assertNotEqual(ui['how_in'].shape.currentText(), 'Custom')
        how.shape.setCurrentText('Straight')                              # back to a preset
        self.assertNotIn('out', ui['paths'])
        self.assertEqual(how.currentText(), 'Steady')
        self.assertTrue(ui['bend_out'].isEnabled())

    def test_dragging_the_red_dot_makes_a_free_ending(self):
        import app, glide_path_dialog

        def edit(which, style, bend, keys):           # Edit path: the red dot was dragged
            glide_path_dialog.GlidePathDialog.last_moved = (False, True)
            return None
        owner = QWidget(); self.addCleanup(owner.deleteLater)
        ui2 = app.Window.hand_ways_dialog(owner, 'test', dict(go=1., back=1., paths={}), edit)
        self.assertIsNone(ui2['ends'].currentData())
        ui2['out_path'].click()
        self.assertEqual(ui2['ends'].currentData(), 'free')
        ui2['in_path'].click()                                             # the way in: Ends untouched
        self.assertEqual(ui2['ends'].currentData(), 'free')

    def test_resting_hand_ends_has_no_stay_choice(self):
        import rest_hands
        self.assertNotIn('stay', [d for _, d in rest_hands.ENDS_WAYS])


if __name__ == '__main__':
    unittest.main()
