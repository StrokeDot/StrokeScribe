"""exp.72 (the user: "add the two modes of painting inside one interface"): the Paint mode window
holds the layers (pencil sketch, base layer, finishing layer); Apply keeps them, Cancel does not."""
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('STROKESCRIBE_TEST_AUTODISCARD', '1')
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])
PAINTER = 'Painter — real parts, strokes follow the shape'
HAND = 'Hand drawing — real strokes and lines'


class PaintLayers(unittest.TestCase):
    def setUp(self):
        from app import Window
        self.w = Window(); self.addCleanup(self.w.close)

    def open(self):
        self.w.reveal_mode.showPopup(); APP.processEvents()
        return self.w.paint_mode_dialog

    def pick(self, dialog, layer, text):
        dialog.layer_buttons[layer].click()
        dialog.list.setCurrentItem(dialog.items[text])

    def test_layers_are_chosen_in_one_window(self):
        w = self.w; d = self.open()
        self.assertFalse(d.advanced)                              # one layer: opens in Simple
        self.assertFalse(d.layer_buttons['finish'].isVisible())
        d.level_buttons[True].click()
        self.assertTrue(d.layer_buttons['finish'].isVisible())
        self.pick(d, 'base', PAINTER); self.pick(d, 'finish', 'Zigzag sweep'); self.pick(d, 'sketch', HAND)
        self.assertEqual(d.chosen, PAINTER)                       # the other layers leave the base alone
        self.assertIn('Zigzag', d.layer_buttons['finish'].text())
        d.accept(); APP.processEvents()
        self.assertEqual((w.reveal_mode.currentText(), w.pencil_first.currentText(), w.paint_finish.currentText()),
                         (PAINTER, HAND, 'Zigzag sweep'))
        self.assertEqual(w.options()['pencil_first'], 'strokes+zigzag')
        self.assertIn('Finishing layer (Zigzag)', w.paint_layers_note.text())
        d = self.open()                                           # opens with what is used
        self.assertTrue(d.advanced)
        self.assertEqual((d.sketch, d.finish), (HAND, 'Zigzag sweep'))
        self.pick(d, 'finish', 'Off'); d.reject(); APP.processEvents()
        self.assertEqual(w.paint_finish.currentText(), 'Zigzag sweep')      # Cancel keeps it

    def test_simple_uses_one_layer_and_going_back_restores_the_others(self):
        w = self.w; w.paint_finish.setCurrentText('Zigzag sweep'); d = self.open()
        d.level_buttons[False].click()
        self.assertEqual(d.extra_layers(), ('Off', 'Off'))
        d.level_buttons[True].click()
        self.assertEqual(d.extra_layers(), ('Off', 'Zigzag sweep'))          # not lost
        d.level_buttons[False].click(); d.accept(); APP.processEvents()
        self.assertEqual(w.paint_finish.currentText(), 'Off')

    def test_every_choice_is_one_the_setting_has(self):
        d = self.open()
        for layer, box in (('sketch', self.w.pencil_first), ('finish', self.w.paint_finish)):
            d.show_layer(layer)
            self.assertEqual(sorted(d.items), sorted(box.itemText(i) for i in range(box.count())))
        d.reject()

    def test_preview_shows_all_layers(self):
        d = self.open(); seen = {}
        self.w.drawing = self.w.drawing or object()
        self.w.options = lambda overrides=None: seen.update(overrides) or {}
        d.set_advanced(True); d.sketch, d.finish = HAND, 'Zigzag sweep'
        d.preview_plan(PAINTER)
        self.assertEqual((seen['pencil_first'], seen['paint_finish']), (HAND, 'Zigzag sweep'))
        del self.w.options
        d.reject()


if __name__ == '__main__':
    unittest.main()
