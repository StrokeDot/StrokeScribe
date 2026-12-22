"""Faster export on several CPU cores: same frames, less time."""
import os
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
SKIP = os.environ.get('STROKESCRIBE_SKIP_QT') == '1'

import parallel_export


class WorkerCountTests(unittest.TestCase):
    def test_choice(self):
        old = os.environ.pop('STROKESCRIBE_EXPORT_WORKERS', None)
        try:
            self.assertEqual(parallel_export.worker_count(30), 1)            # short: one core
            self.assertEqual(parallel_export.worker_count(5000, 1), 1)       # switched off
            self.assertEqual(parallel_export.worker_count(10, 3), 3)         # explicit
            cores = os.cpu_count() or 1
            expected = 1 if cores < 3 else min(cores - 1, parallel_export.MAX_WORKERS)
            self.assertEqual(parallel_export.worker_count(5000), expected)
            os.environ['STROKESCRIBE_EXPORT_WORKERS'] = '1'
            self.assertEqual(parallel_export.worker_count(5000), 1)
        finally:
            os.environ.pop('STROKESCRIBE_EXPORT_WORKERS', None)
            if old is not None:
                os.environ['STROKESCRIBE_EXPORT_WORKERS'] = old


@unittest.skipIf(SKIP, 'needs Qt')
class ParallelExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scene(self):
        from PIL import Image, ImageDraw
        from PySide6.QtGui import QImage
        from engine import import_svg
        import tools_kit
        from export_job import builtin_eraser
        from eraser import ERASER_TIP
        drawing = import_svg(Path(__file__).parent / 'samples' / 'drawing.svg')
        x0, y0, x1, y1 = drawing.bounds
        w, h = round(x1 - x0), round(y1 - y0)
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle((w * .25, h * .35, w * .55, h * .8), fill=(220, 120, 60, 255))
        d.ellipse((w * .65, h * .1, w * .85, h * .4), fill=(250, 200, 40, 255))
        colour = QImage(img.tobytes(), w, h, QImage.Format.Format_RGBA8888).copy()
        hand = tools_kit.builtin_image('hand')
        brush = tools_kit.painting_hand(dict(paint_hand=tools_kit.PAINT_BRUSH, paint_hand_size=30,
                                             handsize=.75, ax=.08, ay=.13), hand)
        options = dict(duration=1.2, fps=12, width=480, height=270, final_image=colour, hand=hand,
                       hand_scale=.75, anchor=(.08, .13), reveal_mode='adaptive', painting_hand=brush,
                       fade_duration=.6, hold_duration=.3, artwork_scale=.9,
                       erase=dict(mode='zigzag', seconds=.8, size=.1, image=builtin_eraser(),
                                  anchor=ERASER_TIP, width=.18))
        return drawing, options

    def frames(self, folder):
        from PIL import Image
        return [np.asarray(Image.open(p).convert('RGBA')) for p in sorted(Path(folder).glob('frame_*.png'))]

    def test_same_frames_on_one_or_several_cores(self):
        from engine import export_frames
        import json
        drawing, options = self.scene()
        progress = []
        one = export_frames(drawing, self.dir / 'one', workers=1, **options)
        many = export_frames(drawing, self.dir / 'many', workers=3,
                             callback=lambda i, n: progress.append(i), **options)
        self.assertEqual(one, many)
        info = json.loads((self.dir / 'many' / 'sequence.json').read_text())
        self.assertEqual(info['cpu_workers'], 3)                 # really ran on 3 workers
        self.assertEqual(max(progress), many)
        a, b = self.frames(self.dir / 'one'), self.frames(self.dir / 'many')
        self.assertEqual(len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            self.assertTrue(np.array_equal(x, y), f'frame {i} differs')
        # Something was drawn, painted and erased.
        self.assertGreater(a[len(a) // 2][..., 3].max(), 0)
        self.assertEqual(a[-1][..., 3].max(), 0)

    def test_cancel(self):
        from engine import export_frames
        drawing, options = self.scene()
        with self.assertRaises(InterruptedError):
            export_frames(drawing, self.dir / 'stop', workers=2, callback=lambda i, n: i < 12, **options)

    def test_speed(self):
        """Not a strict test (shared CI machines vary): prints the speed-up."""
        from engine import export_frames
        drawing, options = self.scene()
        heavy = os.environ.get('STROKESCRIBE_BENCHMARK') == '1'     # longer run for the speed report
        options.update(duration=12. if heavy else 5., fps=30 if heavy else 24,
                       width=1920 if heavy else 960, height=1080 if heavy else 540, erase=None)
        start = time.perf_counter()
        export_frames(drawing, self.dir / 'seq', workers=1, **options)
        single = time.perf_counter() - start
        cores = os.cpu_count() or 1
        start = time.perf_counter()
        # Automatic choice on bigger machines; on 2-core machines try 2 workers anyway.
        export_frames(drawing, self.dir / 'par', workers=0 if cores >= 4 else 2, **options)
        multi = time.perf_counter() - start
        print(f'\nEXPORT SPEED: {cores} cores, one core {single:.1f} s, all cores {multi:.1f} s, '
              f'x{single / max(multi, 1e-6):.2f}')
        if cores >= 4:
            self.assertLess(multi, single)


@unittest.skipIf(SKIP, 'needs Qt')
class TimelineWorkerTests(unittest.TestCase):
    """HENRY II (the owner: faster export, the same video, with a memory cap): the whole video
    (several elements) drawn by worker processes gives the same frames as one core."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        os.environ['STROKESCRIBE_PREVIEW_CACHE'] = str(self.dir / 'cache')
        self.old = os.environ.pop('STROKESCRIBE_EXPORT_WORKERS', None)

    def tearDown(self):
        os.environ.pop('STROKESCRIBE_EXPORT_WORKERS', None)
        if self.old is not None:
            os.environ['STROKESCRIBE_EXPORT_WORKERS'] = self.old
        os.environ.pop('STROKESCRIBE_PREVIEW_CACHE', None)
        self.tmp.cleanup()

    def export(self, workers, name, cancel_at=None):
        from unittest import mock
        from PySide6.QtWidgets import QFileDialog
        import app as appmod
        from engine import import_svg
        os.environ['STROKESCRIBE_EXPORT_WORKERS'] = str(workers)
        out = self.dir / name
        out.mkdir()
        w = appmod.Window(); w.show()
        try:
            here = Path(__file__).parent / 'samples'
            w.duration.setValue(1.); w.set_drawing(import_svg(here / 'drawing.svg')); w.duration.setValue(1.)
            w.add_scene(); w.set_drawing(import_svg(here / 'arthur-headset-traced.svg')); w.duration.setValue(1.)
            w.scenes[1]['track'] = 1        # on tracks: the whole-video export (scenes.export_timeline)
            for box in ('webm', 'mov', 'mp4'):
                if hasattr(w, box): getattr(w, box).setChecked(False)
            w.keep_png.setChecked(True)
            w.export_all_scenes.setChecked(True)
            self.app.processEvents()
            stop = {'n': 0}

            def interrupted(self_):
                stop['n'] += 1
                return cancel_at is not None and stop['n'] >= cancel_at
            with mock.patch.object(QFileDialog, 'getExistingDirectory', return_value=str(out)), \
                    mock.patch.object(appmod.SceneExporter, 'start', lambda s: s.run()), \
                    mock.patch.object(appmod.SceneExporter, 'isInterruptionRequested', interrupted):
                w.save()
            return sorted(out.rglob('frame_*.png')), w.status.text()
        finally:
            w.playing = False; w.close(); self.app.processEvents()

    def test_same_frames_on_one_core_or_workers(self):
        from PIL import Image
        one, _ = self.export(1, 'one')
        many, _ = self.export(2, 'many')
        self.assertEqual(parallel_export.LAST, dict(workers=2, frames=len(many)))    # really drawn by 2 workers
        self.assertGreater(len(one), 20)
        self.assertEqual(len(one), len(many))
        for a, b in zip(one, many):
            self.assertTrue(np.array_equal(np.asarray(Image.open(a)), np.asarray(Image.open(b))), f'{a.name} differs')

    def test_cancel_stops_the_workers(self):
        frames, status = self.export(2, 'stop', cancel_at=2)
        self.assertIn('stopped', status.lower())

    def test_worker_count_follows_free_memory(self):
        gb = 1024 ** 3
        cores = os.cpu_count() or 1
        self.assertEqual(parallel_export.timeline_workers(30, free=64 * gb), 0)       # short: one core
        if cores >= 4:
            self.assertEqual(parallel_export.timeline_workers(5000, free=3 * gb), 0)  # little memory: one core
            self.assertEqual(parallel_export.timeline_workers(5000, free=8 * gb), 2)  # half the free memory
            self.assertLessEqual(parallel_export.timeline_workers(5000, free=512 * gb), parallel_export.TIMELINE_MOST)
        os.environ['STROKESCRIBE_EXPORT_WORKERS'] = '1'
        self.assertEqual(parallel_export.timeline_workers(5000, free=64 * gb), 0)     # switched off


if __name__ == '__main__':
    unittest.main(verbosity=2)
