"""Written by: HENRY II · Date: 2026-12-23

Renders on Home (the owner: "see the space of the render folder, the space occupied and per
file, and decide to delete them, because they're getting big").

What is listed: every export folder StrokeScribe made (StrokeScribe_<date>_<time>, and the
<name>_<date>_<time> folders of Batch export) inside the folders exports were saved to, with
its files, and the ready frames Pre-render keeps for smooth playback.

Which folders: each export remembers where it was saved (render-places.json in the settings
folder). The first time, the places of earlier exports are read from StrokeScribe's own log.

Deleting: exports go to the Recycle Bin, never straight away for good. Only folders that look
like an export, inside a known place, can be deleted; links to other folders are never followed.
Pre-render frames are deleted at once: StrokeScribe makes them again when they are needed.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

VIDEOS = ('.mp4', '.webm', '.mov')
MADE_HERE = VIDEOS + ('.png', '.json', '.wav', '.svg')
FRAME = re.compile(r'frame_\d+\.png$', re.I)
EXPORT = re.compile(r'StrokeScribe_\d{8}_\d{6}(_\d+)?$')
BATCH = re.compile(r'.+_\d{8}_\d{6}(_\d+)?$')
LOGGED = re.compile(r'Export finished: Saved.*?((?:[A-Za-z]:\\|\\\\|/).*?)[\\/]StrokeScribe_\d{8}_\d{6}')


def size_text(size):
    size = float(size)
    for unit in ('bytes', 'KB', 'MB'):
        if size < 1024:
            return f'{size:.0f} {unit}' if unit != 'MB' or size >= 100 else f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.1f} GB'


def _is_link(path):
    return os.path.islink(path) or os.path.isjunction(path)


def is_render(folder):
    """True for a folder that StrokeScribe exported to."""
    folder = Path(folder)
    try:
        if _is_link(folder) or not folder.is_dir():
            return False
        if EXPORT.match(folder.name):
            return True
        # a batch folder is named after your file: its notes must be there too
        return bool(BATCH.match(folder.name)) and (folder / 'sequence.json').is_file()
    except OSError:
        return False


# ---------------------------------------------------------------- places

def _places_file():
    from preflight import config_path
    return config_path().parent / 'render-places.json'


def _tidy(paths):
    out, seen = [], set()
    for path in paths:
        path = Path(path)
        while EXPORT.match(path.name):          # an export saved inside another one
            path = path.parent
        key = os.path.normcase(str(path))
        if key not in seen:
            seen.add(key); out.append(str(path))
    return out


def _from_log():
    import applog
    found = []
    log = Path(applog.log_file())
    for path in (log, log.with_name(log.name + '.1')):
        try:
            found += LOGGED.findall(path.read_text(encoding='utf-8', errors='replace'))
        except OSError:
            pass
    return found


def places():
    """The folders exports were saved to."""
    try:
        return _tidy(str(p) for p in json.loads(_places_file().read_text(encoding='utf-8')))
    except Exception:
        found = _tidy(_from_log())
        _save(found)
        return found


def _save(paths):
    try:
        target = _places_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(paths, indent=1), encoding='utf-8')
    except OSError:
        pass


def remember(place):
    """An export is saved in `place`: Home lists it from now on. Never stops an export."""
    try:
        known = places()
        paths = _tidy(known + [str(place)])
        if paths != known:
            _save(paths)
    except Exception as exc:
        import applog; applog.error('Remembering the render folder', exc)


# ---------------------------------------------------------------- sizes

def _files(folder):
    """(path, bytes) of every file in a folder; links are not followed."""
    for root, folders, names in os.walk(folder):
        folders[:] = [f for f in folders if not _is_link(os.path.join(root, f))]
        for name in names:
            path = os.path.join(root, name)
            try:
                yield path, os.lstat(path).st_size
            except OSError:
                pass


def look_at(folder):
    """One render: {'path','name','size','modified','files','others'}. `files` are
    {'name','size','paths'}, biggest first; the PNG frames of a folder are one line."""
    folder = Path(folder)
    files, frames, others = [], {}, 0
    for path, size in _files(folder):
        name = os.path.relpath(path, folder)
        if FRAME.match(os.path.basename(path)):
            group = frames.setdefault(os.path.dirname(name), dict(size=0, paths=[]))
            group['size'] += size; group['paths'].append(path)
            continue
        others += not name.lower().endswith(MADE_HERE)
        files.append(dict(name=name, size=size, paths=[path]))
    for where, group in frames.items():
        label = f'PNG frames ({len(group["paths"]):,})'
        files.append(dict(group, name=os.path.join(where, label) if where else label))
    files.sort(key=lambda f: -f['size'])
    try:
        modified = folder.stat().st_mtime
    except OSError:
        modified = 0
    return dict(path=str(folder), name=folder.name, size=sum(f['size'] for f in files),
                modified=modified, files=files, others=others)


def list_renders(skip=()):
    """Every export in the known places, biggest first. skip: being exported right now."""
    skip = {os.path.normcase(str(p)) for p in skip}
    out = []
    for place in places():
        try:
            folders = [Path(e.path) for e in os.scandir(place) if e.is_dir(follow_symlinks=False)]
        except OSError:
            continue                            # unplugged drive, folder gone
        for folder in folders:
            if is_render(folder) and os.path.normcase(str(folder)) not in skip:
                out.append(look_at(folder))
    out.sort(key=lambda r: -r['size'])
    return out


def frames_size(folder):
    """Bytes of the ready preview frames kept on disk."""
    return sum(size for _, size in _files(folder)) if folder and os.path.isdir(folder) else 0


# ---------------------------------------------------------------- deleting

def to_recycle_bin(path):
    from PySide6.QtCore import QFile
    QFile.moveToTrash(str(path))
    return not os.path.lexists(path)            # what counts: is it gone from here


def delete_render(folder):
    """The whole export to the Recycle Bin. True when it is gone."""
    known = {os.path.normcase(p) for p in places()}
    if not is_render(folder) or os.path.normcase(str(Path(folder).parent)) not in known:
        return False
    return to_recycle_bin(folder)


def delete_file(folder, item):
    """One line of an export (a file, or its PNG frames together) to the Recycle Bin."""
    if not is_render(folder):
        return False
    inside = os.path.normcase(str(Path(folder))) + os.sep
    paths = [p for p in item['paths'] if os.path.normcase(p).startswith(inside)]
    if len(paths) != len(item['paths']) or not paths:
        return False
    if len(paths) == 1:
        return to_recycle_bin(paths[0])
    # Thousands of frames: gathered in one folder first, so the Recycle Bin gets one item.
    bundle = Path(paths[0]).parent / 'PNG frames'
    try:
        bundle.mkdir(exist_ok=True)
        for path in paths:
            os.replace(path, bundle / os.path.basename(path))
    except OSError:
        return False
    return to_recycle_bin(bundle)


# ---------------------------------------------------------------- the page on Home

def _page():
    import threading
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                                   QMenu, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem,
                                   QVBoxLayout, QWidget)
    DATA = Qt.ItemDataRole.UserRole
    TICK = Qt.CheckState.Checked

    class RendersPage(QWidget):
        """The renders with their sizes; tick what may go, then Delete."""
        back = Signal()
        total_changed = Signal(object)          # bytes in all
        _scanned = Signal(object, object, object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setObjectName('homeMain')
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            # set by the window
            self.busy_folders = lambda: []      # exports being made now
            self.frames_folder = lambda: None   # the ready preview frames
            self.clear_frames = None            # deletes them; False when it can't now
            self._token = None
            self._rows = []                     # what each line stands for
            m = QVBoxLayout(self); m.setContentsMargins(36, 30, 24, 24); m.setSpacing(14)
            head = QHBoxLayout()
            title = QLabel('Your renders'); title.setObjectName('homeTitle')
            head.addWidget(title); head.addStretch(1)
            self.add_button = QPushButton('Add a folder…')
            self.add_button.setToolTip('Also list the StrokeScribe exports in another folder. '
                                       'New exports are listed by themselves.')
            self.back_button = QPushButton('Back to projects')
            self.delete_button = QPushButton('Delete ticked')
            self.delete_button.setToolTip('Exports go to the Recycle Bin. It asks first.')
            for b in (self.delete_button, self.add_button, self.back_button):
                head.addWidget(b)
            m.addLayout(head)
            self.count_label = QLabel(); self.count_label.setObjectName('homeMuted')
            m.addWidget(self.count_label)
            self.tree = QTreeWidget(); self.tree.setObjectName('homeRenders')
            self.tree.setHeaderLabels(['Render', 'Size', 'Made', 'Folder'])
            self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.tree.setUniformRowHeights(True)
            header = self.tree.header()
            header.setStretchLastSection(True)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
            self.tree.setColumnWidth(0, 420); self.tree.setColumnWidth(1, 100)
            self.tree.setColumnWidth(2, 150)
            m.addWidget(self.tree, 1)
            note = QLabel('Open a line with its arrow to see the size of each file. Double-click a video to play it.')
            note.setObjectName('homeMuted'); m.addWidget(note)
            self.back_button.clicked.connect(self.back)
            self.add_button.clicked.connect(self.add_place)
            self.delete_button.clicked.connect(self.delete_ticked)
            self.tree.itemChanged.connect(lambda *_: self._show_ticked())
            self.tree.itemDoubleClicked.connect(self._open)
            self.tree.customContextMenuRequested.connect(self._menu)
            self._scanned.connect(self._fill)
            self._show_ticked()

        # ------------------------------------------------------------ reading
        def refresh(self):
            """Measure again, off the UI thread (a render can be thousands of files)."""
            token = self._token = object()
            busy, frames = list(self.busy_folders()), self.frames_folder()
            self.count_label.setText('Measuring…')

            def work():
                try:
                    found, size = list_renders(busy), frames_size(frames)
                except Exception as exc:
                    import applog; applog.error('Measuring the renders', exc)
                    found, size = [], 0
                try:
                    self._scanned.emit(token, found, size)
                except RuntimeError:
                    pass                        # the window closed meanwhile
            threading.Thread(target=work, daemon=True).start()

        def _fill(self, token, found, frames):
            if token is not self._token:
                return
            from home_screen import when
            self.tree.blockSignals(True)
            self.tree.clear(); self._rows = []

            def line(parent, texts, data):
                item = QTreeWidgetItem(parent, texts)
                item.setData(0, DATA, len(self._rows)); self._rows.append(data)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Unchecked)
                item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                return item
            if frames:
                item = line(self.tree, ['Pre-render frames', size_text(frames), '',
                                        'For smooth playback; made again when needed'],
                            dict(kind='frames', size=frames))
                item.setToolTip(0, 'The ready frames Pre-render keeps on this PC. Deleting them loses no video.')
            for render in found:
                top = line(self.tree, [render['name'], size_text(render['size']), when(render['modified']),
                                       str(Path(render['path']).parent)], dict(kind='render', **render))
                top.setFlags(top.flags() | Qt.ItemFlag.ItemIsAutoTristate)
                top.setToolTip(0, render['path'])
                for f in render['files']:
                    line(top, [f['name'], size_text(f['size'])],
                         dict(kind='file', folder=render['path'], **f))
            self.tree.blockSignals(False)
            total = frames + sum(r['size'] for r in found)
            n = len(found)
            self.count_label.setText(f'{size_text(total)} in all · {n} render{"s" if n != 1 else ""}, biggest first'
                                     if total or n else 'No renders yet. Your exports show up here with their size.')
            self.total_changed.emit(total)
            self._show_ticked()

        # ------------------------------------------------------------ deleting
        def _row(self, item):
            return self._rows[item.data(0, DATA)]

        def ticked(self):
            """What is ticked: whole renders, or single files of a render that is not."""
            out = []
            for i in range(self.tree.topLevelItemCount()):
                top = self.tree.topLevelItem(i)
                if top.checkState(0) == TICK:
                    out.append(self._row(top))
                else:
                    out += [self._row(top.child(k)) for k in range(top.childCount())
                            if top.child(k).checkState(0) == TICK]
            return out

        def _show_ticked(self):
            chosen = self.ticked()
            self.delete_button.setEnabled(bool(chosen))
            self.delete_button.setText(f'Delete ticked ({size_text(sum(d["size"] for d in chosen))})'
                                       if chosen else 'Delete ticked')

        def delete_ticked(self):
            self.delete(self.ticked())

        def delete(self, chosen):
            if not chosen:
                return
            size = size_text(sum(d['size'] for d in chosen))
            names = ['Pre-render frames' if d['kind'] == 'frames' else d['name'] for d in chosen]
            text = f'Delete {"this" if len(names) == 1 else f"these {len(names)}"} ({size})?\n\n' + '\n'.join(names[:8])
            if len(names) > 8:
                text += f'\nand {len(names) - 8} more'
            if any(d['kind'] != 'frames' for d in chosen):
                text += ('\n\nExports go to the Recycle Bin: the space is free once you empty it. '
                         'A Filmora project that uses one of these videos will not find it any more.')
            if any(d['kind'] == 'frames' for d in chosen):
                text += '\n\nPre-render frames are deleted at once. StrokeScribe makes them again when needed.'
            others = sum(d.get('others', 0) for d in chosen)
            if others:
                text += (f'\n\nCareful: {others} file{"s" if others != 1 else ""} in there '
                         f'{"were" if others != 1 else "was"} not made by a StrokeScribe export.')
            if QMessageBox.question(self, 'Delete renders', text,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                    QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
                return
            busy = {os.path.normcase(str(p)) for p in self.busy_folders()}
            left = []
            for d, name in zip(chosen, names):
                try:
                    if d['kind'] == 'frames':
                        ok = self.clear_frames is not None and self.clear_frames() is not False
                    elif os.path.normcase(d.get('folder') or d['path']) in busy:
                        ok = False
                    else:
                        ok = delete_render(d['path']) if d['kind'] == 'render' else delete_file(d['folder'], d)
                except Exception as exc:
                    import applog; applog.error('Deleting a render', exc)
                    ok = False
                if not ok:
                    left.append(name)
            import applog; applog.info('Renders: %d deleted, %d not', len(chosen) - len(left), len(left))
            if left:
                QMessageBox.warning(self, 'Delete renders',
                                    'Not deleted:\n\n' + '\n'.join(left[:8]) + '\n\nIt may be open in another '
                                    'program (Filmora, a video player) or still being made. Close it and try again.')
            self.refresh()

        # ------------------------------------------------------------ the rest
        def add_place(self):
            folder = QFileDialog.getExistingDirectory(self, 'Folder with StrokeScribe exports')
            if folder:
                remember(folder); self.refresh()

        def _open(self, item, _column=0):
            d = self._row(item)
            if d['kind'] == 'file' and d['paths'][0].lower().endswith(VIDEOS):
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl.fromLocalFile(d['paths'][0]))

        def _menu(self, where):
            item = self.tree.itemAt(where)
            if item is None:
                return
            d = self._row(item)
            menu = QMenu(self)
            if d['kind'] != 'frames':
                from home_screen import show_in_folder
                target = d['path'] if d['kind'] == 'render' else d['paths'][0]
                menu.addAction('Show in folder', lambda: show_in_folder(target))
            menu.addAction('Delete…', lambda: self.delete([d]))
            menu.exec(self.tree.viewport().mapToGlobal(where))

    return RendersPage


def RendersPage(*a, **k):
    return _page()(*a, **k)
