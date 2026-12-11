"""exp.72 (the user: "you just draw the paint and then you finish with the zigzag"): Finish with
a sweep. The colour pass lays the colour in lighter, the sweep (the last third of the paint
time) brings it to full colour; the pencil sketch takes a third of the paint time."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
import numpy as np
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


class FinishSweep(unittest.TestCase):
    def setUp(self):
        from PIL import Image, ImageDraw
        from adaptive_hand import qimage
        from engine import Drawing, Stroke
        im = Image.new('RGBA', (160, 120), (0, 0, 0, 0)); p = ImageDraw.Draw(im)
        p.rectangle((4, 4, 155, 115), fill=(40, 70, 200, 255)); p.ellipse((20, 20, 70, 70), fill=(210, 40, 40, 255))
        self.image = qimage(im)
        self.d = Drawing([Stroke('outline', [(4, 4), (156, 4), (156, 116), (4, 116), (4, 4)], width=2),
                          Stroke('last', [(150, 110), (152, 110)], width=2)], (0, 0, 160, 120), [])
        self.d.source_kind = 'image'; self.d.paint_method = 'painter'; self.d.paint_look = 'classic'

    def alpha(self, progress):
        from adaptive_hand import adaptive_paint_mask, qimage
        from PySide6.QtCore import QRect
        mask, _ = adaptive_paint_mask(self.d, self.image, 160, 120, QRect(0, 0, 160, 120), progress, .1, .5)
        q = mask.convertToFormat(mask.Format.Format_RGBA8888)
        return np.frombuffer(q.constBits(), np.uint8).reshape(120, 160, 4)[8:112, 8:152, 3].astype(float)

    def test_passes_share_the_time(self):
        from adaptive_hand import apply_pencil, plan_for
        apply_pencil(self.d, 'strokes+rows')
        plan = plan_for(self.d, self.image, .1, .5)
        self.assertAlmostEqual(plan.split / plan.total, 1 / 3, places=2)
        self.assertAlmostEqual((plan.total - plan.finish_start) / plan.total, 1 / 3, places=2)

    def test_colour_lighter_then_sweep_finishes(self):
        from adaptive_hand import apply_pencil, plan_for
        apply_pencil(self.d, '+zigzag')
        plan = plan_for(self.d, self.image, .1, .5)
        before = plan.finish_start / plan.total * .98 - .01             # colour done, sweep not started
        self.assertAlmostEqual(np.median(self.alpha(before)), 255 * .6, delta=8)
        self.assertGreater(np.median(self.alpha(.98)), 250)

    def test_setting_reaches_the_render_options(self):
        from export_job import options_from_settings  # noqa: F401
        from app import Window
        w = Window(); self.addCleanup(w.close)
        w.paint_finish.setCurrentText('Top to bottom (rows)')
        self.assertTrue(w.options()['pencil_first'].endswith('+rows'))


if __name__ == '__main__':
    unittest.main()
