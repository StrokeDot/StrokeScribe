"""HENRY II (the owner: "recreate the UI from OpenLab here"): the parts of the Create Image window.

A stream of turns (what you asked, then the picture), an opening page with ideas, and the
rounded pieces of the box you type in. create_image_dialog.py puts them together.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy, QStyle,
    QStyleOptionComboBox, QStylePainter, QToolButton, QVBoxLayout, QWidget,
)

import theme

GRADIENT = ((0., '#4f8cff'), (.55, '#9b6cff'), (1., '#ff6fae'))
SHORT = Qt.ItemDataRole.UserRole + 1          # the short name a closed list shows


def gradient(rect):
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for at, colour in GRADIENT:
        g.setColorAt(at, QColor(colour))
    return g


def style():
    c = theme.colors()
    sweep = 'qlineargradient(x1:0,y1:0,x2:1,y2:1,' + ','.join(f'stop:{a} {k}' for a, k in GRADIENT) + ')'
    return f'''
QFrame#composer {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 24px; }}
QFrame#composer QPlainTextEdit {{ background: transparent; border: 0px; font-size: 15px; padding: 2px; }}
QFrame#setupBar {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 16px; }}
QFrame#settingsPanel {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 16px; }}
QScrollArea#stream, QWidget#streamBody, QWidget#settingsBody {{ background: transparent; border: 0px; }}
QLabel#sectionName {{ font-size: 14px; font-weight: 600; padding-top: 8px; }}
QLabel#helloText {{ color: {c['muted']}; font-size: 15px; }}
QPushButton#idea {{ background: {c['raised']}; border: 1px solid transparent; border-radius: 16px; }}
QPushButton#idea:hover {{ background: {c['raised_hover']}; }}
QPushButton#idea QLabel {{ background: transparent; }}
QLabel#bubble {{ background: {c['raised']}; border-radius: 16px; padding: 10px 15px; font-size: 14px; }}
QLabel#failed {{ background: {c['raised']}; color: {c['bad']}; border-radius: 14px; padding: 12px 16px; }}
QLabel#small {{ color: {c['muted']}; font-size: 12px; }}
QPushButton#pill, QComboBox#pill, QSpinBox#pill {{ background: {c['input']}; color: {c['text']}; border: 1px solid transparent;
  border-radius: 15px; min-height: 28px; max-height: 28px; padding: 0px 12px; font-weight: 600; }}
QPushButton#pill:hover, QComboBox#pill:hover, QSpinBox#pill:hover {{ background: {c['raised_hover']}; }}
QPushButton#pill:checked {{ background: {c['selection']}; }}
QPushButton#pill:disabled {{ color: {c['dim']}; }}
QPushButton#segment {{ background: transparent; border: 0px; color: {c['muted']}; font-weight: 600; padding: 0px; min-height: 28px; }}
QPushButton#segment:checked {{ color: {c['text']}; }}
QPushButton#send {{ background: {sweep}; color: white; border: 0px; border-radius: 19px; padding: 0px; font-size: 18px; font-weight: 700; }}
QPushButton#send:disabled {{ background: {c['raised']}; color: {c['dim']}; }}
QLabel#dropHere {{ background: {c['overlay'] if len(c['overlay']) == 7 else c['window']}; color: {c['text']}; border: 2px dashed {c['accent']};
  border-radius: 20px; font-size: 17px; }}
'''


def star(rect):
    """OpenLab's four-point star."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    at = lambda a, b: QPointF(x + a / 512 * w, y + b / 512 * h)
    p = QPainterPath(at(256, 30))
    for c1, c2, end in (((280, 180), (332, 232), (482, 256)), ((332, 280), (280, 332), (256, 482)),
                        ((232, 332), (180, 280), (30, 256)), ((180, 232), (232, 180), (256, 30))):
        p.cubicTo(at(*c1), at(*c2), at(*end))
    p.closeSubpath()
    return p


class FlowLayout(QLayout):
    """Puts widgets side by side and starts a new line when the row is full."""

    def __init__(self, parent=None, gap=8):
        super().__init__(parent)
        self.items, self.gap = [], gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item): self.items.append(item)
    def count(self): return len(self.items)
    def itemAt(self, i): return self.items[i] if 0 <= i < len(self.items) else None
    def takeAt(self, i): return self.items.pop(i) if 0 <= i < len(self.items) else None
    def expandingDirections(self): return Qt.Orientation(0)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, width): return self.place(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.place(rect, True)

    def sizeHint(self):
        shown = [i.sizeHint() for i in self.items if not i.isEmpty()]
        return QSize(sum(s.width() + self.gap for s in shown), max((s.height() for s in shown), default=0))

    def minimumSize(self):
        size = QSize()
        for item in self.items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        return size

    def place(self, rect, move):
        lines, x = [[]], 0
        for item in self.items:
            if item.isEmpty():
                continue
            size = item.sizeHint(); size.setWidth(min(size.width(), max(1, rect.width())))
            if lines[-1] and x + size.width() > rect.width():
                lines.append([]); x = 0
            lines[-1].append((item, x, size)); x += size.width() + self.gap
        y = 0
        for line in lines:
            tall = max((size.height() for _, _, size in line), default=0)
            for item, x, size in line if move else ():
                item.setGeometry(QRect(QPoint(rect.x() + x, rect.y() + y + (tall - size.height()) // 2), size))
            y += tall + self.gap
        return max(0, y - self.gap)


class PillCombo(QComboBox):
    """A rounded list: closed it shows the short name, open it shows the whole line."""

    def __init__(self, width=230):
        super().__init__()
        self.setObjectName('pill')
        self.most = width
        self.currentIndexChanged.connect(lambda i: self.updateGeometry())

    def short(self):
        return self.currentData(SHORT) or self.currentText()

    def sizeHint(self):
        self.ensurePolished()
        return QSize(min(self.most, self.fontMetrics().horizontalAdvance(self.short()) + 52), 30)

    def minimumSizeHint(self):
        return QSize(90, 30)

    def showPopup(self):
        widest = max((self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        self.view().setMinimumWidth(max(self.width(), widest + 48))
        super().showPopup()

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox(); self.initStyleOption(option)
        option.currentText = self.fontMetrics().elidedText(self.short(), Qt.TextElideMode.ElideRight, self.width() - 46)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


class Segments(QWidget):
    """OpenLab's Create / Remix / Edit switch, with the mark that slides to your choice."""

    def __init__(self, names, width=74):
        super().__init__()
        self.step, self.at, self.buttons = width, 0., {}
        self.setFixedSize(width * len(names) + 6, 34)
        for i, (key, text, tip) in enumerate(names):
            b = QPushButton(text, self); b.setObjectName('segment'); b.setCheckable(True)
            b.setAutoDefault(False); b.setToolTip(tip); b.setGeometry(3 + i * width, 3, width, 28)
            self.buttons[key] = b
        self.motion = QVariantAnimation(self); self.motion.setDuration(240)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._move)

    def _move(self, value):
        self.at = float(value); self.update()

    def choose(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        target = float(list(self.buttons).index(key))
        self.motion.stop()
        if self.isVisible():
            self.motion.setStartValue(self.at); self.motion.setEndValue(target); self.motion.start()
        else:
            self._move(target)

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c['input'])); p.drawRoundedRect(QRectF(self.rect()), 17, 17)
        p.setBrush(QColor(c['border_strong'])); p.drawRoundedRect(QRectF(3 + self.at * self.step, 3, self.step, 28), 14, 14)


class Logo(QWidget):
    def __init__(self, size=52):
        super().__init__(); self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()); p.fillPath(star(r), gradient(r))


class HelloTitle(QWidget):
    """"Hello." in OpenLab's colours, then the question."""
    def __init__(self):
        super().__init__()
        self.words = ('Hello.', ' What shall we make?')
        self.setFixedHeight(54)
        self.setAccessibleName(''.join(self.words))

    def paintEvent(self, event):
        # Set here: the app's style sheet would replace a font given to the widget.
        p = QPainter(self); font = QFont(self.font()); font.setPixelSize(36); font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        while font.pixelSize() > 18 and p.fontMetrics().horizontalAdvance(''.join(self.words)) > self.width():
            font.setPixelSize(font.pixelSize() - 2); p.setFont(font)
        first = p.fontMetrics().horizontalAdvance(self.words[0])
        pen = QPen(); pen.setBrush(gradient(QRectF(0, 0, first, 54))); p.setPen(pen)
        p.drawText(QRectF(0, 0, first + 4, 54), Qt.AlignmentFlag.AlignVCenter, self.words[0])
        p.setPen(QColor(theme.colors()['text']))
        p.drawText(QRectF(first, 0, self.width() - first, 54), Qt.AlignmentFlag.AlignVCenter, self.words[1])


class Hello(QWidget):
    idea_chosen = Signal(str)

    def __init__(self, ideas):
        super().__init__()
        box = QVBoxLayout(self); box.setContentsMargins(0, 20, 0, 20); box.setSpacing(12)
        box.addStretch(1); box.addWidget(Logo()); box.addWidget(HelloTitle())
        text = QLabel('Everything runs on this PC. Describe a picture, or add one to remix or edit it.')
        text.setObjectName('helloText'); text.setWordWrap(True); box.addWidget(text); box.addSpacing(10)
        self.grid = QGridLayout(); self.grid.setSpacing(10); box.addLayout(self.grid); box.addStretch(2)
        self.cards = []
        for idea in ideas:
            card = QPushButton(); card.setObjectName('idea'); card.setMinimumHeight(104); card.setAutoDefault(False)
            card.setAccessibleName(idea)
            card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            words = QLabel(idea); words.setWordWrap(True); words.setAlignment(Qt.AlignmentFlag.AlignTop)
            words.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            inner = QVBoxLayout(card); inner.setContentsMargins(14, 12, 14, 12); inner.addWidget(words)
            card.clicked.connect(lambda checked=False, t=idea: self.idea_chosen.emit(t))
            self.cards.append(card)
        self.columns = 0; self.arrange()

    def arrange(self):
        columns = 4 if self.width() >= 680 else 2
        if columns != self.columns:
            self.columns = columns
            for i, card in enumerate(self.cards):
                self.grid.addWidget(card, i // columns, i % columns)
            for i in range(4):
                self.grid.setColumnStretch(i, 1 if i < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event); self.arrange()


class Picture(QWidget):
    """One result: waiting, being drawn (the light sweeps, the star turns), or the picture."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.image = QPixmap(); self.scaled = QPixmap(); self.state = 'queued'
        self.text, self.percent, self.started = 'Waiting', -1, time.monotonic()
        self.shown = 1.
        self.reveal = QVariantAnimation(self); self.reveal.setDuration(600)
        self.reveal.setStartValue(0.); self.reveal.setEndValue(1.)
        self.reveal.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.reveal.valueChanged.connect(self._reveal)
        self.fit(520, 420)

    def _reveal(self, value):
        self.shown = float(value); self.update()

    def pixmap(self):
        return self.image

    def finish(self, path, animate=True):
        self.image = QPixmap(str(path)); self.state = 'done'
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Click to open it full size')
        self.fit(*self.room)
        if animate and self.isVisible():
            self.shown = 0.; self.reveal.start()

    def fit(self, width, height):
        """The most room there is; the picture keeps its shape."""
        self.room = (width, height)
        if self.state != 'done' or self.image.isNull():
            self.setFixedSize(max(200, min(520, width)), 300); return
        size = self.image.size().scaled(QSize(max(120, min(620, width)), max(200, height)),
                                        Qt.AspectRatioMode.KeepAspectRatio)
        if size == self.size() and not self.scaled.isNull():
            return
        ratio = self.devicePixelRatioF()
        self.scaled = self.image.scaled(size * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
        self.scaled.setDevicePixelRatio(ratio)
        self.setFixedSize(size)

    def mouseReleaseEvent(self, event):
        if self.state == 'done' and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); r = QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath(); shape.addRoundedRect(r, 16, 16)
        p.setClipPath(shape)
        if self.state == 'done':
            p.setOpacity(self.shown)
            if self.scaled.isNull():
                p.fillRect(r, QColor(c['panel'])); p.setPen(QColor(c['muted']))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, 'This picture was moved or deleted.')
            else:
                p.drawPixmap(0, 0, self.scaled)
            return
        p.fillRect(r, QColor(c['raised']))
        now = time.monotonic(); W, H = r.width(), r.height()
        if self.state == 'running':
            x = -W * .6 + (now * .55 % 1.) * W * 2.2
            light = QLinearGradient(QPointF(x, 0), QPointF(x + W * .5, H * .3))
            for at, alpha in ((0, 0), (.5, 60), (1, 0)):
                light.setColorAt(at, QColor(139, 108, 255, alpha))
            p.fillRect(r, light)
        icon = QRectF(18, H - 40, 20, 20)
        p.save(); p.translate(icon.center())
        if self.state == 'running':
            p.rotate(now * 150 % 360)
        turned = QRectF(-10, -10, 20, 20); p.fillPath(star(turned), gradient(turned)); p.restore()
        p.setPen(QColor(c['text']))
        line = self.text
        if self.state == 'running':
            line += f'   {int(now - self.started)} s'
        p.drawText(QRectF(48, H - 44, W - 64, 28), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, int(W - 64)))
        if self.state == 'running' and self.percent >= 0:
            bar = QRectF(0, H - 4, W * min(100, self.percent) / 100, 4)
            p.fillRect(bar, gradient(QRectF(0, 0, W, 4)))


def thumbnail(path, size):
    """A small rounded picture; big files are read at a small size, so the window stays quick."""
    label = QLabel(); label.setFixedSize(size, size); label.setToolTip(Path(path).name)
    reader = QImageReader(str(path)); reader.setAutoTransform(True)
    full = reader.size()
    if full.isValid():
        reader.setScaledSize(full.scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
    source = QPixmap.fromImage(reader.read())
    if source.isNull():
        source = QPixmap(str(path))              # drawings (SVG) have no size to read first
    if source.isNull():
        label.setText('?'); label.setAlignment(Qt.AlignmentFlag.AlignCenter); return label
    out = QPixmap(size * 2, size * 2); out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath(); clip.addRoundedRect(QRectF(0, 0, size * 2, size * 2), 22, 22); p.setClipPath(clip)
    fit = source.scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)
    p.drawPixmap(size - fit.width() // 2, size - fit.height() // 2, fit); p.end()
    out.setDevicePixelRatio(2); label.setPixmap(out)
    return label


class Turn(QWidget):
    """What you asked (on the right) and what came of it (below it)."""
    action = Signal(str, object)            # use, keep, again, save, folder, open, stop

    def __init__(self, request, words, about, use_text):
        super().__init__()
        self.request, self.state = request, 'queued'
        self.path = self.kept = None
        self.seconds = 0.
        box = QVBoxLayout(self); box.setContentsMargins(0, 14, 0, 14); box.setSpacing(8)
        if request['images']:
            row = QHBoxLayout(); row.setSpacing(8); row.addStretch(1)
            for path in request['images']:
                row.addWidget(thumbnail(path, 88))
            box.addLayout(row)
        if words:
            row = QHBoxLayout(); row.addStretch(1)
            self.bubble = QLabel(words); self.bubble.setObjectName('bubble'); self.bubble.setWordWrap(True)
            self.bubble.setTextFormat(Qt.TextFormat.PlainText)
            self.bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.addWidget(self.bubble); box.addLayout(row)
        else:
            self.bubble = None
        meta = QLabel(about); meta.setObjectName('small'); meta.setAlignment(Qt.AlignmentFlag.AlignRight)
        box.addWidget(meta)
        self.picture = Picture(); self.picture.clicked.connect(lambda: self.action.emit('open', self))
        box.addWidget(self.picture)
        self.problem = QLabel(); self.problem.setObjectName('failed'); self.problem.setWordWrap(True)
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.problem)
        self.meta = QLabel(); self.meta.setObjectName('small')
        self.meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.meta)
        holder = QWidget(); flow = FlowLayout(holder, 6)
        self.use_button = self._button(flow, use_text, 'use', 'Put this picture in your project and close this window.')
        self.use_button.setObjectName('primary')
        self.keep_button = self._button(flow, 'Keep editing', 'keep', 'Change this result further: it becomes the picture of the next edit.')
        self.again_button = self._button(flow, 'Again', 'again', 'The same request once more, with a new seed.')
        self.save_button = self._button(flow, 'Save image…', 'save', 'Save a copy where you want.')
        self.folder_button = self._button(flow, 'Show in folder', 'folder', 'Every picture you create is kept in your Library → Images.')
        self.stop_button = self._button(flow, 'Stop', 'stop', 'Stop this one.')
        box.addWidget(holder)
        self.show_state()

    def _button(self, flow, text, what, tip):
        b = QPushButton(text); b.setObjectName('subtle'); b.setAutoDefault(False); b.setToolTip(tip)
        b.clicked.connect(lambda checked=False: self.action.emit(what, self))
        flow.addWidget(b)
        return b

    def show_state(self):
        done, live = self.state == 'done', self.state in ('queued', 'running')
        self.picture.setVisible(done or live); self.problem.setVisible(self.state == 'error')
        self.meta.setVisible(done); self.stop_button.setVisible(live)
        for b in (self.use_button, self.keep_button, self.save_button):
            b.setVisible(done)
        self.again_button.setVisible(not live)
        self.folder_button.setVisible(done and bool(self.kept))

    def start(self):
        self.state = self.picture.state = 'running'
        self.picture.started = time.monotonic(); self.picture.text = 'Starting…'
        self.show_state()

    def progress(self, percent, text):
        self.picture.percent, self.picture.text = percent, text

    def finish(self, path, kept, animate=True):
        if self.state == 'running':
            self.seconds = time.monotonic() - self.picture.started
        self.path, self.kept, self.state = str(path), str(kept) if kept else None, 'done'
        self.picture.finish(self.path, animate)
        took = f'{self.seconds:.1f} s   ·   ' if self.seconds else ''
        self.meta.setText(f'{took}seed {self.request["seed"]}')
        self.show_state()

    def fail(self, message):
        self.state = 'error'; self.problem.setText(message); self.show_state()

    def fit(self, width, height):
        self.picture.fit(width, height)
        if self.bubble is not None:
            self.bubble.ensurePolished()
            words = self.bubble.text(); metrics = self.bubble.fontMetrics()
            longest = max(metrics.horizontalAdvance(line) for line in words.splitlines() or [''])
            self.bubble.setFixedWidth(max(60, min(int(width * .75), longest + 40)))
