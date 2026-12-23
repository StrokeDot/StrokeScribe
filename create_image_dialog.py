"""Create Image window: local AI models for line art, new images and edits.

Three jobs:
  * Line art for my image: the AI redraws your image as clean black line art;
    StrokeScribe traces those lines and paints your original colours.
  * Create an image from text.
  * Remix an image: redraw it by a chosen amount.
  * Edit an image with an instruction (up to three pictures; "Keep editing" chains results).
Pictures come in by button, paste or drop (HENRY II, after OpenLab).

Models run on this PC through the AI engine (ComfyUI), installed on request.
The version of each model is chosen for this PC's graphics card and memory.
"""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QSize, Qt, QThread, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

import ai_engine
import ai_models
import ai_resources
import create_image_stream as stream
import model_updates_live
import smooth
import theme
from ai_workflows import LINE_ART_PROMPT, MAX_IMAGES, SIZES, build, input_name

# exp.7 and HENRY II (the owner, twice): no "Create a sound".
TASKS = (('generate', 'Create from text'), ('remix', 'Remix an image'), ('edit', 'Edit an image'),
         ('lineart', 'Line art for my image'))
SHORT_TASKS = {'generate': 'Create', 'remix': 'Remix', 'edit': 'Edit', 'lineart': 'Line art'}
HINTS = {'generate': 'Describe the picture you want',
         'remix': 'Say what the new version should look like (optional)',
         'edit': 'Say what to change, for example: make the background plain white',
         'lineart': 'How the line art should look'}
HELP = {'generate': '<b>Create</b>: makes a new picture from your words.',
        'remix': '<b>Remix</b>: draws a new version of your whole picture. Change % sets how different it gets.',
        'edit': '<b>Edit</b>: changes only what you ask for and keeps the rest. Add up to 3 pictures.',
        'lineart': '<b>Line art</b>: turns your picture into clean black outlines that StrokeScribe can draw.'}
READY = 'Enter to generate   ·   Shift+Enter for a new line   ·   paste or drop images'
IMAGE_TYPES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


def use_text(task):
    return 'Draw it in StrokeScribe' if task == 'lineart' else 'Use as image source'


def images_allowed(task):
    """How many pictures a tab takes: an edit up to three, line art and remix one."""
    return MAX_IMAGES if task == 'edit' else 0 if task == 'generate' else 1


class ModelUpdateWorker(QThread):
    """Check publisher revisions or replace a single verified model off the UI thread."""
    progress_message = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, mode, paths, hardware=None, state=None):
        super().__init__()
        self.mode, self.paths = mode, paths
        self.hardware, self.state = hardware, state
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def cancelled(self):
        return self._cancel

    def run(self):
        try:
            if self.mode == 'scan':
                result = model_updates_live.inspect_models(
                    self.paths, self.hardware,
                    progress=self.progress_message.emit,
                    cancelled=self.cancelled)
            elif self.mode == 'update':
                def progress(done, total, name):
                    self.progress_message.emit(
                        f'Updating {name}: {done / 1e9:.1f} / {total / 1e9:.1f} GB')
                result = model_updates_live.install_verified_revision(
                    self.paths, self.state, progress, self.cancelled)
            else:
                raise ValueError('Unknown model update operation.')
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class AIWorker(QThread):
    """Install, download or generate in the background."""
    progress = Signal(int, str)        # percent (-1 = unknown), message
    log = Signal(str)
    done = Signal(object)
    failed = Signal(str)
    resource_status = Signal(object)
    resource_warning = Signal(str)
    memory_note = Signal(str)          # it runs, but slower: why
    no_room = Signal(object, object)   # refused: its size, and a smaller choice that fits or None

    def __init__(self, job, **kw):
        super().__init__()
        self.job = job
        self.kw = kw
        self._cancel = False
        import threading
        self._resource_gate=threading.Event()
        self.ready=None                    # the finished picture: its path, the picture itself, its copy in the Library

    def cancel(self):
        self._cancel = True

    def allow_resources(self):
        self._resource_gate.set()

    def cancelled(self):
        return self._cancel

    def run(self):
        try:
            getattr(self, '_' + self.job)(**self.kw)
        except ai_engine.Cancelled as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(str(exc))

    def _install(self, paths, nvidia):
        ai_engine.install_engine(
            paths, nvidia, log=self.log.emit,
            step=lambda i, n, text: self.progress.emit(round(100 * i / n), text + '…'),
            cancelled=self.cancelled)
        self.done.emit('installed')

    def _move(self, old_root, new_root):
        def report(done, total, name):
            percent = round(100 * done / total) if total else -1
            self.progress.emit(percent, f'Moving the AI engine… {done / 1e9:.1f} of {total / 1e9:.1f} GB')
        self.log.emit(f'Moving the AI engine from {old_root} to {new_root}')
        result = ai_engine.move_engine(old_root, new_root, progress=report, cancelled=self.cancelled)
        result['new_root'] = str(new_root)
        self.done.emit(result)

    def _download(self, paths, files, name):
        recent = []                      # (time, bytes): speed over the last few seconds

        def report(done, total, file_name):
            now = time.time()
            recent.append((now, done))
            while len(recent) > 2 and now - recent[0][0] > 5:
                recent.pop(0)
            span = now - recent[0][0]
            rate = (done - recent[0][1]) / span / 1e6 if span > .5 else 0.
            if recent and now - getattr(report, 'shown', 0) < .4 and done < total:
                return                   # update the window a few times a second
            report.shown = now
            self.progress.emit(round(100 * done / max(1, total)),
                               f'Downloading {name}: {done / 1e9:.1f} of {total / 1e9:.1f} GB '
                               f'({rate:.0f} MB/s) — {file_name}')
        ai_engine.download_model(paths, files, report, self.cancelled)
        self.done.emit('downloaded')

    def _make_room(self, engine, size, options):
        """HENRY II (MindLab's safeguard): before a model loads, take the old one out and look whether
        the new one fits in what is free now. A model that is already in memory just goes on."""
        running = engine.running()
        held = getattr(engine, 'loaded_model', '') if running else ''
        if held == size['key']:
            return
        self.progress.emit(-1, 'Checking available memory…')
        if held:
            engine.free_memory(); time.sleep(.6)
        last = None
        while True:
            if self.cancelled(): raise ai_engine.Cancelled('Generation cancelled.')
            free = ai_resources.probe()
            verdict = ai_resources.judge(size, free, running)
            # A program or model that was just closed gives its memory back over a second or so.
            if verdict == 'fits' or (last and free['gpu_gb'] <= last['gpu_gb'] + .2
                                     and free['ram_gb'] <= last['ram_gb'] + .5):
                break
            last = free
            time.sleep(.6)
        text = ai_resources.explain(verdict, size, free, running)
        if text:
            engine.record(text)
        if verdict == 'no':
            self.no_room.emit(size, ai_resources.smaller(size, options, free, running))
            raise RuntimeError(text)
        self.memory_note.emit(text)

    def _generate(self, engine, workflow, image_path, resource_check=None, model_id='', size=None, options=(), keep=None):
        from ai_resources import probe,warning_for,limits
        from ai_activity import Activity
        cfg=limits((resource_check or {}).get('limits'))
        if size is not None:self._make_room(engine,size,options)
        if resource_check is not None:
            self.progress.emit(-1,'Checking available memory…')
            metrics=probe()
            if self.cancelled():raise ai_engine.Cancelled('Generation cancelled.')
            self.resource_status.emit(metrics)
            warning=warning_for(metrics,cfg) if resource_check.get('warn',True) else ''
            if warning:
                self.resource_warning.emit(warning)
                while not self._resource_gate.wait(.1):
                    if self.cancelled():raise ai_engine.Cancelled('Generation cancelled before engine startup.')
                if self.cancelled():raise ai_engine.Cancelled('Generation cancelled.')
        previous_log=engine.log
        def forward_engine_line(line):
            try:previous_log(line)
            finally:self.log.emit(line)
        engine.log=forward_engine_line
        self.log.emit('AI diagnostics file: '+str(ai_engine.engine_log_path()))
        started=time.monotonic();held=True
        def record(text):
            method=getattr(engine,'record',None)
            if callable(method):method(text)
        def stage(percent,text):
            self.progress.emit(percent,text)
            record(f'{text} ({time.monotonic()-started:.1f}s elapsed)')
        try:
            stage(-1,'Starting the local AI engine…')
            engine.start(cancelled=self.cancelled)
            self.log.emit('AI engine ready; launcher PID '+str(engine.proc.pid)+' (Windows may list the child process separately).')
            paths=[p for p in (image_path if isinstance(image_path,(list,tuple)) else [image_path]) if p]
            if paths:
                stage(-1,'Preparing input image…' if len(paths)==1 else 'Preparing input images…')
                # HENRY II (OpenLab's edit): each picture is copied once and put where its stand-in is.
                names={input_name(i):engine.put_input(p) for i,p in enumerate(paths)}
                for node in workflow.values():
                    if node['class_type']=='LoadImage':
                        node['inputs']['image']=names.get(node['inputs']['image'],names[input_name(0)])
            if self.cancelled():raise ai_engine.Cancelled('Generation cancelled.')
            if model_id:
                held=getattr(engine,'loaded_model','')==model_id    # HENRY II (OpenLab): make room before another model
                if getattr(engine,'loaded_model','') not in ('',model_id):engine.free_memory()
                engine.loaded_model=model_id
            stage(-1,'Loading model / preparing generation…')
            engine.percent=None
            if hasattr(engine,'activity'):engine.activity=None
            import threading
            result={}
            def job():
                try:result['path']=engine.run(workflow,cancelled=self.cancelled)
                except Exception as exc:result['error']=exc
            thread=threading.Thread(target=job,daemon=True);thread.start()
            last_state=None;last_notice=time.monotonic()
            while thread.is_alive():
                thread.join(.2)
                activity=getattr(engine,'activity',None)
                if isinstance(activity,Activity):
                    text=activity.label(alive=engine.running(),stall_seconds=cfg['stall_seconds'])
                    idle=time.monotonic()-activity.updated>=cfg['stall_seconds']
                    percent=activity.percent if activity.stage=='sampling' and not idle else None
                else:
                    percent=engine.percent
                    text=f'Generating image — sampling {percent}%' if percent is not None else 'Loading model / preparing generation — exact stage unavailable…'
                current=(percent,text)
                if current!=last_state and (last_state is None or percent is not None or time.monotonic()-last_notice>=1):
                    self.progress.emit(-1 if percent is None else percent,text)
                    if percent is None and time.monotonic()-last_notice>=8:
                        record(f'{text} ({time.monotonic()-started:.1f}s elapsed)');last_notice=time.monotonic()
                    last_state=current
            if 'error' in result:raise result['error']
            stage(100,'Completed')
            if keep is not None and not self.cancelled():
                # Read and kept here, not in the window: the colours go on moving until the picture is there.
                from PySide6.QtGui import QImage
                self.ready=(str(result['path']),QImage(str(result['path'])),keep(result['path']))
            self.done.emit(str(result['path']))
        except Exception as exc:
            if self.cancelled() and not isinstance(exc,ai_engine.Cancelled):   # the engine was closed under it
                exc=ai_engine.Cancelled('Generation cancelled.')
            if not held and engine.running() and getattr(getattr(engine,'activity',None),'stage','')!='sampling':
                engine.loaded_model='unfinished'   # half loaded: the next picture checks the memory again
            stage(-1,'Cancelled' if isinstance(exc,ai_engine.Cancelled) else 'Failed — see Engine log')
            record(str(exc)[:3000]);raise exc
        finally:
            flush=getattr(engine,'flush_diagnostics',None)
            if callable(flush):flush(.1)
            engine.log=previous_log


def image_files(mime):
    """HENRY II (OpenLab's paste/drop): picture files, or a pasted picture, in clipboard or drop
    data. A pasted picture is written to a temporary PNG first. [] when it holds none."""
    files = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []
    files = [f for f in files if Path(f).suffix.lower() in IMAGE_TYPES and Path(f).is_file()]
    if files or not mime.hasImage():
        return files
    from PySide6.QtGui import QImage
    import tempfile
    image = QImage(mime.imageData())
    if image.isNull():
        return []
    folder = Path(tempfile.gettempdir()) / 'StrokeScribe pasted'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'pasted {time.strftime("%Y-%m-%d %H.%M.%S")} {int(time.monotonic() * 1000) % 1000:03d}.png'
    return [str(target)] if image.save(str(target), 'PNG') else []


class PromptEdit(QPlainTextEdit):
    """The prompt box: pasting or dropping a picture adds it to the pictures instead of text."""
    images_added = Signal(list)
    send_requested = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.send_requested.emit()
            return
        super().keyPressEvent(event)

    def canInsertFromMimeData(self, source):
        return source.hasImage() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        files = image_files(source) if (source.hasImage() or source.hasUrls()) else []
        if files:
            self.images_added.emit(files)
        else:
            super().insertFromMimeData(source)


class InputImages(QWidget):
    """The pictures in the box, small, with a × each."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.paths = []
        self.limit = 1
        self.row = QHBoxLayout(self); self.row.setContentsMargins(0, 2, 0, 2); self.row.setSpacing(8)
        self.row.addStretch(1)

    def set_limit(self, limit):
        self.limit = max(1, int(limit))

    def set_paths(self, paths):
        self.paths = list(dict.fromkeys(str(p) for p in paths if p))[:self.limit]
        self.refresh(); self.changed.emit()

    def add(self, paths):
        """The newest stay when there are too many, as in OpenLab."""
        both = list(dict.fromkeys(self.paths + [str(p) for p in paths]))
        self.set_paths(both[-self.limit:])

    def remove(self, path):
        self.set_paths([p for p in self.paths if p != path])

    def refresh(self):
        while self.row.count() > 1:
            item = self.row.takeAt(0)
            if item.widget():
                item.widget().hide(); item.widget().deleteLater()
        for i, path in enumerate(self.paths):
            picture = stream.thumbnail(path, 64)
            close = QPushButton('×', picture); close.setGeometry(42, 3, 19, 19); close.setAutoDefault(False)
            close.setAccessibleName('Remove ' + Path(path).name); close.setToolTip('Remove this picture')
            close.setStyleSheet('QPushButton { background: rgba(0,0,0,170); color: white; border: 0px; '
                                'border-radius: 9px; padding: 0px; min-height: 0px; font-weight: 700; }')
            close.clicked.connect(lambda checked=False, p=path: self.remove(p))
            self.row.insertWidget(i, picture)


class CreateImageDialog(QDialog):
    """use_result(kind, path, original) is called with kind 'lineart' or 'image'.

    HENRY II (the owner: "recreate the UI from OpenLab here"): a stream of what you asked and what
    came of it, one box to type in, and everything technical in a panel that starts closed."""
    memory_read = Signal(object)          # what was read beside the window: RAM, graphics, free
    unloaded = Signal(str)                # the engine is closed ('' or what went wrong)

    def __init__(self, parent=None, current_image=None, use_result=None, engine=None,
                 hardware=None, task=None):
        super().__init__(parent)
        self.setWindowTitle('Create Image')
        self.resize(1180, 820)
        self.setMinimumSize(900, 620)
        self.use_result = use_result
        self.settings = ai_engine.load_settings()
        self.paths = ai_engine.Paths(self.settings['root'])
        self.engine = engine or ai_engine.Engine(self.paths)
        self.hw = hardware or ai_models.detect_hardware()
        self.result_path = None; self.kept_path = None
        self.worker = None
        self.turns = []                   # what was asked in this window, oldest first
        self.queue = []                   # turns waiting for the one that runs
        self.running_turn = None
        self.active_turn = None           # the turn result_path belongs to
        self.attached = [str(current_image)] if current_image else []   # pictures in the box (all tabs)
        self.prompts = {}                 # your words: line art has its own, the other tabs share theirs
        self.chosen_model = {}            # per tab
        self._ready = False
        self._warm = self._warm_cancel = None
        self._dialog_exiting = False
        self.setStyleSheet(stream.style())
        # Owned by the window, so nothing fires after it is gone.
        self.fit_timer = QTimer(self); self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self._fit_turns)
        self.warm_timer = QTimer(self); self.warm_timer.setSingleShot(True)
        self.warm_timer.timeout.connect(self.warm_engine)
        self._leaving = False; self._after_melt = None
        self.melting = QVariantAnimation(self); self.melting.setDuration(smooth.FADE_MS)
        self.melting.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.melting.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        self.melting.finished.connect(self._melted)
        self.vram_timer = QTimer(self); self.vram_timer.setInterval(250)
        self.vram_timer.timeout.connect(self._ask_memory)
        self._asking = False; self.memory_read.connect(self._memory_answer)

        # The panels are siblings, never an overlay over generation controls.
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 10); outer.setSpacing(0)
        self.main_panel = QWidget()
        self.main_panel.setMinimumWidth(420)
        outer.addWidget(self.main_panel, 1)
        root = QVBoxLayout(self.main_panel)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(8)
        self.model_manager = None
        self.live_update_worker = None
        self._rescan_after_update = False

        header = QHBoxLayout()
        title = QLabel('Create Image'); title.setObjectName('dialogTitle')
        title.setStyleSheet('font-size: 18px; font-weight: 700;')
        header.addWidget(title, 1)
        self.unload_button = QPushButton('Unload'); self.unload_button.setObjectName('pill')
        self.unload_button.setToolTip('Stop the AI now and free the memory its model uses. '
                                      'It loads again with your next picture.')
        self.unload_button.clicked.connect(self.unload_model); self.unload_button.hide()
        self.unloaded.connect(self.on_unloaded); self._unloading = False
        self.new_chat_button = QPushButton('New chat'); self.new_chat_button.setObjectName('pill')
        self.new_chat_button.setToolTip('Clear this window. Your pictures stay in Library → Images.')
        self.new_chat_button.clicked.connect(self.new_chat)
        header.addWidget(self.new_chat_button)
        self.settings_button = QPushButton('Engine and models'); self.settings_button.setObjectName('pill')
        self.settings_button.setCheckable(True)
        self.settings_button.setToolTip('Your PC, model versions, seed, memory, engine folder and log.')
        self.settings_button.clicked.connect(self.show_settings)
        header.addWidget(self.settings_button)
        root.addLayout(header)

        # The stream: the empty place of your first picture, then your turns.
        self.stream = QScrollArea(); self.stream.setObjectName('stream')
        self.stream.setWidgetResizable(True); self.stream.setFrameShape(QFrame.Shape.NoFrame)
        self.stream.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); body.setObjectName('streamBody')
        column = QWidget(); column.setMaximumWidth(860)
        middle = QHBoxLayout(body); middle.setContentsMargins(8, 0, 8, 0)
        middle.addStretch(1); middle.addWidget(column, 1000); middle.addStretch(1)
        self.turns_layout = QVBoxLayout(column); self.turns_layout.setContentsMargins(0, 0, 0, 0)
        self.empty = stream.Picture('empty')
        self.turns_layout.addWidget(self.empty, 1, Qt.AlignmentFlag.AlignCenter)
        self.turns_layout.addStretch(0)
        self.stream.setWidget(body)
        self.stream.verticalScrollBar().rangeChanged.connect(self._follow)
        self._following = False
        root.addWidget(self.stream, 1)

        # What is still missing (engine, model, license), and the progress of a download.
        self.setup_bar = QFrame(); self.setup_bar.setObjectName('setupBar'); self.setup_bar.setMaximumWidth(1000)
        setup = QVBoxLayout(self.setup_bar); setup.setContentsMargins(16, 10, 12, 10); setup.setSpacing(6)
        row = QHBoxLayout(); setup.addLayout(row)
        self.setup_text = QLabel(); self.setup_text.setWordWrap(True); row.addWidget(self.setup_text, 1)
        self.install_button = QPushButton('Install AI engine'); self.install_button.setObjectName('primary')
        self.install_button.clicked.connect(self.install_engine); row.addWidget(self.install_button)
        self.download_button = QPushButton('Download model'); self.download_button.setObjectName('primary')
        self.download_button.clicked.connect(self.download_model); row.addWidget(self.download_button)
        self.accept_license = QCheckBox('I accept this model\'s license')
        self.accept_license.toggled.connect(self.license_toggled); setup.addWidget(self.accept_license)
        self.job_row = QWidget(); row = QHBoxLayout(self.job_row); row.setContentsMargins(0, 0, 0, 0)
        self.progress = QProgressBar(); self.progress.setFixedHeight(18); self.progress.setFormat('%p%')
        self.progress.setAlignment(Qt.AlignmentFlag.AlignCenter); row.addWidget(self.progress, 1)
        self.progress_motion = QVariantAnimation(self); self.progress_motion.setDuration(240)
        self.progress_motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.progress_motion.valueChanged.connect(lambda value: self.progress.setValue(round(value)))
        self.cancel_button = QPushButton('Cancel'); self.cancel_button.clicked.connect(self.cancel)
        row.addWidget(self.cancel_button); setup.addWidget(self.job_row)
        root.addLayout(self._centred(self.setup_bar))

        from ai_resource_ui import ResourcePanel
        self._resource_warning_shown = False
        self.resources = ResourcePanel(self.settings.get('resource_warning'), self)
        self.resources.proceed_requested.connect(self.proceed_with_resources)
        self.resources.cancel_requested.connect(self.cancel)
        self.resources.limits_changed.connect(self.resource_limits_changed)
        self.resources.warning.setObjectName('setupBar'); self.resources.warning.setMaximumWidth(1000)
        root.addLayout(self._centred(self.resources.warning))    # a question must be seen, not in the closed panel

        # The box you type in.
        self.composer = QFrame(); self.composer.setObjectName('composer'); self.composer.setMaximumWidth(1000)
        box = QVBoxLayout(self.composer); box.setContentsMargins(16, 10, 12, 10); box.setSpacing(6)
        self.task_help = QLabel(); self.task_help.setObjectName('small'); self.task_help.setWordWrap(True)
        box.addWidget(self.task_help)
        self.inputs = InputImages(); self.inputs.changed.connect(self._images_changed)
        box.addWidget(self.inputs)
        self.prompt = PromptEdit(); self.prompt.setFixedHeight(48)
        self.prompt.images_added.connect(self.add_images)
        self.prompt.send_requested.connect(self.generate)
        self.prompt.textChanged.connect(self._prompt_changed)
        box.addWidget(self.prompt)
        row = QHBoxLayout(); row.setSpacing(8); box.addLayout(row)
        tools = self.tools = QWidget(); flow = stream.FlowLayout(tools); self._tools_from = None
        self.add_button = QPushButton('+'); self.add_button.setObjectName('pill')
        self.add_button.setFixedWidth(40); self.add_button.setAccessibleName('Add an image')
        self.add_button.setToolTip('Add an image. You can also paste one (Ctrl+V) or drop it on this window.')
        self.add_button.clicked.connect(self.choose_image); flow.addWidget(self.add_button)
        self.task_switch = stream.Segments([(k, SHORT_TASKS[k], HELP[k]) for k, _ in TASKS])
        self.task_buttons = self.task_switch.buttons
        for key, button in self.task_buttons.items():
            button.clicked.connect(lambda checked=False, k=key: self.set_task(k))
        flow.addWidget(self.task_switch)
        self.model_box = stream.PillCombo(230); self.model_box.setToolTip('Model')
        self.model_box.currentIndexChanged.connect(self.refresh); flow.addWidget(self.model_box)
        self.size_box = stream.PillCombo(210); self.size_box.setToolTip('Size of the new picture')
        for name, (w, h) in SIZES.items():
            self.size_box.addItem(f'{name}   {w}×{h}' + ('   slower' if w * h > 1.5e6 else ''), name)
            self.size_box.setItemData(self.size_box.count() - 1, name, stream.SHORT)
        self.size_box.currentIndexChanged.connect(self._fit_turns); flow.addWidget(self.size_box)
        self.strength = QSpinBox(); self.strength.setObjectName('pill')
        self.strength.setRange(10, 100); self.strength.setSingleStep(5)
        self.strength.setValue(60); self.strength.setPrefix('Change '); self.strength.setSuffix(' %')
        self.strength.setToolTip('How much of the picture is drawn again: low keeps almost everything, '
                                 '100 % only keeps the idea.')
        flow.addWidget(self.strength)
        self.suggested_button = QPushButton('↺ Suggested prompt'); self.suggested_button.setObjectName('pill')
        self.suggested_button.setToolTip('Put back the ready-made line art prompt.')
        self.suggested_button.clicked.connect(lambda checked=False: self.prompt.setPlainText(LINE_ART_PROMPT))
        flow.addWidget(self.suggested_button)
        row.addWidget(tools, 1)
        self.generate_button = QPushButton('↑'); self.generate_button.setObjectName('send')
        self.generate_button.setFixedSize(38, 38); self.generate_button.setAccessibleName('Generate')
        self.generate_button.setToolTip('Generate (Enter)')
        self.generate_button.clicked.connect(lambda checked=False: self.generate())
        row.addWidget(self.generate_button, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(self._centred(self.composer))
        self.memory_strip = stream.MemoryStrip((self.hw.gpu or 'No NVIDIA card').replace('NVIDIA GeForce ', ''), self.unload_button)
        self.vram_meter, self.ram_meter = self.memory_strip.vram, self.memory_strip.ram
        root.addLayout(self._centred(self.memory_strip))
        self.status = QLabel(READY); self.status.setObjectName('small')
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter); self.status.setWordWrap(True)
        root.addWidget(self.status)
        for b in self.main_panel.findChildren(QPushButton):
            b.setAutoDefault(False)

        self.panel_gap = QWidget(); self.panel_gap.setFixedWidth(0); outer.addWidget(self.panel_gap)
        self._build_settings(outer)
        self.finished.connect(self.release_ai_memory_on_close)

        self.work = dict(percent=-1, text='', started=0.)
        self.work_timer = smooth.frames(self, self.paint_working, 'making a picture')
        from image_generator_updates import UpdatePanel
        self.updates_panel = UpdatePanel(self)
        self.updates_panel.hide()
        self.updates_panel.close_requested.connect(self.close_updates)
        self.updates_panel.action_requested.connect(self.model_update_action)
        self.updates_panel.cancel_requested.connect(self.cancel_live_model_update)
        outer.addWidget(self.updates_panel)
        self._drawer_open = False
        self.drawer_motion = QVariantAnimation(self)
        self.drawer_motion.setDuration(250)
        self.drawer_motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.drawer_motion.valueChanged.connect(self._slide_updates)
        self.drawer_motion.finished.connect(self._finish_drawer_motion)
        self.drop_here = QLabel('Drop the image to use it', self); self.drop_here.setObjectName('dropHere')
        self.drop_here.setAlignment(Qt.AlignmentFlag.AlignCenter); self.drop_here.hide()
        self.setAcceptDrops(True)
        self.task = None
        self.set_task(task or ('lineart' if current_image else 'generate'))
        for record in self._records():
            self._restore(record)
        self._show_stream()
        self.prompt.setFocus()

    @staticmethod
    def _centred(widget):
        row = QHBoxLayout(); row.addStretch(1); row.addWidget(widget, 1000); row.addStretch(1)
        return row

    def _build_settings(self, outer):
        """The technical information, all in one panel, closed until you open it."""
        self.settings_panel = QFrame(); self.settings_panel.setObjectName('settingsPanel')
        frame = QVBoxLayout(self.settings_panel); frame.setContentsMargins(6, 8, 2, 8)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setObjectName('stream'); frame.addWidget(scroll)
        body = QWidget(); body.setObjectName('settingsBody'); scroll.setWidget(body)
        box = QVBoxLayout(body); box.setContentsMargins(10, 4, 10, 8); box.setSpacing(8)

        def section(name):
            label = QLabel(name); label.setObjectName('sectionName'); box.addWidget(label)
        section('Your PC')
        self.hw_label = QLabel(self.hw.summary()); self.hw_label.setWordWrap(True); box.addWidget(self.hw_label)
        section('Model')
        self.model_info = QLabel(); self.model_info.setWordWrap(True)
        self.model_info.setTextFormat(Qt.TextFormat.RichText); self.model_info.setOpenExternalLinks(True)
        box.addWidget(self.model_info)
        row = QHBoxLayout(); row.addWidget(QLabel('Version'))
        self.variant_box = QComboBox(); self.variant_box.currentIndexChanged.connect(self.variant_changed)
        self.variant_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.variant_box.setMinimumContentsLength(14)
        self.variant_box.setToolTip('Auto picks the best version for your graphics card. '
                                    'Larger versions look better but need more memory.')
        row.addWidget(self.variant_box, 1); box.addLayout(row)
        row = QHBoxLayout()
        self.manage_models_button = QPushButton('Manage models…')
        self.manage_models_button.clicked.connect(self.manage_models); row.addWidget(self.manage_models_button)
        self.check_updates_button = QPushButton('Check for updates'); self.check_updates_button.setCheckable(True)
        self.check_updates_button.setAccessibleName('Check for image generator updates')
        self.check_updates_button.setToolTip('Check official image model revisions installed on this PC')
        self.check_updates_button.clicked.connect(self.open_updates); row.addWidget(self.check_updates_button)
        box.addLayout(row)
        section('Seed')
        self.seed = QSpinBox(); self.seed.setRange(1, 2**31 - 1)
        self.seed.setValue(ai_engine.new_seed() % (2**31 - 1))
        self.seed.setToolTip('The same seed, prompt and model give the same picture again.')
        box.addWidget(self.seed)
        self.new_seed = QCheckBox('New seed each time'); self.new_seed.setChecked(True); box.addWidget(self.new_seed)
        section('Memory')
        box.addWidget(self.resources)
        self.release_ai_memory = QCheckBox('Release AI memory on close')
        self.release_ai_memory.setChecked(bool(self.settings['release_ai_memory_on_close']))
        self.release_ai_memory.setToolTip(
            'When this window closes, stop the background AI engine to release RAM and GPU memory. '
            'Uncheck to keep the engine and its model ready: the next picture starts at once.')
        self.release_ai_memory.toggled.connect(self.set_release_ai_memory)
        box.addWidget(self.release_ai_memory)
        section('AI engine')
        self.engine_label = QLabel(); self.engine_label.setWordWrap(True); box.addWidget(self.engine_label)
        row = QHBoxLayout()
        self.engine_folder_button = QPushButton('Change folder…')
        self.engine_folder_button.clicked.connect(self.change_folder); row.addWidget(self.engine_folder_button)
        self.log_button = QPushButton('Engine log'); self.log_button.setCheckable(True)
        row.addWidget(self.log_button); box.addLayout(row)
        self.log_view = QPlainTextEdit(); self.log_view.setReadOnly(True); self.log_view.setFixedHeight(180)
        self.log_view.setMaximumBlockCount(1200); self.log_view.setVisible(False)
        self.log_button.toggled.connect(self.log_view.setVisible); box.addWidget(self.log_view)
        self.log_actions = QWidget(); row = QHBoxLayout(self.log_actions); row.setContentsMargins(0, 0, 0, 0)
        self.open_log_button = QPushButton('Open log file'); self.open_log_button.clicked.connect(self.open_engine_log)
        self.copy_log_button = QPushButton('Copy diagnostics'); self.copy_log_button.clicked.connect(self.copy_diagnostics)
        row.addWidget(self.open_log_button); row.addWidget(self.copy_log_button)
        self.log_actions.hide(); self.log_button.toggled.connect(self.log_actions.setVisible)
        box.addWidget(self.log_actions); box.addStretch(1)
        for b in self.settings_panel.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.settings_box = stream.SlideBox(self.settings_panel, 360)
        self.settings_box.hide(); outer.addWidget(self.settings_box)
        self._settings_open = False
        self.settings_motion = QVariantAnimation(self); self.settings_motion.setDuration(250)
        self.settings_motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.settings_motion.valueChanged.connect(self._slide_settings)
        self.settings_motion.finished.connect(self._finish_settings_motion)

    def show_settings(self, opened):
        if opened and self.updates_panel.isVisible():
            self.close_updates()
        self.settings_button.setChecked(bool(opened))
        self._settings_open = bool(opened)
        if not opened and not self.settings_box.isVisibleTo(self):
            return
        self._tools_from = None
        self.settings_motion.stop()          # turned round halfway, it goes on from where it is
        self.settings_box.show()
        self.settings_motion.setStartValue(self.settings_box.width())
        self.settings_motion.setEndValue(self.settings_box.full if opened else 0)
        self.settings_motion.start()
        self.measure_vram()

    def _slide_settings(self, value):
        self._slide(self.settings_box, value, self.settings_motion)

    def _slide_updates(self, value):
        self._slide(self.updates_panel, value, self.drawer_motion)

    def _slide(self, box, value, motion):
        """One step of a panel: the space, the typing box and the picture all move in this same frame."""
        box.setFixedWidth(round(value)); self._fit_gap()
        self.tools.setFixedHeight(self._tools_height(motion))
        self.layout().activate(); self.main_panel.layout().activate()
        self._fit_turns()

    def _tools_height(self, motion):
        """The buttons may need a second row when it is narrower: that row opens along with the panel."""
        now, start, end = (float(v) for v in (motion.currentValue(), motion.startValue(), motion.endValue()))
        if self._tools_from is None:
            self._tools_from = self.tools.height()
        flow = self.tools.layout()
        gap = round(14 * min(1., end / 360)) - self.panel_gap.width()
        after = flow.heightForWidth(max(90, self.tools.width() - round(end - now) - gap))
        share = (now - start) / (end - start) if end != start else 1.
        return max(30, round(self._tools_from + (after - self._tools_from) * min(1., max(0., share))))

    def _free_tools(self):
        if not self._sliding():
            self._tools_from = None
            self.tools.setMinimumHeight(0); self.tools.setMaximumHeight(smooth.ANY_HEIGHT)

    def _fit_gap(self):
        """The space beside the panels grows with them, so nothing jumps at the start or end."""
        wide = sum(w.width() for w in (self.settings_box, self.updates_panel) if w.isVisibleTo(self))
        self.panel_gap.setFixedWidth(round(14 * min(1., wide / 360)))

    def _finish_settings_motion(self):
        if not self._settings_open:
            self.settings_box.hide()
            self.prompt.setFocus()
        self._fit_gap(); self._free_tools(); self._fit_turns()

    def _sliding(self):
        return QVariantAnimation.State.Running in (self.settings_motion.state(), self.drawer_motion.state())

    # ------------------------------------------------------------ graphics memory (HENRY II)
    @staticmethod
    def _look_at_memory():
        return ai_resources.ram_used_gb(), ai_resources.gpu_used_gb(), ai_resources.quick_probe()

    def _ask_memory(self):
        """Read beside the window: a graphics driver that is busy never holds up what you see."""
        if self._asking:
            return
        self._asking = True
        import threading

        def job():
            try:
                found = self._look_at_memory()
            except Exception:
                found = None
            try:
                self.memory_read.emit(found)
            except RuntimeError:
                pass                       # the window is gone
        threading.Thread(target=job, daemon=True).start()

    def _memory_answer(self, found):
        self._asking = False
        if found is not None and self.vram_timer.isActive():
            self.measure_vram(found)

    def measure_vram(self, found=None):
        """Four times a second, in every mode, as in MindLab."""
        ram, reading, free = found or self._look_at_memory()
        self.show_unload()
        last = self.turns[-1] if self.turns else None
        if last is not None and last.lack is not None and last.warning.isVisible():
            self.show_lack(last, free)
        turn = self.running_turn
        self.ram_meter.setVisible(ram is not None)
        if ram is not None:
            self.ram_meter.set_reading(*ram)
        self.vram_meter.setVisible(reading is not None)
        if reading is None:
            return
        used, total = reading
        self.vram_meter.set_reading(used, total)
        if turn is not None:
            turn.peak = max(turn.peak, used)
            turn.picture.note = f'   ·   {used:.1f} of {total:.0f} GB VRAM'

    def open_updates(self):
        self.show_settings(False)
        self._animate_drawer(True)
        self.check_live_model_updates()

    def _run_live_model_worker(self, worker, mode):
        # Hold the QThread reference until finished() *and* native cleanup
        # complete. isRunning() can already be false during that short gap.
        if self.live_update_worker is not None:
            self.updates_panel.show_feedback('A model check or download is already finishing.')
            return
        self.live_update_worker = worker
        self.check_updates_button.setEnabled(False)
        self.updates_panel.set_busy(True)
        self.updates_panel.show_feedback(
            'Checking the actual AI folder and official model sources…' if mode == 'scan'
            else 'Downloading and verifying the replacement. The current model stays in place.')
        worker.progress_message.connect(self.updates_panel.show_feedback)
        worker.succeeded.connect(lambda result: self.on_live_model_done(mode, result))
        worker.failed.connect(self.on_live_model_failed)
        worker.finished.connect(self.on_live_model_finished)
        worker.start()

    def check_live_model_updates(self):
        if self._dialog_exiting or self.live_update_worker is not None:
            return
        self._run_live_model_worker(
            ModelUpdateWorker('scan', self.paths, hardware=self.hw), 'scan')

    def on_live_model_done(self, mode, result):
        if mode == 'scan':
            self.updates_panel.set_items(result)
            changed = sum(s.status == 'update_available' for s in result)
            unknown = sum(s.status == 'unverified' for s in result)
            if changed:
                summary=f'{changed} installed model(s) have a different official file available.'
            elif unknown:
                summary='No updates confirmed. Some installed models could not be checked; try again later.'
            else:
                summary='No updates found for the installed models that were checked.'
            self.updates_panel.show_feedback(summary)
        else:
            self.updates_panel.show_feedback(
                'Model updated and verified. The previous weights were kept as a backup.')
            self.refresh()
            self._rescan_after_update = True

    def on_live_model_failed(self, message):
        self.updates_panel.show_feedback('Model operation: ' + message)

    def on_live_model_finished(self):
        worker = self.live_update_worker
        # Qt may emit finished() before its native thread cleanup has fully
        # returned. Do not drop the last Python reference to a QThread while
        # Windows is still tearing down the underlying thread.
        if worker is not None and not worker.wait(100):
            QTimer.singleShot(50, self.on_live_model_finished)
            return
        self.check_updates_button.setEnabled(True)
        self.updates_panel.set_busy(False)
        self.live_update_worker = None
        if not self._dialog_exiting:
            self.refresh(); self._next()
        if self._rescan_after_update and not self._dialog_exiting:
            self._rescan_after_update = False
            QTimer.singleShot(0, self.check_live_model_updates)

    def cancel_live_model_update(self):
        if self.live_update_worker is not None and self.live_update_worker.isRunning():
            self.live_update_worker.cancel()
            self.updates_panel.show_feedback('Stopping operation; current model files are retained.')

    def model_update_action(self, action, model_id):
        model = ai_models.BY_ID.get(model_id)
        if model is None:
            self.updates_panel.show_feedback('Model is not in the trusted registry.')
            return
        if action == 'rescan':
            self.check_live_model_updates()
            return
        if self.live_update_worker is not None:
            self.updates_panel.show_feedback('Please wait for the current model operation.')
            return
        states = [s for s in self.updates_panel.items if s.model_id == model_id]
        if len(states) != 1:
            self.updates_panel.show_feedback('Recheck model status before continuing.')
            return
        state = states[0]
        if action == 'update':
            if state.status != 'update_available' or state.remote is None:
                self.updates_panel.show_feedback('A verified model replacement is not available.')
                return
            if self.worker is not None and self.worker.isRunning():
                self.updates_panel.show_feedback('Finish or cancel the current generation first.')
                return
            if QMessageBox.question(
                    self, 'Update installed AI model',
                    f'Replace the weights for {state.name} ({state.variant_label})?\n\n'
                    f'Download: {state.remote.size / 1e9:.1f} GB.\n'
                    'The currently installed weights will be kept as a .previous backup.\n'
                    'This may be a changed official revision rather than a newer release.',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            # Never replace model weights while the local inference server may use them.
            self.stop_engine()
            self._run_live_model_worker(
                ModelUpdateWorker('update', self.paths, state=state), 'update')
            return
        self.choose_managed_model(model)
        # Preserve the actual installed variant when repairing a model rather
        # than silently downloading the machine's default other quantization.
        idx = self.variant_box.findData(state.variant_id)
        if idx >= 0:
            self.variant_box.setCurrentIndex(idx)
        if action in ('install', 'repair'):
            if not self.paths.engine_installed():
                self.updates_panel.show_feedback('Install the AI engine in the main form first.')
            elif model.needs_acceptance and model.id not in self.settings.get('accepted_licenses', []):
                self.updates_panel.show_feedback('Accept this model’s license in the main form first.')
            else:
                self.download_model()
                self.updates_panel.show_feedback('Started the existing model download in the main form.')
        else:
            self.updates_panel.show_feedback('Selected the model in the main controls.')

    def _animate_drawer(self, opening):
        self.drawer_motion.stop(); self._tools_from = None
        width = self.updates_panel.width() if self.updates_panel.isVisible() else 0
        self._drawer_open = opening
        self.check_updates_button.setChecked(opening)
        self.updates_panel.setFixedWidth(width)
        self.updates_panel.show()
        self.drawer_motion.setStartValue(width)
        self.drawer_motion.setEndValue(400 if opening else 0)
        self.drawer_motion.start()

    def _finish_drawer_motion(self):
        if not self._drawer_open:
            self.updates_panel.hide()
            self.prompt.setFocus()
        self._fit_gap(); self._free_tools(); self._fit_turns()

    def close_updates(self):
        self._animate_drawer(False)

    @staticmethod
    def _thread_busy(worker):
        # finished() and isRunning() can precede completion of native thread-local
        # cleanup. wait(0) checks without blocking the user interface.
        return worker is not None and (worker.isRunning() or not worker.wait(0))

    def _workers_busy(self, cancel=False):
        busy = False
        for worker in (self.worker, self.live_update_worker):
            if self._thread_busy(worker):
                busy = True
                if cancel and worker.isRunning():
                    worker.cancel()
        if busy and cancel:
            for turn in self.queue:
                turn.fail('Stopped.')
            self.queue.clear()
            self.status.setText('Stopping the AI operation. Close again when it has finished.')
        return busy

    def accept(self):
        self.done(QDialog.DialogCode.Accepted)

    def reject(self):
        if hasattr(self, 'updates_panel') and self.updates_panel.isVisible():
            self.close_updates()
            return
        if getattr(self, '_settings_open', False):
            self.show_settings(False)
            return
        self.done(QDialog.DialogCode.Rejected)

    def done(self, result):
        # All real dismissal routes share the same native QThread safeguard.
        if self._workers_busy(cancel=True):
            return
        if self._leaving:
            return
        self._dialog_exiting = True
        self._rescan_after_update = False

        def leave():
            self._leaving = False
            self._prepare_exit_ui()
            QDialog.done(self, result)
        if not smooth.ON or not self.isVisible():
            leave(); return
        self._leaving = True
        self._melt(0., leave)

    def _melt(self, target, then=None):
        """The window comes and goes softly instead of popping."""
        self.melting.stop()
        self._after_melt = then
        self.melting.setStartValue(self.windowOpacity()); self.melting.setEndValue(target)
        self.melting.start()

    def _melted(self):
        then, self._after_melt = self._after_melt, None
        if then is not None:
            then()

    def _prepare_exit_ui(self):
        self.drawer_motion.stop()
        self._drawer_open = False
        self.updates_panel.hide()
        self.check_updates_button.setChecked(False)
        self.settings_motion.stop(); self._settings_open = False
        self.settings_box.hide(); self.settings_button.setChecked(False)
        self.vram_timer.stop()
        if self.model_manager is not None:
            self.model_manager.close()
        self.work_timer.stop()
        self.progress_motion.stop()

    def showEvent(self, event):
        self._dialog_exiting = False
        if smooth.ON and not event.spontaneous():      # not when it only comes back from the taskbar
            self.setWindowOpacity(0.)
            QTimer.singleShot(0, self, lambda: self._melt(1.))   # after its first complete picture
        super().showEvent(event)
        self.fit_timer.start(); self.warm_timer.start(); self.vram_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_timer.start()

    def changeEvent(self, event):
        # Back from OpenLab: a model downloaded there meanwhile is offered here at once.
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and getattr(self, 'task', None):
            if self._installed() != self._listed_installed:
                self.fill_models(); self.refresh()

    # ------------------------------------------------------------ speed (HENRY II)
    def warm_engine(self):
        """Start the engine while you type (it takes 10 to 45 seconds), so Generate does not wait."""
        if (QGuiApplication.platformName() == 'offscreen' or self._dialog_exiting or not self.isVisible()
                or (self._warm is not None and self._warm.is_alive()) or not self._installed()
                or not self.paths.engine_installed() or self.engine.running() or self.engine.unloaded):
            return
        import threading
        stop = self._warm_cancel = threading.Event()

        def job():
            try:
                self.engine.start(cancelled=stop.is_set)
            except Exception:
                pass                       # Generate starts it again and shows the reason
        self._warm = threading.Thread(target=job, daemon=True); self._warm.start()

    def stop_engine(self):
        if self._warm_cancel is not None:
            self._warm_cancel.set()        # a start in progress gives way within a moment
        self.engine.stop()

    def show_unload(self):
        """The Unload button is there while a model is in memory or on its way in."""
        held = bool(getattr(self.engine, 'loaded_model', '')) and self.engine.running()
        self.unload_button.setVisible(self._unloading or self.running_turn is not None or held)
        self.unload_button.setEnabled(not self._unloading)
        self.unload_button.setText('Unloading…' if self._unloading else 'Unload')
        key = getattr(self.engine, 'loaded_model', '') if held else ''
        coming = self.running_turn.request['model'] if self.running_turn is not None else ''
        model = ai_models.BY_ID.get(key.split('/')[0]) or ai_models.BY_ID.get(coming)
        ready = model is not None and key.split('/')[0] == model.id
        self.memory_strip.show_model(model.name if model else '', 'in memory' if ready else 'loading')

    def unload_model(self):
        """Stop everything and close the engine: all its memory is free at once."""
        if self._unloading:
            return
        self._unloading = self.engine.unloaded = True
        for turn in self.queue:
            turn.fail('Stopped.')
        self.queue.clear()
        if getattr(self.worker, 'job', '') == 'generate':      # a download goes on
            self.cancel()
        if self._warm_cancel is not None:
            self._warm_cancel.set()
        self.show_unload()
        import threading

        def job():
            problem = ''
            try:
                self.engine.stop()
            except Exception as exc:
                problem = str(exc) or type(exc).__name__
            try:
                self.unloaded.emit(problem)
            except RuntimeError:
                pass                       # the window is gone
        threading.Thread(target=job, daemon=True).start()

    def on_unloaded(self, problem):
        self._unloading = False
        self.status.setText('Could not free the memory, try again: ' + problem[:150] if problem else
                            'The model is out of memory. It loads again with your next picture.')
        self.refresh(); self._next()

    def manage_models(self):
        if self.model_manager is not None:
            self.model_manager.close()
        manager=QDialog(self)
        manager.setWindowTitle('Manage AI models')
        manager.resize(620,500)
        layout=QVBoxLayout(manager)
        note=QLabel('Choose a model to view its variants, license and download options. '
                    'The updates drawer now checks installed weights against their official sources.')
        note.setWordWrap(True);layout.addWidget(note)
        scroll=QScrollArea();scroll.setWidgetResizable(True)
        content=QWidget();items=QVBoxLayout(content)
        for model in ai_models.MODELS:
            variant,fit=ai_models.choose_variant(model,self.hw)
            card=QFrame();card_layout=QVBoxLayout(card)
            have=self.paths.has_files(model.files(variant,self.hw.ram_gb))
            title=QLabel(model.name+'  —  '+('Ready' if have else 'Download needed'))
            title.setWordWrap(True);card_layout.addWidget(title)
            info=QLabel(f'{model.maker}  •  {variant.label}  •  {ai_models.fit_text(fit)}')
            info.setWordWrap(True);card_layout.addWidget(info)
            choose=QPushButton('Choose model')
            choose.setProperty('modelId',model.id)
            choose.clicked.connect(lambda checked=False,m=model:self.choose_managed_model(m))
            card_layout.addWidget(choose);items.addWidget(card)
        items.addStretch(1);scroll.setWidget(content);layout.addWidget(scroll)
        close=QPushButton('Close');close.clicked.connect(manager.close);layout.addWidget(close)
        self.model_manager=manager
        manager.show()

    def choose_managed_model(self,model):
        task='generate' if 'generate' in model.tasks else 'edit'
        self.set_task(task)
        self.model_box.setCurrentIndex(self.model_box.findData(model.id))
        self.model_box.setFocus()
        if self.model_manager is not None:
            self.model_manager.close()

    # ------------------------------------------------------------ state
    def models_for_task(self, task=None):
        task = task or self.task
        if task == 'lineart':
            return [m for m in ai_models.MODELS if 'edit' in m.tasks]     # the best line art first
        # The quick one first, as in OpenLab (the owner: "recreate how fast it was").
        return sorted((m for m in ai_models.MODELS if task in m.tasks),
                      key=lambda m: m is not ai_models.FLUX2_KLEIN)

    def _installed(self):
        """Which models are complete in the engine folder (shared with OpenLab)."""
        have = set()
        for m in ai_models.MODELS:
            variant = self._variant_of(m)
            if self.paths.has_files(m.files(variant, self.hw.ram_gb)):
                have.add(m.id)
        return have

    def _variant_of(self, model):
        chosen = self.settings.get('variant_override', {}).get(model.id)
        return next((v for v in model.variants if v.id == chosen), None) or ai_models.choose_variant(model, self.hw)[0]

    def fill_models(self):
        """The list of this tab; the one you chose stays chosen, otherwise the first that is ready."""
        have = self._listed_installed = self._installed()
        models = self.models_for_task()
        fits = {m.id: ai_models.choose_variant(m, self.hw)[1] for m in models}
        wanted = self.chosen_model.get(self.task) or next(
            (m.id for m in models if m.id in have and fits[m.id] != ai_models.FIT_NO), models[0].id)
        self.model_box.blockSignals(True)
        self.model_box.clear()
        for m in models:
            self.model_box.addItem(f'{m.name}   —   {ai_models.fit_text(fits[m.id])}'
                                   + ('' if m.id in have else '   ·   not downloaded'), m.id)
            self.model_box.setItemData(self.model_box.count() - 1, m.name, stream.SHORT)
        self.model_box.setCurrentIndex(max(0, self.model_box.findData(wanted)))
        self.model_box.blockSignals(False)
        self.model_box.updateGeometry()

    def set_task(self, key):
        if key not in dict(TASKS):
            key = 'generate'
        group = lambda task: 'lineart' if task == 'lineart' else 'words'
        if self.task is not None:
            self.prompts[group(self.task)] = self.prompt.toPlainText()
        if self.task not in (None, key):
            smooth.fade(self.main_panel, keep=[self.task_switch])
        moved = self.task is None or group(self.task) != group(key)
        self.task = key
        self.task_switch.choose(key)
        self.fill_models()
        if moved:
            self.prompt.setPlainText(self.prompts.get(group(key), LINE_ART_PROMPT if key == 'lineart' else ''))
        self.prompt.setPlaceholderText(HINTS[key])
        self.task_help.setText(HELP[key])
        self.inputs.blockSignals(True)
        self.inputs.set_limit(images_allowed(key) or MAX_IMAGES)
        self.inputs.set_paths(self.attached)
        self.inputs.blockSignals(False)
        self.size_box.setVisible(key == 'generate')
        self.strength.setVisible(key == 'remix')
        self.suggested_button.setVisible(key == 'lineart')
        self.refresh()

    # ------------------------------------------------------------ pictures in
    @property
    def image_path(self):
        """The first picture in the box (line art traces over it)."""
        return self.attached[0] if self.attached else None

    @image_path.setter
    def image_path(self, value):
        self.inputs.set_paths([value] if value else [])

    def _images_changed(self):
        self.attached = list(self.inputs.paths)
        self.refresh()

    def add_images(self, files):
        """Pictures from the button, paste or drop. On Create they start an edit, as in OpenLab."""
        files = [str(f) for f in files if f]
        if not files:
            return
        if not images_allowed(self.task):
            self.attached = []             # an earlier picture that was not showing is not mixed in
            self.set_task('edit')
        self.inputs.add(files)
        self.prompt.setFocus()

    def _drop_overlay(self, on):
        self.drop_here.setGeometry(self.main_panel.geometry()); self.drop_here.setVisible(on)
        if on:
            self.drop_here.raise_()

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if (image_files(mime) if mime.hasUrls() else mime.hasImage()):
            event.acceptProposedAction(); self._drop_overlay(True)

    def dragLeaveEvent(self, event):
        self._drop_overlay(False)

    def dropEvent(self, event):
        self._drop_overlay(False)
        self.add_images(image_files(event.mimeData()))
        event.acceptProposedAction()

    def keyPressEvent(self, event):
        from PySide6.QtGui import QKeySequence
        if event.matches(QKeySequence.StandardKey.Paste):
            from PySide6.QtWidgets import QApplication
            files = image_files(QApplication.clipboard().mimeData())
            if files:
                self.add_images(files)
                return
        super().keyPressEvent(event)

    def choose_image(self):
        kinds = 'Images (*.png *.jpg *.jpeg *.webp *.bmp)'
        if images_allowed(self.task) > 1:
            names, _ = QFileDialog.getOpenFileNames(self, 'Choose images', '', kinds)
        else:
            name, _ = QFileDialog.getOpenFileName(self, 'Choose an image', '', kinds)
            names = [name] if name else []
        self.add_images(names)

    def model(self):
        return ai_models.BY_ID.get(self.model_box.currentData()) or self.models_for_task()[0]

    def variant(self):
        model = self.model()
        chosen = self.variant_box.currentData()
        for v in model.variants:
            if v.id == chosen:
                return v
        return ai_models.choose_variant(model, self.hw)[0]

    def model_files(self):
        return self.model().files(self.variant(), self.hw.ram_gb)

    def variant_changed(self, *args):
        if self.variant_box.signalsBlocked():
            return
        overrides = self.settings.setdefault('variant_override', {})
        overrides[self.model().id] = self.variant_box.currentData() or ''
        ai_engine.save_settings(self.settings)
        self.refresh()

    def refresh(self, *args):
        model = self.model()
        self.chosen_model[self.task] = model.id
        auto, fit = ai_models.choose_variant(model, self.hw)
        self.variant_box.blockSignals(True)
        self.variant_box.clear()
        self.variant_box.addItem(f'Auto: {auto.label}', '')
        for v in model.variants:
            self.variant_box.addItem(f'{v.label} — needs about {v.min_vram_gb:.0f} GB', v.id)
        saved = self.settings.get('variant_override', {}).get(model.id, '')
        self.variant_box.setCurrentIndex(max(0, self.variant_box.findData(saved)))
        self.variant_box.blockSignals(False)
        variant = self.variant()
        files = self.model_files()
        size = sum(f.size for f in files)
        have = self.paths.has_files(files)
        license_link = (f'<a style="color:{theme.colors()["accent"]}" href="{model.license_url}">'
                        f'{model.license}</a>')
        note = f' {variant.note}' if variant.note else ''
        self.model_info.setText(
            f'<b>{model.name}</b> by {model.maker}<br>{model.summary}<br>License: {license_link}. '
            f'{model.commercial}<br>This PC: <b>{ai_models.fit_text(fit)}</b>, {variant.label}, '
            f'{ai_models.gb(size)}.{note}')
        accepted = model.id in self.settings.get('accepted_licenses', [])
        license_ok = not model.needs_acceptance or accepted
        self.accept_license.setVisible(model.needs_acceptance and not (accepted and have))
        self.accept_license.blockSignals(True)
        self.accept_license.setChecked(accepted)
        self.accept_license.blockSignals(False)
        engine_ok = self.paths.engine_installed()
        busy = self._workers_busy()
        drawing = self.running_turn is not None or getattr(self.worker, 'job', '') == 'generate'
        other_job = busy and not drawing and self.live_update_worker is None
        free = ai_engine.free_space_gb(self.paths.root)
        self.engine_label.setText(
            ('Installed' if engine_ok else 'Not installed yet (about 5 GB; needs internet once)')
            + f'<br>Folder: {self.paths.root}' + (f'<br>{free:.0f} GB free' if free is not None else ''))
        self.setup_bar.setVisible(other_job or not (engine_ok and have and license_ok))
        self.setup_text.setText(
            self.work['text'] if other_job else
            'The AI engine is not installed yet (about 5 GB; needs internet once).' if not engine_ok else
            f'{model.name} is not downloaded yet.' if not have else f'{model.name} has a license to accept first.')
        self.job_row.setVisible(other_job)
        self.install_button.setVisible(not engine_ok and not other_job)
        self.install_button.setEnabled(not busy)
        for button in (self.engine_folder_button, self.manage_models_button, self.resources.settings_button):
            button.setEnabled(not busy)
        self.download_button.setVisible(not have and not other_job)
        self.download_button.setText(f'Download model ({ai_models.gb(size)})')
        self.download_button.setToolTip(f'{model.name} — {variant.label}: model, text encoder and '
                                        'helper files. Downloads continue where they stopped.')
        self.download_button.setEnabled(license_ok and not busy)
        self.cancel_button.setEnabled(busy)
        self.show_unload()
        self.inputs.setVisible(bool(images_allowed(self.task)) and bool(self.attached))
        self._ready = engine_ok and have and license_ok and (not busy or drawing)
        self._fit_turns()
        for turn in self.turns:
            turn.use_button.setEnabled(not busy)      # using one closes the window
        self._prompt_changed()

    def _prompt_changed(self):
        """The box grows with your words, and the arrow lights up when it can go."""
        height = self.prompt.document().size().height() * self.prompt.fontMetrics().lineSpacing()
        self.prompt.setFixedHeight(int(max(46, min(150, height + 16))))
        words = bool(self.prompt.toPlainText().strip()) or self.task == 'remix'
        images = not images_allowed(self.task) or bool(self.attached)
        self.generate_button.setEnabled(bool(self._ready and words and images))

    def license_toggled(self, checked):
        accepted = self.settings.setdefault('accepted_licenses', [])
        model_id = self.model().id
        if checked and model_id not in accepted:
            accepted.append(model_id)
        elif not checked and model_id in accepted:
            accepted.remove(model_id)
        ai_engine.save_settings(self.settings)
        self.refresh()

    # ------------------------------------------------------------ actions
    def set_release_ai_memory(self, checked):
        self.settings['release_ai_memory_on_close'] = bool(checked)
        ai_engine.save_settings(self.settings)

    def release_ai_memory_on_close(self, _result):
        if not self.release_ai_memory.isChecked() or self._workers_busy():
            return
        try:
            self.stop_engine()
        except Exception as exc:
            # Engine retains its exact process ownership on failure; the app can
            # retry cleanup instead of losing the handle to a still-running tree.
            self.log_view.appendPlainText(f'Could not release AI memory: {exc}')

    def change_folder(self):
        if self._workers_busy():
            self.status.setText('Please wait for the current AI operation to finish.')
            return
        folder = QFileDialog.getExistingDirectory(self, 'Folder for the AI engine and models (needs 20–80 GB)',
                                                  str(self.paths.root.parent))
        if not folder:
            return
        old_root, new_root = self.paths.root, Path(folder) / 'StrokeScribe-AI'
        try:
            if old_root.resolve() == new_root.resolve():
                return
        except OSError:
            pass
        if ai_engine.folder_has_files(old_root) and not ai_engine.folder_has_files(new_root):
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle('Move the AI engine?')
            box.setText(f'The AI engine and its downloaded models are in:\n{old_root}\n\n'
                        f'New folder:\n{new_root}')
            box.setInformativeText(
                'Move everything: copies the engine and models to the new folder and checks them. '
                'The old folder is deleted only after every file is in place. Can take several minutes.\n\n'
                'Use an empty folder: nothing is moved; the engine and models must be installed again '
                'in the new folder. The old folder stays as it is.')
            move = box.addButton('Move everything', QMessageBox.ButtonRole.AcceptRole)
            fresh = box.addButton('Use an empty folder', QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(move)
            box.exec()
            if box.clickedButton() is move:
                self.stop_engine()
                self._start(AIWorker('move', old_root=old_root, new_root=new_root), self.on_engine_moved)
                return
            if box.clickedButton() is not fresh:
                return
        self._use_engine_folder(new_root)

    def _use_engine_folder(self, root):
        self.settings['root'] = str(root)
        ai_engine.save_settings(self.settings)
        self.stop_engine()
        self.paths = ai_engine.Paths(self.settings['root'])
        self.engine.paths = self.paths
        self.fill_models()
        self.refresh()

    def on_engine_moved(self, result):
        self._use_engine_folder(Path(result['new_root']))
        self.progress.setRange(0, 100); self.progress.setValue(0)
        self.status.setText(f'AI engine moved to {result["new_root"]}.')
        if not result.get('old_removed', True):
            QMessageBox.information(
                self, 'AI engine moved',
                'The AI engine was moved and checked, but some files in the old folder could not be '
                'deleted (perhaps open in another program). You can delete the old folder by hand.')

    def resource_limits_changed(self,settings):
        from ai_resources import limits
        self.settings['resource_warning']=limits(settings)
        ai_engine.save_settings(self.settings)
        self._resource_warning_shown=False

    def show_resource_warning(self,message):
        self._resource_warning_shown=True
        self.resources.warn(message)
        self.status.setText('Low available memory. Generate anyway or cancel.')

    def show_memory_note(self, text):
        if text and self.running_turn is not None:
            self.status.setText(text)

    def offer_smaller(self, size, choice):
        turn = self.running_turn
        if turn is not None:
            turn.smaller, turn.lack = choice, size  # the warning and the button appear with the reason
            self.show_lack(turn)

    def show_lack(self, turn, free=None):
        """The warning follows the memory while you close programs; nothing starts by itself."""
        free = free or ai_resources.quick_probe()
        if free['gpu_gb'] is None or free['ram_gb'] is None:
            return
        on = self.engine.running()
        turn.warning.set_reading(ai_resources.needed(turn.lack, free, on), free['gpu_gb'], free['ram_gb'],
                                 ai_resources.judge(turn.lack, free, on))

    def _size_of(self, model, variant):
        """What a model needs in memory, in GiB, from its files."""
        files = model.files(variant, self.hw.ram_gb)
        return dict(key=f'{model.id}/{variant.id}', model=model.id, variant=variant.id, name=model.name,
                    total=sum(f.size for f in files) / 1024**3, core=variant.diffusion.size / 1024**3)

    def _other_choices(self, request):
        """The downloaded models and versions that can do the same job."""
        accepted = self.settings.get('accepted_licenses', [])
        return [self._size_of(m, v) for m in self.models_for_task(request['task']) for v in m.variants
                if (m.id, v.id) != (request['model'], request['variant'])
                and (not m.needs_acceptance or m.id in accepted)
                and self.paths.has_files(m.files(v, self.hw.ram_gb))]

    def proceed_with_resources(self):
        if self.worker is not None and hasattr(self.worker,'allow_resources'):
            self.resources.clear_warning();self.worker.allow_resources()

    def open_engine_log(self):
        path=ai_engine.engine_log_path()
        if path.is_file():QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:self.status.setText('No engine log has been recorded yet.')

    def copy_diagnostics(self):
        from ai_diagnostics import diagnostic_excerpt
        from PySide6.QtWidgets import QApplication
        from version import APP_VERSION
        text='StrokeScribe '+APP_VERSION+' — engine diagnostics (local folders and common credentials redacted)\n'
        text+=diagnostic_excerpt(ai_engine.engine_log_path(),roots=[str(self.paths.root),str(ai_engine._settings_path().parent)])
        QApplication.clipboard().setText(text)
        self.status.setText('Diagnostics copied with local folders and common credentials redacted. Review before sharing.')

    def _start(self, worker, on_done):
        if self._workers_busy():
            self.status.setText('Please wait for the current AI operation to finish.')
            return
        if self.worker is not None:
            self.on_worker_finished(self.worker)
        self.worker = worker
        worker.progress.connect(self.on_progress)
        worker.log.connect(self.log_view.appendPlainText)
        worker.resource_status.connect(self.resources.show_metrics)
        worker.resource_warning.connect(self.show_resource_warning)
        worker.memory_note.connect(self.show_memory_note)
        worker.no_room.connect(self.offer_smaller)
        worker.done.connect(on_done)
        worker.failed.connect(self.on_failed)
        worker.finished.connect(lambda current=worker: self.on_worker_finished(current))
        worker.start()
        self.refresh()

    def on_worker_finished(self, worker=None):
        worker = self.worker if worker is None else worker
        if worker is not self.worker:
            return
        if worker is not None and not worker.wait(0):
            QTimer.singleShot(50, lambda current=worker: self.on_worker_finished(current))
            return
        self.worker = None
        if not self._dialog_exiting:
            self.refresh()
            self._next()

    def install_engine(self):
        if not self.hw.nvidia and QMessageBox.question(
                self, 'No NVIDIA graphics card',
                'No NVIDIA graphics card was found. The engine can be installed for the processor '
                'only, but making an image will be very slow (many minutes). Install anyway?') \
                != QMessageBox.StandardButton.Yes:
            return
        self._start(AIWorker('install', paths=self.paths, nvidia=self.hw.nvidia),
                    lambda _: self.status.setText('AI engine installed.'))

    def download_model(self):
        model = self.model()
        files = [f for f in self.model_files() if not self.paths.has_files([f])]
        need = sum(f.size for f in files) / 1e9
        free = ai_engine.free_space_gb(self.paths.root)
        if free is not None and free < need + 2:
            QMessageBox.warning(self, 'Not enough space',
                                f'This needs about {need:.0f} GB but only {free:.0f} GB is free. '
                                'Free some space or choose another folder.')
            return

        def ready(_):
            self.status.setText(f'{model.name} is ready.')
            self.fill_models()
        self._start(AIWorker('download', paths=self.paths, files=files, name=model.name), ready)

    # ------------------------------------------------------------ asking (HENRY II, OpenLab)
    def generate(self):
        """Send what is in the box. More can be sent while one is being made: they wait in line."""
        if not self.generate_button.isEnabled():
            if self._ready:
                self.status.setText('Add an image first: the + button, paste or drop.'
                                    if images_allowed(self.task) and not self.attached else 'Say what you want first.')
            return
        if self.new_seed.isChecked():
            self.seed.setValue(ai_engine.new_seed() % (2**31 - 1))
        model, variant = self.model(), self.variant()
        sent = self.submit(dict(
            task=self.task, model=model.id, variant=variant.id, prompt=self.prompt.toPlainText().strip(),
            images=self.attached[:images_allowed(self.task)], size=self.size_box.currentData(),
            strength=self.strength.value(), seed=self.seed.value()))
        if sent and self.task != 'lineart':        # line art keeps its picture and prompt
            self.prompt.clear(); self.attached = []
            self.set_task('generate')

    def submit(self, request):
        model = ai_models.BY_ID[request['model']]
        variant = next(v for v in model.variants if v.id == request['variant'])
        width, height = SIZES[request['size']]
        missing = [p for p in request['images'] if not Path(p).is_file()]
        if missing:
            self.status.setText(f'This picture is no longer there: {Path(missing[0]).name}')
            return False
        try:
            workflow = build(model, variant, request['prompt'], request['seed'],
                             images=[input_name(i) for i in range(len(request['images']))], width=width,
                             height=height, ram_gb=self.hw.ram_gb,
                             remix=request['strength'] / 100 if request['task'] == 'remix' else None)
        except ValueError as exc:
            self.status.setText(str(exc))
            return False
        turn = self._add_turn(request)
        turn.workflow = workflow
        self.queue.append(turn)
        self._next()
        return True

    def _add_turn(self, request):
        task, prompt = request['task'], request['prompt']
        words = 'Line art of this picture' if prompt == LINE_ART_PROMPT else prompt
        model = ai_models.BY_ID.get(request['model'])
        about = '  ·  '.join(x for x in (SHORT_TASKS.get(task, task), model.name if model else '') if x)
        turn = stream.Turn(request, words, about, use_text(task))
        turn.action.connect(self.turn_action)
        self.turns.append(turn)
        self.turns_layout.insertWidget(self.turns_layout.count() - 1, turn)
        self._show_stream(); self._fit_turns()
        self._following = True
        return turn

    def _show_stream(self):
        self.empty.setVisible(not self.turns)
        self.new_chat_button.setVisible(bool(self.turns))
        self.turns_layout.setStretch(self.turns_layout.count() - 1, 1 if self.turns else 0)

    def _follow(self, *args):
        """Follow the newest turn, also when its picture arrives."""
        if self._following:
            bar = self.stream.verticalScrollBar(); bar.setValue(bar.maximum())

    def _fit_turns(self, *args):
        view = self.stream.viewport()
        if not self.turns:                 # it already has the shape your picture will get
            needs = images_allowed(self.task)
            self.empty.shape = (stream.shape_of(self.attached[0]) if needs and self.attached else
                                QSize(*SIZES[self.size_box.currentData()]))
            self.empty.hint = 'First add the picture: +, paste or drop' if needs and not self.attached else ''
            self.empty.fit(min(860, view.width() - 16), view.height() - 24)
        for turn in self.turns:
            turn.fit(min(860, view.width() - 16), int(view.height() * .68), self._sliding())

    def _next(self):
        """Start the first waiting turn when nothing else runs."""
        if not self.queue or self._dialog_exiting or self._unloading or self._workers_busy():
            return
        turn = self.running_turn = self.queue.pop(0)
        request = turn.request
        turn.start()
        self._following = True
        self.resources.clear_warning()
        self.result_path = None; self.kept_path = None
        self.work.update(percent=-1, text='Starting…', started=time.monotonic())
        self.work_timer.start()
        self.status.setText(READY)
        self.engine.unloaded = False
        model = ai_models.BY_ID[request['model']]
        size = self._size_of(model, next(v for v in model.variants if v.id == request['variant']))
        # A warm engine holds its own model: that is not low memory.
        warn = not self._resource_warning_shown and not getattr(self.engine, 'loaded_model', '')
        self._start(AIWorker('generate', engine=self.engine, workflow=turn.workflow,
                             image_path=request['images'], model_id=size['key'], size=size,
                             options=self._other_choices(request),
                             keep=lambda path: self._keep(path, request),
                             resource_check=dict(warn=warn, limits=self.settings.get('resource_warning', {}))),
                    self.on_result)

    def cancel(self):
        if self.worker and self.worker.isRunning():
            if self._warm_cancel is not None:
                self._warm_cancel.set()    # it may be waiting for the engine that is still starting
            self.worker.cancel()
            self.status.setText('Stopping…')
            turn, self.running_turn = self.running_turn, None
            if turn is not None:           # stopped on screen at once; the engine follows in seconds
                self.work_timer.stop(); self.resources.clear_warning()
                turn.fail('Stopped.')

    def on_progress(self, percent, text):
        self.work.update(percent=percent, text=text)
        self.progress_motion.stop()
        if percent < 0:
            self.progress.setRange(0, 0)
        else:
            previous = max(0, self.progress.value()) if self.progress.maximum() else 0
            self.progress.setRange(0, 100)
            self.progress.setValue(min(previous, percent))
            self.progress_motion.setStartValue(float(min(previous, percent)))
            self.progress_motion.setEndValue(float(percent))
            self.progress_motion.start()
        if self.running_turn is not None:
            self.running_turn.progress(percent, text)
        elif getattr(self.worker, 'job', '') != 'generate':
            self.setup_text.setText(text)

    def on_failed(self, message):
        self.resources.clear_warning()
        self.work_timer.stop()
        self.progress_motion.stop()
        self.progress.setRange(0, 100); self.progress.setValue(0)
        stopped = not message or 'cancel' in message.lower() or 'paused' in message.lower()
        turn, self.running_turn = self.running_turn, None
        drawing = turn or (stopped and getattr(self.worker, 'job', '') == 'generate')
        self.status.setText(READY if drawing else 'Stopped.' if not message else message.splitlines()[0][:200])
        if message and not stopped:
            self.log_view.appendPlainText(message)
        if turn is not None:
            turn.fail('Stopped.' if stopped else message[:1500])
        elif not stopped:
            QMessageBox.warning(self, 'Create Image', message[:1500])

    def on_result(self, path):
        if self.running_turn is None and getattr(self.worker, '_cancel', None) is True:
            return                         # finished in the moment you pressed Stop
        self.work_timer.stop()
        self.progress_motion.stop()
        turn, self.running_turn = self.running_turn, None
        if turn is None:
            turn = self._add_turn(dict(task=self.task, model=self.model().id, variant=self.variant().id,
                                       prompt=self.prompt.toPlainText().strip(),
                                       images=self.attached[:images_allowed(self.task)],
                                       size=self.size_box.currentData(), strength=self.strength.value(),
                                       seed=self.seed.value()))
        request = turn.request
        ready = getattr(self.worker, 'ready', None)
        if ready is not None and ready[0] == str(path):
            turn.finish(path, ready[2], image=ready[1]); self.worker.ready = None
        else:
            turn.finish(path, self._keep(path, request))
        self._choose_turn(turn)
        self.progress.setRange(0, 100); self.progress.setValue(100)
        self.status.setText('Done.' + (' Kept in your Library → Images.' if turn.kept else ''))
        records = self._records(); records.append(dict(request=request, path=turn.path, kept=turn.kept, seconds=turn.seconds,
                                             peak=turn.peak))
        del records[:-20]
        self.refresh()

    @staticmethod
    def _keep(path, request):
        original = request['images'][0] if request['task'] == 'lineart' and request['images'] else None
        return keep_in_library(path, request['task'], request['prompt'], original)

    def _records(self):
        """The finished turns of this app session: closing the window does not lose them."""
        kept = getattr(self.engine, 'image_turns', None)
        if not isinstance(kept, list):
            kept = self.engine.image_turns = []
        return kept

    def _restore(self, record):
        turn = self._add_turn(record['request'])
        turn.seconds, turn.peak = record['seconds'], record.get('peak', 0.)
        turn.finish(record['path'], record['kept'], animate=False)

    def _choose_turn(self, turn):
        self.active_turn, self.result_path, self.kept_path = turn, turn.path, turn.kept

    def paint_working(self):
        if self.running_turn is not None:
            self.running_turn.picture.update()

    def new_chat(self):
        """An empty stream again (what is still being made stays)."""
        live = [t for t in self.turns if t.state in ('queued', 'running')]
        for turn in self.turns:
            if turn not in live:
                self.turns_layout.removeWidget(turn); turn.hide(); turn.deleteLater()
        self.turns = live
        self._records().clear()
        if self.active_turn not in live:
            self.active_turn = self.result_path = self.kept_path = None
        self._show_stream()

    # ------------------------------------------------------------ what a result can do
    def turn_action(self, what, turn):
        if what == 'stop':
            if turn is self.running_turn:
                self.cancel()
            elif turn in self.queue:
                self.queue.remove(turn); turn.fail('Stopped.')
        elif what == 'again':
            request = dict(turn.request, seed=ai_engine.new_seed() % (2**31 - 1))
            model = ai_models.BY_ID.get(request['model'])
            variant = next((v for v in model.variants if v.id == request['variant']), None) if model else None
            if variant is None or not self.paths.has_files(model.files(variant, self.hw.ram_gb)):
                self.status.setText('The model of this picture is no longer downloaded.')
            else:
                self.submit(request)
        elif what == 'smaller':
            choice = turn.smaller
            if choice:
                self.submit(dict(turn.request, model=choice['model'], variant=choice['variant']))
        elif what == 'keep':
            self.keep_editing(turn)
        elif what == 'save':
            self.save(turn)
        elif what == 'folder':
            self.show_in_folder(turn)
        elif what == 'open':
            QDesktopServices.openUrl(QUrl.fromLocalFile(turn.kept or turn.path))
        elif what == 'use':
            self._choose_turn(turn); self.use()

    def keep_editing(self, turn):
        self.attached = [turn.kept or turn.path]
        self.set_task('edit')
        self.prompt.clear(); self.prompt.setFocus()
        self.status.setText('Say what to change in this picture.')

    def use(self):
        if self._workers_busy(cancel=True):
            return
        if not self.result_path or not self.use_result:
            return
        stable = str(self.kept_path or self.result_path)         # the Library copy stays
        request = self.active_turn.request if self.active_turn else {}
        if request.get('task') == 'lineart':
            self.use_result('lineart', stable, (request['images'] or [self.image_path])[0])
        else:
            self.use_result('image', stable, None)
        self.accept()

    def save(self, turn):
        source = turn.kept or turn.path
        name, _ = QFileDialog.getSaveFileName(self, 'Save image', Path(source).name, 'PNG (*.png)')
        if name:
            import shutil
            try:
                shutil.copy(source, name)
            except OSError as exc:
                self.status.setText(f'Could not save: {exc}')
            else:
                self.status.setText('Saved ' + name)

    def show_in_folder(self, turn):
        path = turn.kept or turn.path
        import subprocess, sys
        try:
            if sys.platform == 'win32':
                subprocess.Popen(['explorer', '/select,', str(path)])
                return
        except OSError:
            pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))

    def closeEvent(self, event):
        if self._workers_busy(cancel=True):
            event.ignore()
            return
        if smooth.ON and event.spontaneous() and self.isVisible():      # the X: fade out, then close
            event.ignore(); self.done(QDialog.DialogCode.Rejected)
            return
        # QDialog.closeEvent calls reject(). Title-bar Close dismisses the full
        # window; Escape alone first closes the updates drawer.
        self._prepare_exit_ui()
        super().closeEvent(event)


KIND_NAMES = {'generate': 'AI picture', 'edit': 'AI edit', 'lineart': 'AI line art', 'remix': 'AI remix'}


def picture_name(task, prompt, when=None):
    """A readable file name: 'AI line art - a cat reading - 2026-10-17 07.31.png'."""
    import re
    when = when or time.localtime()
    words = re.sub(r'[^\w\s-]', '', ' '.join((prompt or '').split()[:6]), flags=re.UNICODE).strip()
    words = words[:48].strip()
    stamp = time.strftime('%Y-%m-%d %H.%M.%S', when)
    return ' - '.join(x for x in (KIND_NAMES.get(task, 'AI picture'), words, stamp) if x) + '.png'


def keep_in_library(path, task, prompt='', original=None):
    """Copy a created picture into Library → Images (the engine's folder is only a work folder)."""
    try:
        import shutil, tempfile
        import library
        named = Path(tempfile.mkdtemp()) / picture_name(task, prompt)
        shutil.copy2(path, named)
        lib=library.Library()
        item = lib.add('images', named, name=named.stem)
        if task=='lineart' and original:
            from artwork_assets import capture_assets
            lib.set_artwork(item,capture_assets(original,path))
        shutil.rmtree(named.parent, ignore_errors=True)
        return item.path
    except Exception:
        return None
