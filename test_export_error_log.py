# Written by: HENRY II · Date: 2026-12-10
"""exp.72: a stopped export writes where it broke (the traceback) to the log."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


class ExportErrorLog(unittest.TestCase):
    def test_stopped_export_logs_the_traceback(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from app import SceneExporter
        worker = SceneExporter([True], 'unused-folder', {}, None)     # a bad element: fails
        messages = []
        worker.failed.connect(messages.append)
        with self.assertLogs('strokescribe', level='ERROR') as logs:
            worker.run()
        self.assertTrue(messages)
        self.assertIn('Traceback', '\n'.join(logs.output))

    def test_export_button_is_not_a_range(self):
        """The Export button's click (False) once reached save() as the range: every
        export of 2+ elements stopped with "'bool' object is not subscriptable"."""
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from app import Window
        w = Window(); self.addCleanup(w.close)
        calls = []
        w.save = lambda *a, **k: calls.append((a, k))
        w.export.setEnabled(True); w.export.click(); app.processEvents()
        self.assertEqual(calls, [((), {})])


if __name__ == '__main__':
    unittest.main()
