"""The Paint mode picker: a bigger window than a dropdown, with the modes grouped,
a short description of each, and a live preview on the element being edited.

exp.72: its layers too (pencil sketch, base layer, finishing layer), each with its own list and
one preview of the whole painting.

The modes themselves (and the Paint mode list's order, which projects and menus
rely on) are unchanged; this only presents them.
"""
from __future__ import annotations

from PySide6.QtCore import QThread, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QVBoxLayout)

# (group title, [(mode text, description)]) in the order they are shown.
GROUPS = (
    ('ADAPTIVE — paints the picture part by part', (
        ('Adaptive Hand Painting',
         'The hand paints one part of the picture at a time, brushing back and forth inside '
         'each part. It starts where the drawing ended and moves on to the nearest part.'),
        ('Adaptive — Short up/down strokes',
         'The same part-by-part route as Adaptive, with quick short up and down flicks of '
         'the brush along the way.'),
    )),
    ('HAND DRAWING — new: real strokes and lines', (
        ('Hand drawing — real strokes and lines',
         'Draws the picture the way a hand does: back-and-forth strokes across every part, and '
         'the picture appears as lines that follow its own pencil or brush marks, growing from '
         'where the hand is, instead of being uncovered by an edge. Made for pencil drawings '
         'and sketches; works with any picture.'),
    )),
    ('PAINTER — paints like a person', (
        ('Painter — real parts, strokes follow the shape',
         'Paints the picture the way a person would: the big parts first, then smaller '
         'parts, details last. Each part is brushed around its own shape, from the edge '
         'inwards. Tiny specks join the part next to them, so the hand does not hop around.'),
    )),
    ('SWEEPS — across the whole picture', (
        ('Zigzag sweep',
         'The hand follows one route along the object, scribbling colour back and forth '
         'across it (wider on broad parts).'),
        ('Top to bottom (rows)',
         'Like a painter: the colours are brushed in band by band from the top down, '
         'sweeping left and right across the whole picture.'),
        ('Left to right (columns)',
         'The colours are brushed in band by band from the left to the right, sweeping '
         'up and down across the whole picture.'),
    )),
    ('SIMPLE', (
        ('Brush painting',
         'A simple brush sweep that reveals the colours over the drawing (SVG pictures only).'),
    )),
)
DESCRIPTIONS = {text: about for _, modes in GROUPS for text, about in modes}
# exp.183 (the user: "just Paint mode: Painter"): the short names shown (the long ones stay
# the modes' names inside projects).
SHORT = {'Adaptive Hand Painting': 'Adaptive', 'Adaptive — Short up/down strokes': 'Adaptive, short strokes',
         'Painter — real parts, strokes follow the shape': 'Painter', 'Zigzag sweep': 'Zigzag',
         'Top to bottom (rows)': 'Top to bottom', 'Left to right (columns)': 'Left to right',
         'Brush painting': 'Brush', 'Same as Paint mode': 'Same as base layer',
         'Hand drawing — real strokes and lines': 'Hand drawing'}


PAINTER = 'Painter — real parts, strokes follow the shape'
HAND_DRAWING = 'Hand drawing — real strokes and lines'
# exp.2 (the user): Hand drawing draws Painter's parts too, so both offer the Parts choice
WITH_PARTS = (PAINTER, HAND_DRAWING)

# exp.72 (the user: "add the two modes inside one interface… so it's more clear"): the layers of
# the painting, in the order they are painted. (key, name, what it is).
LAYERS = (
    ('sketch', 'Pencil sketch', 'Optional. The picture is first sketched in grey pencil; the paint then covers it.'),
    ('base', 'Base layer', 'The first layer of colour: how the hand paints the picture.'),
    ('finish', 'Finishing layer', 'Optional. The base layer is painted lighter, then the hand passes over the whole '
                                  'picture once more and brings it to full colour.'),
)
LOOK_ABOUT = {'Classic': 'Classic: the hand uncovers the drawing itself, with crisp edges.',
              'Smooth brush': 'Smooth brush: the same painting, with rounded, clean edges.',
              'Ink appearance': 'Ink appearance: the edge breaks up into grains, like ink on rough paper.'}
OFF, SAME = 'Off', 'Same as Paint mode'          # as the settings are saved in projects
SWEEPS = ('Zigzag sweep', 'Top to bottom (rows)', 'Left to right (columns)')
BRUSH = 'Brush painting'
LAYER_ABOUT = {('sketch', OFF): 'No sketch: the painting starts with the base layer.',
               ('sketch', SAME): 'The pencil sketch is drawn the same way as the base layer is painted.',
               ('finish', OFF): 'No finishing layer: the base layer is painted in full colour.'}


def short(text):
    return SHORT.get(text, text)

PREVIEW_WIDTH = 400
# exp.72 (the user: too fast to see how the modes differ): 48 frames over about 6 seconds, and
# the finished picture stays a moment before the preview starts again.
PREVIEW_FRAMES = 48
FRAME_MS = 125
HOLD_FRAMES = 8
KEEP_PREVIEWS = 10            # finished previews kept in memory (the oldest go first)


_KEEP = []                    # route workers of closed windows, until they finish


class RouteWorker(QThread):
    """exp.72 (the user: choosing a mode froze the window): plans a mode's brush route off the
    window's thread, on a copy of the element (the plan is kept by content, so the preview finds it)."""
    def __init__(self, drawing, options, parts):
        super().__init__()
        self.drawing, self.options, self.parts = drawing, options, parts

    def run(self):
        try:
            import copy
            from adaptive_hand import PENCIL_METHODS, apply_pencil, plan_for
            mode = self.options.get('reveal_mode')
            image = self.options.get('final_image')
            if mode not in PENCIL_METHODS or image is None or image.isNull():
                return
            d = copy.copy(self.drawing)
            for n in ('ai_parts_image', 'ai_parts_digest', 'ai_parts_count'):
                if n in d.__dict__: delattr(d, n)
            for n, v in self.parts.items(): setattr(d, n, v)
            d.paint_look = self.options.get('paint_look') or 'classic'
            apply_pencil(d, self.options.get('pencil_first') or '')
            d.paint_method = mode
            plan_for(d, image, float(self.options.get('brush_width', .14)),
                     float(self.options.get('stroke_spacing', .55)))
        except Exception:
            pass          # the preview plans it itself then (and shows any error)


class PaintModeDialog(QDialog):
    """Choose a paint mode. `allowed(text)` says whether a mode can be used for this element."""

    def __init__(self, window, current, allowed=lambda text: True, look='Classic',
                 sketch=OFF, finish=OFF):
        super().__init__(window)
        self.setWindowTitle('Paint mode')
        self.setObjectName('paintModeDialog')
        self.window_ = window
        self.chosen = current      # the base layer (the Paint mode)
        self.sketch = sketch or OFF
        self.finish = finish or OFF
        self.layer = 'base'        # the layer whose choices are listed
        self.allowed = allowed
        self.look = look            # exp.181: Paint look, chosen here too (with the preview)
        # exp.184: Painter's parts, previewed here before they are used: 'colour' or 'ai'.
        drawing = getattr(window, 'drawing', None)
        self.ai_labels = getattr(drawing, 'ai_parts_image', None) if drawing is not None else None
        self.parts = 'ai' if self.ai_labels is not None else 'colour'
        self._parts_start = (self.parts, self.ai_labels)
        self._frames = {}           # (mode, look) -> [QPixmap]
        self._pending = None        # (mode, [fractions], index)
        self._shown = 0
        self._playing = None        # the key of the preview being shown or prepared
        outer = QVBoxLayout(self)
        from PySide6.QtWidgets import QButtonGroup, QPushButton
        # exp.72 (the user): Simple: the whole picture in one paint mode. Advanced: the three layers.
        level_row = QHBoxLayout(); outer.addLayout(level_row)
        self.level_group = QButtonGroup(self); self.level_buttons = {}
        self.advanced = self.sketch != OFF or self.finish != OFF
        for on, name, tip in ((False, 'Simple', 'The whole picture is painted once, in one paint mode.'),
                              (True, 'Advanced', 'Build the painting in layers: a pencil sketch, a base layer '
                                                 'and a finishing layer.')):
            button = QPushButton(name); button.setCheckable(True); button.setToolTip(tip)
            button.setChecked(on == self.advanced); button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, on=on: self.set_advanced(on))
            self.level_group.addButton(button); level_row.addWidget(button); self.level_buttons[on] = button
        level_row.addStretch(1)
        layer_row = QHBoxLayout(); outer.addLayout(layer_row)
        self.layer_group = QButtonGroup(self); self.layer_buttons = {}
        for key, name, tip in LAYERS:
            button = QPushButton(name); button.setCheckable(True); button.setToolTip(tip)
            button.setChecked(key == self.layer); button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, k=key: self.show_layer(k))
            self.layer_group.addButton(button); layer_row.addWidget(button, 1); self.layer_buttons[key] = button
        self.layer_note = QLabel(); self.layer_note.setWordWrap(True); self.layer_note.setObjectName('note')
        outer.addWidget(self.layer_note)
        body = QHBoxLayout(); outer.addLayout(body, 1)
        self.list = QListWidget(); self.list.setMinimumWidth(340)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(self.list)
        side = QVBoxLayout(); body.addLayout(side, 1)
        self.title = QLabel(); self.title.setObjectName('sectionTitle')
        side.addWidget(self.title)
        self.about = QLabel(); self.about.setWordWrap(True); self.about.setMinimumWidth(PREVIEW_WIDTH)
        side.addWidget(self.about)
        self.preview = QLabel('Preview'); self.preview.setObjectName('monitorWell')
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(PREVIEW_WIDTH, round(PREVIEW_WIDTH * 9 / 16))
        side.addWidget(self.preview, 1)
        self.preview.mousePressEvent = lambda event: self.toggle_pause()    # click the preview: pause / play
        controls = QHBoxLayout(); side.addLayout(controls)
        self.pause_button = QPushButton('Pause')
        self.pause_button.setToolTip('Pause or play the preview (or click the preview).')
        self.pause_button.clicked.connect(lambda checked=False: self.toggle_pause())
        controls.addWidget(self.pause_button); controls.addStretch(1)
        parts_row = QHBoxLayout(); side.addLayout(parts_row)
        self.parts_label = QLabel('Parts')
        self.parts_label.setToolTip('How Painter and Hand drawing cut the picture into the pieces they draw one by one.')
        parts_row.addWidget(self.parts_label)
        self.parts_buttons = {}
        for key, name, tip in (('colour', 'Colour areas', 'Pieces where the colour or shade changes (the usual way).'),
                               ('ai', 'AI parts', 'The AI finds the real objects (a face, a hat, a chair) and Painter '
                                                  'paints object by object. The first time it downloads the AI (about '
                                                  '2.4 GB).')):
            button = QPushButton(name); button.setCheckable(True)
            button.setToolTip(tip); button.setChecked(key == self.parts)
            button.clicked.connect(lambda checked=False, k=key: self.set_parts(k))
            parts_row.addWidget(button); self.parts_buttons[key] = button
        parts_row.addStretch(1)
        # exp.181 (the user: "Paint look should be in the paint mode, showing the styles"):
        # how the paint appears where the brush passes, with the preview.
        from adaptive_hand import PAINT_LOOKS
        controls.addWidget(QLabel('Paint look'))
        self.look_group = QButtonGroup(self)
        self.look_buttons = {}
        for name in PAINT_LOOKS:
            button = QPushButton(name); button.setCheckable(True)
            button.setChecked(name == look)
            self.look_group.addButton(button)
            button.clicked.connect(lambda checked=False, n=name: self.set_look(n))
            controls.addWidget(button); self.look_buttons[name] = button
        self.look_note = QLabel(LOOK_ABOUT.get(look, '')); self.look_note.setWordWrap(True)
        self.look_note.setObjectName('note'); side.addWidget(self.look_note)
        self.paused = False
        self.note = QLabel(''); self.note.setWordWrap(True); self.note.setObjectName('caption')
        side.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Apply')
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.items = {}
        self.list.currentItemChanged.connect(lambda item, _old: self.select(item))
        self.list.itemDoubleClicked.connect(lambda item: self.accept() if self.value() == item.data(Qt.ItemDataRole.UserRole) else None)
        self.render_timer = QTimer(self); self.render_timer.setInterval(0)
        self.render_timer.timeout.connect(self.render_next)
        self.play_timer = QTimer(self); self.play_timer.setInterval(FRAME_MS)
        self._workers = []          # route workers still running (kept until they finish)
        self.play_timer.timeout.connect(self.play_next)
        self.show_layer('base')
        self.resize(900, 540)

    # ------------------------------------------------------------ choosing
    def set_advanced(self, on):
        """Simple or Advanced. The layers chosen in Advanced are remembered while the window is open."""
        self.advanced = bool(on)
        self.level_buttons[self.advanced].setChecked(True)
        self.show_layer('base')

    def extra_layers(self):
        """(pencil sketch, finishing layer) that are used: both Off in Simple."""
        return (self.sketch, self.finish) if self.advanced else (OFF, OFF)

    def value(self):
        """The choice of the listed layer."""
        return {'sketch': self.sketch, 'base': self.chosen, 'finish': self.finish}[self.layer]

    def layer_choices(self, layer):
        """[(group title or None, [mode texts])] of a layer."""
        # exp.181 (the user: "Brush painting doesn't do anything"): a mode this element
        # cannot use is not listed (Brush painting is for SVG pictures only).
        groups = [(title, [t for t, _ in modes if self.allowed(t)]) for title, modes in GROUPS]
        if layer == 'sketch':
            groups = [(None, [OFF, SAME])] + [(g, [t for t in modes if t != BRUSH]) for g, modes in groups]
        elif layer == 'finish':
            groups = [(None, [OFF])] + [(g, [t for t in modes if t in SWEEPS]) for g, modes in groups]
        return [(g, modes) for g, modes in groups if modes]

    def show_layer(self, layer):
        """List the choices of one layer; the preview keeps showing all layers together."""
        self.layer = layer
        self.layer_buttons[layer].setChecked(True)
        for button in self.layer_buttons.values(): button.setVisible(self.advanced)
        self.layer_note.setText(next(about for key, _, about in LAYERS if key == layer) if self.advanced
                                else 'The whole picture is painted once, in the paint mode you choose.')
        value = self.value()
        self.list.blockSignals(True)
        self.list.clear(); self.items = {}
        for group, modes in self.layer_choices(layer):
            if group:
                header = QListWidgetItem(group)
                header.setFlags(Qt.ItemFlag.NoItemFlags)
                font = header.font(); font.setBold(True); font.setPointSizeF(font.pointSizeF() * .85); header.setFont(font)
                self.list.addItem(header)
            for text in modes:
                item = QListWidgetItem(('    ' if group else '') + short(text))
                item.setData(Qt.ItemDataRole.UserRole, text)
                self.list.addItem(item)
                self.items[text] = item
        item = self.items.get(value) or next(iter(self.items.values()))
        self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.select(item)

    def select(self, item):
        mode = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not mode:
            return
        setattr(self, {'sketch': 'sketch', 'base': 'chosen', 'finish': 'finish'}[self.layer], mode)
        self.title.setText(short(mode))
        self.about.setText(LAYER_ABOUT.get((self.layer, mode)) or DESCRIPTIONS.get(mode, ''))
        self.look_note.setText(LOOK_ABOUT.get(self.look, ''))
        for key, name, _ in LAYERS:
            button = self.layer_buttons[key]
            button.setText(f"{name}:  {short({'sketch': self.sketch, 'base': self.chosen, 'finish': self.finish}[key])}")
            button.setEnabled(key == 'base' or self.chosen != BRUSH)      # Brush painting has one layer only
        for widget in [self.parts_label, *self.parts_buttons.values()]:
            widget.setVisible(self.uses_parts())         # Painter's parts (Hand drawing uses them too)
        if self._key() != self._playing:                 # another layer listed, nothing changed: it plays on
            self.start_preview(self.chosen)

    def uses_parts(self):
        return self.chosen in WITH_PARTS or (self.chosen != BRUSH and self.extra_layers()[0] in WITH_PARTS)

    def set_parts(self, key):
        if key == 'ai' and self.ai_labels is None:
            for k, b in self.parts_buttons.items(): b.setChecked(k == self.parts)
            def found(labels):
                self.ai_labels = labels
                self.set_parts('ai')
            self.window_.find_ai_parts(on_found=found, parent=self)
            return
        self.parts = key
        for k, b in self.parts_buttons.items(): b.setChecked(k == key)
        if self.chosen:
            self.start_preview(self.chosen)

    def parts_changed(self):
        return (self.parts, self.ai_labels if self.parts == 'ai' else None) != \
            (self._parts_start[0], self._parts_start[1] if self._parts_start[0] == 'ai' else None)

    def _key(self):
        return (self.chosen, self.look, self.parts if self.uses_parts() else '', *self.extra_layers())

    def _with_parts(self, make):
        """make() with this window's Parts on the element (only while it is made)."""
        drawing = self.window_.drawing
        if not self.uses_parts() or drawing is None:
            return make()
        import hashlib
        names = ('ai_parts_image', 'ai_parts_digest', 'ai_parts_count')
        saved = {n: getattr(drawing, n) for n in names if hasattr(drawing, n)}
        try:
            for n in names:
                if hasattr(drawing, n): delattr(drawing, n)
            if self.parts == 'ai' and self.ai_labels is not None:
                drawing.ai_parts_image = self.ai_labels
                drawing.ai_parts_digest = hashlib.sha1(self.ai_labels.tobytes()).hexdigest()
                drawing.ai_parts_count = int(self.ai_labels.info.get('parts') or 0) or None
            return make()
        finally:
            for n in names:
                if hasattr(drawing, n): delattr(drawing, n)
            for n, v in saved.items(): setattr(drawing, n, v)

    def set_look(self, name):
        self.look = name
        self.look_note.setText(LOOK_ABOUT.get(name, ''))
        for n, button in self.look_buttons.items():
            button.setChecked(n == name)
        if self.chosen:
            self.start_preview(self.chosen)

    # ------------------------------------------------------------ preview
    def preview_plan(self, mode):
        """(options, [fractions]) for a preview of `mode` on the edited element, or (None, note)."""
        w = self.window_
        if getattr(w, 'drawing', None) is None:
            return None, 'Add a picture to see a preview here.'
        sketch, finish = self.extra_layers()
        options = w.options(overrides={'reveal_mode': mode, 'paint_look': self.look,
                                       'pencil_first': sketch, 'paint_finish': finish})
        if options.get('final_image') is None:
            return None, 'This element has no colours to paint, so there is nothing to preview.'
        from frame_render import timeline_seconds
        total = timeline_seconds(w.drawing, options)
        start = min(.99, float(options.get('duration', 0) or 0) / max(.001, total))
        end = min(1., (float(options.get('duration', 0) or 0) + float(options.get('fade_duration', 0) or 0))
                  / max(.001, total))
        fractions = [start + (end - start) * (i + 1) / PREVIEW_FRAMES for i in range(PREVIEW_FRAMES)]
        ratio = float(options.get('height', 1080)) / max(1., float(options.get('width', 1920)))
        options = dict(options, width=PREVIEW_WIDTH, height=round(PREVIEW_WIDTH * ratio),
                       erase=None, overlays=[], camera_zoom=1.)
        options['hand_scale'] = options.get('hand_scale', .75) / max(.01, options.get('artwork_scale', 1.))
        return options, fractions

    def start_preview(self, mode):
        self.play_timer.stop(); self.render_timer.stop()
        self._shown = 0
        key = self._playing = self._key()
        self._pending = None         # (an unfinished other preview is dropped; it would block Play)
        if key in self._frames and len(self._frames[key]) == PREVIEW_FRAMES:
            self.note.setText('')
            self.play(); return
        try:
            options, fractions = self.preview_plan(mode)
        except Exception as exc:
            options, fractions = None, f'No preview: {exc}'
        if options is None:
            self.preview.clear(); self.preview.setText(fractions); self.note.setText(''); return
        self._frames[key] = []
        for old in [k for k in self._frames if k != key][:-(KEEP_PREVIEWS - 1)]:
            del self._frames[old]
        self._pending = (key, options, fractions)
        self.preview.setText('Preparing the preview…')
        self.note.setText('Planning the brush route… the window stays free meanwhile.')
        worker = RouteWorker(self.window_.drawing, options, self._parts_attrs())
        self._workers.append(worker)

        def planned(worker=worker, key=key):
            if worker in _KEEP: _KEEP.remove(worker)
            try:
                if worker in self._workers: self._workers.remove(worker)
                if self.isVisible() and self._pending is not None and self._pending[0] == key == self._key():
                    self.render_timer.start()
            except RuntimeError:
                pass              # the window was closed meanwhile
        worker.finished.connect(planned)
        worker.start()

    def _parts_attrs(self):
        """The Parts this window previews, as element attributes (see _with_parts)."""
        if not self.uses_parts() or self.parts != 'ai' or self.ai_labels is None:
            return {}
        import hashlib
        return dict(ai_parts_image=self.ai_labels, ai_parts_digest=hashlib.sha1(self.ai_labels.tobytes()).hexdigest(),
                    ai_parts_count=int(self.ai_labels.info.get('parts') or 0) or None)

    def render_next(self):
        if self._pending is None:
            self.render_timer.stop(); return
        key, options, fractions = self._pending
        frames = self._frames[key]
        if len(frames) >= len(fractions) or key != self._key():
            self.render_timer.stop(); self._pending = None
            if key == self._key():
                self.note.setText(''); self.play()
            return
        from frame_render import compose_frame
        try:
            image = self._with_parts(lambda: compose_frame(self.window_.drawing, fractions[len(frames)], options))
        except Exception as exc:
            self.render_timer.stop(); self._pending = None
            self.preview.setText(f'No preview: {exc}'); return
        frames.append(self._on_paper(image))
        self.preview.setPixmap(frames[-1])
        self.note.setText(f'Preparing the preview… {len(frames)}/{len(fractions)}')

    def _on_paper(self, image):
        from PySide6.QtGui import QColor, QPainter
        from PySide6.QtGui import QImage
        out = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(QColor(246, 244, 238))
        p = QPainter(out); p.drawImage(0, 0, image); p.end()
        return QPixmap.fromImage(out)

    def play(self):
        """Loop the ready preview, unless it is paused."""
        if not self.paused:
            self.play_timer.start()
        else:
            self.play_next()

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_button.setText('Play' if self.paused else 'Pause')
        if self.paused:
            self.play_timer.stop()
        elif self._frames.get(self._key()) and self._pending is None:
            self.play_timer.start()

    def play_next(self):
        frames = self._frames.get(self._key()) or []
        if not frames:
            self.play_timer.stop(); return
        cycle = len(frames) + HOLD_FRAMES          # the finished picture stays a moment
        self.preview.setPixmap(frames[min(self._shown % cycle, len(frames) - 1)])
        self._shown += 1

    def done(self, result):
        self.render_timer.stop(); self.play_timer.stop()
        _KEEP.extend(self._workers)   # a route being planned finishes on its own (no wait on close)
        super().done(result)
