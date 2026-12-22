"""exp.58: Create Image keeps each tab's prompt and result, the Suggested prompt
button, the working animation and the result that waits on its own tab."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    import PySide6  # noqa: F401
    SKIP = False
except ImportError:
    SKIP = True


@unittest.skipIf(SKIP, 'needs Qt')
class CreateImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get('STROKESCRIBE_CONFIG_DIR')
        os.environ['STROKESCRIBE_CONFIG_DIR'] = self.tmp.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop('STROKESCRIBE_CONFIG_DIR', None)
        else:
            os.environ['STROKESCRIBE_CONFIG_DIR'] = self._old
        self.tmp.cleanup()

    def test_tabs_keep_prompt_and_results_wait_in_line(self):
        from PySide6.QtGui import QImage, QColor
        from unittest import mock
        from ai_models import Hardware
        from ai_workflows import LINE_ART_PROMPT
        from create_image_dialog import CreateImageDialog
        image = Path(self.tmp.name) / 'art.png'
        q = QImage(64, 48, QImage.Format.Format_RGB32); q.fill(QColor('white')); q.save(str(image))
        d = CreateImageDialog(None, str(image), lambda *a: None,
                              hardware=Hardware('NVIDIA RTX', 16., 32., True))
        try:
            # Your own words stay when you switch tabs; the button brings back the suggested prompt.
            d.prompt.setPlainText('my own words')
            d.set_task('generate')
            self.assertEqual(d.prompt.toPlainText(), '')
            d.prompt.setPlainText('a cup'); d.set_task('edit')
            self.assertEqual(d.prompt.toPlainText(), 'a cup')         # Create, Remix and Edit share the box
            d.set_task('lineart')
            self.assertEqual(d.prompt.toPlainText(), 'my own words')
            d.suggested_button.click()
            self.assertEqual(d.prompt.toPlainText(), LINE_ART_PROMPT)
            # HENRY II (OpenLab): sending empties the box; a second one waits for the first.
            d.set_task('edit'); d._ready = True; d._prompt_changed()
            started = []
            with mock.patch.object(d, '_start', side_effect=lambda worker, done: started.append(worker)), \
                 mock.patch.object(d, '_workers_busy', side_effect=lambda cancel=False: bool(started)):
                d.generate()
                self.assertEqual((d.task, d.prompt.toPlainText(), d.attached), ('generate', '', []))
                d._ready = True
                d.prompt.setPlainText('a house'); d.generate()
                self.assertEqual([t.state for t in d.turns], ['running', 'queued'])
                self.assertEqual(started[0].kw['image_path'], [str(image)])
                out = Path(self.tmp.name) / 'made.png'; q.save(str(out))
                d.on_result(str(out))
                self.assertEqual((d.turns[0].state, d.result_path), ('done', str(out)))
                started.clear(); d._next()
                self.assertEqual((d.turns[1].state, len(started)), ('running', 1))
                d.on_failed('The graphics card ran out of memory.')
                self.assertEqual(d.turns[1].state, 'error')
            self.assertFalse(d.turns[0].picture.pixmap().isNull())
            # Closing the window does not lose the finished ones (same app session).
            again = CreateImageDialog(None, None, None, d.engine, Hardware('NVIDIA RTX', 16., 32., True))
            self.assertEqual([t.path for t in again.turns], [str(out)])
            again.close()
        finally:
            d.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
