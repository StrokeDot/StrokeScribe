"""Starting faster (start_ahead.py): nothing the window needs is left for later, and nothing is skipped that matters."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tools.temp_folders import temp_folder

ROOT = Path(__file__).resolve().parent


def run(code):
    """Its own process: these tests are about what is loaded, and other tests load everything."""
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', STROKESCRIBE_TEST_AUTODISCARD='1',
               STROKESCRIBE_CONFIG_DIR=str(temp_folder()))
    done = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    return done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr


class StartAheadTests(unittest.TestCase):
    def test_the_window_finds_every_part_loaded(self):
        out = run("import sys,os\n"
                  "from PySide6.QtWidgets import QApplication\n"
                  "a=QApplication([])\n"
                  "import start_ahead; start_ahead.load_program(); before=set(sys.modules)\n"
                  "import app; w=app.Window(); w.show_home()\n"
                  "root=os.path.normcase(os.getcwd())\n"
                  "late=[m for m in set(sys.modules)-before if os.path.normcase(os.path.dirname("
                  "getattr(sys.modules[m],'__file__','') or ''))==root]\n"
                  "print('late',sorted(late)); sys.stdout.flush(); os._exit(0)")
        self.assertEqual(out, 'late []')

    def test_every_part_exists(self):
        out = run("import start_ahead,importlib\n"
                  "for n in start_ahead.PARTS: importlib.import_module(n)\n"
                  "print('ok')")
        self.assertEqual(out, 'ok')

    def test_opencv_is_not_waited_for(self):
        self.assertEqual(run("import sys,font_stroke_reveal,studio_workspace,home_screen; print('cv2' in sys.modules)"), 'False')

    def test_the_updater_is_left_alone_only_without_a_journal(self):
        import startup
        import updater
        from unittest.mock import patch
        folder = Path(temp_folder())
        with patch.object(startup, 'root', folder), \
                patch.object(updater, 'recover_interrupted_update', return_value={'recovered': True}) as recover:
            self.assertEqual(startup.recover_pending_update(), {'recovered': False})
            recover.assert_not_called()
            (folder / updater.JOURNAL).write_text('{}')
            self.assertEqual(startup.recover_pending_update(), {'recovered': True})
            recover.assert_called_once_with(folder)

    def test_the_files_checked_early_are_there(self):
        import start_ahead
        names = [os.path.basename(p) for p in start_ahead.program_files()]
        for name in ('Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll', 'QtWidgets.pyd', 'qwindows.dll', '_ctypes.pyd'):
            self.assertIn(name, names)
        for thread in start_ahead.open_files():
            thread.join(20)
            self.assertFalse(thread.is_alive())


if __name__ == '__main__':
    unittest.main()
