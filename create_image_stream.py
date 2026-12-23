"""HENRY II (the owner: "recreate the UI from OpenLab here"): the parts of the Create Image window.

A stream of turns (what you asked, then the picture), the empty place where the picture will
appear, and the rounded pieces of the box you type in. create_image_dialog.py puts them together.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor, QFont, QImage, QImageIOHandler, QImageReader, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QStyle,
    QStyleOptionComboBox, QStylePainter, QVBoxLayout, QWidget,
)

import smooth
import theme
from ai_workflows import SIZES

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
QFrame#memoryStrip {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 14px; }}
QLabel#cardName {{ font-size: 13px; font-weight: 600; }}
QFrame#settingsPanel {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 16px; }}
QScrollArea#stream, QWidget#streamBody, QWidget#settingsBody {{ background: transparent; border: 0px; }}
QLabel#sectionName {{ font-size: 14px; font-weight: 600; padding-top: 8px; }}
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

    def __init__(self, parent=None, gap=8, centred=False):
        super().__init__(parent)
        self.items, self.gap, self.centred = [], gap, centred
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
            spare = rect.width() - (line[-1][1] + line[-1][2].width()) if line and self.centred else 0
            for item, x, size in line if move else ():
                item.setGeometry(QRect(QPoint(rect.x() + spare // 2 + x, rect.y() + y + (tall - size.height()) // 2), size))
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


class SlideBox(QWidget):
    """Shows a panel of a fixed width from its left edge, so the panel slides and never re-wraps."""

    def __init__(self, panel, width):
        super().__init__()
        self.panel, self.full = panel, width
        panel.setParent(self); self.setFixedWidth(0)

    def resizeEvent(self, event):
        self.panel.setGeometry(0, 0, self.full, self.height())


class MemoryWarning(QWidget):
    """Why a picture did not start: what it needs against what is free, live. The picture's own place folds
    into it, its sign beats three times, and it turns green when there is room. What to close is up to the
    owner. One clock draws everything; it rests when nothing moves."""
    TALL = 136
    OPEN, BEAT = .55, .8                      # seconds: folding into the card, one beat of the sign

    def __init__(self):
        super().__init__()
        self.name, self.need, self.gpu, self.ram = '', 1., 0., 0.
        self.verdict, self.live = 'no', False
        self.place, self.start = QPixmap(), QSize(0, 0)
        self.age = self.shown = self.level = self.green = 0.
        self.mark = 1.                        # the need, gliding
        self.said, self.before, self.swap = self.words(), None, 1.
        self.last = 0.
        self.setMaximumWidth(760); self.setFixedHeight(0); self.hide()
        self.clock = smooth.frames(self, self._step, 'memory warning', 8)      # it moves far: twice as fine

    def appear(self, name, place=None):
        """place: how the picture's place looked, to fold it into the card."""
        self.name, self.live = name, True
        self.place = place if place is not None else QPixmap()
        self.start = (self.place.size() / self.place.devicePixelRatio()) if not self.place.isNull() else QSize(0, 0)
        self.said = self.words(); self.before = None
        self.age = self.shown = self.level = 0.; self.mark = self.need
        self.setFixedHeight(self.start.height()); self.show(); self._wake()

    def _wake(self):
        if self.live and not self.clock.isActive():
            self.last = time.monotonic(); self.clock.start()

    def _step(self):
        now = time.monotonic(); self.advance(min(.1, now - self.last)); self.last = now

    def advance(self, seconds):
        self.age += seconds
        self.shown = smooth.ease(self.age / self.OPEN)
        tall = round(self.start.height() + (self.TALL - self.start.height()) * self.shown)
        if tall != self.height():
            self.setFixedHeight(tall); smooth.settle()
        if self.shown >= 1.:
            self.place = QPixmap()
        free = self.gpu + self.ram if self.age > self.OPEN * .6 else 0.
        self.level = smooth.toward(self.level, free, seconds, .22)
        self.mark = smooth.toward(self.mark, self.need, seconds, .22)
        self.green = smooth.toward(self.green, 1. if self.fits() else 0., seconds, .13)
        self.swap = min(1., self.swap + seconds / .3)
        if (self.age > self.OPEN + 3 * self.BEAT and self.swap >= 1. and abs(self.level - free) < .02
                and abs(self.mark - self.need) < .02 and abs(self.green - self.fits()) < .004):
            self.level, self.mark, self.green = free, self.need, float(self.fits())
            self.clock.stop()
        self.update()

    def fits(self):
        return self.verdict != 'no'

    def set_reading(self, need, gpu, ram, verdict):
        """What it needs in all and what is free now, in GB; verdict as in ai_resources.judge."""
        if (need, gpu, ram, verdict) == (self.need, self.gpu, self.ram, self.verdict):
            return
        self.need, self.gpu, self.ram, self.verdict = need, gpu, ram, verdict
        words = self.words()
        if words != self.said:                # the old words melt into the new ones
            self.before, self.said, self.swap = self.said, words, 0.
        self.setAccessibleName(' '.join(words)); self._wake(); self.update()

    def words(self):
        if self.verdict == 'no':
            return (f'Not enough free memory for {self.name}',
                    'Not started, to protect your PC. Close a program to make room, or use a smaller model.')
        return (f'There is room for {self.name} now',
                'Press Again to make it.' + (' Part of it runs in normal memory: slower.' if self.verdict == 'slow' else ''))

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        shown, folding = self.shown, not self.place.isNull()
        amber, good = QColor(c['hold']), QColor(c['good'])
        mix = lambda a, b: round(a + (b - a) * self.green)
        tone = QColor(mix(amber.red(), good.red()), mix(amber.green(), good.green()), mix(amber.blue(), good.blue()))
        wide = self.width() if not folding else self.start.width() + (self.width() - self.start.width()) * shown
        box = QRectF((self.width() - wide) / 2 + 1, 1, wide - 2, max(1., self.height() - 2.))
        edge = QColor(tone); edge.setAlpha(150)
        if not folding:
            p.setOpacity(shown)
        p.setPen(QPen(edge, 1.2)); p.setBrush(QColor(c['raised'])); p.drawRoundedRect(box, 14, 14)
        if folding:                           # the colours of the picture's place go out as it folds
            shape = QPainterPath(); shape.addRoundedRect(box, 14, 14)
            p.save(); p.setClipPath(shape); p.setOpacity(1. - smooth.ease(shown / .55))
            p.drawPixmap(QPointF((self.width() - self.start.width()) / 2, (self.height() - self.start.height()) / 2), self.place)
            p.restore()
        # The sign: a triangle that beats, or a tick when there is room. It starts where the star was.
        beat = (self.age - self.OPEN) / self.BEAT
        swell = math.sin(beat * math.pi) ** 2 * (1. - self.green) if 0. < beat < 3. else 0.
        home = QPointF(box.left() + 37, 40)
        from_ = QPointF(self.width() / 2, self.height() / 2 - 36) if folding else home
        p.save(); p.translate(from_ + (home - from_) * smooth.ease((shown - .12) / .5))
        there = smooth.ease(shown / .3)
        if swell > .001:
            halo = QColor(tone); halo.setAlphaF(.24 * swell)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(halo); p.drawEllipse(QPointF(0, 0), 17 + 7 * swell, 17 + 7 * swell)
        grow = 1. + .08 * swell + (.9 * (1. - shown) if folding else 0.)
        p.scale(grow, grow)
        join = Qt.PenJoinStyle.RoundJoin
        for fits, share in ((False, 1. - self.green), (True, self.green)):
            if share < .01:
                continue
            p.save(); p.setOpacity(there * share); p.scale(.7 + .3 * share, .7 + .3 * share)
            sign = QPainterPath()
            if fits:
                sign.addEllipse(QPointF(0, 0), 14, 14)
            else:
                sign.moveTo(0, -14); sign.lineTo(15, 12); sign.lineTo(-15, 12); sign.closeSubpath()
            p.setPen(QPen(tone, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, join)); p.setBrush(tone); p.drawPath(sign)
            p.setPen(QPen(QColor(c['raised']), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, join))
            if fits:
                p.drawPolyline([QPointF(-6, 0), QPointF(-2, 5), QPointF(7, -5)])
            else:
                p.drawLine(QPointF(0, -5), QPointF(0, 3)); p.drawPoint(QPointF(0, 8.5))
            p.restore()
        p.restore()
        left, wide = 72., self.width() - 72. - 20.

        def say(text, y, tall, pixels, colour, bold=False, flags=Qt.AlignmentFlag.AlignLeft):
            font = QFont(self.font()); font.setPixelSize(pixels)
            font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
            p.setFont(font); p.setPen(QColor(colour))
            p.drawText(QRectF(left, y, wide, tall), flags | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, text)
        # Then the words, the bar and the numbers, one after the other, each rising into its place.
        entering = lambda at: smooth.ease((shown - at) / (1. - at))

        def words(lines, share):
            for (text, y, tall, pixels, colour, bold), at in zip(
                    ((lines[0], 14, 22, 15, c['text'], True), (lines[1], 37, 36, 13, c['muted'], False)), (.6, .66)):
                p.setOpacity(entering(at) * share); say(text, y + 10 * (1. - entering(at)), tall, pixels, colour, bold)
        if self.before is not None and self.swap < 1.:
            words(self.before, 1. - smooth.ease(self.swap * 2.))
            words(self.said, smooth.ease(self.swap * 2. - 1.))
        else:
            words(self.said, 1.)
        # One bar: what is free now, and a mark where it has to reach.
        share = entering(.72); p.setOpacity(share); p.translate(0, 10 * (1. - share))
        track = QRectF(left, 84, wide, 10); full = max(self.mark * 1.2, self.level, .1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(c['border_strong'])); p.drawRoundedRect(track, 5, 5)
        fill = QRectF(track); fill.setWidth(max(10., track.width() * min(1., self.level / full)))
        p.setBrush(tone); p.drawRoundedRect(fill, 5, 5)
        at = track.left() + track.width() * min(1., self.mark / full)
        p.setPen(QPen(QColor(c['text']), 2)); p.drawLine(QPointF(at, 79), QPointF(at, 99))
        say(f'Free now: {self.level:.0f} GB ({self.gpu:.0f} graphics, {self.ram:.0f} normal)', 104, 20, 12, c['text'])
        say(f'Needs {self.need:.0f} GB', 104, 20, 12, c['muted'], flags=Qt.AlignmentFlag.AlignRight)


class MemoryMeter(QWidget):
    """How full the graphics card's memory, or the normal memory, is: live. Red with what is left under 10%."""

    def __init__(self, name='Graphics memory (VRAM)', short='graphics'):
        super().__init__()
        self.name, self.short = name, short
        self.used = self.total = self.bar = 0.
        self.setFixedHeight(26); self.setMinimumWidth(150); self.setMaximumWidth(260)
        self.setToolTip(f'{name} in use now, by all programs on this PC.')
        self.motion = QVariantAnimation(self); self.motion.setDuration(240)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic); self.motion.valueChanged.connect(self._move)

    def _move(self, value):
        self.bar = float(value); self.update()

    def tight(self):
        return self.total > 0 and self.used > .9 * self.total

    def words(self):
        if not self.total:
            return 'measuring…'
        text = f'{self.used:.1f} of {self.total:.0f} GB {self.short}'
        return text + (f', {self.total - self.used:.1f} left' if self.tight() else '')

    def set_reading(self, used, total):
        if (round(used, 1), total) == (round(self.used, 1), self.total):
            return
        self.used, self.total = used, total
        self.setAccessibleName(f'{self.name}: {self.words()}')
        self.motion.stop(); self.motion.setStartValue(self.bar); self.motion.setEndValue(used / total)
        self.motion.start(); self.update()

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0, 1, self.width(), 5); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c['border_strong'])); p.drawRoundedRect(track, 2.5, 2.5)
        if self.total:
            full = QRectF(track); full.setWidth(max(5., track.width() * min(1., self.bar)))
            p.setBrush(QColor(c['bad']) if self.tight() else gradient(track)); p.drawRoundedRect(full, 2.5, 2.5)
        font = QFont(self.font()); font.setPixelSize(12); p.setFont(font)
        p.setPen(QColor(c['bad'] if self.tight() else c['muted']))
        p.drawText(QRectF(0, 9, self.width(), 17), Qt.AlignmentFlag.AlignVCenter, self.words())


class MemoryStrip(QFrame):
    """MindLab's memory display, lying down: the card, both memories, and the model that is in them."""

    def __init__(self, card, unload_button):
        super().__init__()
        self.setObjectName('memoryStrip'); self.setMaximumWidth(1000); self.setFixedHeight(46)
        row = QHBoxLayout(self); row.setContentsMargins(16, 4, 8, 4); row.setSpacing(18)
        self.card = QLabel(card); self.card.setObjectName('cardName'); row.addWidget(self.card)
        self.vram = MemoryMeter(); row.addWidget(self.vram, 1)
        self.ram = MemoryMeter('Normal memory (RAM)', 'RAM'); row.addWidget(self.ram, 1)
        row.addStretch(0)
        self.model = QLabel(); self.model.setObjectName('small'); row.addWidget(self.model)
        row.addWidget(unload_button)
        self.show_model('', '')

    def show_model(self, name, note):
        text = f'{name}  ·  {note}' if name else 'No model loaded'
        if text != self.model.text():
            self.model.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)               # the bars stay, the words give way
        self.card.setVisible(self.width() >= 860); self.model.setVisible(self.width() >= 640)


def shape_of(path):
    """Width and height of a picture, as you see it (a photo turned on its side counts as turned)."""
    reader = QImageReader(str(path)); size = reader.size()
    if not size.isValid() or size.isEmpty():
        return QSize(1344, 768)
    if reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90:
        size.transpose()
    return size


# The moving colours are worked out for a few points and stretched, so they cost almost nothing.
_WAVE_X, _WAVE_Y = np.meshgrid(np.linspace(0., 1., 40), np.linspace(0., 1., 24))
_WAVE_COLOURS = np.array([[79, 140, 255], [155, 108, 255], [255, 111, 174]], float)


def moving_colours(seconds, back, strength):
    """Slow waves of OpenLab's three colours over the background colour."""
    x, y, t = _WAVE_X, _WAVE_Y, seconds
    waves = np.stack([np.sin(3.1 * x + 1.7 * y + .9 * t) + np.sin(4.3 * y - .7 * t + 1.),
                      np.sin(3.7 * y - 2.3 * x - .8 * t + 2.) + np.sin(3.3 * x + .6 * t),
                      np.sin(2.9 * x - 3.1 * y + .7 * t + 4.) + np.sin(2.1 * (x + y) - 1.1 * t)], -1)
    share = np.clip(waves / 2., 0., 1.) ** 1.6 * strength
    total = share.sum(-1, keepdims=True); share /= np.maximum(1., total)
    base = np.array([back.red(), back.green(), back.blue()], float)
    rgb = share @ _WAVE_COLOURS + (1. - share.sum(-1, keepdims=True)) * base
    data = np.ascontiguousarray(rgb.astype(np.uint8))
    return QImage(data.data, data.shape[1], data.shape[0], data.shape[1] * 3, QImage.Format.Format_RGB888).copy()


class Picture(QWidget):
    """The place of a picture: empty, waiting, being made (moving colours, a ring that fills), or done."""
    clicked = Signal()

    def __init__(self, state='queued', shape=None):
        super().__init__()
        self.image = QPixmap(); self.scaled = QPixmap(); self.state = state
        self.shape = shape or QSize(1344, 768)
        self.text, self.hint, self.percent, self.started = 'Waiting for the one before it', '', -1, time.monotonic()
        self.shown, self.ring = 1., 0.
        # Every value glides, so no state, step or word ever jumps.
        self.last = time.monotonic(); self.flow = self.turn = self.awake = self.known = 0.
        self.said, self.before, self.swap = self.text, '', 1.
        self.calm, self.calm_for = QPixmap(), None
        self.leaving = QPixmap()              # how it looked, while its place folds away
        self.note = ''                        # beside the seconds: the graphics memory in use
        self.scaled_for = QSize()
        self.clock = smooth.frames(self, self._step); self.since = 0.    # the reveal, and the fold
        self.fit(620, 420)

    def _step(self):
        age = time.monotonic() - self.since
        if not self.leaving.isNull():
            share = smooth.ease(age / .32)
            self.setFixedHeight(round(self.leaving.height() / self.leaving.devicePixelRatio() * (1. - share))); smooth.settle()
            if share >= 1.:
                self.clock.stop(); self.leaving = QPixmap(); self.hide()
        else:
            self.shown = smooth.ease(age / .7)
            if self.shown >= 1.:
                self.clock.stop()
        self.update()

    def fold(self):
        """Stopped: its place closes smoothly instead of being gone at once."""
        self.leaving = self.grab(); self.since = time.monotonic(); self.clock.start()

    def pixmap(self):
        return self.image

    def finish(self, path, animate=True, image=None):
        """image: the picture when it is already read, so the colours never stand still."""
        self.image = QPixmap(str(path)) if image is None or image.isNull() else QPixmap.fromImage(image)
        self.state = 'done'
        if not self.image.isNull():
            self.shape = self.image.size()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Click to open it full size')
        self.fit(*self.room)
        if animate and self.isVisible():
            self.shown = 0.; self.since = time.monotonic(); self.clock.start()

    def fit(self, width, height, quick=False):
        """The most room there is; every state has the picture's own shape, so nothing jumps.
        quick: a panel is sliding, so stretch what is there and make it sharp at the end."""
        self.room = (width, height)
        if not self.leaving.isNull():
            return
        size = self.shape.scaled(QSize(max(120, min(760, width)), max(200, height)),
                                 Qt.AspectRatioMode.KeepAspectRatio)
        if self.image.isNull():
            self.setFixedSize(size); self.update(); return
        if quick and not self.scaled.isNull():
            self.setFixedSize(size); return
        if size == self.scaled_for and size == self.size():
            return
        self.scaled_for = size
        ratio = self.devicePixelRatioF()
        self.scaled = self.image.scaled(size * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
        self.scaled.setDevicePixelRatio(ratio)
        self.setFixedSize(size)

    def mouseReleaseEvent(self, event):
        if self.state == 'done' and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def _lines(self, p, top, lines):
        """Centred lines of text: (words, colour, pixels, bold)."""
        for words, colour, pixels, bold in lines:
            font = QFont(self.font()); font.setPixelSize(pixels)
            font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
            p.setFont(font); p.setPen(QColor(colour))
            width = self.width() - 24
            p.drawText(QRectF(12, top, width, pixels * 1.6), Qt.AlignmentFlag.AlignCenter,
                       p.fontMetrics().elidedText(words, Qt.TextElideMode.ElideRight, width))
            top += pixels * 1.6

    def _glide(self):
        """Move everything on by the time since the last frame."""
        now = time.monotonic(); seconds = min(.1, now - self.last); self.last = now
        busy = self.state in ('running', 'done')
        self.awake = smooth.toward(self.awake, float(busy), seconds, .35)
        self.flow += 1.3 * seconds * self.awake
        self.turn += seconds * self.awake
        self.known = smooth.toward(self.known, float(self.percent >= 0 or self.state == 'done'), seconds, .25)
        goal = 100 if self.state == 'done' else max(0, min(100, self.percent))
        self.ring = smooth.toward(self.ring, goal, seconds, .12 if self.state == 'done' else .5)
        kind = lambda words: ''.join(ch for ch in words if not ch.isdigit())
        if self.text != self.said:
            if kind(self.text) != kind(self.said):          # other words, not just another number
                self.before, self.swap = self.said, 0.
            self.said = self.text
        self.swap = min(1., self.swap + seconds / .36)
        return now

    def _calm(self, r, c):
        """The soft shade that keeps the ring and the words readable, made once for each size."""
        ratio = self.devicePixelRatioF(); key = (self.width(), self.height(), ratio, c['window'])
        if key != self.calm_for:
            self.calm_for, self.calm = key, QPixmap(self.size() * ratio)
            self.calm.setDevicePixelRatio(ratio); self.calm.fill(Qt.GlobalColor.transparent)
            shade = QRadialGradient(r.center(), max(r.width(), r.height()) * .42); dark = QColor(c['window'])
            for at, alpha in ((0, 215), (.45, 160), (1, 0)):
                dark.setAlpha(alpha); shade.setColorAt(at, dark)
            p = QPainter(self.calm); p.fillRect(r, shade); p.end()
        return self.calm

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); r = QRectF(self.rect())
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        middle = r.center()
        if not self.leaving.isNull():
            tall = self.leaving.height() / self.leaving.devicePixelRatio()
            shape = QPainterPath(); shape.addRoundedRect(r, 16, 16); p.setClipPath(shape)
            p.setOpacity(r.height() / max(1., tall)); p.drawPixmap(QPointF(0, (r.height() - tall) / 2), self.leaving)
            return
        if self.state == 'empty':
            pen = QPen(QColor(c['border_strong']), 1.5, Qt.PenStyle.DashLine); pen.setDashPattern([5, 5])
            p.setPen(pen); p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 16, 16)
            self._lines(p, middle.y() - (22 if self.hint else 12),
                        [('Your picture will appear here', c['muted'], 15, False)]
                        + ([(self.hint, c['dim'], 13, False)] if self.hint else []))
            return
        shape = QPainterPath(); shape.addRoundedRect(r, 16, 16); p.setClipPath(shape)
        if self.state == 'done' and self.shown >= 1.:
            self._done(p, r, c); return
        now = self._glide()
        p.drawImage(r, moving_colours(self.flow, QColor(c['raised']), .12 + .63 * self.awake))
        front = 1.
        if self.state == 'done':                     # the ring and the words go out, the colours melt into the picture
            p.setOpacity(self.shown); self._done(p, r, c)
            front = 1. - smooth.ease(self.shown / .45)
            if front <= 0.:
                return
        p.setOpacity(front); p.drawPixmap(0, 0, self._calm(r, c))
        disc = QRectF(middle.x() - 38, middle.y() - 74, 76, 76)
        track = QColor(c['text']); track.setAlpha(45); p.setOpacity(front * self.awake)
        p.setPen(QPen(track, 4)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(disc)
        pen = QPen(); pen.setBrush(gradient(disc)); pen.setWidthF(4); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        if self.known > .01:                         # how far it is
            p.setOpacity(front * self.awake * self.known); self._arc(p, disc, 90., -self.ring * 3.6)
        if self.known < .99:                         # loading: no number yet, so it goes round
            p.setOpacity(front * self.awake * (1. - self.known)); self._arc(p, disc, -self.turn * 260 % 360, 90.)
        size = 34 * (1. + .09 * math.sin(self.turn * 3.2))
        p.setOpacity(front); p.save(); p.translate(disc.center()); p.rotate(self.turn * 60 % 360)
        turned = QRectF(-size / 2, -size / 2, size, size); p.fillPath(star(turned), gradient(turned)); p.restore()
        top = disc.bottom() + 14
        if self.swap < 1.:                           # the old words go, then the new ones come
            p.setOpacity(front * (1. - smooth.ease(self.swap * 2.))); self._lines(p, top, [(self.before, c['text'], 15, True)])
            p.setOpacity(front * smooth.ease(self.swap * 2. - 1.))
        self._lines(p, top, [(self.said, c['text'], 15, True)])
        if self.state != 'queued':
            p.setOpacity(front * self.awake)
            self._lines(p, top + 24, [(f'{int(now - self.started)} s' + self.note, c['muted'], 13, False)])

    @staticmethod
    def _arc(p, disc, start, span):
        """Part of a ring in fine steps (drawArc rounds to sixteenths of a degree and pulls at its ends)."""
        path = QPainterPath(); path.arcMoveTo(disc, start); path.arcTo(disc, start, span); p.drawPath(path)

    def _done(self, p, r, c):
        if self.scaled.isNull():
            p.fillRect(r, QColor(c['raised'])); p.setPen(QColor(c['muted']))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, 'This picture was moved or deleted.')
        else:
            p.drawPixmap(self.rect(), self.scaled, self.scaled.rect())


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
    action = Signal(str, object)            # use, keep, again, save, folder, open, stop, smaller

    def __init__(self, request, words, about, use_text):
        super().__init__()
        self.request, self.state = request, 'queued'
        self.path = self.kept = None
        self.smaller = None                  # a smaller model that fits, when this one did not
        self.seconds = self.peak = 0.        # peak: the most graphics memory in use meanwhile, in GB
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
        shape = shape_of(request['images'][0]) if request['images'] else QSize(*SIZES.get(request['size'], (1344, 768)))
        self.picture = Picture(shape=shape); self.picture.clicked.connect(lambda: self.action.emit('open', self))
        box.addWidget(self.picture, 0, Qt.AlignmentFlag.AlignHCenter)
        self.problem = QLabel(); self.problem.setObjectName('failed'); self.problem.setWordWrap(True)
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.problem)
        self.lack = None                     # what it needed, when there was not enough memory
        self.warning = MemoryWarning(); box.addWidget(self.warning)
        self.meta = QLabel(); self.meta.setObjectName('small')
        self.meta.setToolTip('Peak VRAM: the most graphics memory in use on this PC while it was made.'); self.meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.meta)
        holder = QWidget(); flow = FlowLayout(holder, 6, centred=True)
        self.use_button = self._button(flow, use_text, 'use', 'Put this picture in your project and close this window.')
        self.use_button.setObjectName('primary')
        self.keep_button = self._button(flow, 'Keep editing', 'keep', 'Change this result further: it becomes the picture of the next edit.')
        self.smaller_button = self._button(flow, '', 'smaller', 'Make this picture with a smaller model that fits in the memory that is free now.')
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
        self.picture.setVisible(done or live or not self.picture.leaving.isNull()); self.problem.setVisible(self.state == 'error' and self.lack is None)
        self.meta.setVisible(done); self.stop_button.setVisible(live)
        for b in (self.use_button, self.keep_button, self.save_button):
            b.setVisible(done)
        self.again_button.setVisible(not live)
        self.smaller_button.setVisible(self.state == 'error' and self.smaller is not None)
        if self.smaller is not None:
            self.smaller_button.setText('Use ' + self.smaller['name'])
        self.folder_button.setVisible(done and bool(self.kept))

    def start(self):
        self.state = self.picture.state = 'running'
        self.picture.started = time.monotonic(); self.picture.text = 'Starting…'
        self.show_state()

    def progress(self, percent, text):
        self.picture.percent, self.picture.text = percent, text

    def finish(self, path, kept, animate=True, image=None):
        if self.state == 'running':
            self.seconds = time.monotonic() - self.picture.started
        self.path, self.kept, self.state = str(path), str(kept) if kept else None, 'done'
        self.picture.finish(self.path, animate, image)
        took = f'{self.seconds:.1f} s   ·   ' if self.seconds else ''
        if self.peak:
            took += f'{self.peak:.1f} GB peak VRAM   ·   '
        self.meta.setText(f'{took}seed {self.request["seed"]}')
        self.show_state()

    def fail(self, message):
        seen = smooth.ON and self.picture.isVisible() and self.picture.leaving.isNull()
        self.state = 'error'; self.problem.setText(message)
        place = None
        if seen and self.lack is not None:   # its place folds into the warning
            place = self.picture.grab()
        elif seen:                           # its place closes, the reason opens
            self.picture.fold(); smooth.unfold(self.problem)
        self.show_state()
        if self.lack is not None and self.warning.isHidden():
            self.warning.appear(self.lack['name'], place)

    def fit(self, width, height, quick=False):
        self.picture.fit(width, height, quick)
        if self.bubble is not None:
            self.bubble.ensurePolished()
            words = self.bubble.text(); metrics = self.bubble.fontMetrics()
            longest = max(metrics.horizontalAdvance(line) for line in words.splitlines() or [''])
            self.bubble.setFixedWidth(max(60, min(int(width * .75), longest + 40)))
