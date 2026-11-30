"""Moving the AI engine folder (Change folder… → Move everything)."""
import os
import tempfile
import unittest
from pathlib import Path

import ai_engine


def make_engine(root):
    files = {
        'engine.json': b'{"comfy": "x"}',
        'venv/Scripts/python.exe': b'py' * 100,
        'ComfyUI/main.py': b'print(1)',
        'data/models/diffusion_models/model.gguf': os.urandom(200_000),
    }
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (root / 'data' / 'output').mkdir(parents=True)          # empty folder must survive
    return files


class EngineMoveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.old = self.dir / 'C' / 'ai-engine'
        self.new = self.dir / 'D' / 'StrokeScribe-AI'
        self.files = make_engine(self.old)

    def tearDown(self):
        self.tmp.cleanup()

    def test_moves_every_file_and_removes_old_folder(self):
        seen = []
        result = ai_engine.move_engine(self.old, self.new, progress=lambda d, t, n: seen.append((d, t)))
        for rel, data in self.files.items():
            self.assertEqual((self.new / rel).read_bytes(), data, rel)
        self.assertTrue((self.new / 'data' / 'output').is_dir())
        self.assertFalse(self.old.exists())
        self.assertTrue(result['old_removed'])
        self.assertEqual(result['files'], len(self.files))
        self.assertEqual(seen[-1][0], seen[-1][1])           # progress reaches 100 %
        self.assertEqual([p.name for p in self.new.parent.iterdir()], ['StrokeScribe-AI'])

    def test_empty_existing_target_folder_is_fine(self):
        self.new.mkdir(parents=True)
        ai_engine.move_engine(self.old, self.new)
        self.assertTrue((self.new / 'engine.json').is_file())

    def test_refuses_target_that_already_has_files(self):
        self.new.mkdir(parents=True)
        (self.new / 'other.txt').write_text('keep me')
        with self.assertRaises(ValueError):
            ai_engine.move_engine(self.old, self.new)
        self.assertTrue((self.old / 'engine.json').is_file())
        self.assertEqual((self.new / 'other.txt').read_text(), 'keep me')

    def test_refuses_folder_inside_the_engine(self):
        with self.assertRaises(ValueError):
            ai_engine.move_engine(self.old, self.old / 'inner')
        self.assertTrue((self.old / 'engine.json').is_file())

    def test_cancel_keeps_old_engine_and_leaves_no_staging(self):
        calls = []
        def cancel_after_first():
            calls.append(1)
            return len(calls) > 1
        with self.assertRaises(ai_engine.Cancelled):
            ai_engine.move_engine(self.old, self.new, cancelled=cancel_after_first)
        for rel, data in self.files.items():
            self.assertEqual((self.old / rel).read_bytes(), data, rel)
        self.assertFalse(self.new.exists())
        self.assertEqual(list(self.new.parent.iterdir()) if self.new.parent.exists() else [], [])

    def test_same_folder_is_a_no_op(self):
        result = ai_engine.move_engine(self.old, self.old)
        self.assertEqual(result['files'], 0)
        self.assertTrue((self.old / 'engine.json').is_file())

    def test_folder_has_files(self):
        self.assertTrue(ai_engine.folder_has_files(self.old))
        self.assertFalse(ai_engine.folder_has_files(self.new))
        self.new.mkdir(parents=True)
        self.assertFalse(ai_engine.folder_has_files(self.new))


if __name__ == '__main__':
    unittest.main()
