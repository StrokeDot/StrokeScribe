"""Temporary folders of the tests are deleted when the run ends (tools/temp_folders.py)."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class TempFolderTests(unittest.TestCase):
    def left_after(self, ending):
        code = ("import os; from pathlib import Path; from tools.temp_folders import temp_folder, clean\n"
                "f = Path(temp_folder()); (f / 'v-1').mkdir(); (f / 'v-1' / 'a.zraw').write_bytes(b'x')\n"
                "print(f, flush=True)\n" + ending)
        out = subprocess.run([sys.executable, '-c', "import sys; sys.path.insert(0, '.')\n" + code],
                             capture_output=True, text=True, cwd=ROOT, check=True)
        return Path(out.stdout.strip())

    def test_deleted_at_a_normal_end(self):
        self.assertFalse(self.left_after('').exists())

    def test_deleted_before_a_hard_end(self):
        self.assertFalse(self.left_after('clean(); os._exit(0)').exists())

    def test_no_test_makes_a_folder_that_stays(self):
        name = 'mkdtemp' + '('
        users = [p.name for p in ROOT.glob('test_*.py') if name in p.read_text(encoding='utf-8')]
        self.assertEqual(users, [])


if __name__ == '__main__':
    unittest.main()
