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


if __name__ == '__main__':
    unittest.main()
