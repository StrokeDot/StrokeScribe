"""Written by: HENRY II Â· Date: 2026-12-22

Time the Pre-render button with no window and throwaway settings.

    runtime\\python.exe tools\\bench_prerender.py [project] [--runs N] [--seconds S]
        [--save DIR] [--compare DIR] [--profile FILE]

project: a .strokescribe project (use a COPY, it is never saved) or an .svg drawing
(default: samples/arthur-headset-traced.svg, --seconds long). Each run is a fresh
process with an empty frame cache. Prints frames, seconds and frames per second per
run and the median. --save writes every frame as PNG; --compare checks the frames
against a saved set and prints the largest pixel difference.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def one_run(args):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ['STROKESCRIBE_TEST_AUTODISCARD'] = '1'
    cache = tempfile.TemporaryDirectory()
    os.environ['STROKESCRIBE_PREVIEW_CACHE'] = cache.name
    sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from prerender_dialog import set_keep_render
    set_keep_render(False)
    from app import Window
    w = Window(); w.show(); app.processEvents()
    project = Path(args.project)
    if project.suffix.lower() == '.strokescribe':
        w.confirm_leave_project = lambda *a, **k: True
        w._open_project(str(project), __import__('projects'))
    else:
        from engine import import_svg
        w.duration.setValue(args.seconds)
        w.set_drawing(import_svg(project))
        w.duration.setValue(args.seconds)
    app.processEvents()
    w.segment_cache.clear_disk(); w.segment_cache.forget_memory()
    if args.profile:
        import cProfile
        prof = cProfile.Profile(); prof.enable()
    import gc
    gc_time = [0., 0.]

    def gc_watch(phase, info):          # time spent in Python's garbage collector
        if phase == 'start': gc_time[1] = time.perf_counter()
        else: gc_time[0] += time.perf_counter() - gc_time[1]
    gc.callbacks.append(gc_watch)
    started = time.perf_counter()
    w.prerender_whole()
    steps = 0
    while w._prerender_all:
        w.prerender_step(); steps += 1
        app.processEvents()
    spent = time.perf_counter() - started
    if args.profile:
        prof.disable(); prof.dump_stats(args.profile)
    ready, total = w.ready_frames()
    result = {'frames': total, 'ready': ready, 'seconds': spent, 'fps': total / spent if spent else 0,
              'gc_seconds': round(gc_time[0], 2)}
    if args.save or args.compare:
        result.update(frames_check(w, total, args))
    w.playing = False
    print('RESULT ' + json.dumps(result), flush=True)
    os._exit(0)          # skip the slow window teardown; main() deletes the temp cache


def frames_check(w, total, args):
    from PySide6.QtGui import QImage
    import numpy as np
    out = {}
    worst = 0; differing = 0
    for i in range(total):
        segment, local, _, _, _ = w.segment_at(i)
        frame = w.segment_cache.get(segment, local, w.PREVIEW_WIDTH)
        if frame is None:
            continue
        frame = frame.convertToFormat(QImage.Format.Format_ARGB32)
        name = f'frame_{i:05d}.png'
        if args.save:
            Path(args.save).mkdir(parents=True, exist_ok=True)
            frame.save(str(Path(args.save) / name))
        if args.compare:
            old = QImage(str(Path(args.compare) / name)).convertToFormat(QImage.Format.Format_ARGB32)
            if old.size() != frame.size():
                worst = 255; differing += 1; continue
            a = np.frombuffer(old.constBits(), np.uint8, old.sizeInBytes()).astype(np.int16)
            b = np.frombuffer(frame.constBits(), np.uint8, frame.sizeInBytes()).astype(np.int16)
            d = int(np.abs(a - b).max()) if a.size else 0
            worst = max(worst, d); differing += d > 0
            if d: out.setdefault('differing', []).append(i)
    if args.compare:
        out.update(max_pixel_difference=worst, frames_differing=differing)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('project', nargs='?', default=str(ROOT / 'samples' / 'arthur-headset-traced.svg'))
    parser.add_argument('--runs', type=int, default=3)
    parser.add_argument('--seconds', type=float, default=6.)
    parser.add_argument('--save'); parser.add_argument('--compare'); parser.add_argument('--profile')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        one_run(args); return
    results = []
    for n in range(args.runs):
        cmd = [sys.executable, __file__, args.project, '--seconds', str(args.seconds), '--child']
        for key in ('save', 'compare', 'profile'):
            if getattr(args, key) and n == 0:
                cmd += ['--' + key, getattr(args, key)]
        # The run ends with os._exit: everything temporary it makes goes in here, deleted after it.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            out = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT,
                                 env={**os.environ, 'TEMP': tmp, 'TMP': tmp})
        line = next((l for l in out.stdout.splitlines() if l.startswith('RESULT ')), None)
        if line is None:
            print(out.stdout[-2000:], out.stderr[-3000:]); sys.exit(1)
        r = json.loads(line[7:]); results.append(r)
        print(f'run {n + 1}: {r["frames"]} frames ({r["ready"]} ready) in {r["seconds"]:.2f} s = {r["fps"]:.1f} fps (gc {r["gc_seconds"]} s)'
              + (f'  max pixel diff {r["max_pixel_difference"]}, frames differing {r["frames_differing"]} {r.get("differing", [])[:20]}'
                 if 'max_pixel_difference' in r else ''), flush=True)
    med = statistics.median(r['seconds'] for r in results)
    print(f'median: {results[0]["frames"]} frames in {med:.2f} s = {results[0]["frames"] / med:.1f} fps')


if __name__ == '__main__':
    main()

