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
    QComboBox, QHBoxLayout, QLabel, QLayout, QPushButton, QStyle,
    QStyleOptionComboBox, QStylePainter, QVBoxLayout, QWidget,
)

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
    """Why a picture did not start: what it needs against what is free, live. It opens smoothly, its sign
    beats three times, and it turns green when there is room. What to close is up to the owner."""
    TALL = 136

    def __init__(self):
        super().__init__()
        self.name, self.need, self.gpu, self.ram = '', 1., 0., 0.
        self.verdict, self.live = 'no', False
        self.shown = self.beat = self.level = self.green = 0.
        self.setMaximumWidth(760); self.setFixedHeight(0); self.hide()

        def motion(ms, curve, step):
            m = QVariantAnimation(self); m.setDuration(ms); m.setEasingCurve(curve)
            m.valueChanged.connect(step); return m
        self.opening = motion(320, QEasingCurve.Type.InOutCubic, self._open)
        self.beating = motion(2100, QEasingCurve.Type.Linear, lambda v: self._set('beat', v))
        self.filling = motion(500, QEasingCurve.Type.OutCubic, lambda v: self._set('level', v))
        self.greening = motion(400, QEasingCurve.Type.InOutCubic, lambda v: self._set('green', v))
        self.opening.finished.connect(lambda: self._run(self.beating, 0., 3.))

    def _set(self, name, value):
        setattr(self, name, float(value)); self.update()

    def _open(self, value):
        self.shown = float(value); self.setFixedHeight(round(self.TALL * self.shown)); self.update()

    @staticmethod
    def _run(m, start, end):
        m.stop(); m.setStartValue(float(start)); m.setEndValue(float(end)); m.start()

    def appear(self, name):
        self.name, self.live = name, True
        self.show(); self._run(self.opening, 0., 1.)

    def fits(self):
        return self.verdict != 'no'

    def set_reading(self, need, gpu, ram, verdict):
        """What it needs in all and what is free now, in GB; verdict as in ai_resources.judge."""
        before = self.gpu + self.ram
        changed = (verdict != 'no') != self.fits()
        self.need, self.gpu, self.ram, self.verdict = need, gpu, ram, verdict
        if abs(gpu + ram - before) >= .05:
            self._run(self.filling, self.level, gpu + ram)
        if changed:
            self._run(self.greening, self.green, 1. if self.fits() else 0.)
        self.setAccessibleName(' '.join(self.words())); self.update()

    def words(self):
        if self.verdict == 'no':
            return (f'Not enough free memory for {self.name}',
                    'Not started, to protect your PC. Close a program to make room, or use a smaller model.')
        return (f'There is room for {self.name} now',
                'Press Again to make it.' + (' Part of it runs in normal memory: slower.' if self.verdict == 'slow' else ''))

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.shown)
        p.translate(0, (self.shown - 1.) * 14)
        amber, good = QColor(c['hold']), QColor(c['good'])
        mix = lambda a, b: round(a + (b - a) * self.green)
        tone = QColor(mix(amber.red(), good.red()), mix(amber.green(), good.green()), mix(amber.blue(), good.blue()))
        box = QRectF(1, 1, self.width() - 2, self.TALL - 2)
        edge = QColor(tone); edge.setAlpha(150)
        p.setPen(QPen(edge, 1.2)); p.setBrush(QColor(c['raised'])); p.drawRoundedRect(box, 14, 14)
        # The sign: a triangle that beats, or a tick when there is room.
        swell = abs(math.sin(self.beat * math.pi)) if self.beat < 3. else 0.
        p.save(); p.translate(38, 40)
        if swell and not self.fits():
            halo = QColor(tone); halo.setAlpha(round(60 * swell))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(halo); p.drawEllipse(QPointF(0, 0), 17 + 7 * swell, 17 + 7 * swell)
        p.scale(1. + .08 * swell, 1. + .08 * swell)
        sign = QPainterPath()
        if self.fits():
            sign.addEllipse(QPointF(0, 0), 14, 14)
        else:
            sign.moveTo(0, -14); sign.lineTo(15, 12); sign.lineTo(-15, 12); sign.closeSubpath()
        join = Qt.PenJoinStyle.RoundJoin
        p.setPen(QPen(tone, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, join)); p.setBrush(tone); p.drawPath(sign)
        p.setPen(QPen(QColor(c['raised']), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, join))
        if self.fits():
            p.drawPolyline([QPointF(-6, 0), QPointF(-2, 5), QPointF(7, -5)])
        else:
            p.drawLine(QPointF(0, -5), QPointF(0, 3)); p.drawPoint(QPointF(0, 8.5))
        p.restore()
        left, wide = 72., self.width() - 72. - 20.

        def say(text, y, tall, pixels, colour, bold=False, flags=Qt.AlignmentFlag.AlignLeft):
            font = QFont(self.font()); font.setPixelSize(pixels)
            font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
            p.setFont(font); p.setPen(QColor(colour))
            p.drawText(QRectF(left, y, wide, tall), flags | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, text)
        title, body = self.words()
        say(title, 14, 22, 15, c['text'], True)
        say(body, 37, 36, 13, c['muted'])
        # One bar: what is free now, and a mark where it has to reach.
        track = QRectF(left, 84, wide, 10); full = max(self.need * 1.2, self.gpu + self.ram, .1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(c['border_strong'])); p.drawRoundedRect(track, 5, 5)
        fill = QRectF(track); fill.setWidth(max(10., track.width() * min(1., self.level / full)))
        p.setBrush(tone); p.drawRoundedRect(fill, 5, 5)
        at = track.left() + track.width() * min(1., self.need / full)
        p.setPen(QPen(QColor(c['text']), 2)); p.drawLine(QPointF(at, 79), QPointF(at, 99))
        say(f'Free now: {self.level:.0f} GB ({self.gpu:.0f} graphics, {self.ram:.0f} normal)', 104, 20, 12, c['text'])
        say(f'Needs {self.need:.0f} GB', 104, 20, 12, c['muted'], flags=Qt.AlignmentFlag.AlignRight)


class MemoryMeter(QWidget):
    """How full the graphics card's memory, or the normal memory, is: live. Red with what is left under 10%."""

    def __init__(self, name='Graphics memory (VRAM)'):
        super().__init__()
        self.name = name
        self.used = self.total = self.bar = 0.
        self.setFixedHeight(44)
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
        if self.tight():
            return f'only {self.total - self.used:.1f} of {self.total:.0f} GB left'
        return f'{self.used:.1f} of {self.total:.0f} GB used'

    def set_reading(self, used, total):
        if (round(used, 1), total) == (round(self.used, 1), self.total):
            return
        self.used, self.total = used, total
        self.setAccessibleName(f'{self.name}: {self.words()}')
        self.motion.stop(); self.motion.setStartValue(self.bar); self.motion.setEndValue(used / total)
        self.motion.start(); self.update()

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        line = QRectF(0, 0, self.width(), 24)
        p.setPen(QColor(c['text'])); p.drawText(line, Qt.AlignmentFlag.AlignVCenter, self.name)
        if self.tight():
            p.setPen(QColor(c['bad']))
        p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   self.words())
        track = QRectF(0, 29, self.width(), 8); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c['border_strong'])); p.drawRoundedRect(track, 4, 4)
        if self.total:
            full = QRectF(track); full.setWidth(max(8., track.width() * min(1., self.bar)))
            p.setBrush(QColor(c['bad']) if self.tight() else gradient(track)); p.drawRoundedRect(full, 4, 4)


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
        self.note = ''                        # beside the seconds: the graphics memory in use
        self.scaled_for = QSize()
        self.reveal = QVariantAnimation(self); self.reveal.setDuration(700)
        self.reveal.setStartValue(0.); self.reveal.setEndValue(1.)
        self.reveal.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.reveal.valueChanged.connect(self._reveal)
        self.fit(620, 420)

    def _reveal(self, value):
        self.shown = float(value); self.update()

    def pixmap(self):
        return self.image

    def finish(self, path, animate=True):
        self.image = QPixmap(str(path)); self.state = 'done'
        if not self.image.isNull():
            self.shape = self.image.size()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Click to open it full size')
        self.fit(*self.room)
        if animate and self.isVisible():
            self.shown = 0.; self.reveal.start()

    def fit(self, width, height, quick=False):
        """The most room there is; every state has the picture's own shape, so nothing jumps.
        quick: a panel is sliding, so stretch what is there and make it sharp at the end."""
        self.room = (width, height)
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

    def paintEvent(self, event):
        c = theme.colors(); p = QPainter(self); r = QRectF(self.rect())
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        middle = r.center()
        if self.state == 'empty':
            pen = QPen(QColor(c['border_strong']), 1.5, Qt.PenStyle.DashLine); pen.setDashPattern([5, 5])
            p.setPen(pen); p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 16, 16)
            self._lines(p, middle.y() - (22 if self.hint else 12),
                        [('Your picture will appear here', c['muted'], 15, False)]
                        + ([(self.hint, c['dim'], 13, False)] if self.hint else []))
            return
        shape = QPainterPath(); shape.addRoundedRect(r, 16, 16); p.setClipPath(shape)
        now = time.monotonic()
        if self.state == 'done' and self.shown >= 1.:
            self._done(p, r, c); return
        busy = self.state != 'queued'
        p.drawImage(r, moving_colours(now * 1.3 if busy else 0., QColor(c['raised']), .75 if busy else .12))
        if self.state == 'done':                     # the colours melt into the picture
            p.setOpacity(self.shown); self._done(p, r, c); return
        # A calm disc keeps the ring and the words readable on the colours.
        shade = QRadialGradient(middle, max(r.width(), r.height()) * .42)
        dark = QColor(c['window'])
        for at, alpha in ((0, 215), (.45, 160), (1, 0)):
            dark.setAlpha(alpha); shade.setColorAt(at, dark)
        p.fillRect(r, shade)
        disc = QRectF(middle.x() - 38, middle.y() - 74, 76, 76)
        if busy:
            self.ring += (max(0, min(100, self.percent)) - self.ring) * .12
            track = QColor(c['text']); track.setAlpha(45)
            p.setPen(QPen(track, 4)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(disc)
            pen = QPen(); pen.setBrush(gradient(disc)); pen.setWidthF(4); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            if self.percent >= 0:                    # how far it is
                p.drawArc(disc, 90 * 16, -round(self.ring * 3.6 * 16))
            else:                                    # loading: no number yet, so it goes round
                p.drawArc(disc, -round(now * 260 % 360 * 16), 90 * 16)
        size = 34 * (1. + (.09 * math.sin(now * 3.2) if busy else 0.))
        p.save(); p.translate(disc.center())
        if busy:
            p.rotate(now * 60 % 360)
        turned = QRectF(-size / 2, -size / 2, size, size); p.fillPath(star(turned), gradient(turned)); p.restore()
        lines = [(self.text, c['text'], 15, True)]
        if busy:
            lines.append((f'{int(now - self.started)} s' + self.note, c['muted'], 13, False))
        self._lines(p, disc.bottom() + 14, lines)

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
        self.picture.setVisible(done or live); self.problem.setVisible(self.state == 'error' and self.lack is None)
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

    def finish(self, path, kept, animate=True):
        if self.state == 'running':
            self.seconds = time.monotonic() - self.picture.started
        self.path, self.kept, self.state = str(path), str(kept) if kept else None, 'done'
        self.picture.finish(self.path, animate)
        took = f'{self.seconds:.1f} s   ·   ' if self.seconds else ''
        if self.peak:
            took += f'{self.peak:.1f} GB peak VRAM   ·   '
        self.meta.setText(f'{took}seed {self.request["seed"]}')
        self.show_state()

    def fail(self, message):
        self.state = 'error'; self.problem.setText(message); self.show_state()
        if self.lack is not None and self.warning.isHidden():
            self.warning.appear(self.lack['name'])

    def fit(self, width, height, quick=False):
        self.picture.fit(width, height, quick)
        if self.bubble is not None:
            self.bubble.ensurePolished()
            words = self.bubble.text(); metrics = self.bubble.fontMetrics()
            longest = max(metrics.horizontalAdvance(line) for line in words.splitlines() or [''])
            self.bubble.setFixedWidth(max(60, min(int(width * .75), longest + 40)))
