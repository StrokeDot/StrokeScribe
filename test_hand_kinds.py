"""exp.72 (the user: a repertoire of hands, chosen the same way for every hand): each hand in
the library has a kind; a hand row's Library… lists its kind (move-in also the resting
hands); All hands lists every one."""
import os
from tools.temp_folders import temp_folder
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ['STROKESCRIBE_CONFIG_DIR'] = temp_folder()      # never the real settings
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


def png(folder, name, shade):
    image = QImage(40, 40, QImage.Format.Format_ARGB32); image.fill(QColor(shade, 0, 0, 255))
    path = Path(folder) / name; image.save(str(path)); return path


class HandKinds(unittest.TestCase):
    def setUp(self):
        import library
        self.tmp = temp_folder()
        self.lib = library.Library(Path(self.tmp) / 'lib')
        src = Path(self.tmp) / 'src'; src.mkdir()
        self.pen = self.lib.add('hands', png(src, 'Hand with pencil.png', 10))
        self.eraser = self.lib.add('hands', png(src, 'Hand holding eraser.png', 20))
        self.rest = self.lib.add('hands', png(src, 'Suit hand.png', 30), kind='Resting')
        self.move = self.lib.add('hands', png(src, 'Carry.png', 40), kind='Move-in')

    def kinds(self):
        return {i.name: i.kind for i in self.lib.items('hands')}

    def test_kinds_saved_and_guessed(self):
        self.assertEqual(self.kinds(), {'Hand with pencil': 'Drawing', 'Hand holding eraser': 'Eraser',
                                        'Suit hand': 'Resting', 'Carry': 'Move-in'})
        self.lib.set_kind(self.pen, 'Eraser')
        self.assertEqual(self.kinds()['Hand with pencil'], 'Eraser')

    def test_mirror_makes_the_other_hand(self):
        from PySide6.QtGui import QImage, QColor
        src = Path(self.tmp) / 'src' / 'Half.png'
        image = QImage(40, 20, QImage.Format.Format_ARGB32); image.fill(QColor(0, 0, 0, 0))
        for y in range(20):
            for x in range(10): image.setPixelColor(x, y, QColor(255, 0, 0, 255))   # left side red
        image.save(str(src))
        item = self.lib.add('hands', src, tip=(.1, .3), kind='Drawing')
        copy = self.lib.mirror(item)
        self.assertEqual((copy.kind, copy.name), ('Drawing', 'Half (mirrored)'))
        self.assertAlmostEqual(copy.tip[0], .9); self.assertAlmostEqual(copy.tip[1], .3)
        flipped = QImage(str(copy.path))
        self.assertEqual(flipped.pixelColor(35, 5).red(), 255)       # red is on the right now
        self.assertEqual(flipped.pixelColor(5, 5).alpha(), 0)
        self.assertEqual(self.lib.mirror(item).file, copy.file)      # asked again: the same copy
        self.assertTrue(Path(item.path).is_file())                   # the original stays

    def test_dialog_lists_the_row_kind(self):
        import library
        from library_dialog import LibraryDialog
        library.save_settings(dict(library.load_settings(), root=str(self.lib.root)))
        try:
            def names(dialog):
                return sorted(dialog.grid.item(i).text() for i in range(dialog.grid.count()))
            d = LibraryDialog(None, 'hands', lambda c, i: None, kind='Move-in')
            self.assertEqual(names(d), ['Carry', 'Suit hand'])
            d.all_hands.setChecked(True)
            self.assertEqual(len(names(d)), 4)
            e = LibraryDialog(None, 'hands', lambda c, i: None, kind='Eraser')
            self.assertEqual(names(e), ['Hand holding eraser'])
        finally:
            library.save_settings(dict(library.load_settings(), root=str(library.default_root())))

    def test_every_hand_row_has_library_and_png(self):
        from app import Window
        w = Window()
        try:
            for button in (w.paint_hand_choose, w.move_hand_library, w.eraser_hand_library, w.rest_hand_library):
                self.assertEqual(button.text(), 'Library…')
            for button in (w.paint_hand_load, w.move_hand_choose, w.eraser_hand_choose, w.rest_hand_choose):
                self.assertEqual(button.text(), 'My PNG…')
        finally:
            w.close()


if __name__ == '__main__':
    unittest.main()
