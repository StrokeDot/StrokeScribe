"""Opening screen: the app's logo writes its name while the program loads.

Written by: HENRY II · Date: 2026-12-22
The same look as Scriptoria's opening: a dark screen, the name in big letters with a
coloured line under it, and the logo moving over them like a pen that writes them.
The same file is used in StrokeScribe and MotionCraft.

Use:
    intro = Intro('NAME', logo_path, '#rrggbb'); intro.start()
    intro.wait(load)      # load() runs in the background while the pen writes
    ... build and show the main window ...
    intro.finish()        # fades away over the main window
"""
import math
import threading
import time

from PySide6.QtCore import QEasingCurve, QEventLoop, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

BACKGROUND = QColor('#0b0b0e')
TEXT = QColor('#f5f5f7')
WRITE_MS = 1000          # how long the pen takes to write the name
FADE_MS = 280            # how long the screen takes to fade away
LOGO_SIZE = 46
GLOW = 0.07              # how strong the light behind the logo is (0 = none)
GLOW_REACH = 110         # how far it reaches, in pixels
LONGEST_WAIT = 2.0       # never wait longer than this for the writing itself


def _logo(path, size):
    """The app's own logo, unchanged, drawn with the screen's real pixels (sharp at 125-200 %)."""
    image = QImage(str(path))
    if image.isNull():
        return QPixmap()
    screen = QGuiApplication.primaryScreen()
    ratio = max(1.0, float(screen.devicePixelRatio())) if screen is not None else 1.0
    pixmap = QPixmap.fromImage(image.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


class Intro(QWidget):
    def __init__(self, name, logo_path, accent):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(name.title() + ' is opening')
        self.name = name
        self.accent = QColor(accent)
        self.logo = _logo(logo_path, LOGO_SIZE)
        self.font_ = QFont('Segoe UI')
        self.font_.setPixelSize(44)
        self.font_.setWeight(QFont.Weight.ExtraBold)
        self.font_.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 114)
        self.progress = 0.0
        self._finished = False
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(WRITE_MS)
        curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
        curve.addCubicBezierSegment(QPointF(0.45, 0.05), QPointF(0.3, 1.0), QPointF(1.0, 1.0))
        self.anim.setEasingCurve(curve)
        self.anim.valueChanged.connect(self._moved)

    def start(self):
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        QTimer.singleShot(120, self.anim.start)       # a short pause, as in Scriptoria
        QGuiApplication.processEvents()

    def _moved(self, value):
        self.progress = float(value)
        self.update()

    def wait(self, work=None):
        """Keeps the pen moving until the name is written (at most LONGEST_WAIT seconds)
        and `work` has run in the background. An error in `work` is ignored here: the
        caller does the same work again afterwards and sees the error itself."""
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
            written = self.progress >= 1.0 or time.perf_counter() - began > LONGEST_WAIT
            if written and (thread is None or not thread.is_alive()):
                loop.quit()
        timer.timeout.connect(check)
        timer.start()
        loop.exec()
        timer.stop()
        self.progress = 1.0
        self.anim.stop()
        self.repaint()

    def finish(self):
        """Fades the screen away; the main window is already behind it."""
        if self._finished:
            return
        self._finished = True
        fade = QVariantAnimation(self)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setDuration(FADE_MS)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        fade.finished.connect(self.close)
        fade.start()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), BACKGROUND)
        metrics = QFontMetricsF(self.font_)
        word_w = metrics.horizontalAdvance(self.name)
        text_h = metrics.height()
        block_w = word_w + 56                       # room for the logo after the name
        left = (self.width() - block_w) / 2
        top = (self.height() - text_h - 14) / 2
        centre_y = top + text_h / 2
        # the name and the line under it
        p.setFont(self.font_)
        p.setPen(TEXT)
        p.drawText(QRectF(left, top, word_w + 20, text_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.name)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.accent)
        p.drawRoundedRect(QRectF(left, top + text_h + 11, word_w, 3), 1.5, 1.5)
        # the dark sheet that still hides what the pen has not written yet
        pen_x = left + word_w * self.progress
        sheet = QLinearGradient(pen_x, 0, pen_x + 10, 0)
        transparent = QColor(BACKGROUND)
        transparent.setAlpha(0)
        sheet.setColorAt(0, transparent)
        sheet.setColorAt(1, BACKGROUND)
        p.fillRect(QRectF(pen_x, top - 40, self.width() - pen_x, text_h + 94), sheet)
        # the logo, the "pen", with a soft glow in the app's colour
        size = LOGO_SIZE
        logo_rect = QRectF(pen_x + 8, centre_y - size / 2, size, size)
        # The owner: "too much brightness in the background of the logo … it doesn't blend well". Faint and
        # wide, and it runs out like real light (a bell curve), so it has no edge on the dark screen.
        glow = QRadialGradient(logo_rect.center(), GLOW_REACH)
        c = QColor(self.accent)
        for i in range(13):
            at = i / 12
            c.setAlphaF(GLOW * (math.exp(-4.5 * at * at) - math.exp(-4.5)) / (1 - math.exp(-4.5)))
            glow.setColorAt(at, c)
        p.setBrush(glow)
        p.drawEllipse(logo_rect.center(), GLOW_REACH, GLOW_REACH)
        if not self.logo.isNull():
            p.drawPixmap(logo_rect.topLeft(), self.logo)
        p.end()
