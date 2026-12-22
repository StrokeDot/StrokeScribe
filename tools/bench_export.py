"""Written by: HENRY II · Date: 2026-12-22

Time a video export with no window and throwaway settings (the project's own export
settings: resolution, formats, quality).

    runtime\\python.exe tools\\bench_export.py PROJECT [--runs N] [--keep DIR] [--profile FILE]

PROJECT: a COPY of a .strokescribe project (it is never saved). Each run is a fresh
process. Prints seconds per run and the median. --keep DIR keeps the first run's output
(for comparing frames). --profile profiles the main process (the export runs on it).
"""
import argparse
import json
import os
import shutil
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
    os.environ['STROKESCRIBE_PREVIEW_CACHE'] = tempfile.mkdtemp()
    sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
    from PySide6.QtWidgets import QApplication, QFileDialog
    app = QApplication.instance() or QApplication([])
    import app as appmod
    out = Path(args.keep) if args.keep else Path(tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(out))
    for cls in (appmod.Exporter, appmod.SceneExporter):
        cls.start = lambda self: self.run()          # on this thread (and profiled)
    w = appmod.Window(); w.show(); app.processEvents()
    w.confirm_leave_project = lambda *a, **k: True
    w._open_project(str(args.project), __import__('projects'))
    app.processEvents()
    failed = []
    if args.profile:
        import cProfile
        prof = cProfile.Profile(); prof.enable()
    started = time.perf_counter()
    w.save()
    spent = time.perf_counter() - started
    if args.profile:
        prof.disable(); prof.dump_stats(args.profile)
    files = [p for p in out.rglob('*') if p.is_file()]
    result = {'seconds': spent, 'files': len(files),
              'videos': sorted(p.name for p in files if p.suffix.lower() in ('.mp4', '.mov', '.webm')),
              'pngs': sum(p.suffix.lower() == '.png' for p in files), 'status': w.status.text()[:200]}
    print('RESULT ' + json.dumps(result), flush=True)
    if not args.keep:
        shutil.rmtree(out, ignore_errors=True)
    os._exit(0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('project')
    parser.add_argument('--runs', type=int, default=3)
    parser.add_argument('--keep'); parser.add_argument('--profile')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        one_run(args); return
    results = []
    for n in range(args.runs):
        cmd = [sys.executable, __file__, args.project, '--child']
        for key in ('keep', 'profile'):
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
        print(f'run {n + 1}: {r["seconds"]:.1f} s  {r["videos"]} {r["pngs"]} png  {r["status"]}', flush=True)
    print(f'median: {statistics.median(r["seconds"] for r in results):.1f} s')


if __name__ == '__main__':
    main()
