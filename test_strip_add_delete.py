"""exp.72 (the user): the strip's "Add…" added more "Add…" chips on every click; a new
project's Preview said This element (must be Whole video); the only element could not be
deleted ("if you can add, you can remove")."""
import os
from tools.temp_folders import temp_folder
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
os.environ.setdefault('XDG_CONFIG_HOME', temp_folder())
os.environ.setdefault('STROKESCRIBE_PREVIEW_CACHE', temp_folder())
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


class StripAddDelete(unittest.TestCase):
    def setUp(self):
        from app import Window
        from engine import import_svg
        self.w = Window(); self.w.show(); self.w.resize(1500, 950)
        self.w.set_drawing(import_svg('samples/drawing.svg'))
        self.w.fill_scenes()

    def tearDown(self):
        self.w.close()

    def adds(self):
        lst = self.w.scene_list
        return sum(lst.item(i).data(Qt.ItemDataRole.UserRole) == 'add' for i in range(lst.count()))

    def test_one_add_chip_after_clicks(self):
        self.w._strip_menu_at = lambda: None          # no menu in a test
        for _ in range(3): self.w.strip_plus_clicked()
        self.assertEqual(self.adds(), 1)

    def test_preview_starts_on_whole_video(self):
        self.assertEqual(self.w.preview_scope.currentText(), 'Whole video')

    def test_one_element_preview_choices_open_and_kept(self):
        # the user: with one new picture, This element, Whole video and Board can be chosen
        self.assertTrue(self.w.preview_scope.isEnabled())
        for i in (0, 2):
            self.w.preview_scope.setCurrentIndex(i); self.w.fill_scenes()
            self.assertEqual(self.w.preview_scope.currentIndex(), i)
        self.assertTrue(self.w.board_mode())

    def test_only_element_can_be_deleted_and_undone(self):
        self.assertTrue(self.w.scene_delete.isEnabled())
        self.w.delete_scene(ask=False)
        self.assertFalse(self.w.drawing)
        self.assertEqual(len(self.w.scenes), 1)
        self.assertFalse(self.w.scene_delete.isEnabled())
        self.w.undo()
        self.assertTrue(self.w.drawing)


if __name__ == '__main__':
    unittest.main()
