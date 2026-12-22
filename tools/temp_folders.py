"""Written by: HENRY II · Date: 2026-12-23

Temporary folders for the tests and review tools, deleted when the run ends.

Use temp_folder() instead of tempfile.mkdtemp(): nobody deletes a mkdtemp folder, not even
Windows, and frame caches left behind once filled 9 GB. A script that ends with os._exit
skips the automatic cleanup: call clean() first (tools/run_tests.py does).
"""
import atexit
import shutil
import tempfile

_folders = []


def temp_folder():
    """A new empty folder (its path as text), deleted when the program ends."""
    folder = tempfile.mkdtemp()
    _folders.append(folder)
    return folder


def clean():
    """Deletes the folders made here, and only those. A file still open is left alone."""
    while _folders:
        shutil.rmtree(_folders.pop(), ignore_errors=True)


atexit.register(clean)
