"""SPEC-002: Export separately: every element, the hand and the texts as videos of their own, on the
same bigger picture; stacked again they are the video, and the hand goes on past its edge."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ.setdefault('XDG_CONFIG_HOME', tempfile.mkdtemp())
os.environ.setdefault('STROKESCRIBE_PREVIEW_CACHE', tempfile.mkdtemp())
import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QDialogButtonBox

import separate_export as sep

APP = QApplication.instance() or QApplication([])


def settle():
    for _ in range(3):
        for _ in range(30): APP.processEvents()
        time.sleep(.05)


def pixels(image):
    image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return np.frombuffer(bytes(image.constBits()), np.uint8).reshape(image.height(), image.width(), 4).astype(int)


class SizeTests(unittest.TestCase):
    def test_the_same_shape_in_even_pixels_within_4k(self):
        self.assertEqual(sep.canvas_size(2560, 1440), (3840, 2160))
        self.assertEqual(sep.canvas_size(1920, 1080), (3840, 2160))
        w, h = sep.canvas_size(2048, 1080)
        self.assertEqual(w * 1080, h * 2048)
        self.assertTrue(w <= 3840 and h <= 2160 and w % 2 == 0 and h % 2 == 0 and w > 2048)

    def test_names_are_safe_file_names(self):
        self.assertEqual(sep.file_name('a/b:c?.. "x"'), 'a b c x')
        self.assertEqual(sep.file_name('///'), 'Part')


class SeparateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import Window
        from engine import import_svg
        cls.w = w = Window(); w.show()
        w.set_drawing(import_svg('samples/drawing.svg')); settle()
        w.add_scene(); w.set_drawing(import_svg('samples/drawing.svg')); settle()
        w.scenes[0]['name'] = 'Book'; w.scenes[1]['name'] = 'People'
        w.stage_timeline.second_scene = None
        w.match_camera(0, 1)                                   # both on one page
        w.res.setCurrentIndex(0); w.fps.setValue(4)
        for box in (w.webm, w.mov, w.mp4): box.setChecked(False)
        w.preview_scope.setCurrentIndex(1); settle(); w.refresh(); settle()
        cls.item = w.timeline_layout().items[1]
        cls.span = (cls.item.start + cls.item.length * .45, cls.item.start + cls.item.length * .45 + .75)

    @classmethod
    def tearDownClass(cls):
        cls.w.close()

    def run_export(self, call):
        out = tempfile.mkdtemp()
        with mock.patch('app.QFileDialog.getExistingDirectory', return_value=out):
            call()
        worker = self.w.worker
        failed = []; worker.failed.connect(failed.append)
        while worker.isRunning():
            APP.processEvents(); time.sleep(.05)
        settle()
        self.assertEqual(failed, [])
        folder, = [p for p in Path(out).iterdir() if p.is_dir()]
        return folder

    def test_the_parts_stacked_are_the_video_and_the_hand_goes_on(self):
        parts = sep.parts_of(self.w, self.span)
        self.assertEqual(parts, [(0, '1 - Book'), (1, '2 - People'), ('hand', 'Hand')])
        with mock.patch('separate_export.ask', side_effect=lambda w, span, parts=None: parts or True):
            whole = self.run_export(lambda: self.w.export_range(*self.span))
            apart = self.run_export(lambda: self.w.export_separately(span=self.span))
        self.assertEqual(sorted(p.name for p in apart.iterdir()), ['1 - Book', '2 - People', 'Hand'])
        info = json.loads((apart / 'Hand' / 'sequence.json').read_text())
        self.assertEqual((info['width'], info['height'], info['frames']), (3840, 2160, 3))
        video = QImage(str(whole / 'frame_000001.png'))
        layers = [QImage(str(apart / name / 'frame_000001.png')) for _, name in parts]
        out = QImage(3840, 2160, QImage.Format.Format_ARGB32_Premultiplied); out.fill(0)
        p = QPainter(out)
        for layer in layers: p.drawImage(0, 0, layer)
        p.end()
        middle = out.copy(960, 540, 1920, 1080)
        self.assertLess(np.abs(pixels(middle) - pixels(video)).mean(), .5)
        hand = pixels(layers[-1])[..., 3]
        self.assertGreater((hand[1620:] > 0).sum(), 1000)        # its sleeve, below the video's edge
        for layer in layers[:-1]:
            self.assertGreater((pixels(layer)[..., 3] > 0).sum(), 0)

    def test_one_element_gives_its_picture_and_the_hand(self):
        self.assertEqual([p for p, _ in sep.parts_of(self.w, (self.item.start, self.item.end), 1)], [1, 'hand'])

    def test_the_window_shows_and_keeps_the_settings(self):
        w = self.w
        seen = {}

        def press():
            d = next(x for x in APP.topLevelWidgets() if isinstance(x, QDialog) and x.isVisible())
            boxes = {b.text(): b for b in d.findChildren(QCheckBox)}
            seen.update(boxes)
            boxes['1 - Book'].setChecked(False)
            w_box = next(b for t, b in boxes.items() if t.startswith('Compact WebM')); w_box.setChecked(True)
            d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
        QTimer.singleShot(200, press)
        chosen = sep.ask(w, self.span, sep.parts_of(w, self.span))
        self.assertEqual([p for p, _ in chosen], [1, 'hand'])
        self.assertTrue(w.webm.isChecked())
        self.assertFalse(any('MP4' in t for t in seen))          # it cannot be see-through
        w.webm.setChecked(False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
