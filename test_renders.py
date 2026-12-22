"""Home > Renders folder: what is listed, the sizes, and that only exports can be deleted."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from tools.temp_folders import temp_folder

import renders

ONE = 'StrokeScribe_20261212_103645_495706'
TWO = 'StrokeScribe_20261212_111449_961994'


def make(folder, **files):
    folder.mkdir(parents=True)
    for name, size in files.items():
        (folder / name.replace('__', '.')).write_bytes(b'x' * size)
    return folder


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(temp_folder())
        self.out = self.tmp / 'out'
        self.big = make(self.out / ONE, animation__mp4=5000, sequence__json=10,
                        frame_000000__png=700, frame_000001__png=300)
        self.small = make(self.out / TWO, animation__webm=2000)
        self.mine = make(self.out / 'My holiday', film__mp4=9000)
        env = mock.patch.dict(os.environ, {'STROKESCRIBE_CONFIG_DIR': str(self.tmp / 'config')})
        env.start(); self.addCleanup(env.stop)
        renders._save([str(self.out)])

        def bin_(path):                       # the tests never fill the real Recycle Bin
            self.binned.append(Path(path).name)
            os.replace(path, self.tmp / f'binned-{len(self.binned)}')
            return True
        self.binned = []
        p = mock.patch.object(renders, 'to_recycle_bin', bin_); p.start(); self.addCleanup(p.stop)


class ListTests(Base):
    def test_only_exports_biggest_first_with_every_file(self):
        found = renders.list_renders()
        self.assertEqual([r['name'] for r in found], [ONE, TWO])
        self.assertEqual(found[0]['size'], 6010)
        self.assertEqual([(f['name'], f['size']) for f in found[0]['files']],
                         [('animation.mp4', 5000), ('PNG frames (2)', 1000), ('sequence.json', 10)])

    def test_the_export_being_made_is_left_out(self):
        self.assertEqual([r['name'] for r in renders.list_renders([self.big])], [TWO])

    def test_batch_folder_needs_its_notes(self):
        folder = make(self.out / 'Cat_20261212_111449', animation__mp4=5)
        self.assertFalse(renders.is_render(folder))
        (folder / 'sequence.json').write_text('{}')
        self.assertTrue(renders.is_render(folder))

    def test_earlier_exports_are_found_in_the_log(self):
        import applog
        renders._places_file().unlink()
        applog.log_file().write_text(
            f'x INFO Export finished: Saved: Saved: a.webm (1.0 MB) in D:\\My Videos\\{ONE} (took 1:15)\n'
            f'x INFO Export finished: Saved: 3 videos in D:\\My Videos\\{ONE}\\{TWO} (took 3:36)\n'
            f'x INFO Export finished: Saved: Saved PNG sequence: C:\\Out\\{TWO} (took 0:12)\n'
            'x INFO Export finished: Export stopped: no (took 0:00)\n', encoding='utf-8')
        self.assertEqual(renders.places(), ['D:\\My Videos', 'C:\\Out'])

    def test_a_new_place_is_remembered_once(self):
        renders.remember(self.tmp); renders.remember(self.tmp)
        self.assertEqual(json.loads(renders._places_file().read_text()), [str(self.out), str(self.tmp)])


class TestsStayAwayTests(Base):
    def test_automated_tests_never_use_the_real_frames(self):
        import preview_cache
        with mock.patch.dict(os.environ, {'STROKESCRIBE_TEST_AUTODISCARD': '1'}):
            os.environ.pop('STROKESCRIBE_PREVIEW_CACHE', None)
            self.assertEqual(preview_cache.default_folder(), self.tmp / 'config' / 'preview-cache')


class DeleteTests(Base):
    def test_a_folder_that_is_no_export_is_never_deleted(self):
        self.assertFalse(renders.delete_render(self.mine))
        self.assertFalse(renders.delete_render(self.out))
        elsewhere = make(self.tmp / 'other' / ONE, a__mp4=1)
        self.assertFalse(renders.delete_render(elsewhere))
        self.assertEqual(self.binned, [])

    def test_a_file_outside_the_export_is_never_deleted(self):
        self.assertFalse(renders.delete_file(self.big, dict(paths=[str(self.mine / 'film.mp4')])))
        self.assertEqual(self.binned, [])

    def test_the_frames_go_as_one(self):
        frames = renders.look_at(self.big)['files'][1]
        self.assertTrue(renders.delete_file(self.big, frames))
        self.assertEqual(self.binned, ['PNG frames'])
        self.assertEqual(sorted(p.name for p in self.big.iterdir()), ['animation.mp4', 'sequence.json'])


class PageTests(Base):
    def setUp(self):
        super().setUp()
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        self.frames = make(self.tmp / 'frames', a__jpg=4000)
        self.page = renders.RendersPage()
        self.page.frames_folder = lambda: self.frames
        self.totals = []; self.page.total_changed.connect(self.totals.append)
        self.read()

    def read(self):
        from PySide6.QtTest import QTest
        before = len(self.totals)
        self.page.refresh()
        self.wait(before)

    def wait(self, before):
        from PySide6.QtTest import QTest
        for _ in range(200):
            if len(self.totals) > before:
                return
            QTest.qWait(20)
        self.fail('the renders were not measured')

    def answer(self, button):
        from PySide6.QtWidgets import QMessageBox
        return mock.patch.object(QMessageBox, 'question', return_value=getattr(QMessageBox.StandardButton, button))

    def tick(self, item):
        from PySide6.QtCore import Qt
        item.setCheckState(0, Qt.CheckState.Checked)

    def test_total_counts_exports_and_frames(self):
        self.assertEqual(self.totals, [12010])
        self.assertIn('2 renders', self.page.count_label.text())
        self.assertFalse(self.page.delete_button.isEnabled())

    def test_cancel_keeps_everything(self):
        self.tick(self.page.tree.topLevelItem(1))
        with self.answer('Cancel'):
            self.page.delete_ticked()
        self.assertTrue(self.big.is_dir())

    def test_ticked_render_goes_and_the_list_is_measured_again(self):
        top = self.page.tree.topLevelItem(1)
        self.tick(top)
        self.assertEqual([d['kind'] for d in self.page.ticked()], ['render'])
        before = len(self.totals)
        with self.answer('Yes'):
            self.page.delete_ticked()
        self.wait(before)
        self.assertEqual(self.binned, [ONE])
        self.assertEqual(self.totals[-1], 6000)

    def test_one_ticked_file_leaves_the_rest(self):
        self.tick(self.page.tree.topLevelItem(1).child(0))
        self.assertEqual([d['name'] for d in self.page.ticked()], ['animation.mp4'])
        with self.answer('Yes'):
            self.page.delete_ticked()
        self.assertEqual(self.binned, ['animation.mp4'])
        self.assertTrue((self.big / 'sequence.json').is_file())

    def test_the_export_being_made_is_not_deleted(self):
        from PySide6.QtWidgets import QMessageBox
        self.tick(self.page.tree.topLevelItem(1))
        self.page.busy_folders = lambda: [self.big]
        with self.answer('Yes'), mock.patch.object(QMessageBox, 'warning') as warned:
            self.page.delete_ticked()
        self.assertTrue(warned.called); self.assertTrue(self.big.is_dir())

    def test_frames_that_cannot_go_now_are_reported(self):
        from PySide6.QtWidgets import QMessageBox
        self.page.clear_frames = lambda: False
        self.tick(self.page.tree.topLevelItem(0))
        with self.answer('Yes'), mock.patch.object(QMessageBox, 'warning') as warned:
            self.page.delete_ticked()
        self.assertTrue(warned.called)


if __name__ == '__main__':
    unittest.main()
