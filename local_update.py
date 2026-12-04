"""Offline updates on this PC (HENRY II, 2026-12-04).

StrokeScribe runs straight from its folder, so a new version is "installed" as soon as its
files are written. Whoever installs it (an AI working in the folder, or `git pull`) then writes
a small ready note:

    python local_update.py "What changed, in one line"

The running app checks the note every few seconds and, when it is newer than the version it
started with, offers "Restart now" (it never restarts on its own). The note is written only
when the files are finished, so the app is never restarted onto half-written files.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
NOTE_NAME = '.strokescribe-local-update.json'
MAX_NOTE_BYTES = 64 * 1024        # a ready note is a line of text; anything bigger is ignored
MAX_TEXT = 200                    # characters shown in the banner


def note_path(app_dir=APP_DIR) -> Path:
    return Path(app_dir) / NOTE_NAME


def note_stamp(app_dir=APP_DIR):
    """When the ready note was last written (None if there is none)."""
    try:
        return note_path(app_dir).stat().st_mtime_ns
    except OSError:
        return None


def read_note(app_dir=APP_DIR) -> dict:
    """The note's text, checked: always a dict with short plain 'version' and 'changes'."""
    path = note_path(app_dir)
    data = {}
    try:
        if path.stat().st_size <= MAX_NOTE_BYTES:
            loaded = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict):
                data = loaded
    except (OSError, ValueError):
        pass
    def clean(value):
        text = ' '.join(str(value or '').split())     # one line, no control characters
        return text[:MAX_TEXT]
    return {'version': clean(data.get('version')), 'changes': clean(data.get('changes'))}


def newer_note(baseline, app_dir=APP_DIR):
    """(stamp, note) when a note newer than `baseline` exists, else (baseline, None)."""
    stamp = note_stamp(app_dir)
    if stamp is None or (baseline is not None and stamp <= baseline):
        return baseline, None
    return stamp, read_note(app_dir)


def write_note(changes, app_dir=APP_DIR):
    """Announce a finished version to the running app."""
    sys.path.insert(0, str(app_dir))
    try:
        from version import APP_VERSION
    except Exception:
        APP_VERSION = ''
    note = {'version': APP_VERSION, 'changes': ' '.join(str(changes).split())[:MAX_TEXT],
            'installed': datetime.now().isoformat(timespec='seconds')}
    path = note_path(app_dir)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(note, indent=1), encoding='utf-8')
    os.replace(tmp, path)          # the app never reads a half-written note
    return path


if __name__ == '__main__':
    if len(sys.argv) < 2 or not ' '.join(sys.argv[1:]).strip():
        print('Usage: python local_update.py "What changed, in one line"')
        sys.exit(2)
    print('Ready note written:', write_note(' '.join(sys.argv[1:])))
