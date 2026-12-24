"""Starting faster: work done behind the opening screen instead of after it.

Written by: HENRY II · Date: 2026-12-24
Measured cause of the slow first start of a day: the first time Windows opens a program file it
checks it, about 6 ms per .dll or .pyd (later opens: 0.05 ms). Those checks waited in line.
`open_files()` asks for them side by side at the very beginning; `load_program()` runs behind the
opening screen and also loads the parts that the window would load one by one while it is built.
Everything here only prepares: when a part fails, the normal start does the same work again
and shows the error itself.
"""
import os
import sys
import threading
import time

LOADED = None                   # when load_program() was done (time.perf_counter), for the log

# Parts the main window needs while it is built (test_start_ahead checks that none is missing).
PARTS = ('app', 'engine', 'studio_workspace', 'applog', 'autosave', 'background_track', 'backgrounds', 'blend_modes',
         'board', 'camera', 'camera_clips', 'element_kinds', 'eraser', 'eraser_clips', 'export_job', 'font_picker',
         'font_stroke_reveal', 'frame_render', 'adaptive_hand', 'hand_layer', 'hand_scope', 'history', 'home_screen',
         'local_update', 'menus', 'move_in', 'overlays', 'paint_mode_dialog', 'picture_look', 'preflight',
         'prerender_dialog', 'preview_cache', 'project_lifecycle', 'projects', 'renders', 'rest_hands', 'scenes',
         'smooth', 'sticker_art', 'sticker_panel', 'stickers', 'stroke_timing', 'svg_appearance', 'text_style_panel',
         'theme', 'timeline_model', 'timeline_render', 'tools_kit', 'ui_icons', 'ui_sections', 'workspace_layout',
         'update_dialog', 'numpy.random', 'PySide6.QtSvg')

# Folders with the program files a start uses; big or unused files are left out by name.
FOLDERS = (('PySide6', ('Qt6Core.', 'Qt6Gui.', 'Qt6Widgets.', 'Qt6Svg.', 'Qt6Network.', 'Qt6Pdf.', 'QtCore.', 'QtGui.',
                        'QtWidgets.', 'QtSvg.', 'pyside6.', 'MSVCP140', 'VCRUNTIME140')),
           ('PySide6/plugins/platforms', ('qwindows.',)), ('PySide6/plugins/styles', ('',)),
           ('PySide6/plugins/imageformats', ('',)), ('PySide6/plugins/iconengines', ('',)),
           ('shiboken6', ('',)), ('numpy.libs', ('',)), ('numpy/_core', ('_multiarray_umath.',)),
           ('numpy/linalg', ('',)), ('numpy/random', ('',)), ('PIL', ('_imaging.', '_imagingft.')))
BUILT_IN = ('_ctypes.', 'libffi', '_bz2.', '_lzma.', '_elementtree.', 'pyexpat.', '_wmi.', '_socket.', '_hashlib.',
            '_queue.', '_uuid.', 'select.', 'libcrypto', '_ssl.', 'libssl')


def program_files():
    """The .dll and .pyd files a start uses, biggest first."""
    packages = next((p for p in sys.path if p.lower().endswith('site-packages')), None)
    places = [(os.path.join(sys.base_prefix, 'DLLs'), BUILT_IN)]
    if packages:
        places += [(os.path.join(packages, *folder.split('/')), names) for folder, names in FOLDERS]
    found = []
    for folder, names in places:
        try:
            with os.scandir(folder) as entries:
                found += [(e.stat().st_size, e.path) for e in entries
                          if e.name.endswith(('.dll', '.pyd')) and e.name.startswith(names)]
        except OSError:
            pass
    return [path for _size, path in sorted(found, reverse=True)]


def open_files(workers=8):
    """Open those files side by side in the background, so Windows checks them now. Returns the threads."""
    files = program_files()
    lock = threading.Lock()

    def work():
        while True:
            with lock:
                if not files:
                    return
                path = files.pop(0)
            try:
                with open(path, 'rb') as f:
                    f.read(1)
            except OSError:
                pass
    threads = [threading.Thread(target=work, name='start-files', daemon=True) for _ in range(workers)]
    for thread in threads:
        thread.start()
    return threads


def load_program():
    """Load the program's parts. Runs in the background while the opening screen plays."""
    for name in PARTS:
        try:
            __import__(name)            # not importlib: PySide reads each file once at a real import, do that here too
        except Exception:
            pass                        # the window loads it again and shows the error

    global LOADED
    LOADED = time.perf_counter()

    def drawing_tools():
        # OpenCV (74 MB) is not needed by Home: nobody waits for it, but the first drawing finds it ready.
        try:
            import cv2                  # noqa: F401
        except Exception:
            pass
    threading.Thread(target=drawing_tools, name='start-opencv', daemon=True).start()
