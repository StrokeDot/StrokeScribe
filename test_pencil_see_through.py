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


class LooksDiffer(unittest.TestCase):
    def test_the_three_looks_differ_in_every_paint_mode(self):
        """exp.72 (the user: "they're all the same"): Hand drawing ignored the Paint look, and Classic
        and Smooth differed only in a spot at the brush. Seen at the preview's small size."""
        from PIL import Image, ImageDraw
        import adaptive_hand as ah
        from engine import Drawing, Stroke
        im = Image.new('RGBA', (450, 300), (70, 120, 190, 255)); p = ImageDraw.Draw(im)
        p.ellipse((120, 50, 320, 250), fill=(225, 170, 120, 255))
        image = ah.qimage(im)
        for mode in ah.PENCIL_METHODS:
            d = Drawing([Stroke('o', [(0, 0), (450, 0), (450, 300), (0, 300), (0, 0)], width=2),
                         Stroke('l', [(440, 290), (442, 290)], width=2)], (0, 0, 450, 300), [])
            d.source_kind = 'image'; d.paint_method = mode
            plan = ah.plan_for(d, image, .14, .55)
            at = lambda look, t: np.asarray(ah._plan_alpha(plan, mode, look, image, t).resize((300, 200)), float)
            for a, b in (('classic', 'smooth'), ('classic', 'ink'), ('smooth', 'ink')):
                differs = np.mean([(np.abs(at(a, t) - at(b, t)) > 50).mean() for t in (.3, .5, .7)])
                self.assertGreater(differs, .02, (mode, a, b))
            for look in ('smooth', 'ink'):
                raw = lambda t: np.asarray(ah._plan_alpha(plan, mode, look, image, t), float)
                self.assertTrue((raw(.7) >= raw(.5) - 1).all(), (mode, look))     # never un-paints
                self.assertEqual(raw(.98).min(), 255)                                        # complete at the end


class LayersOnPencilArt(unittest.TestCase):
    """exp.72 (the user's own black and white drawing): the sketch looked like the finished picture, so
    the layers and the Paint looks changed nothing while painting."""
    def frames(self, look, times):
        from PIL import Image, ImageDraw
        import adaptive_hand as ah
        from engine import Drawing, Stroke
        from image_painting import paint_frame
        im = Image.new('RGBA', (320, 240), (0, 0, 0, 0)); p = ImageDraw.Draw(im)
        for x in range(6, 314, 6): p.line((x, 6, x + 20, 234), fill=(30, 30, 30, 230), width=2)
        p.rectangle((100, 60, 220, 180), fill=(90, 90, 90, 200))
        image = ah.qimage(im)
        d = Drawing([Stroke('o', [(4, 4), (316, 4), (316, 236), (4, 236), (4, 4)], width=2),
                     Stroke('l', [(310, 230), (312, 230)], width=2)], (0, 0, 320, 240), [])
        d.source_kind = 'image'; d.paint_method = 'painter'; d.paint_look = look
        ah.apply_pencil(d, 'rows+zigzag')
        out = []
        for t in times:
            a = pixels(paint_frame(d, image, 320, 240, t, 1., .1, .5, None, .18, (.1, .1), False))
            out.append((255 - a[..., :3].mean(-1)) * a[..., 3] / 255)          # darkness on white paper
        return out

    def test_every_layer_makes_the_picture_stronger(self):
        for look in ('classic', 'smooth', 'ink'):
            dark = [f.mean() for f in self.frames(look, (.2, .32, .4, .5, .64, .75, .85, .95, 1.))]
            for before, after in zip(dark, dark[1:]):
                self.assertGreater(after, before - .6, (look, dark))            # never lighter
            if look == 'classic':                                                # mostly drawing: the full sketch
                self.assertGreater(dark[1], .85 * dark[-1], (look, dark))
            else:
                self.assertLess(dark[1], .65 * dark[-1], (look, dark))           # a light sketch
                self.assertLess(dark[4], .95 * dark[-1], (look, dark))           # the finish still adds

    def test_looks_differ_over_a_sketch(self):
        shown = {look: self.frames(look, (.45, .55)) for look in ('classic', 'smooth', 'ink')}
        for a, b in (('classic', 'smooth'), ('classic', 'ink'), ('smooth', 'ink')):
            differs = np.mean([(np.abs(x - y) > 12).mean() for x, y in zip(shown[a], shown[b])])
            self.assertGreater(differs, .15, (a, b))


class InstalledFixesShow(unittest.TestCase):
    def test_kept_preview_frames_belong_to_the_code_that_drew_them(self):
        """exp.72: a local update keeps the version number; frames from before it must not be shown."""
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import preview_cache
        with tempfile.TemporaryDirectory() as folder:
            part = Path(folder) / 'part.py'; part.write_text('a = 1')
            with patch.object(preview_cache, '__file__', str(part)):
                before = preview_cache._code_stamp()
                self.assertEqual(before, preview_cache._code_stamp())
                part.write_text('a = 22')
                self.assertNotEqual(before, preview_cache._code_stamp())


if __name__ == '__main__':
    unittest.main()
