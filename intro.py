"""Opening screen: handwriting runs in, its ink draws the pen of the logo, and a brush stroke signs under the name, and the ink spreads into the program.

Written by: HENRY II · Date: 2026-12-24
Recipe: AI RECORDS\\lessons\\liked-animations.md. One clock tells the story while the program
loads, the finished logo waits still while the window is built, then the screen opens onto it.
A click or a key skips the story; with Windows' animations off it only fades.
StrokeScribe and MotionCraft share the part from `class Intro` on; the drawing is each app's own.

Use:
    intro = Intro('NAME', logo_path, '#rrggbb'); intro.start()
    intro.wait(load)      # load() runs in the background while the story plays
    ... build and show the main window ...
    intro.finish()        # opens onto the main window
"""
import math
import sys
import threading
import time

from PySide6.QtCore import QEventLoop, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient, QRegion)
from PySide6.QtWidgets import QWidget

BACKGROUND = QColor('#0b0b0e')
TEXT = QColor('#f5f5f7')
STORY_MS = 2150          # the logo is drawn and the name rises
OPEN_MS = 760            # the screen opens onto the program
LONGEST_WAIT = 2.6       # never wait longer than this for the story itself
BAND = 480               # height of the strip in the middle where the story plays
STAGE = 640              # the story is drawn for a screen this high and grows with the real one


def part(t, a, b):
    """The slice a..b of the clock, as 0..1."""
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_open(t):
    """Starts gently and keeps moving until the end: for the opening itself."""
    return t * t * (3 - 2 * t)


def spring(t):
    """0 to 1 with a small overshoot."""
    return 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2


def tint(color, alpha):
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class Line:
    """A drawn line that can be shown from one share of its length to another."""
    def __init__(self, points):
        self.points = [QPointF(*q) for q in points]
        self.at = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            self.at.append(self.at[-1] + math.hypot(b.x() - a.x(), b.y() - a.y()))

    def point(self, share):
        want = share * self.at[-1]
        for i in range(1, len(self.at)):
            if self.at[i] >= want:
                k = (want - self.at[i - 1]) / max(1e-6, self.at[i] - self.at[i - 1])
                a, b = self.points[i - 1], self.points[i]
                return a + (b - a) * k
        return self.points[-1]

    def cut(self, start, end):
        if end <= start:
            return []
        low, high = start * self.at[-1], end * self.at[-1]
        return ([self.point(start)] + [q for q, d in zip(self.points, self.at) if low < d < high] + [self.point(end)])


def light(p, at, radius, color, strength):
    """A soft light that runs out like a bell curve, so it has no edge on the dark screen."""
    glow = QRadialGradient(at, radius)
    for i in range(9):
        k = i / 8
        glow.setColorAt(k, tint(color, strength * (math.exp(-4.5 * k * k) - math.exp(-4.5)) / (1 - math.exp(-4.5))))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(at, radius, radius)


def rising_name(p, name, font, cx, y, t, color):
    """The name comes up letter by letter, each with its own small delay."""
    metrics = QFontMetricsF(font)
    x = cx - metrics.horizontalAdvance(name) / 2
    p.setFont(font)
    for i, letter in enumerate(name):
        k = part(t, i / (len(name) + 6), (i + 6) / (len(name) + 6))
        if k > 0:
            p.setPen(tint(color, min(1.0, k * 1.6)))
            p.drawText(QPointF(x, y + 30 * (1 - ease_out(k))), letter)
        x += metrics.horizontalAdvance(letter)


# ---- StrokeScribe's drawing: one stroke of ink -------------------------------------------------
LOGO = 226                       # size of the logo on the screen
UNIT = LOGO / 390                # the logo's own drawing is measured in 390 parts
INK_LIGHT, INK_DEEP = QColor('#a58bff'), QColor('#5a45ea')


def _logo_lines():
    def at(*points):
        return [((x - 197) * UNIT, (y - 195) * UNIT) for x, y in points]
    nib = Line(at((76, 75), (251, 121), (275, 192), (200, 268), (127, 254), (76, 75)))
    band = Line(at((275, 192), (318, 238), (244, 314), (200, 268)))
    slit = Line(at((76, 75), (168, 165)))
    ring = Line(at(*[(192 + 28 * math.cos(a * math.pi / 30 - 2.36), 192 + 28 * math.sin(a * math.pi / 30 - 2.36))
                     for a in range(61)]))
    return nib, band, slit, ring


NIB, BAND_LINE, SLIT, RING = _logo_lines()
DROPS = [(0.35, 118, 5), (1.15, 150, 3.4), (2.0, 126, 4.2), (2.75, 160, 2.6), (3.6, 122, 3.6), (4.4, 148, 4.6), (5.3, 134, 3)]


def _entry(width):
    """Handwriting that runs in from the left and ends on the tip of the logo's nib."""
    tip = NIB.points[0]
    points = []
    for i in range(321):
        k = i / 320
        big = math.sin(math.pi * min(1.0, k / 0.86)) ** 0.8 if k < 0.86 else 0.0     # the loops grow and fade out
        turn = k * math.pi * 2 * 7
        x = -width / 2 - 60 + (tip.x() + width / 2 + 60) * k - 44 * big * math.sin(turn)
        y = tip.y() + 60 * (1 - k) ** 1.6 + 34 * big * math.cos(turn) - 6 * big
        points.append((x, y))
    return Line(points)


def _ink(p, points, width):
    if len(points) > 1:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_ink.brush, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF(points))


def story(p, intro, t, centre):
    """0..1: handwriting runs in, the same ink draws the nib, it snaps to full weight, the name rises."""
    if not hasattr(intro, 'entry') or intro.entry_for != intro.wide:
        intro.entry, intro.entry_for = _entry(intro.wide), intro.wide
    middle = QPointF(centre.x(), centre.y() - 58)
    snap = part(t, 0.60, 0.76)
    p.save()
    p.translate(middle)
    settle = 1.0 if snap <= 0 else 0.93 + 0.07 * spring(snap)
    if snap > 0:
        light(p, QPointF(0, 0), 190, intro.accent, 0.10 * min(1.0, snap * 2))
    p.scale(settle, settle)
    shade = QLinearGradient(-LOGO * 0.4, -LOGO * 0.4, LOGO * 0.35, LOGO * 0.4)
    shade.setColorAt(0, INK_LIGHT)
    shade.setColorAt(1, INK_DEEP)
    _ink.brush = shade
    full = 21 * UNIT
    weight = full * (0.52 + 0.48 * spring(snap) if snap > 0 else 0.52)
    # the handwriting: brush weight comes and goes, and its tail is pulled into the logo
    head, tail = ease_in_out(part(t, 0.0, 0.36)), ease_in_out(part(t, 0.14, 0.46))
    written = intro.entry.cut(tail, head)
    for i in range(0, len(written) - 1):
        k = i / max(1, len(written) - 1)
        thick = (0.35 + 0.65 * abs(math.sin(k * 9 + 0.6))) * full * 0.75 * min(1.0, k * 5 + 0.15)
        p.setPen(QPen(INK_LIGHT, max(1.2, thick), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(written[i], written[i + 1])
    nib = ease_in_out(part(t, 0.31, 0.51))
    band, slit, ring = ease_out(part(t, 0.46, 0.58)), ease_out(part(t, 0.48, 0.57)), ease_out(part(t, 0.53, 0.63))
    _ink(p, NIB.cut(0, nib), weight)
    _ink(p, BAND_LINE.cut(0, band), weight)
    _ink(p, SLIT.cut(0, slit), weight)
    _ink(p, RING.cut(0, ring), weight * 1.05)
    # the wet point of the pen
    if 0 < t < 0.60:
        wet = intro.entry.point(head) if nib <= 0 else NIB.point(nib) if nib < 1 else BAND_LINE.point(band)
        light(p, wet, 46, INK_LIGHT, 0.55 * (1 - part(t, 0.53, 0.60)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#efeaff'))
        p.drawEllipse(wet, 4.2, 4.2)
    # drops of ink fly off when it snaps
    fly = part(t, 0.62, 0.82)
    if 0 < fly < 1:
        p.setPen(Qt.PenStyle.NoPen)
        for angle, far, size in DROPS:
            reach = 60 + (far - 60) * ease_out(fly)
            p.setBrush(tint(INK_LIGHT, 1 - fly ** 2))
            p.drawEllipse(QPointF(math.cos(angle) * reach, math.sin(angle) * reach + 26 * fly * fly), size, size)
    p.restore()
    rising_name(p, intro.name, intro.font_, centre.x(), centre.y() + 74, part(t, 0.64, 0.88), TEXT)
    _underline(p, intro, part(t, 0.80, 1.0), centre)


def _underline(p, intro, t, centre):
    """The pen signs under the name: one brush stroke, heavy in its middle and thin where it leaves."""
    if t <= 0:
        return
    half = QFontMetricsF(intro.font_).horizontalAdvance(intro.name) / 2 + 4
    done = ease_in_out(t)
    top, low = [], []
    steps = 48
    for i in range(steps + 1):
        k = i / steps * done
        x = centre.x() - half + 2 * half * k
        y = centre.y() + 98 - 7 * math.sin(math.pi * k) - 5 * k
        weight = 0.5 + 4.6 * min(1.0, k * 7) ** 0.7 * (1 - k) ** 0.75 * (1 + 0.16 * math.sin(k * 11))
        top.append(QPointF(x, y - weight))
        low.append(QPointF(x, y + weight * 0.8))
    ink = QLinearGradient(centre.x() - half, 0, centre.x() + half, 0)
    ink.setColorAt(0, INK_DEEP)
    ink.setColorAt(0.45, INK_LIGHT)
    ink.setColorAt(1, INK_DEEP)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)
    p.drawPolygon(QPolygonF(top + low[::-1]))
    if t < 1:
        tip = (top[-1] + low[-1]) / 2
        light(p, tip, 40, INK_LIGHT, 0.55 * math.sin(math.pi * t) ** 0.5)


def _blot(intro, t):
    centre = QPointF(intro.width() / 2, intro.height() / 2 - 58 * intro.zoom)
    reach = math.hypot(intro.width() / 2, intro.height() / 2 + 58 * intro.zoom) * 1.12 * ease_open(t) ** 1.5
    rough = 1 - 0.6 * t
    blot = QPolygonF()
    for i in range(180):
        a = i * math.pi / 90
        r = reach * (1 + rough * (0.075 * math.sin(3 * a + 0.7) + 0.05 * math.sin(5 * a + 2.1 + t) + 0.03 * math.sin(11 * a)))
        blot.append(QPointF(centre.x() + r * math.cos(a), centre.y() + r * math.sin(a)))
    return blot


def opening_hole(intro, t):
    """The ink spreads: what it covers becomes the program."""
    return _blot(intro, t)


def opening_edge(p, intro, t, hole):
    p.setBrush(Qt.BrushStyle.NoBrush)
    for width, alpha in ((70, 0.16), (36, 0.45), (15, 1.0)):
        p.setPen(QPen(tint(intro.accent, alpha * (1 - t ** 3)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolygon(hole)


# ---- The screen itself, the same in StrokeScribe and MotionCraft --------------------------------
def _logo(path, size):
    """The app's own logo, unchanged, drawn with the screen's real pixels (sharp at 125-200 %)."""
    image = QImage(str(path))
    if image.isNull():
        return QPixmap()
    screen = QGuiApplication.primaryScreen()
    ratio = max(1.0, float(screen.devicePixelRatio())) if screen is not None else 1.0
    return QPixmap.fromImage(image.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))


def animations_on():
    """Windows' own switch: Settings, Accessibility, Visual effects, Animation effects."""
    if sys.platform != 'win32':
        return True
    try:
        import ctypes
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)      # SPI_GETCLIENTAREAANIMATION
        return bool(on.value)
    except Exception:
        return True


class Clock(QTimer):
    """0 to 1 in `ms`. 15 ms and precise: 16 skips pictures at Windows' own 15.6 ms tick."""
    def __init__(self, parent, ms, moved, done=None):
        super().__init__(parent)
        self.setTimerType(Qt.TimerType.PreciseTimer)
        self.setInterval(15)
        self.ms, self.moved, self.done, self.began = ms, moved, done, 0.0
        self.timeout.connect(self._tick)

    def start(self):
        self.began = time.perf_counter()
        super().start()

    def _tick(self):
        now = min(1.0, (time.perf_counter() - self.began) * 1000 / self.ms)
        if now >= 1.0:
            self.stop()
        self.moved(now)
        if now >= 1.0 and self.done is not None:
            self.done()


class Intro(QWidget):
    def __init__(self, name, logo_path, accent):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setWindowTitle(name.title() + ' is opening')
        self.name = name
        self.accent = QColor(accent)
        self.logo_path = logo_path
        self.logo = QPixmap()
        self.font_ = QFont('Segoe UI')
        self.font_.setPixelSize(40)
        self.font_.setWeight(QFont.Weight.ExtraBold)
        self.font_.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 114)
        self.motion = animations_on()
        self.progress = 0.0 if self.motion else 1.0
        self.opened = 0.0
        self._finished = False
        self.anim = Clock(self, STORY_MS, self._moved)

    def start(self):
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.fit()
        self.show()
        self.raise_()
        if self.motion:
            QTimer.singleShot(60, self._begin)
        QGuiApplication.processEvents()

    def fit(self):
        self.zoom = max(1.0, self.height() / STAGE)
        self.wide = self.width() / self.zoom
        self.logo = _logo(self.logo_path, LOGO * 1.06 * self.zoom)

    def _begin(self):
        if self.progress < 1.0:
            self.anim.start()

    def _band(self):
        high = round(BAND * self.zoom)
        return QRect(0, (self.height() - high) // 2, self.width(), high)

    def _moved(self, value):
        self.progress = float(value)
        self.update(self._band())                     # only the strip with the story: less to paint

    def skip(self):
        self.anim.stop()
        self.progress = 1.0
        self.update()

    def mousePressEvent(self, _event):
        self.skip()

    def keyPressEvent(self, _event):
        self.skip()

    def wait(self, work=None):
        """Plays the story (at most LONGEST_WAIT seconds) while `work` runs in the background.
        An error in `work` is ignored here: the caller does the same work again afterwards
        and sees the error itself."""
        thread = None
        if work is not None:
            def run():
                try:
                    work()
                except BaseException:
                    pass
            thread = threading.Thread(target=run, name='intro-loading', daemon=True)
            thread.start()
        began = time.perf_counter()
        loop = QEventLoop()
        timer = QTimer()
        timer.setInterval(15)

        def check():
            told = self.progress >= 1.0 or time.perf_counter() - began > LONGEST_WAIT
            if told and (thread is None or not thread.is_alive()):
                loop.quit()
        timer.timeout.connect(check)
        timer.start()
        loop.exec()
        timer.stop()
        self.progress = 1.0
        self.anim.stop()
        self.repaint()

    def finish(self):
        """Opens onto the main window, which is already behind it."""
        if self._finished:
            return
        self._finished = True
        self.end = Clock(self, OPEN_MS if self.motion else 280,
                         self._opening if self.motion else lambda v: self.setWindowOpacity(1 - v), self.close)
        self.end.start()

    def _opening(self, value):
        self.opened = float(value)
        if self.opened <= 0:
            return
        hole = QRegion(opening_hole(self, self.opened).toPolygon())
        left = QRegion(self.rect()).subtracted(hole)
        if left.isEmpty():                            # an empty mask would mean "show everything"
            self.hide()
            return
        self.setMask(left)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setClipRect(event.rect())
        self.draw(p)
        p.end()

    def draw(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), BACKGROUND)
        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.zoom, self.zoom)
        story(p, self, self.progress, QPointF(0, 0))
        p.restore()
        if self.opened > 0:
            opening_edge(p, self, self.opened, opening_hole(self, self.opened))
