"""Local AI image engine: installs and runs ComfyUI in the background.

Nothing here runs unless the user installs the engine from the Create Image
window. Everything lives in one folder the user can choose (models are big):

    <root>/venv            Python environment with PyTorch (CUDA) for the engine
    <root>/ComfyUI         ComfyUI, pinned release
    <root>/data/models     model files (diffusion_models, text_encoders, vae, loras)
    <root>/data/custom_nodes/ComfyUI-GGUF   loader for compressed (GGUF) models
    <root>/data/input, output

The engine is started as a hidden local server (127.0.0.1 only) when an image
is requested, and stopped with the app.
"""
from __future__ import annotations

import io
import hashlib
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import tempfile
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path

COMFY_VERSION = 'v0.41.1'
COMFY_ZIP = f'https://github.com/comfyanonymous/ComfyUI/archive/refs/tags/{COMFY_VERSION}.zip'
GGUF_COMMIT = '6ea2651e7df66d7585f6ffee804b20e92fb38b8a'
GGUF_ZIP = f'https://github.com/city96/ComfyUI-GGUF/archive/{GGUF_COMMIT}.zip'
TORCH_INDEX = {'nvidia': 'https://download.pytorch.org/whl/cu130',
               'cpu': 'https://download.pytorch.org/whl/cpu'}
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


# ---------------------------------------------------------------- settings

def _settings_path():
    from preflight import config_path
    return config_path().parent / 'ai_engine.json'


def engine_log_path():
    """Persistent local ComfyUI output; separate from StrokeScribe's app log."""
    return _settings_path().parent / 'logs' / 'ai-engine.log'


def default_root():
    if sys.platform == 'win32' and os.environ.get('LOCALAPPDATA'):
        return Path(os.environ['LOCALAPPDATA']) / 'StrokeScribe' / 'ai-engine'
    return Path.home() / '.local' / 'share' / 'StrokeScribe' / 'ai-engine'


def load_settings():
    try:
        data = json.loads(_settings_path().read_text())
    except Exception:
        data = {}
    data.setdefault('root', str(default_root()))
    data.setdefault('accepted_licenses', [])
    data.setdefault('variant_override', {})
    from ai_resources import limits
    data['resource_warning']=limits(data.get('resource_warning'))
    data.setdefault('release_ai_memory_on_close', True)
    return data


def save_settings(data):
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))



def reserve_vram_gb():
    """exp.234: graphics memory (GB) the engine keeps free besides the model: on a Windows PC
    with an NVIDIA card of up to 24 GB, 3 GB (2 GB on bigger cards). None elsewhere (Linux
    raises an error when the card is full; nothing to guard)."""
    if os.name != 'nt':
        return None
    try:
        from ai_models import detect_hardware
        hw = detect_hardware()
    except Exception:
        return None
    if not hw.nvidia or not hw.vram_gb:
        return None
    return 3.0 if hw.vram_gb <= 24.5 else 2.0

class Paths:
    def __init__(self, root=None):
        self.root = Path(root or load_settings()['root'])
        self.venv = self.root / 'venv'
        self.comfy = self.root / 'ComfyUI'
        self.data = self.root / 'data'
        self.models = self.data / 'models'
        self.custom_nodes = self.data / 'custom_nodes'
        self.input = self.data / 'input'
        self.output = self.data / 'output'
        self.marker = self.root / 'engine.json'

    @property
    def python(self):
        return self.venv / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')

    def model_path(self, model_file):
        return self.models / model_file.folder / model_file.name

    def engine_installed(self):
        # A power failure can interrupt the two-directory rename between
        # ComfyUI -> ComfyUI.previous and staged -> ComfyUI. Restore the
        # previous working engine before reporting the installation missing.
        # Never remove a previous-version backup during an ordinary check.
        previous = self.comfy.with_name(self.comfy.name + '.previous')
        if not self.comfy.exists() and previous.is_dir():
            recover_engine_folder(self.comfy)
        try:
            info = json.loads(self.marker.read_text())
        except Exception:
            return False
        return (info.get('comfy') == COMFY_VERSION and self.python.is_file()
                and (self.comfy / 'main.py').is_file())

    def has_files(self, files):
        """Require valid byte size and, where published, a trusted SHA-256."""
        for item in files:
            path = self.model_path(item)
            if not path.is_file():
                return False
            if not (item.size_ok(path.stat().st_size) if hasattr(item, 'size_ok')
                    else path.stat().st_size == item.size):
                # A verified official model revision can differ in size from
                # the original static registry entry; require the recorded
                # size and file timestamp from the completed update swap.
                from model_updates_live import recorded_revision
                if recorded_revision(self, item) is None:
                    return False
                continue
            checksum = getattr(item, 'sha256', None)
            if checksum:
                h = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1 << 20), b''):
                        h.update(chunk)
                if h.hexdigest() != checksum.lower():
                    return False
        return True


# ---------------------------------------------------------------- downloads

class Cancelled(Exception):
    pass


CONNECTIONS = 8                  # parallel connections for a big model file
SEGMENT = 32 << 20               # bytes per piece (each piece is resumable)
BLOCK = 256 << 10                # read size: small, so Cancel works within a moment
SOCKET_TIMEOUT = 20              # seconds without data before a connection is retried
PARALLEL_FROM = 64 << 20         # files smaller than this use one connection
RETRIES = []                     # (file, piece, problem) of the last downloads, for the engine log


def _open(url, start=None, end=None, timeout=SOCKET_TIMEOUT):
    request = urllib.request.Request(url, headers={'User-Agent': 'StrokeScribe'})
    if start is not None:
        request.add_header('Range', f'bytes={start}-{"" if end is None else end}')
    return urllib.request.urlopen(request, timeout=timeout)


def download(url, target, size=None, progress=None, cancelled=lambda: False, connections=None, sha256=None):
    """Download with resume, progress(done, total) and size check.

    Big files with a known size are fetched in pieces over several connections
    at once (much faster where one connection is slowed down, as with Hugging
    Face from some countries); finished pieces are remembered in <name>.part.json,
    so a stopped download continues where it stopped."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if sha256 is not None:
        if not re.fullmatch(r'[0-9a-fA-F]{64}', sha256):
            raise ValueError('Invalid SHA-256 expected checksum.')
        sha256 = sha256.lower()

    def matches_hash(path):
        if sha256 is None:
            return True
        digest = hashlib.sha256()
        with Path(path).open('rb') as stream:
            for block in iter(lambda: stream.read(1 << 20), b''):
                digest.update(block)
        return digest.hexdigest() == sha256

    def finalize_part(part):
        if not matches_hash(part):
            part.unlink(missing_ok=True)
            part.with_name(part.name + '.json').unlink(missing_ok=True)
            raise RuntimeError('SHA-256 checksum mismatch for ' + target.name +
                               '; invalid bytes were discarded; retry download.')
        part.replace(target)
        return target

    if size and target.is_file() and target.stat().st_size == size and matches_hash(target):
        if progress:
            progress(size, size)
        return target
    part = target.with_name(target.name + '.part')
    connections = CONNECTIONS if connections is None else connections
    if size and size >= PARALLEL_FROM and connections > 1:
        try:
            final = _resolve(url)
        except Cancelled:
            raise
        except Exception:
            final = None
        if final:
            _download_pieces(final, url, part, size, progress, cancelled, connections)
            return finalize_part(part)
    _download_single(url, part, size, progress, cancelled)
    if size and part.stat().st_size != size:
        raise RuntimeError(f'{target.name} is incomplete ({part.stat().st_size} of {size} bytes). '
                           'Try again to resume.')
    return finalize_part(part)


def _resolve(url):
    """The file's real address after redirects, if the server sends pieces (Range); else None."""
    with _open(url, 0, 0) as response:
        if response.status != 206:
            return None
        return response.geturl()


def _download_single(url, part, size, progress, cancelled):
    done = part.stat().st_size if part.is_file() else 0
    if size and done > size:
        part.unlink(); done = 0
    sidecar = part.with_name(part.name + '.json')
    if sidecar.is_file():                       # pieces of a parallel download: start again
        sidecar.unlink(); part.unlink(missing_ok=True); done = 0
    try:
        response = _open(url, done if done else None, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and size and done == size:     # already complete
            return
        raise RuntimeError(f'Download failed ({exc.code}) for {url}') from exc
    with response:
        if done and response.status != 206:                # server ignored the resume
            done = 0
        total = size or (done + int(response.headers.get('Content-Length') or 0)) or None
        with open(part, 'ab' if done else 'wb') as out:
            while True:
                if cancelled():
                    raise Cancelled('Download paused; it continues where it stopped next time.')
                block = response.read(BLOCK)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(done, total)


MIN_SPLIT = 4 << 20              # a piece is shared with an idle connection only if this much is left


def _merge(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _missing(done, size):
    gaps, at = [], 0
    for a, b in _merge(done):
        if a > at:
            gaps.append([at, a - 1])
        at = max(at, b + 1)
    if at < size:
        gaps.append([at, size - 1])
    return gaps


def _download_pieces(final, original, part, size, progress, cancelled, connections):
    """Fetch [0, size) in pieces over several connections.

    Pieces wait in a queue. When the queue is empty, an idle connection takes the
    second half of the piece with the most bytes left (one slow connection must not
    keep the whole file waiting). Downloaded byte ranges are saved in the .part.json
    file, so a stopped download continues where it stopped."""
    import threading
    from collections import deque
    sidecar = part.with_name(part.name + '.json')
    done = []
    if part.is_file():
        try:
            info = json.loads(sidecar.read_text())
            if info.get('size') == size and 'ranges' in info:
                done = [list(r) for r in info['ranges']]
            elif info.get('size') == size and 'done' in info:          # pieces of exp.46
                seg = int(info.get('segment') or SEGMENT)
                done = [[i * seg, min(size, (i + 1) * seg) - 1] for i in info['done']]
        except Exception:
            have = part.stat().st_size                 # an older one-connection download
            done = [[0, min(have, size) - 1]] if have else []
    with open(part, 'r+b' if part.is_file() else 'w+b') as f:
        f.truncate(size)
    todo = deque()
    for a, b in _missing(done, size):
        for x in range(a, b + 1, SEGMENT):
            todo.append([x, min(b, x + SEGMENT - 1)])
    lock = threading.Lock()
    stop = threading.Event()
    state = dict(url=final, error=None, failures=0)
    active = {}                                       # id -> {'start', 'pos', 'end', 'response'}

    def save():
        sidecar.write_text(json.dumps(dict(size=size, ranges=_merge(done))))

    def next_piece():
        with lock:
            if todo:
                return todo.popleft()
            # Share the slowest remaining piece.
            best = max(active.values(), key=lambda e: e['end'] - e['pos'], default=None)
            if best is None or best['end'] - best['pos'] + 1 < 2 * MIN_SPLIT:
                return None
            mid = (best['pos'] + best['end']) // 2
            piece = [mid + 1, best['end']]
            best['end'] = mid
            return piece

    def fetch(a, b, out, key):
        entry = dict(start=a, pos=a, end=b, response=None)
        with lock:
            active[key] = entry
        try:
            response = _open(state['url'], a, b)
            entry['response'] = response
            with response:
                if response.status != 206:
                    raise RuntimeError('The server stopped sending pieces.')
                while not stop.is_set():
                    block = response.read(BLOCK)
                    if not block:
                        break
                    with lock:
                        pos, end = entry['pos'], entry['end']
                        take = max(0, min(len(block), end - pos + 1))
                        entry['pos'] = pos + take
                    if take:
                        out.seek(pos)
                        out.write(block[:take])
                    if pos + take > end:
                        break                          # this piece (maybe shortened) is complete
            if stop.is_set():
                return
            if entry['pos'] <= entry['end']:
                raise RuntimeError('A piece of the download was cut off.')
        except Exception as exc:
            if stop.is_set():
                return
            with lock:
                state['failures'] += 1
                failures = state['failures']
                if entry['pos'] <= entry['end']:
                    todo.append([entry['pos'], entry['end']])      # the rest, again later
            RETRIES.append((part.name, a, f'{type(exc).__name__}: {exc}'[:160]))
            del RETRIES[:-50]
            if failures > 12:
                state['error'] = exc
                stop.set()
                return
            if getattr(exc, 'code', None) in (401, 403, 404, 410):  # the signed address expired
                try:
                    state['url'] = _resolve(original) or state['url']
                except Exception:
                    pass
            stop.wait(min(20, 1.5 ** failures))
        finally:
            with lock:
                active.pop(key, None)
                if entry['pos'] > entry['start']:
                    done.append([entry['start'], entry['pos'] - 1])

    def worker(n):
        with open(part, 'r+b') as out:
            while not stop.is_set():
                piece = next_piece()
                if piece is None:
                    with lock:
                        busy = bool(active) or bool(todo)
                    if not busy:
                        return
                    stop.wait(.2)                     # maybe a failed piece comes back
                    continue
                fetch(piece[0], piece[1], out, (n, piece[0]))

    count = max(1, min(connections, len(todo) * 2 or 1))
    threads = [threading.Thread(target=worker, args=(n,), daemon=True) for n in range(count)]
    for t in threads:
        t.start()

    def received():
        with lock:
            return sum(b - a + 1 for a, b in _merge(done)) + sum(e['pos'] - e['start'] for e in active.values())
    try:
        while any(t.is_alive() for t in threads):
            if cancelled():
                stop.set()
                with lock:
                    responses = [e['response'] for e in active.values() if e['response'] is not None]
                for response in responses:
                    try:
                        response.close()               # wakes a connection that waits for data
                    except Exception:
                        pass
                for t in threads:
                    t.join(2)
                with lock:
                    save()
                raise Cancelled('Download paused; it continues where it stopped next time.')
            if progress:
                progress(received(), size)
            time.sleep(.25)
    finally:
        stop.set()
    with lock:
        save()
        missing = _missing(done, size)
    if state['error'] is not None:
        raise RuntimeError(f'Download failed for {part.name[:-5]}: {state["error"]}. '
                           'Try again: it continues where it stopped.')
    if missing:
        raise RuntimeError(f'{part.name[:-5]} is incomplete. Try again: it continues where it stopped.')
    if progress:
        progress(size, size)
    sidecar.unlink(missing_ok=True)


def free_space_gb(path):
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return None


# ---------------------------------------------------------------- moving the engine folder

def _is_link(path):
    path = Path(path)
    return path.is_symlink() or bool(getattr(os.path, 'isjunction', lambda _: False)(path))


def folder_has_files(path):
    """True when the folder exists and holds anything (an engine, models, leftovers)."""
    path = Path(path)
    try:
        return path.is_dir() and any(path.iterdir())
    except OSError:
        return False


def move_engine(old_root, new_root, progress=lambda done, total, name: None,
                cancelled=lambda: False):
    """Move the whole AI engine folder (engine, Python, models) to ``new_root``.

    Every file is first copied into a staging folder next to ``new_root`` and its size
    checked; only when all of it is in place is the staging folder renamed to
    ``new_root`` and the old folder deleted. A failure or cancel removes the staging
    folder and leaves the old engine untouched. The caller switches the setting only
    after this returns. Returns ``{'files', 'bytes', 'old_removed'}``.
    """
    import uuid
    old_root, new_root = Path(old_root), Path(new_root)
    if not old_root.is_dir():
        raise ValueError(f'There is no AI engine folder to move at {old_root}.')
    if _is_link(old_root) or _is_link(new_root):
        raise ValueError('The AI engine folder is a link to another place. Move it manually.')
    old_real, new_real = old_root.resolve(), new_root.resolve()
    if old_real == new_real:
        return {'files': 0, 'bytes': 0, 'old_removed': False}
    if new_real.is_relative_to(old_real) or old_real.is_relative_to(new_real):
        raise ValueError('Choose a folder outside the current AI engine folder.')
    if folder_has_files(new_root):
        raise ValueError(f'{new_root} already contains files. Choose an empty folder.')

    sources, folders = [], []
    for current, dirs, files in os.walk(old_root):
        current = Path(current)
        for name in dirs + files:
            if _is_link(current / name):
                raise ValueError('The AI engine folder contains a link '
                                 f'({current / name}). Move it manually.')
        folders.extend(current / d for d in dirs)
        sources.extend(current / f for f in files)
    total = sum(p.stat().st_size for p in sources)
    free = free_space_gb(new_root)
    if free is not None and free * 1e9 < total + 1e9:
        raise OSError(f'Not enough space: the AI engine needs about {total / 1e9:.0f} GB '
                      f'but only {free:.0f} GB is free there.')

    new_root.parent.mkdir(parents=True, exist_ok=True)
    stage = new_root.with_name(new_root.name + '.moving-' + uuid.uuid4().hex[:8])
    done = 0
    try:
        stage.mkdir()
        for folder in folders:
            (stage / folder.relative_to(old_root)).mkdir(parents=True, exist_ok=True)
        for source in sources:
            if cancelled():
                raise Cancelled('Move cancelled. The AI engine stays in its old folder.')
            rel = source.relative_to(old_root)
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            if target.stat().st_size != source.stat().st_size:
                raise OSError(f'Copy check failed for {rel}. The AI engine stays in its old folder.')
            done += source.stat().st_size
            progress(done, total, str(rel))
        if new_root.exists():
            new_root.rmdir()          # empty (checked above); the staged folder takes its place
        os.replace(stage, new_root)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    try:
        shutil.rmtree(old_root)
        old_removed = True
    except OSError:
        old_removed = False           # the new copy is complete; leftovers can be deleted by hand
    return {'files': len(sources), 'bytes': total, 'old_removed': old_removed}


# ---------------------------------------------------------------- installing the engine

def _run(cmd, log, cancelled, cwd=None):
    """Run a subprocess with prompt cancellation even if it prints nothing.

    A dedicated reader drains stdout; the owner can check cancellation every
    100ms rather than blocking indefinitely waiting for a line from pip.
    """
    import queue
    import threading
    if cancelled():
        raise Cancelled('Installation cancelled before starting.')
    log('> ' + ' '.join(str(c) for c in cmd))
    proc = subprocess.Popen([str(c) for c in cmd], cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors='replace',
                            creationflags=NO_WINDOW)
    lines = queue.Queue()
    def read_output():
        try:
            for item in proc.stdout:
                lines.put(item.rstrip())
        finally:
            lines.put(None)
    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    try:
        while True:
            if cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise Cancelled('Installation cancelled.')
            try:
                message = lines.get(timeout=.1)
            except queue.Empty:
                if proc.poll() is not None and not reader.is_alive():
                    break
                continue
            if message is None:
                break
            log(message)
        if proc.wait() != 0:
            raise RuntimeError(f'Step failed: {Path(str(cmd[0])).name} {" ".join(map(str, cmd[1:3]))}')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout is not None:
            proc.stdout.close()
        reader.join(timeout=1)


def _base_python():
    exe = Path(getattr(sys, '_base_executable', None) or sys.executable)
    if exe.name.lower() in ('pythonw.exe', 'strokescribe.exe') and (exe.parent / 'python.exe').is_file():
        exe = exe.parent / 'python.exe'          # the installed app runs windowless
    return str(exe)


def recover_engine_folder(target):
    """Restore the old engine if an interrupted folder swap left no active one."""
    target = Path(target)
    previous = target.with_name(target.name + '.previous')
    if not previous.is_dir():
        return False
    if target.is_symlink() or previous.is_symlink():
        raise RuntimeError('Unsafe symlink in AI engine recovery folders.')
    if target.exists():
        # An available engine does not prove an older backup is disposable.
        # Preserve ComfyUI.previous until a separate, verified cleanup.
        return False
    os.replace(previous, target)
    return True


def _extract_zip(data, target, strip_top=True, cancelled=lambda: False):
    """Stage a whole verified engine folder before replacing the current one."""
    from archive_safety import validate_archive
    target = Path(target)
    if target.is_symlink():
        raise ValueError('AI engine destination cannot be a symlink.')
    target.parent.mkdir(parents=True, exist_ok=True)
    previous = target.with_name(target.name + '.previous')
    recover_engine_folder(target)
    # Never overwrite or delete an unresolved recovery backup. If both
    # directories exist, the app cannot safely infer which should survive.
    if previous.exists() or previous.is_symlink():
        raise RuntimeError('An older AI engine backup is still present. '
                           'Inspect ComfyUI.previous before replacing the engine.')
    stage = Path(tempfile.mkdtemp(prefix=target.name + '.staging-', dir=str(target.parent)))
    moved_old = False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            prefix = ''
            if strip_top:
                roots = {info.filename.split('/', 1)[0]
                         for info in archive.infolist() if info.filename}
                if len(roots) != 1:
                    raise ValueError('ComfyUI ZIP must have one enclosing folder.')
                prefix = next(iter(roots)) + '/'
            files = validate_archive(archive, target, prefix=prefix,
                                     max_files=60000, max_bytes=4 * 1024 ** 3)
            if not files:
                raise ValueError('ComfyUI ZIP contains no installable files.')
            bad = archive.testzip()
            if bad is not None:
                raise ValueError('ComfyUI ZIP is damaged at ' + bad)
            for member, rel, _ in files:
                if cancelled():
                    raise Cancelled('AI engine extraction cancelled; previous installation preserved.')
                output = stage / rel
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, output.open('wb') as dest:
                    for chunk in iter(lambda: source.read(1 << 20), b''):
                        if cancelled():
                            raise Cancelled('AI engine extraction cancelled; previous installation preserved.')
                        dest.write(chunk)
                    dest.flush()
                    os.fsync(dest.fileno())
        if cancelled():
            raise Cancelled('AI engine extraction cancelled; previous installation preserved.')
        if target.is_dir():
            os.replace(target, previous)
            moved_old = True
        try:
            os.replace(stage, target)
        except Exception:
            if moved_old and previous.is_dir() and not target.exists():
                os.replace(previous, target)
            raise
        if previous.is_dir():
            shutil.rmtree(previous)
    finally:
        if stage.is_dir():
            shutil.rmtree(stage, ignore_errors=True)


def _fetch(url, log, cancelled=lambda: False):
    """Fetch archive chunks while checking for user cancellation."""
    log('Downloading ' + url)
    request = urllib.request.Request(url, headers={'User-Agent': 'StrokeScribe'})
    output = io.BytesIO()
    with urllib.request.urlopen(request, timeout=30) as response:
        while True:
            if cancelled():
                raise Cancelled('AI engine download cancelled.')
            block = response.read(256 << 10)
            if not block:
                break
            output.write(block)
    if cancelled():
        raise Cancelled('AI engine download cancelled.')
    return output.getvalue()


def install_engine(paths, nvidia=True, log=print, step=lambda i, n, text: None,
                   cancelled=lambda: False):
    """Create the engine (about 4-5 GB). Safe to run again to repair."""
    steps = ['Creating the engine environment', 'Installing PyTorch (graphics card support)',
             'Downloading ComfyUI ' + COMFY_VERSION, 'Installing ComfyUI parts',
             'Adding the compressed-model (GGUF) loader', 'Finishing']
    n = len(steps)
    for folder in (paths.models, paths.custom_nodes, paths.input, paths.output):
        folder.mkdir(parents=True, exist_ok=True)
    step(0, n, steps[0])
    if not paths.python.is_file():
        _run([_base_python(), '-m', 'venv', paths.venv], log, cancelled)
    _run([paths.python, '-m', 'pip', 'install', '--upgrade', 'pip'], log, cancelled)
    step(1, n, steps[1])
    _run([paths.python, '-m', 'pip', 'install', 'torch', 'torchvision', 'torchaudio',
          '--index-url', TORCH_INDEX['nvidia' if nvidia else 'cpu']], log, cancelled)
    step(2, n, steps[2])
    _extract_zip(_fetch(COMFY_ZIP, log, cancelled=cancelled), paths.comfy, cancelled=cancelled)
    step(3, n, steps[3])
    _run([paths.python, '-m', 'pip', 'install', '-r', paths.comfy / 'requirements.txt'], log, cancelled)
    step(4, n, steps[4])
    _extract_zip(_fetch(GGUF_ZIP, log, cancelled=cancelled), paths.custom_nodes / 'ComfyUI-GGUF', cancelled=cancelled)
    _run([paths.python, '-m', 'pip', 'install', 'gguf>=0.13.0', 'sentencepiece', 'protobuf'],
         log, cancelled)
    step(5, n, steps[5])
    paths.marker.write_text(json.dumps({'comfy': COMFY_VERSION, 'gguf': GGUF_COMMIT,
                                        'nvidia': bool(nvidia), 'installed': time.time()}))
    log('The AI engine is installed.')


def download_model(paths, files, progress=lambda done, total, name: None, cancelled=lambda: False):
    """Download every missing file of a model version (resumable)."""
    total = sum(f.size for f in files)
    base = 0
    for f in files:
        target = paths.model_path(f)
        download(f.url, target, f.size, lambda done, _t, f=f, base=base:
                 progress(base + done, total, f.name), cancelled,
                 sha256=getattr(f, 'sha256', None))
        base += f.size


# ---------------------------------------------------------------- running the engine

def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Engine:
    """A hidden local ComfyUI server for this app session."""

    PROGRESS = re.compile(r'(\d{1,3})%\|')

    def __init__(self, paths=None, log=None):
        self.paths = paths or Paths()
        self.proc = None
        self._owned_process = None
        self._reader = None
        import threading
        self._lifecycle_lock = threading.RLock()
        self.port = None
        self.percent = None
        self.log_lines = []
        self.log = log or (lambda line: None)
        self._diagnostics=None
        self.activity=None
        self.engine_pid=None
        self.loaded_model=''        # HENRY II: the model in memory ('model/version'), '' when there is none
        self.unloaded=False         # you pressed Unload: nothing starts by itself until the next picture
        self.started_at=None
        self._exit_reported=False

    # -- server
    def record(self,text):
        from ai_diagnostics import DiagnosticLog
        if self._diagnostics is None:self._diagnostics=DiagnosticLog(engine_log_path())
        self._diagnostics.emit(text,self.log)

    def flush_diagnostics(self,timeout=.2):
        return self._diagnostics.flush(timeout) if self._diagnostics else True

    def running(self):
        proc=self.proc              # another thread may be stopping it
        if proc is None:return False
        status=proc.poll()
        if status is not None and not self._exit_reported:
            self._exit_reported=True
            elapsed=time.monotonic()-(self.started_at or time.monotonic())
            self.record(f'Owned AI process PID {proc.pid} exited with status {status}; uptime {elapsed:.1f}s.')
        return status is None

    def start(self, timeout=240, cancelled=lambda: False):
        # One owner at a time; cancellation can reenter stop() on this thread.
        with self._lifecycle_lock:
            self._start_locked(timeout, cancelled)

    def _start_locked(self, timeout, cancelled):
        if self.running():
            self.record(f'Reusing warm AI engine PID {self.engine_pid or self.proc.pid}.')
            return
        if self._owned_process is not None:
            self.stop()  # An exited root may still own children and an output reader.
        if cancelled():
            raise Cancelled('Cancelled.')
        if not self.paths.engine_installed():
            raise RuntimeError('The AI engine is not installed yet.')
        self.port = _free_port()
        cmd = [str(self.paths.python), str(self.paths.comfy / 'main.py'), '--listen', '127.0.0.1',
               '--port', str(self.port), '--base-directory', str(self.paths.data),
               '--disable-auto-launch', '--preview-method', 'none']
        reserve = reserve_vram_gb()
        if reserve:
            # exp.234 (the user: Qwen-Image-Edit stuck at 0% for minutes): a model that just fits
            # (12.7 GB of 13.2 GB usable) left no room to work; Windows then quietly spills the
            # graphics memory into system memory and a step takes minutes. Kept free, the engine
            # keeps part of a too-big model in system memory and moves it in as needed instead.
            cmd += ['--reserve-vram', f'{reserve:g}']
            self.record(f'Keeping {reserve:g} GB of graphics memory free for the work itself.')
        from owned_process import OwnedProcess
        owner = OwnedProcess(cmd, cwd=str(self.paths.comfy), stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors='replace',
                             creationflags=NO_WINDOW)
        self._owned_process = owner
        self.loaded_model = ''
        proc = self.proc = owner.proc
        self.started_at=time.monotonic();self._exit_reported=False
        self.engine_pid=proc.pid if os.name!='nt' else None
        self.record(f'Starting local AI engine; owned process PID {proc.pid}, started {time.strftime("%Y-%m-%d %H:%M:%S")}.')
        import threading
        self._reader = threading.Thread(target=self._read_output, args=(proc,), daemon=True)
        self._reader.start()
        started = time.monotonic()
        try:
            while time.monotonic() - started < timeout:
                if cancelled():
                    raise Cancelled('Cancelled.')
                if proc.poll() is not None:
                    raise RuntimeError('The AI engine stopped while starting:\n' + '\n'.join(self.log_lines[-15:]))
                try:
                    self._get('/system_stats')
                    self.record(f'AI engine ready after {time.monotonic()-started:.1f}s; PID {self.engine_pid or proc.pid}.')
                    return
                except Exception:
                    time.sleep(.2)
            raise RuntimeError('The AI engine did not start in time.')
        except BaseException as exc:
            self.record('AI engine startup failed or cancelled: '+str(exc)[:2000])
            self.stop()
            raise

    def _read_output(self, proc):
        # Output drains independently of diagnostic disk writes and UI callbacks.
        while True:
            line=proc.stdout.readline(4096)
            if not line:break
            if self.proc is not proc:continue
            line=line.rstrip()
            self.log_lines=(self.log_lines+[line])[-200:]
            marker=re.search(r'STROKESCRIBE_ENGINE_PID=(\d+)',line)
            if marker:self.engine_pid=int(marker.group(1))
            # Loader/download tqdm percentages do not prove sampler activity.
            self.record(line)
        if self.proc is proc:
            self.record(f'AI output stream ended for owned PID {proc.pid}.')
            self.running()

    def stop(self):
        with self._lifecycle_lock:
            owner = self._owned_process
            if owner is None:
                return
            # Keep ownership intact on any failure so another stop can retry.
            self.record(f'Stopping owned AI process tree; PID {owner.proc.pid}.')
            owner.stop()
            self.record(f'Owned AI process PID {owner.proc.pid} stopped; exit status {owner.proc.returncode}.')
            self._exit_reported=True
            reader = self._reader
            if reader is not None:
                reader.join(timeout=3)
                if reader.is_alive():
                    raise RuntimeError('The AI engine output is still closing; try closing again.')
            if owner.proc.stdout is not None:
                owner.proc.stdout.close()
            self._reader = None
            self._owned_process = None
            self.proc = None
            self.port = None
            self.percent = None
            self.loaded_model = ''
            self.flush_diagnostics(.2)

    # -- HTTP
    def _url(self, path):
        return f'http://127.0.0.1:{self.port}{path}'

    def _get(self, path, timeout=10):
        with urllib.request.urlopen(self._url(path), timeout=timeout) as r:
            return json.loads(r.read() or b'{}')

    def _post(self, path, payload, timeout=30):
        request = urllib.request.Request(self._url(path), data=json.dumps(payload).encode(),
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as r:
                return json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors='replace')
            raise RuntimeError('The AI engine rejected the request: ' + detail[:600]) from exc

    def free_memory(self):
        """HENRY II (OpenLab): unload the last model before another one is used, so its memory
        does not slow the next one down."""
        try:self._post('/free',{'unload_models':True,'free_memory':True})
        except Exception as exc:self.record('Could not unload the previous model: '+str(exc)[:200])
        self.loaded_model=''

    def end_job(self,prompt_id):
        """HENRY II: end our job now. The engine only listens between two steps, never while it reads
        a model from the disk; then the engine itself is closed, which frees the memory at once."""
        try:self._post('/interrupt',{},timeout=2)
        except Exception as exc:self.record('Stop was not answered: '+type(exc).__name__)
        sampling=self.activity is not None and self.activity.stage=='sampling'
        end=time.monotonic()+(8 if sampling else 2)
        while self.running():
            try:
                if self._get('/history/'+prompt_id,timeout=1).get(prompt_id):return
            except (OSError,ValueError):pass
            if time.monotonic()>=end:
                self.record('Stopped in the middle of loading: closing the engine to free its memory.')
                self.stop();return
            time.sleep(.1)

    # -- jobs
    def put_input(self, image_path):
        """Copy an input image where ComfyUI's LoadImage finds it."""
        self.paths.input.mkdir(parents=True, exist_ok=True)
        name = f'strokescribe_{uuid.uuid4().hex[:10]}.png'
        from PIL import Image, ImageOps
        with Image.open(image_path) as im:
            im = ImageOps.exif_transpose(im).convert('RGBA')   # same orientation as the import
            flat = Image.new('RGB', im.size, 'white')
            flat.paste(im, mask=im.getchannel('A'))       # models expect no transparency
            flat.save(self.paths.input / name)
        return name

    def run(self, workflow, timeout=3600, cancelled=lambda: False):
        """Submit unchanged workflow; observe our prompt without affecting inference."""
        from ai_activity import Activity,EventStream
        self.percent=None;self.activity=None
        client_id=uuid.uuid4().hex
        stream=None
        try:
            try:stream=EventStream(self.port,client_id)
            except Exception as exc:
                self.record('Detailed stage monitoring unavailable; progress remains indeterminate. '+type(exc).__name__)
            if cancelled():raise Cancelled('Image generation cancelled.')
            reply=self._post('/prompt',{'prompt':workflow,'client_id':client_id})
            if reply.get('node_errors'):
                raise RuntimeError('The AI engine rejected the workflow: '+json.dumps(reply['node_errors'])[:600])
            prompt_id=reply['prompt_id']
            self.activity=Activity(prompt_id,workflow)
            started=time.monotonic();last_state=None;last_poll_notice=0.
            self.record('Workflow submitted; loading/preparing, sampling not yet reported.')
            while time.monotonic()-started<timeout:
                if cancelled():
                    try:self.end_job(prompt_id)
                    finally:raise Cancelled('Image generation cancelled.')
                if not self.running():
                    raise RuntimeError('The AI engine stopped; see exit status and Engine log.\n'+'\n'.join(self.log_lines[-15:]))
                if stream is not None:
                    stream.drain(self.activity)
                    if stream.failed:
                        self.record('Stage connection ended; continuing with history monitoring and unknown progress.')
                        stream.close();stream=None
                        self.activity.percent=None;self.activity.stage='preparing';self.activity.observed=False
                self.percent=self.activity.percent
                state=(self.activity.stage,self.percent)
                if state!=last_state:
                    self.record(f'{self.activity.label()} ({time.monotonic()-started:.1f}s elapsed)')
                    last_state=state
                try:history=self._get('/history/'+prompt_id,timeout=2)
                except (urllib.error.URLError,TimeoutError,OSError) as exc:
                    if isinstance(exc,urllib.error.HTTPError) and exc.code<500:raise
                    if time.monotonic()-last_poll_notice>=30:
                        self.record('History response delayed while engine process remains alive; retrying. '+type(exc).__name__)
                        last_poll_notice=time.monotonic()
                    time.sleep(.2);continue
                entry=history.get(prompt_id)
                if entry:
                    status=entry.get('status',{})
                    if status.get('status_str')=='error':
                        messages=[m for m in status.get('messages',[]) if m and m[0]=='execution_error']
                        detail=messages[0][1].get('exception_message','') if messages else ''
                        raise RuntimeError(friendly_error(detail))
                    for output in entry.get('outputs',{}).values():
                        for image in output.get('images',[])+output.get('audio',[]):
                            result=self.paths.output/image.get('subfolder','')/image['filename']
                            self.record(f'Completed; result saved ({time.monotonic()-started:.1f}s elapsed).')
                            return result
                    if status.get('completed'):raise RuntimeError('The AI engine finished without an image.')
                time.sleep(.2)
            raise RuntimeError('Generation exceeded the time limit; this does not confirm an engine crash.')
        except Exception as exc:
            self.record('Generation ended: '+str(exc)[:3000])
            raise
        finally:
            if stream is not None:stream.close()
            self.flush_diagnostics(.1)


def friendly_error(detail):
    """HENRY II (OpenLab): the engine's own words, except the common out-of-memory one."""
    low = (detail or '').lower()
    if 'out of memory' in low or 'allocation on device' in low:
        return ('The graphics card ran out of memory. Try a smaller size or fewer pictures, '
                'or close other programs that use the card.')
    return 'The AI engine failed: ' + (detail or 'see the engine log')[:600]


def new_seed():
    return random.randint(1, 2**48)
