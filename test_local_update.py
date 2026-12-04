"""Offline updates on this PC: ready note, restart offer, reopen (HENRY II, 2026-12-04)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication

import local_update
import updater

APP = QApplication.instance() or QApplication([])


class ReadyNoteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_note_means_nothing_new(self):
        self.assertEqual(local_update.newer_note(None, self.dir), (None, None))

    def test_note_written_after_start_is_offered_once(self):
        baseline = local_update.note_stamp(self.dir)                 # app starts: no note
        local_update.write_note('Fixed the hand  \n jumping', self.dir)
        stamp, note = local_update.newer_note(baseline, self.dir)
        self.assertEqual(note['changes'], 'Fixed the hand jumping')  # one clean line
        self.assertTrue(note['version'])
        self.assertEqual(local_update.newer_note(stamp, self.dir), (stamp, None))

    def test_note_present_at_start_is_not_offered(self):
        local_update.write_note('old', self.dir)
        baseline = local_update.note_stamp(self.dir)                 # already running this version
        self.assertIsNone(local_update.newer_note(baseline, self.dir)[1])

    def test_bad_or_huge_note_still_offers_restart_without_its_text(self):
        path = local_update.note_path(self.dir)
        path.write_text('{not json', encoding='utf-8')
        self.assertEqual(local_update.newer_note(None, self.dir)[1], {'version': '', 'changes': ''})
        path.write_text(json.dumps({'changes': 'x' * (local_update.MAX_NOTE_BYTES + 1)}), encoding='utf-8')
        self.assertEqual(local_update.read_note(self.dir)['changes'], '')
        path.write_text(json.dumps({'changes': 'y' * 500}), encoding='utf-8')
        self.assertEqual(len(local_update.read_note(self.dir)['changes']), local_update.MAX_TEXT)


class RestartReopenTests(unittest.TestCase):
    def test_restart_passes_project_to_reopen_only_when_given(self):
        with patch.object(updater.subprocess, 'Popen') as popen, \
             patch.dict(os.environ, {'STROKESCRIBE_REOPEN': 'stale.strokescribe'}):
            updater.restart(reopen='D:/p/a.strokescribe')
            self.assertEqual(popen.call_args.kwargs['env']['STROKESCRIBE_REOPEN'], 'D:/p/a.strokescribe')
            updater.restart()
            self.assertNotIn('STROKESCRIBE_REOPEN', popen.call_args.kwargs['env'])


class WindowOfferTests(unittest.TestCase):
    def test_new_note_shows_restart_banner_and_never_restarts_by_itself(self):
        from app import Window
        with tempfile.TemporaryDirectory() as temp, \
             patch.dict(os.environ, {'STROKESCRIBE_CONFIG_DIR': temp}):
            w = Window()
            try:
                note = {'version': '1.0.1-experimental.72', 'changes': 'Offline updater'}
                with patch.object(local_update, 'newer_note', return_value=(1, note)), \
                     patch.object(w, 'home_visible', return_value=False), \
                     patch.object(w, 'restart_after_update') as restart:
                    self.assertTrue(w.check_local_update())
                    restart.assert_not_called()
                self.assertFalse(w.update_banner.isHidden())
                self.assertIn('Offline updater', w.update_banner_text.text())
                self.assertEqual(w.banner_update.text(), 'Restart now')
                with patch.object(local_update, 'newer_note', return_value=(1, None)):
                    self.assertFalse(w.check_local_update())
                with patch.object(w, 'restart_after_update') as restart:
                    w.banner_update_clicked()
                    restart.assert_called_once()
            finally:
                w.close()
                import applog
                for h in list(applog.log.handlers):
                    f = getattr(h, 'baseFilename', None)
                    if f and Path(f).resolve().is_relative_to(Path(temp).resolve()):
                        applog.log.removeHandler(h); h.close(); applog.log._ready = False


if __name__ == '__main__':
    unittest.main()
