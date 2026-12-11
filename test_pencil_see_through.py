"""exp.72 (the user: with Pencil first, the picture was darker while it was painted and turned
lighter when painting ended): the pencil pass must not show through a see-through part of the
picture (light paper) once the colour is painted there."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


def pixels(q):
    q = q.convertToFormat(q.Format.Format_RGBA8888)
    return np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.width(), 4).astype(float)


class PencilSeeThrough(unittest.TestCase):
    def setUp(self):
        from PIL import Image, ImageDraw
        from adaptive_hand import qimage, apply_pencil
        from engine import Drawing, Stroke
        im = Image.new('RGBA', (160, 120), (0, 0, 0, 0)); p = ImageDraw.Draw(im)
        p.rectangle((4, 4, 155, 115), fill=(200, 200, 200, 90))          # half see-through paper
        for x in range(10, 150, 8): p.line((x, 6, x, 114), fill=(40, 40, 40, 255), width=2)
        self.image = qimage(im)
        d = Drawing([Stroke('outline', [(4, 4), (156, 4), (156, 116), (4, 116), (4, 4)], width=2),
                     Stroke('last', [(150, 110), (152, 110)], width=2)], (0, 0, 160, 120), [])
        d.source_kind = 'image'; apply_pencil(d, 'strokes'); d.paint_method = 'painter'
        self.d = d

    def frame(self, progress):
        from image_painting import paint_frame
        return pixels(paint_frame(self.d, self.image, 320, 240, progress, 1., .1, .5, None, .18, (.1, .1), False))

    def test_last_painted_frame_looks_like_the_finished_one(self):
        late, done = self.frame(.97), self.frame(1.)
        both = (late[..., 3] > 0) & (done[..., 3] > 0)
        self.assertAlmostEqual(late[..., 3][both].mean(), done[..., 3][both].mean(), delta=3)

    def test_pencil_still_shows_before_the_colour(self):
        self.assertGreater(self.frame(.3)[..., 3].sum(), 0)


if __name__ == '__main__':
    unittest.main()


class LooksDiffer(unittest.TestCase):
    def test_smooth_brush_and_ink_look_different(self):
        """exp.72 (the user: Smooth brush and Ink appearance were the same): Ink leaves many more
        half-painted, grainy points along its edge than Smooth brush."""
        from PIL import Image, ImageFilter
        import adaptive_hand as ah
        from engine import Drawing, Stroke
        rng = np.random.default_rng(3)
        im = Image.fromarray((rng.random((300, 450, 3)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8))
        image = ah.qimage(im.convert('RGBA'))
        d = Drawing([Stroke('o', [(0, 0), (450, 0), (450, 300), (0, 300), (0, 0)], width=2),
                     Stroke('l', [(440, 290), (442, 290)], width=2)], (0, 0, 450, 300), [])
        d.source_kind = 'image'; d.paint_method = 'painter'
        plan = ah.plan_for(d, image, .14, .55)
        part = lambda look: ((lambda a: ((a > 10) & (a < 245)).mean())(
            np.asarray(ah._plan_alpha(plan, 'painter', look, image, .5), float)))
        self.assertGreater(part('ink'), 2.5 * part('smooth'))
