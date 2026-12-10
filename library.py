"""StrokeScribe Library: a safe home for your images and hands (like Canva uploads).

Files added to the library are COPIED into a folder you choose (default:
Documents/StrokeScribe Library), so they stay available even if the originals
are moved or deleted. Each category has its own sub-folder:

    Images/   pictures and SVGs to animate
    Hands/    hand PNGs (with their pen-tip position)
    Audio/    voiceovers and music

Deleted items go to a "Deleted items" folder inside the library, so nothing is
lost by accident. An index.json per category keeps names, dates and, for hands,
the pen tip.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

CATEGORIES = {'images': 'Images', 'hands': 'Hands', 'audio': 'Audio'}
# exp.72 (the user: a repertoire of hands to choose from, the same way for every hand):
# what a hand picture is for. Each hand row of the Hand panel opens the library on its kind.
HAND_KINDS = ('Drawing', 'Eraser', 'Resting', 'Move-in')


def guess_hand_kind(name):
    """The kind of a hand that has none saved yet, from its name (changeable in the Library)."""
    n = str(name).lower()
    if 'eras' in n:
        return 'Eraser'
    if 'rest' in n or 'palm' in n or 'flat' in n:
        return 'Resting'
    if 'move' in n or 'carr' in n or 'hold' in n and 'pen' not in n and 'pencil' not in n:
        return 'Move-in'
    return 'Drawing'


def kinds_shown(kind):
    """The kinds a hand row lists: the move-in hand can also use the (palm-down) resting hands."""
    return ('Move-in', 'Resting') if kind == 'Move-in' else (kind,)
TYPES = {'images': ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.svg'), 'hands': ('.png',),
         'audio': ('.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac', '.opus', '.wma')}
DELETED = 'Deleted items'


def _settings_path():
    from preflight import config_path
    return config_path().parent / 'library.json'


def default_root():
    home = Path.home()
    docs = home / 'Documents'
    return (docs if docs.is_dir() else home) / 'StrokeScribe Library'


def load_settings():
    try:
        data = json.loads(_settings_path().read_text())
    except Exception:
        data = {}
    data.setdefault('root', str(default_root()))
    data.setdefault('keep_imports', True)
    return data


def save_settings(data):
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


@dataclass
class Item:
    category: str
    file: str                 # file name inside the category folder
    name: str                 # display name
    added: float
    original: str = ''
    tip: tuple | None = None  # hands: pen tip (x, y) fractions
    path: Path = field(default=None, repr=False)
    artwork_file: Path | None = field(default=None,repr=False)
    kind: str = ''            # hands: one of HAND_KINDS

    @property
    def artwork(self):
        if self.artwork_file is None:
            return None
        try:
            if self.artwork_file.is_symlink() or self.artwork_file.stat().st_size>190_000_000:
                raise ValueError('Unsafe or oversized Library artwork record.')
            from artwork_assets import validate_assets
            return validate_assets(json.loads(self.artwork_file.read_text(encoding='utf-8')))
        except FileNotFoundError:
            return None


class Library:
    def __init__(self, root=None):
        self.root = Path(root or load_settings()['root'])

    def folder(self, category):
        path = self.root / CATEGORIES[category]
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _index_path(self, category):
        return self.folder(category) / 'index.json'

    def _read(self, category):
        try:
            data = json.loads(self._index_path(category).read_text(encoding='utf-8'))
        except Exception:
            data = {}
        return data

    def _write(self, category, data):
        path = self._index_path(category)
        temp = path.with_name('index.json.saving')
        temp.write_text(json.dumps(data, indent=2), encoding='utf-8')
        temp.replace(path)

    def items(self, category, search=''):
        """Library items, newest first. Files dropped into the folder by hand appear too."""
        folder = self.folder(category)
        index = self._read(category)
        changed = False
        for path in folder.iterdir():
            if path.is_file() and path.suffix.lower() in TYPES[category] and path.name not in index:
                index[path.name] = {'name': path.stem, 'added': path.stat().st_mtime, 'original': ''}
                changed = True
        for name in [n for n in index if not (folder / n).is_file()]:
            del index[name]
            changed = True
        if changed:
            self._write(category, index)
        items = []
        for file, info in index.items():
            tip = info.get('tip')
            item = Item(category, file, info.get('name', Path(file).stem), float(info.get('added', 0)),
                        info.get('original', ''), tuple(tip) if tip else None, folder / file)
            if category == 'hands':
                item.kind = info.get('kind') if info.get('kind') in HAND_KINDS else guess_hand_kind(item.name)
            import re
            record=info.get('artwork')
            if isinstance(record,str) and re.fullmatch(r'[a-f0-9]{64}\.json',record):
                item.artwork_file=folder/'.artwork'/record
            if search.lower() in item.name.lower() or search.lower() in item.file.lower():
                items.append(item)
        return sorted(items, key=lambda i: i.added, reverse=True)

    def add(self, category, source, name=None, tip=None, kind=None):
        """Copy a file into the library; a hand gets its kind (kept if it was already in)."""
        item = self._add(category, source, name, tip)
        if category == 'hands' and kind in HAND_KINDS and not self._read('hands').get(item.file, {}).get('kind'):
            self.set_kind(item, kind)
        return item

    def set_kind(self, item, kind):
        """What a hand is for (one of HAND_KINDS)."""
        if kind not in HAND_KINDS:
            raise ValueError(f'Unknown kind of hand: {kind}')
        index = self._read(item.category)
        index.setdefault(item.file, {'name': item.name, 'added': item.added})
        index[item.file]['kind'] = kind
        self._write(item.category, index)
        item.kind = kind

    def mirror(self, item):
        """exp.72 (the user: every hand can be mirrored to make left and right hands): a
        left-right mirrored copy of a hand, next to it, with the same kind and its pen tip
        moved to match. The original stays. Asking again returns the copy already made."""
        if item.category != 'hands':
            raise ValueError('Only hands can be mirrored.')
        from PIL import Image, ImageOps
        index = self._read('hands')
        for file, info in index.items():
            if info.get('mirror_of') == item.file and (self.folder('hands') / file).is_file():
                return next(i for i in self.items('hands') if i.file == file)
        folder = self.folder('hands')
        stem = Path(item.file).stem
        target = folder / f'{stem} (mirrored).png'
        n = 2
        while target.exists():
            target = folder / f'{stem} (mirrored {n}).png'
            n += 1
        with Image.open(item.path) as image:
            ImageOps.mirror(image.convert('RGBA')).save(target)
        index[target.name] = {'name': f'{item.name} (mirrored)', 'added': time.time(),
                              'original': str(item.path), 'mirror_of': item.file,
                              'kind': item.kind or guess_hand_kind(item.name)}
        if item.tip:
            index[target.name]['tip'] = [1. - float(item.tip[0]), float(item.tip[1])]
        self._write('hands', index)
        return next(i for i in self.items('hands') if i.file == target.name)

    def _add(self, category, source, name=None, tip=None):
        """Copy a file into the library (a file already in it is returned as is)."""
        source = Path(source)
        if source.suffix.lower() not in TYPES[category]:
            raise ValueError(f'{source.name}: this kind of file cannot go into {CATEGORIES[category]}.')
        folder = self.folder(category)
        try:
            if source.resolve().parent == folder.resolve():
                return next(i for i in self.items(category) if i.file == source.name)
        except (OSError, StopIteration):
            pass
        # Same content already in the library? Reuse it instead of a duplicate.
        size = source.stat().st_size
        for existing in folder.iterdir():
            if existing.is_file() and existing.suffix.lower() == source.suffix.lower() \
                    and existing.stat().st_size == size and existing.read_bytes() == source.read_bytes():
                return next(i for i in self.items(category) if i.file == existing.name)
        target = folder / source.name
        n = 2
        while target.exists():
            target = folder / f'{source.stem} ({n}){source.suffix}'
            n += 1
        shutil.copy2(source, target)
        index = self._read(category)
        index[target.name] = {'name': name or source.stem, 'added': time.time(), 'original': str(source)}
        if tip:
            index[target.name]['tip'] = [float(tip[0]), float(tip[1])]
        self._write(category, index)
        return next(i for i in self.items(category) if i.file == target.name)

    def set_artwork(self,item,metadata):
        """Store paired sources separately, keeping ordinary Library listing small."""
        import hashlib
        from artwork_assets import validate_assets
        metadata=validate_assets(metadata)
        encoded=json.dumps(metadata,separators=(',',':'),sort_keys=True)
        filename=hashlib.sha256(encoded.encode('utf-8')).hexdigest()+'.json'
        folder=self.folder(item.category)/'.artwork';folder.mkdir(exist_ok=True)
        target=folder/filename
        if target.is_symlink():
            raise ValueError('Unsafe Library artwork record.')
        temporary=folder/(filename+'.saving')
        if temporary.is_symlink():
            raise ValueError('Unsafe Library artwork staging entry.')
        temporary.write_text(encoded,encoding='utf-8');temporary.replace(target)
        index=self._read(item.category)
        if item.file not in index:
            raise ValueError('Artwork item is not in this Library.')
        index[item.file]['artwork']=filename
        self._write(item.category,index)
        item.artwork_file=target
        return item

    def artwork_for(self,path):
        path=Path(path)
        if path.resolve().parent!=self.folder('images').resolve():
            return None
        item=next((i for i in self.items('images') if i.file==path.name),None)
        return item.artwork if item else None

    def set_tip(self, item, tip):
        index = self._read(item.category)
        index.setdefault(item.file, {'name': item.name, 'added': item.added})
        index[item.file]['tip'] = [float(tip[0]), float(tip[1])]
        self._write(item.category, index)

    def tip_for(self, path):
        """Saved pen tip for a hand file in the library, or None."""
        path = Path(path)
        try:
            if path.resolve().parent != self.folder('hands').resolve():
                return None
        except OSError:
            return None
        tip = self._read('hands').get(path.name, {}).get('tip')
        return tuple(tip) if tip else None

    def rename(self, item, name):
        index = self._read(item.category)
        if item.file in index:
            index[item.file]['name'] = name.strip() or item.name
            self._write(item.category, index)

    def delete(self, item):
        """Move to 'Deleted items' (recoverable), never erase."""
        trash = self.root / DELETED / CATEGORIES[item.category]
        trash.mkdir(parents=True, exist_ok=True)
        target = trash / item.file
        n = 2
        while target.exists():
            target = trash / f'{Path(item.file).stem} ({n}){Path(item.file).suffix}'
            n += 1
        shutil.move(str(item.path), str(target))
        index = self._read(item.category)
        index.pop(item.file, None)
        self._write(item.category, index)
        return target

    def move_to(self, new_root):
        """Safely migrate the complete library, even into an existing library.

        Copy and verify *everything* before updating the configured root or
        deleting the old folder. A filename collision with different contents
        receives a numbered name, and its index metadata follows the rename.
        An interrupted copy leaves the original library fully usable.
        """
        import hashlib
        import uuid

        old_root = self.root.resolve()
        # Keep the user's original spelling (Windows temp folders can use
        # short 8.3 names that Path.resolve expands), but validate using
        # canonical paths to prevent nested/self moves.
        new_root = Path(new_root)
        canonical_new = new_root.resolve()
        if canonical_new == old_root:
            return self.root
        if canonical_new.is_relative_to(old_root) or old_root.is_relative_to(canonical_new):
            raise ValueError('Choose a Library folder outside the existing Library tree.')

        def identical(a, b):
            if a.stat().st_size != b.stat().st_size:
                return False
            def digest(path):
                h = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1 << 20), b''):
                        h.update(chunk)
                return h.digest()
            return digest(a) == digest(b)

        # A failed transfer must not switch the configured Library location.
        new_root.mkdir(parents=True, exist_ok=True)
        mappings = {}
        index_dirs = set(CATEGORIES.values())
        sources = sorted(p for p in old_root.rglob('*') if p.is_file() or p.is_symlink()) \
            if old_root.is_dir() else []
        for source in sources:
            if source.is_symlink():
                raise ValueError('Library contains a symlink; move it manually before relocation.')
            rel = source.relative_to(old_root)
            if len(rel.parts) == 2 and rel.parts[0] in index_dirs and rel.name == 'index.json':
                continue
            folder = new_root / rel.parent
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / source.name
            if target.exists() and not identical(source, target):
                number = 2
                while True:
                    other = folder / f'{source.stem} ({number}){source.suffix}'
                    if not other.exists() or identical(source, other):
                        target = other
                        break
                    number += 1
            if not target.exists():
                temporary = folder / ('.' + target.name + '.' + uuid.uuid4().hex + '.migrating')
                try:
                    shutil.copy2(source, temporary)
                    if not identical(source, temporary):
                        raise OSError('Library copy failed verification: ' + str(rel))
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
            if not identical(source, target):
                raise OSError('Library destination failed verification: ' + str(rel))
            mappings[rel] = target.relative_to(new_root)

        # Merge every category index *after* the bytes have been verified.
        for label in CATEGORIES.values():
            source_index = old_root / label / 'index.json'
            destination_index = new_root / label / 'index.json'
            if not source_index.is_file() and not destination_index.is_file():
                continue
            old_data = json.loads(source_index.read_text(encoding='utf-8')) if source_index.is_file() else {}
            merged = json.loads(destination_index.read_text(encoding='utf-8')) if destination_index.is_file() else {}
            for name, metadata in old_data.items():
                mapped = mappings.get(Path(label) / name)
                if mapped is None:
                    continue
                target_name = mapped.name
                if target_name not in merged:
                    merged[target_name] = metadata
                else:
                    # Reused byte-identical file, possibly a numbered name from
                    # an interrupted earlier move. Preserve existing metadata,
                    # but transfer missing source attributes (notably pen tip).
                    for key, value in metadata.items():
                        merged[target_name].setdefault(key, value)
            destination_index.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination_index.with_name('index.json.migrating')
            temporary.write_text(json.dumps(merged, indent=2), encoding='utf-8')
            os.replace(temporary, destination_index)

        settings = load_settings()
        settings['root'] = str(new_root)
        save_settings(settings)
        self.root = new_root
        if old_root.is_dir():
            shutil.rmtree(old_root)
        return new_root


def reveal(path):
    """Show a file or folder in Explorer / Finder."""
    import subprocess
    path = Path(path)
    if sys.platform == 'win32':
        subprocess.Popen(['explorer', '/select,', str(path)] if path.is_file() else ['explorer', str(path)])
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', '-R', str(path)])
    else:
        subprocess.Popen(['xdg-open', str(path if path.is_dir() else path.parent)])
