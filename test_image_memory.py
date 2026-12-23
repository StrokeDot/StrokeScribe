"""HENRY II: Create Image's memory logic: fits / slower / refused, Unload, and Stop while a model loads.
No real model or engine: small stand-in processes and made-up memory readings."""
import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import ai_engine
import ai_models
import ai_resources as resources
import create_image_stream as stream
from test_ai_resources import pumped
import test_source_ai_lifecycle as fixture

APP = fixture.APP
QWEN = dict(key='qwen_image_2512/q4', model='qwen_image_2512', variant='q4', name='Qwen-Image 2512', total=22.2, core=12.4)
KLEIN = dict(key='flux2_klein_4b/bf16', model='flux2_klein_4b', variant='bf16', name='FLUX.2 [klein] 4B', total=15., core=7.2)


def free(gpu, ram):
    return dict(gpu_gb=gpu, ram_gb=ram)


class JudgeTests(unittest.TestCase):
    def test_nothing_else_open_runs_at_full_speed(self):
        self.assertEqual(resources.judge(QWEN, free(14.8, 50.)), 'fits')
        self.assertEqual(resources.judge(KLEIN, free(14.8, 50.)), 'fits')

    def test_blender_open_slower_or_refused(self):
        self.assertEqual(resources.judge(QWEN, free(8., 40.)), 'slow')
        self.assertEqual(resources.judge(QWEN, free(8., 14.)), 'no')
        self.assertEqual(resources.judge(KLEIN, free(9., 20.)), 'fits')
        self.assertIn('8 GB', resources.explain('slow', QWEN, free(8., 40.)))
        self.assertEqual(resources.explain('fits', KLEIN, free(9., 20.)), '')

    def test_the_reason_never_contradicts_itself(self):
        import re
        for gpu in (0., 1., 4., 8., 14.):
            for ram in (2., 6., 10., 14.):
                if resources.judge(QWEN, free(gpu, ram)) == 'no':
                    text = resources.explain('no', QWEN, free(gpu, ram))
                    need, have = (int(x) for x in re.findall(r'(\d+) GB (?:of free|is free)', text))
                    self.assertGreaterEqual(need, have, text)

    def test_unmeasured_memory_never_refuses(self):
        self.assertEqual(resources.judge(QWEN, free(None, 3.)), 'fits')

    def test_smaller_choice(self):
        now = free(9., 20.)
        self.assertEqual(resources.smaller(QWEN, [KLEIN], now), KLEIN)
        self.assertIsNone(resources.smaller(KLEIN, [QWEN], now), 'A bigger one is no help')
        self.assertIsNone(resources.smaller(QWEN, [KLEIN], free(1., 6.)))

    def test_ram_reading_and_red_meter(self):
        used, total = resources.ram_used_gb()
        self.assertTrue(0 < used <= total)
        meter = stream.MemoryMeter('Normal memory (RAM)')
        meter.set_reading(50., 64.); self.assertFalse(meter.tight()); self.assertEqual(meter.words(), '50.0 of 64 GB graphics')
        meter.set_reading(60., 64.); self.assertTrue(meter.tight()); self.assertTrue(meter.words().endswith(', 4.0 left'))
        meter.resize(300, 44); meter.grab()


class DialogTests(unittest.TestCase):
    start_engine = fixture.AILifecycleTests.start_engine

    def setUp(self):
        fixture.AILifecycleTests.setUp(self)
        for patcher in (patch('create_image_dialog.build', return_value={}),
                        patch('create_image_dialog.keep_in_library', return_value=None)):
            patcher.start(); self.addCleanup(patcher.stop)

    tearDown = fixture.AILifecycleTests.tearDown

    def ask(self, model='qwen_image_2512', variant='q4'):
        self.dialog.submit(dict(task='generate', model=model, variant=variant, prompt='x', images=[],
                                size=next(iter(fixture.CreateImageDialog.submit.__globals__['SIZES'])), strength=60, seed=1))
        return self.dialog.turns[-1]

    def idle(self):
        self.assertTrue(pumped(lambda: self.dialog.worker is None and not self.dialog._unloading, 15))

    def test_too_big_is_refused_with_a_smaller_offer_that_works(self):
        d = self.dialog
        with patch('ai_resources.probe', return_value=free(9., 16.)), \
                patch.object(d, '_other_choices', return_value=[KLEIN]):
            turn = self.ask(); self.idle()
            self.assertEqual(turn.state, 'error'); self.assertIn('Not started', turn.problem.text())
            self.assertIsNone(self.engine.proc, 'The engine must not even start')
            self.assertFalse(turn.smaller_button.isHidden()); self.assertIn('klein', turn.smaller_button.text())
            turn.smaller_button.click(); self.idle()
            self.assertEqual(d.turns[-1].request['model'], 'flux2_klein_4b')
            self.assertEqual(d.turns[-1].state, 'done')
            self.assertEqual(self.engine.loaded_model, KLEIN['key'])

    def test_loaded_model_is_reused_and_only_another_one_unloads_it(self):
        with patch('ai_resources.probe', return_value=free(14.8, 50.)):
            self.ask(); self.idle()
            pid = self.engine.proc.pid
        with patch('ai_resources.probe', return_value=free(1., 9.)), \
                patch.object(self.engine, 'free_memory', wraps=self.engine.free_memory) as unload:
            turn = self.ask(); self.idle()             # its own memory use must not refuse it
            self.assertEqual(turn.state, 'done'); unload.assert_not_called()
        with patch('ai_resources.probe', return_value=free(14.8, 50.)), \
                patch.object(self.engine, 'free_memory', wraps=self.engine.free_memory) as unload:
            self.ask('flux2_klein_4b', 'bf16'); self.idle()
            unload.assert_called_once()
        self.assertEqual(self.engine.proc.pid, pid)

    def test_partly_fitting_runs_and_says_so(self):
        notes = []
        self.dialog.show_memory_note = notes.append
        with patch('ai_resources.probe', return_value=free(8., 45.)):
            turn = self.ask(); self.idle()
        self.assertEqual(turn.state, 'done'); self.assertIn('Slower', notes[0])

    def test_unload_button_stops_all_and_nothing_comes_back(self):
        d = self.dialog
        self.assertTrue(d.unload_button.isHidden())
        with patch('ai_resources.probe', return_value=free(14.8, 50.)):
            self.ask(); self.idle()
            self.assertFalse(d.unload_button.isHidden())
            entered = threading.Event()

            def endless(workflow, cancelled=lambda: False, **kw):
                entered.set()
                while not cancelled(): time.sleep(.02)
                raise ai_engine.Cancelled('Image generation cancelled.')
            with patch.object(self.engine, 'run', endless):
                running, waiting = self.ask(), self.ask()
                self.assertTrue(pumped(entered.is_set))
                d.unload_button.click()
                self.assertEqual((running.state, waiting.state), ('error', 'error'))
                self.idle()
            self.assertFalse(self.engine.running()); self.assertEqual(self.engine.loaded_model, '')
            self.assertTrue(d.unload_button.isHidden()); self.assertTrue(self.engine.unloaded)
            turn = self.ask(); self.idle()             # a new picture starts it again
            self.assertEqual(turn.state, 'done'); self.assertFalse(self.engine.unloaded)

    def test_stop_during_a_load_closes_the_engine(self):
        """The engine does not answer Stop while it reads a model: nothing finishes, so it is closed."""
        self.start_engine()
        cancel = threading.Event()
        real = self.engine._get
        with patch.object(self.engine, '_get', side_effect=lambda path, timeout=10:
                          {} if path.startswith('/history') else real(path)):
            threading.Timer(.5, cancel.set).start()
            started = time.monotonic()
            with self.assertRaises(ai_engine.Cancelled):
                self.engine.run({}, cancelled=cancel.is_set)
        self.assertLess(time.monotonic() - started, 8)
        self.assertFalse(self.engine.running())

    def test_a_failed_load_does_not_count_as_loaded(self):
        def broken(*args, **kw): raise RuntimeError('broken')
        with patch('ai_resources.probe', return_value=free(14.8, 50.)), patch.object(self.engine, 'run', broken):
            self.assertEqual(self.ask().state, 'running'); self.idle()
        with patch('ai_resources.probe', return_value=free(9., 14.)):
            turn = self.ask(); self.idle()
        self.assertIn('Not started', turn.problem.text())

    def test_stop_between_steps_keeps_the_engine(self):
        self.start_engine()
        self.engine.activity = SimpleNamespace(stage='sampling')
        self.engine.end_job('1')                       # this one is reported as ended at once
        self.assertTrue(self.engine.running())

    def test_stopped_turn_shows_it_at_once(self):
        d = self.dialog; hold = threading.Event()
        with patch('ai_resources.probe', side_effect=lambda: (hold.wait(5), free(14.8, 50.))[1]):
            turn = self.ask()
            self.assertEqual(turn.state, 'running')
            turn.stop_button.click()
            self.assertEqual(turn.state, 'error'); self.assertEqual(turn.problem.text(), 'Stopped.')
            hold.set(); self.idle()
        self.assertIsNone(self.engine.proc); self.assertEqual(len(d.turns), 1)

    def test_other_choices_are_downloaded_and_accepted_only(self):
        request = dict(task='generate', model='qwen_image_2512', variant='q4')
        with patch.object(type(self.dialog.paths), 'has_files', return_value=True):
            found = {c['model'] for c in self.dialog._other_choices(request)}
        self.assertIn('flux2_klein_4b', found); self.assertNotIn('flux2_dev', found)
        size = self.dialog._size_of(ai_models.QWEN_IMAGE, ai_models.QWEN_IMAGE.variants[0])
        self.assertAlmostEqual(size['total'], 22.2, 0)


if __name__ == '__main__':
    unittest.main()
