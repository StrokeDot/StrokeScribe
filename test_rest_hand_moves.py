"""SPEC-001 part 2 (HENRY II, 2026-12-04): the resting hand (the owner's left hand) moves along
a path (also past the page's edge), turns, carries an element, goes under one element, sits on
its own blue timeline row and is seen only during its clips."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtWidgets import QApplication, QSlider
from PySide6.QtGui import QImage, QColor, QTransform

import overlays
import rest_hands

APP = QApplication.instance() or QApplication([])
W, H = 1000, 500


def red_png():
    img = QImage(40, 40, QImage.Format.Format_ARGB32)
    img.fill(QColor('red'))
    return rest_hands.png_data(img)


def hand(**kw):
    item = rest_hands.new(red_png(), 'test', start=10., duration=4.)
    item.pop('glide')                                                   # an old clip unless given
    item.update(effect_in='None', effect_out='None', x=.2, y=.5, size=.1)
    item.update(kw)
    return item


class MotionTests(unittest.TestCase):
    def test_moves_along_its_path_and_keeps_the_last_point(self):
        h = hand(path=[[1.2, .5]], how='Steady')
        self.assertEqual(rest_hands.motion(h, 10., W, H), (0., 0., 0.))
        dx, dy, turn = rest_hands.motion(h, 12., W, H)
        self.assertAlmostEqual(dx, 500., delta=1); self.assertAlmostEqual(dy, 0., delta=1)
        self.assertAlmostEqual(rest_hands.motion(h, 13.99, W, H)[0], 1000., delta=5)

    def test_turns_clockwise_and_counter_clockwise(self):
        self.assertAlmostEqual(rest_hands.motion(hand(turn=90), 14., W, H)[2], 90.)
        self.assertAlmostEqual(rest_hands.motion(hand(turn=-45), 14., W, H)[2], -45.)
        self.assertEqual(rest_hands.motion(hand(), 12., W, H), (0., 0., 0.))   # old clips: still

    def test_the_move_is_between_comes_in_and_goes_out(self):
        h = hand(path=[[.8, .5]], how='Steady', effect_in='Fade', in_seconds=1., effect_out='Fade', out_seconds=1.)
        self.assertEqual(rest_hands.window(h), (11., 13.))
        self.assertEqual(rest_hands.motion(h, 10.5, W, H)[0], 0.)

    def test_when_it_ends(self):
        out = hand(path=[[1.3, .5]])
        self.assertFalse(rest_hands.gone(out, 13.))
        self.assertTrue(rest_hands.gone(out, 14.))                     # auto: off the page
        self.assertFalse(rest_hands.gone(dict(out, ends='page'), 14.))
        on = hand(path=[[.6, .5]])
        self.assertFalse(rest_hands.gone(on, 14.))                     # auto: on the page
        self.assertTrue(rest_hands.gone(dict(on, ends='out'), 14.))

    def test_seen_only_during_its_clip(self):
        h = hand(_until=60.)
        self.assertIsNotNone(overlays.state_at(h, 13.))
        self.assertIsNone(overlays.state_at(h, 20.))
        self.assertEqual(overlays.shown_until(h), 14.)

    def test_drawn_past_the_page_edge(self):
        """The page is a smaller box on the screen (camera zoomed out): the hand that went past
        the page's right edge is still drawn there (not cut at the page's edge)."""
        out = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied); out.fill(0)
        h = hand(path=[[1.15, .5]], how='Steady', ends='page')
        overlays.paint(out, [h], 14., hands=False, size=(W, H), transform=QTransform(.5, 0, 0, .5, 250, 125))
        # 1.15 of the page: 250 + .5 * 1150 = 825 px on the screen
        self.assertGreater(QColor(out.pixel(825, 250)).alpha(), 200)


class KeyframeTests(unittest.TestCase):
    """The owner: keyframes remember place, turn and size (Hand motion's points, with more)."""
    def test_each_keyframe_has_its_turn_and_size(self):
        h = hand(path=[[.4, .5, 90., 1.], [.6, .5, 90., 2.]], how='Steady', line='straight')
        dx, dy, turn, size = rest_hands.pose_at(h, 12., W, H)          # half way: at the first keyframe
        self.assertAlmostEqual(dx, 200., delta=1); self.assertAlmostEqual(turn, 90., delta=.5)
        self.assertAlmostEqual(size, 1., delta=.01)
        self.assertAlmostEqual(rest_hands.pose_at(h, 14., W, H)[3], 2.)
        self.assertAlmostEqual(rest_hands.key_time(h, 1), 12., delta=.01)

    def test_old_clip_turn_still_works(self):
        h = hand(path=[[.6, .5], [1., .5]], turn=60, how='Steady')
        self.assertAlmostEqual(rest_hands.pose_at(h, 14., W, H)[2], 60.)
        self.assertEqual(rest_hands.keyframes(h), [(0., 1.), None, (60., 1.)])

    def test_size_is_drawn(self):
        out = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied); out.fill(0)
        h = hand(path=[[.5, .5, 0., 3.]], how='Steady', x=.5, size=.04)      # 40 px -> 120 px
        overlays.paint(out, [h], 14., hands=False)
        self.assertGreater(QColor(out.pixel(555, 250)).alpha(), 200)


class WayInStayOutTests(unittest.TestCase):
    """The owner: comes in (its own time), stays, goes out (its own time) or does not go out."""
    def ways(self, **g):
        return hand(glide=dict(dict(in_s=1., out_s=1., how_in='Steady', how_out='Steady'), **g), x=.5, y=.5)

    def test_comes_in_from_below_stays_and_goes_out(self):
        h = self.ways()                                                 # 10..11 in, 11..13 stays, 13..14 out
        self.assertGreater(rest_hands.pose_at(h, 10., W, H)[1], 250.)   # below the page
        self.assertEqual(rest_hands.pose_at(h, 12., W, H)[:2], (0., 0.))
        self.assertGreater(rest_hands.pose_at(h, 13.99, W, H)[1], 250.)
        self.assertEqual(rest_hands.window(h), (11., 13.))

    def test_does_not_go_out(self):
        h = self.ways(end='stay')
        self.assertEqual(rest_hands.pose_at(h, 13.99, W, H)[:2], (0., 0.))
        self.assertEqual(rest_hands.window(h), (11., 14.))

    def test_free_beginning_and_ending(self):
        h = self.ways(start='free', end='free')
        h['glide'].update({'from': [-.2, .5], 'to': [1.2, .5]})
        self.assertAlmostEqual(rest_hands.pose_at(h, 10., W, H)[0], -700., delta=1)
        self.assertAlmostEqual(rest_hands.pose_at(h, 14., W, H)[0], 700., delta=1)

    def test_old_clip_effects_become_its_ways(self):
        old = hand(effect_in='Slide from bottom', in_seconds=.6, effect_out='None')
        g = rest_hands.glide_of(old)
        self.assertEqual((g['in_s'], g['end']), (.6, 'stay'))
        self.assertNotIn('glide', old)                                   # nothing changes until saved

    def test_new_clips_have_their_own_ways(self):
        n = rest_hands.new(red_png(), 'x')
        self.assertEqual((n['effect_in'], n['glide']['in_s'], n['glide']['out_s']), ('None', .8, .8))


class CarryTests(unittest.TestCase):
    def test_carried_element_turns_around_the_hand_and_stays(self):
        h = hand(x=.5, y=.5, turn=90, carry='s1', id='h1')
        sticker = dict(id='s1', kind='image', x=.6, y=.5, start=0., duration=30.)
        rest_hands.mark_carried([h, sticker])
        self.assertEqual(len(sticker['_carried']), 1)
        self.assertEqual(rest_hands.carried(sticker, 9., W, H), (0., 0., 0.))
        for t in (14., 25.):                                           # stays where it was left
            dx, dy, turn = rest_hands.carried(sticker, t, W, H)
            self.assertAlmostEqual(dx, -100., delta=.5); self.assertAlmostEqual(dy, 100., delta=.5)
            self.assertAlmostEqual(turn, 90.)

    def test_carried_element_moves_with_the_hand(self):
        h = hand(path=[[.5, .5]], carry='s1', id='h1')                 # .3 of the page to the right
        sticker = dict(id='s1', kind='image', x=.25, y=.5)
        rest_hands.mark_carried([h, sticker])
        self.assertAlmostEqual(rest_hands.carried(sticker, 20., W, H)[0], 300., delta=1)

    def test_no_carry_no_mark(self):
        sticker = dict(id='s1', kind='image', _carried=[{}])
        rest_hands.mark_carried([hand(), sticker])
        self.assertNotIn('_carried', sticker)


class LayerTests(unittest.TestCase):
    def test_under_one_element(self):
        elements = [dict(uid='a'), dict(uid='b'), dict(uid='c')]
        h = hand(layer='element', under='b', under_k=1)
        order = {0: (0, 0), 1: (0, 1), 2: (1, 2)}
        self.assertFalse(rest_hands.goes_under(h, 0, order, elements, {}))
        self.assertTrue(rest_hands.goes_under(h, 1, order, elements, {}))
        self.assertTrue(rest_hands.goes_under(h, 2, order, elements, {}))

    def test_old_layers_unchanged(self):
        self.assertTrue(rest_hands.goes_under(hand(layer='under'), 0, {0: (0, 0)}, [{}], {0: 0}))
        self.assertFalse(rest_hands.goes_under(hand(layer='over'), 0, {0: (0, 0)}, [{}], {0: 0}))


class FollowTests(unittest.TestCase):
    def test_new_clip_carries_on_from_the_one_before(self):
        a = hand(path=[[.7, .4]], turn=30, rotation=10)
        b = hand(start=14.2)
        self.assertIs(rest_hands.previous([a, b], b), a)
        f = rest_hands.follow(a)
        self.assertEqual((f['x'], f['y'], f['rotation'], f['start'], f['effect_in']), (.7, .4, 40., 14., 'None'))
        self.assertIsNone(rest_hands.previous([a, hand(start=20.)], hand(start=20.)))


class RowTests(unittest.TestCase):
    def test_resting_hand_row_between_hand_and_fixed_camera(self):
        from studio_workspace import StageTimeline
        t = StageTimeline(QSlider()); t.resize(900, 300)
        t.items = [(0, 'A', 0., 20., 0, None)]; t.moves = []
        t.overlays = [hand()]
        hand_row, rest, fixed = t._hand_row(), t._rest_row(), t._fixed_row()
        self.assertLess(hand_row.top(), rest.top()); self.assertLess(rest.top(), fixed.top())
        self.assertFalse(rest.intersects(fixed)); self.assertFalse(rest.intersects(hand_row))
        r = t._overlay_rect(t.overlays[0])
        self.assertTrue(rest.intersects(r))
        item, part = t._overlay_at(r.center())
        self.assertIs(item, t.overlays[0])


if __name__ == '__main__':
    unittest.main()
