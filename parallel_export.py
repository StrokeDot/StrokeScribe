"""Faster export: render and save the PNG frames on several CPU cores.

The frames of an animation do not depend on each other, so they are split into
small chunks and handed to worker processes (separate Python processes, because
the rendering is mostly Python and one process can only use one core). Each
worker receives the drawing and the export options once, renders its chunks
and writes the PNG files itself. The frames are exactly the same as a
single-core export: images travel as raw pixels, never re-compressed.

If anything about the parallel path fails before frames are written (an object
that cannot be sent to a worker, workers that cannot start), export_frames
simply renders on one core as before.
"""
from __future__ import annotations

import io
import os
import pickle
import sys
from pathlib import Path

MIN_FRAMES = 120            # shorter exports: starting workers is not worth it
CHUNK = 6                   # frames per task (small: smooth progress, quick cancel)
MAX_WORKERS = 8


def worker_count(count, requested=None):
    """How many worker processes to use for `count` frames (1 = no parallel export)."""
    env = os.environ.get('STROKESCRIBE_EXPORT_WORKERS')
    if env is not None:
        try:
            requested = int(env)
        except ValueError:
            pass
    if requested is not None and int(requested) == 1:
        return 1
    cores = os.cpu_count() or 1
    if requested:                                    # explicit number (tests, power users)
        return max(1, min(int(requested), 32))
    if count < MIN_FRAMES or cores < 3:
        return 1
    return max(1, min(cores - 1, MAX_WORKERS, count // CHUNK))


# ------------------------------------------------------------ sending images

def _rebuild_image(width, height, fmt, stride, data, attrs):
    from PySide6.QtGui import QImage
    image = QImage(data, width, height, stride, QImage.Format(fmt)).copy()
    if attrs:
        import tools_kit
        tool = tools_kit.painting_tool(image, attrs['own_tip'], 1., 1., attrs['base_anchor'])
        tool.relative = attrs['relative']
        return tool
    return image


class _Pickler(pickle.Pickler):
    def reducer_override(self, obj):
        try:
            from PySide6.QtGui import QImage
        except ImportError:
            return NotImplemented
        if isinstance(obj, QImage):
            attrs = None
            if getattr(obj, 'own_tip', None) is not None:
                attrs = dict(own_tip=tuple(obj.own_tip), base_anchor=tuple(obj.base_anchor),
                             relative=float(obj.relative))
            if obj.isNull():
                return (QImage, ())
            data = bytes(obj.constBits())[:obj.sizeInBytes()]
            return (_rebuild_image, (obj.width(), obj.height(), obj.format().value, obj.bytesPerLine(), data, attrs))
        return NotImplemented


def pack(payload):
    buffer = io.BytesIO()
    _Pickler(buffer, protocol=pickle.HIGHEST_PROTOCOL).dump(payload)
    return buffer.getvalue()


# ------------------------------------------------------------ worker side

_STATE = {}


def _start_worker(payload, plan):
    if sys.platform != 'win32':
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtGui import QGuiApplication
    _STATE['app'] = QGuiApplication.instance() or QGuiApplication(['strokescribe-export'])
    data = pickle.loads(payload)
    _STATE.update(data)
    if plan:
        try:
            import adaptive_hand
            image = data['options'].get('final_image')
            key = adaptive_hand._plan_key(data['drawing'], image, data['options']['brush_width'],
                                          data['options']['stroke_spacing'])
            adaptive_hand._CACHE[key] = pickle.loads(plan)
        except Exception:
            pass                                    # the worker plans the brush route itself


def _render_chunk(start, stop, count):
    from engine import PNG_FAST_QUALITY, _frame_bytes, _reuse_frame
    from frame_render import compose_frame
    folder = Path(_STATE['folder'])
    previous = None
    for i in range(start, stop):
        img = compose_frame(_STATE['drawing'], i / (count - 1), _STATE['options'], _STATE['camera_path'])
        path = folder / f'frame_{i:06d}.png'
        pixels = _frame_bytes(img)
        if previous is not None and pixels == previous[0]:
            _reuse_frame(previous[1], path)
        else:
            if not img.save(str(path), 'PNG', PNG_FAST_QUALITY):
                raise OSError('Unable to save PNG frame.')
            previous = (pixels, path)
    return stop - start


# ------------------------------------------------------------ main side

def _brush_plan(drawing, options):
    """The cached brush plan for this export, pickled (or None)."""
    try:
        import adaptive_hand
        image = options.get('final_image')
        if image is None:
            return None
        if options.get('reveal_mode') in ('adaptive', 'zigzag', 'rows', 'columns', 'strokes'):
            drawing.paint_method = options['reveal_mode']
        adaptive_hand.apply_pencil(drawing, options.get('pencil_first', ''))    # exp.2
        key = adaptive_hand._plan_key(drawing, image, options['brush_width'], options['stroke_spacing'])
        plan = adaptive_hand._CACHE.get(key)
        return pack(plan) if plan is not None else None
    except Exception:
        return None


class NotStarted(Exception):
    """The parallel export could not start; nothing was written."""


def export_parallel(drawing, folder, options, camera_path, count, workers, callback=None):
    """Render frames 0..count-1 into `folder` with `workers` processes.

    Raises NotStarted if the work could not even be handed to the workers
    (the caller then renders on one core), InterruptedError when cancelled.
    """
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor, as_completed
    try:
        payload = pack(dict(drawing=drawing, options=options, camera_path=camera_path, folder=str(folder)))
    except Exception as exc:
        raise NotStarted(f'cannot send the drawing to workers: {exc}')
    plan = _brush_plan(drawing, options)
    try:
        pool = ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn'),
                                   initializer=_start_worker, initargs=(payload, plan))
    except Exception as exc:
        raise NotStarted(str(exc))
    done = 0
    cancelled = False
    try:
        try:
            futures = [pool.submit(_render_chunk, a, min(count, a + CHUNK), count) for a in range(0, count, CHUNK)]
        except Exception as exc:
            raise NotStarted(str(exc))
        for future in as_completed(futures):
            done += future.result()
            if callback and callback(done, count) is False:
                cancelled = True
                for f in futures:
                    f.cancel()
                break
    except NotStarted:
        raise
    except Exception as exc:
        if done == 0 and not any(Path(folder).glob('frame_*.png')):
            raise NotStarted(str(exc))
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if cancelled:
        raise InterruptedError('Export cancelled; partial frames remain in the export folder.')
    return count


# ------------------------------------------------- whole video (export_timeline)
# HENRY II (the owner: export faster, the same video, "with memory cap"): the frames of the whole
# video are drawn by worker processes, each with its own copy of the project, and come back in
# small chunks; they are written here strictly in order (the WebM gets the same input as before).
# The number of workers follows the free memory, so the computer never runs out of it.

TIMELINE_CHUNK = 4                 # frames per task
LAST = {}                          # the last whole-video export: workers used, frames they drew
TIMELINE_MOST = 6                  # workers at most
WORKER_MEMORY = 2 * 1024 ** 3      # memory counted for each worker: cautious (measured about 0.6-0.8 GB
                                   # each on the owner's 2560x1440 project; 6 workers + app peaked at 4.8 GB)


def free_memory():
    """Bytes of memory free now, or None when unknown."""
    try:
        if os.name == 'nt':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                            ('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong),
                            ('page_total', ctypes.c_ulonglong), ('page_free', ctypes.c_ulonglong),
                            ('virtual_total', ctypes.c_ulonglong), ('virtual_free', ctypes.c_ulonglong),
                            ('extended', ctypes.c_ulonglong)]
            status = Status(); status.length = ctypes.sizeof(Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.free)
            return None
        return int(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_AVPHYS_PAGES'))
    except Exception:
        return None


def timeline_workers(count, free=None):
    """Worker processes for `count` frames of the whole video (0: draw on one core). At most half
    of the free memory is used, WORKER_MEMORY for each worker."""
    env = os.environ.get('STROKESCRIBE_EXPORT_WORKERS')
    if env is not None:
        try:
            wanted = int(env)
        except ValueError:
            wanted = None
        if wanted is not None:
            return 0 if wanted <= 1 else min(wanted, 32)
    cores = os.cpu_count() or 1
    if count < MIN_FRAMES or cores < 4:
        return 0
    free = free_memory() if free is None else free
    if not free:
        return 0
    workers = min(cores - 2, TIMELINE_MOST, int(free * .5 // WORKER_MEMORY))
    return workers if workers >= 2 else 0


def _plans_now():
    """The brush plans of this process (key as a plain tuple, plan), pickled for the workers, so
    they paint with exactly the same routes (a plan made again can differ in a few pixels)."""
    try:
        import adaptive_hand
        return pack([(tuple(k), v) for k, v in adaptive_hand._CACHE.items()])
    except Exception:
        return None


def _start_timeline_worker(payload, plans):
    if sys.platform != 'win32':
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtGui import QGuiApplication
    _STATE['app'] = QGuiApplication.instance() or QGuiApplication(['strokescribe-export'])
    if plans:
        try:
            import adaptive_hand
            for key, plan in pickle.loads(plans):
                adaptive_hand._CACHE[adaptive_hand._PlanKey(key)] = plan
        except Exception:
            pass                                    # the worker plans the brush routes itself
    import scenes
    _STATE['timeline'] = scenes._timeline_frames(**pickle.loads(payload))


def _timeline_chunk(start, stop):
    import zlib
    from frame_writer import rgba_bytes
    timeline = _STATE['timeline']
    frames = []
    for n in range(start, stop):
        data, _, _ = rgba_bytes(timeline.draw(n))
        frames.append(zlib.compress(data, 1))
    return frames


def timeline_parallel(job, total, width, height, write, progress, interrupted):
    """Frames 0..total-1 of the whole video drawn by workers; write(n, rgba) for each, in order.
    Returns how many were written: 0 when the workers could not start (the caller draws them),
    `total` when done. Raises InterruptedError when cancelled."""
    import multiprocessing
    import zlib
    from collections import deque
    from concurrent.futures import ProcessPoolExecutor
    workers = timeline_workers(total)
    LAST.clear(); LAST.update(workers=0, frames=0)
    if not workers:
        return 0
    try:
        payload = pack(job)
    except Exception:
        return 0                                     # something cannot go to a worker: one core
    try:
        pool = ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn'),
                                   initializer=_start_timeline_worker, initargs=(payload, _plans_now()))
    except Exception:
        return 0
    import applog
    applog.info('Export: drawing on %d worker processes', workers)
    size = width * height * 4
    chunks = deque()
    starts = iter(range(0, total, TIMELINE_CHUNK))
    done = 0
    try:
        def submit():
            start = next(starts, None)
            if start is not None:
                chunks.append((start, pool.submit(_timeline_chunk, start, min(total, start + TIMELINE_CHUNK))))
        for _ in range(workers + 2):                 # a few chunks ahead (memory), not the whole video
            submit()
        while chunks:
            start, future = chunks.popleft()
            try:
                frames = future.result()
            except Exception:
                if done == 0:
                    applog.info('Export: the workers could not draw; drawing on one core')
                    return 0
                raise
            submit()
            for j, packed in enumerate(frames):
                data = zlib.decompress(packed)
                if len(data) != size:
                    raise RuntimeError('A frame drawn by a worker has the wrong size.')
                write(start + j, data)
                done += 1
                LAST.update(workers=workers, frames=done)
                progress(done, total)
            if interrupted():
                raise InterruptedError('Export cancelled; partial frames remain in the export folder.')
        return done
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
