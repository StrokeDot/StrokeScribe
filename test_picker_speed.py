"""exp.72 (the user: choosing a paint mode was too laggy, the preview too fast to compare): the
picker plans the route off the window's thread, and the preview finds that plan (no second
planning on the window's thread); the preview plays slower and holds the finished picture."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


class PickerSpeed(unittest.TestCase):
    def test_route_planned_in_the_background_is_the_one_the_preview_uses(self):
        from PIL import Image, ImageDraw
        from adaptive_hand import qimage, apply_pencil, plan_ready
        from engine import Drawing, Stroke
        from paint_mode_dialog import RouteWorker
        im = Image.new('RGBA', (160, 120), (0, 0, 0, 0)); p = ImageDraw.Draw(im)
        p.rectangle((4, 4, 155, 115), fill=(40, 70, 200, 255)); p.ellipse((20, 20, 70, 70), fill=(210, 40, 40, 255))
        image = qimage(im)
        d = Drawing([Stroke('outline', [(4, 4), (156, 4), (156, 116), (4, 116), (4, 4)], width=2),
                     Stroke('last', [(150, 110), (152, 110)], width=2)], (0, 0, 160, 120), [])
        d.source_kind = 'image'
        for mode, pencil in (('painter', ''), ('zigzag', 'zigzag')):
            options = dict(reveal_mode=mode, final_image=image, brush_width=.11, stroke_spacing=.5,
                           paint_look='classic', pencil_first=pencil)
            RouteWorker(d, options, {}).run()                     # as the thread runs it
            apply_pencil(d, pencil); d.paint_method = mode          # as the preview renders it
            self.assertTrue(plan_ready(d, image, .11, .5), mode)

    def test_preview_is_slower_and_holds_the_end(self):
        import paint_mode_dialog as pm
        self.assertGreaterEqual(pm.PREVIEW_FRAMES * pm.FRAME_MS, 5000)
        self.assertGreater(pm.HOLD_FRAMES, 0)


if __name__ == '__main__':
    unittest.main()
