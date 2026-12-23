"""HENRY II: panels, pages and the memory warning move without jumps (motions switched on by hand here)."""
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtCore import QObject
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QSplitter, QToolButton, QVBoxLayout, QWidget

APP = QApplication.instance() or QApplication([])
import create_image_stream as stream
import smooth
import workspace_layout
from test_ai_resources import pumped
import test_source_ai_lifecycle as fixture


class MemorySettings:
    def __init__(self, *a): self.kept = {}
    def value(self, key, default=None, type=None): return self.kept.get(key, default)
    def setValue(self, key, value): self.kept[key] = value


class SidebarTests(unittest.TestCase):
    def setUp(self):
        with patch.object(workspace_layout, 'QSettings', MemorySettings):
            self.owner = QWidget(); row = QHBoxLayout(self.owner); self.split = QSplitter(); row.addWidget(self.split)
            sides = []
            for low in (225, 390, 270):
                panel = QWidget(); QVBoxLayout(panel).addWidget(QLabel('words')); panel.setMinimumWidth(low)
                self.split.addWidget(panel); sides.append(panel)
            self.lay = workspace_layout.SidebarController(self.owner, self.split, sides[0], sides[2],
                                                          QToolButton(self.owner), QToolButton(self.owner))
        self.lay.expanded = {'source': False, 'inspector': False}
        self.owner.resize(1500, 600); self.owner.show()
        for _ in range(3): APP.processEvents()
        self.lay.animate = True

    def tearDown(self):
        self.owner.close(); self.owner.deleteLater()

    def test_opening_starts_gently_and_closing_reaches_zero(self):
        self.lay.set_expanded('inspector', True)
        self.lay._slide.setCurrentTime(16)
        self.assertLess(self.split.sizes()[2], 12)
        self.assertTrue(pumped(lambda: self.lay._slide is None))
        self.assertAlmostEqual(self.split.sizes()[2], 330, delta=3)
        self.lay.set_expanded('inspector', False)
        self.assertTrue(pumped(lambda: self.lay._slide is None))
        self.assertTrue(self.split.widget(2).isHidden()); self.assertEqual(self.split.widget(2).minimumWidth(), 270)

    def test_a_second_click_goes_on_from_where_it_is(self):
        self.lay.set_expanded('inspector', True); self.lay._slide.setCurrentTime(125)
        half = self.split.sizes()[2]; self.assertTrue(60 < half < 280, half)
        self.lay.set_expanded('source', True)               # the other side: this one does not snap open
        self.assertAlmostEqual(self.split.sizes()[2], half, delta=12)
        self.lay._slide.setCurrentTime(125); half = self.split.sizes()[2]
        self.lay.set_expanded('inspector', False)           # and turned round
        self.assertAlmostEqual(self.split.sizes()[2], half, delta=12)
        self.assertTrue(pumped(lambda: self.lay._slide is None))
        self.assertEqual(self.lay.widths, {'source': 290, 'inspector': 330}, 'A halfway width is not remembered')
        self.assertAlmostEqual(self.split.sizes()[0], 290, delta=3); self.assertTrue(self.split.widget(2).isHidden())
        self.assertEqual(self.lay._frozen, {})


class PaperTests(unittest.TestCase):
    def test_paper_is_made_once_while_the_size_changes(self):
        from app import Canvas
        made = []

        def paper(name, w, h):
            made.append((w, h)); image = QImage(w, h, QImage.Format.Format_RGB32); image.fill(0xffffff); return image
        c = Canvas(); c.frame = QImage(1600, 900, QImage.Format.Format_ARGB32); c.frame.fill(0); c.background = 3
        with patch('backgrounds.texture_qimage', paper):
            for width in range(900, 1000, 10):
                c.resize(width, 700); c.grab()
            self.assertEqual(len(made), 1)
            self.assertTrue(pumped(lambda: c._texture_sharp, 2)); c.grab()
            self.assertEqual(len(made), 2); last = made[-1]
            c.background = 4; c.grab()                      # another paper is never a stretched old one
            self.assertEqual(made[-1], last); self.assertEqual(len(made), 3)


class SmoothTests(unittest.TestCase):
    def test_strip_opens_closes_and_can_turn_round(self):
        top = QWidget(); box = QVBoxLayout(top); strip = QWidget(); QVBoxLayout(strip).addWidget(QLabel('a\nb\nc'))
        box.addWidget(strip); box.addStretch(1); strip.hide(); top.resize(300, 300); top.show()
        with patch.object(smooth, 'ON', True):
            smooth.unfold(strip); self.assertFalse(strip.isHidden()); self.assertEqual(strip.maximumHeight(), 0)
            strip._smooth_strip.setCurrentTime(125); half = strip.maximumHeight()
            smooth.fold(strip); smooth.unfold(strip); self.assertTrue(0 < half < 200)
            self.assertTrue(pumped(lambda: strip._smooth_strip is None))
            self.assertEqual(strip.maximumHeight(), smooth.ANY_HEIGHT)
            smooth.fold(strip); self.assertTrue(pumped(strip.isHidden))
        top.close()

    def test_fade_leaves_nothing_behind(self):
        page = QWidget(); page.resize(200, 100); page.show()
        with patch.object(smooth, 'ON', True):
            smooth.fade(page); second = smooth.fade(page)
            self.assertIs(page._smooth_fade, second)
            self.assertTrue(pumped(lambda: page._smooth_fade is None))
        self.assertIsNone(smooth.fade(page), 'Off in the test harness')


class CreateImageTests(unittest.TestCase):
    tearDown = fixture.AILifecycleTests.tearDown

    def setUp(self):
        fixture.AILifecycleTests.setUp(self)

    def test_window_fades_in_and_out_and_really_closes(self):
        d = self.dialog; ended = []; d.finished.connect(ended.append)
        with patch.object(smooth, 'ON', True):
            d.done(1); d.done(0)                            # a second click changes nothing
            self.assertTrue(d.isVisible()); self.assertTrue(pumped(lambda: not d.isVisible()))
            self.assertEqual(ended, [1])
            d.show(); self.assertTrue(pumped(lambda: d.windowOpacity() == 1.))

    def test_picture_moves_in_the_same_frame_as_the_panel(self):
        d = self.dialog; d.resize(1180, 820); APP.processEvents()
        for opening in (True, False):
            d.show_settings(opening)
            for at in (60, 125, 200, 250):
                d.settings_motion.setCurrentTime(at)
                self.assertLessEqual(d.empty.width(), d.stream.viewport().width())
                before = d.empty.size(); d._fit_turns(); self.assertEqual(d.empty.size(), before)
        self.assertEqual(d.tools.maximumHeight(), smooth.ANY_HEIGHT)

    def test_warning_opens_and_follows_the_memory(self):
        import ai_models
        d = self.dialog
        turn = d._add_turn(dict(task='generate', model='qwen_image_2512', variant='q4', prompt='x', images=[],
                                size='Wide 16:9', strength=60, seed=1))
        d.running_turn = turn; size = d._size_of(ai_models.QWEN_IMAGE, ai_models.QWEN_IMAGE.variants[0])
        with patch('ai_resources.quick_probe', return_value=dict(gpu_gb=9., ram_gb=14.)):
            d.offer_smaller(size, None); d.on_failed('Not started, to protect your PC')
            self.assertTrue(turn.problem.isHidden()); self.assertFalse(turn.warning.isHidden())
            self.assertTrue(pumped(lambda: turn.warning.height() == stream.MemoryWarning.TALL))
            self.assertIn('Not enough', turn.warning.accessibleName())
        with patch('ai_resources.quick_probe', return_value=dict(gpu_gb=14.8, ram_gb=40.)):
            d.measure_vram()                                # Blender was closed
        self.assertIn('There is room', turn.warning.accessibleName()); turn.warning.grab()
        self.assertEqual(turn.state, 'error', 'Nothing starts by itself'); self.assertIsNone(d.worker)

    def _refused(self, d):
        import ai_models
        turn = d._add_turn(dict(task='generate', model='qwen_image_2512', variant='q4', prompt='x', images=[],
                                size='Wide 16:9', strength=60, seed=1))
        d.running_turn = turn; turn.start(); APP.processEvents()
        return turn, d._size_of(ai_models.QWEN_IMAGE, ai_models.QWEN_IMAGE.variants[0])

    def test_place_folds_into_the_warning(self):
        d = self.dialog; turn, size = self._refused(d); tall = turn.picture.height()
        with patch.object(smooth, 'ON', True), \
                patch('ai_resources.quick_probe', return_value=dict(gpu_gb=9., ram_gb=14.)):
            d.offer_smaller(size, None); d.on_failed('Not started')
            w = turn.warning; w.clock.stop()
            self.assertTrue(turn.picture.isHidden()); self.assertEqual(w.height(), tall, 'The first frame is just as tall')
            seen = [tall]
            while w.shown < 1.:
                w.advance(.016); seen.append(w.height()); w.grab()
            self.assertEqual(seen, sorted(seen, reverse=True)); self.assertEqual(seen[-1], w.TALL)
            self.assertLess(max(a - b for a, b in zip(seen, seen[1:])), (tall - w.TALL) * .08, 'No jump')
            for _ in range(250): w.advance(.016)
            self.assertEqual(w.level, 23.)
            self.assertFalse(w.clock.isActive(), 'At rest it costs nothing')

    def test_stop_closes_the_place_and_shows_why(self):
        d = self.dialog; turn, _ = self._refused(d); tall = turn.picture.height()
        with patch.object(smooth, 'ON', True):
            turn.fail('Stopped.')
            self.assertEqual(turn.picture.height(), tall); self.assertFalse(turn.problem.isHidden())
            d._fit_turns(); self.assertEqual(turn.picture.height(), tall, 'A resize does not open it again')
            self.assertTrue(pumped(lambda: turn.picture.isHidden())); self.assertFalse(turn.picture.clock.isActive())

    def test_progress_glides_and_a_ready_picture_is_not_read_again(self):
        p = stream.Picture('running'); p.show(); clock = [100.]
        with patch.object(stream.time, 'monotonic', lambda: clock[0]):
            p.last = clock[0]; p.percent, p.text = 50, 'Generating 50%'; rings = []
            for _ in range(200):
                clock[0] += .016; p._glide(); rings.append(p.ring)
            self.assertLess(rings[0], 3); self.assertEqual(rings, sorted(rings)); self.assertAlmostEqual(rings[-1], 50, delta=.2)
            p.text = 'Generating 60%'; p._glide(); self.assertEqual(p.swap, 1., 'Only the number changed')
            p.text = 'Completed'; p._glide(); self.assertEqual(p.swap, 0.)
        made = QImage(40, 30, QImage.Format.Format_RGB32); made.fill(255)
        p.finish('nowhere.png', image=made); self.assertEqual(p.pixmap().width(), 40)
        self.assertLess(p.shown, .5); self.assertTrue(pumped(lambda: p.shown == 1.)); self.assertFalse(p.clock.isActive())
        p.close()


if __name__ == '__main__':
    unittest.main()
