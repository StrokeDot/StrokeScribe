"""HENRY II, 2026-12-05: Windows Controlled folder access refused a save and the owner saw
"[Errno 2] No such file or directory: ...strokescribe.saving". A refused save now says so plainly."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import projects


class BlockedSave(unittest.TestCase):
    def test_refused_folder_says_windows_blocked_it(self):
        with tempfile.TemporaryDirectory() as folder:
            refused = FileNotFoundError(2, 'No such file or directory')
            with mock.patch.object(Path, 'write_text', side_effect=refused):
                with self.assertRaises(OSError) as caught:
                    projects.save(Path(folder) / 'book', {})
            text = str(caught.exception)
            self.assertIn('Windows blocked StrokeScribe', text)
            self.assertIn('Save As', text)
            self.assertNotIn('Errno', text)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_missing_folder_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(OSError) as caught:
                projects.save(Path(folder) / 'gone' / 'book', {})
            self.assertIn('does not exist', str(caught.exception))

    def test_normal_save_still_works(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = projects.save(Path(folder) / 'book', {'title': 'x'})
            self.assertEqual(projects.load(saved)['title'], 'x')


if __name__ == '__main__':
    unittest.main()
