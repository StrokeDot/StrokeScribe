"""HENRY II: small shared motions, so everything that opens, closes or changes page does it smoothly.

fade(widget)      call right before a change: the old look melts into the new one
unfold / fold     a strip that opens to its height, or closes and hides
frames / toward   60 frames a second for what a widget draws itself, and a value that glides to its goal
Nothing here changes state: with ON = False (the test harness) every change is simply immediate."""
from __future__ import annotations

import math

import time

from PySide6.QtCore import QCoreApplication, QEasingCurve, QEvent, QPoint, QRect, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QPainter, QRegion
from PySide6.QtWidgets import QWidget

from workspace_layout import SLIDE_MS, headless

ON = not headless()
FADE_MS = 170
FRAME_MS = 15                                 # 60 frames a second, the owner's standard: just under Windows' own
                                              # tick of 15.6 ms, because 16 skips a frame now and then
ANY_HEIGHT = 16777215


class _Clock(QTimer):
    """Writes in the log how smooth a motion really was on this screen, so "it lags" can be looked up."""
    def __init__(self, owner, step, name, ms):
        super().__init__(owner)
        self.name, self.step, self.times = name, step, []
        self.setTimerType(Qt.TimerType.PreciseTimer); self.setInterval(ms); self.timeout.connect(self._tick)

    def _tick(self):
        self.times.append(time.perf_counter())
        if len(self.times) > 40000:
            del self.times[:20000]
        self.step()

    def start(self):
        self.times = []; super().start()

    def stop(self):
        super().stop()
        gaps = [b - a for a, b in zip(self.times, self.times[1:])]; self.times = []
        if self.name and len(gaps) > 10:
            import applog
            applog.info(f'Motion, {self.name}: {len(gaps) / sum(gaps):.0f} frames a second, slowest {max(gaps) * 1000:.0f} ms, '
                        f'{sum(g > .034 for g in gaps)} of {len(gaps)} late (over 34 ms)')


def frames(owner, step, name='', ms=FRAME_MS):
    """A clock that calls step 60 times a second (or more often: ms) while it is started; name: for the log."""
    return _Clock(owner, step, name, ms)


def settle():
    """Put everything in its new place at once: a size that changes is then drawn once, never half moved."""
    QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)


def toward(value, goal, seconds, pace):
    """Glide to a goal that may move meanwhile, equally fast at any frame rate; pace: seconds for 63% of the way."""
    return goal + (value - goal) * math.exp(-max(0., seconds) / pace)


def ease(share):
    share = min(1., max(0., share))
    return share * share * (3. - 2. * share)


class _Fade(QWidget):
    def __init__(self, widget, picture, keep):
        super().__init__(widget)
        self.picture, self.left = picture, 1.
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(widget.rect())
        area = QRegion(self.rect())
        for part in keep:                     # these have a motion of their own
            area -= QRegion(QRect(part.mapTo(widget, QPoint(0, 0)), part.size()))
        self.setMask(area)
        self.motion = QVariantAnimation(self); self.motion.setDuration(FADE_MS)
        self.motion.setStartValue(1.); self.motion.setEndValue(0.)
        self.motion.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.motion.valueChanged.connect(self._step); self.motion.finished.connect(self.end)
        self.show(); self.raise_(); self.motion.start()

    def _step(self, value):
        self.left = float(value); self.update()

    def end(self):
        self.motion.stop(); self.hide(); self.deleteLater()
        if self.parent() is not None and getattr(self.parent(), '_smooth_fade', None) is self:
            self.parent()._smooth_fade = None

    def paintEvent(self, event):
        p = QPainter(self); p.setOpacity(self.left); p.drawPixmap(0, 0, self.picture)


def fade(widget, keep=()):
    if not ON or not widget.isVisible() or widget.width() < 2 or widget.height() < 2:
        return None
    window = widget.window()                  # from the window, so its background is in the picture
    picture = window.grab(QRect(widget.mapTo(window, QPoint(0, 0)), widget.size()))
    old = getattr(widget, '_smooth_fade', None)
    if old is not None:
        old.end()
    widget._smooth_fade = _Fade(widget, picture, [k for k in keep if k.isVisible()])
    return widget._smooth_fade


def _strip(widget, start, end, done):
    old = getattr(widget, '_smooth_strip', None)
    if old is not None:
        old.stop()
    motion = widget._smooth_strip = QVariantAnimation(widget); motion.setDuration(SLIDE_MS)
    motion.setStartValue(float(start)); motion.setEndValue(float(end))
    motion.setEasingCurve(QEasingCurve.Type.InOutCubic)

    def step(value):
        widget.setMaximumHeight(round(value)); settle()
    motion.valueChanged.connect(step)

    def finish():
        widget._smooth_strip = None
        done()
    motion.finished.connect(finish)
    motion.start()


def unfold(widget):
    running = getattr(widget, '_smooth_strip', None)
    if not ON or not widget.parentWidget() or not widget.parentWidget().isVisible():
        widget.setMaximumHeight(ANY_HEIGHT); widget.show(); return
    if not widget.isHidden() and running is None:
        return                                # already open
    start = 0 if widget.isHidden() else widget.height()
    widget.setMaximumHeight(start); widget.show()
    width = min(widget.parentWidget().width(), widget.maximumWidth())
    full = max(widget.sizeHint().height(), widget.layout().heightForWidth(width) if widget.layout() else
               widget.heightForWidth(width))
    _strip(widget, start, full, lambda: widget.setMaximumHeight(ANY_HEIGHT))


def fold(widget):
    if widget.isHidden():
        return
    if not ON or not widget.isVisible():
        widget.hide(); widget.setMaximumHeight(ANY_HEIGHT); return

    def done():
        widget.hide(); widget.setMaximumHeight(ANY_HEIGHT)
    _strip(widget, widget.height(), 0, done)
