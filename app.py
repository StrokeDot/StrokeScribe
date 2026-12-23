import os, sys, time
from collections import OrderedDict
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QSize, QTimer, QThread, Signal, QUrl, QItemSelectionModel, QEventLoop, QObject, QRectF
from PySide6.QtGui import QImage, QPainter, QColor, QFont, QFontDatabase, QIcon, QPixmap, QDesktopServices
from PySide6.QtWidgets import (QListWidgetItem,QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QPushButton,QLabel,QDoubleSpinBox,QSpinBox,QComboBox,QFileDialog,QListWidget,QSlider,QCheckBox,QPlainTextEdit,QMessageBox,QSplitter,QProgressBar,QScrollArea,QColorDialog)
from toast import notify
from engine import import_svg, render, export_frames, encode_mov, encode_webm, encode_mp4, scale_animation_frame, apply_lettering_background
from lettering import make_text
from font_library import (STARTER_FONTS, installed_font, make_font_text,
                          import_font, download_google_font)
from color_reveal import load_color_image, render_color_timeline, timeline_duration
from version import APP_VERSION, DISPLAY_NAME, RELEASE_DATE

# Shared application branding asset (path independent of the working directory).
BRAND_ICON = Path(__file__).resolve().parent / 'assets' / 'strokescribe_logo.png'   # 1024 px master


DEFAULT_HAND = Path(__file__).resolve().parent / 'assets' / 'default_hand.png'


def play_finished_sound():
    """Windows' own notification sound when an export is finished."""
    try:
        if sys.platform == 'win32':
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        else:
            QApplication.beep()
    except Exception:
        pass


def format_seconds(seconds):
    """0:42 or 1:05:09 style duration for the export timer."""
    seconds=max(0,int(round(seconds)))
    hours,rest=divmod(seconds,3600); minutes,secs=divmod(rest,60)
    return f'{hours}:{minutes:02d}:{secs:02d}' if hours else f'{minutes}:{secs:02d}'
# Paint mode menu order (studio_workspace). Stroke-guided and Clean contour
# painting were retired from the menu; their code remains for old renders.
REVEAL_MODES = ('brush', 'adaptive', 'zigzag', 'rows', 'columns', 'short_zigzag', 'painter', 'strokes')

def timecode(seconds):
    """00:04.25 style time for the monitor."""
    seconds=max(0.,float(seconds))
    minutes,rest=divmod(seconds,60)
    return f'{int(minutes):02d}:{rest:05.2f}'


import math




# exp.69 (the user: "where is the option to return to the corner?"; add little explanations):
# the Hand way in and back window's words, in one place
BACK_TO_CORNER='Back to its corner (and waits there)'
START_NOTES={
    None:'The hand comes from where it is now: its corner, or where the last way or a Hand motion left it.',
    'free':'The hand starts where you put the green dot (Edit path). It waits there before, so it never jumps.',
    'below':'The hand comes in from below the picture.',
}
END_NOTES={
    None:'After drawing, the hand goes back to its corner and waits there. (If a Hand motion moved the '
         'waiting hand, it goes back to where the Hand motion left it.)',
    'exact':'If the next hand starts the moment this one is back, the hand goes through its corner without stopping.',
    'near':'If the next hand starts the moment this one is back, the hand passes near its corner without stopping.',
    'link':'No way back: the hand stays where it finished, and the next drawing\'s hand starts from there.',
    'free':'The way back ends where you put the red dot (Edit path of the way back); the hand waits there.',
    'below':'The hand leaves below the picture, the way it came in.',
}

_ROTATE_CURSOR=None


def rotate_cursor():
    """exp.62 (the user: over the turn handle, an arrow that says it turns): a round arrow,
    black with a white edge so it shows on any picture; drawn once."""
    global _ROTATE_CURSOR
    if _ROTATE_CURSOR is not None:
        return _ROTATE_CURSOR
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QCursor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
    size=32
    pix=QPixmap(size,size); pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx,cy,rad=16.,17.,9.
    # an arc of 270° (from the left, over the top, round to the bottom), the head at its end
    a0,a1=math.radians(200),math.radians(200+270)
    arc=QPainterPath()
    steps=40
    for i in range(steps+1):
        a=a0+(a1-a0)*i/steps
        pt=QPointF(cx+rad*math.cos(a),cy+rad*math.sin(a))
        arc.moveTo(pt) if i==0 else arc.lineTo(pt)
    end=QPointF(cx+rad*math.cos(a1),cy+rad*math.sin(a1))
    tx,ty=-math.sin(a1),math.cos(a1)                 # the way the arc goes at its end
    nx,ny=-ty,tx
    head=QPolygonF([QPointF(end.x()+tx*6,end.y()+ty*6),
                    QPointF(end.x()-tx*3+nx*5.5,end.y()-ty*3+ny*5.5),
                    QPointF(end.x()-tx*3-nx*5.5,end.y()-ty*3-ny*5.5)])
    for colour,width in ((QColor('white'),5.),(QColor('#111111'),2.2)):
        p.setPen(QPen(colour,width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(arc)
        p.setPen(QPen(colour,width*.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.setBrush(colour); p.drawPolygon(head)
    p.end()
    _ROTATE_CURSOR=QCursor(pix,size//2,size//2)
    return _ROTATE_CURSOR


class Canvas(QWidget):
    """Program monitor: the frame on its preview background, plus a loading card."""
    def __init__(self):
        super().__init__(); self.frame=None; self.background=0; self.custom_colour=None; self.blend_mode='Normal'; self.setMinimumSize(550,330)
        self.art_frame=None; self.hand_frame=None; self.artwork_opacity=100
        self.busy_text=None; self.busy_percent=None; self.busy_detail=''
        self._spin=0
        self._spinner=QTimer(self); self._spinner.setInterval(40)
        self._spinner.timeout.connect(self._advance)
        self._texture_key=self._texture_want=None; self._texture_sharp=False
        self._texture_timer=QTimer(self); self._texture_timer.setSingleShot(True); self._texture_timer.setInterval(120)
        self._texture_timer.timeout.connect(self._sharpen_texture)
        self.on_click=None          # on_click(x, y, add) in frame pixels
        self.on_drag=None           # on_drag('start', x, y) then ('move', dx, dy) / ('done'): dx, dy in fractions of the frame
        self.on_wheel=None          # on_wheel(steps, x, y) → False when not used
        self.on_double=None         # on_double(x, y)
        self.box_provider=None      # () → (x, y, w, h) in frame pixels of a box to outline, or None
        # exp.28 (the user: Ctrl+T, like Photoshop's Free Transform): a box with corner handles;
        # dragging a corner reports ('start' | 'move' | 'done', factor) to on_transform
        self.transform_provider=None; self.on_transform=None; self._resize=None
        # exp.61 (the user: Ctrl+T turns too, not only resizes): angle_provider() → degrees of the
        # chosen thing (None: it cannot turn); a round handle above the box reports
        # ('start' | 'move' | 'done', degrees) to on_rotate
        self.angle_provider=None; self.on_rotate=None; self._rotate=None
        self.titles_frame=None      # exp.116: texts / pictures on top, over everything (screen)
        self.resting_under=None; self.resting_over=None     # exp.68: resting hands (one element)
        self.rest_frame=None        # exp.143: the hand waiting in its corner (screen)
        self._press=None
        self.highlight=[]           # selected lines: polylines in frame pixels
        self.view_box=None          # exp.228: (x, y, w, h) shares of the frame shown (This element = the video's camera)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    DRAG_START=6                    # pixels the mouse moves before a click becomes a drag
    def picture_rect(self):
        """exp.228: where the whole frame is drawn (the screen shows view_box of it)."""
        from PySide6.QtCore import QRectF
        x,y,size=self.frame_rect()
        box=self.view_box
        if not box:
            return QRectF(x,y,size.width(),size.height())
        bx,by,bw,bh=box
        w,h=size.width()/max(1e-6,bw),size.height()/max(1e-6,bh)
        return QRectF(x-bx*w,y-by*h,w,h)
    def _frame_point(self,pos):
        r=self.picture_rect()
        return ((pos.x()-r.x())*self.frame.width()/max(1e-6,r.width()),
                (pos.y()-r.y())*self.frame.height()/max(1e-6,r.height()))
    def _transform_rect(self):
        """The Ctrl+T box in widget pixels, or None."""
        box=self.transform_provider() if self.transform_provider is not None and self.frame is not None else None
        if not box: return None
        rect=self.picture_rect(); k=rect.width()/max(1,self.frame.width())
        bx,by,bw,bh=box
        return QRectF(rect.x()+bx*k,rect.y()+by*k,max(1.,bw*k),max(1.,bh*k))
    def _angle(self):
        try:
            a=self.angle_provider() if self.angle_provider is not None else None
        except Exception:
            a=None
        return None if a is None else float(a)
    def _turned(self,r,pad=0.):
        """The corners of rect r turned about its centre by the chosen thing's angle."""
        from PySide6.QtCore import QPointF
        a=math.radians(self._angle() or 0.); ca,sa=math.cos(a),math.sin(a)
        c=r.center(); hw,hh=r.width()/2+pad,r.height()/2+pad
        return [QPointF(c.x()+x*ca-y*sa,c.y()+x*sa+y*ca) for x,y in ((-hw,-hh),(hw,-hh),(hw,hh),(-hw,hh))]
    def _rotate_handle(self):
        """exp.61: where the round turn handle is (above the box's top edge), or None."""
        from PySide6.QtCore import QPointF
        r=self._transform_rect()
        if r is None or self._angle() is None or self.on_rotate is None: return None
        a=math.radians(self._angle()); d=r.height()/2+26
        return QPointF(r.center().x()+d*math.sin(a),r.center().y()-d*math.cos(a))
    def _corner_at(self,pos):
        r=self._transform_rect()
        if r is None: return None
        for corner in self._turned(r):
            if abs(pos.x()-corner.x())<=10 and abs(pos.y()-corner.y())<=10: return r,corner
        return None
    def mousePressEvent(self,event):
        self._press=None
        if self.frame is None or self.busy_text is not None or event.button()!=Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        handle=self._rotate_handle()
        if handle is not None and abs(event.position().x()-handle.x())<=12 and abs(event.position().y()-handle.y())<=12:
            # exp.61: the turn handle of the Ctrl+T box
            c=self._transform_rect().center(); pos=event.position()
            self._rotate=(c,math.atan2(pos.y()-c.y(),pos.x()-c.x()),self._angle() or 0.)
            self.setCursor(rotate_cursor())
            self.on_rotate('start',self._angle() or 0.); self.setFocus(); event.accept(); return
        hit=self._corner_at(event.position())
        if hit is not None and self.on_transform is not None:     # exp.28: a corner of the Ctrl+T box
            r,corner=hit
            centre=r.center(); d0=max(4.,math.hypot(corner.x()-centre.x(),corner.y()-centre.y()))
            self._resize=(centre,d0)
            self.on_transform('start',1.); self.setFocus(); event.accept(); return
        self._press=(event.position(),False)
        self.setFocus()
    def mouseMoveEvent(self,event):
        if self._rotate is not None:
            c,a0,r0=self._rotate; pos=event.position()
            r=r0+math.degrees(math.atan2(pos.y()-c.y(),pos.x()-c.x())-a0)
            r=(r+180.)%360.-180.
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier: r=round(r/15.)*15.
            self.on_rotate('move',round(r,1)); self.update()
            return
        if self._resize is not None:
            centre,d0=self._resize; pos=event.position()
            self.on_transform('move',max(.05,math.hypot(pos.x()-centre.x(),pos.y()-centre.y())/d0))
            return
        if not event.buttons() and self.transform_provider is not None:
            hit=self._corner_at(event.position())
            handle=self._rotate_handle()
            if handle is not None and abs(event.position().x()-handle.x())<=12 and abs(event.position().y()-handle.y())<=12:
                self.setCursor(rotate_cursor()); self._corner_cursor=True     # exp.62: a turning arrow
            elif hit is not None:
                r,c=hit
                diag=(c==r.topLeft() or c==r.bottomRight())
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if diag else Qt.CursorShape.SizeBDiagCursor)
                self._corner_cursor=True
            elif getattr(self,'_corner_cursor',False):
                self._corner_cursor=False; self.unsetCursor()
        press=getattr(self,'_press',None)
        if press is None or self.on_drag is None or not event.buttons()&Qt.MouseButton.LeftButton:
            return super().mouseMoveEvent(event)
        start,dragging=press
        d=event.position()-start
        if not dragging and abs(d.x())+abs(d.y())<self.DRAG_START: return
        if not dragging:
            sx,sy=self._frame_point(start)
            if self.on_drag('start',sx,sy) is False:
                self._press=None; return
            self._press=(start,True)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        r=self.picture_rect()
        self.on_drag('move',d.x()/max(1.,r.width()),d.y()/max(1.,r.height()))
    def mouseReleaseEvent(self,event):
        if self._rotate is not None:
            self._rotate=None
            if self.on_rotate is not None: self.on_rotate('done',self._angle() or 0.)
            return
        if self._resize is not None:
            self._resize=None
            if self.on_transform is not None: self.on_transform('done',1.)
            return
        press=getattr(self,'_press',None); self._press=None
        if press is None: return super().mouseReleaseEvent(event)
        start,dragging=press
        if dragging:
            self.unsetCursor()
            if self.on_drag is not None: self.on_drag('done',0.,0.)
            return
        if self.on_click is None or self.frame is None: return
        fx,fy=self._frame_point(start)
        if 0<=fx<=self.frame.width() and 0<=fy<=self.frame.height():
            mods=event.modifiers()
            self.on_click(fx,fy,bool(mods&(Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)))
    def _paper(self,key):
        """HENRY II: making the paper takes about 0.1 s for every new size, so while a panel slides or
        the window is resized the paper you have is stretched, and made sharp when it stands still."""
        if key!=self._texture_key:
            same=self._texture_key is not None and self._texture_key[0]==key[0]
            if same and not self._texture_sharp:
                if self._texture_want!=key:
                    self._texture_want=key; self._texture_timer.start()
                return self._texture
            from backgrounds import texture_qimage
            self._texture=texture_qimage(*key); self._texture_key=key
        self._texture_timer.stop(); self._texture_want=None; self._texture_sharp=False
        return self._texture
    def _sharpen_texture(self):
        self._texture_sharp=True; self.update()
    def _checker(self,w,h,a,b):
        """Transparency grid, made once per size and theme."""
        key=(w,h,a,b)
        if getattr(self,'_checker_key',None)!=key:
            from PySide6.QtGui import QPixmap
            pix=QPixmap(max(1,w),max(1,h)); pix.fill(QColor(b))
            p=QPainter(pix)
            for i,xx in enumerate(range(0,w,20)):
                for j,yy in enumerate(range(0,h,20)):
                    if (i+j)%2==0: p.fillRect(xx,yy,20,20,QColor(a))
            p.end()
            self._checker_pix=pix; self._checker_key=key
        return self._checker_pix
    def wheelEvent(self,event):
        if self.on_wheel is not None and self.frame is not None and self.busy_text is None:
            steps=event.angleDelta().y()/120
            x,y=self._frame_point(event.position())
            if steps and self.on_wheel(steps,x,y) is not False:
                event.accept(); return
        super().wheelEvent(event)
    def mouseDoubleClickEvent(self,event):
        if self.on_double is not None and self.frame is not None and self.busy_text is None:
            x,y=self._frame_point(event.position())
            self.on_double(x,y); event.accept(); return
        super().mouseDoubleClickEvent(event)
    def set_background(self,index):
        self.background=index; self.update()
    def set_busy(self,text,percent=None,detail=''):
        """Show a loading card over the picture (text None hides it)."""
        self.busy_text=text; self.busy_percent=percent; self.busy_detail=detail or ''
        if text is None: self._spinner.stop()
        elif not self._spinner.isActive(): self._spinner.start()
        self.update()
    def _advance(self):
        self._spin=(self._spin+1)%1000; self.update()
    def frame_rect(self):
        from PySide6.QtCore import QSize
        size=(self.frame.size() if self.frame else QSize(16,9))
        size.scale(self.size()*.98 if self.frame is None else self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        x=(self.width()-size.width())//2; y=(self.height()-size.height())//2
        return x,y,size
    def paintEvent(self,event):
        import theme
        from PySide6.QtCore import QRectF
        c=theme.colors()
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor(c['monitor']))
        if self.frame:
            x,y,size=self.frame_rect()
            from PySide6.QtGui import QPainterPath as _Path
            rounded=_Path(); rounded.addRoundedRect(QRectF(x,y,size.width(),size.height()),10,10)
            p.save(); p.setClipPath(rounded)
            if self.background==7 or self.background==8:
                p.fillRect(x,y,size.width(),size.height(),QColor('#000000' if self.background==7
                                                                 else (self.custom_colour or '#f5f0e4')))
            elif self.background>=3:
                from backgrounds import TEXTURES
                p.drawImage(QRectF(x,y,size.width(),size.height()),
                            self._paper((TEXTURES[self.background-3],size.width(),size.height())))
            elif self.background:
                p.fillRect(x,y,size.width(),size.height(),QColor('#ffffff' if self.background==1 else c['preview_dark']))
            else:
                p.drawPixmap(x,y,self._checker(size.width(),size.height(),c['checker_a'],c['checker_b']))
            # Artwork and hand are separate: blending must never touch the
            # moving pencil, including during partially painted frames.
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            from blend_modes import composition_mode
            rect=self.picture_rect()                # exp.228: the part of it the video's camera shows
            if self.resting_under is not None:      # exp.68: a resting hand under the pictures
                p.drawImage(rect,self.resting_under)
            if self.resting_over is not None and self.art_frame is None:
                p.drawImage(rect,self.resting_over)  # (playing: one picture; under it, never over the hand)
            if self.art_frame is not None:
                from artwork_compositor import bounded_opacity
                p.setCompositionMode(composition_mode(self.blend_mode))
                p.setOpacity(bounded_opacity(self.artwork_opacity))
                p.drawImage(rect,self.art_frame)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                p.setOpacity(1.)
                if self.resting_over is not None:     # exp.68: over the pictures, under the writing hand
                    p.drawImage(rect,self.resting_over)
                if self.hand_frame is not None:
                    p.drawImage(rect,self.hand_frame)
            else:
                p.drawImage(rect,self.frame)
            if self.titles_frame is not None:
                p.drawImage(rect,self.titles_frame)
            if self.rest_frame is not None:
                p.drawImage(rect,self.rest_frame)
            box=self.box_provider() if self.box_provider is not None else None
            if box:
                from PySide6.QtGui import QPen
                k=rect.width()/max(1,self.frame.width())
                bx,by,bw,bh=box
                ox,oy=rect.x(),rect.y()
                p.setBrush(Qt.BrushStyle.NoBrush)
                if self._angle():                    # exp.61: turned with the sticker / text
                    from PySide6.QtGui import QPolygonF
                    poly=QPolygonF(self._turned(QRectF(ox+bx*k,oy+by*k,bw*k,bh*k),3))
                    p.setPen(QPen(QColor(255,255,255,200),3)); p.drawPolygon(poly)
                    p.setPen(QPen(QColor(c['accent']),2,Qt.PenStyle.DashLine)); p.drawPolygon(poly)
                else:
                    p.setPen(QPen(QColor(255,255,255,200),3)); p.drawRoundedRect(QRectF(ox+bx*k-3,oy+by*k-3,bw*k+6,bh*k+6),6,6)
                    p.setPen(QPen(QColor(c['accent']),2,Qt.PenStyle.DashLine)); p.drawRoundedRect(QRectF(ox+bx*k-3,oy+by*k-3,bw*k+6,bh*k+6),6,6)
            tr=self._transform_rect()
            if tr is not None:                       # exp.28: Ctrl+T box with its corner handles
                from PySide6.QtGui import QPen
                from PySide6.QtGui import QPolygonF
                from PySide6.QtCore import QPointF
                corners=self._turned(tr)
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(c['accent']),1.6)); p.drawPolygon(QPolygonF(corners))
                handle=self._rotate_handle()
                if handle is not None:                # exp.61: the round handle turns it
                    top=QPointF((corners[0].x()+corners[1].x())/2,(corners[0].y()+corners[1].y())/2)
                    p.drawLine(top,handle)
                p.setBrush(QColor('white')); p.setPen(QPen(QColor(c['accent']),1.6))
                for corner in corners:
                    p.drawRect(QRectF(corner.x()-5,corner.y()-5,10,10))
                if handle is not None:
                    p.setBrush(QColor(c['accent'])); p.setPen(QPen(QColor('white'),2)); p.drawEllipse(handle,7,7)
            if self.highlight:
                from PySide6.QtGui import QPainterPath, QPen
                from PySide6.QtCore import QPointF
                k=rect.width()/max(1,self.frame.width())
                x,y=rect.x(),rect.y()
                path=QPainterPath()
                for line in self.highlight:
                    if not line: continue
                    path.moveTo(QPointF(x+line[0][0]*k,y+line[0][1]*k))
                    for px,py in line[1:]: path.lineTo(QPointF(x+px*k,y+py*k))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255,255,255,190),6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
                p.drawPath(path)
                p.setPen(QPen(QColor(c['accent']),3,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
                p.drawPath(path)
                # Where the pen starts each selected line.
                p.setBrush(QColor(c['accent'])); p.setPen(QPen(QColor('white'),1.5))
                for line in self.highlight:
                    if line: p.drawEllipse(QPointF(x+line[0][0]*k,y+line[0][1]*k),4.5,4.5)
            p.restore()
        if self.busy_text is not None:
            overlay=QColor(c['monitor']); overlay.setAlpha(205)
            p.fillRect(self.rect(),overlay)
            w=min(360.,self.width()-40.); h=112.
            card=QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)
            p.setPen(QColor(c['border_strong'])); p.setBrush(QColor(c['panel']))
            p.drawRoundedRect(card,14,14)
            title=QFont(self.font()); title.setPointSizeF(10.5); title.setBold(True)
            p.setFont(title); p.setPen(QColor(c['text']))
            p.drawText(card.adjusted(20,16,-20,-h+40),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,self.busy_text)
            small=QFont(self.font()); small.setPointSizeF(8.5)
            p.setFont(small); p.setPen(QColor(c['muted']))
            right=f'{self.busy_percent}%' if self.busy_percent is not None else ''
            p.drawText(card.adjusted(20,16,-20,-h+40),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,right)
            bar=QRectF(card.x()+20,card.y()+54,w-40,8)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(c['track']))
            p.drawRoundedRect(bar,4,4)
            p.setBrush(QColor(c['accent']))
            if self.busy_percent is None:
                # Indeterminate: a segment sliding along the bar.
                seg=bar.width()*.28; t=(self._spin%60)/60.
                left=bar.x()-seg+(bar.width()+seg)*t
                p.save(); p.setClipRect(bar)
                p.drawRoundedRect(QRectF(left,bar.y(),seg,bar.height()),4,4); p.restore()
            else:
                p.drawRoundedRect(QRectF(bar.x(),bar.y(),max(8.,bar.width()*max(0,min(100,self.busy_percent))/100),bar.height()),4,4)
            p.setPen(QColor(c['muted']))
            p.drawText(card.adjusted(20,72,-20,-12),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,
                       self.busy_detail or 'The timeline unlocks when the drawing is ready.')
        p.end()


def clear_preview_sounds():
    """exp.9: the preview's sound files (one or two WAVs per change of the drawing) were never
    deleted and piled up in the temp folder. Returns the folder."""
    import tempfile
    folder=Path(tempfile.gettempdir())/'strokescribe-sound'
    for old in folder.glob('*.wav'):
        try: old.unlink()
        except OSError: pass            # still open somewhere: next time
    return folder

class PreviewSound:
    """Plays the pencil/brush soundtrack in sync with the preview."""
    def __init__(self):
        self.player=None; self.key=None; self.path=None
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            self.player=QMediaPlayer(); self.output=QAudioOutput()
            self.player.setAudioOutput(self.output)
        except Exception:
            self.player=None            # no audio support: preview stays silent
        clear_preview_sounds()          # exp.9: leftovers of earlier sessions
    def play(self,drawing,options,volume,seconds):
        """volume: pencil/brush sounds (None = off); options['audio']: voiceover/music."""
        if self.player is None or drawing is None: return
        import tempfile,hashlib
        voice=options.pop('audio',None)
        signature=repr((tuple(id(s) for s in drawing.strokes),id(drawing),
                        {k:v for k,v in options.items() if isinstance(v,(int,float,str,tuple))},
                        repr(options.get('erase') and {k:v for k,v in options['erase'].items() if k!='image'}),
                        volume if volume is None else round(volume,2),repr(voice)))
        key=hashlib.sha1(signature.encode()).hexdigest()
        if key!=self.key:
            from frame_render import timeline_seconds
            self.player.setSource(QUrl())       # let go of the old file so it can be deleted
            folder=clear_preview_sounds()       # exp.9: only the current preview's sound is kept
            folder.mkdir(exist_ok=True)
            effects=None
            if volume is not None:
                from sound import soundtrack
                effects=soundtrack(drawing,options,folder/f'effects_{key[:12]}.wav',volume)
            if voice:
                from audio_track import mix
                self.path=mix(effects,voice['path'],voice['volume'],voice['offset'],
                              timeline_seconds(drawing,options),folder/f'preview_{key[:12]}.wav')
            else:
                self.path=effects
            self.key=key
            if self.path is None: return
            self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        if self.path is None: return
        self.player.setPosition(int(seconds*1000))
        self.player.play()
    def stop(self):
        if self.player is not None:
            self.player.stop()


def _log_export_error(exc):
    """exp.72: a stopped export writes its full details to the log (the message alone did
    not say where it broke). Straight to the log file: this runs off the UI thread."""
    import applog, traceback
    applog.log.error('Export stopped\n%s', ''.join(traceback.format_exception(exc)).rstrip())

class Exporter(QThread):
    progress=Signal(int,int); done=Signal(str); failed=Signal(str)
    def __init__(self,drawing,folder,options,mov,webm=False,webm_quality=28,keep_png=True,
                 mp4=False,mp4_background='white',sound_volume=None,background=None,background_pieces=None):
        super().__init__()
        self.sound_volume=sound_volume; self.background=background; self.background_pieces=background_pieces
        self.drawing=drawing; self.folder=Path(folder); self.options=options
        self.mov=mov; self.webm=webm; self.webm_quality=webm_quality
        self.keep_png=keep_png; self.mp4=mp4; self.mp4_background=mp4_background
    def run(self):
        try:
            from export_job import run_export
            self.done.emit(run_export(
                self.drawing,self.folder,self.options,self.mov,self.webm,self.webm_quality,
                self.keep_png,self.mp4,self.mp4_background,self.sound_volume,
                progress=self.progress.emit,interrupted=self.isInterruptionRequested,background=self.background,
                background_pieces=self.background_pieces))
        except Exception as e: _log_export_error(e); self.failed.emit(str(e))

class PlanWorker(QThread):
    """Plans a brush route in the background (brush width / spacing changes)."""
    def __init__(self,drawing,image,brush_width,spacing):
        super().__init__()
        self.args=(drawing,image,brush_width,spacing)
    def run(self):
        try:
            from adaptive_hand import plan_for
            plan_for(*self.args)
        except Exception:
            pass

class SceneExporter(QThread):
    """All scenes as one video (scenes.export_scenes), off the UI thread."""
    progress=Signal(int,int); done=Signal(str); failed=Signal(str)
    def __init__(self,scene_list,folder,settings,hand,titles=None,cameras=None,span=None,parts=None):
        super().__init__()
        self.parts=parts                     # SPEC-002: Export separately, one video per part
        self.scene_list=scene_list; self.folder=Path(folder); self.settings=settings; self.hand=hand
        self.titles=titles; self.cameras=cameras; self.span=span
    def run(self):
        try:
            if self.parts:
                import separate_export
                self.done.emit(separate_export.export(self.scene_list,self.folder,self.settings,self.hand,self.parts,
                                                      progress=self.progress.emit,interrupted=self.isInterruptionRequested,
                                                      titles=self.titles,cameras=self.cameras,span=self.span))
                return
            from scenes import export_scenes
            self.done.emit(export_scenes(self.scene_list,self.folder,self.settings,self.hand,
                                         progress=self.progress.emit,interrupted=self.isInterruptionRequested,
                                         titles=self.titles,cameras=self.cameras,span=self.span))
        except Exception as e: _log_export_error(e); self.failed.emit(str(e))

class FontInstaller(QThread):
    complete=Signal(object); update=Signal(str)
    def __init__(self,families):
        super().__init__(); self.families=tuple(families)
    def run(self):
        installed=[]; errors=[]
        for family in self.families:
            if self.isInterruptionRequested(): break
            self.update.emit('Downloading '+family+' from Google Fonts…')
            try:
                installed.append((family,str(download_google_font(family))))
            except (OSError,ValueError,RuntimeError) as exc:
                errors.append((family,str(exc)))
        self.complete.emit((installed,errors))


class ImageBuilder(QThread):
    """Line art reconstruction of an imported image, off the UI thread."""
    ready=Signal(object)
    failed=Signal(str)
    stage=Signal(str,int,bool)
    def __init__(self,path,detail,brush_width,spacing,clean_faint=False,style='clean',
                 animation='standard',paint_method='adaptive',line_guide=None):
        super().__init__()
        self.paint_method=paint_method
        self.line_guide=line_guide
        self.path=path; self.detail=detail; self.mode='line_art'; self.style=style
        self.animation=animation
        self.brush_width=brush_width; self.spacing=spacing
        self.clean_faint=clean_faint
        self.timings={}
        self.success=False
        self.failed_message=None
    def run(self):
        try:
            from image_reconstruct import reconstruct
            from adaptive_hand import plan_for
            self.stage.emit('Drawing line art from the image',20,False)
            started=time.perf_counter()
            if self.line_guide:
                self.stage.emit('Lining up the line drawing with the image',20,False)
            result=reconstruct(self.path,'line_art',self.detail,clean_faint=self.clean_faint,
                               style=self.style,animation=self.animation,
                               line_guide=self.line_guide)
            self.timings['lines']=time.perf_counter()-started
            self.stage.emit('Preparing animation and brush routes',85,False)
            started=time.perf_counter()
            result.drawing.paint_method=self.paint_method
            plan_for(result.drawing,result.image,self.brush_width,self.spacing)
            self.timings['brush']=time.perf_counter()-started
            self.stage.emit('Drawing is ready',100,False)
            self.success=True
            self.ready.emit(result)
        except Exception as exc:
            self.failed_message=str(exc)
            self.failed.emit(self.failed_message)

from artwork_workflow import ArtworkWorkflow

from source_editing import SourceEditing

class ReadyFrames:
    """The current preview's ready-made frames by frame number (a view of the
    segment cache, kept for code and tests that index frames directly)."""
    def __init__(self, window):
        self.window = window

    def _key(self, index):
        segment, local, _, _, _ = self.window.segment_at(index)
        return segment, local, self.window.PREVIEW_WIDTH

    def get(self, index, default=None):
        if getattr(self.window, '_view', None) is None:
            return default
        frame = self.window.segment_cache.get(*self._key(index))
        return default if frame is None else frame

    def __getitem__(self, index):
        frame = self.get(index)
        if frame is None:
            raise KeyError(index)
        return frame

    def __contains__(self, index):
        return getattr(self.window, '_view', None) is not None and \
            self.window.segment_cache.has(*self._key(index))


class WayStyleBox(QWidget):
    """exp.37: a hand way's How: its Shape and its Speed side by side (they combine). Reads and
    writes the one text frame_render keeps ('Quick start', 'Curve', 'Curve + Quick start')."""
    def __init__(self, value=None):
        super().__init__()
        from frame_render import GLIDE_SHAPES, GLIDE_SPEEDS
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        self.shape = QComboBox(); self.shape.addItems(list(GLIDE_SHAPES)); self.shape.setToolTip('Its shape')
        self.speed = QComboBox(); self.speed.addItems(list(GLIDE_SPEEDS)); self.speed.setToolTip('Its speed')
        lay.addWidget(self.shape, 1); lay.addWidget(self.speed, 1)
        self.preset_shape = None               # the owner: the shape under "Custom" (its own path)
        self.on_preset = None                  # called when a preset shape is picked over Custom
        self.setCurrentText(value or 'Smooth')
        self.shape.currentIndexChanged.connect(self._shape_picked)

    def currentText(self):
        from frame_render import join_style
        shape = self.preset_shape if self.is_custom() else self.shape.currentText()
        return join_style(shape, self.speed.currentText())

    def setCurrentText(self, value):
        from frame_render import split_style
        shape, speed = split_style(value)
        if self.is_custom():
            self.preset_shape = shape
        else:
            self.shape.setCurrentText(shape)
        self.speed.setCurrentText(speed or 'Smooth')

    def is_custom(self):
        return self.preset_shape is not None

    def set_custom(self, on):
        """The owner: a way whose path was changed in Edit path is no longer Straight, Curve...: its
        shape says Custom (the speed stays). Picking a shape again goes back to that preset."""
        if bool(on) == self.is_custom():
            return
        self.shape.blockSignals(True)
        if on:
            self.preset_shape = self.shape.currentText()
            self.shape.addItem('Custom'); self.shape.setCurrentText('Custom')
            self.shape.setToolTip('Custom: your own path (Edit path). Pick a shape to go back to that preset.')
        else:
            shape, self.preset_shape = self.preset_shape, None
            self.shape.removeItem(self.shape.findText('Custom'))
            self.shape.setCurrentText(shape); self.shape.setToolTip('Its shape')
        self.shape.blockSignals(False)

    def _shape_picked(self, *_):
        if self.is_custom() and self.shape.currentText() != 'Custom':
            picked = self.shape.currentText()
            self.set_custom(False); self.shape.setCurrentText(picked)
            if self.on_preset: self.on_preset()


def help_label(text, tip):
    """A row name; its explanation shows when the mouse rests on it (exp.137: no ? buttons,
    the user did not want them)."""
    label=QLabel(text); label.setToolTip(tip)
    return label


class _InputWatch(QObject):
    """exp.204: when you last used the mouse, keyboard or wheel (pre-render waits for it)."""
    KINDS=None

    def __init__(self):
        super().__init__()
        self.last=0.
        from PySide6.QtCore import QEvent
        _InputWatch.KINDS={QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease,QEvent.Type.MouseMove,
                           QEvent.Type.Wheel,QEvent.Type.KeyPress,QEvent.Type.MouseButtonDblClick}

    def eventFilter(self,obj,event):
        if event.type() in _InputWatch.KINDS:
            if event.type()!=event.Type.MouseMove or QApplication.mouseButtons()!=Qt.MouseButton.NoButton:
                self.last=time.perf_counter()
        return False


_WATCH=None


def _input_watch():
    global _WATCH
    if _WATCH is None:
        _WATCH=_InputWatch()
        app=QApplication.instance()
        if app is not None: app.installEventFilter(_WATCH)
    return _WATCH


class Window(SourceEditing,ArtworkWorkflow,QMainWindow):
    def __init__(self):
        super().__init__()
        import os
        font=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'segoeui.ttf'
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))
        QApplication.instance().setFont(QFont('Segoe UI',10))
        self.image_result=None
        self.image_path=None
        self.image_guide=None          # optional line drawing traced instead of the image
        self.ai_engine=None
        self.builder=None
        self.analysis_started=0.
        self.analysis_stage=''
        self.svg_state=None
        self.drawing=None
        self.hand=None
        self.final_image=None
        self.worker=None
        self.font_worker=None
        self.playing=False
        self.position=0
        self.project_title='Sample drawing'
        self.letter_ink_color='#25364a'
        self.letter_bg_color=None
        self.last_letter_bg_index=0
        from history import History
        from project_lifecycle import ProjectChangeTracker
        self.history=History()
        self.project_undo=[];self.project_redo=[]     # element list changes (see record_structure)
        self.project_changes=ProjectChangeTracker()
        self._autosaved_signature=None
        self._closed=False
        self._restoring=False
        self._lines_cache=None
        self.busy=False
        self._preparing=False
        self.preview_sound=None
        self.audio_path=None; self.audio_seconds=None
        self.paint_hand_path=None; self.paint_hand_tip=None
        self.move_hand_path=None
        self.sound_files={'sound_pencil_file':None,'sound_brush_file':None,'sound_eraser_file':None}
        from scenes import DEFAULT_TRANSITION, DEFAULT_TRANSITION_SECONDS
        self.scenes=[dict(state=None,transition=DEFAULT_TRANSITION,
                          transition_seconds=DEFAULT_TRANSITION_SECONDS,name=None,thumb=None)]
        self.scene_index=0
        self._scene_cache={}           # preview of other scenes: id(state) -> prepared scene
        self._camera_key=None; self._camera_path=None
        from preview_cache import SegmentCache
        self.segment_cache=SegmentCache()        # ready-made preview frames, per segment
        try:
            from prerender_dialog import keep_render
            if not keep_render():
                self.segment_cache.clear_disk()      # a render left by a crash: not kept
        except Exception:
            pass
        self._frames=ReadyFrames(self); self._view=None
        self._fp_tokens={}; self._fp_counter=0
        self._prerender_all=False; self._prerender_next=0
        self.overlays=[]               # pictures and titles on top of this scene (overlays.py)
        self.selected_overlay=None
        self.selected_overlays=set()    # exp.117: Ctrl+click chooses more than one
        self.cameras=[]                 # exp.119: the Camera track's clips (camera_clips.py)
        self.background_pieces=[]       # exp.207: the Background row (background_track.py)
        self.video_end=None             # exp.230: the video goes on to here (seconds) after its last element
        self.selected_camera=None
        self.text_hidden=set()          # text tracks hidden from the video
        # Rapid brush-width changes should not synchronously rebuild the entire
        # paint plan for every spinbox/wheel event on the GUI thread.
        self.brush_preview_timer=QTimer(self)
        self.brush_preview_timer.setSingleShot(True)
        self.brush_preview_timer.setInterval(180)
        self.brush_preview_timer.timeout.connect(self.quiet_refresh)
        import applog
        applog.setup()
        applog._on_error.append(self.show_error)
        from studio_workspace import build_workspace
        build_workspace(self,Canvas,BRAND_ICON)
        self.wire_hand_scope()                   # exp.72: Whole video / This element hands
        self.canvas.on_click=self.click_preview
        self.canvas.on_drag=self.drag_picture
        self.canvas.box_provider=self.overlay_box
        self.canvas.transform_provider=self.transform_box; self.canvas.on_transform=self.transform_drag   # exp.28
        self.canvas.angle_provider=self.transform_angle; self.canvas.on_rotate=self.transform_rotate       # exp.61
        self.canvas.on_wheel=self.preview_wheel
        self.canvas.on_double=self.preview_double
        from menus import build_menus
        build_menus(self)
        # exp.112: a new element starts from these settings (as a fresh StrokeScribe has
        # them), not from the element that was being edited.
        from projects import widget_value
        self._fresh_settings={name:widget_value(getattr(self,name)) for name in self.PROJECT_SETTINGS
                              if getattr(self,name,None) is not None}
        self.watch_settings()
        self.update_sound_buttons()
        self.latest_version=None
        self.autosave_timer=QTimer(self)
        self.autosave_timer.setInterval(60000)
        self.autosave_timer.timeout.connect(self.autosave_tick)
        self.autosave_timer.start()
        if not os.environ.get('QT_QPA_PLATFORM')=='offscreen':
            QTimer.singleShot(1200,self.offer_recovery)
            from update_dialog import StartupCheck
            self.update_check=StartupCheck(self)
            self.update_check.found.connect(self.update_found)
            QTimer.singleShot(4000,self.update_check.start)
        # HENRY II 2026-12-04: offline updates. A version installed into this folder writes a
        # ready note (local_update.py); a note newer than this start offers "Restart now".
        import local_update
        self._local_update_stamp=local_update.note_stamp()
        self.local_update_timer=QTimer(self)
        self.local_update_timer.setInterval(4000)
        self.local_update_timer.timeout.connect(self.check_local_update)
        if not os.environ.get('QT_QPA_PLATFORM')=='offscreen':
            self.local_update_timer.start()
        self.use_builtin_hand(refresh=False)
        # Setup level chosen in the setup window (Fast/Balanced/Quality/Max).
        import preflight
        preflight.ensure_ffmpeg_on_path()
        saved=preflight.load_setup()
        if saved['tier']: self.apply_tier(saved['tier'])
        # First launch (or when enabled): show the setup window once the main
        # window is up. Never in headless/offscreen runs such as tests.
        if saved['show_at_startup'] and QApplication.platformName()!='offscreen':
            QTimer.singleShot(400,self.open_setup)
        from engine import import_svg_cached          # exp.130: the sample, kept ready
        self.set_drawing(import_svg_cached(Path(__file__).parent/'samples'/'drawing.svg'))
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        if self.playing: self.timer.start(33)        # exp.10: runs only while playing (see `playing`)
        self.analysis_timer=QTimer(self)
        self.analysis_timer.setInterval(1000)
        self.analysis_timer.timeout.connect(self.update_analysis_elapsed)
        self.reset_history()
        self.project_changes.mark_saved(self.project_state())

    # ---------------------------------------------------------------- theme
    def apply_theme(self,name):
        import theme
        from studio_workspace import wordmark_html
        theme.set_current(name)
        theme.save(theme.current())
        self.setStyleSheet(theme.stylesheet(theme.current(),self.theme_assets))
        self.brand_wordmark.setText(wordmark_html())
        self.update_theme_button()
        self.update_transport_icons()
        if hasattr(self,'refresh_timeline_icons'): self.refresh_timeline_icons()
        self.canvas.update(); self.stage_timeline.update()

    def toggle_theme(self):
        import theme
        self.apply_theme('light' if theme.current()=='dark' else 'dark')

    def update_transport_icons(self):
        import theme
        from studio_workspace import transport_icon
        from PySide6.QtCore import QSize
        c=theme.colors()
        self.play.setIcon(transport_icon('pause' if self.playing else 'play',c['window']))
        self.play.setIconSize(QSize(18,18))
        for button,kind in ((self.to_start,'start'),(self.restart_button,'restart'),(self.to_end,'end')):
            button.setIcon(transport_icon(kind,c['text'] if button.isEnabled() else c['dim']))
            button.setIconSize(QSize(18,18))
        if not hasattr(self,'sound_on'): return
        on=self.sound_on.isChecked()
        self.mute_button.setIcon(transport_icon('sound' if on else 'mute',c['text'] if on else c['dim']))
        self.mute_button.setIconSize(QSize(18,18))
        self.mute_button.setToolTip(('Sound is ON. Click to mute' if on else 'Sound is OFF (muted). Click for sound')
                                    +' — pencil, brush and eraser sounds in the preview and the exported video.')

    def update_theme_button(self):
        import theme
        dark=theme.current()=='dark'
        self.theme_button.setText('☀' if dark else '☾')
        self.theme_button.setToolTip('Switch to light mode' if dark else 'Switch to dark mode')

    # ---------------------------------------------------------- busy state
    def set_busy(self,text,percent=None,detail=''):
        """Loading card on the monitor; the timeline stays locked until ready."""
        self.busy=True
        self.playing=False
        if self.preview_sound is not None: self.preview_sound.stop()
        self.canvas.set_busy(text,percent,detail)
        self.stage_timeline.set_locked(True)
        for button in (self.play,self.restart_button,self.to_start,self.to_end):
            button.setEnabled(False)
        self.update_transport_icons()
        self.timeline_status.setText('Preparing…  the timeline unlocks when ready')
        self.sync_workspace()

    def clear_busy(self):
        self.busy=False
        self.canvas.set_busy(None)
        self.stage_timeline.set_locked(False)
        for button in (self.play,self.restart_button,self.to_start,self.to_end):
            button.setEnabled(True)
        self.update_transport_icons()
        self.timeline_status.setText('')
        self.sync_workspace()

    def show_busy_now(self,text,detail=''):
        """Busy card for work done right here (not in a thread): paint it first."""
        self.set_busy(text,None,detail)
        from PySide6.QtCore import QEventLoop
        self.canvas.repaint()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def ensure_brush_plan(self,options):
        """Build a missing brush plan behind a loading card before showing it."""
        self._plan_waiting=False
        image=options.get('final_image')
        if image is None or self.drawing is None:
            return
        mode=options.get('reveal_mode')
        image_source=getattr(self.drawing,'source_kind',None)=='image'
        if mode in ('adaptive','zigzag','rows','columns','short_zigzag','painter','strokes'):
            self.drawing.paint_method=mode
        elif not image_source:
            return
        from adaptive_hand import plan_ready, plan_for
        bw,sp=options.get('brush_width',.14),options.get('stroke_spacing',.55)
        if plan_ready(self.drawing,image,bw,sp):
            self._plan_deferred=False
            return True
        now=getattr(self,'_plan_now',False); self._plan_now=False
        if getattr(self,'_look_preview',False) and not self.playing and not self.all_scenes() and not now:
            # Adjusting Ink on the page / Colour / Light (exp.100): show the finished
            # picture at once; the brush route is planned on Play, a scrub or Pre-render.
            self._plan_deferred=True
            return 'deferred'
        quiet=getattr(self,'_quiet_plan',False)
        self._quiet_plan=False
        if quiet and self.canvas.frame is not None:
            # Small change (brush width / spacing): plan in the background and
            # keep showing the last picture; no loading card.
            self._plan_deferred=False
            self.plan_in_background(image,bw,sp)
            return False
        if not getattr(self,'_animating',True) and not self.playing and not now and self.canvas.frame is not None:
            # exp.5 (the user: "preparing the brush has to be when the animation will happen,
            # not when you're switching stuff"): a change while paused (another element, a
            # setting, a paint mode) plans the route in the background, without the card; the
            # window keeps working. Play or a scrub before it is done waits for it (card).
            self._plan_deferred=False
            self._plan_waiting=True               # the view is built; the frame waits for the route
            self.plan_in_background(image,bw,sp)
            return 'background'
        self._plan_deferred=False                 # planned now (here or in the background)
        self._preparing=True
        try:
            self.show_busy_now('Preparing brush route',
                               'Planning how the hand paints the colours…')
            try:
                plan_for(self.drawing,image,bw,sp)
            except ValueError as exc:
                # E.g. Ink on the page made the whole picture see-through: nothing to paint.
                # Say so instead of stopping the preview (exp.100).
                self.status.setText('Nothing to paint: '+str(exc)[:160])
        finally:
            self._preparing=False
            self.clear_busy()
        return True

    def plan_in_background(self,image,bw,sp):
        # exp.5: the paint mode and the pencil pass too (a mode change plans in the background
        # now; the same picture with another mode is another route)
        from adaptive_hand import pencil_key
        key=(id(self.drawing),image.cacheKey(),round(bw,4),round(sp,4),
             getattr(self.drawing,'paint_method','adaptive'),pencil_key(self.drawing))
        worker=getattr(self,'plan_worker',None)
        if worker is not None and worker.isRunning():
            self._plan_pending=True
            return
        if getattr(self,'_plan_key',None)==key and worker is not None:
            return
        self._plan_key=key; self._plan_pending=False
        self.plan_worker=PlanWorker(self.drawing,image,bw,sp)
        self.plan_worker.finished.connect(self.plan_finished)
        self.timeline_status.setText('Updating the brush route…')
        self.plan_worker.start()

    def plan_finished(self):
        self.timeline_status.setText('')
        if getattr(self,'_plan_pending',False):
            self._quiet_plan=True
        self.refresh()

    def prepare_eraser(self,*args):
        """Choosing an eraser style: plan it now behind the loading card."""
        if self._preparing or not self.drawing or not self.erase_mode.currentIndex():
            self.refresh(); return
        options=self.preview_options()
        if options is None or not options.get('erase'):
            self.refresh(); return
        from frame_render import split_erase, erase_setup
        opts,erase,_,_=split_erase(self.drawing,1.,options)
        self._preparing=True
        try:
            self.show_busy_now('Preparing the eraser','Finding where the picture is…')
            erase_setup(self.drawing,opts,erase)
        except Exception as exc:
            import applog; applog.error('Eraser could not be prepared',exc)
            self.status.setText('Eraser could not be prepared: '+str(exc)[:160])
        finally:
            self._preparing=False
            self.clear_busy()
        self.refresh()

    def preview_options(self):
        """The options the preview renders with (preview size, hand scale compensated)."""
        if not self.drawing: return None
        options=self.options()
        options.pop('fps',None)
        options['hand_scale']/=options['artwork_scale']
        ratio=options['height']/options['width']
        options['width']=960; options['height']=round(960*ratio)
        options['ghost']=.22
        return options

    def open_setup(self):
        """Setup & system check window (also opened from the ⚙ button)."""
        from setup_wizard import SetupDialog
        dialog=SetupDialog(self)
        dialog.tier_applied.connect(self.apply_tier)
        dialog.exec()
    def apply_tier(self,tier):
        """Use the chosen level's Line art detail for imported images."""
        import preflight
        settings=preflight.TIERS.get(tier)
        if not settings: return
        self.image_detail.setCurrentIndex(('low','medium','high','max').index(settings['detail']))
        self.setup_tier=tier
        if hasattr(self,'status'):
            self.status.setText(f'Setup level: {settings["label"]}  •  '
                                f'Line art detail {settings["detail"].title()}')
    def open_export(self):
        """Export Animation (top right): opens the Export panel, also when the right panel
        is closed (exp.126: it only changed the hidden panel's page, so nothing happened)."""
        from studio_workspace import TABS
        if hasattr(self,'show_right_panel'):
            self.show_right_panel('export')
        else:
            self.inspector_tabs.setCurrentIndex(TABS['export'])
        self.export.setFocus()



    def show_quick_help(self):
        QMessageBox.information(self,'StrokeScribe Studio — Quick help',
            '1. Use the Source panel (right) or the File menu to import SVG or image artwork.\\n'
            '2. For text, open the Handwriting panel (left), choose a font and Animate lettering.\\n'
            '3. Use the right rail for Source, Animation, Hand, Sound and Export.\\n'
            '4. Use the timeline to preview and the Export Animation button to render.\\n'
            'Undo and Redo apply to stroke-order changes.')

    def update_project_title(self,name):
        self.project_title=str(name or 'Untitled artwork')
        short=self.project_title if len(self.project_title)<=27 else self.project_title[:24]+'…'
        self.project_menu.setText('▣  '+short+'  ▾')
        self.project_menu.setToolTip('Current artwork: '+self.project_title)

    # ------------------------------------------------ undo / redo (everything)
    def next_seq(self):
        """A number that grows with every recorded change (orders element and project undo)."""
        self._undo_seq=getattr(self,'_undo_seq',0)+1
        return self._undo_seq

    def snapshot(self):
        import json
        from history import EXTRA_NAMES
        d=self.drawing
        extras={n:getattr(d,n) for n in EXTRA_NAMES if d is not None and hasattr(d,n)}
        return {'settings':self.settings_state(),
                'strokes':tuple(self.drawing.strokes) if self.drawing else (),
                'source':self.source_snapshot(),
                'extras':extras,
                'seq':self.next_seq()}

    def reset_history(self):
        if hasattr(self,'history_timer'): self.history_timer.stop()
        self.history.reset(self.snapshot())
        self.update_history_controls()

    def note_change(self,*args):
        """A setting changed: remember it once the user pauses (one undo step per edit)."""
        if self._restoring or not hasattr(self,'history_timer'): return
        self.project_changes.mark_changed()
        self.history_timer.start()

    def commit_history(self):
        if self._restoring: return
        self.history_timer.stop()
        if self.history.record(self.snapshot()):
            self.project_changes.mark_changed()
            self.project_redo.clear()                # a new change: nothing to redo any more
            if self.prune_hand_links():              # exp.245: e.g. the next element lost its hand
                QTimer.singleShot(0,self.refresh)
        self.update_history_controls()

    # ---------------------------------------------- project undo (elements added, deleted, moved)
    def structure_copy(self):
        """The element list as it is now, with the element being edited saved into it."""
        scenes=[dict(s) for s in self.scenes]
        if self.drawing is not None and 0<=self.scene_index<len(scenes):
            if self.history_timer.isActive(): self.commit_history()
            scenes[self.scene_index]['state']=self.scene_state()
            scenes[self.scene_index]['history']=self.history
        return scenes,self.scene_index

    def record_structure(self,label):
        """Remember the element list before a change to it (add, delete, move, transition)."""
        if self._restoring or not getattr(self,'drawing',None): return
        scenes,index=self.structure_copy()
        import copy
        self._share_unchanged(scenes,index)          # exp.42: no second copy of an unchanged element
        self.project_undo.append((self.next_seq(),scenes,index,label,self._extras_copy()))
        del self.project_undo[:-30]
        self.project_redo.clear(); self.history.redo_stack.clear()
        self.update_history_controls()

    def _share_unchanged(self,scenes,index):
        """exp.42 (the user: a lot of memory): each undo step kept a whole new copy of the element
        being edited (a traced drawing: about 9 MB of numbers), even when the change was a text or
        a camera clip. The parts of it that are the same as in the step before are shared."""
        if not self.project_undo or not 0<=index<len(scenes): return
        new=scenes[index].get('state')
        prev=self.project_undo[-1][1]
        if not isinstance(new,dict): return
        for old_scene in prev:
            old=old_scene.get('state') if isinstance(old_scene,dict) else None
            if not isinstance(old,dict) or old is new: continue
            for key,value in new.items():
                if key in old and old[key] is not value and isinstance(value,(dict,list)):
                    try:
                        if old[key]==value: new[key]=old[key]
                    except Exception:
                        pass
            if prev.index(old_scene)==self.project_undo[-1][2]: break

    def _extras_copy(self):
        """The video's own clips (texts, camera clips) kept with a project undo step."""
        import copy
        return {'titles':copy.deepcopy(self.overlays),'cameras':copy.deepcopy(getattr(self,'cameras',[])),
                'background_pieces':copy.deepcopy(getattr(self,'background_pieces',[])),
                'video_end':getattr(self,'video_end',None)}

    def restore_structure(self,scenes,index,titles=None):
        from history import History
        self.playing=False
        # exp.36 (the user: the playhead jumped back on Ctrl+Z): an undo / redo leaves the playhead
        # where it is, like Filmora (entering the element put it at the element's start)
        try:
            keep=(self.all_scenes(),self.video_seconds(),self.scene_index,self.position)
        except Exception:
            keep=None
        if titles is not None:
            import copy
            extras=titles if isinstance(titles,dict) else {'titles':titles}
            self.overlays=copy.deepcopy(extras.get('titles') or [])
            if 'cameras' in extras: self.cameras=copy.deepcopy(extras['cameras'] or [])
            if 'background_pieces' in extras: self.background_pieces=copy.deepcopy(extras['background_pieces'] or [])
            if 'video_end' in extras: self.video_end=extras['video_end']         # exp.230
            if not any(o.get('id')==self.selected_overlay for o in self.overlays): self.selected_overlay=None
            if not any(c.get('id')==getattr(self,'selected_camera',None) for c in self.cameras): self.selected_camera=None
        self.scenes=[dict(s) for s in scenes]
        self._scene_cache={}; self._base_cache=OrderedDict()
        self.scene_index=-1
        self.history=History()
        self._enter_scene(index)
        self.fill_scenes()
        if keep is not None:
            whole,seconds,old_index,fraction=keep
            try:
                self.__dict__.pop('_memo',None)
                if whole and self.all_scenes():
                    self.position=max(0.,min(1.,seconds/max(1e-6,self.video_length())))
                elif old_index==index:
                    self.position=max(0.,min(1.,fraction))
            except Exception:
                pass
        self.refresh()

    def _project_step(self,from_stack,to_stack,verb):
        seq,scenes,index,label,*rest=from_stack.pop()
        here,here_index=self.structure_copy()
        import copy
        to_stack.append((seq,here,here_index,label,self._extras_copy()))
        self.restore_structure(scenes,index,rest[0] if rest else None)
        self.project_changes.mark_changed()
        self.status.setText(f'{verb}: {label}')
        self.update_history_controls()

    def _stash_history(self):
        """Leaving an element: its undo history stays with it (it comes back with it)."""
        from history import History
        if 0<=self.scene_index<len(self.scenes):
            if self.history_timer.isActive(): self.commit_history()
            self.scenes[self.scene_index]['history']=self.history
        self.history=History()

    def watch_settings(self):
        """Every setting control feeds the undo history."""
        from PySide6.QtWidgets import QAbstractButton
        self.history_timer=QTimer(self)
        self.history_timer.setSingleShot(True); self.history_timer.setInterval(450)
        self.history_timer.timeout.connect(self.commit_history)
        for name in self.PROJECT_SETTINGS:
            widget=getattr(self,name,None)
            if isinstance(widget,QComboBox): widget.currentIndexChanged.connect(self.note_change)
            elif isinstance(widget,(QSpinBox,QDoubleSpinBox)): widget.valueChanged.connect(self.note_change)
            elif isinstance(widget,QAbstractButton): widget.toggled.connect(self.note_change)

    def update_history_controls(self):
        self.undo_button.setEnabled(self.history.can_undo() or bool(self.project_undo))
        self.redo_button.setEnabled(self.history.can_redo() or bool(self.project_redo))

    def _setting_names(self,names):
        from projects import widget_value  # noqa: F401
        pretty=[]
        for n in names[:3]:
            if n in ('seq',): continue
            pretty.append(n.replace('_',' ').replace('picture x','position X').replace('picture y','position Y'))
        more=len(names)-3
        return ', '.join(pretty)+(f' and {more} more' if more>0 else '')

    def undo(self):
        """Undo the latest change: of this element, or to the element list (whichever came last)."""
        if self.history_timer.isActive(): self.commit_history()
        element=self.history.current.get('seq',0) if self.history.can_undo() and self.history.current else -1
        project=self.project_undo[-1][0] if self.project_undo else -1
        if element<0 and project<0:
            self.status.setText('Nothing to undo.'); return
        if project>element:
            self._project_step(self.project_undo,self.project_redo,'Undone'); return
        from history import changed_settings
        before=self.history.current
        self.restore(self.history.undo())
        names=changed_settings(before,self.history.current)
        self.status.setText('Undone'+(f': {self._setting_names(names)}' if names else '')+'  •  Ctrl+Y redoes it')

    def redo(self):
        if self.history_timer.isActive(): self.commit_history()
        element=self.history.redo_stack[-1].get('seq',0) if self.history.can_redo() else -1
        project=self.project_redo[-1][0] if self.project_redo else -1
        if element<0 and project<0:
            self.status.setText('Nothing to redo.'); return
        if project>element:
            self._project_step(self.project_redo,self.project_undo,'Redone'); return
        from history import changed_settings
        before=self.history.current
        self.restore(self.history.redo())
        names=changed_settings(before,self.history.current)
        self.status.setText('Redone'+(f': {self._setting_names(names)}' if names else ''))

    # Older names (stroke order only) kept for compatibility.
    def undo_stroke_order(self): self.undo()
    def redo_stroke_order(self): self.redo()

    def restore(self,snapshot):
        if snapshot is None: return
        from projects import set_widget_value,widget_value
        self._restoring=True
        source_changed=snapshot.get('source') is not self.source_snapshot()
        # exp.243 (the user: Ctrl+Z put Edge fade back but its bar stayed; an undone Animation
        # change left the painting as it was): every control is set first, then each one that
        # changed tells the window, exactly as if it had been changed by hand (its bar moves,
        # its panel rows and the picture follow). The undo history ignores these.
        watched=[n for n in dict.fromkeys((*self.PROJECT_SETTINGS,*__import__('picture_look').DEFAULTS))
                 if getattr(self,n,None) is not None]
        before={n:widget_value(getattr(self,n)) for n in watched}
        try:
            self.restore_source_snapshot(snapshot.get('source'))
            settings=snapshot['settings']
            # Older snapshots lack appearance controls. Revert to their
            # historical full-opacity, no-cleanup defaults when switching.
            for name,default in (('artwork_opacity',100),('paper_cleanup',False),
                                 ('paper_tolerance',22),('paper_softness',8),('move_hand',False),
                                 ('entrance_part','The whole picture'),('paint_look','Classic'),('pencil_first','Off'),('paint_finish','Off'),
                                 ('loop_style','None'),
                                 *__import__('picture_look').DEFAULTS.items()):
                if name not in settings:
                    widget=getattr(self,name,None)
                    if widget is not None:
                        widget.blockSignals(True)
                        set_widget_value(widget,default)
                        widget.blockSignals(False)
            if 'paint_left_handed' not in settings:      # older snapshots: one switch for both hands
                settings=dict(settings,paint_left_handed=bool(settings.get('left_handed',False)))
            for name in self.PROJECT_SETTINGS:
                widget=getattr(self,name,None)
                if widget is None or name not in settings: continue
                widget.blockSignals(True); set_widget_value(widget,settings[name]); widget.blockSignals(False)
            import ui_sections; ui_sections.sync_all(self)      # exp.20: switched sections follow
            if settings.get('audio_path')!=self.audio_path:
                self.set_audio(settings.get('audio_path'),refresh=False)
            self.paint_hand_path=settings.get('paint_hand_path')
            self.eraser_hand_path=settings.get('eraser_hand_path')
            self.paint_hand_tip=settings.get('paint_hand_tip')
            self.update_paint_hand_label()
            self.move_hand_path=settings.get('move_hand_path')
            self.update_move_hand_label()
            for key in self.sound_files: self.sound_files[key]=settings.get(key)
            self.update_sound_buttons()
            self.canvas.set_background(self.preview_background.currentIndex())
            self.preserve_colors.setEnabled(self.image_animation.currentIndex()==0)
            if self.drawing is not None and snapshot['strokes']:
                selected=set(id(s) for s in self.selected_strokes())
                self.drawing.strokes=list(snapshot['strokes'])
                self.fill_order(keep=selected)
            if self.drawing is not None and 'extras' in snapshot:
                from history import EXTRA_NAMES
                extras=snapshot['extras'] or {}
                for name in EXTRA_NAMES:
                    if name in extras: setattr(self.drawing,name,extras[name])
                    elif hasattr(self.drawing,name): delattr(self.drawing,name)
                self.update_painter_parts()
            held=getattr(self,'_suspend_refresh',False); self._suspend_refresh=True
            try:
                for name in watched:
                    if widget_value(getattr(self,name))!=before[name]:
                        self._tell_changed(getattr(self,name))
            finally:
                self._suspend_refresh=held
        finally:
            self._restoring=False
        self.update_history_controls()
        if source_changed:
            self.scenes[self.scene_index]['thumb']=None
            self.fill_scenes()
        self.sync_workspace();self.refresh()

    @staticmethod
    def _tell_changed(widget):
        """Send a control's own change signal (after it was set with its signals blocked)."""
        from PySide6.QtWidgets import QAbstractButton,QComboBox,QDoubleSpinBox,QSpinBox
        try:
            if isinstance(widget,QComboBox):
                widget.currentIndexChanged.emit(widget.currentIndex())
            elif isinstance(widget,(QSpinBox,QDoubleSpinBox)):
                widget.valueChanged.emit(widget.value())
            elif isinstance(widget,QAbstractButton):
                widget.toggled.emit(widget.isChecked())
        except Exception as exc:
            import applog; applog.error('Undo: telling a control it changed',exc)

    # ------------------------------------------------ lines: select and edit
    def fill_order(self,keep=(),current=None):
        """Rebuild the line list (each item holds its stroke)."""
        from history import describe
        self.order.blockSignals(True)
        self.order.clear()
        if self.drawing:
            for stroke in self.drawing.strokes:
                item=QListWidgetItem(describe(stroke))
                item.setData(Qt.ItemDataRole.UserRole,stroke)
                self.order.addItem(item)
                if id(stroke) in keep: item.setSelected(True)
            if current is not None and 0<=current<self.order.count():
                self.order.setCurrentRow(current,QItemSelectionModel.SelectionFlag.NoUpdate)
        self.order.blockSignals(False)
        self.lines_selected()

    def selected_rows(self):
        return sorted(self.order.row(item) for item in self.order.selectedItems())

    def selected_strokes(self):
        if not self.drawing: return []
        return [self.drawing.strokes[i] for i in self.selected_rows() if i<len(self.drawing.strokes)]

    def lines_selected(self):
        """Selection changed: show its pace/pause and outline it on the preview."""
        strokes=self.selected_strokes()
        for widget in (self.reverse_button,self.delete_button,self.line_pace,self.line_pause):
            widget.setEnabled(bool(strokes))
        if strokes:
            from stroke_timing import pace_name
            self.line_pace.blockSignals(True); self.line_pause.blockSignals(True)
            self.line_pace.setCurrentText(pace_name(getattr(strokes[0],'pace',1.)))
            self.line_pause.setValue(float(getattr(strokes[0],'pause',0.) or 0.))
            self.line_pace.blockSignals(False); self.line_pause.blockSignals(False)
        self.update_highlight()

    def preview_lines(self,options=None):
        """Every line as a polyline in preview-frame pixels (Artwork size and camera applied)."""
        if not self.drawing or self.canvas.frame is None: return []
        from motion import strokes_on_canvas
        w,h=self.canvas.frame.width(),self.canvas.frame.height()
        scale=self.artwork_size.value()/100.
        key=(tuple(id(s) for s in self.drawing.strokes),w,h,scale)
        if self._lines_cache is None or self._lines_cache[0]!=key:
            self._lines_cache=(key,strokes_on_canvas(self.drawing,w,h,scale))
        lines=self._lines_cache[1]
        ox,oy=self.picture_x.value()/100.*w,self.picture_y.value()/100.*h
        if ox or oy:
            lines=[[(x+ox,y+oy) for x,y in line] for line in lines]
        camera=self._camera_path if self.camera.currentIndex() else None
        if camera is not None:
            z,cx,cy=camera.at(self.position)
            if z>1.0001:
                vw,vh=w/z,h/z
                left=min(max(0.,cx*w-vw/2),w-vw); top=min(max(0.,cy*h-vh/2),h-vh)
                lines=[[((x-left)*z,(y-top)*z) for x,y in line] for line in lines]
        return lines

    def update_highlight(self):
        rows=self.selected_rows()
        lines=self.preview_lines() if rows else []
        self.canvas.highlight=[lines[i] for i in rows if i<len(lines)]
        self.canvas.update()

    def line_at(self,x,y,tolerance=14.):
        """Index of the line nearest to (x, y) in preview pixels, or None."""
        import numpy as np
        best,best_d=None,tolerance*self.canvas.frame.width()/max(1.,self.canvas.picture_rect().width())
        for i,line in enumerate(self.preview_lines()):
            if not line: continue
            pts=np.asarray(line,float)
            if len(pts)==1:
                d=float(np.hypot(*(pts[0]-(x,y))))
            else:
                a,b=pts[:-1],pts[1:]; ab=b-a
                t=np.clip(((x-a[:,0])*ab[:,0]+(y-a[:,1])*ab[:,1])/np.maximum((ab**2).sum(1),1e-9),0,1)
                d=float(np.hypot(a[:,0]+ab[:,0]*t-x,a[:,1]+ab[:,1]*t-y).min())
            if d<best_d: best,best_d=i,d
        return best

    # ------------------------------------------------------------ overlays
    def scene_seconds(self):
        from frame_render import timeline_seconds
        view=getattr(self,'_view',None)
        if (self._playing and view is not None and not view['all']
                and view['token']==self._view_token()):
            # exp.10: during playback, the element's length the preview already worked out
            # (the same timeline_seconds); rebuilding all settings for it, up to five times a
            # frame, was a quarter of the playback time
            return view['length']
        return timeline_seconds(self.drawing,self.options()) if self.drawing else 4.

    def video_seconds(self):
        """The playhead in seconds of the whole video (This element: where it is in it)."""
        try:
            if self.all_scenes() or self.board_mode():
                return self.position*self.timeline_layout().total
            start=self.element_start() if len(self.scenes)>1 else 0.
            return start+self.position*self.scene_seconds()
        except Exception:
            return 0.

    def video_length(self):
        try:
            return self.timeline_layout().total if len(self.scenes)>1 else self.scene_seconds()
        except Exception:
            return self.scene_seconds()

    def add_overlay(self,item):
        """Put a new text / picture on top at the playhead (on a free track)."""
        import overlays
        if not self.all_scenes() and len(self.scenes)>1:
            # exp.189: texts belong to the whole video: add them there (at this element's moment)
            seconds=self.video_seconds()
            self.preview_scope.setCurrentIndex(1); QApplication.processEvents()
            try: self.position=min(1.,max(0.,seconds/max(1e-6,self.video_length())))
            except Exception: pass
        total=max(.5,self.video_length())
        start=min(max(0.,self.video_seconds()),max(0.,total-.5))
        if self.position>=.999: start=0.
        item['start']=round(start,2); item['duration']=round(max(.5,min(3.,total-start)),2)
        # exp.118: a text sits on a track like an element: the first free track above the
        # elements shown at that time (so it is seen on top of them).
        end=overlays.end_of(item)
        busy=[int(o.get('track',0)) for o in self.overlays if overlays.end_of(o)>item['start'] and o['start']<end]
        try:
            lay=self.timeline_layout()
            playing=[it.track for it in lay.items if it.end>item['start'] and it.start<end]
            busy+=playing
            lowest=max(playing)+1 if playing else 0
        except Exception:
            lowest=1
        item['track']=next(t for t in range(lowest,lowest+40) if t not in busy)
        self.record_structure('add '+{'text':'text','sticker':'sticker'}.get(item.get('kind'),'picture on top'))
        self.overlays.append(item)
        self.project_changes.mark_changed()
        self.selected_overlay=item['id']; self.selected_overlays={item['id']}
        if self.board_mode(): self.preview_scope.setCurrentIndex(1)
        self.refresh()
        return item

    def sync_titles_timeline(self,force=False):
        """The texts on the timeline: in seconds of the whole video; in This element the
        timeline starts where the element starts."""
        tl=self.stage_timeline
        try:
            offset=0. if (self.all_scenes() or len(self.scenes)<2) else -self.element_start()
        except Exception:
            offset=0.
        key=(offset,tuple(id(o) for o in self.overlays),self.selected_overlay,self.all_scenes())
        if force or key!=getattr(self,'_titles_key',None):
            self._titles_key=key
            tl.title_offset=offset
            tl.text_hidden=set(getattr(self,'text_hidden',set()))
            # exp.189 (the user: in This element only that element): the video's texts and
            # erasers are on the Whole video timeline only.
            alone=not self.all_scenes() and len(self.scenes)>1
            tl.set_overlays([] if alone else self.overlays,self.selected_overlay)
            tl.selected_overlays=set(getattr(self,'selected_overlays',set()))
            self.fill_rest_hand_panel()                 # SPEC-001

    # ------------------------------------------------------------ camera track (exp.119)
    def add_camera_at(self,kind,seconds):
        """exp.128: double-click on a camera row of the timeline: a camera there."""
        if kind=='rest':                     # SPEC-001: the Resting hand row: a resting hand clip there
            try: self.position=min(1.,max(0.,float(seconds)/max(1e-6,self.video_length())))
            except Exception: pass
            return self.add_rest_hand_clip()
        if kind=='hand':                     # exp.148: the Hand row: what the hand does there
            from PySide6.QtWidgets import QMenu
            from PySide6.QtGui import QCursor
            menu=QMenu(self)
            menu.addAction('Hand leaves the picture',lambda: self.add_camera_clip('Hand leaves',at=seconds))
            menu.addAction('Hide the hand',lambda: self.add_camera_clip('Hand hidden',at=seconds))
            menu.addAction('Move the hand (Hand motion)',lambda: self.add_camera_clip('Hand motion',at=seconds))
            return menu.exec(QCursor.pos())
        if kind: return self.add_camera_clip(kind,at=seconds)
        return self.add_camera_menu(None,at=seconds)

    def add_camera_menu(self,button=None,at=None):
        """'+ Camera': what the camera does (exp.121)."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QCursor
        menu=self.camera_menu(at)
        where=button.mapToGlobal(button.rect().bottomLeft()) if button is not None else QCursor.pos()
        menu.exec(where)

    def camera_menu(self,at=None):
        from PySide6.QtWidgets import QMenu
        from camera_clips import MENU as MOVING, CUSTOM, FIXED      # exp.142: zoom in, zoom out
        menu=QMenu(self)
        # exp.136 (the user): the fixed camera is the one of the elements; + Add camera adds
        # moving cameras (they go, stay, and come back).
        for kind in MOVING:
            menu.addAction(kind,lambda kind=kind: self.add_camera_clip(kind,at=at))
        return menu

    def find_camera(self,cid):
        if any('in_s' not in c or c.get('kind') in ('Custom',__import__('camera_clips').CUSTOM)
               or (c.get('kind')=='Zoom out' and not float(c.get('out_s',0) or 0)) for c in getattr(self,'cameras',[])):
            import camera_clips                          # exp.124: in / hold / back
            for c in self.cameras: camera_clips.upgrade(c)
        return next((c for c in getattr(self,'cameras',[]) if c.get('id')==cid),None)

    def camera_moves(self):
        """The transitions' times, (start, end), in seconds of the whole video."""
        try:
            return [(m.start,m.end) for m in self.timeline_layout().moves]
        except Exception:
            return []

    def camera_editing(self):
        """A camera clip chosen: the preview shows the page without that clip, with a frame
        where it takes the camera (drag it, wheel to zoom)."""
        cid=getattr(self,'selected_camera',None)
        if not cid or not self.all_scenes(): return False
        # exp.231 (the user: with a Hand motion chosen, the zoom out was gone): a hand clip is
        # not a camera to aim: the cameras keep working while it is chosen
        import camera_clips
        clip=self.find_camera(cid)
        return not (clip is not None and clip.get('kind') in camera_clips.HAND_KINDS)

    def live_clips(self):
        """The camera clips the preview uses (exp.125: all but the one being aimed)."""
        clips=[c for c in (getattr(self,'cameras',None) or ()) if not c.get('off')]   # exp.208: E switches a clip off
        if self.camera_editing():
            # exp.128: aiming a clip, the preview shows the page as it is without camera
            # clips (the frame you drag is where the camera goes on that page).
            clips=[]
        return clips

    def video_camera(self,k,base,total=None):
        """Element k's camera in the whole video: its own camera with the camera clips."""
        clips=self.live_clips()
        if not clips: return base
        import camera_clips
        try:
            lay=self.timeline_layout()
            item=lay.items[k]
        except Exception:
            return base
        return camera_clips.wrap(base,item.start,clips,[(m.start,m.end) for m in lay.moves],
                                 item.length if total is None else total)

    def cameras_signature(self,a=None,b=None):
        """The camera clips that touch the stretch of the video from a to b seconds (exp.125:
        changing a clip makes only its own stretch of ready frames old, not the whole video)."""
        import camera_clips
        clips=self.live_clips()
        if a is not None and b is not None:
            moves=self.camera_moves() if any(camera_clips.fixed(c) for c in clips) else []
            clips=[c for c in clips if float(c['start'])<=b+1e-6 and camera_clips.until(c,moves,clips)>=a-1e-6]
        return camera_clips.signature(clips)

    def segment_span(self,where,k):
        """(start, end) in seconds of the whole video of an element (where='scene') or of the
        camera move after it ('join')."""
        try:
            lay=self.timeline_layout()
            if where=='scene':
                it=lay.items[k]; return it.start,it.end
            m=next(m for m in lay.moves if m.k==k); return m.start,m.end
        except Exception:
            return None,None

    def sync_camera_timeline(self):
        tl=self.stage_timeline
        import camera_clips as _cc
        _cc.assign_lanes(getattr(self,'cameras',[]))
        tl.cam_clips=list(getattr(self,'cameras',[]))
        moves=self.camera_moves() if tl.cam_clips else []
        import camera_clips
        tl.cam_holds={c['id']:min(camera_clips.until(c,moves,tl.cam_clips),self.video_length() if tl.cam_clips else 0.)
                      for c in tl.cam_clips}
        tl.selected_camera=getattr(self,'selected_camera',None)
        tl.hand_under=self.hand_under.isChecked() if hasattr(self,'hand_under') else False     # exp.155
        tl.hand_marks=self.hand_marks()                 # exp.147
        tl.sticker_hand_marks=self.sticker_hand_marks()  # exp.30: the hand drawing a sticker, on the same row
        lanes=tl._cam_lane_count()
        if lanes!=getattr(tl,'_cam_lanes_seen',None):     # exp.136: more Moving camera rows
            tl._cam_lanes_seen=lanes; tl._fit_height()
        tl.update()

    def add_camera_clip(self,kind='Zoom in',at=None):
        """A camera clip at the playhead (or at `at` seconds) on the Camera track (whole video)."""
        import camera_clips
        if not self.drawing: return None
        if len(self.scenes)>1 and not self.all_scenes(): self.preview_scope.setCurrentIndex(1)
        # exp.38 (the user: it went to 0 with the playhead at the end): at the playhead; where
        # there is no room left it ends at the end of the video
        start=float(at) if at is not None else self.video_seconds()
        total=max(.5,self.video_length())
        clip=camera_clips.new_clip(kind,0.)
        clip['start']=round(max(0.,min(start,total-float(clip.get('duration') or .5))),2)
        if kind in camera_clips.HAND_KINDS:              # exp.147/148: on the Hand row
            clip['side']='Right'
            if kind in (camera_clips.HAND,camera_clips.MOVE) and hasattr(self,'hand_rest') and not self.hand_rest.isChecked():
                self.hand_rest.setChecked(True)          # it moves the waiting hand
        elif not camera_clips.fixed(clip):                # exp.138: a free Moving camera row
            clip['lane']=camera_clips.free_lane(self.cameras,float(clip['start']),camera_clips.until(clip))
        self.record_structure('add camera clip')
        self.cameras.append(clip)
        self.project_changes.mark_changed()
        self.select_camera(clip['id'])
        if hasattr(self,'show_left_panel'): self.show_left_panel('camera')
        if kind==camera_clips.MOVE:
            self.status.setText(f'Hand motion at {clip["start"]:.1f} s. Double-click it to shape it.')   # exp.38: shorter
        elif kind==camera_clips.FIXED:
            self.status.setText(f'Reframe at {clip["start"]:.1f} s: the camera goes there and stays. Drag the frame on '
                                'the preview to choose where; double-click it on the timeline for its settings.')
        else:
            self.status.setText(f'Camera clip "{kind}" added at {clip["start"]:.1f} s: the camera goes in, stays, and comes '
                                'back. Drag the frame on the preview to choose where it looks.')
        return clip

    def select_camera(self,cid):
        """A camera clip chosen ('' / None: none). Choosing it leaves the texts."""
        cid=cid or None
        if cid and (self.selected_overlay or getattr(self,'selected_overlays',None)):
            self.selected_overlay=None; self.selected_overlays=set(); self.sync_titles_choice()
        self.selected_camera=cid
        self.fill_camera_panel()
        self.sync_camera_timeline()
        self.refresh()

    def move_camera_clip(self,cid,start,length):
        clip=self.find_camera(cid)
        if clip is None: return
        if getattr(self,'_cam_recorded',None)!=cid:
            self.record_structure('move camera clip'); self._cam_recorded=cid
        import camera_clips
        old=float(clip['start'])
        if camera_clips.fixed(clip) and abs(float(start)-old)>1e-3:
            # exp.168 (the user): a fixed camera moved along the timeline moves everything
            # after it (elements, cameras, texts) by the same time.
            self.push_after(old,float(start)-old)
            self.fill_scenes()
        clip['start'],clip['duration']=round(float(start),2),round(max(.4,float(length)),2)
        camera_clips.fit(clip)
        self.project_changes.mark_changed()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def move_camera_lane(self,cid,lane):
        """exp.138: a moving camera dragged onto another row (the higher row wins)."""
        clip=self.find_camera(cid)
        if clip is None or int(clip.get('lane',0) or 0)==int(lane): return
        if getattr(self,'_cam_recorded',None)!=cid:
            self.record_structure('move camera clip'); self._cam_recorded=cid
        clip['lane']=max(0,int(lane))
        self.project_changes.mark_changed()
        self.sync_camera_timeline(); self.refresh()

    def camera_clip_done(self,cid):
        self._cam_recorded=None

    def edit_camera_clip(self,cid):
        import camera_clips
        clip=self.find_camera(cid)
        if clip is not None and camera_clips.fixed(clip):
            return self.edit_fixed_camera(cid)
        if clip is not None and clip.get('kind')==camera_clips.MOVE:
            return self.edit_hand_motion(cid)
        if clip is not None and clip.get('kind') in camera_clips.HAND_KINDS:
            return self.edit_hand_clip(cid)
        if clip is not None:
            return self.edit_moving_camera(cid)

    def edit_moving_camera(self,cid):
        """exp.136 (the user): double-click a moving camera: its own window, like the fixed
        ones (short words, a ? for each)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QDoubleSpinBox
        import camera_clips
        clip=self.find_camera(cid)
        if clip is None: return
        dialog=QDialog(self); dialog.setWindowTitle('Moving camera')
        form=QFormLayout(dialog)
        kinds=list(camera_clips.MENU)+([clip['kind']] if clip.get('kind') not in camera_clips.MENU else [])
        kind=QComboBox(); kind.addItems(kinds)
        kind.setCurrentIndex(kinds.index(clip['kind']) if clip.get('kind') in kinds else 0)
        form.addRow(help_label('Kind','Zoom in: goes close to the place below, stays, and comes back.\n'
                               'Zoom out: starts close at the place below and opens out.'),kind)
        def number(value,low,high):
            box=QDoubleSpinBox(); box.setRange(low,high); box.setSingleStep(.1); box.setDecimals(1)
            box.setSuffix(' s'); box.setValue(float(value)); return box
        a,b=float(clip.get('in_s',1.2)),float(clip.get('out_s',1.2))
        start=number(clip['start'],0,3600)
        go=number(a,.1,30); stay=number(max(0.,float(clip['duration'])-a-b),0,600); back=number(b,.1,30)
        form.addRow(help_label('Starts','When it begins (seconds of the video).'),start)
        form.addRow(help_label('Going','How long it takes to get there. Longer = slower.'),go)
        form.addRow(help_label('Stays','How long it stays there.'),stay)
        form.addRow(help_label('Back','How long it takes to come back. Longer = slower.'),back)
        # exp.157/158 (the user): where the zoom goes: how close and the X / Y of the middle of
        # the view, on sliders; the dashed frame on the preview moves while you slide.
        from PySide6.QtWidgets import QSlider, QHBoxLayout, QWidget
        z0,x0,y0=tuple(clip.get('to') or (1.6,.5,.5))
        original_to=tuple(clip.get('to') or (1.6,.5,.5))
        def slider(low,high,value,text):
            box=QWidget(); hl=QHBoxLayout(box); hl.setContentsMargins(0,0,0,0)
            bar=QSlider(Qt.Orientation.Horizontal); bar.setRange(low,high); bar.setValue(int(round(value)))
            bar.setMinimumWidth(180)
            label=QLabel(); label.setMinimumWidth(48)
            bar.valueChanged.connect(lambda v: label.setText(text(v))); label.setText(text(bar.value()))
            hl.addWidget(bar,1); hl.addWidget(label)
            return box,bar
        # exp.159: from far away (.2 x: the page small in the middle) to very close (10 x)
        close_row,close=slider(20,1000,float(z0)*100,lambda v: f'{v/100:.2f} x')
        x_row,px=slider(0,100,float(x0)*100,lambda v: f'{v} %')
        y_row,py=slider(0,100,float(y0)*100,lambda v: f'{v} %')
        form.addRow(help_label('How close','1 x = the whole page; 2 x = twice as close; 0.5 x = twice as far '
                               '(more than the page).'),close_row)
        form.addRow(help_label('Left / right','Where the camera looks, from the left (0 %) to the right (100 %).'),x_row)
        form.addRow(help_label('Up / down','Where the camera looks, from the top (0 %) to the bottom (100 %).'),y_row)
        # exp.222 (the user: two kinds of zoom): the waiting hand moves with the page, or stays put
        from PySide6.QtWidgets import QCheckBox
        stays=QCheckBox('Leave the hand out of this zoom')
        stays.setChecked(bool(clip.get('hand_fixed')))
        stays.setToolTip('Off (usual): this zoom affects everything, the hand too: zooming in it looks bigger '
                         'and may leave the picture, zooming out it looks smaller and comes in with the page. '
                         'On: the hand is left out of this zoom: the waiting hand stays where it is on the screen, '
                         'at its own size (a hand that is drawing stays on its line).')
        form.addRow(help_label('Hand',stays.toolTip()),stays)
        def framing():
            return camera_clips.keep_in((close.value()/100.,px.value()/100.,py.value()/100.))
        previous_selected=getattr(self,'selected_camera',None)
        self.selected_camera=cid                         # the dashed frame shows on the preview
        def live(*_):
            if kinds[kind.currentIndex()] in ('Zoom in',camera_clips.ZOOM_OUT,camera_clips.CUSTOM):
                clip['to']=framing()
                for bar,v in ((px,clip['to'][1]),(py,clip['to'][2])):     # the frame stays on the page
                    if bar.value()!=int(round(v*100)): bar.setValue(int(round(v*100)))
            self.canvas.update()
        for bar in (close,px,py): bar.valueChanged.connect(live)
        def kind_changed(*_):          # exp.159: a zoom out goes further away, a zoom in closer
            out=kinds[kind.currentIndex()]==camera_clips.ZOOM_OUT
            if out and close.value()>=100: close.setValue(60)
            elif not out and kinds[kind.currentIndex()]=='Zoom in' and close.value()<=100: close.setValue(160)
        kind.currentIndexChanged.connect(kind_changed)
        self.canvas.update()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        remove=buttons.addButton('Delete',QDialogButtonBox.ButtonRole.DestructiveRole)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        wants={'delete':False}
        remove.clicked.connect(lambda: (wants.update(delete=True),dialog.accept()))
        accepted=dialog.exec()==QDialog.DialogCode.Accepted
        clip['to']=original_to                           # as it was (undo keeps it)
        if not accepted:
            self.selected_camera=previous_selected; self.canvas.update(); return
        if wants['delete']:
            return self.camera_clip_action(cid,'delete')
        self.record_structure('camera clip settings')
        new_kind=kinds[kind.currentIndex()]
        if new_kind!=clip.get('kind'):
            camera_clips.set_kind(clip,new_kind)
        clip['start']=round(start.value(),2)
        clip['in_s'],clip['out_s']=round(go.value(),2),round(back.value(),2)
        clip['duration']=round(go.value()+stay.value()+back.value(),2)
        if stays.isChecked(): clip['hand_fixed']=True
        else: clip.pop('hand_fixed',None)
        camera_clips.fit(clip)
        if new_kind in ('Zoom in',camera_clips.ZOOM_OUT,camera_clips.CUSTOM):
            clip['to']=framing()
        self.project_changes.mark_changed()
        self.select_camera(cid)                      # stays chosen: its frame can be dragged too
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def edit_fixed_camera(self,cid):
        """exp.129 (the user): a fixed camera opens the same window as the moves between pages:
        how it moves, how long, and where it goes (the frame on the preview)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QDoubleSpinBox, QPushButton, QLabel
        import camera_clips
        clip=self.find_camera(cid)
        if clip is None: return
        dialog=QDialog(self); dialog.setWindowTitle('Camera')
        form=QFormLayout(dialog)
        where=QComboBox()
        where.addItem('Pick on preview',None)
        where.addItem('Whole page',tuple(camera_clips.REST))
        for other in sorted(self.cameras,key=lambda c: float(c['start'])):
            if other is not clip and camera_clips.fixed(other) and other.get('to'):
                where.addItem(f'Same as {float(other["start"]):.1f} s',tuple(other['to']))
        now=tuple(clip.get('to') or ())
        for i in range(1,where.count()):
            if where.itemData(i) is not None and tuple(where.itemData(i))==now:
                where.setCurrentIndex(i); break
        form.addRow(help_label('Goes to','Where the camera looks from this point on, on the same page.\n'
                               'Pick on preview: after OK a dashed frame shows on the picture. Drag it '
                               'where you want; mouse wheel = closer / further.\n'
                               'Whole page: back to the full page.\n'
                               'Same as ...: back to the place of an earlier camera.\n'
                               'It stays there until the next camera on this row.'),where)
        how=QComboBox(); how.addItems(['Smooth','Cut']); how.setCurrentIndex(1 if clip.get('how')=='Cut' else 0)
        form.addRow(help_label('Move','Smooth: the camera glides there. Cut: it jumps there.'),how)
        secs=QDoubleSpinBox(); secs.setRange(.2,30); secs.setSingleStep(.1); secs.setDecimals(1)
        secs.setSuffix(' s'); secs.setValue(float(clip.get('duration',1.2)))
        form.addRow(help_label('Time','How long the glide takes. Longer = slower.'),secs)
        how.currentTextChanged.connect(lambda text: secs.setEnabled(text!='Cut'))
        secs.setEnabled(how.currentText()!='Cut')
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        remove=buttons.addButton('Delete',QDialogButtonBox.ButtonRole.DestructiveRole)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        wants={'delete':False}
        remove.clicked.connect(lambda: (wants.update(delete=True),dialog.accept()))
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        if wants['delete']:
            return self.camera_clip_action(cid,'delete')
        target=where.currentData()
        if target is not None and tuple(clip.get('to') or ())!=tuple(target):
            self.record_structure('camera move')
            clip['to']=tuple(target)
            self.project_changes.mark_changed()
        new_how='Cut' if how.currentText()=='Cut' else 'Camera move'; new_secs=round(secs.value(),2)
        wants['aim']=target is None
        if (clip.get('how') or 'Camera move',float(clip['duration']))!=(new_how,new_secs):
            self.record_structure('camera move')
            clip['how']=None if new_how=='Camera move' else new_how
            clip['duration']=new_secs; camera_clips.fit(clip)
            self.project_changes.mark_changed()
        if wants['aim']:
            self.select_camera(cid)
            self.status.setText('Drag the frame on the preview to where the camera goes (mouse wheel: closer / '
                                'further). Click an empty spot of the timeline when it is right.')
        else:
            self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def camera_clip_action(self,cid,action):
        clip=self.find_camera(cid)
        if clip is None: return
        if action=='delete':
            self.record_structure('delete camera clip')
            self.cameras=[c for c in self.cameras if c.get('id')!=cid]
            if self.selected_camera==cid: self.selected_camera=None
            self.status.setText('Camera clip deleted (Ctrl+Z brings it back).')
        else:
            import camera_clips
            self.record_structure('camera clip kind')
            camera_clips.set_kind(clip,action)
        self.project_changes.mark_changed()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def fill_camera_panel(self):
        """The Camera panel shows the chosen camera clip."""
        if hasattr(self,'restore_picture_button'):        # exp.59: a camera step has no picture
            step=0<=self.scene_index<len(self.scenes) and bool(self.scenes[self.scene_index].get('camera_step'))
            self.restore_picture_button.setEnabled(not step)
        if not hasattr(self,'camera_clip_box'): return
        clip=self.find_camera(getattr(self,'selected_camera',None))
        self.camera_clip_box.setVisible(clip is not None)
        self.camera_clip_none.setVisible(clip is None)
        if clip is None: return
        self._filling_camera=True
        try:
            self.cam_clip_kind.setCurrentText(clip.get('kind') if clip.get('kind') not in ('Custom',__import__('camera_clips').CUSTOM) else 'Zoom in')
            self.cam_clip_start.setValue(float(clip['start']))
            a,b=float(clip.get('in_s',1.2)),float(clip.get('out_s',1.2))
            self.cam_clip_in.setValue(a); self.cam_clip_out.setValue(b)
            self.cam_clip_hold.setValue(max(0.,float(clip['duration'])-a-b))
            moving=clip.get('kind')!=__import__('camera_clips').FIXED     # exp.128: a fixed one stays
            for field in (self.cam_clip_hold,self.cam_clip_out):
                field.setVisible(moving)
                name=self.cam_clip_form.labelForField(field)
                if name is not None: name.setVisible(moving)
            pan=clip.get('from') is not None
            for key in ('to','from'):
                framing=clip.get(key) or (1.,.5,.5)
                for name,value in zip(('zoom','x','y'),framing):
                    field=self.cam_clip_fields[(key,name)]
                    field.setValue(round(value*100.))
                    if key=='from': field.parentWidget().setVisible(pan)
                if key=='from': self.cam_clip_fields[(key,'head')].setVisible(pan)
        finally:
            self._filling_camera=False

    def camera_panel_changed(self,what=None):
        if getattr(self,'_filling_camera',False): return
        clip=self.find_camera(getattr(self,'selected_camera',None))
        if clip is None: return
        if getattr(self,'_cam_recorded',None)!=('panel',clip['id']):
            self.record_structure('camera clip settings'); self._cam_recorded=('panel',clip['id'])
            QTimer.singleShot(1500,lambda: setattr(self,'_cam_recorded',None))
        import camera_clips
        if what=='kind':
            to=clip.get('to')
            camera_clips.set_kind(clip,self.cam_clip_kind.currentText())
            if to and clip['kind'] in camera_clips.MENU: clip['to']=tuple(to)     # exp.157: keeps its place
        else:
            clip['start']=round(self.cam_clip_start.value(),2)
            a,b,hold=self.cam_clip_in.value(),self.cam_clip_out.value(),self.cam_clip_hold.value()
            if camera_clips.fixed(clip): b,hold=0.,0.
            clip['in_s'],clip['out_s'],clip['duration']=round(a,2),round(b,2),round(a+hold+b,2)
            camera_clips.fit(clip)
            get=lambda key: tuple(self.cam_clip_fields[(key,n)].value()/100. for n in ('zoom','x','y'))
            clip['to']=get('to')
            if clip.get('from') is not None: clip['from']=get('from')
            # exp.157: a zoom keeps its kind wherever it looks (no more "zoom to a spot")
        self.project_changes.mark_changed()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def camera_box(self):
        """The chosen camera clip's framing as a frame on the preview (frame pixels)."""
        clip=self.find_camera(getattr(self,'selected_camera',None))
        if clip is None or self.canvas.frame is None or not self.all_scenes() or self.zoomed_out(): return None
        W,H=self.canvas.frame.width(),self.canvas.frame.height()
        z,x,y=clip.get('to') or (1.,.5,.5)
        w,h=W/max(.05,z),H/max(.05,z)            # exp.159: further than the page: bigger than it
        return (x*W-w/2,y*H-h/2,w,h)

    def drag_camera_frame(self,kind,dx,dy):
        clip=self.find_camera(getattr(self,'selected_camera',None))
        if clip is None: return False
        if kind=='start':
            box=self.camera_box()
            if box is None: return False
            bx,by,bw,bh=box
            if not (bx<=dx<=bx+bw and by<=dy<=by+bh): return False
            self.record_structure('move camera frame')
            self._cam_drag=tuple(clip.get('to') or (1.,.5,.5))
            return True
        start=getattr(self,'_cam_drag',None)
        if start is None: return False
        if kind=='move':
            z,x,y=start
            import camera_clips
            clip['to']=camera_clips.keep_in((z,x+dx,y+dy))
            if clip.get('kind') not in ('Zoom in','Zoom out','Fixed camera'): clip['kind']='Zoom in'   # exp.157
        else:
            self._cam_drag=None; self.project_changes.mark_changed()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.canvas.update()
        return True

    def titles_for_element(self,k=None):
        """The texts / pictures on top in element k's own time (an export of that element alone)."""
        import copy
        try:
            start=self.element_start(k) if len(self.scenes)>1 else 0.
        except Exception:
            start=0.
        return [dict(copy.deepcopy(o),start=float(o.get('start',0))-start,
                     **({'_until':float(o['_until'])-start} if o.get('_until') is not None else {}))
                for o in self.visible_titles()]   # (exp.208: not the ones switched off with E)

    def rest_hand_layers(self,width,height,seconds=None):
        """exp.68: with one element (its preview is not the whole video's frame): the resting
        hands (under the pictures, over the pictures) on two clear pictures, or None."""
        import overlays, rest_hands
        if self.board_mode() or len(self.scenes)>1 or self.zoomed_out(): return None,None
        t=self.video_seconds() if seconds is None else float(seconds)
        out=[]
        for layer in ('under','over'):
            items=[o for o in self.visible_titles() if rest_hands.is_rest_hand(o)
                   and ('over' if o.get('layer','under')=='over' else 'under')==layer     # SPEC-001: under one element
                   and overlays.on_screen(o,t)]
            if not items: out.append(None); continue
            img=QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied); img.fill(0)
            overlays.paint(img,items,t,hands=False); out.append(img)
        return tuple(out)

    def titles_layer(self,width,height,seconds=None):
        """The texts / pictures on top at the playhead, on a clear picture (None: nothing).
        `seconds`: the time of the frame shown (playing: the video frame, exp.126)."""
        import overlays
        if self.board_mode(): return None
        if not self.all_scenes() and len(self.scenes)>1: return None     # exp.189: the element alone
        t=self.video_seconds() if seconds is None else float(seconds)
        shown=self.visible_titles() if self.zoomed_out() else self.titles_split(t)[0]
        import rest_hands                     # exp.68: a resting hand is never over the writing hand
        shown=[o for o in shown if not rest_hands.is_rest_hand(o)]
        if not shown or not any(overlays.on_screen(o,t) for o in shown): return None     # exp.29
        layer=QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied); layer.fill(0)
        placed=self.text_view(t,width,height)          # exp.123: on their pages
        import timeline_render
        if placed is None:
            return timeline_render.paint_texts(layer,shown,t)
        frames,place,view=placed
        return timeline_render.paint_texts(layer,shown,t,frames,place,view)

    def rest_hand_choices(self):
        """exp.68: the Add resting hand menu: [(pose, None) section, (label, (pose, name, data)) ...]."""
        import rest_hands
        known={}
        for o in self.overlays:
            if rest_hands.is_rest_hand(o) and o.get('data'):
                known.setdefault(o.get('photo_name') or 'photo',o['data'])
        out=[]
        for pose in rest_hands.POSES:
            out.append((pose,None))
            out+=[(f'Photo: {name}',(pose,name,data)) for name,data in known.items()]
            out.append(('Choose a photo…',(pose,None,None)))
        return out

    def add_rest_hand(self,at=None,choice=None):
        """exp.68 (the user: a resting hand, the left hand: on top of the page or holding the
        book from below; under or over the pictures, always under the writing hand): a clip at
        the playhead. Its photo: one already in the project, or one picked now (kept inside
        the project; its white background taken out; mirrored)."""
        import rest_hands
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        if not self.drawing:
            self.status.setText('Add a drawing first; a resting hand goes with your elements.'); return None
        if choice is None:
            menu=QMenu(self)
            for label,data in self.rest_hand_choices():
                if data is None: menu.addSection(label)
                else: menu.addAction(label).setData(data)
            picked=menu.exec(at or QCursor.pos())
            if picked is None: return None
            choice=picked.data()
        pose,name,data=choice
        if data is None:
            path,_=QFileDialog.getOpenFileName(self,'Resting hand: a photo of the hand','',
                                               'Pictures (*.png *.jpg *.jpeg *.webp *.bmp)')
            if not path: return None
            try:
                data,name=rest_hands.load_photo(path)
            except Exception as exc:
                QMessageBox.warning(self,'Resting hand',f'This photo could not be used: {exc}'); return None
        self._rest_photo=(data,name)
        fresh=rest_hands.new(data,name,pose=pose)
        if getattr(self,'_rest_size',None): fresh['size']=self._rest_size       # SPEC-001: the panel's size
        item=self.add_overlay(fresh)
        before=rest_hands.previous(self.overlays,item)
        if before is not None:
            # SPEC-001: right after another resting hand clip: it carries on from where that one left the hand
            item.update(rest_hands.follow(before))
            rest_hands.stays_from(before)               # no gap: the hand stays on the screen
            self.sync_titles_timeline(force=True); self.refresh()
            self.status.setText(f'Resting hand added at {item["start"]:.1f} s: it carries on from where the clip '
                                'before it left the hand (that clip no longer goes out). Double-click its clip to '
                                'move, turn or carry. Ctrl+Z undoes it.')
        else:
            self.status.setText(f'Resting hand ({pose.lower()}) added at {item["start"]:.1f} s, on top of the pictures. '
                                'Drag it on the preview, Ctrl+T to size and turn it, double-click its clip to move, '
                                'turn or carry.')
        self.fill_rest_hand_panel()
        return item

    def rest_hand_view(self,item):
        """SPEC-001: what the Resting hand window shows: the video at the clip's start (without the
        hands and without this resting hand), the page's box there, and page <-> picture."""
        from timeline_model import state_at
        t=float(item.get('start',0))+.01
        W=960; H=round(W*self.board_aspect())
        self.mark_title_holds()
        px,py,pw,ph=0.,0.,float(W),float(H)
        try:
            placed=self.text_view(t,W,H)
            if placed is not None:
                frames,place,view=placed
                k=min(max(0,int(item.get('_page',0) or 0)),len(frames)-1)
                px,py,pw,ph=place(frames[k],view,W,H)
        except Exception as exc:
            import applog; applog.error('Resting hand window: the page',exc)
        hidden={j:self.scenes[j].get('hand_off') for j in range(len(self.scenes))}
        for j in hidden: self.scenes[j]['hand_off']=True
        self._scene_cache={}; self.__dict__.pop('_memo',None)
        image=None
        try:
            others=[o for o in self.visible_titles() if o is not item]
            image=self.timeline_frame(state_at(self.timeline_layout(),t),W,H,t,titles=others)
        except Exception as exc:
            import applog; applog.error('Resting hand window: the picture',exc)
        finally:
            for j,had in hidden.items():
                if had: self.scenes[j]['hand_off']=had
                else: self.scenes[j].pop('hand_off',None)
            self._scene_cache={}; self.__dict__.pop('_memo',None)
        if image is None or image.isNull():
            image=QImage(W,H,QImage.Format.Format_ARGB32); image.fill(QColor('#FFFFFF'))
        to_frame=lambda q: (px+float(q[0])*pw,py+float(q[1])*ph)
        to_page=lambda q: [round((q[0]-px)/max(1.,pw),4),round((q[1]-py)/max(1.,ph),4)]
        return dict(image=image,page_w=pw,to_frame=to_frame,to_page=to_page)

    def open_rest_hand_window(self,oid):
        """exp.68: a resting hand's settings. The owner (follow the design that is already there):
        the Hand way in and back window (hand_ways_dialog): Comes in (its time, way, Turn, Edit
        path, Starts), Stays (its time; Edit keyframes: Hand motion's window), Goes out (its time,
        way, Turn, Edit path, Ends, or does not go out), and beside them the hand: photo,
        mirrored, pose, layer, what it carries, when it ends."""
        import overlays, rest_hands
        from frame_render import preset_keyframes
        from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                                       QLabel, QPushButton)
        item=self.find_overlay(oid)
        if item is None or not rest_hands.is_rest_hand(item): return None
        view=self.rest_hand_view(item)
        to_frame,to_page=view['to_frame'],view['to_page']
        img=view['image']; FW,FH=img.width(),img.height()
        ox,oy=to_frame((0.,0.)); ux,uy=to_frame((1.,1.)); PW,PH=ux-ox,uy-oy      # the page in the picture
        g=rest_hands.glide_of(item)
        clip=dict(path=[list(q) for q in item.get('path') or ()],line=item.get('line'),how=item.get('how'),
                  rotation=float(item.get('rotation',0) or 0),size=float(item.get('size',.34)),turn=item.get('turn'),
                  ends=item.get('ends'),x=float(item.get('x',.5)),y=float(item.get('y',.5)),
                  frm=g.get('from'),to=g.get('to'))
        photo=dict(data=item.get('data'),name=item.get('photo_name') or 'photo')
        flip=QCheckBox('Mirrored (a photo of the right hand becomes the left hand)')
        flip.setChecked(bool(item.get('flip',True)))
        def hand_picture():
            try:
                w_px=max(8.,clip['size']*PW)
                pic=overlays.picture(dict(item,data=photo['data']),w_px)
                return (pic.mirrored(True,False) if flip.isChecked() else pic,(.5,.5),w_px)
            except Exception:
                return None
        ui=None
        def live():
            """The clip as the windows have it now (Try, Play and Edit path show it)."""
            stay=stays.value() if ui else 0.
            out=ui['out_on'].isChecked()
            go,back=ui['go'].value(),(ui['back'].value() if out else 0.)
            glide=dict(in_s=go,out_s=ui['back'].value(),how_in=ui['how_in'].currentText(),
                       how_out=ui['how_out'].currentText(),bend_in=ui['bend_in'].currentText(),
                       bend_out=ui['bend_out'].currentText(),path_in=ui['paths'].get('in'),
                       path_out=ui['paths'].get('out'),start=ui['starts'].currentData(),
                       end=ui['ends'].currentData() if out else 'stay')
            if clip['frm']: glide['from']=clip['frm']
            if clip['to']: glide['to']=clip['to']
            out=dict(item,start=starts_at.value(),duration=max(.2,go+stay+back),x=clip['x'],y=clip['y'],
                     path=[list(q) for q in clip['path']] or None,line=clip['line'],how=clip['how'],
                     rotation=clip['rotation'],size=clip['size'],effect_in='None',effect_out='None',glide=glide)
            if clip['turn'] is not None: out['turn']=clip['turn']
            if clip['ends']: out['ends']=clip['ends']
            return {k:v for k,v in out.items() if v is not None}
        def frame_xy(it,t):
            """(x, y, turn, size, shown) of the hand in the picture at t."""
            dx,dy,turn,factor=rest_hands.pose_at(it,t,PW,PH)
            x,y=to_frame((it['x'],it['y']))
            shown=1. if it['start']<=t<=it['start']+it['duration'] and not rest_hands.gone(it,t) else 0.
            return (x+dx,y+dy,clip['rotation']+turn,factor,shown)
        def edit_path(which,style,bend,keys):
            """Edit path (the hand ways' own window) for its way in or out."""
            from glide_path_dialog import GlidePathDialog
            it=live()
            spot=to_frame((it['x'],it['y']))
            if which=='in':
                a=rest_hands.way_ends(it,'in',PW,PH,(spot[0]-ox,spot[1]-oy)); a=(a[0]+ox,a[1]+oy); b=spot
            else:
                fin=frame_xy(it,rest_hands.window(it)[1]); a=fin[:2]
                b=rest_hands.way_ends(it,'out',PW,PH,(a[0]-ox,a[1]-oy)); b=(b[0]+ox,b[1]+oy)
            dialog=GlidePathDialog(self,img,a,b,keys,preset_keyframes(a,b,style,(FW/2.,FH/2.),bend),style,
                                   'Resting hand path: '+('comes in' if which=='in' else 'goes out'))
            dialog.canvas.hand=hand_picture()
            # the owner: the dots can always be dragged; a dragged dot makes Starts / Ends free
            dialog.canvas.movable_start=which=='in'
            dialog.canvas.movable_end=which=='out'
            if dialog.exec()!=QDialog.DialogCode.Accepted: return False
            moved_a,moved_b=GlidePathDialog.last_moved
            if which=='in' and (moved_a or ui['starts'].currentData()=='free'):
                clip['frm']=to_page(dialog.canvas.a)
                if moved_a: ui['starts'].setCurrentIndex(max(0,ui['starts'].findData('free')))
            if which=='out' and (moved_b or ui['ends'].currentData()=='free'): clip['to']=to_page(dialog.canvas.b)
            return dialog.keyframes()
        ui=self.hand_ways_dialog('Resting hand',dict(
            go=max(.1,g['in_s']) if g['in_s'] else .8,back=g['out_s'],how_in=g['how_in'],how_out=g['how_out'],
            bend_in=g['bend_in'],bend_out=g['bend_out'],paths={k:v for k,v in (('in',g.get('path_in')),('out',g.get('path_out'))) if v},
            starts=rest_hands.STARTS_WAYS,start=g.get('start'),ends=rest_hands.ENDS_WAYS,end=g.get('end'),
            out=g.get('end')!='stay',stay_note='It does not go out: it stays at its spot to the end of its clip (a clip '
                                                'right after it carries on from there).'),edit_path,wide=True)
        dialog,form=ui['dialog'],ui['form']
        ui['go'].setMinimum(0.); ui['go'].setValue(float(g['in_s']))      # 0: it is already there
        form.labelForField(ui['go']).setText('Comes in')
        form.labelForField(ui['go']).setToolTip('How long the hand takes to come in to its spot (0: it is already there).')
        form.labelForField(ui['back']).setText('Goes out')
        form.labelForField(ui['back']).setToolTip('Ticked: it goes out, in this time (Ends, below). Not ticked: it '
                                                  'does not go out (it stays at its spot to the end of its clip).')
        starts_at=QDoubleSpinBox(); starts_at.setRange(0,3600); starts_at.setDecimals(1); starts_at.setSingleStep(.1)
        starts_at.setSuffix(' s'); starts_at.setValue(float(item.get('start',0)))
        form.insertRow(0,help_label('Starts at','When the hand starts to come in.'),starts_at)
        stays=QDoubleSpinBox(); stays.setRange(0,600); stays.setDecimals(1); stays.setSingleStep(.1); stays.setSuffix(' s')
        stays.setValue(max(0.,float(item.get('duration',3))-g['in_s']-(0. if g.get('end')=='stay' else g['out_s'])))
        row=form.getWidgetPosition(ui['start_note'])[0]
        form.insertRow(row+1,help_label('Stays','How long it stays (and moves through its keyframes) between coming in '
                                        'and going out.'),stays)
        keys_button=QPushButton('Edit keyframes'); keys_button.setObjectName('subtle')
        keys_button.setToolTip('Hand motion\'s window: points (keyframes) it goes through while it stays, each with '
                               'its own Turn and Size.')
        form.insertRow(row+2,help_label('Keyframes','Where it goes while it stays: points with their own turn and size.'),
                       keys_button)
        def explain(*_):
            ui['start_note'].setText('It comes in from below the page, under its spot.' if ui['starts'].currentData() is None
                                     else 'It comes in from where you put the green dot (Edit path of Comes in).')
            if ui['out_on'].isChecked():
                ui['end_note'].setText({None:'It goes out below the page.',
                                        'free':'It goes to where you put the red dot (Edit path of Goes out).'}
                                       .get(ui['ends'].currentData(),''))
            for w_ in (ui['how_in'],ui['bend_in']): w_.setEnabled(ui['go'].value()>0)
            ui['sync_custom']()
        ui['starts'].currentIndexChanged.connect(explain); ui['ends'].currentIndexChanged.connect(explain)
        ui['go'].valueChanged.connect(explain); ui['out_on'].toggled.connect(explain); explain()
        # the hand itself, beside the ways
        side=QFormLayout(); ui['columns'].addLayout(side,1)
        other=QPushButton('Another photo…'); other.setToolTip('A photo of your hand (a plain white background is taken out).')
        name=QLabel(photo['name']); name.setObjectName('muted')
        def another():
            path,_=QFileDialog.getOpenFileName(dialog,'Resting hand: a photo of the hand','',
                                               'Pictures (*.png *.jpg *.jpeg *.webp *.bmp)')
            if not path: return
            try:
                photo['data'],photo['name']=rest_hands.load_photo(path); name.setText(photo['name'])
            except Exception as exc:
                QMessageBox.warning(dialog,'Resting hand',f'This photo could not be used: {exc}')
        other.clicked.connect(lambda checked=False: another())
        side.addRow('Photo',other); side.addRow('',name); side.addRow('',flip)
        pose_box=QComboBox(); pose_box.addItems(rest_hands.POSES); pose_box.setCurrentText(item.get('pose',rest_hands.POSES[0]))
        side.addRow('Pose',pose_box)
        layer=QComboBox()
        for label,data in rest_hands.LAYERS: layer.addItem(label,data)
        layer.setCurrentIndex(max(0,layer.findData(item.get('layer','under'))))
        layer.setToolTip('On top: it covers the pictures (palm down on the page). Under the pictures: every element '
                         'and sticker covers it. Under one element: that element (and the ones drawn after it) '
                         'covers it, for example a page of a book. The writing hand is always on top of it.')
        side.addRow('Layer',layer)
        element=QComboBox()
        for k,s in enumerate(self.scenes): element.addItem(f'{k+1} · {self.scene_label(k)}',k)
        k0=rest_hands.under_element(dict(item,layer='element'),[dict(uid=s.get('uid')) for s in self.scenes])
        element.setCurrentIndex(max(0,k0 if k0 is not None else 0))
        side.addRow('Under',element)
        layer.currentIndexChanged.connect(lambda *_: side.setRowVisible(element,layer.currentData()=='element'))
        side.setRowVisible(element,layer.currentData()=='element')
        carry=QComboBox(); carry.addItem('Nothing',None)
        for o in self.overlays:
            if o is item or rest_hands.is_rest_hand(o) or o.get('kind')=='eraser': continue
            carry.addItem(f'{o.get("name") or o.get("kind","Picture")} ({o.get("start",0):.1f} s)',o.get('id'))
        carry.setCurrentIndex(max(0,carry.findData(item.get('carry'))))
        carry.setToolTip('A sticker, picture or text that moves and turns with the hand while it stays, and stays '
                         'where the hand leaves it.')
        side.addRow('Carries',carry)
        size_box=QDoubleSpinBox(); size_box.setRange(3,150); size_box.setDecimals(0); size_box.setSuffix('%')
        size_box.setValue(round(clip['size']*100))
        size_box.setToolTip('How big the hand is (share of the video width). A keyframe can change it while it stays.')
        size_box.valueChanged.connect(lambda v: clip.__setitem__('size',v/100.))
        side.addRow('Size',size_box)
        keys_button.clicked.connect(lambda checked=False: self.edit_rest_keyframes(view,clip,live,hand_picture,frame_xy))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        delete=buttons.addButton('Delete',QDialogButtonBox.ButtonRole.DestructiveRole)
        deleted={'yes':False}
        delete.clicked.connect(lambda: (deleted.__setitem__('yes',True),dialog.accept()))
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        ui['outer'].addWidget(buttons)
        from glide_path_dialog import fit_to_screen
        QTimer.singleShot(0,lambda: fit_to_screen(dialog))      # fits the screen, can be resized
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted: return False
            if deleted['yes']:
                self.overlay_action(oid,'delete'); self.fill_rest_hand_panel()
                return True
            it=live()
            values=dict(data=photo['data'],photo_name=photo['name'],pose=pose_box.currentText(),flip=flip.isChecked(),
                        layer=layer.currentData(),effect_in='None',effect_out='None',
                        start=round(it['start'],2),duration=round(it['duration'],2),x=it['x'],y=it['y'],
                        path=it.get('path'),line=it.get('line'),how=it.get('how') if it.get('path') else None,
                        rotation=round(clip['rotation'],1) or None,size=round(clip['size'],3),
                        turn=it.get('turn'),carry=carry.currentData(),ends=it.get('ends'),
                        glide={k:v for k,v in it['glide'].items() if v is not None})
            if values['layer']=='element' and element.count():
                k=element.currentData(); values.update(under=self.scenes[k].get('uid'),under_k=k)
            else:
                values.update(under=None,under_k=None)
        finally:
            dialog.deleteLater()
        if all(item.get(k)==v for k,v in values.items()): return False
        self.record_structure('resting hand')
        for k,v in values.items():
            if v is None: item.pop(k,None)        # not set: the default (and old projects stay as they were)
            else: item[k]=v
        for k in ('in_seconds','out_seconds'): item.pop(k,None)
        self.project_changes.mark_changed(); self.__dict__.pop('_memo',None)
        self.sync_titles_timeline(force=True); self.refresh()
        self.status.setText('Resting hand changed. Ctrl+Z undoes it.')
        return True

    def edit_rest_keyframes(self,view,clip,live,hand_picture,frame_xy):
        """The owner: keyframes the same way as Hand motion: its window (the video at that moment,
        the points, How it moves, Try, Play), each point with its own Turn and Size. Changes
        `clip` (path, line, how, rotation, size, spot, ends) when OK is pressed."""
        import rest_hands
        from glide_path_dialog import HandMotionDialog
        from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QLabel
        to_frame,to_page=view['to_frame'],view['to_page']
        it=live()
        a,b=rest_hands.window(it)
        known=rest_hands.keyframes(dict(it,path=clip['path'] or None)) if clip['path'] else []
        for i in range(1,len(known)):                 # old points: their turn and size worked out once
            if known[i] is None:
                j=next(j for j in range(i+1,len(known)) if known[j] is not None)
                known[i]=tuple(known[i-1][n]+(known[j][n]-known[i-1][n])/(j-i+1) for n in (0,1))
        keys=[tuple(to_frame(q[:2]))+tuple(known[i+1]) for i,q in enumerate(clip['path'])]
        spot=to_frame((clip['x'],clip['y']))
        dialog=HandMotionDialog(self,view['image'],spot,keys,hand_picture(),a,max(.4,b-a),clip['how'] or 'Smooth',
                                rest_hands.SPEEDS,[],begin=spot,back=False,line=clip['line'],free_begin=True,
                                ends=clip['ends'])
        dialog.setWindowTitle('Resting hand: keyframes while it stays')
        dialog.help_text.setText('While it stays, the hand goes from its spot (green: drag it) through the points '
                                 '(keyframes): drag them anywhere, also outside the video. Right-click (or double-click) '
                                 'to add one, right-click one to remove it. Click a point to give it its own Turn and '
                                 'Size. No points: it stays put. Try and Play show the whole clip.')
        canvas=dialog.canvas
        canvas.movable_start=True; canvas.min_keys=0; dialog.note.setText('')
        for w_ in (dialog.starts,dialog.end,dialog.start,dialog.length): dialog.form.setRowVisible(w_,False)
        dialog.ends.setEnabled(True)
        dialog.ends.setToolTip('Auto: when its last point is off the page, it stays out of the picture, even when the '
                               'camera moves; on the page, it stays there. Stays out of the camera: it disappears when '
                               'its move ends. Stays with the page: it stays at its last point.')
        pose=dict(rot=clip['rotation'],size=clip['size'])
        chosen=QLabel(''); chosen.setObjectName('muted')
        turn=QDoubleSpinBox(); turn.setRange(-1080,1080); turn.setDecimals(0); turn.setSingleStep(15); turn.setSuffix('°')
        turn.setToolTip('How much the hand is turned at the chosen keyframe: + clockwise, - counter-clockwise.')
        size=QDoubleSpinBox(); size.setRange(3,150); size.setDecimals(0); size.setSuffix('%')
        size.setToolTip('How big the hand is at the chosen keyframe (share of the video width).')
        dialog.form.addRow('Keyframe',chosen); dialog.form.addRow('Turn',turn); dialog.form.addRow('Size',size)
        def key_values(i):
            if i<0 or i>=len(canvas.keys): return pose['rot'],pose['size']
            q=canvas.keys[i]
            if len(q)<4:
                prev=key_values(i-1); q=tuple(q[:2])+(prev[0],prev[1]/max(1e-6,pose['size'])); canvas.keys[i]=q
            return float(q[2]),float(q[3])*pose['size']
        def current():
            for i in range(len(canvas.keys)): key_values(i)
            x,y=to_page(canvas.a)
            return dict(live(),x=x,y=y,path=[to_page(q[:2])+[float(q[2]),float(q[3])] for q in canvas.keys] or None,
                        line=dialog.shape.currentData(),how=dialog.how.currentText(),rotation=pose['rot'],size=pose['size'])
        def show_key(i):
            rot,sz=key_values(i)
            for box,v in ((turn,rot),(size,sz*100)):
                box.blockSignals(True); box.setValue(v); box.blockSignals(False)
            chosen.setText('The green spot' if i<0 or i>=len(canvas.keys) else f'Point {i+1} of {len(canvas.keys)}')
            c=current(); a_,b_=rest_hands.window(c)
            t=rest_hands.key_time(c,i+1 if 0<=i<len(canvas.keys) else 0)
            dialog.slider.setValue(round(1000*(t-a_)/max(.05,b_-a_)))
            canvas.update()
        def key_changed(*_):
            i=canvas.selected
            if i<0 or i>=len(canvas.keys):
                pose['rot']=turn.value()
            else:
                q=canvas.keys[i]; canvas.keys[i]=tuple(q[:2])+(turn.value(),size.value()/100./max(1e-6,pose['size']))
            canvas.update()
        turn.valueChanged.connect(key_changed); size.valueChanged.connect(key_changed)
        size.setToolTip(size.toolTip()+' The green spot\'s size is the Size of the clip.')
        def place_at(u):
            c=current(); a_,b_=rest_hands.window(c)
            t=a_+(u if u is not None else 0.)*(b_-a_)
            x,y,rot,factor,shown=frame_xy(c,t)
            return (x,y,pose['rot']+(rot-clip['rotation']),factor,1.)
        canvas.place_at=place_at; canvas.on_select=show_key
        show_key(-1)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return False
        c=current()
        clip.update(x=c['x'],y=c['y'],path=[[round(v,4) for v in q[:2]]+[round(q[2],1),round(q[3],3)] for q in c['path'] or ()],
                    line=dialog.shape.currentData(),how=dialog.how.currentText(),rotation=pose['rot'],
                    ends=None if dialog.ends.currentData()=='auto' else dialog.ends.currentData())
        if clip['path']: clip['turn']=None
        return True

    def rest_hand_items(self):
        """SPEC-001: the resting hand clips, in time order."""
        import rest_hands
        return sorted((o for o in self.overlays if rest_hands.is_rest_hand(o)),key=lambda o: float(o.get('start',0)))

    def fill_rest_hand_panel(self):
        """SPEC-001: the Hand panel's Resting hand section shows the picture and size in use."""
        if not hasattr(self,'rest_hand_name'): return
        hands=self.rest_hand_items()
        last=hands[-1] if hands else None
        photo=getattr(self,'_rest_photo',None)
        if last is not None:
            self.rest_hand_name.setText(last.get('photo_name') or 'photo')
        elif photo:
            self.rest_hand_name.setText(photo[1])
        else:
            self.rest_hand_name.setText('No picture yet: Add resting hand clip asks for one.')
        self.rest_hand_size.blockSignals(True)
        self.rest_hand_size.setValue(round(float(last.get('size',.34))*100) if last is not None else
                                     round(getattr(self,'_rest_size',.34)*100))
        self.rest_hand_size.blockSignals(False)
        if hasattr(self,'rest_hand_on'):              # the header switch: on unless every clip is off
            self.rest_hand_on.blockSignals(True)
            self.rest_hand_on.setChecked(not hands or any(not o.get('off') for o in hands))
            self.rest_hand_on.blockSignals(False)
            self.section_rest_hand.sync()
        label=getattr(self,'hand_pictures',{}).get('rest')     # its picture, like the other hands
        data=last.get('data') if last is not None else (photo[0] if photo else None)
        if label is not None and getattr(label,'_stamp','x')!=(data[:64] if data else None):
            label._stamp=data[:64] if data else None
            image=QImage()
            if data:
                import base64
                image.loadFromData(base64.b64decode(data))
                if last is None or last.get('flip',True): image=image.mirrored(True,False)
            if image.isNull():
                label.clear(); label.setText('none')
            else:
                label.setPixmap(QPixmap.fromImage(image).scaled(label.width()-8,label.height()-8,
                    Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))

    def rest_hand_switched(self,on):
        """SPEC-001: the Resting hand section's switch: every resting hand clip on or off (the
        same as E on each clip)."""
        hands=self.rest_hand_items()
        if not hands or all(bool(o.get('off'))==(not on) for o in hands): return
        self.record_structure('resting hand on' if on else 'resting hand off')
        for o in hands:
            if on: o.pop('off',None)
            else: o['off']=True
        self.project_changes.mark_changed(); self.__dict__.pop('_memo',None)
        self.sync_titles_timeline(force=True); self.refresh()
        self.status.setText('Resting hand '+('on.' if on else 'off: its clips are switched off.')+' Ctrl+Z undoes it.')

    def choose_rest_hand_photo(self,path=None):
        """SPEC-001: a new picture for the resting hand: every resting hand clip uses it.
        exp.72: a file of yours (kept in the Hands library) or a hand from the library (path)."""
        import rest_hands
        if path is None:
            path,_=QFileDialog.getOpenFileName(self,'Resting hand: a photo of the hand','',
                                               'Pictures (*.png *.jpg *.jpeg *.webp *.bmp)')
            if not path: return False
            if path.lower().endswith('.png'): path=self.keep_in_library('hands',path,'Resting')
        try:
            data,name=rest_hands.load_photo(path)
        except Exception as exc:
            QMessageBox.warning(self,'Resting hand',f'This photo could not be used: {exc}'); return False
        self._rest_photo=(data,name)
        hands=self.rest_hand_items()
        if hands:
            self.record_structure('resting hand picture')
            for o in hands: o['data'],o['photo_name']=data,name
            self.project_changes.mark_changed(); self.__dict__.pop('_memo',None); self.refresh()
        self.fill_rest_hand_panel()
        self.status.setText(f'Resting hand picture: {name}.'+(' Every resting hand clip uses it. Ctrl+Z undoes it.'
                                                               if hands else ' Add resting hand clip to use it.'))
        return True

    def rest_hand_size_changed(self):
        """SPEC-001: the resting hand's size (every clip)."""
        size=round(self.rest_hand_size.value()/100.,3)
        self._rest_size=size
        hands=self.rest_hand_items()
        if not hands or all(abs(float(o.get('size',.34))-size)<1e-6 for o in hands): return
        self.record_structure('resting hand size')
        for o in hands: o['size']=size
        self.project_changes.mark_changed(); self.__dict__.pop('_memo',None); self.refresh()

    def add_rest_hand_clip(self):
        """SPEC-001: the Hand panel's Add resting hand clip: with the picture in use (asked for
        the first time), at the playhead."""
        hands=self.rest_hand_items()
        photo=(hands[-1].get('photo_name') or 'photo',hands[-1]['data']) if hands and hands[-1].get('data') else None
        if photo is None and getattr(self,'_rest_photo',None):
            photo=(self._rest_photo[1],self._rest_photo[0])
        import rest_hands
        if photo is None:
            return self.add_rest_hand(choice=(rest_hands.POSES[0],None,None))
        return self.add_rest_hand(choice=(hands[-1].get('pose',rest_hands.POSES[0]) if hands else rest_hands.POSES[0],
                                          photo[0],photo[1]))

    def add_overlay_picture(self,path=None,at=None):
        import overlays
        if not self.drawing:
            # exp.199 (the user): an empty project: the picture button makes the first element
            return self.new_element('file',False,path=path) if not at else None
        if not path:
            path,_=QFileDialog.getOpenFileName(self,'Add a picture on top','',
                                               'Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.svg)')
            if not path: return None
        try:
            item=overlays.image_item_from_file(path)
        except Exception as exc:
            QMessageBox.warning(self,'Picture',f'This picture could not be opened: {exc}'); return None
        if at is not None:                    # whole-video seconds (exp.116)
            if self.all_scenes():
                self.position=max(0.,min(1.,at/max(.01,self.video_length())))
            else:
                start=self.element_start() if len(self.scenes)>1 else 0.
                self.position=max(0.,min(1.,(at-start)/max(.01,self.scene_seconds())))
        item=self.add_overlay(item)
        self.status.setText(f'Picture "{item["name"]}" added at {item["start"]:.1f} s with a {item["effect_in"]} '
                            'effect. Drag it on the preview to place it, double-click its clip for more.')
        return item

    def paint_end_of(self,item):
        """exp.194 (the user): a Goes out clip comes after its element is painted: the second
        (whole video) where that element's painting ends (0 when unknown)."""
        import eraser_clips
        try:
            k=eraser_clips.target_of(item,[dict(uid=s.get('uid')) for s in self.scenes])
            if k is None: return 0.
            it=self.timeline_layout().items[k]
            parts=dict(self.real_parts(k,it.length))
            return it.start+sum(parts.get(key,0.) for key in ('glide','draw','move','paint'))
        except Exception:
            return 0.

    def exits_to_clips(self):
        """exp.194 (the user: the Out part is no longer part of the element): an element whose
        own settings still have a way out (older projects) gets a Goes out clip right after it
        instead, and the element's Out goes."""
        import overlays, eraser_clips
        if len(self.scenes)<2: return 0
        found=[]
        for k,scene in enumerate(self.scenes):
            settings=self.settings_state() if k==self.scene_index else ((scene.get('state') or {}).get('settings') or {})
            mode=settings.get('erase_mode') or 'Off'
            if mode=='Off': continue
            found.append((k,mode,float(settings.get('erase_time',3) or 3)))
            if k==self.scene_index:
                self.erase_mode.blockSignals(True); self.erase_mode.setCurrentText('Off'); self.erase_mode.blockSignals(False)
            else:
                settings['erase_mode']='Off'
        if not found: return 0
        if hasattr(self,'store_scene'):
            try: self.store_scene()
            except Exception: pass
        self.__dict__.pop('_memo',None); self._scene_cache={}
        lay=self.timeline_layout()
        for k,mode,seconds in found:
            it=lay.items[k]
            effect='Eraser' if mode in eraser_clips.MODES else mode
            item=overlays.new_eraser(self.scenes[k].get('uid'),k,
                                     f'{"Erase" if effect=="Eraser" else effect} {k+1} · {self.scene_label(k)}'[:40],
                                     start=round(it.start+it.length,2),duration=seconds,
                                     mode=eraser_clips.MODES.get(mode,'zigzag'))
            item.update(effect=effect,hand=True,track=it.track)
            self.overlays.append(item)
        self.project_changes.mark_changed()
        return len(found)

    def choose_eraser_hand(self,path=None):
        """exp.192: your own eraser hand picture (kept in the library); exp.72: or one chosen
        from the Hands library (path)."""
        if path is None:
            name,_=QFileDialog.getOpenFileName(self,'Eraser hand (a hand holding an eraser…)','',
                                               'Pictures (*.png *.webp *.jpg *.jpeg)')
            if not name: return
            path=self.keep_in_library('hands',name,'Eraser')
        self.eraser_hand_path=str(path)
        self.eraser_hand.setCurrentText('My picture…')
        self.project_changes.mark_changed(); self.note_change()
        self.update_eraser_hand_name(); self.show_hand_pictures(); self.eraser_changed()

    def update_eraser_hand_name(self):
        if not hasattr(self,'eraser_hand_name'): return
        mine=self.eraser_hand.currentText()=='My picture…'
        path=getattr(self,'eraser_hand_path',None)
        self.eraser_hand_name.setText(('Picture: '+Path(path).stem) if mine and path else
                                      ('Choose a picture: Library… or My PNG….' if mine else ''))

    def eraser_dialog(self,item=None):
        """exp.186: what an Eraser clip erases, how, and for how long. None when cancelled."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QDoubleSpinBox
        import eraser_clips
        dialog=QDialog(self); dialog.setWindowTitle('Goes out')
        form=QFormLayout(dialog)
        target=QComboBox()
        for k,s in enumerate(self.scenes):
            target.addItem(f'{k+1} · {self.scene_label(k)}',s.get('uid'))
        k0=eraser_clips.target_of(item,[dict(uid=s.get('uid')) for s in self.scenes]) if item else None
        if k0 is None:
            k0=self.scene_index           # the element being edited (chosen on the timeline)
        target.setCurrentIndex(max(0,min(len(self.scenes)-1,int(k0))))
        style=QComboBox(); style.addItems(list(eraser_clips.MODES))
        if item: style.setCurrentText({v:k for k,v in eraser_clips.MODES.items()}.get(item.get('mode'),'Zigzag (follows the shapes)'))
        effect=QComboBox(); effect.addItems(list(eraser_clips.EFFECTS))
        effect.setCurrentText((item or {}).get('effect') or 'Eraser')
        from PySide6.QtWidgets import QCheckBox
        hand=QCheckBox('With the eraser hand'); hand.setChecked((item or {}).get('hand',True) is not False)
        drawing=QComboBox(); drawing.addItems(['Stays in its corner','Leaves the picture'])
        drawing.setCurrentIndex(1 if (item or {}).get('drawing_hand')=='leaves' else 0)
        held=QComboBox(); held.addItems(['The other hand','The same hand'])
        held.setCurrentIndex(1 if (item or {}).get('eraser_in')=='same' else 0)
        def one_hand(*_):
            # one hand cannot be in its corner and erasing: the same hand means it leaves
            if held.currentIndex()==1 and drawing.currentIndex()==0: drawing.setCurrentIndex(1)
        held.currentIndexChanged.connect(one_hand)
        drawing.currentIndexChanged.connect(lambda i: i==0 and held.currentIndex()==1 and held.setCurrentIndex(0))
        hand.setToolTip('The eraser hand (Hand panel > Eraser hand) rubs it out; the drawing hand goes down '
                        'meanwhile. Off: it is rubbed out with no hand.')
        length=QDoubleSpinBox(); length.setRange(.3,30.); length.setDecimals(1); length.setSingleStep(.5); length.setSuffix(' s')
        length.setValue(float(item.get('duration',3.)) if item else 3.)
        form.addRow(help_label('Element','The element that goes away (wherever it is on the board).'),target)
        form.addRow(help_label('Goes out','The eraser rubs it out, or it goes away with an effect.'),effect)
        form.addRow(help_label('Eraser','Zigzag: back and forth over the picture. Along the lines: follows the lines it drew.'),style)
        form.addRow('',hand)
        form.addRow(help_label('Drawing hand','While it erases, the hand with the pencil stays in its corner, or '
                               'leaves the picture and comes back after.'),drawing)
        form.addRow(help_label('Eraser in','The other hand (you write with the right, the left one erases; it comes '
                               'from the bottom left), or the same hand (it puts the pencil down).'),held)
        def eraser_rows(*_):
            on=effect.currentText()=='Eraser'
            form.setRowVisible(style,on); form.setRowVisible(hand,on)
            form.setRowVisible(drawing,on and hand.isChecked()); form.setRowVisible(held,on and hand.isChecked())
        hand.toggled.connect(eraser_rows)
        effect.currentIndexChanged.connect(eraser_rows); eraser_rows()
        form.addRow(help_label('How long','How long the erasing takes.'),length)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return None
        k=target.currentIndex()
        verb='Erase' if effect.currentText()=='Eraser' else effect.currentText()
        return dict(target=self.scenes[k].get('uid'),target_k=k,name=f'{verb} {k+1} · {self.scene_label(k)}'[:40],
                    mode=eraser_clips.MODES[style.currentText()],duration=round(length.value(),2),
                    effect=effect.currentText(),hand=hand.isChecked(),
                    drawing_hand='leaves' if drawing.currentIndex()==1 else 'stays',
                    eraser_in='same' if held.currentIndex()==1 else 'other')

    def add_eraser(self):
        """exp.186: an Eraser clip at the playhead (whole video)."""
        import overlays
        if not self.drawing: return None
        if not self.all_scenes():
            self.preview_scope.setCurrentIndex(1); self.app_events()
        choice=self.eraser_dialog()
        if choice is None: return None
        item=overlays.new_eraser(choice['target'],choice['target_k'],choice['name'],mode=choice['mode'])
        item=self.add_overlay(item)
        item.update(duration=choice['duration'],effect=choice['effect'],hand=choice['hand'],
                    drawing_hand=choice['drawing_hand'],eraser_in=choice['eraser_in'])
        self.project_changes.mark_changed(); self.refresh()
        self.status.setText('Eraser added. Drag it on the timeline to choose when; double-click it to change it.')
        return item

    def text_out_clip(self):
        """exp.16: this element's Goes out clip (the Text panel's Out), or None."""
        if not (0<=self.scene_index<len(self.scenes)): return None
        uid=self.scenes[self.scene_index].get('uid')
        for item in getattr(self,'overlays',[]) or []:
            if item.get('kind')=='eraser' and uid and item.get('target')==uid:
                return item
        return None

    def sync_text_out(self):
        """The Text panel's Out shows this element's Goes out clip (one element alone: its own
        way out, which becomes a clip when a second element comes, exits_to_clips)."""
        if not hasattr(self,'text_out'): return
        item=self.text_out_clip()
        name='None' if item is None else (item.get('effect') or 'Eraser')
        if item is None and len(self.scenes)<2 and self.erase_mode.currentText()!='Off':
            mode=self.erase_mode.currentText()
            import eraser_clips
            name=mode if mode in eraser_clips.EFFECTS else 'Eraser'
            item={'duration':self.erase_time.value()}
        for widget in (self.text_out,self.text_out_time): widget.blockSignals(True)
        try:
            i=self.text_out.findText(name)
            self.text_out.setCurrentIndex(i if i>=0 else 0)
            if item is not None: self.text_out_time.setValue(float(item.get('duration',.8)))
        finally:
            for widget in (self.text_out,self.text_out_time): widget.blockSignals(False)

    def set_text_out(self):
        """exp.16 (Filmora's Out animations): the Text panel's Out makes, changes or removes this
        element's Goes out clip, right after it on the timeline (one way out per element)."""
        import overlays, eraser_clips
        if not (0<=self.scene_index<len(self.scenes)) or not self.drawing: return
        choice=self.text_out.currentText(); seconds=round(float(self.text_out_time.value()),2)
        item=self.text_out_clip()
        if len(self.scenes)<2 and item is None:
            # one element alone: its own way out (the timeline makes it a clip when a second
            # element comes); a Goes out clip is only drawn in the whole video of several
            mode='Off' if choice=='None' else (choice if choice in eraser_clips.EFFECTS else 'Zigzag (follows the shapes)')
            self.erase_time.setValue(seconds)
            self.erase_mode.setCurrentText(mode)
            self.project_changes.mark_changed(); self.refresh()
            return
        if choice=='None':
            if item is not None:
                self.overlays.remove(item)
                self.project_changes.mark_changed(); self.refresh()
            return
        effect=choice if choice in eraser_clips.EFFECTS else 'Eraser'
        if item is None:
            k=self.scene_index
            lay=self.timeline_layout()
            it=lay.items[k] if k<len(lay.items) else None
            verb='Erase' if effect=='Eraser' else effect
            item=overlays.new_eraser(self.scenes[k].get('uid'),k,f'{verb} {k+1} · {self.scene_label(k)}'[:40],
                                     start=round(it.start+it.length,2) if it is not None else 0.,
                                     duration=seconds,track=it.track if it is not None else 0)
            item.update(hand=effect=='Eraser')
            self.overlays.append(item)
        item.update(effect=effect,duration=seconds)
        self.project_changes.mark_changed(); self.refresh()

    def app_events(self):
        QApplication.processEvents()

    def add_sticker(self,shape='Arrow'):
        """exp.27: an arrow / circle / line at the playhead, drawing itself; chosen, with its
        settings in the Stickers panel."""
        import stickers
        if not self.drawing: return None
        item=self.add_overlay(stickers.new(shape))
        if hasattr(self,'show_right_panel'): self.show_right_panel('stickers')
        self.select_overlay(item['id'])
        self.status.setText(f'{shape} added at the playhead: drag it in the video to place it.')
        return item

    def sync_sticker_hand(self):
        """exp.29: stickers drawn by the hand use the drawing hand as the elements have it (left-
        handed: mirrored), its size, pen tip and resting corner."""
        import stickers
        if not any(o.get('kind')=='sticker' and o.get('drawing','Animated')!='Animated' for o in self.overlays):
            return
        try:
            s=self.settings_state()
            hand=self.hand if s.get('showhand',True) else None
            ax=float(s.get('ax',.08))
            if hand is not None and s.get('left_handed'):
                from tools_kit import mirrored
                hand=mirrored(hand); ax=1-ax
            stickers.set_hand(hand,float(s.get('handsize',.75)),(ax,float(s.get('ay',.13))),
                              s.get('hand_rest_corner') or 'Bottom right')
        except Exception as exc:
            import applog; applog.error('Sticker hand',exc)

    def settle_hands(self):
        """exp.43 (the user: the order makes no sense): the writing hand is one hand. Hand motions
        and stickers drawn by the hand wait until it is free (they never overlap an element's
        hand, or each other), and a sticker's hand starts from where the hand really is."""
        if getattr(self,'_settling',False) or not getattr(self,'drawing',None): return
        self._settling=True
        try:
            if self.hand_order(): self._memo={}
            self.sticker_homes()
        except Exception as exc:
            import applog; applog.error('Hand order',exc)
        finally:
            self._settling=False

    def hand_order(self):
        """exp.43-48: nothing is pushed (exp.47), and exp.48 (the user: the old way was right): a
        Hand motion put over a way back does not stop it; the way back follows its own path and,
        the moment the Hand motion starts, the hand goes on from where it is into the motion's
        path (the way back aims at the waiting hand, which the Hand motion moves). The take-over
        of exp.46 (_motion_cut: the hand stood still, then jumped) is removed."""
        changed=False
        for scene in self.scenes:
            if scene.pop('_motion_cut',None) is not None: changed=True
            scene.pop('_motion_cut_at',None)
        if changed:
            self._scene_cache={}; self._memo={}
        return []

    def motion_cuts(self):
        """exp.46: an element whose way back a Hand motion (or a sticker's hand) starts during: the hand stays where the
        drawing finished and the motion takes it from there (_motion_cut: element seconds,
        _motion_cut_at: whole-video seconds, on the element; the element keeps its length)."""
        import camera_clips
        import stickers
        starts=sorted([float(c['start']) for c in getattr(self,'cameras',[]) or []
                       if c.get('kind')==camera_clips.MOVE and not c.get('off')]
                      +[float(stickers.busy(o)[0]) for o in self.overlays            # a sticker's hand too
                        if o.get('kind')=='sticker' and not o.get('off') and stickers.hand_mode(o) and stickers.busy(o)])
        found={}
        for m in self.hand_marks():
            if len(m)<5: continue
            start,lead,draw,tail,k=m[:5]
            back=float(start)+float(lead)+float(draw)
            hit=next((t for t in starts if back-1e-3<=t<back+float(tail)-1e-3),None)
            if hit is not None and float(tail)>0:
                found[k]=(round(hit-float(start),4),round(hit,4))
        changed=False
        for k,s in enumerate(self.scenes):
            want=found.get(k)
            have=(s.get('_motion_cut'),s.get('_motion_cut_at')) if s.get('_motion_cut') is not None else None
            if want!=have:
                changed=True
                if want: s['_motion_cut'],s['_motion_cut_at']=want
                else: s.pop('_motion_cut',None); s.pop('_motion_cut_at',None)
        if changed:
            self._scene_cache={}; self._memo={}
        return changed

    def hand_spot_at(self,W,H,t):
        """exp.43: where the hand is (its pen tip on a W × H screen) while it waits at t, with the
        hand's height, or None (no waiting hand)."""
        import frame_render
        info=self.rest_hand_info(W,H,t,busy_too=True)
        if info is None: return None
        options,place=info
        rect=frame_render.rest_rect(W,H,options,t,place)
        if rect is None: return None
        ax,ay=options.get('anchor',(.1,.1))
        return (rect.x()+float(ax)*rect.width(),rect.y()+float(ay)*rect.height()),rect.height()*float(ay)

    def screen_corner(self,W,H):
        """exp.64: the hand's corner (Hand panel → Corner) on a W × H screen, as hand_spot_at
        gives it ((x, y), the hand's height below the tip), for when no waiting hand is known."""
        from frame_render import REST_CORNERS
        corner=self.hand_value('hand_rest_corner') if hasattr(self,'hand_rest_corner') else 'Bottom right'
        fx,fy=REST_CORNERS.get(corner,REST_CORNERS['Bottom right'])
        return (fx*W,fy*H),H*.1

    def sticker_screen_map(self,item,t,W,H):
        """exp.51: (to_screen, from_screen) between a sticker's W × H frame and the screen at t (its
        own page as the camera shows it; not the element's page)."""
        same=lambda x,y:(x,y)
        try:
            placed=self.text_view(t,W,H) if self.all_scenes() and len(self.scenes)>1 else None
        except Exception:
            placed=None
        if not placed: return same,same
        frames,place,view=placed
        mine=next((o for o in self.titles_split(t)[0] if o.get('id')==item.get('id')),None)
        k=min(max(0,int((mine or item).get('_page',0) or 0)),len(frames)-1)
        x,y,rw,rh=place(frames[k],view,W,H)
        to=lambda px,py:(x+px*rw/W,y+py*rh/H)
        back=lambda sx,sy:((sx-x)*W/max(1e-9,rw),(sy-y)*H/max(1e-9,rh))
        return to,back

    def migrate_stickers(self):
        """exp.70: stickers from before exp.70 get their clip starting where their hand starts."""
        import stickers
        return stickers.migrate(getattr(self,'overlays',None))

    def sticker_homes(self):
        """exp.43/51: for each sticker drawn by the hand, in time order: where its hand comes from
        (_home_screen: where the waiting hand is when it starts; outside the picture: below the
        middle, or its own start) and where its hand really ends (_end_screen: the point its hand
        is painted at, on the screen; the waiting hand stays there and the next hand / Hand motion
        starts there). Shares of the screen."""
        import stickers
        self.migrate_stickers()                # exp.70 (a pasted or restored older sticker too)
        W=960; H=round(W*self.board_aspect())
        items=[o for o in self.overlays if o.get('kind')=='sticker']
        for o in items:
            if not stickers.hand_mode(o) or o.get('off'):
                o.pop('_home_screen',None); o.pop('_home_outside',None); o.pop('_end_screen',None)
                o.pop('_back_screen',None)
        for o in sorted((o for o in items if stickers.hand_mode(o) and not o.get('off') and stickers.busy(o)),
                        key=lambda o: stickers.busy(o)[0]):
            span=stickers.busy(o)
            # where it comes from (earlier stickers' ends are already known: they park the hand)
            found=None if o.get('hand_way')=='Comes in and leaves' else self.hand_spot_at(W,H,span[0]+1e-4)
            if found is None and o.get('hand_way')!='Comes in and leaves':
                found=self.screen_corner(W,H)          # exp.64: no waiting hand: the screen's corner
            if found is None:
                o.pop('_home_screen',None); o.pop('_home_outside',None)
            else:
                (x,y),below=found
                outside=not (0.<=x<=W and 0.<=y<=H)
                own=o.get('hand_start')
                if own and (outside or o.get('hand_begin')=='free'):
                    if outside or self.hand_source_at(span[0]-1e-3)==('corner',None):   # exp.44: its own start
                        x,y=float(own[0])*W,float(own[1])*H
                elif outside:
                    x,y=W/2.,H+below+2.
                o['_home_screen']=[round(x/W,4),round(y/H,4)]; o['_home_outside']=outside
            # exp.64 (the user: a new camera position has its own corner): where its way back
            # ends: where the waiting hand is when it finishes (the corner of the camera then,
            # moved by any Hand motion), like an element's hand; outside the picture: below the middle
            o.pop('_back_screen',None)
            if o.get('hand_way')!='Comes in and leaves':
                back=self.hand_spot_at(W,H,float(span[1])) or self.screen_corner(W,H)
                if back is not None:
                    (bx,by),below=back
                    if not (0.<=bx<=W and 0.<=by<=H): bx,by=W/2.,H+below+2.
                    o['_back_screen']=[round(bx/W,4),round(by/H,4)]
            # where its hand really ends
            if o.get('hand_way')=='Comes in and leaves':
                o.pop('_end_screen',None); continue
            t=float(span[1])-1e-3
            to,_=self.sticker_screen_map(o,t,W,H)
            tip=stickers.hand_tip(o,t,W,H,stickers.home_on_frame(o,W,H,W,None,to),
                                  stickers.home_on_frame(o,W,H,W,None,to,'_back_screen'))
            if tip is None:
                o.pop('_end_screen',None); continue
            ex,ey=to(*tip); o['_end_screen']=[round(ex/W,4),round(ey/H,4)]

    def hand_busy_spans(self):
        """exp.29: [(from, to)] whole-video seconds while an element's hand draws (comes in, draws,
        goes back to its corner)."""
        from frame_render import hand_window
        out=[]
        try:
            items=self.timeline_layout().items if len(self.scenes)>1 else None
        except Exception:
            items=None
        if items is None:
            if not self.drawing: return out
            d,o=self.drawing,self.options()
            w=hand_window(d,o)
            out.append((0.,float(w[0]) if w else float(self.scene_seconds())))
            return out
        hidden=self.hidden_elements()
        for it in items:
            if it.k in hidden or self.scenes[it.k].get('hand_off') or self.scenes[it.k].get('art_off'): continue
            d,o,_,_=self.preview_scene(it.k,960,540)
            w=hand_window(d,o)
            busy=float(w[0]) if w else min(float(it.length),float(o.get('duration',it.length) or it.length))
            out.append((float(it.start),float(it.start)+busy))
        return out

    def place_hand_sticker(self,item):
        """exp.29 (the user): a sticker drawn by the hand waits for the other hand: if its hand
        would work while an element's hand draws, it starts after that hand is done."""
        import stickers
        if item is None or item.get('kind')!='sticker' or not stickers.hand_mode(item): return False
        spans=sorted(self.hand_busy_spans())     # exp.48: as before exp.46 (a sticker waits for the whole hand)
        moved=False
        for _ in range(len(spans)+1):
            mine=stickers.busy(item)
            clash=next(((a,b) for a,b in spans if mine[0]<b-1e-6 and mine[1]>a+1e-6),None)
            if clash is None: break
            # exp.34 (the user: the sticker would not move): its own way in, not a fixed 0.5 s (a
            # longer way in landed it on the other hand again, so every drag came back to one spot)
            # exp.70: its way in starts at its clip's start (older ones: the way in came before it)
            item['start']=round(clash[1]+(0. if item.get('clip_v2') else stickers.ways(item)[0])+.005,2); moved=True
        if moved:
            self.status.setText(f'"{item.get("name","")}" waits for the drawing hand: it starts at '
                                f'{item["start"]:.1f} s (a hand draws one thing at a time).')
        return moved

    def add_overlay_text(self):
        import overlays
        if not self.drawing: return None
        item=self.add_overlay(overlays.new_text())
        self.edit_overlay(item['id'])
        return item

    def element_camera_marks(self,items=None):
        """exp.115: the elements' own cameras on the Camera row: [(k, start, length, until)],
        whole-video seconds; `until`: where the camera move after it has fully taken over."""
        try:
            lay=self.timeline_layout()
        except Exception:
            return []
        ends={m.k:m.end for m in lay.moves}
        marks=[]
        for it in lay.items:
            plan=self.preview_scene(it.k,960,540)[1].get('cam_plan')
            if not plan or (plan[0]<=100.01 and plan[3]<=100.01): continue
            begin,length=float(plan[6]),float(plan[7])
            start=it.start+begin
            until=ends.get(it.k,it.end)
            marks.append((it.k,start,length,until if start+length>until else None))
        return marks

    def edit_element_camera(self,k):
        """An element's own camera clicked on the timeline: that element, Camera panel."""
        if k!=self.scene_index: self.timeline_element_clicked(k)
        if self.scene_index==k and hasattr(self,'show_left_panel'):
            self.show_left_panel('camera')

    def go_to_overlay(self,k,oid):
        """Whole video: another element's text or picture clicked on the timeline: work on that
        element, with it chosen (the preview stays on the whole video)."""
        self.timeline_element_clicked(k)
        if self.scene_index==k and self.find_overlay(oid) is not None:
            self.select_overlay(oid)

    def find_overlay(self,oid):
        return next((o for o in self.overlays if o.get('id')==oid),None)

    def select_overlay(self,oid):
        """One text chosen ('' / None: none). exp.117: choosing one leaves the others."""
        if oid and getattr(self,'selected_camera',None):
            self.selected_camera=None; self.fill_camera_panel(); self.sync_camera_timeline()
        self.selected_overlay=oid or None
        self.selected_overlays={oid} if oid else set()
        self.sync_titles_choice()
        self.refresh()

    def toggle_overlay(self,oid):
        """Ctrl+click: add a text to the choice, or take it out."""
        chosen=set(getattr(self,'selected_overlays',set()))
        if self.selected_overlay: chosen.add(self.selected_overlay)
        if oid in chosen: chosen.discard(oid)
        else: chosen.add(oid)
        self.selected_overlays=chosen
        if self.selected_overlay not in chosen:
            self.selected_overlay=next(iter(chosen),None)
        if oid in chosen: self.selected_overlay=oid
        self.sync_titles_choice()
        self.refresh()

    def chosen_overlays(self):
        ids=set(getattr(self,'selected_overlays',set()))
        if self.selected_overlay: ids.add(self.selected_overlay)
        return [o for o in self.overlays if o.get('id') in ids]

    def sync_titles_choice(self):
        tl=self.stage_timeline
        tl.selected_overlay=self.selected_overlay
        tl.selected_overlays=set(getattr(self,'selected_overlays',set()))
        tl.update()
        if hasattr(self,'sync_sticker_panel'): self.sync_sticker_panel()     # exp.27

    def toggle_text_track(self,t):
        """A text track's hide button: its texts are not in the video (exp.117)."""
        hidden=set(getattr(self,'text_hidden',set()))
        self.record_structure('hide text track')
        if t in hidden: hidden.discard(t)
        else: hidden.add(t)
        self.text_hidden=hidden
        self.stage_timeline.text_hidden=set(hidden)
        self.project_changes.mark_changed()
        self.refresh()

    def visible_titles(self):
        """The texts in the video: not on a hidden track (exp.118: the element tracks' own
        hide buttons)."""
        self.mark_title_holds()
        hidden=set(getattr(self,'text_hidden',set()))
        hidden|={int(t) for t,f in (getattr(self,'track_flags',{}) or {}).items() if f.get('hidden')}
        return [o for o in self.overlays if int(o.get('track',0)) not in hidden and not o.get('off')]   # exp.208: E

    def mark_title_holds(self):
        """exp.123: a text lives on its page like the drawings: the page the camera shows when
        it starts ('_page'); with no way out it stays there to the end of the video ('_until'),
        so the camera can move away from it and come back to it."""
        if not self.overlays: return
        try:
            end=self.video_length()
            lay=self.timeline_layout() if len(self.scenes)>1 else None
        except Exception:
            end,lay=None,None
        import overlays as _ov
        import timeline_render
        import rest_hands
        rest_hands.mark_carried(self.overlays)          # SPEC-001: what a resting hand carries
        for o in self.overlays:
            clip_end=_ov.end_of(o)
            o['_until']=round(max(clip_end,end or clip_end),3)
            try:
                o['_page']=timeline_render.page_of(lay,float(o.get('start',0))) if lay is not None else 0
            except Exception:
                o['_page']=0

    def text_view(self,seconds,width,height):
        """(frames, place, view) of the camera at `seconds` (whole video), for drawing the texts
        on their pages; None: on the screen as it is (This element, one element)."""
        if not self.all_scenes() or self.board_mode(): return None
        try:
            from timeline_model import state_at
            import timeline_render
            lay=self.timeline_layout()
            world=self.preview_world(width,height)
            elements=[]
            for k in range(len(self.scenes)):
                _,_,secs,camera=self.preview_scene(k,width,height)
                elements.append(dict(camera=self.video_camera(k,camera,secs),transition=self.scenes[k]['transition'],
                                     move_seconds=self.scenes[k]['transition_seconds']))
            view=timeline_render.view_of(world,lay,state_at(lay,seconds),elements)
            if self.zoomed_out():
                z=self.preview_zoom_out; px,py=getattr(self,'preview_pan',(0.,0.))
                w=view[2]*z; view=(view[0]+px*w,view[1]+py*w*world.aspect,w)
            return world.frames,world.place,view
        except Exception as exc:
            import applog; applog.error('Texts on their pages',exc)
            return None

    def text_rect(self,item,seconds,width,height):
        """Where the text's page is on the preview now (x, y, w, h)."""
        placed=self.text_view(seconds,width,height)
        if placed is None: return (0.,0.,float(width),float(height))
        frames,place,view=placed
        k=min(max(0,int(item.get('_page',0) or 0)),len(frames)-1)
        return place(frames[k],view,width,height)

    def titles_split(self,seconds):
        """(on top, under): the texts over every element being drawn at `seconds`, and the
        ones on a lower track than one of them (drawn inside the frame, under it)."""
        shown=self.visible_titles()
        if not self.all_scenes(): return shown,[]
        try:
            lay=self.timeline_layout()
            if lay.sequential: return shown,[]
            from timeline_model import state_at
            hidden=self.hidden_elements()
            tracks={it.k:it.track for it in lay.items}
            top=max([tracks[k] for k,_ in state_at(lay,seconds).active if k not in hidden],default=-1)
        except Exception:
            return shown,[]
        # exp.168 (the user): nothing is above the hand: every text goes into the picture (on its
        # track, under the elements of higher tracks), and the hand is drawn over all of it.
        return [],list(shown)

    def move_overlay_clip(self,oid,start,duration,track):
        item=self.find_overlay(oid)
        if item is None: return
        if not getattr(self,'_clip_recorded',None)==oid:          # one undo step per drag
            self.record_structure('move text'); self._clip_recorded=oid
            self._clip_from={o['id']:float(o.get('start',0)) for o in self.chosen_overlays()}
            self._clip_from[oid]=float(item.get('start',0))
        moved=abs(float(duration)-float(item.get('duration',3)))<1e-6
        if item.get('kind')=='eraser':
            start=max(float(start),self.paint_end_of(item))    # exp.194: not before the painting ends
        item.update(start=start,duration=duration,track=track)
        if item.get('kind')=='sticker': self.place_hand_sticker(item)    # exp.29: waits for the drawing hand
        if moved:                          # the other chosen texts move with it (exp.117)
            starts=getattr(self,'_clip_from',{})
            shift=float(start)-starts.get(oid,float(start))
            for o in self.chosen_overlays():
                if o is not item and o['id'] in starts:
                    o['start']=round(max(0.,starts[o['id']]+shift),2)
        self.project_changes.mark_changed()
        self.refresh()

    def overlay_clip_done(self,oid):
        self._clip_recorded=None

    def edit_overlay(self,oid):
        from overlay_dialog import OverlayDialog
        import copy
        item=self.find_overlay(oid)
        if item is None: return
        if item.get('kind')=='rest_hand':               # exp.68: its own window
            self.select_overlay(oid); return self.open_rest_hand_window(oid)
        if item.get('kind')=='sticker':                 # exp.27: its settings are in the Stickers panel
            if hasattr(self,'show_right_panel'): self.show_right_panel('stickers')
            self.select_overlay(oid)
            return self.open_sticker_window(oid)        # exp.60 (the user): and its own window
        if item.get('kind')=='eraser':                  # exp.186
            choice=self.eraser_dialog(item)
            if choice is None: return
            self.record_structure('edit eraser'); item.update(choice)
            self.project_changes.mark_changed(); self.refresh(); return
        self.selected_overlay=oid
        before=copy.deepcopy(item)
        self.record_structure('text settings')
        dialog=OverlayDialog(self,item,max(item.get('duration',3)+item.get('start',0),self.video_length()),
                             changed=lambda it: self.refresh())
        dialog.exec()
        if dialog.deleted:
            self.overlay_action(oid,'delete',recorded=True); return
        if item==before and self.project_undo and self.project_undo[-1][3]=='text settings':
            self.project_undo.pop(); self.update_history_controls()      # nothing changed
        self.refresh()

    def sticker_moment(self,item,seconds,width=960):
        """exp.60: (picture, page) for the sticker window: the video at `seconds` with everything
        in it but this sticker, and where the sticker's page is in that picture (x, y, w, h)."""
        import timeline_render
        height=round(width*self.board_aspect())
        if len(self.scenes)>1:
            lay=self.timeline_layout()
            base=self.all_scenes_frame(width,height,max(0.,min(1.,seconds/max(1e-6,lay.total))))[0]
        else:
            base=self.render_view(max(0.,min(1.,seconds/max(1e-6,self.scene_seconds()))),width)
        base=base.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        W,H=base.width(),base.height()
        others=[o for o in self.titles_split(seconds)[0] if o.get('id')!=item.get('id')]
        placed=self.text_view(seconds,W,H)
        base=timeline_render.paint_texts(base,others,seconds,*placed) if placed else \
            timeline_render.paint_texts(base,others,seconds)
        if placed:
            frames,place,view=placed
            k=min(max(0,int(item.get('_page',0) or 0)),len(frames)-1)
            page=tuple(float(v) for v in place(frames[k],view,W,H))
        else:
            page=(0.,0.,float(W),float(H))
        return base,page

    def open_sticker_window(self,oid):
        """exp.60 (the user): a sticker in its own window: the video around it at that moment;
        move, size, turn, colour and shadow. One undo step."""
        import copy
        from sticker_dialog import StickerDialog
        from PySide6.QtWidgets import QDialog
        item=self.find_overlay(oid)
        if item is None or item.get('kind')!='sticker' or not self.drawing: return None
        if len(self.scenes)>1 and not self.all_scenes(): self.preview_scope.setCurrentIndex(1)
        if getattr(self,'selected_overlay',None)!=oid: self.select_overlay(oid)   # the panel shows it too
        self.mark_title_holds()
        start,length=float(item.get('start',0)),max(.1,float(item.get('duration',3)))
        draw=float(item.get('draw_seconds',.8))
        t=start+max(.05,min(length-draw-.05 if length>2*draw+.1 else length*.5,draw+.3))
        dialog=StickerDialog(self,item,lambda it,sec: self.sticker_moment(it,sec),t)
        try:
            accepted=dialog.exec()==QDialog.DialogCode.Accepted
            values=dialog.values() if accepted else {}
        finally:
            dialog.hide(); dialog.deleteLater()          # not kept until the program ends
        if not accepted or not values: return False
        self.record_structure('sticker window')
        item.update(values)
        import stickers
        if stickers.hand_mode(item): self.place_hand_sticker(item)
        self.project_changes.mark_changed()
        if hasattr(self,'sync_sticker_panel'): self.sync_sticker_panel()
        self.sync_titles_timeline(); self.refresh()
        self.status.setText(f'Sticker "{item.get("name") or item.get("shape")}" changed. Ctrl+Z undoes it.')
        return True

    def overlay_action(self,oid,action,recorded=False):
        import copy, uuid
        item=self.find_overlay(oid)
        if item is None: return
        if action=='edit':
            self.edit_overlay(oid); return
        if not recorded: self.record_structure(action+' text')
        if action=='duplicate':
            twin=copy.deepcopy(item); twin['id']=uuid.uuid4().hex[:10]
            twin['track']=max(int(o.get('track',0)) for o in self.overlays)+1
            self.overlays.append(twin); self.selected_overlay=twin['id']; self.selected_overlays={twin['id']}
        elif action=='delete':
            gone={o['id'] for o in self.chosen_overlays()} if oid in {o['id'] for o in self.chosen_overlays()} else set()
            gone.add(oid)                  # exp.117: every chosen text goes
            self.overlays=[o for o in self.overlays if o.get('id') not in gone]
            if self.selected_overlay in gone: self.selected_overlay=None
            self.selected_overlays=set()
            self.status.setText(f'Overlay "{item.get("name","")}" deleted (Ctrl+Z brings it back).')
        self.project_changes.mark_changed(); self.refresh()

    def overlay_at(self,x,y):
        """The overlay shown at (x, y) of the preview now (the selected one first), or None."""
        import overlays
        if self.canvas.frame is None or not self.overlays: return None
        if self.board_mode() or self.zoomed_out(): return None
        W,H=self.canvas.frame.width(),self.canvas.frame.height()
        t=self.video_seconds()                   # in whole-video time (exp.116), on its page (exp.123)
        order=sorted(self.visible_titles(),key=lambda o: (o.get('id')!=self.selected_overlay,-int(o.get('track',0))))
        for item in order:
            if overlays.state_at(item,t) is None: continue
            rx,ry,rw,rh=self.text_rect(item,t,W,H)
            bx,by,bw,bh=overlays.box(item,W,H)
            bx,by,bw,bh=rx+bx*rw/W,ry+by*rh/H,bw*rw/W,bh*rh/H
            if bx-6<=x<=bx+bw+6 and by-6<=y<=by+bh+6:
                return item
        return None

    def overlay_box(self):
        """Dashed box around the selected overlay on the preview (frame pixels), or None.

        exp.114: asked while the preview is PAINTED, so it must never do real work there:
        in Whole video, finding the box needs the timeline of every element, which can load
        and plan elements and repaint the window (a paint inside a paint: StrokeScribe froze).
        The box is worked out just after the paint and kept until something changes."""
        key=(self.selected_overlay,round(float(self.position),5),self.scene_index,
             self.preview_scope.currentIndex(),
             None if self.canvas.frame is None else (self.canvas.frame.width(),self.canvas.frame.height()),
             repr(__import__('overlays').light(self.find_overlay(self.selected_overlay))) if self.selected_overlay else None)
        if self.zoomed_out() and self.canvas.frame is not None:
            # exp.121: zoomed out: the dashed frame is what the video shows (it can be hidden).
            if hasattr(self,'preview_frame_toggle') and not self.preview_frame_toggle.isChecked(): return None
            return self.camera_frame_rect(self.canvas.frame.width(),self.canvas.frame.height())
        if getattr(self,'selected_camera',None):
            return self.camera_box()                 # cheap: no timeline work
        cached=getattr(self,'_box_cache',None)
        if cached is not None and cached[0]==key:
            return cached[1]
        if not self.selected_overlay:
            self._box_cache=(key,None); return None
        if not getattr(self,'_box_pending',False):
            self._box_pending=True
            def work():
                self._box_pending=False
                if getattr(self,'_closed',False): return
                try:
                    box=self.compute_overlay_box()
                except Exception as exc:
                    import applog; applog.error('Overlay box',exc); box=None
                self._box_cache=(key,box)
                self.canvas.update()
            QTimer.singleShot(0,work)
        return cached[1] if cached is not None and cached[0][0]==key[0] else None

    def compute_overlay_box(self):
        import overlays
        item=self.find_overlay(self.selected_overlay) if self.selected_overlay else None
        if item is None or self.canvas.frame is None or self.board_mode(): return None
        t=self.video_seconds()
        if overlays.state_at(item,t) is None: return None
        W,H=self.canvas.frame.width(),self.canvas.frame.height()
        rx,ry,rw,rh=self.text_rect(item,t,W,H)
        bx,by,bw,bh=overlays.box(item,W,H)
        return (rx+bx*rw/W,ry+by*rh/H,bw*rw/W,bh*rh/H)

    def show_error(self,text):
        """Something went wrong: say so (the details are in the log)."""
        if hasattr(self,'status'):
            self.status.setText('⚠ Something went wrong: '+text[:160]+'  •  Details: Help → Open log folder')

    def open_log_folder(self):
        import applog
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(applog.folder())))

    def copy_selection(self,focus=None):
        """exp.57 (the user): Ctrl+C copies what is chosen (clipboard_edit)."""
        import clipboard_edit
        return clipboard_edit.copy_selection(self,focus if focus is not None else QApplication.focusWidget(),
                                             lines_only=getattr(self,'_advanced',None) is not None)

    def paste_selection(self,focus=None):
        """exp.57: Ctrl+V pastes it (at the playhead)."""
        import clipboard_edit
        if self._artwork_busy(): return None
        return clipboard_edit.paste(self,focus if focus is not None else QApplication.focusWidget(),
                                    lines_only=getattr(self,'_advanced',None) is not None)

    def copy_log(self):
        import applog
        QApplication.clipboard().setText(applog.tail(300))
        self.status.setText('The last part of the log is copied: paste it in the chat with Henry.')

    # ------------------------------------------------------------ background
    # exp.207 (the user, like Filmora): the Background row of the timeline (background_track.py)
    def background_at(self,seconds):
        """(preview Background index, custom colour) at `seconds` of the video."""
        main=(self.preview_background.currentIndex(),getattr(self,'background_color',None))
        pieces=getattr(self,'background_pieces',None)
        if not pieces or self.board_mode(): return main
        import background_track
        from backgrounds import BACKGROUND_ITEMS
        piece=pieces[background_track.index_at(pieces,seconds)]
        if piece.get('hidden'): return (0,None)
        choice=piece.get('choice')
        if choice is None or choice not in BACKGROUND_ITEMS: return main
        return (BACKGROUND_ITEMS.index(choice),piece.get('colour') if choice=='Custom colour…' else main[1])

    def apply_background_at(self,seconds):
        index,colour=self.background_at(seconds)
        if (self.canvas.background,self.canvas.custom_colour)!=(index,colour):
            self.canvas.custom_colour=colour; self.canvas.set_background(index)

    def sync_background_row(self):
        """The Background row on the timeline (whole video, or a video of one element)."""
        timeline=getattr(self,'stage_timeline',None)
        if timeline is None or not hasattr(timeline,'set_background_row'): return
        import background_track
        from backgrounds import spec
        main=spec(self.preview_background.currentText(),getattr(self,'background_color',None))
        shown=bool(timeline.items) or len(self.scenes)<2
        total=self.video_length() if shown else 0.
        pieces=getattr(self,'background_pieces',[]) or []
        rows=[]
        for i,start,end in (background_track.ranges(pieces,total) if pieces else [(None,0.,total)]):
            piece=pieces[i] if i is not None else None
            value=background_track.spec_of(piece,main)
            rows.append((i,start,end,background_track.swatch(value),
                         background_track.label(piece,self.preview_background.currentText()) if piece is not None
                         else f'Video background ({self.preview_background.currentText()})'))
        timeline.video_end=getattr(self,'video_end',None) if len(self.scenes)>1 else None    # exp.230
        timeline.set_background_row(rows if shown else None)

    def background_menu(self,i,seconds,where):
        """A piece of the Background row clicked: its background, hide it, split it…"""
        from PySide6.QtWidgets import QMenu
        import background_track
        pieces=background_track.normalise(getattr(self,'background_pieces',[]) or [])
        i=background_track.index_at(pieces,seconds) if pieces else 0
        piece=pieces[i] if pieces else dict(choice=None,hidden=False)
        menu=QMenu(self)
        title=menu.addAction(background_track.label(piece,self.preview_background.currentText()) if pieces
                             else f'Video background ({self.preview_background.currentText()})')
        title.setEnabled(False)
        menu.addSeparator()
        look=menu.addMenu('Background')
        a=look.addAction(f'The video\'s Background ({self.preview_background.currentText()})',
                         lambda: self.change_background_pieces(lambda p: background_track.set_choice(p,i,None),'background'))
        a.setCheckable(True); a.setChecked(piece.get('choice') is None and not piece.get('hidden'))
        look.addSeparator()
        for choice in background_track.CHOICES:
            a=look.addAction(choice,lambda choice=choice: self.choose_piece_background(i,choice))
            a.setCheckable(True); a.setChecked(piece.get('choice')==choice and not piece.get('hidden'))
        hide=menu.addAction('Hide (transparent)',lambda: self.change_background_pieces(
            lambda p: background_track.set_hidden(p,i,not piece.get('hidden')),'hide background'))
        hide.setCheckable(True); hide.setChecked(bool(piece.get('hidden')))
        menu.addSeparator()
        menu.addAction(f'Split here ({seconds:.2f} s)',lambda: self.change_background_pieces(
            lambda p: background_track.split(p,seconds),'split background'))
        play=self.video_seconds()
        if abs(play-seconds)>.05:
            menu.addAction(f'Split at the playhead ({play:.2f} s)',lambda: self.change_background_pieces(
                lambda p: background_track.split(p,play),'split background'))
        if pieces and i>0:
            menu.addAction('Join with the piece before',lambda: self.change_background_pieces(
                lambda p: background_track.remove_cut(p,i),'join background'))
        if pieces:
            menu.addSeparator()
            menu.addAction('Reset the whole row',lambda: self.change_background_pieces(lambda p: [],'reset background'))
        menu.exec(where)

    def choose_piece_background(self,i,choice):
        import background_track
        colour=None
        if choice=='Custom colour…':
            current=(getattr(self,'background_pieces',[]) or [{}])
            start=(current[i] if 0<=i<len(current) else {}).get('colour') or getattr(self,'background_color',None) or '#f5f0e4'
            picked=QColorDialog.getColor(QColor(start),self,'Background colour')
            if not picked.isValid(): return
            colour=picked.name()
        self.change_background_pieces(lambda p: background_track.set_choice(p,i,choice,colour),'background')

    def change_background_pieces(self,change,what):
        import background_track
        self.record_structure(what)
        self.background_pieces=background_track.tidy(change(background_track.normalise(getattr(self,'background_pieces',[]) or [])))
        self.project_changes.mark_changed()
        self.sync_background_row(); self.refresh()

    def background_cut_moved(self,i,seconds,done):
        """A cut of the Background row dragged (done: let go)."""
        import background_track
        if done:
            self.background_pieces=background_track.tidy(self.background_pieces)
            self.project_changes.mark_changed()
        else:
            if not getattr(self,'_bg_drag_recorded',False):
                self.record_structure('move background cut'); self._bg_drag_recorded=True
            self.background_pieces=background_track.move_cut(self.background_pieces,i,seconds)
        if done: self._bg_drag_recorded=False
        self.sync_background_row(); self.apply_background_at(self.shown_seconds())

    def video_end_moved(self,seconds,done):
        """exp.230 (the user: let me make the video longer to move the hand without a new
        picture): the end of the Background row dragged. Back to the last element (or before
        it): the video ends with its last element again."""
        if len(self.scenes)<2: return
        if not getattr(self,'_end_drag_recorded',False):
            self.record_structure('video length'); self._end_drag_recorded=True
        saved=getattr(self,'video_end',None); self.video_end=None
        self.__dict__.pop('_memo',None)
        try:
            natural=self.timeline_layout().total
        finally:
            self.video_end=saved
        seconds=float(seconds)
        self.video_end=round(seconds,2) if seconds>natural+.05 else None
        self.__dict__.pop('_memo',None)
        if done:
            self._end_drag_recorded=False
            self.project_changes.mark_changed()
            total=self.video_length()
            self.status.setText(f'The video now lasts {total:.1f} s.' if self.video_end else
                                'The video ends with its last element again.')
        self.fill_scenes() if hasattr(self,'fill_scenes') and done else None
        self.sync_background_row(); self.sync_camera_timeline()
        try: self.stage_timeline.update()
        except Exception: pass
        if done: self.clear_frames(); self.refresh()

    def export_backgrounds(self):
        from export_job import backgrounds_from_settings
        out=backgrounds_from_settings(self.settings_state())
        if len(self.scenes)>1: out.pop('background_pieces',None)    # one element alone: not the video's times
        return out

    def background_spec(self):
        from backgrounds import spec
        return spec(self.preview_background.currentText(),getattr(self,'background_color',None))

    def show_background(self):
        self.canvas.custom_colour=getattr(self,'background_color',None)
        self.canvas.set_background(self.preview_background.currentIndex())

    def background_chosen(self,index):
        """Custom colour…: pick the colour."""
        if self.preview_background.itemText(index).startswith('Custom'):
            colour=QColorDialog.getColor(QColor(getattr(self,'background_color',None) or '#f5f0e4'),self,'Background colour')
            if colour.isValid():
                self.background_color=colour.name()
                self.preview_background.setItemText(index,'Custom colour…')
            self.show_background(); self.note_change()

    # ------------------------------------------------------------ exp.28: Ctrl+T, resize on the preview
    def toggle_transform(self,on=None):
        """Ctrl+T (the user, like Photoshop's Free Transform): handles on the chosen text or
        sticker (else the element's picture, in This element) to make it bigger or smaller by
        dragging a corner. Ctrl+T again, Enter or Esc: done."""
        on=not getattr(self,'transforming',False) if on is None else bool(on)
        if on and self.transform_target() is None:
            self.status.setText('Ctrl+T: choose a text or sticker in the preview, or open "This element" '
                                'to resize the picture.')
            on=False
        self.transforming=on
        if on: self.playing=False
        self.canvas.setMouseTracking(on)
        if hasattr(self,'transform_done_key'):
            # one shortcut per key (two on Esc cancel each other): full screen's Esc waits meanwhile
            was=getattr(self,'transforming_prev',None)
            if on and not was and hasattr(self,'exit_fullscreen_key'):
                self._fullscreen_esc=self.exit_fullscreen_key.isEnabled(); self.exit_fullscreen_key.setEnabled(False)
            elif not on and was and hasattr(self,'exit_fullscreen_key'):
                self.exit_fullscreen_key.setEnabled(getattr(self,'_fullscreen_esc',False))
            self.transforming_prev=on
            self.transform_done_key.setEnabled(on); self.transform_esc_key.setEnabled(on)
        self.status.setText('Resize: drag a corner; turn: drag the round handle (Shift: 15° steps); drag inside to move. '
                            'Ctrl+T, Enter or Esc when done.' if on
                            else self.status.text() if not self.status.text().startswith('Resize:') else 'Resize done.')
        self.canvas.update()

    def transform_target(self):
        """('overlay', item) / ('element', None) / None: what Ctrl+T resizes now."""
        item=self.find_overlay(getattr(self,'selected_overlay',None)) if self.selected_overlay else None
        if item is not None and item.get('kind')!='eraser':
            return ('overlay',item)
        if self.drawing and not self.all_scenes() and not self.board_mode():
            return ('element',None)
        return None

    def transform_box(self):
        """The Ctrl+T box in frame pixels, or None (cheap: asked while the preview is painted)."""
        if not getattr(self,'transforming',False): return None
        target=self.transform_target()
        if target is None: return None
        if target[0]=='overlay':
            return self.overlay_box()
        if 0<=self.scene_index<len(self.scenes) and self.scenes[self.scene_index].get('camera_step'):
            return None                                  # exp.59: a camera has no picture to resize
        lines=self.preview_lines()
        pts=[pt for line in lines for pt in line]
        if not pts: return None
        xs=[x for x,_ in pts]; ys=[y for _,y in pts]
        return (min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys))

    def transform_angle(self):
        """exp.61: the angle (degrees) of the chosen sticker / text / picture on top, or None
        (an element's picture, a camera: they cannot turn). Cheap: asked while painting."""
        if getattr(self,'selected_camera',None) or self.zoomed_out(): return None
        oid=getattr(self,'selected_overlay',None)
        item=self.find_overlay(oid) if oid else None
        if item is None or item.get('kind')=='eraser': return None
        return float(item.get('rotation',0) or 0)

    def transform_rotate(self,kind,degrees):
        """exp.61 (the user): the Ctrl+T box's round handle turns the chosen thing on top."""
        oid=getattr(self,'selected_overlay',None)
        item=self.find_overlay(oid) if oid else None
        if item is None: return
        if kind=='start':
            self.playing=False; self.record_structure('turn on the screen'); return
        if kind=='move':
            item['rotation']=round(float(degrees),1)
            self._box_cache=None; self.refresh(); return
        self.project_changes.mark_changed()
        if hasattr(self,'sync_sticker_panel'): self.sync_sticker_panel()
        self.status.setText(f'"{item.get("name","")}" turned to {float(item.get("rotation",0) or 0):.0f}°. '
                            'Shift while turning: steps of 15°.')
        self.refresh()

    def transform_drag(self,kind,factor):
        target=self.transform_target()
        if target is None: return
        what,item=target
        if kind=='start':
            self.playing=False
            if what=='overlay':
                self.record_structure('resize on the screen')
                self._transform_from=float(item.get('size',.3))
            else:
                self._transform_from=self.artwork_size.value()
            return
        base=getattr(self,'_transform_from',None)
        if base is None: return
        if kind=='move':
            if what=='overlay':
                item['size']=round(max(.01,min(3.,base*factor)),4)
                self._box_cache=None; self.refresh()
            else:
                self.artwork_size.setValue(round(max(self.artwork_size.minimum(),
                                                     min(self.artwork_size.maximum(),base*factor)),1))
        else:
            self._transform_from=None
            if what=='overlay':
                self.project_changes.mark_changed()
                if hasattr(self,'sync_sticker_panel'): self.sync_sticker_panel()
                self.status.setText(f'"{item.get("name","")}" resized.')
            else:
                self.commit_history()
                self.status.setText(f'Picture size {self.artwork_size.value():.0f}%.')
            self.refresh()

    def drag_picture(self,kind,dx,dy):
        """Drag on the preview: move the picture on the page (Position X / Y), or a frame on the Board."""
        if self.camera_editing() and (kind=='start' or getattr(self,'_cam_drag',None) is not None):
            if self.drag_camera_frame(kind,dx,dy): return True
        if self.zoomed_out() and (kind=='start' or getattr(self,'_pan_drag',None) is not None):
            # exp.122: zoomed out, drag the preview to look around (the video is not changed).
            if kind=='start':
                self._pan_drag=getattr(self,'preview_pan',(0.,0.)); self.playing=False; return True
            if kind=='move':
                z=self.preview_zoom_out; x0,y0=self._pan_drag
                limit=(z-1)/2+.5
                self.preview_pan=(max(-limit,min(limit,x0-dx)),max(-limit,min(limit,y0-dy)))
                self._playhead_only=True; self.refresh()
            else:
                self._pan_drag=None
            return True
        if self.board_mode() or (kind!='start' and getattr(self,'_board_drag',None)):
            return self.board_drag(kind,dx,dy)
        if kind=='start':
            item=self.overlay_at(dx,dy)
            if item is not None:
                self.playing=False
                if item['id'] not in getattr(self,'selected_overlays',set()):
                    self.selected_overlays={item['id']}
                self.selected_overlay=item['id']
                self.record_structure('move text on the screen')
                W,H=self.canvas.frame.width(),self.canvas.frame.height()
                rx,ry,rw,rh=self.text_rect(item,self.video_seconds(),W,H)
                self._overlay_drag=(item,float(item.get('x',.5)),float(item.get('y',.5)),W/max(1.,rw),H/max(1.,rh))
                return True
        drag=getattr(self,'_overlay_drag',None)
        if drag is not None and kind!='start':
            item,x0,y0,sx,sy=drag
            if kind=='move':
                nx,ny=round(x0+dx*sx,4),round(y0+dy*sy,4)
                if item.get('path'):                 # SPEC-001: a resting hand's path moves with it
                    ox,oy=float(item.get('x',.5)),float(item.get('y',.5))
                    item['path']=[[round(float(px)+nx-ox,4),round(float(py)+ny-oy,4)] for px,py in item['path']]
                item['x'],item['y']=nx,ny
                self.refresh()
            else:
                self._overlay_drag=None; self.project_changes.mark_changed(); self.refresh()
                self.status.setText(f'"{item.get("name","")}" moved. Mouse wheel on it: bigger or smaller.')
            return
        if kind=='start':
            if not self.drawing or self.all_scenes() or self.busy: return False
            self._drag_from=(self.picture_x.value(),self.picture_y.value())
            self.playing=False
            return True
        if kind=='move':
            x0,y0=getattr(self,'_drag_from',(0.,0.))
            self.picture_x.setValue(round(x0+dx*100,1))
            self.picture_y.setValue(round(y0+dy*100,1))
        else:
            self.commit_history()
            self.status.setText(f'Picture moved to X {self.picture_x.value():.0f}%, Y {self.picture_y.value():.0f}%. '
                                'Click "Center" (Animation tab) to put it back in the middle.')

    def click_preview(self,x,y,add=False):
        if not self.board_mode():
            item=self.overlay_at(x,y)
            if item is not None and add:
                self.toggle_overlay(item['id']); return
            if item is not None or self.selected_overlay or getattr(self,'selected_overlays',None):
                self.select_overlay(item['id'] if item is not None else None)
                if item is not None: return
        if self.board_mode():
            self.board_select(self.board_pick(x,y)); self.refresh(); return
        if self.all_scenes(): return          # lines are edited in "This scene" preview
        index=self.line_at(x,y)
        if index is None:
            if not add: self.order.clearSelection()
            return
        item=self.order.item(index)
        if add:
            item.setSelected(not item.isSelected())
        elif item.isSelected() and len(self.selected_rows())==1:
            # Clicking the same highlighted line toggles it off.
            self.order.clearSelection()
            self.status.setText('Line selection cleared.')
            return
        else:
            self.order.clearSelection(); item.setSelected(True)
        if not item.isSelected():
            return  # Ctrl+click deselected it; do not reselect.
        self.order.setCurrentRow(index,QItemSelectionModel.SelectionFlag.NoUpdate)
        if self.lines_toggle.isChecked():
            self.order.scrollToItem(item)
            self.show_line_tools()
        self.status.setText(f'Selected: line {index+1}  •  Line order (Animation tab) moves, reverses, '
                            'deletes and times the selected lines.')

    def show_line_tools(self):
        """Scroll the Source panel so the line list and its buttons are visible."""
        from PySide6.QtWidgets import QScrollArea
        # Selecting on the canvas must not open a hidden advanced panel.
        if not self.lines_toggle.isChecked():
            return
        parent=self.order.parentWidget()
        while parent is not None and not isinstance(parent,QScrollArea):
            parent=parent.parentWidget()
        if parent is not None:
            parent.ensureWidgetVisible(self.line_pause,0,40)
            parent.ensureWidgetVisible(self.order,0,10)

    def change_lines(self,strokes,keep=(),current=None,status=''):
        """Apply an edited stroke list as one undo step."""
        self.drawing.strokes=list(strokes)
        self.fill_order(keep=keep,current=current)
        self.commit_history()
        if status: self.status.setText(status)
        self.refresh()

    def edit_selected(self,**change):
        from history import edited_stroke
        rows=set(self.selected_rows())
        if not rows or not self.drawing: return
        strokes=[edited_stroke(s,**change) if i in rows else s for i,s in enumerate(self.drawing.strokes)]
        keep={id(strokes[i]) for i in rows}
        self.drawing.strokes=strokes
        self.fill_order(keep=keep,current=min(rows))

    def reverse_lines(self):
        if not self.selected_rows(): return
        self.edit_selected(reverse=True); self.commit_history(); self.refresh()

    def set_line_pace(self):
        if not self.selected_rows(): return
        from stroke_timing import pace_value
        self.edit_selected(pace=pace_value(self.line_pace.currentText())); self.commit_history(); self.refresh()

    def set_line_pause(self):
        if not self.selected_rows() or self._restoring: return
        self.edit_selected(pause=self.line_pause.value())
        self.note_change(); self.refresh()

    def delete_lines(self):
        rows=set(self.selected_rows())
        if not rows or not self.drawing: return
        if len(rows)>=len(self.drawing.strokes):
            self.status.setText('At least one line has to stay.'); return
        strokes=[s for i,s in enumerate(self.drawing.strokes) if i not in rows]
        self.change_lines(strokes,current=min(min(rows),len(strokes)-1),
                          status=f'Deleted {len(rows)} line(s). Undo (Ctrl+Z) brings them back.')

    def order_dragged(self):
        """The user dragged lines to a new place in the list."""
        if not self.drawing: return
        strokes=[self.order.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.order.count())]
        if len(strokes)!=len(self.drawing.strokes) or any(s is None for s in strokes): return
        keep={id(s) for s in self.selected_strokes()}
        self.change_lines(strokes,keep=keep,status='New drawing order.')

    def sync_workspace(self,*args):
        image_source=self.is_image_artwork()
        self.load_color_button.setEnabled(bool(self.drawing) and not self._artwork_busy())
        self.load_color_button.setText('Change original image…' if image_source else 'Change matching colors…')
        self.use_color.setEnabled(not image_source and self.final_image is not None)
        # Image sources paint by brush plan only (Adaptive or Zigzag).
        brush_item=self.reveal_mode.model().item(0)
        if brush_item is not None:
            brush_item.setEnabled(not image_source)
        self.reveal_mode.view().setRowHidden(0,image_source)
        if image_source and self.reveal_mode.currentIndex()==0:
            self.reveal_mode.setCurrentIndex(1)
        self.paint_form.setRowVisible(self.image_paint_hint,image_source)
        self.paint_form.setRowVisible(self.color_fade,not image_source)
        self.paint_form.setRowVisible(self.image_duration,image_source)
        self.paint_form.setRowVisible(self.image_animation,image_source)
        paint_only=image_source and self.image_animation.currentIndex()==1
        self.speed.setEnabled(not paint_only)            # Draw time: update_applicable
        self.reveal_mode.setToolTip('Image sources use Adaptive Hand Painting or Zigzag sweep.'
                                    if image_source else '')
        self.output_summary.setText(f'{self.res.currentText()}  •  {self.fps.value()} fps')
        busy=bool((self.worker and self.worker.isRunning()) or (self.builder and self.builder.isRunning())
                  or getattr(self,'busy',False))
        self.export.setEnabled(bool(self.drawing) and not busy)
        self.quick_export.setEnabled(bool(self.drawing) and not busy)
        self.webm_quality.setEnabled(self.webm.isChecked())
        self.keep_png.setEnabled(self.webm.isChecked() or self.mov.isChecked() or self.mp4.isChecked())
        self.mp4_background.setEnabled(self.mp4.isChecked())
        self.update_transport_icons()
        self.update_element_panels()
        self.update_applicable()

    def show_version_info(self):
        build_file = Path(__file__).resolve().parent / 'BUILD_INFO.txt'
        build = build_file.read_text(encoding='utf-8').strip() if build_file.exists() else 'Source ZIP / local checkout'
        QMessageBox.information(self, 'About StrokeScribe',
            f'{DISPLAY_NAME}\nRelease date: {RELEASE_DATE}\n\nBuild details:\n{build}\n\n'
            'If your title bar shows a different version, you are running an older folder.')

    def number(self,minimum,maximum,value,step):
        w=QDoubleSpinBox(); w.setRange(minimum,maximum); w.setValue(value); w.setSingleStep(step); return w
    def set_drawing(self,drawing):
        if not getattr(self,'_entering_scene',False) and hasattr(self,'project_changes'):
            self.project_changes.mark_changed()
        self.playing=False
        self.drawing=drawing
        if drawing is not None and not hasattr(drawing,'default_order'):
            drawing.default_order=[s.name for s in drawing.strokes]   # Line order: Default
        self.fill_order()
        self.note.setText('\n'.join(drawing.warnings) or 'Ready. Press Play to draw from the beginning.')
        self.position=0 if getattr(drawing,'source_kind',None)=='image' else 1
        if getattr(self,'scenes',None) and len(self.scenes)>1 and self.all_scenes():
            # Whole video: show this element (finished SVG, or its start for an image).
            try:
                lengths,joins=self.scene_timeline()
                total=max(1e-6,sum(lengths)+sum(joins))
                start=self.element_start()
                at=start if self.position==0 else start+lengths[self.scene_index]*.999
                self.position=max(0.,min(1.,at/total))
            except Exception as exc:
                import applog; applog.error('Whole-video position',exc)
        self.slider.setValue(round(self.position*1000))
        self.update_project_title(self.project_title)
        self.refresh()
        self.update_element_panels()
        self.update_painter_parts()
        self.reset_history()
        if getattr(self,'scenes',None) and not getattr(self,'_entering_scene',False):
            self.scenes[self.scene_index]['thumb']=None      # new artwork: new thumbnail
            if hasattr(self,'scene_list'): QTimer.singleShot(0,self.fill_scenes)
    def change_source(self,index):
        # This chooses an intake type, never replaces the current element.
        self.image_controls.setVisible(bool(index))
        self.update_element_panels()
        self.refresh()

    # ------------------------------------------------------------ projects
    PROJECT_SETTINGS=('loop_style','eraser_hand_on','eraser_hand','eraser_hand_size','paint_look','pencil_first','paint_finish','duration','speed','thickness','artwork_size','picture_x','picture_y','reveal_mode','blend_mode','artwork_opacity','paper_cleanup','paper_tolerance','paper_softness','color_fade',
                      'image_duration','image_animation','brush_width','stroke_spacing','color_hold',
                      'use_color','preserve_colors','showhand','left_handed','paint_left_handed','entrance','entrance_part','pause_after','show_paint_hand','handsize','ax','ay',
                      'res','fps','webm','webm_quality','mov','mp4','mp4_background','keep_png',
                      'sound_on','sound_volume','sound_preview','preview_background','image_detail',
                      'image_style','image_animation_style','clean_faint',
                      'erase_mode','erase_time','erase_size','eraser',
                      'camera','audio_volume','audio_offset','pen_ease','paint_hand','paint_hand_size','fast_export','export_layers','clean_color','export_done_sound',
                      'move_hand','move_hand_size','move_hand_gx','move_hand_gy','hand_rest','hand_rest_corner','hand_rest_travel','hand_under',
                      'cam_start_zoom','cam_start_x','cam_start_y','cam_end_zoom','cam_end_x','cam_end_y','cam_begin','cam_time',
                      'ink_on','ink_edges','ink_edge_size','ink_removal','ink_strength','ink_colour','ink_fold','look_colour_on','look_temperature','look_tint','look_saturation','look_light_on','look_exposure','look_brightness','look_contrast','look_highlights','look_shadows','look_whites','look_blacks')

    def project_state(self):
        """Everything needed to reopen this project: the edited scene plus all scenes."""
        from scenes import scenes_to_project
        self.settle_rev()
        self.store_scene(thumbnail=False)
        data=scenes_to_project(self.scene_state(),self.scenes,self.scene_index)
        flags={str(t):f for t,f in getattr(self,'track_flags',{}).items() if f.get('muted') or f.get('hidden')}
        if flags: data['track_flags']=flags
        if self.overlays:
            import copy
            data['titles']=[{k:v for k,v in o.items() if k not in ('_until','_page')} for o in copy.deepcopy(self.overlays)]   # exp.116
            if getattr(self,'text_hidden',None): data['text_hidden']=sorted(self.text_hidden)
        if getattr(self,'cameras',None):
            import copy
            data['cameras']=copy.deepcopy(self.cameras)        # exp.119: the Camera track
        if getattr(self,'hand_general',None):
            data['hand_general']=dict(self.hand_general)      # exp.72: the whole video's hands
        if getattr(self,'background_pieces',None):
            import copy
            data['background_pieces']=copy.deepcopy(self.background_pieces)    # exp.207: the Background row
        if getattr(self,'video_end',None):
            data['video_end']=float(self.video_end)          # exp.230: the video goes on after its last element
        data.pop('overlays',None)
        return data

    def scene_state(self):
        """Everything needed to reopen the scene being edited."""
        from projects import drawing_to_dict, qimage_to_b64, qimage_to_b64_cached, widget_value
        from tools_kit import hand_to_project
        image_source=self.is_image_artwork()
        state={'title':self.project_title,'source':'image' if image_source else 'svg',
               'element_kind':self.element_kind(),
               'drawing':drawing_to_dict(self.drawing),
               'settings':self.settings_state(),
               'hand':hand_to_project(getattr(self,'hand_builtin',False),self.hand),
               'letter':self.letter_state(),
               'audio':str(self.audio_path or '')}
        if image_source and self.image_result:
            r=self.image_result
            state['image']={'png':qimage_to_b64_cached(r.image),'filename':r.filename,'detail':r.detail,
                            'path':str(self.image_path or ''),'guide':str(self.image_guide or '')}
        else:
            original=getattr(self,'color_original',None)
            keep=original if original is not None else self.final_image
            state['color_png']=None if getattr(self.drawing,'svg_has_fill',False) and not self.color_path else qimage_to_b64_cached(keep)
            state['svg_color_override']=bool(getattr(self,'color_path',None))
        if self.paint_hand_path and Path(self.paint_hand_path).is_file():
            import base64
            state['paint_hand_png']=base64.b64encode(Path(self.paint_hand_path).read_bytes()).decode('ascii')
        move=getattr(self,'move_hand_path',None)
        if move and Path(move).is_file():
            import base64
            state['move_hand_png']=base64.b64encode(Path(move).read_bytes()).decode('ascii')
        metadata=getattr(self.drawing,'artwork_assets',None)
        if metadata:
            state['artwork']=metadata
        return state

    def has_unsaved_changes(self):
        """Compare the complete persisted project, not just committed undo edits."""
        if not self.drawing:
            return self.project_changes.is_dirty
        if hasattr(self, 'history_timer') and self.history_timer.isActive():
            self.commit_history()
        return self.project_changes.changed(self.project_state())

    def confirm_leave_project(self, reason='leave this project'):
        """Use one tested decision policy for Save / Discard / Cancel."""
        from project_lifecycle import resolve_project_leave
        import os
        return resolve_project_leave(
            self.has_unsaved_changes(),
            ask=lambda: QMessageBox.question(
                self, 'Unsaved changes',
                'Your StrokeScribe project has unsaved changes.\\n\\nSave before you '+reason+'?',
                QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel),
            save=self.save_project,
            save_choice=QMessageBox.StandardButton.Save,
            discard_choice=QMessageBox.StandardButton.Discard,
            auto_discard=(os.environ.get('STROKESCRIBE_TEST_AUTODISCARD') == '1'
                          and QApplication.platformName() == 'offscreen'))

    def confirm_before_app_update(self):
        """Save before installing source files; cancellation must stop the update."""
        if not self.has_unsaved_changes():
            return True
        box=QMessageBox(self)
        box.setWindowTitle('Save before updating StrokeScribe')
        box.setIcon(QMessageBox.Icon.Question)
        box.setText('Your project has unsaved changes. Save it before installing the update?')
        box.setStandardButtons(QMessageBox.StandardButton.Save |
                               QMessageBox.StandardButton.Discard |
                               QMessageBox.StandardButton.Cancel)
        box.button(QMessageBox.StandardButton.Save).setText('Save and update')
        box.button(QMessageBox.StandardButton.Discard).setText('Update without saving')
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        choice=box.exec()
        if choice==QMessageBox.StandardButton.Save:
            return bool(self.save_project())
        return choice==QMessageBox.StandardButton.Discard

    def save_project(self,save_as=False):
        if not self.drawing or (self.builder and self.builder.isRunning()):
            notify(self,'There is no finished drawing to save yet.'); return None
        import projects
        path=getattr(self,'project_path',None)
        if save_as or not path:
            if path:
                folder=Path(path).parent
            else:
                import home_screen
                folder=home_screen.projects_folder()
                try: folder.mkdir(parents=True,exist_ok=True)
                except OSError: folder=Path.home()
            suggested=str(folder)+'/'+ \
                ''.join(c if c.isalnum() or c in ' -_' else '_' for c in self.project_title).strip()+projects.SUFFIX
            path,_=QFileDialog.getSaveFileName(self,'Save project',suggested,'StrokeScribe project (*.strokescribe)')
            if not path: return None
        try:
            state=self.project_state()
            path=projects.save(path,self.with_thumbs(state))
        except Exception as exc:
            QMessageBox.warning(self,'Save project',str(exc)); return None
        self.project_path=str(path)
        self.status.setText('Project saved: '+str(path))
        notify(self,f'Saved {Path(path).stem}','done',2.5)
        self.setWindowTitle(f'{Path(path).stem}  •  {DISPLAY_NAME}')
        self.remember_recent(path)
        self.keep_home_preview(path)
        self.project_changes.mark_saved(state)
        self._autosaved_signature=None
        self._autosaved=self.history.current
        import autosave; autosave.clear()
        return path

    def keep_home_preview(self,path):
        """A small picture of the project for its card on the Home screen."""
        try:
            if not path or self.drawing is None or not self.drawing.strokes: return False
            from scenes import thumbnail
            import home_screen
            return home_screen.store_preview(path,thumbnail(self.drawing,self.options(),width=home_screen.PREVIEW_W))
        except Exception as exc:
            import applog; applog.error('Home preview',exc)
            return False

    # ------------------------------------------------------------ Home screen
    def show_home(self):
        """The Home screen: new project, open, and every project as a card (exp.107)."""
        if getattr(self,'home',None) is None:
            import home_screen
            from version import APP_VERSION
            self.home=home_screen.HomeScreen(self.centralWidget(),version=APP_VERSION)
            self.home.new_requested.connect(self.home_new)
            self.home.open_requested.connect(self.home_open)
            self.home.back_requested.connect(self.hide_home)
            self.home.renders.busy_folders=self.busy_render_folders
            self.home.renders.frames_folder=lambda: self.segment_cache.folder
            self.home.renders.clear_frames=self.delete_ready_frames
            self.centralWidget().installEventFilter(self)
        self.home.hand=getattr(self,'hand',None)
        self.home.restyle()
        self.home.set_can_go_back(bool(getattr(self,'project_path',None)) or
                                  bool(self.drawing is not None and self.drawing.strokes))
        self.home.setGeometry(self.centralWidget().rect())
        self.home.show_projects()
        self.home.refresh(); self.home.renders.refresh()
        self.home.show(); self.home.raise_(); self.home.setFocus()
        return self.home

    def busy_render_folders(self):
        """The export being made now: Home never lists or deletes it."""
        return [self.worker.folder] if self.worker is not None and self.worker.isRunning() else []

    def delete_ready_frames(self):
        """Home > Renders folder: the pre-render frames on disk. Not while Pre-render makes them."""
        if self._prerender_all: return False
        self.segment_cache.clear_disk()
        return True

    def hide_home(self):
        if getattr(self,'home',None) is not None:
            self.home.hide()

    def home_visible(self):
        return getattr(self,'home',None) is not None and self.home.isVisible()

    def quit_app(self):
        """File > Exit: close StrokeScribe even from inside a project."""
        self._quitting=True
        if not self.close():
            self._quitting=False

    def home_new(self):
        if self.new_project():
            self.hide_home()

    def home_open(self,path=''):
        if self.open_project(path or None):
            self.hide_home()

    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        home=getattr(self,'home',None)
        if home is not None and obj is self.centralWidget() and event.type()==QEvent.Type.Resize:
            home.setGeometry(obj.rect())
            card=getattr(self,'loading_card',None)       # the owner: the Opening card covered only part
            if card is not None and card.isVisible():    # of the window (sized before it was full size)
                card.setGeometry(obj.rect())
        return super().eventFilter(obj,event)

    def with_thumbs(self,data):
        """exp.120: the elements' small pictures go into the saved file, so opening a project
        shows them at once (they were made again, one by one, every time)."""
        from projects import qimage_to_b64_cached
        data=dict(data)
        try:
            thumbs=[qimage_to_b64_cached(s.get('thumb')) if s.get('thumb') is not None else None for s in self.scenes]
            if 'scenes' in data:
                data['scenes']=[dict(item,thumb_png=t) if t else item for item,t in zip(data['scenes'],thumbs)]
            elif thumbs and thumbs[0]:
                data['thumb_png']=thumbs[0]
        except Exception as exc:
            import applog; applog.error('Element pictures for the project file',exc)
        return data

    def remember_recent(self,path):
        try:
            import autosave; autosave.add_recent(path)
        except Exception:
            pass

    # ------------------------------------------------------------ autosave
    def autosave_tick(self):
        """Every minute: back up the project if something changed since the last backup."""
        # Qt can deliver an already queued timer event after a close. Never
        # recreate a crash-recovery backup for a window that closed normally.
        if self._closed or not self.drawing or (self.builder and self.builder.isRunning()) or self.busy:
            return False
        try:
            state=self.project_state()
            signature=self.project_changes.signature(state)
            if signature==self.project_changes.saved_signature or signature==self._autosaved_signature:
                return False
            import autosave
            autosave.save(self.with_thumbs(state),getattr(self,'project_path',None),self.project_title)
            self._autosaved_signature=signature
            self._autosaved=self.history.current
            return True
        except Exception as exc:
            import applog; applog.error('Autosave failed',exc)
            self.status.setText('Autosave failed: '+str(exc)[:120])
            return False

    def offer_recovery(self):
        """After a crash: offer the work that was autosaved."""
        import autosave
        info=autosave.pending()
        if not info: return False
        when=datetime.fromtimestamp(float(info.get('time') or 0)).strftime('%H:%M, %d %b')
        name=info.get('title') or 'your project'
        answer=QMessageBox.question(self,'Restore your work?',
            f'StrokeScribe did not close normally last time.\n\nRestore "{name}" as it was at {when}?',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:
            # Declining recovery never silently deletes the user's data.
            # Archive it as a normal .strokescribe project, freeing the live
            # autosave slot for new edits in this application session.
            try:
                kept=autosave.archive_pending()
            except Exception as exc:
                QMessageBox.warning(self,'Recovery copy',
                    'The recovery file is still in its original location; it could not be archived: '+str(exc))
                return False
            if kept:
                autosave.clear()
                self.status.setText('Recovery kept for later: '+str(kept))
            return False
        import projects
        try:
            self.apply_project(projects.load(info['path']))
        except Exception as exc:
            QMessageBox.warning(self,'Restore',f'The backup could not be opened: {exc}'); return False
        self.project_path=info.get('project_path') or None
        self.project_changes.mark_changed()
        self.status.setText('Restored your work from the autosave. Save it (Ctrl+S) to keep it.')
        self.hide_home()
        return True

    # ------------------------------------------------------------ exp.188: opening card
    def show_loading(self,title):
        """A card over the window while a project opens: its name, what is being done and the
        seconds so far (the work is on the window's own thread, so the card is updated
        between steps)."""
        from PySide6.QtWidgets import QFrame, QVBoxLayout, QProgressBar
        card=getattr(self,'loading_card',None)
        if card is None:
            card=QFrame(self.centralWidget()); card.setObjectName('loadingCard')
            card.setStyleSheet('QFrame#loadingCard{background:rgba(14,15,19,250);}'
                               'QLabel#loadingTitle{font-size:20px;font-weight:600;color:#F2F1F7;}'
                               'QLabel#loadingStep{color:#C9C7D6;font-size:13px;}'
                               'QLabel#loadingTime{color:#8E8BA3;font-size:28px;font-family:Consolas,monospace;}')
            box=QVBoxLayout(card); box.addStretch(1)
            card.title=QLabel(); card.title.setObjectName('loadingTitle'); card.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.clock=QLabel(); card.clock.setObjectName('loadingTime'); card.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.step=QLabel(); card.step.setObjectName('loadingStep'); card.step.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.bar=QProgressBar(); card.bar.setTextVisible(False); card.bar.setFixedWidth(360); card.bar.setFixedHeight(6)
            for widget in (card.title,card.clock,card.step):
                box.addWidget(widget)
            box.addWidget(card.bar,0,Qt.AlignmentFlag.AlignHCenter)
            box.addStretch(1)
            card.timer=QTimer(card); card.timer.setInterval(100)
            card.timer.timeout.connect(self._loading_tick)
            self.loading_card=card
        card.began=time.perf_counter()
        card.title.setText(title); card.step.setText(''); card.bar.setRange(0,0)
        card.setGeometry(self.centralWidget().rect()); card.show(); card.raise_()
        card.timer.start(); self._loading_tick()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def _loading_tick(self):
        card=getattr(self,'loading_card',None)
        if card is None or not card.isVisible(): return
        card.clock.setText(f'{time.perf_counter()-card.began:.1f} s')

    def loading_step(self,text,count=None):
        """Tell the opening card what is being done now (nothing when it is not showing)."""
        card=getattr(self,'loading_card',None)
        if card is None or not card.isVisible(): return
        card.step.setText(text)
        if count is not None:
            card.bar.setRange(0,max(1,count[1])); card.bar.setValue(count[0])
        self._loading_tick()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def hide_loading(self):
        card=getattr(self,'loading_card',None)
        if card is not None:
            card.timer.stop(); card.hide()

    def open_project(self,path=None):
        if (self.builder and self.builder.isRunning()) or (self.worker and self.worker.isRunning()):
            notify(self,'Please wait for the current job to finish, then open the project.','warning'); return False
        import projects
        if path is None:
            path,_=QFileDialog.getOpenFileName(self,'Open project','','StrokeScribe project (*.strokescribe)')
            if not path: return False
        if not self.confirm_leave_project('open another project'):
            return False
        self.show_loading(f'Opening {Path(path).stem}')
        try:
            return self._open_project(path,projects)
        finally:
            self.hide_loading()

    def _open_project(self,path,projects):
        self.loading_step('Reading the project file…')
        try:
            data=projects.load(path)
        except Exception as exc:
            self.hide_loading()
            QMessageBox.warning(self,'Open project',str(exc)); return False
        # Loading can fail after partially changing scene/widget state. Keep a
        # full in-memory snapshot and restore it on failure, rather than leave
        # the user's unsaved work half-replaced.
        previous=self.project_state() if self.drawing is not None else None
        import time as _time
        began=_time.perf_counter()
        held=getattr(self,'_suspend_refresh',False); self._suspend_refresh=True   # exp.130: one preview at the end
        self.loading_step(f'Setting up {len(data.get("scenes") or ()) or "the"} elements…')
        try:
            self.apply_project(data)
        except Exception as exc:
            self.hide_loading()
            self._suspend_refresh=held
            if previous is not None:
                try:
                    self.apply_project(previous)
                except Exception as recovery_exc:
                    import applog; applog.error('Could not restore failed project load',recovery_exc)
                    import autosave
                    autosave.save(previous,getattr(self,'project_path',None),self.project_title)
            QMessageBox.warning(self,'Open project',str(exc)); return False
        self.project_path=str(path)
        try:
            fitted=self.fit_areas_to_cameras()              # exp.235: a camera moved off its page
            if fitted: import applog; applog.info('Elements given their camera place as their area: %s',fitted)
        except Exception as exc:
            import applog; applog.error('Camera areas',exc)
        self.prune_hand_links()                             # exp.245: a link with no hand next
        try:
            moved=self.exits_to_clips()                     # exp.194: older projects
            if moved: import applog; applog.info('Ways out moved to Goes out clips: %d',moved)
        except Exception as exc:
            import applog; applog.error('Ways out to clips',exc)
        self.setWindowTitle(f'{Path(path).stem}  •  {DISPLAY_NAME}')
        self.status.setText('Opened project: '+str(path))
        try:
            self.start_whole_video()
        finally:
            self._suspend_refresh=held
        if not held: self.refresh()
        self.remember_recent(path)
        QTimer.singleShot(400,lambda p=str(path): self.keep_home_preview(p) if self.project_path==p else None)
        # exp.130: the project's fingerprint (to know later whether it changed) is worked out
        # just after it shows, not before: it was most of the time spent opening.
        self.project_changes.mark_saved(); self.project_changes.saved_signature=None
        opened=(str(path),self.project_changes.revision)
        def fingerprint_later():
            if (getattr(self,'project_path',None),self.project_changes.revision)==opened and not self._closed:
                self.project_changes.mark_saved(self.project_state())
        QTimer.singleShot(1500,fingerprint_later)
        import applog
        applog.info('Opened a project of %d elements in %.1f s',len(self.scenes),_time.perf_counter()-began)
        self._autosaved_signature=None
        import autosave; autosave.clear()
        self._autosaved=self.history.current
        return True

    def start_whole_video(self):
        """exp.118: an opened project shows the whole video, from the beginning."""
        self.playing=False
        if len(self.scenes)>1: self.preview_scope.setCurrentIndex(1)
        self.position=0.
        self.slider.blockSignals(True); self.slider.setValue(0); self.slider.blockSignals(False)
        self.refresh()

    def apply_project(self,data):
        """Open project data: its scenes, then the scene that was being edited."""
        from scenes import scenes_from_project
        scene_list=scenes_from_project(data)
        index=max(0,min(len(scene_list)-1,int(data.get('scene_index',0) or 0)))
        main={k:v for k,v in data.items() if k not in ('scenes','scene_index','track_flags','titles','text_hidden','cameras','hand_general')}
        import hand_scope
        general=data.get('hand_general')
        self.hand_general=({k:v for k,v in general.items() if k in hand_scope.HAND_KEYS}
                           if isinstance(general,dict) else None)     # None: made from the first element
        self.text_hidden={int(t) for t in data.get('text_hidden') or ()}
        self.selected_overlays=set()
        self.track_flags={int(t):dict(f) for t,f in (data.get('track_flags') or {}).items()}
        import copy
        self.overlays=copy.deepcopy(data.get('titles') or [])
        self.migrate_stickers()                # exp.70: clips start where their hand starts
        import camera_clips
        self.cameras=[camera_clips.upgrade(dict(c,**{'from':tuple(c['from']) if c.get('from') else None,
                                                     'to':tuple(c.get('to') or (1.,.5,.5))}))
                      for c in copy.deepcopy(data.get('cameras') or [])]
        import background_track
        self.background_pieces=background_track.normalise(data.get('background_pieces') or [])   # exp.207
        self.video_end=float(data['video_end']) if data.get('video_end') else None              # exp.230
        self.selected_camera=None
        self.selected_overlay=None
        self._legacy_titles=[]
        from projects import qimage_from_b64
        hand_scope.migrate_project([(s.get('state') or {}).get('settings') for s in scene_list],
                                   (data.get('settings') or {}))       # exp.72: older projects
        for k,scene in enumerate(scene_list):
            # exp.120: the pictures saved with the project (none: made after opening).
            try: scene['thumb']=qimage_from_b64(scene.pop('thumb_png',None))
            except Exception: scene['thumb']=None
            if scene.get('camera_step'): scene['thumb']=self.camera_thumb()     # exp.62: always its camera
            if k==index: scene['state']=None          # lives in the editor
            elif scene.get('state') and scene['state'].get('overlays'):
                state=dict(scene['state']); self._legacy_titles.append((k,list(state.pop('overlays'))))
                scene['state']=state
            if k!=index and scene.get('state') and (scene['state'].get('settings') or {}).get('camera')=='Zoom (start → end)':
                state=dict(scene['state']); settings=dict(state['settings'])
                self.__dict__.setdefault('_legacy_cameras',[]).append((k,dict(settings)))
                settings['camera']='Off'; state['settings']=settings; scene['state']=state
        self.scenes=scene_list; self.scene_index=index
        self._rev_fp=None
        self._scene_cache={}
        if not self._restoring:
            self.project_undo=[];self.project_redo=[]   # another project: nothing of this one to undo
        self._rev_hold=True                  # HENRY II: see current_rev
        try:
            self.apply_scene_state(main)
            self.adopt_legacy_titles()
            self.sync_workspace()
        finally:
            self._rev_hold=False
        self._rev_fp=None                    # as opened = as saved: its frames stay ready
        self.settle_rev()
        self.fill_scenes()
        self.make_missing_thumbs()

    def adopt_legacy_titles(self):
        """Texts saved inside elements (before exp.116) become the video's own clips, at the
        same moment of the whole video as before."""
        cams=getattr(self,'_legacy_cameras',None)
        if cams:
            self._legacy_cameras=[]
            try:
                starts={it.k:it.start for it in self.timeline_layout().items}
            except Exception:
                starts={}
            import camera_clips
            for k,st in cams:
                g=lambda key,d: float(st.get(key,d))
                ramp=g('cam_time',1.2)
                clip=camera_clips.new_clip(camera_clips.CUSTOM,starts.get(k,0.)+g('cam_begin',0.),ramp*2+2.)
                clip['in_s'],clip['out_s']=ramp,ramp
                clip['from']=(g('cam_start_zoom',100.)/100.,g('cam_start_x',50.)/100.,g('cam_start_y',50.)/100.)
                clip['to']=(g('cam_end_zoom',160.)/100.,g('cam_end_x',50.)/100.,g('cam_end_y',50.)/100.)
                self.cameras.append(clip)
        legacy=getattr(self,'_legacy_titles',None)
        if not legacy: return
        self._legacy_titles=[]
        try:
            starts={it.k:it.start for it in self.timeline_layout().items} if len(self.scenes)>1 else {0:0.}
        except Exception as exc:
            import applog; applog.error('Placing older texts',exc); starts={}
        for k,items in legacy:
            for o in items:
                self.overlays.append(dict(o,start=round(float(o.get('start',0))+starts.get(k,0.),2)))

    def apply_scene_state(self,data):
        import hand_scope
        self.hand_own=hand_scope.own_from(data.get('settings') or {},getattr(self,'hand_general',None))
        self._hand_loading=True
        try: return self._apply_scene_state(data)
        finally:
            self._hand_loading=False
            self.show_hand_values()

    def _apply_scene_state(self,data):
        from projects import drawing_from_dict, qimage_from_b64, set_widget_value
        self.playing=False
        settings_in=data.get('settings') or {}
        from camera import ZOOM_MODE
        if settings_in.get('camera')==ZOOM_MODE:
            # exp.115's element zoom becomes a camera clip (exp.119), at the same moment.
            self.__dict__.setdefault('_legacy_cameras',[]).append((self.scene_index,dict(settings_in)))
            data=dict(data,settings=dict(settings_in,camera='Off'))
        if data.get('overlays'):
            # Before exp.116 texts belonged to an element: they become the video's own clips
            # (apply_project / _enter_scene place them at the same moment).
            self.__dict__.setdefault('_legacy_titles',[]).append((self.scene_index,list(data['overlays'])))
        drawing=drawing_from_dict(data['drawing'])
        metadata=data.get('artwork') or getattr(drawing,'artwork_assets',None)
        managed=None
        if metadata:
            from artwork_assets import validate_assets,materialize_assets
            drawing.artwork_assets=validate_assets(metadata)
            managed=materialize_assets(drawing.artwork_assets)
        settings=data.get('settings',{})
        # Reset optional appearance fields while switching scenes so a legacy
        # image cannot inherit cleanup or opacity from the preceding element.
        settings=dict({'artwork_opacity':100,'paper_cleanup':False,
                       'paper_tolerance':22,'paper_softness':8,
                       # Older projects: slides came in without a hand.
                       'move_hand':False,'entrance_part':'The whole picture',
                       'paint_look':'Classic',          # exp.180: Paint look (older projects: Classic)
                       'pencil_first':'Off',            # exp.2: no pencil pass (older projects)
                       'paint_finish':'Off',            # exp.72: no finishing sweep (older projects)
                       'loop_style':'None',             # exp.16: no Loop (older projects)
                       'eraser_hand':'Built-in eraser','eraser_hand_size':45.,'eraser_hand_on':True,   # exp.192/195
                       # exp.115: the element's own camera (older projects: none).
                       'cam_start_zoom':100.,'cam_start_x':50.,'cam_start_y':50.,'cam_end_zoom':160.,
                       'cam_end_x':50.,'cam_end_y':50.,'cam_begin':0.,'cam_time':1.2,
                       # Older projects: no Colour / Light / Ink on the page.
                       **__import__('picture_look').DEFAULTS,
                       # Older projects: one Left-handed switch for both hands.
                       'paint_left_handed':bool(settings.get('left_handed',False))},**settings)
        if settings.get('pencil_first')=='On': settings['pencil_first']='Same as Paint mode'   # exp.72 (briefly)
        # Settings first (without a refresh storm), then the drawing.
        # The video's own settings (resolution, frame rate, formats, background) are one
        # for the whole project: switching elements keeps them (exp.100; elements could
        # end up with different resolutions, e.g. a page at 1920 × 1080 and the picture
        # on it at 2560 × 1440).
        from scenes import GLOBAL_SETTINGS
        keep=set(GLOBAL_SETTINGS) if getattr(self,'_entering_scene',False) else set()
        for name in self.PROJECT_SETTINGS:
            widget=getattr(self,name,None)
            if widget is None or name not in settings or name in keep: continue
            widget.blockSignals(True)
            set_widget_value(widget,settings[name])
            widget.blockSignals(False)
        import ui_sections; ui_sections.sync_all(self)          # exp.20: switched sections follow
        if hasattr(self,'camera_mode_changed'): self.camera_mode_changed()
        self.canvas.set_background(self.preview_background.currentIndex())
        import tools_kit
        image,builtin=tools_kit.hand_from_project(data.get('hand'))
        if builtin=='hand': self.use_builtin_hand(refresh=False)
        elif image is not None:
            self.hand=image; self.hand_builtin=builtin or False; self.hand_path=None
            self.hand_name.setText('Hand: '+(tools_kit.LABELS[builtin] if builtin else 'from project'))
        self.paint_hand_path=tools_kit.restore_paint_hand(settings.get('paint_hand_path'),data.get('paint_hand_png'))
        if not getattr(self,'_entering_scene',False):                   # exp.195: one for the video
            self.eraser_hand_path=settings.get('eraser_hand_path')          # exp.192
        if hasattr(self,'update_eraser_hand_name'): self.update_eraser_hand_name()
        self.paint_hand_tip=settings.get('paint_hand_tip')
        self.update_paint_hand_label()
        self.move_hand_path=tools_kit.restore_paint_hand(settings.get('move_hand_path'),data.get('move_hand_png'))
        self.update_move_hand_label()
        for key in self.sound_files:
            path=settings.get(key)
            self.sound_files[key]=path if path and Path(path).is_file() else None
        self.update_sound_buttons()
        letter=data.get('letter',{})
        self.letter_ink_color=letter.get('ink',self.letter_ink_color)
        self.restore_letter_words(letter)                 # exp.208
        if 'background_color' not in keep:
            self.background_color=settings.get('background_color') or getattr(self,'background_color',None)
        old_bg=letter.get('background')
        self.letter_bg_color=None                 # one Background for all now (top of the preview)
        if old_bg and self.preview_background.currentIndex()==0:
            self.background_color=old_bg          # an older lettering project: keep its background
            self.preview_background.blockSignals(True)
            self.preview_background.setCurrentIndex(self.preview_background.count()-1)
            self.preview_background.blockSignals(False)
        self.show_background()
        if data.get('source')=='image' and data.get('image'):
            from image_reconstruct import Reconstruction
            from image_regions import segment_regions
            from adaptive_hand import pil_image
            info=data['image']
            image=qimage_from_b64(info['png'])
            if image is None: raise ValueError('The project image is damaged.')
            detail=info.get('detail','medium')
            regions=segment_regions(pil_image(image),'high' if detail=='max' else detail)
            drawing.image_regions=regions
            self.color_path=None;self.color_original=None;self.final_image=None
            self.image_result=Reconstruction(drawing,image,regions,'line_art',detail,info.get('filename','image'))
            self.image_path=managed[0] if managed else info.get('path') or None
            self.image_guide=managed[1] if managed else info.get('guide') or None
            self.source_type.blockSignals(True); self.source_type.setCurrentIndex(1); self.source_type.blockSignals(False)
            self.image_controls.show()
            self.color_note.setText(self.image_result.filename+' • original colors')
        else:
            self.image_result=None;self.image_path=None;self.image_guide=None
            self.source_type.blockSignals(True); self.source_type.setCurrentIndex(0); self.source_type.blockSignals(False)
            self.image_controls.hide()
            # The colour picture as saved; cleaned like a newly loaded PNG (an older
            # project may have kept a painted checkerboard or faint leftovers).
            self.color_path='from-project' if data.get('svg_color_override') else None
            from color_reveal import project_color
            self.color_original,self.final_image=project_color(data)
            if getattr(drawing,'svg_source',None) and getattr(drawing,'svg_has_fill',False) and not data.get('color_png'):
                from svg_appearance import render_appearance
                self.final_image=render_appearance(drawing)
                self.color_original=self.final_image
            self.use_color.setEnabled(self.final_image is not None)
            if self.final_image is None:
                self.use_color.blockSignals(True); self.use_color.setChecked(False); self.use_color.blockSignals(False)
            self.color_note.setText('Colour image from project' if self.final_image is not None else 'No original PNG loaded')
        self.project_title=data.get('title') or 'Project'
        audio=data.get('audio') or None
        if audio and not Path(audio).is_file():
            self.status.setText('The project audio track was not found: '+audio); audio=None
        self.set_audio(audio,refresh=False)
        self.set_drawing(drawing)
        self.update_source_labels()

    # ------------------------------------------------------------ scenes
    def enter_element(self,k):
        """exp.187 (the user): double-click an element in the whole video: go into it. The
        preview shows This element, with its own Draw / Paint / Hold parts to edit."""
        if not 0<=k<len(self.scenes): return
        if self.builder and self.builder.isRunning(): return
        self.playing=False
        if k!=self.scene_index:
            self.select_scene(k)
            if k!=self.scene_index: return
        self.preview_scope.setCurrentIndex(0)
        self.slider.setValue(0)
        self.status.setText(f'Element {k+1}: double-click Draw or Paint to change them; '
                            'Preview: Whole video to go back.')

    def edit_element(self,k):
        """The element's own settings window (Apply / Cancel): Advanced edit (exp.17)."""
        return self.open_advanced(k,'element')

    def open_advanced(self,k,part='element'):
        """exp.17 (the user, like Filmora): element k in Advanced edit, with the real preview and
        panels, on the tab of the part that was double-clicked."""
        if not self.drawing or not 0<=k<len(self.scenes): return None
        if self.builder and self.builder.isRunning(): return None
        if k!=self.scene_index:
            self.select_scene(k)
            if k!=self.scene_index: return None
        self.playing=False
        from advanced_edit import AdvancedEdit
        dialog=AdvancedEdit(self,k,part)
        self._advanced=dialog
        try:
            return dialog.exec()
        finally:
            self._advanced=None

    def element_times(self,k):
        """(seconds on screen, seconds of the camera move after it) of element k, from its settings."""
        try:
            s=self.settings_state() if k==self.scene_index else dict((self.scenes[k]['state'] or {}).get('settings',{}))
            image=self.is_image_artwork() if k==self.scene_index else \
                  ((self.scenes[k]['state'] or {}).get('source')=='image')
            paint_only=image and s.get('image_animation')=='Paint Only'
            colour=(bool(s.get('preserve_colors',True)) and s.get('image_animation')!='Drawing only') if image else bool(s.get('use_color'))
            length=0. if paint_only else float(s.get('duration',4))/max(.01,float(s.get('speed',1)))
            if colour or paint_only:
                length+=float(s.get('image_duration',8) if image else s.get('color_fade',.4))
                length+=float(s.get('color_hold',.6))
            length+=float(s.get('pause_after',0) or 0)
            if (s.get('erase_mode') or 'Off')!='Off':
                length+=float(s.get('erase_time',3))
            from scenes import transition_seconds
            scene=self.scenes[k]
            move=transition_seconds(scene['transition'],scene['transition_seconds'],k==len(self.scenes)-1)
            return length,move
        except Exception:
            return 0.,0.

    def scene_label(self,k):
        scene=self.scenes[k]
        if scene.get('name'): return scene['name']
        state=scene.get('state')
        title=self.project_title if state is None else state.get('title')
        return title or f'Element {k+1}'

    def store_scene(self,thumbnail=True):
        """Keep the edited scene's state (and a fresh thumbnail) in the scene list."""
        if not self.drawing or not 0<=self.scene_index<len(self.scenes): return
        scene=self.scenes[self.scene_index]
        scene['name']=scene.get('name') or None
        if thumbnail:
            try:
                from scenes import thumbnail as make_thumb
                scene['thumb']=(self.camera_thumb() if scene.get('camera_step')            # exp.55
                                else make_thumb(self.drawing,self.options()))
            except Exception:
                scene['thumb']=None

    def make_missing_thumbs(self):
        """After a project opens: the pictures of the elements not edited yet, one by one in
        the background of the window (exp.106: they only showed after being clicked)."""
        pending=[k for k,s in enumerate(self.scenes) if s.get('thumb') is None and s.get('state') is not None]
        if not pending: return
        token=object(); self._thumb_token=token

        def step():
            if getattr(self,'_closed',False) or getattr(self,'_thumb_token',None) is not token: return
            todo=[k for k,s in enumerate(self.scenes) if s.get('thumb') is None and s.get('state') is not None]
            if not todo:
                self.fill_scenes(); return
            k=todo[0]
            try:
                from scenes import job_from_state, thumbnail
                if self.scenes[k].get('camera_step'):
                    self.scenes[k]['thumb']=self.camera_thumb()                  # exp.55
                else:
                    drawing,options,_=job_from_state(self.scenes[k]['state'],self.hand)
                    self.scenes[k]['thumb']=thumbnail(drawing,options)
            except Exception as exc:
                import applog; applog.error(f'Picture of element {k+1}',exc)
                self.scenes[k]['thumb']=QImage()          # tried: not again
            if len(todo)==1 or len(todo)%3==0: self.fill_scenes()
            QTimer.singleShot(30,step)
        QTimer.singleShot(50,step)

    def fill_scenes(self):
        """Rebuild the scene strip; ignore deferred calls after window close."""
        if getattr(self,'_closed',False):
            return
        from PySide6.QtWidgets import QListWidgetItem
        from PySide6.QtGui import QIcon, QPixmap
        self.scene_list.blockSignals(True)
        self.scene_list.clear()
        if not self.drawing:
            self.scene_list.blockSignals(False)
            if hasattr(self,'scene_delete'): self.scene_delete.setEnabled(False)   # nothing to delete
            return
        for k,scene in enumerate(self.scenes):
            if k==self.scene_index and self.drawing is not None and scene.get('thumb') is None:
                self.store_scene()
            # "+": drawn over pictures of earlier scenes (same page, or a frame on top of them).
            length,move=self.element_times(k)
            times=f'⏱ {length:.1f}s'+(f'  ➜ {move:.1f}s' if move else '')
            over=self.drawn_over(k) and not scene.get('camera_step')       # exp.55: a camera draws nothing
            item=QListWidgetItem(f'{k+1} {"+" if over else "·"} {self.scene_label(k)}')   # exp.66: one line
            item.setSizeHint(self.scene_list.gridSize()-QSize(6,4))
            thumb=scene.get('thumb')
            if thumb is not None and not thumb.isNull():
                from PySide6.QtGui import QImage, QPainter
                card=QImage(thumb.size(),QImage.Format.Format_ARGB32_Premultiplied)
                card.fill(QColor('white'))
                painter=QPainter(card); painter.drawImage(0,0,thumb); painter.end()
                item.setIcon(QIcon(QPixmap.fromImage(card)))
            item.setToolTip(f'Element {k+1}: {self.scene_label(k)}\n{times}')
            self.scene_list.addItem(item)
        # exp.110: a "+" after the last element: add the next element there.
        plus=QListWidgetItem('Add…'); plus.setSizeHint(self.scene_list.gridSize()-QSize(6,4))
        from ui_icons import icon as ui_icon
        import theme
        plus.setIcon(ui_icon('plus',theme.colors()['brand'],size=32))
        plus.setToolTip('Add a new element at the playhead (or at the end)')
        plus.setData(Qt.ItemDataRole.UserRole,'add')
        self.scene_list.addItem(plus)
        self.scene_list.setCurrentRow(self.scene_index)
        self.scene_list.blockSignals(False)
        self.update_element_panels()          # the Source card shows the fresh thumbnail
        many=len(self.scenes)>1
        last=self.scene_index==len(self.scenes)-1
        self.scene_delete.setEnabled(True)       # exp.72: the only element can be deleted too
        self.scene_left.setEnabled(self.scene_index>0)
        self.scene_right.setEnabled(not last)
        scene=self.scenes[self.scene_index]
        for widget,value in ((self.scene_transition,scene['transition']),
                             (self.scene_transition_time,scene['transition_seconds'])):
            widget.blockSignals(True)
            if widget is self.scene_transition: widget.setCurrentText(value)
            else: widget.setValue(value)
            widget.blockSignals(False)
        # After the last scene only "Show everything" does something (zoom out to the whole board).
        self.scene_transition.setEnabled(True)
        self.scene_transition.setToolTip('After the last scene: "Show everything" zooms out to the whole board.'
                                         if last else 'How the camera goes from this scene to the next one.')
        self.scene_transition_time.setEnabled(scene['transition']=='Show everything' if last
                                              else scene['transition'] not in ('Cut','Same page'))
        # exp.72 (the user): This element, Whole video and Board can be chosen with one element too.
        self.preview_scope.setEnabled(True)
        # The default is the whole video: when the project comes down to (or starts with) one
        # element the box says Whole video; after that the user's choice is kept.
        became_one=not many and getattr(self,'_scope_count',None)!=1
        self._scope_count=len(self.scenes)
        if became_one and self.preview_scope.currentIndex()!=1:
            self.preview_scope.blockSignals(True); self.preview_scope.setCurrentIndex(1); self.preview_scope.blockSignals(False)
        self.export_all_scenes.setEnabled(many)
        self.export_all_scenes.setText(f'Export all {len(self.scenes)} elements as one video' if many
                                       else 'Export all scenes as one video')

    def settle_rev(self):
        """Bring the edited element's revision up to date (before it is left or saved)."""
        try:
            if self.drawing is None or not (0<=self.scene_index<len(self.scenes)): return
            self.__dict__.setdefault('_memo',{}).pop('edited_fp',None)    # what it shows now
            self.current_rev()
        except Exception:
            pass

    def _leave_scene(self):
        """Save the edited scene into the list before editing another one."""
        self.settle_rev()
        self.store_scene()
        self.scenes[self.scene_index]['state']=self.scene_state()
        self._scene_cache.pop(id(self.scenes[self.scene_index]['state']),None)

    def _enter_scene(self,k):
        import applog
        k=max(0,min(int(k),len(self.scenes)-1))
        state=self.scenes[k]['state']
        previous=self.scene_index
        # The scene number changes BEFORE loading: while it loads, the timeline and the
        # board already ask for "the current scene" (after a delete, the old number may
        # not exist any more).
        self.scene_index=k
        self._rev_fp=None                          # its saved revision holds until it changes
        self._entering_scene=True                  # loading a scene is not new artwork
        self._rev_hold=True                        # HENRY II: see current_rev
        try:
            if state is not None:
                self.apply_scene_state(state)
        except Exception as exc:
            applog.error(f'Scene {k+1} could not be opened',exc)
            if 0<=previous<len(self.scenes) and self.scenes[previous]['state'] is None and previous!=k:
                self.scene_index=previous            # stay on the scene being edited
                self.fill_scenes(); return
            QMessageBox.warning(self,'Scene',f'Scene {k+1} could not be opened: {exc}')
        finally:
            self._entering_scene=False
            self._rev_hold=False
        self._rev_fp=None                          # HENRY II: the loaded element is the saved one
        applog.info('Editing element %d of %d',k+1,len(self.scenes))
        self.scenes[k]['state']=None              # lives in the editor now
        saved=self.scenes[k].pop('history',None)   # its own undo history, kept while it was not edited
        if saved is not None:
            self.history=saved
            self.update_history_controls()
        self._scene_cache={key:v for key,v in self._scene_cache.items()
                           if any(id(s['state'])==key for s in self.scenes)}
        self.adopt_legacy_titles()
        self.sync_workspace()
        self.settle_rev()                  # as opened = as saved: its frames stay ready
        self.fill_scenes()
        if hasattr(self,'restore_picture_button'):        # exp.59: a camera step has no picture
            self.restore_picture_button.setEnabled(not self.scenes[self.scene_index].get('camera_step'))
        self.refresh()

    def strip_plus_clicked(self):
        """The "+" after the last element in the strip: a new element after the last one."""
        # exp.72 (the user: each click on "Add…" added another "Add…"): only give the selection
        # back to the element being edited; the strip already has its one "Add…".
        self.scene_list.blockSignals(True)
        self.scene_list.setCurrentRow(self.scene_index)
        self.scene_list.blockSignals(False)
        if not self.drawing or (self.builder and self.builder.isRunning()): return
        # exp.57 (the user): no jump to the last element: the new element goes at the playhead
        # (the menu also offers the end)
        from PySide6.QtGui import QCursor
        menu_at=getattr(self,'_strip_menu_at',None)
        if menu_at is not None: menu_at()
        else: self.add_element_menu(False,None)

    def select_scene(self,row):
        if row==len(self.scenes) and row>0:
            QTimer.singleShot(0,self.strip_plus_clicked); return
        if row<0 or row==self.scene_index or row>=len(self.scenes): return
        if (self.builder and self.builder.isRunning()) or not self.drawing:
            self.fill_scenes(); return
        self.playing=False
        # exp.130: the preview was drawn 3-4 times while the element was loaded (each part
        # asked for it); now once, at the end.
        held=getattr(self,'_suspend_refresh',False); self._suspend_refresh=True
        try:
            self._leave_scene()
            self._stash_history()
            self._enter_scene(row)
        finally:
            self._suspend_refresh=held
        if not self.all_scenes() and not held:
            self.refresh()
        if self.all_scenes():
            # Whole video: the playhead jumps to where this element ends (finished).
            try:
                # exp.110: the real length of the whole video (elements on tracks overlap), not
                # the sum of every element: with tracks the playhead landed on another element.
                lay=self.timeline_layout()
                it=lay.items[row]
                self.position=max(0.,min(1.,(it.start+it.length*.999)/max(1e-6,lay.total)))
                self.slider.blockSignals(True); self.slider.setValue(round(self.position*1000)); self.slider.blockSignals(False)
                self.refresh()
            except Exception as exc:
                import applog; applog.error('Whole-video position',exc)
        self.status.setText(f'Editing element {row+1} of {len(self.scenes)}: {self.scene_label(row)}')
        self.follow_selection_panels()

    def add_scene(self,source=None):
        """A new scene after the current one (starts as a copy; import its own artwork).
        source: copy that element instead (exp.57: a copy goes at the playhead)."""
        if not self.drawing or (self.builder and self.builder.isRunning()): return
        import copy, applog
        applog.info('Adding a scene after scene %d',self.scene_index+1)
        self.playing=False
        self.record_structure('add element')
        self._leave_scene()
        self._stash_history()
        current=self.scenes[self.scene_index]
        model=(source if isinstance(source,dict) else
               self.scenes[source] if source is not None and 0<=source<len(self.scenes) else current)
        new=dict(state=copy.deepcopy(model['state']),transition=current['transition'],
                 transition_seconds=current['transition_seconds'],name=f'Element {len(self.scenes)+1}',
                 thumb=model.get('thumb'))
        self.take_new_start(new)
        self.scenes.insert(self.scene_index+1,new)
        self.project_changes.mark_changed()
        self._enter_scene(self.scene_index+1)
        self.status.setText(f'Scene {self.scene_index+1} added as a copy. Import an SVG or image for it '
                            '(Import, Library or Create image); its settings are its own.')

    def fit_areas_to_cameras(self,which=None):
        """exp.235 (the user: the picture was cut, the hand went out of the frame and This
        element did not match, after its camera moved to a new place): an element whose own
        camera shows a place that is not inside its page draws in that place: the camera view
        becomes its area (its frame), so nothing past the old page's edge is cut, its hand's
        corner is a corner of what the camera shows, and This element shows exactly that. Its
        picture keeps where it is on the board (position and size converted); the elements after
        it on the old page stay on that page. Returns the elements changed."""
        import board
        aspect=self.board_aspect()
        changed=[]
        for k in (range(len(self.scenes)) if which is None else which):
            if not 0<=k<len(self.scenes): continue
            scene=self.scenes[k]
            v=(scene.get('board') or {}).get('view')
            if not v: continue
            frames=board.frames(self.scenes,aspect)
            page=frames[k]
            view=(float(v[0]),float(v[1]),max(.02,float(v[2])))
            pl,pt,pr,pb=board.rect(page,aspect); vl,vt,vr,vb=board.rect(view,aspect)
            if vl>=pl-1e-4 and vt>=pt-1e-4 and vr<=pr+1e-4 and vb<=pb+1e-4:
                continue                                  # a closer look inside its page: it stays
            if all(abs(a-b)<1e-6 for a,b in zip(page,view)):
                continue
            # the elements after it on the same page keep that page
            j=k+1
            while j<len(self.scenes) and self.scenes[j-1].get('transition')=='Same page' \
                    and board.frame_of(self.scenes[j]) is None and tuple(frames[j])==tuple(page):
                bj=dict(self.scenes[j].get('board') or {}); bj.update(cx=page[0],cy=page[1],w=page[2])
                self.scenes[j]['board']=bj; j+=1
            # its picture stays where it is on the board
            if k==self.scene_index:
                x,y,size=self.picture_x.value(),self.picture_y.value(),self.artwork_size.value()
            else:
                st=((scene.get('state') or {}).get('settings') or {})
                x,y,size=float(st.get('picture_x',0) or 0),float(st.get('picture_y',0) or 0),float(st.get('artwork_size',100) or 100)
            wx=page[0]+x/100.*page[2]; wy=page[1]+y/100.*page[2]*aspect
            nx=(wx-view[0])/view[2]*100.; ny=(wy-view[1])/(view[2]*aspect)*100.
            nsize=size*page[2]/view[2]
            nx,ny=max(-100.,min(100.,nx)),max(-100.,min(100.,ny))
            if k==self.scene_index:
                for box,value in ((self.picture_x,nx),(self.picture_y,ny),(self.artwork_size,nsize)):
                    box.blockSignals(True); box.setValue(round(value,2)); box.blockSignals(False)
                self.store_scene(thumbnail=False)
            else:
                st=scene.get('state') or {}
                st.setdefault('settings',{}).update(picture_x=round(nx,2),picture_y=round(ny,2),artwork_size=round(nsize,2))
                scene['state']=st
            b=dict(scene.get('board') or {}); b.update(cx=view[0],cy=view[1],w=view[2])
            scene['board']=b
            scene['thumb']=None          # exp.236: its picture is made again for its new area (it showed cut)
            if k>0 and self.scenes[k-1].get('transition') not in board.CAMERA_KINDS:
                # the camera moves there (a move on the Fixed camera row, to click and change)
                self.scenes[k-1]['transition']='Camera move'
            changed.append(k)
        if changed:
            self._scene_cache={}; self.__dict__.pop('_memo',None); self.__dict__.pop('_elements_memo',None)
            QTimer.singleShot(0,self.refresh_thumbs)
        return changed

    def refresh_thumbs(self):
        """exp.236: the elements whose picture is missing (their area or picture place changed)
        get it again; the selected one at once, so the Image panel card shows it right."""
        if getattr(self,'_closed',False) or not self.drawing: return
        k=self.scene_index
        if 0<=k<len(self.scenes) and self.scenes[k].get('thumb') is None:
            self.store_scene(thumbnail=True)
            try: self.update_element_panels()
            except Exception: pass
        self.fill_scenes(); self.make_missing_thumbs()

    CAMERA_SVG=('<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">'
                '<path d="M800 450 L801 450" stroke="#000" stroke-width="1" fill="none"/></svg>')

    @staticmethod
    def camera_thumb():
        """exp.55 (the user): a camera step shows a camera in the element list (no picture)."""
        from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPolygonF
        from PySide6.QtCore import QRectF, QPointF, Qt
        img=QImage(160,90,QImage.Format.Format_ARGB32_Premultiplied); img.fill(QColor('#2a2d36'))
        p=QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink=QColor('#c9c3ff')
        p.setPen(QPen(ink,3)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(46,30,60,38),7,7)                      # the body
        p.drawEllipse(QPointF(76,49),11,11)                              # the lens
        p.setBrush(ink); p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(58,23,20,9),3,3)                        # the top
        p.drawPolygon(QPolygonF([QPointF(108,42),QPointF(122,34),QPointF(122,64),QPointF(108,56)]))
        p.end()
        return img

    def add_camera_step(self):
        """exp.54 (the user: a camera position as the next element, anywhere, with or without
        anything there): a step in the element list with no picture and no hand (an invisible
        placeholder drawing, its picture off): the camera goes to its place like to a new
        element's page and stays there for its length. Set camera opens to put it anywhere."""
        import tempfile, os
        from engine import import_svg
        if not self.drawing or self._artwork_busy(): return False
        self.store_scene(thumbnail=False)
        path=os.path.join(tempfile.gettempdir(),'strokescribe_camera_step.svg')
        with open(path,'w',encoding='utf-8') as f: f.write(self.CAMERA_SVG)
        self.record_structure('camera position')
        self.add_scene()                            # in a new place: the camera moves there
        self.set_drawing(import_svg(path))
        self.fresh_element_settings() if hasattr(self,'fresh_element_settings') else None
        self.duration.setValue(2.5)                 # how long the camera stays (stretch it on the timeline)
        k=self.scene_index
        self.scenes[k].update(name='Camera',art_off=True,hand_off=True,camera_step=True)
        if hasattr(self,'restore_picture_button'): self.restore_picture_button.setEnabled(False)   # exp.59
        self.store_scene(thumbnail=False)
        self.scenes[k]['thumb']=self.camera_thumb()                      # exp.55
        import board
        views=board.views(self.scenes,self.board_frames())
        if k>0:                                                          # it starts where the camera was
            b=dict(self.scenes[k].get('board') or {}); b['view']=list(views[k-1]); self.scenes[k]['board']=b
        self.__dict__.pop('_memo',None); self._scene_cache={}
        self.refresh(); QTimer.singleShot(0,self.refresh_thumbs)
        self.status.setText(f'Element {k+1}: a camera position (no picture). Put the camera where you want it.')
        QTimer.singleShot(0,lambda: self.set_camera(k))
        return True

    def board_overlays(self,image,around,seconds):
        """exp.59 (the user: to put the camera somewhere, see where everything is): the stickers,
        texts and pictures on top shown at `seconds`, painted on a board picture of `around`
        (cx, cy, w) on their pages, as in the video (no hands)."""
        import overlays
        from PySide6.QtGui import QPainter
        try:
            self.mark_title_holds()
        except Exception:
            pass
        frames=self.board_frames(); aspect=self.board_aspect()
        if not frames or not self.overlays: return image
        W,H=image.width(),image.height()
        pages={}
        for o in self.visible_titles():
            if o.get('kind')=='eraser' or o.get('off') or overlays.state_at(o,seconds) is None: continue
            k=min(max(0,int(o.get('_page',0) or 0)),len(frames)-1)
            pages.setdefault(k,[]).append(o)
        if not pages: return image
        import board
        p=QPainter(image); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for k,items in pages.items():
            cx,cy,pw=frames[k]; ph=pw*aspect
            x0=(cx-pw/2-(around[0]-around[2]/2))/around[2]*W
            y0=(cy-ph/2-(around[1]-around[2]*aspect/2))/(around[2]*aspect)*H
            ww=pw/around[2]*W; hh=ph/(around[2]*aspect)*H
            if ww<4 or hh<4: continue
            scale=min(1.,1600./ww)
            layer=QImage(max(4,round(ww*scale)),max(4,round(hh*scale)),QImage.Format.Format_ARGB32_Premultiplied)
            layer.fill(0)
            overlays.paint(layer,items,seconds,hands=False)
            p.drawImage(QRectF(x0,y0,ww,hh),layer)
        p.end()
        return image

    def sticker_views(self):
        """exp.54 (the user: stickers should count, to match a camera to them): [(name, (cx, cy, w))]
        a camera frame round each sticker on the board (board units, like the elements' views)."""
        import overlays
        frames=self.board_frames(); aspect=self.board_aspect()
        out=[]
        for o in self.overlays:
            if o.get('kind')!='sticker' or o.get('off'): continue
            t=float(o.get('start',0))+.01
            shown=next((x for x in self.titles_split(t)[0] if x.get('id')==o.get('id')),None)
            k=min(max(0,int((shown or o).get('_page',0) or 0)),len(frames)-1) if frames else 0
            if not frames: continue
            cx,cy,pw=frames[k]; ph=pw*aspect
            W,H=1000.,1000.*aspect
            bx,by,bw,bh=overlays.box(o,W,H)
            sx,sy=(bx+bw/2)/W,(by+bh/2)/H
            width=max(bw/W*1.8,bh/H/aspect*1.8,.15)*pw
            out.append((f'Sticker · {o.get("name") or o.get("shape","sticker")} ({float(o.get("start",0)):.1f} s)',
                        (cx-pw/2+sx*pw,cy-ph/2+sy*ph,width)))
        return out

    def whole_page_view(self,k):
        """exp.56 (the user: Restore camera showed the page, the preview did not): the camera on
        element k's whole page. With no camera of its own, an element on the same page as the
        one before keeps that one's camera (exp.208), so the whole page must then be its own
        camera; None when no own camera already gives the whole page."""
        import board
        frames=self.board_frames()
        scenes=list(self.scenes); s=dict(scenes[k]); b=dict(s.get('board') or {}); b.pop('view',None)
        s['board']=b or None; scenes[k]=s
        inherited=board.views(scenes,frames,self.edited_place())[k]
        same=all(abs(float(a)-float(c))<1e-9 for a,c in zip(inherited,frames[k]))
        return None if same else [float(v) for v in frames[k]]

    def restore_camera(self,k=None):
        """exp.56 (the user, like VideoScribe): this element's camera back to its default (the
        element where its picture is); a camera step: where the camera was (the element before)."""
        import board
        k=self.scene_index if k is None else k
        if not self.drawing or not 0<=k<len(self.scenes): return
        self.store_scene(thumbnail=False)
        self.record_structure('restore camera')
        b=dict(self.scenes[k].get('board') or {})
        b.pop('view',None)
        if self.scenes[k].get('camera_step') and k>0:
            b['view']=list(board.views(self.scenes,self.board_frames(),self.edited_place())[k-1])
        else:
            page=self.whole_page_view(k)
            if page is not None: b['view']=page
        self.scenes[k]['board']=b or None
        self.project_changes.mark_changed()
        self.__dict__.pop('_memo',None); self._scene_cache={}
        self.clear_frames(); self.refresh()
        self.status.setText(f'Element {k+1}: the camera is back to its default.')

    def restore_picture(self,k=None):
        """exp.56: this element's picture back to where it was first, at its first size."""
        k=self.scene_index if k is None else k
        if not self.drawing or not 0<=k<len(self.scenes) or self.scenes[k].get('camera_step'): return
        self.record_structure('restore picture')
        if k==self.scene_index:
            for control,value in ((self.picture_x,0),(self.picture_y,0),(self.artwork_size,100)):
                control.setValue(value)
            self.store_scene(thumbnail=True)
        else:
            st=self.scenes[k].get('state') or {}
            st.setdefault('settings',{}).update(picture_x=0,picture_y=0,artwork_size=100)
            self.scenes[k]['thumb']=None
        self.project_changes.mark_changed()
        self.__dict__.pop('_memo',None); self._scene_cache={}
        self.clear_frames(); self.refresh(); QTimer.singleShot(0,self.refresh_thumbs)
        self.status.setText(f'Element {k+1}: its picture is back where it was first.')

    def set_camera(self,k=None):
        """exp.200 (the user, like VideoScribe): where the camera looks for element k: its
        own view on the board (closer, further, anywhere), kept with the element."""
        import board
        from set_camera_dialog import SetCameraDialog
        from PySide6.QtWidgets import QDialog
        k=self.scene_index if k is None else k
        if not self.drawing or not 0<=k<len(self.scenes): return
        self.store_scene(thumbnail=False)
        aspect=self.board_aspect()
        frames=self.board_frames()
        views=board.views(self.scenes,frames,self.edited_place())    # exp.56: as the preview
        world=self.preview_world(960,round(960*aspect))
        page=frames[k]
        step=bool(self.scenes[k].get('camera_step'))
        if step:
            # exp.55 (the user): a camera step: the whole board with every element, the camera
            # starting where it was (the element before), to move it anywhere
            default=tuple(views[k-1]) if k>0 else tuple(views[k])
            own=(self.scenes[k].get('board') or {}).get('view')
            idx=[j for j in range(len(frames)) if j!=k and not self.scenes[j].get('camera_step')] or [k]
            xs=[frames[j][0]-frames[j][2]/2 for j in idx]+[frames[j][0]+frames[j][2]/2 for j in idx]
            ys=[frames[j][1]-frames[j][2]*aspect/2 for j in idx]+[frames[j][1]+frames[j][2]*aspect/2 for j in idx]
            if own:
                xs+=[own[0]-own[2]/2,own[0]+own[2]/2]; ys+=[own[1]-own[2]*aspect/2,own[1]+own[2]*aspect/2]
            cx,cy=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
            width=max(max(xs)-min(xs),(max(ys)-min(ys))/aspect)*1.35
            around=(cx,cy,max(width,default[2]*2.2))
            page=default
            views=list(views); views[k]=tuple(own) if own else default
        else:
            # the element's page in the middle, with room around it to go further
            around=(page[0],page[1],max(page[2],views[k][2])*2.2)
        W=1100; H=round(W*aspect)
        from PySide6.QtGui import QPainter, QColor
        others=[(f'{j+1} · {self.scene_label(j)}',views[j]) for j in range(len(self.scenes)) if j!=k]
        try:
            others+=self.sticker_views()                 # exp.54: stickers too
        except Exception as exc:
            import applog; applog.error('Stickers for Match camera',exc)
        # exp.202: the element alone on its page, to move it apart from the camera
        image=world.view(around,W,H,upto=len(frames),skip={k})
        bg=QImage(image.size(),QImage.Format.Format_RGB32); bg.fill(QColor(236,234,228))
        p=QPainter(bg); p.drawImage(0,0,image); p.end()
        try:                                             # exp.59: stickers, texts, pictures too
            lay=self.timeline_layout(); it=lay.items[k]
            self.board_overlays(bg,around,it.start+(it.length*.999 if not step else min(.05,it.length)))
        except Exception as exc:
            import applog; applog.error('Set camera: what is on top',exc)
        x,y,pw,ph=world.place(page,around,W,H)
        import timeline_render
        it=world.items[k]
        alone=None if step else timeline_render.element_frame(it['drawing'],dict(it['options'],background=False,overlays=[]),1.,
                                                             max(64,round(pw)),max(36,round(ph)),'art')
        if k==self.scene_index:
            place=[self.picture_x.value(),self.picture_y.value(),self.artwork_size.value()]
        else:
            st=(self.scenes[k].get('state') or {}).get('settings',{})
            place=[float(st.get('picture_x',0)),float(st.get('picture_y',0)),float(st.get('artwork_size',100))]
        dialog=SetCameraDialog(self,bg,around,views[k],page,aspect,
                               f'Camera position: element {k+1}' if step else f'Set camera: element {k+1} · {self.scene_label(k)}',
                               others,picture=alone,place=place,camera_only=step)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        chosen=dialog.chosen()
        if step and chosen is None:
            chosen=tuple(page)                         # exp.55: where the camera was (kept as its own)
        moved=dialog.picture_place()
        self.record_structure('set camera')
        if moved is not None:
            if k==self.scene_index:
                self.picture_x.setValue(moved[0]); self.picture_y.setValue(moved[1]); self.artwork_size.setValue(moved[2])
                self.store_scene(thumbnail=False)
            else:
                st=self.scenes[k].get('state') or {}
                st.setdefault('settings',{}).update(picture_x=moved[0],picture_y=moved[1],artwork_size=moved[2])
                self._scene_cache={}
            self.scenes[k]['thumb']=None; QTimer.singleShot(0,self.refresh_thumbs)
        b=dict(self.scenes[k].get('board') or {})
        if chosen is None:
            # exp.56: the whole page, as the window showed it (not the camera before, exp.208)
            b.pop('view',None)
            page=self.whole_page_view(k)
            if page is not None: b['view']=page
        else: b['view']=list(chosen)
        self.scenes[k]['board']=b or None
        self.fit_areas_to_cameras([k])                   # exp.235: a place off the page becomes its area
        self.project_changes.mark_changed()
        self.__dict__.pop('_memo',None)
        if not self.all_scenes(): self.preview_scope.setCurrentIndex(1)
        self.clear_frames(); self.refresh()
        self.status.setText(f'Element {k+1}: the camera looks where you set it'+(' (the whole page).' if chosen is None else '.'))

    def second_element_changed(self,k):
        """Ctrl+click on another element's block (-1: not chosen any more)."""
        if 0<=k<len(self.scenes):
            self.status.setText(f'Elements {self.scene_index+1} and {k+1} are selected. Match camera (right-click, or the '
                                'Camera panel) gives one of them the camera of the other.')

    def match_camera_menu(self):
        """Camera panel > Match camera: which of the two selected elements gets the camera."""
        from PySide6.QtWidgets import QMenu
        if self.stage_timeline.second_scene is None: return self.match_camera(None,None)
        menu=QMenu(self); self.stage_timeline.match_actions(menu)
        button=self.match_camera_button
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def match_camera(self,a,b):
        """The user: two elements selected, Match camera: element b gets the camera of element a,
        and its picture comes along (board.match_camera)."""
        import board
        if not self.drawing or self._artwork_busy(): return False
        if a is None or b is None or a==b or not (0<=a<len(self.scenes) and 0<=b<len(self.scenes)):
            text='Match camera needs two elements: in Whole video, click one, then Ctrl+click the other.'
            self.status.setText(text); notify(self,text,'warning',6)
            return False
        aspect=self.board_aspect(); places=self.edited_place()
        if not board.match_camera([dict(s) for s in self.scenes],a,b,aspect,places):     # tried on a copy
            text=f'Elements {a+1} and {b+1} already have the same camera.'
            self.status.setText(text); notify(self,text,'info',4)
            return False
        self.store_scene(thumbnail=False)
        self.record_structure('match camera')
        board.match_camera(self.scenes,a,b,aspect,places)
        self.project_changes.mark_changed()
        self._scene_cache={}; self._base_cache=OrderedDict(); self.__dict__.pop('_memo',None)
        self.clear_frames(); self.fill_scenes(); self.refresh()
        self.status.setText(f'Element {b+1} now has the same camera as element {a+1}. Ctrl+Z undoes it.')
        return True

    def add_element_menu(self,same_spot=False,button=None,at=None):
        """'+ Add element' / '+ Same spot': what the new element is (like VideoScribe, it
        does not start as a copy of the one before)."""
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QCursor
        if self.builder and self.builder.isRunning(): return
        where=at if at is not None else button.mapToGlobal(button.rect().bottomLeft()) if button is not None else QCursor.pos()
        first=not self.drawing            # exp.199 (the user): the first element too, from here
        slot=None if first else self.playhead_slot()
        def choose(how):
            # exp.199 (the user): after what, where: on this page, or in a new place
            if first: return self.new_element(how,False)
            # exp.57 (the user): by default where the playhead is; the end is still a choice
            k,start=slot
            last=len(self.scenes)-1
            ask=QMenu(self)
            ask.addSection(f'At the playhead (after element {k+1})' if start is None else
                           f'At the playhead ({start:.1f} s, after element {k+1})')
            ask.addAction('On this page (no camera move)',lambda: self.add_element_at(k,start,how,True))
            ask.addAction('In a new place (the camera moves there)',lambda: self.add_element_at(k,start,how,False))
            if k!=last or start is not None:
                ask.addSection(f'At the end (after element {last+1})')
                ask.addAction('On this page (no camera move) ',lambda: self.add_element_at(last,None,how,True))
                ask.addAction('In a new place (the camera moves there) ',lambda: self.add_element_at(last,None,how,False))
            ask.exec(QCursor.pos())
        menu=QMenu(self)
        menu.addAction('Picture or SVG file…',lambda: choose('file'))
        menu.addAction('Text (handwriting)…',lambda: choose('text'))
        menu.addAction('From the Library…',lambda: choose('library'))
        menu.addAction('Create an image with AI…',lambda: choose('ai'))
        if not first:                               # exp.54 (the user): a camera step, no picture
            menu.addAction('Camera position…',lambda: self.add_element_at(slot[0],slot[1],'camera',False))
        if not first:
            menu.addSeparator()
            menu.addAction('Copy of this element',lambda: choose('copy'))
            # exp.242 (UI clean-up step 5): one place to add anything. The timeline's add
            # buttons stay as shortcuts for the same things.
            menu.addSeparator()
            menu.addSection('At the playhead')
            menu.addAction('Picture on top…',lambda: self.add_overlay_picture())
            menu.addAction('Title on top…',lambda: self.add_overlay_text())
            menu.addAction('Eraser…',lambda: self.add_eraser())
            cam=getattr(self,'add_camera_clip_button',None)
            menu.addAction('Camera move or zoom…',lambda: self.add_camera_menu(cam))
            menu.addAction('Hand motion',lambda: self.add_hand_motion())
            menu.addSeparator()
            menu.addSection('Sound')
            if hasattr(self,'show_left_panel'):
                menu.addAction('Pencil, brush and eraser sounds…',lambda: self.show_left_panel('sound'))
                menu.addAction('Music…',lambda: self.show_left_panel('music'))
        menu.exec(where)

    def playhead_slot(self):
        """exp.57 (the user: the new element goes where the playhead is, not after the last one):
        (k, start): it goes after element k, the element under the playhead (the last one that
        has started by then); start: its own start in seconds when the playhead is in empty time
        after element k (else None: right after it, like before)."""
        k=max(0,min(self.scene_index,len(self.scenes)-1))
        if not self.drawing or len(self.scenes)<2 or not (self.all_scenes() or self.board_mode()):
            return k,None                               # This element: after it
        try:
            t=self.video_seconds(); lay=self.timeline_layout()
            _,joins=self.scene_timeline(960,540)
        except Exception as exc:
            import applog; applog.error('Where the new element goes',exc); return k,None
        started=[it for it in lay.items if it.start<=t+1e-6]
        if not started: return 0,None
        it=max(started,key=lambda i:(i.start,i.k))
        natural=it.end+(float(joins[it.k]) if it.k<len(joins) and it.k<len(self.scenes)-1 else 0.)
        return it.k,(round(t,2) if t>natural+.05 else None)

    def add_element_at(self,k,start,how,same_spot=False):
        """exp.57: a new element after element k (start: its own start, or None). 'copy' copies the
        element that was chosen; 'camera' is a camera position."""
        if not self.drawing or self._artwork_busy(): return False
        source=self.scene_index
        if 0<=k<len(self.scenes) and k!=self.scene_index:
            self.select_scene(k)
            if self.scene_index!=k: return False
        self._new_start=start
        self._copy_source=source if how=='copy' else None
        try:
            if how=='paste':                                     # exp.57: Ctrl+V of an element
                import clipboard_edit
                snap=clipboard_edit.CLIPBOARD.get('data')
                if not isinstance(snap,dict) or self.add_scene(source=snap) is False: done=False
                else:
                    j=self.scene_index
                    for key in ('name','art_off','hand_off','camera_step','hidden'):
                        if key in snap: self.scenes[j][key]=snap[key]
                    self.scenes[j]['thumb']=snap.get('thumb')
                    if len(self.scenes)>1 and self.preview_scope.currentIndex()==0:
                        self.preview_scope.setCurrentIndex(1)
                    self.__dict__.pop('_memo',None); self._scene_cache={}
                    self.fill_scenes(); self.refresh(); QTimer.singleShot(0,self.refresh_thumbs)
                    self.status.setText(f'Pasted a copy as element {j+1} ({self.scene_label(j)}). Ctrl+Z takes it out.')
                    done=True
            else:
                done=self.add_camera_step() if how=='camera' else self.new_element(how,same_spot)
        finally:
            self._copy_source=None
        if not done: self._new_start=None
        return done

    def take_new_start(self,scene):
        """exp.57: the playhead's start for the element being added (once)."""
        start=self.__dict__.pop('_new_start',None)
        if start is not None: scene['start']=float(start)
        return scene

    def new_element(self,how,same_spot=False,path=None,text=None,item=None):
        """Acquire first, then send the complete result through Add placement."""
        from PySide6.QtWidgets import QInputDialog
        if self._artwork_busy(): return False
        if how=='file':
            if path is None:
                path,_=QFileDialog.getOpenFileName(self,'New element: choose artwork','',
                                'Pictures and SVG (*.svg *.png *.jpg *.jpeg *.webp *.bmp)')
            if not path: return False
            return self.request_artwork(path,kind='svg' if str(path).lower().endswith('.svg') else 'image',
                                        placement='add',same_spot=same_spot,whole_preview=True)
        if how=='library':
            if item is None:
                from library_dialog import LibraryDialog
                chosen=[]
                LibraryDialog(self,'images',lambda category,it:chosen.append(it)).exec()
                if not chosen:return False
                item=chosen[-1]
            return self.use_library_item('images',item,as_element=True,same_spot=same_spot)
        if how=='ai':
            if path is None:
                from create_image_dialog import CreateImageDialog
                import ai_engine
                if self.ai_engine is None:self.ai_engine=ai_engine.Engine()
                made=[]
                CreateImageDialog(self,None,lambda kind,p,original=None:made.append((kind,p,original)),
                                  self.ai_engine).exec()
                if not made:return False
                kind,path,original=made[-1]
            else:kind,original='image',None
            return self.use_ai_result(kind,path,original,as_element=True,same_spot=same_spot)
        if how=='text':
            if text is None:
                text,ok=QInputDialog.getMultiLineText(self,'New element: text','Text to write by hand:','')
                if not ok or not text.strip():return False
            if self.drawing:
                (self.add_picture if same_spot else self.add_scene)()
                spot=(self.artwork_size.value(),self.picture_x.value(),self.picture_y.value())
                self.fresh_element_settings()            # exp.112: its own settings, from zero
                if same_spot:
                    for control,value in zip((self.artwork_size,self.picture_x,self.picture_y),spot):
                        control.setValue(value)
            self.scenes[self.scene_index]['name']=text.strip().splitlines()[0][:30]
            self.text.setPlainText(text);self.letter()
        elif how=='copy' and self.drawing:
            (self.add_picture if same_spot else self.add_scene)(source=getattr(self,'_copy_source',None))
        else:return False
        if len(self.scenes)>1 and self.preview_scope.currentIndex()==0:
            self.preview_scope.setCurrentIndex(1)
        self.store_scene();self.fill_scenes()
        return True

    def page_members(self,k=None):
        """The elements drawn on the same page as element k (joined by 'Same page')."""
        k=self.scene_index if k is None else k
        first=k
        while first>0 and self.scenes[first-1]['transition']=='Same page': first-=1
        last=k
        while last<len(self.scenes)-1 and self.scenes[last]['transition']=='Same page': last+=1
        return list(range(first,last+1))

    def page_occupancy(self,members,width=160):
        """Where the page already has pictures: a bool mask (rows x cols) of the frame."""
        import numpy as np
        from scenes import thumbnail
        height=max(2,round(width*self.board_aspect()))
        used=np.zeros((height,width),bool)
        for k in members:
            try:
                if k==self.scene_index and self.drawing is not None:
                    drawing,options=self.drawing,self.options()
                else:
                    drawing,options,_,_=self.preview_scene(k,width,height)
                options=dict(options,background=False,overlays=[],layers='all')
                image=thumbnail(drawing,options,width).convertToFormat(QImage.Format.Format_RGBA8888)
                a=np.frombuffer(bytes(image.constBits()),np.uint8).reshape(image.height(),image.bytesPerLine())
                a=a[:,3::4][:,:image.width()]>24
                if a.shape!=used.shape:
                    import cv2
                    a=cv2.resize(a.astype(np.uint8),(width,height),interpolation=cv2.INTER_NEAREST).astype(bool)
                used|=a
            except Exception as exc:
                import applog; applog.error('Page layout',exc)
        return used

    @staticmethod
    def free_spot(used,sizes=(.6,.55,.5,.42,.34)):
        """(artwork size, x %, y %) of the biggest free place on the page, in reading
        order (top-left first), or None when the page is full."""
        import numpy as np, cv2
        h,w=used.shape
        # A little air around what is already there.
        grow=max(1,round(w*.025))
        busy=cv2.dilate(used.astype(np.uint8),np.ones((2*grow+1,2*grow+1),np.uint8))>0
        total=np.pad(busy.astype(np.int32).cumsum(0).cumsum(1),((1,0),(1,0)))
        def area(x0,y0,x1,y1):
            return total[y1,x1]-total[y0,x1]-total[y1,x0]+total[y0,x0]
        margin=.03
        # How far each free point is from the pictures: a new one goes in the middle
        # of a free area, not squeezed into a corner of it.
        room=cv2.distanceTransform(np.pad((~busy).astype(np.uint8),1),cv2.DIST_L2,3)[1:-1,1:-1]
        room_sum=np.pad(room.cumsum(0).cumsum(1),((1,0),(1,0)))
        def space(x0,y0,x1,y1):
            return room_sum[y1,x1]-room_sum[y0,x1]-room_sum[y1,x0]+room_sum[y0,x0]
        for size in sizes:
            bw,bh=round(.82*size*w),round(.78*size*h)
            if bw<4 or bh<4: continue
            best=None
            step=max(1,round(w*.0125))
            for y0 in range(round(margin*h),h-round(margin*h)-bh+1,step):
                for x0 in range(round(margin*w),w-round(margin*w)-bw+1,step):
                    if area(x0,y0,x0+bw,y0+bh)<=bw*bh*.002:
                        # Most room around the whole box first; then reading order.
                        key=(-round(float(space(x0,y0,x0+bw,y0+bh))/(bw*bh)*4),round(y0/max(1.,h*.2)),x0)
                        if best is None or key<best[0]:
                            best=(key,(x0,y0))
            if best:
                best=best[1]
                cx,cy=(best[0]+bw/2)/w,(best[1]+bh/2)/h
                return size*100,round((cx-.5)*100,1),round((cy-.5)*100,1)
        return None

    def same_page_spot(self):
        """exp.244 (the user: "On this page" made the new picture smaller to fit what the camera
        shows; "you don't need to do that, I will do it manually"): (artwork size, x %, y %) of
        a new element on this page: its normal size (100), in the middle of what this
        element's camera shows (the middle of the page without a camera of its own). What is
        already on the page is never moved or made smaller (exp.200)."""
        centre=(0.,0.)
        try:
            view=(self.scenes[self.scene_index].get('board') or {}).get('view')
            if view:
                import board as _board
                aspect=self.board_aspect()
                frame=self.board_frames()[self.scene_index]
                fl,ft,fr,fb=_board.rect(frame,aspect); vl,vt,vr,vb=_board.rect(view,aspect)
                cx=((vl+vr)/2-fl)/max(1e-9,fr-fl); cy=((vt+vb)/2-ft)/max(1e-9,fb-ft)
                centre=(round((min(1.,max(0.,cx))-.5)*100,1),round((min(1.,max(0.,cy))-.5)*100,1))
        except Exception as exc:
            import applog; applog.error('Middle of the camera',exc)
        return (100.,centre[0],centre[1])

    def add_picture(self,source=None):
        """Another picture on the same page (like VideoScribe): it goes to the biggest
        free place on the page; when the page is full, to a new page (the camera moves).
        Returns True on the same page, False on a new page."""
        if not self.drawing or (self.builder and self.builder.isRunning()): return None
        import copy
        self.playing=False
        self.store_scene(thumbnail=False)
        current_board=copy.deepcopy(self.scenes[self.scene_index].get('board'))
        spot=self.same_page_spot()
        self.record_structure('add picture on the same page')
        self._leave_scene()
        self._stash_history()
        current=self.scenes[self.scene_index]
        model=self.scenes[source] if source is not None and 0<=source<len(self.scenes) else current
        state=copy.deepcopy(model['state'])
        settings=state.setdefault('settings',{})
        settings['artwork_size'],settings['picture_x'],settings['picture_y']=spot
        if 'erase_mode' in settings: settings['erase_mode']='Off'   # the page stays until it is finished
        new=dict(state=state,transition=current['transition'],transition_seconds=current['transition_seconds'],
                 name=f'Picture {self.scene_index+2}',thumb=None)
        if current_board: new['board']=current_board        # exp.208: the same page and camera
        self.take_new_start(new)
        current['transition']='Same page'
        self.scenes.insert(self.scene_index+1,new)
        self._base_cache=OrderedDict()
        self._enter_scene(self.scene_index+1)
        self.status.setText('Picture added on the same page, at its normal size. Drag it on the preview to move it; '
                            'Artwork size makes it bigger or smaller.')
        return True

    def delete_scene(self,ask=True):
        if not self.drawing: return              # an empty project: nothing to delete
        name=f'element {self.scene_index+1} ({self.scene_label(self.scene_index)})'
        if ask:
            answer=QMessageBox.question(self,'Delete element',f'Delete {name}?')
            if answer!=QMessageBox.StandardButton.Yes: return
        else:
            # exp.246 (the user: click an element, press Delete, it is deleted): no question;
            # Ctrl+Z brings it back
            notify(self,f'Deleted {name}. Ctrl+Z brings it back.','warning',5)
        self.playing=False
        self.record_structure(f'delete element {self.scene_index+1}')
        if len(self.scenes)<2:
            self._empty_only_element(); return
        removed=self.scene_index
        import applog
        applog.info('Deleting scene %d of %d',removed+1,len(self.scenes))
        del self.scenes[removed]
        self._scene_cache={}; self._base_cache=OrderedDict()
        self._enter_scene(min(removed,len(self.scenes)-1))
        self.status.setText(f'Scene {removed+1} deleted.')

    def _empty_only_element(self):
        """exp.72 (the user: "if you can add, you can remove"; the only element could not be
        deleted): deleting the last element leaves the project empty, like a New Project, but
        its texts, sounds, camera clips and settings stay, and Ctrl+Z brings the element back."""
        from engine import Drawing
        from projects import drawing_to_dict
        state=self.scene_state()
        state.update(source='svg',drawing=drawing_to_dict(Drawing([],(0.,0.,100.,100.),[])),color_png=None)
        state.pop('image',None); state.pop('artwork',None)
        state['settings'].update(use_color=False,preserve_colors=True,image_animation='Draw, then Paint',
                                 picture_x=0.,picture_y=0.,artwork_size=100.)
        self.image_result=None; self.image_path=None; self.image_guide=None; self.svg_state=None
        self.__dict__.pop('_memo',None)
        self.scenes[0]=dict(self.scenes[0],state=state,name=None,thumb=None)
        self._scene_cache={}; self._base_cache=OrderedDict()
        from history import History
        self.history=History()                    # the old element's own steps do not apply
        self.scene_index=-1
        self._enter_scene(0)
        self.update_history_controls()
        self.project_changes.mark_changed()
        self.fill_scenes(); self.refresh()
        self.status.setText('Element deleted (Ctrl+Z brings it back). Import artwork or click "Add element" '
                            'to add a new one.')

    def move_scene(self,direction):
        k=self.scene_index; j=k+direction
        if not 0<=j<len(self.scenes): return
        self.record_structure('move element')
        try:
            lay=self.timeline_layout()
            free=lay.sequential
            lengths,joins=(list(v) for v in self.scene_timeline())
        except Exception:
            lay,free=None,True
        if not free:
            # exp.126: elements placed on the timeline change places in time too (they collided).
            from timeline_model import swapped_places
            places=swapped_places(lay,k,j)
            for i,(start,track) in places.items():
                self.scenes[i]['start']=round(start,3); self.scenes[i]['track']=track
        self.scenes[k],self.scenes[j]=self.scenes[j],self.scenes[k]
        if not free:
            # A start that comes out the same with "right after the one before": keep it
            # following (so it still moves when an earlier element gets longer).
            from timeline_model import layout as _layout
            lengths[k],lengths[j]=lengths[j],lengths[k]; joins[k],joins[j]=joins[j],joins[k]
            for i in sorted((k,j)):
                kept=self.scenes[i].get('start')
                trial=[s.get('start') for s in self.scenes]; trial[i]=None
                tracks=[s.get('track') or 0 for s in self.scenes]
                if abs(_layout(lengths,joins,trial,tracks).items[i].start-float(kept))<1e-3:
                    self.scenes[i]['start']=None
        self.scene_index=j
        self.fill_scenes(); self.refresh()

    def scene_transition_changed(self):
        scene=self.scenes[self.scene_index]
        if (scene['transition'],scene['transition_seconds'])!=(self.scene_transition.currentText(),
                                                               self.scene_transition_time.value()):
            last=self.project_undo[-1] if self.project_undo else None
            # One undo step while the time is being changed, not one per arrow click.
            if not (last and last[3]=='transition' and self._undo_seq-last[0]<=1):
                self.record_structure('transition')
        scene['transition']=self.scene_transition.currentText()
        scene['transition_seconds']=self.scene_transition_time.value()
        last=self.scene_index==len(self.scenes)-1
        self.scene_transition_time.setEnabled(scene['transition']=='Show everything' if last
                                              else scene['transition'] not in ('Cut','Same page'))
        self._base_cache=OrderedDict()
        self.fill_scenes()
        self.refresh()

    def all_scenes(self):
        return self.preview_scope.currentIndex()==1 and len(self.scenes)>1

    def board_mode(self):
        """Preview → Board: the whole board from above, to arrange the scenes' frames."""
        return self.preview_scope.currentIndex()==2 and bool(self.scenes)

    def preview_scope_changed(self):
        self.playing=False
        self.preview_zoom_out=1.                  # exp.121: back to the camera's view
        self.preview_pan=(0.,0.)
        self.sync_zoom_controls()
        if self.preview_sound is not None: self.preview_sound.stop()
        if hasattr(self,'board_arrange'): self.board_arrange.setVisible(self.board_mode())
        self.show_hand_values()                   # exp.72: the video's hands or this element's
        if self.board_mode():
            self.status.setText('Board: drag a frame to move it, mouse wheel on a frame to make it bigger or '
                                'smaller, double-click to edit that scene. A frame inside another one: the '
                                'camera zooms in to draw there.')
            self.order.clearSelection()
        elif self.all_scenes():
            self.status.setText('Whole video preview (no sound; the export has it)')
            self.status.setToolTip('Lines can be clicked again in the "This element" preview.')
            self.order.clearSelection()
        self.refresh()

    def preview_scene(self,k,width,height):
        """(drawing, options, seconds, camera) of scene k for the preview, at preview size."""
        from scenes import job_from_state, seconds_of
        over=self.drawn_over(k)
        if k==self.scene_index:
            # Asked for every frame of the whole video: made once per change, not per frame.
            memo=self.__dict__.setdefault('_memo',{})
            key=('scene',width,height,over,self._view_token())
            if key in memo: return memo[key]
            options=self.options(); options.pop('fps',None)
            if over: options['background']=False
            options['hand_scale']/=options['artwork_scale']
            options['width'],options['height']=width,height
            options['ghost']=.22
            from scenes import apply_glide
            apply_glide(options,self.scenes[k])                  # exp.163: its own way there and back
            memo[key]=(self.drawing,options,seconds_of(self.drawing,options),self.preview_camera(options))
            return memo[key]
        state=self.scenes[k]['state']
        rest=self.hand_rest_settings(k)            # exp.72: element k's own (or the video's)
        key=(id(state),width,height,over,tuple(sorted(rest.items())),tuple(self.scenes[k].get('glide') or ()),repr(self.scenes[k].get('glide_path')),
             self.scenes[k].get('hand_flow'),repr(self.scenes[k].get('hand_end')),repr(self.scenes[k].get('hand_start')),self.scenes[k].get('hand_begin'),self.scenes[k].get('_motion_cut'))      # exp.38/40/44/46
        cached=self._scene_cache.get(id(state))
        if cached is None or cached[0]!=key:
            drawing,options,_=job_from_state(state,self.hand,overrides=rest)
            from scenes import apply_glide
            apply_glide(options,self.scenes[k])                  # exp.163: its own way there and back
            options.pop('fps',None); options.pop('audio',None)
            if over: options['background']=False
            options['hand_scale']/=options['artwork_scale']
            options['width'],options['height']=width,height
            options['ghost']=.22
            camera=None
            if options.get('camera_zoom',1.)>1.0001:
                from frame_render import camera_for
                camera=camera_for(drawing,options,options['camera_zoom'],rate=20.)
            if options.get('final_image') is not None and options.get('reveal_mode') in ('adaptive','zigzag','rows','columns','short_zigzag','painter','strokes'):
                from adaptive_hand import plan_ready, plan_for
                drawing.paint_method=options['reveal_mode']
                if not plan_ready(drawing,options['final_image'],options['brush_width'],options['stroke_spacing']):
                    self._preparing=True
                    try:
                        self.show_busy_now(f'Preparing scene {k+1}','Planning how the hand paints the colours…')
                        plan_for(drawing,options['final_image'],options['brush_width'],options['stroke_spacing'])
                    finally:
                        self._preparing=False
                        self.clear_busy()
            cached=(key,(drawing,options,seconds_of(drawing,options),camera))
            self._scene_cache[id(state)]=cached
        return cached[1]

    # ------------------------------------------------------------ the board
    def board_aspect(self):
        try:
            w,h=[int(x.strip()) for x in self.res.currentText().split('×')]
            return h/w
        except Exception:
            return 9/16

    def edited_place(self):
        """exp.208: {k: (picture_x, picture_y)} of the element being edited (board.views)."""
        try:
            return {self.scene_index:(self.picture_x.value(),self.picture_y.value())} if self.drawing else {}
        except Exception:
            return {}

    def board_frames(self):
        """(cx, cy, w) of every scene on the board."""
        import board
        return board.frames(self.scenes,self.board_aspect())

    def drawn_over(self,k):
        """True when pictures of earlier scenes can be seen in scene k's frame."""
        import board
        if k<=0 or len(self.scenes)<2 or k>=len(self.scenes): return False
        return board.has_base(self.board_frames(),k,self.board_aspect())

    def layer_token(self):
        """exp.18: what the element being edited looks like, except Opacity and Blend (they only
        mix the finished layers): while it stays the same, the paused preview keeps its layers."""
        settings={k:v for k,v in self.settings_state().items() if k not in ('artwork_opacity','blend_mode')}
        fp=self.edited_fingerprint()
        return (fp[2:],hash(repr(sorted((k,repr(v)) for k,v in settings.items()))),self.scene_index,
                id(self.drawing),id(getattr(self,'final_image',None)),bool(self.playing))

    def edited_key(self):
        """Changes whenever the scene being edited would look different when finished."""
        settings=self.settings_state()
        return ('edit',self.scene_index,id(self.drawing),len(getattr(self.drawing,'strokes',()) or ()),
                id(self.final_image),hash(repr(sorted((k,repr(v)) for k,v in settings.items()))))

    def preview_world(self,width,height):
        """The board for the preview: every scene, drawn sharp at any camera zoom."""
        import board
        memo=self.__dict__.setdefault('_memo',{})
        mkey=('world',width,height,self._view_token(),
              tuple((s['transition'],repr(s.get('board'))) for s in self.scenes),repr(self.edited_place()))
        if mkey in memo: return memo[mkey]
        items=[]
        import board as _board
        frames=self.board_frames()
        views=_board.views(self.scenes,frames,self.edited_place())    # exp.200: Set camera
        for k,frame in enumerate(frames):
            drawing,options,_,_=self.preview_scene(k,width,height)
            key=self.edited_key() if k==self.scene_index else ('scene',id(self.scenes[k]['state']))
            items.append(dict(drawing=drawing,options=options,frame=frame,key=key,view=views[k]))
        cache=self.__dict__.setdefault('_world_cache',OrderedDict())
        memo[mkey]=board.World(items,height/width,cache)
        return memo[mkey]

    BOARD_WIDTH=1280

    def show_board(self):
        """Draw the board view: every finished scene in its frame, frame outlines and numbers."""
        import board
        from PySide6.QtCore import QRectF, QPointF
        from PySide6.QtGui import QPainter, QPen, QFont, QPainterPath
        import theme
        c=theme.colors()
        self.sync_workspace()
        aspect=self.board_aspect()
        W=self.BOARD_WIDTH; H=round(W*aspect)
        try:
            world=self.preview_world(960,round(960*aspect))
        except Exception as exc:
            import applog; applog.error('Board could not be drawn',exc)
            self.status.setText('Board could not be drawn: '+str(exc)[:200]); return
        frames=world.frames
        view=getattr(self,'_board_view',None) if getattr(self,'_board_drag',None) else None
        if view is None:
            view=board.bounds(frames,aspect,margin=.12)
        self._board_map=(view,W,H)
        try:
            moment=self.board_moment(world,view,W,H)
        except Exception as exc:
            import applog; applog.error('Board playing',exc); moment=None
        image=moment[0] if moment is not None else world.view(view,W,H,upto=len(frames))
        p=QPainter(image); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Camera path: from one frame to the next.
        centres=[world.place(f,view,W,H) for f in frames]
        path=QPainterPath()
        for n,(x,y,w,h) in enumerate(centres):
            point=QPointF(x+w/2,y+h/2)
            path.moveTo(point) if n==0 else path.lineTo(point)
        p.setPen(QPen(QColor(c['accent']),2,Qt.PenStyle.DashLine)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        font=QFont(self.font()); font.setBold(True); font.setPointSizeF(9.5); p.setFont(font)
        for n,(x,y,w,h) in enumerate(centres):
            current=n==self.scene_index
            p.setPen(QPen(QColor(c['accent'] if current else c['muted']),3 if current else 1.6,
                          Qt.PenStyle.SolidLine if current else Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(x,y,w,h),6,6)
            label=f' {n+1} · {self.scene_label(n)} '[:26]
            tw=p.fontMetrics().horizontalAdvance(label)+8
            badge=QRectF(x+6,y+6,tw,22)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(c['accent'] if current else '#444A55'))
            p.drawRoundedRect(badge,11,11)
            p.setPen(QColor('white')); p.drawText(badge,Qt.AlignmentFlag.AlignCenter,label)
        if moment is not None:
            # exp.193: where the camera is now (what the video shows)
            cx,cy,cw,ch=moment[1]
            p.setPen(QPen(QColor('#FFB020'),3)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(cx,cy,cw,ch))
            tag=QRectF(cx,cy-24,74,22)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor('#FFB020')); p.drawRoundedRect(tag,6,6)
            p.setPen(QColor('#1A1A1A')); p.drawText(tag,Qt.AlignmentFlag.AlignCenter,'Camera')
        # What the Board is for, on the board itself.
        hint=('BOARD: every element on one big page, seen from above. The camera flies along the dashed '
              'line.   Drag a frame to move it  •  mouse wheel on a frame: bigger / smaller (the camera '
              'zooms)  •  double-click: edit it')
        small=QFont(self.font()); small.setPointSizeF(9.); p.setFont(small)
        box=QRectF(10,H-40,W-20,30)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(20,22,30,215)); p.drawRoundedRect(box,10,10)
        p.setPen(QColor('white'))
        p.drawText(box.adjusted(12,0,-12,0),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(hint,Qt.TextElideMode.ElideRight,int(box.width()-24)))
        p.end()
        self.canvas.frame=image; self.canvas.view_box=None; self.canvas.highlight=[]; self.canvas.titles_frame=None; self.canvas.rest_frame=None; self.canvas.update()   # exp.195: no waiting hand left over from the video (it showed a second, big hand)
        segments,lengths,joins=self.whole_segments(960,round(960*aspect))
        self.show_whole_timeline(segments,lengths,joins,self.options())
        total=self.timeline_layout(960,round(960*aspect)).total
        self.clock.setText(timecode(self.position*total)); self.clock_total.setText(timecode(total))

    def board_point(self,x,y):
        """Board (world) point under a pixel of the board view."""
        view,W,H=self._board_map
        vx,vy,vw=view
        return vx-vw/2+x*vw/W, vy-vw*H/W/2+y*vw/W

    def board_pick(self,x,y):
        """The scene whose frame is under (x, y) of the board view: the smallest one (frames
        inside frames), or None."""
        import board
        if not getattr(self,'_board_map',None): return None
        wx,wy=self.board_point(x,y)
        aspect=self.board_aspect()
        hits=[(f[2],k) for k,f in enumerate(self.board_frames())
              if board.rect(f,aspect)[0]<=wx<=board.rect(f,aspect)[2] and board.rect(f,aspect)[1]<=wy<=board.rect(f,aspect)[3]]
        return min(hits)[1] if hits else None

    def pin_board(self):
        """Give every scene its own fixed frame (before the first move on the board), so moving one
        frame does not move the scenes placed after it."""
        for scene,(cx,cy,w) in zip(self.scenes,self.board_frames()):
            if not scene.get('board'): scene['board']=dict(cx=cx,cy=cy,w=w)

    def arrange_board(self):
        """Forget the moved frames: every scene next to the one before it again."""
        for scene in self.scenes: scene.pop('board',None)
        self._base_cache=OrderedDict()
        self.fill_scenes(); self.refresh()
        self.status.setText('Frames arranged again from the transitions (Camera move: to the right, Pan up: above…).')

    def board_select(self,k):
        if k is None or k==self.scene_index: return
        self.playing=False
        self._leave_scene(); self._enter_scene(k)

    def board_drag(self,kind,dx,dy):
        import board
        if kind=='start':
            k=self.board_pick(dx,dy)
            if k is None: return False
            self.board_select(k)
            self.pin_board()
            b=self.scenes[k]['board']
            self._board_drag=(k,b['cx'],b['cy'])
            self._board_view=self._board_map[0]           # the view stays still while dragging
            return True
        drag=getattr(self,'_board_drag',None)
        if drag is None: return
        k,cx0,cy0=drag
        if kind=='move':
            vw=self._board_view[2]; aspect=self.board_aspect()
            cx,cy=cx0+dx*vw,cy0+dy*vw*aspect
            # Snap to the centre of other frames (to put a picture exactly on another frame).
            for j,f in enumerate(self.board_frames()):
                if j==k: continue
                if abs(cx-f[0])<.015*vw: cx=f[0]
                if abs(cy-f[1])<.015*vw*aspect: cy=f[1]
            self.scenes[k]['board'].update(cx=cx,cy=cy)
            self._base_cache=OrderedDict()
            self.show_board()
        else:
            self._board_drag=None; self._board_view=None
            self.fill_scenes(); self.show_board()
            self.note_change()

    def preview_wheel(self,steps,x,y):
        """Mouse wheel on the preview: resize a frame on the Board, or the overlay under the mouse."""
        if self.board_mode(): return self.board_wheel(steps,x,y)
        from PySide6.QtWidgets import QApplication as _QA
        if _QA.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier and self.all_scenes():
            return self.zoom_preview(steps)
        clip=self.find_camera(getattr(self,'selected_camera',None)) if self.camera_editing() else None
        if clip is not None:                          # the camera frame: wheel to zoom
            if getattr(self,'_cam_wheel',None)!=clip['id']:
                self.record_structure('camera zoom'); self._cam_wheel=clip['id']
                QTimer.singleShot(800,lambda: setattr(self,'_cam_wheel',None))
            z,cx,cy=clip.get('to') or (1.,.5,.5)
            import camera_clips
            clip['to']=camera_clips.keep_in((z*(1.08**steps),cx,cy))     # exp.159: .2 x .. 10 x
            if clip.get('kind') not in ('Zoom in','Zoom out','Fixed camera'): clip['kind']='Zoom in'   # exp.157
            self.project_changes.mark_changed()
            self.fill_camera_panel(); self.sync_camera_timeline(); self.canvas.update()
            return True
        item=self.overlay_at(x,y)
        if item is None: return False
        if getattr(self,'_wheel_recorded',None)!=item['id']:
            self.record_structure('resize text'); self._wheel_recorded=item['id']
            QTimer.singleShot(800,lambda: setattr(self,'_wheel_recorded',None))
        item['size']=max(.01,min(3.,float(item.get('size',.3))*(1.08**steps)))
        self.selected_overlay=item['id']
        self.note_change(); self.refresh()
        return True

    def zoom_preview(self,steps):
        """exp.121: Ctrl + mouse wheel on the Whole video preview: step back to see the pages
        around the camera's view (the preview only; the video is not changed)."""
        old=getattr(self,'preview_zoom_out',1.)
        new=max(1.,min(12.,old*(1.18**(-steps))))
        if new<1.03: new=1.
        if abs(new-old)<1e-6: return True
        self.preview_zoom_out=new
        if new<=1.: self.preview_pan=(0.,0.)
        self.sync_zoom_controls()
        self.status.setText('Preview zoomed out ×%.1f: the dashed frame is what the video shows. '
                            'Ctrl + mouse wheel to zoom back in.'%new if new>1 else 'Preview back to the camera\'s view.')
        self.refresh()
        return True

    def reset_preview_view(self):
        """Back to what the video shows (exp.122)."""
        self.preview_zoom_out=1.; self.preview_pan=(0.,0.)
        self.sync_zoom_controls()
        self.status.setText('Preview back to the camera\'s view.')
        self.refresh()

    def sync_zoom_controls(self):
        zoomed=self.zoomed_out()
        for b in ('preview_frame_toggle','preview_reset_view'):
            if hasattr(self,b): getattr(self,b).setVisible(zoomed)

    def camera_frame_rect(self,W,H):
        """Zoomed out: where the video's frame is on the preview (frame pixels)."""
        z=getattr(self,'preview_zoom_out',1.)
        px,py=getattr(self,'preview_pan',(0.,0.))
        return (W/2-W/z/2-px*W,H/2-H/z/2-py*H,W/z,H/z)

    def board_wheel(self,steps,x,y):
        k=self.board_pick(x,y)
        if k is None: k=self.scene_index
        self.pin_board()
        b=self.scenes[k]['board']
        b['w']=max(.05,min(20.,b['w']*(1.12**steps)))
        self._base_cache=OrderedDict()
        self.fill_scenes(); self.show_board(); self.note_change()
        self.status.setText(f'Scene {k+1}: frame size {b["w"]*100:.0f}% of a normal scene. '
                            'Smaller frame = the camera zooms in more.')

    def preview_double(self,x,y):
        if self.board_mode(): return self.board_double(x,y)
        item=self.overlay_at(x,y)
        if item is not None: self.edit_overlay(item['id'])

    def board_double(self,x,y):
        k=self.board_pick(x,y)
        if k is None: return
        self.board_select(k)
        self.preview_scope.setCurrentIndex(1)

    def scene_base(self,k,width,height,fraction=1.,camera=None):
        """What the camera sees of earlier scenes while scene k is drawn (None: nothing)."""
        import board
        if not self.drawn_over(k): return None
        world=self.preview_world(width,height)
        view=world.frames[k]
        if camera is not None:
            view=board.sub_view(view,*camera.at(fraction),world.aspect)
        looping=any(it['options'].get('loop') for it in world.items[:k])
        if looping:                # exp.16: the pictures before it move (Loop): no kept copy
            lengths,joins=self.scene_timeline(width,height)
            return world.view(view,width,height,upto=k,clock=board.clock(lengths,joins,'scene',k,fraction))
        key=(k,width,height,view,tuple(it['key'] for it in world.items[:k]))
        cache=self.__dict__.setdefault('_base_cache',OrderedDict())
        if key in cache:
            cache.move_to_end(key); return cache[key]
        base=world.view(view,width,height,upto=k)
        cache[key]=base
        while len(cache)>8: cache.popitem(last=False)
        return base

    @staticmethod
    def stage_parts(options):
        """[(stage key, seconds)] of one element: Draw, Paint, Hold (+ pause), Out."""
        colour=options.get('final_image') is not None
        erase=options.get('erase')
        from frame_render import is_already, timeline_seconds
        if is_already(options):
            # exp.206: Already there: only the time the camera looks at it
            # exp.244 (the user: the timeline broke after an "Already there" element): every
            # part is named, the ones it does not have are 0 s (the timeline reads them all)
            return [('draw',0.),('paint',0.),
                    ('hold',timeline_seconds(None,{k:v for k,v in options.items() if k!='erase'})),
                    ('erase',float(erase['seconds']) if erase else 0.)]
        if (options.get('entrance') or 'draw')!='draw':
            # Comes in with an effect: one Move in clip (then the painting, when only the lines move in).
            import move_in
            from frame_render import move_seconds
            lines=move_in.part_of(options)==move_in.PART_LINES
            return [('move',move_seconds(options)),
                    ('paint',float(options.get('fade_duration',0)) if lines else 0.),
                    ('hold',(float(options.get('hold_duration',0)) if lines else 0.)+float(options.get('pause',0) or 0)),
                    ('erase',float(erase['seconds']) if erase else 0.)]
        return [('draw',float(options.get('duration',0))),
                ('paint',float(options.get('fade_duration',0)) if colour else 0.),
                ('hold',(float(options.get('hold_duration',0)) if colour else 0.)+float(options.get('pause',0) or 0)),
                ('erase',float(erase['seconds']) if erase else 0.)]

    def real_parts(self,k,length,width=960,height=540,last_stroke=True):
        """exp.176 (the user: on the timeline the hand went back before the painting ended):
        element k's parts at their real times. The element also holds the hand's glide in
        (before it draws) and the time it takes to go back; they used to be spread over Draw,
        Paint and Hold by stretching them, so the Paint part ended later than the painting
        really did. Now: Hand (glide in), Draw, Paint, Hold (the glide back is during it)."""
        drawing,options,_,_=self.preview_scene(k,width,height)
        parts=list(self.stage_parts(options))
        try:
            from frame_render import travel_plan
            plan=travel_plan(drawing,options) if (options.get('entrance') or 'draw')=='draw' else None
        except Exception:
            plan=None
        if plan is not None and plan[0]>0 and not float(options.get('pause',0) or 0)>0 \
                and not (options.get('erase') or {}).get('mode'):
            # exp.235 (the user: Hold = the hand going back): Hand (glide in), Draw / Paint up to
            # the hand's last stroke, Hold = the way back; the element ends with it
            lead,hand_end,tail,_,_,hand_start=plan
            d=dict(parts); draw=float(d.get('draw',0) or 0)
            busy=max(.05,float(hand_end)-float(hand_start))
            drawn=max(0.,min(draw,float(hand_end))-float(hand_start))
            out=[('glide',float(lead))]
            if 'move' in d: out.append(('move',float(d['move'])))
            out+=[('draw',drawn),('paint',max(0.,busy-drawn)),('hold',max(0.,float(length)-float(lead)-busy)),
                  ('erase',float(d.get('erase',0) or 0))]
            return out
        if plan is not None and plan[0]>0:
            lead=float(plan[0])
            rest=float(length)-lead-sum(v for _,v in parts)
            if rest>=-1e-3:
                parts=[('glide',lead)]+[(key,v+(rest if key=='hold' else 0.)) for key,v in parts]
                # The painting is over at the hand's last stroke (the brush plan ends a little
                # before the end of its time): Paint ends there, the rest is Hold, so the hand
                # goes back exactly when Paint ends.
                d=dict(parts); hand_end=float(plan[1])
                if last_stroke and d.get('paint',0)>0 and d.get('draw',0)<hand_end<d.get('draw',0)+d['paint']:
                    cut=d.get('draw',0)+d['paint']-hand_end
                    parts=[(key,v-cut if key=='paint' else v+cut if key=='hold' else v) for key,v in parts]
                if not any(key=='hold' for key,_ in parts) and rest>1e-3: parts.append(('hold',rest))
                return parts
        whole=sum(v for _,v in parts)
        if whole>0 and abs(whole-length)>1e-3:
            parts=[(key,v*length/whole) for key,v in parts]
        return parts

    def timeline_layout(self,width=960,height=540):
        """When every element plays in the whole video (timeline_model): its own start and
        track, or right after the element before it (exp.104)."""
        # HENRY II (pre-render speed): while one pre-render frame is made nothing can change, and
        # the layout was asked for about 20 times per frame (its key alone took 0.3 ms to build)
        held=getattr(self,'_layout_frame',None)
        if held is not None:
            lay=held.get((width,height))
            if lay is None:
                self._layout_frame=None
                try: lay=self.timeline_layout(width,height)
                finally: self._layout_frame=held
                held[(width,height)]=lay
            return lay
        from timeline_model import layout
        lengths,joins=self.scene_timeline(width,height)
        memo=self.__dict__.setdefault('_memo',{})
        key=('layout',tuple(lengths),tuple(joins),tuple((s.get('start'),s.get('track'),repr((s.get('board') or {}).get('view'))) for s in self.scenes))
        already=self.already_elements(width,height)
        key=key+(getattr(self,'video_end',None),)
        import rest_hands
        rest=any(rest_hands.is_rest_hand(o) and not o.get('off') for o in getattr(self,'overlays',()) or ())
        key=key+(rest,)
        key=key+(repr(sorted(getattr(self,'track_flags',{}).items())),tuple(sorted(self.hidden_elements())),tuple(already),
                 tuple((bool(s.get('art_off')),bool(s.get('hand_off'))) for s in self.scenes))
        if key not in memo:
            lay=layout(lengths,joins,[s.get('start') for s in self.scenes],
                       [s.get('track') or 0 for s in self.scenes],already,
                       getattr(self,'video_end',None) if len(self.scenes)>1 else None)     # exp.230
            if self.hidden_elements() or any(s.get('art_off') or s.get('hand_off') for s in self.scenes):
                lay.sequential=False                             # drawn moment by moment, without them
            import board as _board
            if _board.has_views(self.scenes): lay.sequential=False   # exp.200: the cameras that were set
            if rest: lay.sequential=False        # exp.68: a resting hand goes between the pictures
            memo[key]=lay
        return memo[key]

    def already_elements(self,width=960,height=540):
        """exp.206: [True for each element that is Already there (finished from the start)]."""
        from frame_render import is_already
        flags=[]
        for k in range(len(self.scenes)):
            try: flags.append(is_already(self.preview_scene(k,width,height)[1]))
            except Exception: flags.append(False)
        return flags

    def timeline_items(self,width=960,height=540):
        """(items, moves) for the timeline: [(k, label, start, seconds, track, parts)], [(k, label, start, seconds)]."""
        lay=self.timeline_layout(width,height)
        items=[]
        for it in lay.items:
            parts=self.display_parts(it.k,self.real_parts(it.k,it.length,width,height),width,height)
            items.append((it.k,f'{it.k+1} · {self.scene_label(it.k)}',it.start,it.length,it.track,parts))
        moves=[(m.k,self.scenes[m.k]['transition'],m.start,m.length) for m in lay.moves]
        return items,moves

    def edit_camera_move(self,k):
        """exp.111: a camera move clicked on the timeline: how it moves and for how long; the
        Board places where the camera goes."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QDoubleSpinBox, QPushButton
        from scenes import TRANSITIONS
        if not 0<=k<len(self.scenes): return
        scene=self.scenes[k]
        last=k==len(self.scenes)-1
        dialog=QDialog(self); dialog.setWindowTitle('Camera')
        form=QFormLayout(dialog)
        goes=QWidget(); gl=QHBoxLayout(goes); gl.setContentsMargins(0,0,0,0)
        gl.addWidget(QLabel(f'Element {k+2}' if not last else 'Everything'),1)
        place=QPushButton('Board…'); place.setObjectName('subtle')
        place.setToolTip('Change where it is: the Board shows all the pages from above.')
        gl.addWidget(place)
        form.addRow(help_label('Goes to','Every element has its own place. After this element, the camera '
                               'travels to the next one. To change where that is, open the Board and move its frame.'),goes)
        kind=QComboBox(); kind.addItems(list(TRANSITIONS)); kind.setCurrentText(scene['transition'])
        form.addRow(help_label('Move','How the camera gets there: a camera move, a pan, a zoom, a fade, a cut. '
                               'Same page: it does not move.'),kind)
        secs=QDoubleSpinBox(); secs.setRange(.2,6); secs.setSingleStep(.1); secs.setDecimals(1)
        secs.setSuffix(' s'); secs.setValue(float(scene['transition_seconds']))
        form.addRow(help_label('Time','How long the trip takes. Longer = slower.'),secs)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        wants_board={'on':False}
        place.clicked.connect(lambda: (wants_board.update(on=True),dialog.accept()))
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        self.set_camera_move(k,kind.currentText(),secs.value())
        if wants_board['on']:
            target=min(k+1,len(self.scenes)-1)
            if target!=self.scene_index: self.select_scene(target)
            self.preview_scope.setCurrentIndex(2)

    def set_camera_move(self,k,kind,seconds):
        """The camera move after element k (one undo step)."""
        scene=self.scenes[k]
        if (scene['transition'],float(scene['transition_seconds']))==(kind,float(seconds)): return
        self.record_structure('camera move')
        scene['transition']=kind; scene['transition_seconds']=float(seconds)
        if k==self.scene_index:
            for widget,value in ((self.scene_transition,kind),(self.scene_transition_time,float(seconds))):
                widget.blockSignals(True)
                if widget is self.scene_transition: widget.setCurrentText(value)
                else: widget.setValue(value)
                widget.blockSignals(False)
        self.project_changes.mark_changed()
        self._base_cache=OrderedDict()
        self.fill_scenes(); self.refresh()
        self.status.setText(f'Camera after element {k+1}: {kind}, {float(seconds):.1f} s.')

    def restore_original_look(self):
        """exp.111: one button puts the picture back as it came in: size, position, blend,
        opacity, ink on the page, colour and light (one undo step)."""
        import picture_look
        changes=[(self.picture_x,0.),(self.picture_y,0.),(self.artwork_size,100.),(self.artwork_opacity,100.)]
        for widget,value in changes:
            widget.setValue(value)
        self.blend_mode.setCurrentText('Normal')
        for key,widget in getattr(self,'look_widgets',{}).items():
            value=picture_look.DEFAULTS.get(key)
            if value is None: continue
            if hasattr(widget,'setChecked') and isinstance(value,bool): widget.setChecked(value)
            elif hasattr(widget,'setValue'): widget.setValue(float(value))
        self.commit_history()
        self.status.setText('Picture restored to the original (Ctrl+Z brings your changes back).')

    def place_element(self,k,start,track):
        """Whole video: element k dragged to its own start and track (one undo step)."""
        if not 0<=k<len(self.scenes): return
        self.record_structure('move in time')
        scene=self.scenes[k]
        scene['start']=round(max(0.,float(start)),2); scene['track']=max(0,int(track))
        self.project_changes.mark_changed()
        self.prune_hand_links()                      # exp.245
        self.status.setText(f'Element {k+1} starts at {scene["start"]:.1f} s on Track {scene["track"]+1}. '
                            'Right-click it on the timeline to put it back after the element before it.')
        self.fill_scenes(); self.refresh()

    def has_drawing_hand(self,k):
        """exp.245: element k is drawn by a hand that travels (not Already there, not a Move in
        effect, its hand not switched off)."""
        try:
            if self.scenes[k].get('hand_off'): return False
            from frame_render import hand_window
            drawing,options,_,_=self.preview_scene(k,960,540)
            return bool(options.get('hand_travel')) and hand_window(drawing,options) is not None
        except Exception:
            return False

    def prune_hand_links(self):
        """exp.245 (the user: the Hand out of element 4 disappeared after adding element 5, an
        Already there picture): a hand that "goes straight on to the next hand" has nowhere to
        go when the next element on its page has no hand; it goes back to its corner again.
        Returns the elements whose link was dropped."""
        linked={k for k,s in enumerate(self.scenes) if s.get('hand_link')}
        if not linked: return []
        dropped=[]
        try:
            items=sorted(self.timeline_layout().items,key=lambda it:(it.start,it.k))
            frames=self.board_frames(); hidden=set(self.hidden_elements())
            for i,it in enumerate(items):
                if it.k not in linked: continue
                nxt=next((o for o in items[i+1:] if o.k not in hidden and o.start>=it.start
                          and tuple(frames[o.k])==tuple(frames[it.k])),None)
                if nxt is not None and not self.has_drawing_hand(nxt.k):
                    self.scenes[it.k].pop('hand_link',None); self.scenes[it.k].pop('_snap_to',None)
                    dropped.append(it.k)
        except Exception as exc:
            import applog; applog.error('Linked hands without a next hand',exc)
        if dropped:
            import applog; applog.info('Hand link dropped (no hand next): %s',dropped)
            self._scene_cache={}; self.__dict__.pop('_memo',None); self.__dict__.pop('_elements_memo',None)
        return dropped

    def snap_hands(self,k,j):
        """exp.211 (the user, like Filmora's green line): element k was let go right where
        element j's hand finishes drawing: j's hand goes straight on to k (linked). Moved away
        from there, a link made this way is undone."""
        changed=False
        for other,scene in enumerate(self.scenes):
            if scene.get('hand_link')=='snap' and other!=j and scene.get('_snap_to')==k:
                scene.pop('hand_link',None); scene.pop('_snap_to',None); changed=True
        if 0<=j<len(self.scenes) and j!=k and not self.scenes[j].get('hand_link') and self.has_drawing_hand(k):
            self.scenes[j]['hand_link']='snap'; self.scenes[j]['_snap_to']=k; changed=True
            self.status.setText(f'Element {k+1} follows on from element {j+1}: the hand goes straight from '
                                f'its last line to this one (linked). Double-click the Hand bar to change it.')
        if changed:
            self.project_changes.mark_changed()
            self._scene_cache={}; self.__dict__.setdefault('_memo',{}).clear()
            self.fill_scenes(); self.refresh()

    def toggle_track(self,track,which):
        """A track's mute (its pencil / brush sounds) or hide (not in the video) button."""
        flags=self.__dict__.setdefault('track_flags',{})
        key={'mute':'muted','hide':'hidden'}[which]
        entry=flags.setdefault(int(track),{})
        entry[key]=not entry.get(key,False)
        self.project_changes.mark_changed()
        word={'muted':('muted','sounds on'),'hidden':('hidden from the video','shown')}[key]
        self.status.setText(f'Track {track+1} {word[0] if entry[key] else word[1]}.')
        self.__dict__.setdefault('_memo',{}).clear()
        self.refresh()

    def track_flag(self,scene,key):
        """Hidden / muted: by its track, or the element on its own (exp.106)."""
        return bool(scene.get(key)) or \
            (getattr(self,'track_flags',{}) or {}).get(scene.get('track') or 0,{}).get(key,False)

    # exp.208 (the user, like Filmora): Ctrl+B cuts the chosen clip at the playhead, E switches
    # the chosen clip off (a camera clip does nothing, a picture or text is not seen) and on.
    def typing_now(self):
        from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox
        return isinstance(QApplication.focusWidget(),(QLineEdit,QPlainTextEdit,QTextEdit,QAbstractSpinBox))

    def cut_at_playhead(self):
        """exp.209 (the user): Ctrl+B cuts the chosen piece of the Background row at the playhead
        (for now only the Background row)."""
        if self.typing_now() or not self.drawing: return
        import background_track
        tl=self.stage_timeline
        if getattr(tl,'selected_bg',None) is None:
            self.status.setText('Ctrl+B: click a piece of the Background row first, then Ctrl+B cuts it at the playhead.')
            return
        t=self.video_seconds()
        pieces=background_track.normalise(getattr(self,'background_pieces',[]) or [])
        after=background_track.split(pieces,t)
        if len(after)==len(pieces or [0]):
            self.status.setText('Ctrl+B: the playhead is on a cut already (or too close to one).'); return
        self.change_background_pieces(lambda p: background_track.split(p,t),'cut background')
        tl.selected_bg=background_track.index_at(self.background_pieces,t)
        tl.update()
        self.status.setText(f'Background cut at {t:.2f} s. Right-click a piece to change its background; E hides it.')

    def switch_selected(self):
        """exp.209 (the user, like Filmora): E switches the chosen thing off and on: a hand bar
        (that element's hand is not seen), a background piece (transparent), a text or picture,
        a camera clip (it does nothing), or else the chosen element's picture (its hand still
        writes it, unseen)."""
        if self.typing_now() or not self.drawing: return
        tl=self.stage_timeline
        hand_k=getattr(tl,'selected_hand',None)
        if hand_k is not None and 0<=hand_k<len(self.scenes):
            return self.switch_scene_flag(hand_k,'hand_off','The hand of element {k}')
        if getattr(tl,'selected_bg',None) is not None:
            import background_track
            pieces=background_track.normalise(getattr(self,'background_pieces',[]) or [])
            i=max(0,tl.selected_bg)
            hidden=bool(pieces[i].get('hidden')) if pieces and i<len(pieces) else False
            self.change_background_pieces(lambda p: background_track.set_hidden(p,i,not hidden),'hide background')
            tl.selected_bg=i if self.background_pieces else -1; tl.update()
            self.status.setText('Background piece '+('shown again.' if hidden else 'hidden (transparent). E shows it again.'))
            return
        item=self.find_overlay(self.selected_overlay) if self.selected_overlay else None
        if item is not None:
            self.record_structure('switch clip')
            item['off']=not item.get('off')
            if not item['off']: item.pop('off')
            self.project_changes.mark_changed()
            self.status.setText(f'{item.get("name") or "Clip"}: '+('switched off (E switches it on again).' if item.get('off') else 'on.'))
            self.sync_titles_timeline(); self.refresh(); return
        clip=self.find_camera(self.selected_camera) if getattr(self,'selected_camera',None) else None
        if clip is not None:
            self.record_structure('switch camera')
            clip['off']=not clip.get('off')
            if not clip['off']: clip.pop('off')
            self.project_changes.mark_changed()
            self.status.setText(f'{clip.get("kind")} camera: '+('switched off (E switches it on again).' if clip.get('off') else 'on.'))
            self.sync_camera_timeline(); self.refresh(); return
        if len(self.scenes)>1:
            self.switch_scene_flag(self.scene_index,'art_off','The picture of element {k}')

    def switch_scene_flag(self,k,key,what):
        if self.scenes[k].get('camera_step') and key in ('art_off','hand_off'):
            self.status.setText(f'Element {k+1} is a camera position: it has no picture or hand.')   # exp.55
            return
        self.record_structure('switch '+key)
        scene=self.scenes[k]
        scene[key]=not scene.get(key)
        if not scene[key]: scene.pop(key)
        self.project_changes.mark_changed()
        self._scene_cache={}; self.__dict__.setdefault('_memo',{}).clear()
        name=what.format(k=k+1)
        if key=='art_off':
            self.status.setText(name+(' is switched off: its hand still draws it, unseen. E shows it again.'
                                      if scene.get(key) else ' is shown again.'))
        else:
            self.status.setText(name+(' is switched off. E shows it again.' if scene.get(key) else ' is shown again.'))
        self.fill_scenes(); self.refresh()

    def toggle_element_flag(self,k,which):
        if not 0<=k<len(self.scenes): return
        key={'mute':'muted','hide':'hidden'}[which]
        scene=self.scenes[k]
        scene[key]=not scene.get(key,False)
        if not scene[key]: scene.pop(key,None)
        self.project_changes.mark_changed()
        word={'muted':('muted','sounds on'),'hidden':('hidden from the video','shown')}[key]
        self.status.setText(f'Element {k+1} {word[0] if scene.get(key) else word[1]}.')
        self.__dict__.setdefault('_memo',{}).clear()
        self.refresh()

    def hidden_elements(self):
        """Elements on hidden tracks (not drawn in the whole video or the export)."""
        flags=getattr(self,'track_flags',{}) or {}
        hidden={t for t,f in flags.items() if f.get('hidden')}
        return {k for k,s in enumerate(self.scenes) if (s.get('track') or 0) in hidden or s.get('hidden')}

    def reset_element_time(self,k):
        if not 0<=k<len(self.scenes): return
        self.record_structure('move in time')
        self.scenes[k].pop('start',None); self.scenes[k].pop('track',None)
        self.project_changes.mark_changed()
        self.status.setText(f'Element {k+1} starts right after the element before it again, on Track 1.')
        self.fill_scenes(); self.refresh()

    def whole_segments(self,width=960,height=540):
        """The whole video for the timeline: elements (with their parts) and camera moves."""
        lengths,joins=self.scene_timeline(width,height)
        segments=[]
        for n,(length,join) in enumerate(zip(lengths,joins)):
            parts=self.display_parts(n,self.real_parts(n,length,width,height),width,height)   # exp.176/245/249
            segments.append((f'{n+1} · {self.scene_label(n)}',length,'scene',parts))
            if join>0: segments.append((self.scenes[n]['transition'],join,'join',()))
        return segments,lengths,joins

    def display_parts(self,k,parts,width=960,height=540):
        """The parts of element k as its bar on the whole-video timeline shows them:
        exp.245: an Already there element's time on screen is 'still' (not gold like Hand out);
        exp.249 (the user: Hand in / Hand out are on the Hand row already): when the last part
        is only the hand going back it is 'back', and like the way in ('glide') it is not drawn
        in the element's bar. The times do not change."""
        try:
            from frame_render import is_already
            drawing,opts,_,_=self.preview_scene(k,width,height)
            if is_already(opts):
                return [('still' if key=='hold' else key,v) for key,v in parts]
            if parts and parts[0][0]=='glide' and not float(opts.get('pause',0) or 0)>0 \
                    and not (opts.get('erase') or {}).get('mode'):
                tail=[i for i,(key,v) in enumerate(parts) if v>0][-1:]
                if tail and parts[tail[0]][0]=='hold':
                    return [('back' if i==tail[0] else key,v) for i,(key,v) in enumerate(parts)]
        except Exception as exc:
            import applog; applog.error('Element parts on the timeline',exc)
        return list(parts)

    def show_whole_timeline(self,segments,lengths,joins,options):
        """Whole video on the timeline; the edited element keeps its edges, pictures and audio."""
        tl=self.stage_timeline
        items,moves=self.timeline_items()
        tl.set_scenes(segments,current=self.scene_index,items=items,moves=moves,
                      flags=getattr(self,'track_flags',{}),
                      element_flags={k:{key:True for key in ('hidden','muted','art_off','hand_off') if s.get(key)
                                        and not (s.get('camera_step') and key in ('art_off','hand_off'))}   # exp.55
                                     for k,s in enumerate(self.scenes) if s.get('hidden') or s.get('muted')
                                     or ((s.get('art_off') or s.get('hand_off')) and not s.get('camera_step'))})
        self.sync_titles_timeline(force=True)
        tl.cam_marks=self.element_camera_marks(items)
        tl.set_audio(self.timeline_audio())
        tl.editable={'draw','paint','hold','erase'} if self.duration.isEnabled() else {'paint','hold','erase'}
        length=lengths[self.scene_index]
        mine=dict(self.real_parts(self.scene_index,length,last_stroke=False))   # the settings' own times
        tl.lead=mine.pop('glide',0.)          # exp.176: the hand's glide in, before Draw
        tl.hold_extra=max(0.,mine.get('hold',0.)-dict(self.stage_parts(options)).get('hold',0.))
        moving='move' in mine
        tl.update_state(mine['move' if moving else 'draw'],mine['paint'],mine['hold'],self.position,mine['erase'],
                        first='Move in' if moving else 'Draw')

    def element_start(self,k=None):
        """Whole video: the second where element k starts."""
        k=self.scene_index if k is None else k
        return self.timeline_layout().items[k].start

    def timeline_element_clicked(self,k):
        """Whole video: a click on another element's block works on that element (the
        playhead stays where it was clicked)."""
        position=self.position
        self.select_scene(k)
        if self.all_scenes():
            self.position=position
            self.slider.blockSignals(True); self.slider.setValue(round(position*1000)); self.slider.blockSignals(False)
            self.refresh()

    def scene_timeline(self,width=960,height=540):
        """Lengths of all scenes and the moves between them (seconds)."""
        from scenes import transition_seconds
        memo=self.__dict__.setdefault('_memo',{})
        key=('timeline',width,height,self._view_token(),
             tuple((s['transition'],s['transition_seconds']) for s in self.scenes))
        if key in memo: return memo[key]
        lengths=[]
        for k in range(len(self.scenes)):
            self.loading_step(f'Preparing element {k+1} of {len(self.scenes)}: {self.scene_label(k)}',
                              (k,len(self.scenes)))           # exp.188: the opening card
            lengths.append(self.preview_scene(k,width,height)[2])
        last=len(self.scenes)-1
        joins=[transition_seconds(s['transition'],s['transition_seconds'],k==last) for k,s in enumerate(self.scenes)]
        memo[key]=(lengths,joins)
        return lengths,joins

    def zoomed_out(self):
        return getattr(self,'preview_zoom_out',1.)>1. and self.all_scenes()

    def all_scenes_frame(self,width,height,fraction=None):
        """Preview frame of the whole video at the playhead (or at `fraction`): the camera
        over the board, as in the export."""
        import board
        lengths,joins=self.scene_timeline(width,height)
        lay=self.timeline_layout(width,height)
        import board as _board
        if not lay.sequential or self.zoomed_out() or _board.has_views(self.scenes):   # exp.200
            from timeline_model import state_at
            at=(self.position if fraction is None else fraction)*lay.total
            state=state_at(lay,at)
            k=state.current if state.kind=='page' else state.move
            zoom=self.zoomed_out()
            return self.timeline_frame(state,width,height,at,
                                       view_scale=self.preview_zoom_out if zoom else 1.,
                                       view_pan=getattr(self,'preview_pan',(0.,0.)) if zoom else (0.,0.)),k,lengths,joins
        total=sum(lengths)+sum(joins)
        where,k,f=board.locate(lengths,joins,(self.position if fraction is None else fraction)*total)
        return self.whole_frame_at(where,k,f,width,height),k,lengths,joins

    def timeline_elements(self,width,height):
        """The elements as timeline_render takes them (exp.193: also for the Board playing)."""
        # exp.233 (audit C4): the same elements every frame until something changes; the hand
        # joins (link, hand-over, flow) were worked out again for every frame
        made=[self.preview_scene(k,width,height) for k in range(len(self.scenes))]
        import camera_clips as _cc
        try:
            sig=(width,height,tuple((id(m[0]),id(m[1]),id(m[3]),m[2]) for m in made),
                 repr(self.hand_video(None)),repr([dict(c) for c in self.live_clips()]),
                 tuple((s.get('art_off'),s.get('hand_off'),s.get('hand_link'),s.get('hand_flow'),repr(s.get('hand_end')),repr(s.get('hand_start')),s.get('hand_begin'),s.get('_motion_cut'),
                        s.get('transition'),s.get('transition_seconds'),s.get('uid')) for s in self.scenes),
                 repr([self.eraser_tool(j) for j in range(len(self.scenes))]),repr(self.board_frames()),tuple(sorted(self.hidden_elements())),
                 tuple((it.k,it.start,it.length) for it in self.timeline_layout().items),self.timeline_layout().total,
                 repr([self.hand_video(k).get('hand_video_start') for k in range(len(self.scenes))]))
        except Exception:
            sig=None
        kept=self.__dict__.get('_elements_memo')
        if sig is not None and kept is not None and kept[0]==sig:
            return [dict(e,options=dict(e['options'])) for e in kept[1]]
        elements=self._timeline_elements(width,height,made)
        if sig is not None:
            self._elements_memo=(sig,[dict(e,options=dict(e['options'])) for e in elements],made)   # keeps `made` alive
        return elements

    def _timeline_elements(self,width,height,made):
        elements=[]
        for k in range(len(self.scenes)):
            # exp.169: its own length in `length` (it was `seconds`, which replaced the moment
            # shown: the texts were drawn as at the last element's length, the first one too
            # early and the later ones never).
            drawing,options,length,camera=made[k]
            camera=self.video_camera(k,camera,length)            # exp.119: the camera clips
            options=dict(options,**self.hand_video(k))           # exp.147: the Hand row
            if self.scenes[k].get('art_off'): options['art_off']=True     # exp.209: E, the picture off
            fixed=[c for c in self.live_clips() if c.get('hand_fixed')]
            if fixed: options['_fixed_hand_clips']=tuple(dict(c) for c in fixed)   # exp.222
            if self.scenes[k].get('hand_off'): options['hand_off']=True   # E on its Hand bar
            tool=self.eraser_tool(k)
            if tool is not None: options['eraser_tool']=tool     # exp.72: element k's own (or the video's)
            elements.append(dict(drawing=drawing,options=options,camera=camera,uid=self.scenes[k].get('uid'),
                                 transition=self.scenes[k]['transition'],
                                 move_seconds=self.scenes[k]['transition_seconds']))
        try:
            import scenes as _scenes
            items=self.timeline_layout().items
            if any(s.get('hand_link') or (s.get('hand_flow')=='free' and s.get('hand_end')) or s.get('_motion_cut') is not None
                   for s in self.scenes):
                # exp.210: a hand linked from the element before comes from where that one finished
                _scenes.link_hands(items,elements,self.board_frames(),self.hidden_elements())
            _scenes.hand_handover(items,elements,self.hidden_elements())   # exp.212: no jump in size
            if any(s.get('hand_flow') for s in self.scenes):
                _scenes.flow_hands(items,elements,self.board_frames(),self.hidden_elements())   # exp.218
        except Exception as exc:
            import applog; applog.error('Linked hands',exc)
        return elements

    def eraser_tool(self,k=None):
        """exp.196: the Eraser hand as render options take it (exp.72: element k's own, else the
        video's). Changing it (e.g. its size) remakes only the frames with an eraser."""
        if not hasattr(self,'eraser_hand'): return None
        return dict(kind=self.hand_value('eraser_hand',k),path=getattr(self,'eraser_hand_path',None),
                    size=float(self.hand_value('eraser_hand_size',k))/100.,left=bool(self.hand_value('left_handed',k)),
                    on=self.hand_value('eraser_hand_on',k) is not False)

    def eraser_changed(self):
        """exp.196: the Eraser hand changed: once the slider / box stops (not every step)."""
        if not hasattr(self,'_eraser_timer'):
            self._eraser_timer=QTimer(self); self._eraser_timer.setSingleShot(True)
            self._eraser_timer.timeout.connect(self._eraser_apply)
        self._eraser_timer.start(250)

    def _eraser_apply(self):
        if getattr(self,'_restoring',False) or not self.drawing: return
        self.project_changes.mark_changed()
        self.show_hand_pictures()
        self.refresh()

    def board_moment(self,world,view,W,H):
        """exp.193 (the user: on the Board, see the animation of the whole thing): the whole
        video at the playhead seen from above (every page), and where the camera is. None at
        the very start or the very end (the finished board is shown then)."""
        if len(self.scenes)<2 or not (self.playing or 0.<self.position<1.): return None
        import timeline_render
        from timeline_model import state_at
        aspect=self.board_aspect()
        width,height=960,round(960*aspect)
        lay=self.timeline_layout(width,height)
        seconds=self.position*lay.total
        state=state_at(lay,seconds)
        elements=self.timeline_elements(width,height)
        hidden=self.hidden_elements()
        if hidden:
            from dataclasses import replace
            active=[(k,f) for k,f in state.active if k not in hidden]
            state=replace(state,active=active,finished=[k for k in state.finished if k not in hidden],
                          top=active[-1][0] if active else -1)
        titles=[o for o in self.visible_titles() if o.get('kind')=='eraser']     # the erasers work here too
        import eraser_clips
        erasers=eraser_clips.at(titles,elements,seconds)
        camera=timeline_render.view_of(world,lay,state,elements)
        place=world.place((camera[0],camera[1],camera[2]),view,W,H)
        # exp.194 (the user: the hand was gigantic on the Board): the hands are the size they
        # are in the video, seen from above (as big as the camera's frame makes them)
        f=max(.02,min(1.,place[2]/max(1.,W)))
        for el in elements:
            o=dict(el['options'])
            o['hand_scale']=float(o.get('hand_scale',.18))*f
            if o.get('move_hand_size') is not None: o['move_hand_size']=float(o['move_hand_size'])*f
            o['_hand_zoom']=f
            el['options']=o
        image=timeline_render._page(world,lay,state,elements,view,W,H,None,seconds,
                                    lambda st,plain=False: view,erasers,eraser_clips.glides(titles,elements,seconds))
        return image,place

    def timeline_frame(self,state,width,height,seconds=None,view_scale=1.,view_pan=(0.,0.),titles=None):
        """Whole video with elements on tracks: one moment (timeline_render); texts under an
        element of a higher track are drawn in it (the others: on the screen, titles_layer)."""
        import timeline_render
        world=self.preview_world(width,height)
        elements=self.timeline_elements(width,height)
        hidden=self.hidden_elements()
        if hidden:
            from dataclasses import replace
            active=[(k,f) for k,f in state.active if k not in hidden]
            state=replace(state,active=active,finished=[k for k in state.finished if k not in hidden],
                          top=active[-1][0] if active else -1)
        under=self.titles_split(seconds)[1] if seconds is not None and view_scale<=1. else []
        if titles is not None: under=titles          # exp.70: the caller's (e.g. stickers without hands)
        return timeline_render.compose(world,self.timeline_layout(width,height),state,elements,width,height,
                                       titles=under,seconds=seconds,view_scale=view_scale,view_pan=view_pan)

    def whole_frame_at(self,where,k,f,width,height):
        """Whole video: element k at its own fraction f, or the move after element k."""
        import board
        from scenes import transition_frame
        if where=='scene':
            drawing,options,seconds,camera=self.preview_scene(k,width,height)
            camera=self.video_camera(k,camera,seconds)          # exp.119: the camera clips
            from artwork_compositor import composite_element
            under=self.scene_base(k,width,height,f,camera)
            return composite_element(under,drawing,f,dict(options,**self.hand_video(k)),camera)
        world=self.preview_world(width,height)
        if self.preview_scene(k,width,height)[1].get('layers')=='hand':
            from PySide6.QtGui import QImage
            blank=QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied); blank.fill(0)
            return blank
        kind=self.scenes[k]['transition']
        last=k==len(self.scenes)-1
        lengths,joins=self.scene_timeline(width,height)
        clock=board.clock(lengths,joins,'join',k,f)          # exp.16: Loop animations
        if kind in board.SCREEN_KINDS and not last:
            a=world.view(world.frames[k],width,height,upto=k+1,clock=clock)
            b=world.view(world.frames[k+1],width,height,upto=k+1,clock=clock)
            return transition_frame(a,b,kind,f)
        def cam(j):
            if not 0<=j<len(self.scenes): return None
            _,_,seconds,camera=self.preview_scene(j,width,height)
            return self.video_camera(j,camera,seconds)
        view=board.join_view(world.frames,k,kind,f,world.aspect,self.scenes[k]['transition_seconds'],
                             leaving=cam(k),arriving=cam(k+1))
        return world.view(view,width,height,upto=k+1,clock=clock)

    def open_batch_export(self):
        from batch_export import BatchExportDialog
        if self.worker and self.worker.isRunning():
            notify(self,'Please wait for the current export to finish.','warning'); return
        BatchExportDialog(self,self.settings_state(),self.hand,
                          play_finished_sound if self.export_done_sound.isChecked() else None).exec()

    # ------------------------------------------------------------ AI images
    def open_create_image(self,task=None):
        from create_image_dialog import CreateImageDialog
        import ai_engine
        if self.ai_engine is None:
            self.ai_engine=ai_engine.Engine()
        current=self.image_path if self.is_image_artwork() else None
        dialog=CreateImageDialog(self,current,self.use_ai_result,self.ai_engine,task=task)
        dialog.exec()

    def use_ai_result(self,kind,path,original=None,as_element=False,placement=None,same_spot=False):
        """Line art: trace it over `original`; image: import it as the image source."""
        return self.request_artwork(path,kind=kind,original=original,
                                    placement='add' if as_element else placement,same_spot=same_spot,whole_preview=as_element)

    def use_own_line_drawing(self):
        """Trace a line drawing you already have (black lines on white) over the image."""
        if not self.image_path:
            notify(self,'Line drawing: import the colour image first.'); return
        name,_=QFileDialog.getOpenFileName(self,'Choose the line drawing of this image','',
                                           'Images (*.png *.jpg *.jpeg *.webp *.bmp)')
        if name:
            self.build_image(self.image_path,line_guide=name)

    def rebuild_image(self):
        metadata=getattr(self.drawing,'artwork_assets',None)
        if metadata:
            from artwork_assets import materialize_assets
            self.image_path,self.image_guide=materialize_assets(metadata)
        if self.image_path and Path(self.image_path).is_file():
            if self.image_guide and not Path(self.image_guide).is_file():
                QMessageBox.information(self,'Drawing guide unavailable',
                    'The saved drawing and colors still work. Reattach the original guide before rebuilding.')
                return
            self.build_image(self.image_path)
        else:
            QMessageBox.information(self,'Source unavailable',
                'The embedded drawing and colors still work. Reattach the source image to rebuild.')

    def image_stage(self,message,percent,indeterminate):
        self.analysis_stage=message
        if self.busy:
            self.canvas.set_busy('Preparing your drawing',None if indeterminate else int(percent),message+'…')
        if indeterminate:
            self.progress.setRange(0,0)
        else:
            self.progress.setRange(0,100)
            self.progress.setValue(percent)
        self.update_analysis_elapsed()

    def update_analysis_elapsed(self):
        elapsed=max(0,time.perf_counter()-self.analysis_started)
        if self.builder and self.builder.isRunning():
            self.status.setText(f'{self.analysis_stage}… {elapsed:.0f}s elapsed')
        elif self.analysis_stage:
            self.status.setText(self.analysis_stage)

    def build_image(self,path,line_guide=None,intake=None):
        if self.builder and self.builder.isRunning(): return
        self.playing=False
        if intake is None:
            if path!=self.image_path or line_guide is not None:
                self.image_guide=line_guide
            self.image_path=path
        self.builder=ImageBuilder(path,self.image_detail.currentText().lower(),
                                  self.brush_width.value(),self.stroke_spacing.value(),
                                  clean_faint=self.clean_faint.isChecked(),
                                  style=('clean','detailed')[self.image_style.currentIndex()],
                                  animation=('artist','standard')[self.image_animation_style.currentIndex()],
                                  paint_method=self.image_paint_method(),
                                  line_guide=line_guide if intake is not None else self.image_guide)
        self.builder._artwork_request=intake
        if intake is None:
            from artwork_assets import capture_assets
            self.builder._source_assets=capture_assets(path,self.image_guide)
        self.builder.ready.connect(self.image_ready)
        self.builder.failed.connect(self.image_failed)
        self.builder.stage.connect(self.image_stage)
        self.builder.finished.connect(self.image_finished)
        self.analysis_started=time.perf_counter()
        self.analysis_stage='Preparing line art'
        self.progress.setRange(0,100); self.progress.setValue(0)
        self.source_type.setEnabled(False)
        self.import_button.setEnabled(False)
        self.import_image_button.setEnabled(False)
        self.rebuild_button.setEnabled(False)
        self.export.setEnabled(False)
        self.quick_export.setEnabled(False)
        self.update_analysis_elapsed()
        self.analysis_timer.start()
        self.set_busy('Preparing your drawing',0,'Reading the image…')
        self.builder.start()

    def export_svg(self,folder=None):
        """Save the current image drawing as an editable SVG + matching PNG."""
        if not self.image_result or not self.drawing or getattr(self.drawing,'source_kind',None)!='image':
            notify(self,'Export SVG: import an image first.'); return None
        if folder is None:
            folder=QFileDialog.getExistingDirectory(self,'Choose a folder for the SVG and its colour PNG')
            if not folder: return None
        from svg_export import export_drawing
        from adaptive_hand import pil_image
        stem=Path(self.image_result.filename).stem+'_drawing'
        try:
            svg,png=export_drawing([(s.name,s.points,s.color,s.width) for s in self.drawing.strokes],
                                   pil_image(self.image_result.image),folder,stem)
        except Exception as exc:
            QMessageBox.warning(self,'Export SVG',str(exc)); return None
        self.status.setText(f'Saved {svg.name} and {png.name} in {svg.parent}. '
                            'Edit the SVG in Inkscape, then import it with SVG source + '
                            'Load matching colored PNG.')
        self.status.setWordWrap(True)
        return svg,png
    def image_failed(self,error):
        if (getattr(self.builder,'_artwork_request',None) or {}).get('cancelled'):
            return
        self.status.setText('Image analysis failed: '+str(error)[:140])
        QMessageBox.warning(self,'Image reconstruction',error)

    def image_ready(self,result):
        ctx=getattr(self.builder,'_artwork_request',None)
        if ctx is not None and ctx.get('source_edit'):
            self.accept_drawing_source(result,ctx)
            return
        if ctx is not None:
            self._accept_artwork_result(result,ctx)
            return
        if getattr(self.builder,'_source_assets',None):
            result.drawing.artwork_assets=self.builder._source_assets
            if hasattr(result.drawing,'source_frame'):
                result.drawing.artwork_assets['frame']=result.drawing.source_frame
        self.image_result=result
        self.update_project_title(result.filename)
        self.set_drawing(result.drawing)
        self.color_note.setText(result.filename+' • original colors; adaptive brush reveal')

    def image_finished(self):
        ctx=getattr(self.builder,'_artwork_request',None)
        self._pending_artwork=None
        self.analysis_timer.stop()
        self.clear_busy()
        self.source_type.setEnabled(True)
        self.import_button.setEnabled(True)
        self.import_image_button.setEnabled(True)
        self.rebuild_button.setEnabled(True)
        self.export.setEnabled(self.drawing is not None and not (self.worker and self.worker.isRunning()))
        self.quick_export.setEnabled(self.drawing is not None and not (self.worker and self.worker.isRunning()))
        self.progress.setRange(0,100)
        if self.builder and self.builder.success:
            self.progress.setValue(100)
            times=self.builder.timings
            self.status.setText(
                f'Line art ready ({"Artist layers" if self.builder.animation=="artist" else "Clean drawing" if self.builder.style=="clean" else "Detailed"}, '
                f'{self.builder.detail.title()} detail, {len(self.drawing.strokes)} strokes): '
                f'lines {times.get("lines",0):.1f}s; brush plan {times.get("brush",0):.1f}s.')
        else:
            self.progress.setValue(0)
            message=self.builder.failed_message if self.builder else 'Unknown problem'
            self.status.setText('Image analysis failed: '+str(message)[:140])
        if ctx is not None and not ctx.get('committed'):
            self.status.setText('Import cancelled or not applied; existing artwork kept.')
        self.analysis_stage=''
    def keep_in_library(self,category,path,kind=None):
        """Copy an imported file into the library (if enabled) and return the path to use.
        A hand is kept as `kind` (Drawing, Eraser, Resting, Move-in) for its row's Library…."""
        import library
        if not library.load_settings().get('keep_imports',True):
            return path
        try:
            return str(library.Library().add(category,path,kind=kind).path)
        except Exception as exc:
            import applog; applog.error('Could not keep a library copy',exc)
            self.status.setText('Could not keep a library copy: '+str(exc)[:150])
            return path


    def letter(self):
        try:
            label=self.font_select.currentText().strip()
            if not label or label=='Built-in single-line pen':
                drawing=make_text(self.text.toPlainText())
            else:
                font_path=self.font_select.currentData()
                if not label.startswith('Local: ') or not font_path:
                    font_path=installed_font(label)
                if font_path is None:
                    # Not downloaded yet: get it now (a small file, with its open license).
                    from font_library import download_google_font
                    self.show_busy_now('Getting the font',f'Downloading {label} from Google Fonts…')
                    try:
                        font_path=download_google_font(label)
                    except Exception as exc:
                        QMessageBox.information(self,'Handwriting font',
                            f'"{label}" could not be downloaded ({exc}). Check the internet connection, '
                            'or import a local TTF/OTF file.')
                        return
                    finally:
                        self.clear_busy()
                import text_style_panel
                drawing=make_font_text(self.text.toPlainText(),font_path,
                                       int(self.font_size.value()),
                                       natural=self.natural_hand.isChecked(),
                                       layout=text_style_panel.layout_state(self))
            drawing.source_kind=getattr(drawing,'source_kind','lettering')
            if drawing.source_kind=='font':                    # exp.15: Recent fonts in the list
                import font_picker
                font_picker.note_recent(label)
                font_picker.refresh_quick(self.font_select)
            self.apply_letter_style(drawing)
            # A new text source owns its font appearance; retain the preceding
            # element's image only in its saved scene, never as this text's paint.
            self.image_result=None;self.image_path=None;self.image_guide=None;self.svg_state=None
            self.final_image=None;self.color_original=None;self.color_path=None
            self.use_color.blockSignals(True);self.use_color.setChecked(False);self.use_color.blockSignals(False)
            self.color_note.setText('Lettering • no image painting')
            self.source_type.setCurrentIndex(0)
            self.update_project_title('Lettering — '+self.text.toPlainText()[:16].replace('\n',' '))
            self._letter_known=True                       # exp.208: its words and font are kept
            self.set_drawing(drawing)
        except Exception as e: QMessageBox.warning(self,'Lettering',str(e))

    def reletter(self,force=False):
        """Letter detail (or Natural handwriting) changed: trace the same text again (keeps the playhead)."""
        if getattr(self.drawing,'source_kind',None)!='font' or (self.builder and self.builder.isRunning()):
            return
        import text_style_panel
        from font_stroke_reveal import text_layout
        if (getattr(self.drawing,'font_point',None)==int(self.font_size.value())
                and bool(getattr(self.drawing,'hand_natural',False))==self.natural_hand.isChecked()
                and text_layout(getattr(self.drawing,'font_layout',None))==text_style_panel.layout_state(self)):
            return                                # already traced like this (a project loading)
        position=self.position
        self.letter()
        self.position=position
        self.slider.blockSignals(True); self.slider.setValue(round(position*1000)); self.slider.blockSignals(False)
        self.refresh()

    def font_choice_changed(self):
        """Another font chosen (by the user): the text on screen is written again with it."""
        builtin=self.font_select.currentText().strip() in ('','Built-in single-line pen')
        self.font_size.setEnabled(not builtin)
        if getattr(self.drawing,'source_kind',None) not in ('font','lettering') or not self.text.toPlainText().strip():
            return
        if self.builder and self.builder.isRunning(): return
        position=self.position
        self.letter()
        self.position=position
        self.slider.blockSignals(True); self.slider.setValue(round(position*1000)); self.slider.blockSignals(False)
        self.refresh()

    def letter_state(self):
        """exp.208 (the user: the Text panel showed "Hello world!" for every text): a text
        element keeps its words, font and letter detail (only its strokes were kept)."""
        out={'ink':self.letter_ink_color,'background':self.letter_bg_color}
        if getattr(self.drawing,'source_kind',None) in ('font','lettering') and getattr(self,'_letter_known',False):
            out.update(text=self.text.toPlainText(),font=self.font_select.currentText(),
                       font_path=self.font_select.currentData(),detail=int(self.font_size.value()),
                       natural=self.natural_hand.isChecked())
            import text_style_panel                    # exp.16: its style and effects
            out.update(layout=text_style_panel.layout_state(self),effects=text_style_panel.effects_state(self))
        return out

    def restore_letter_words(self,letter):
        """The Text panel shows this element's own words and font (nothing is written again)."""
        self._letter_known=bool(letter) and 'text' in letter
        if not self._letter_known: return
        widgets=(self.text,self.font_select,self.font_size,self.natural_hand)
        for widget in widgets: widget.blockSignals(True)
        try:
            self.text.setPlainText(letter.get('text') or '')
            name=letter.get('font') or 'Built-in single-line pen'
            i=self.font_select.findText(name)
            if i<0 and letter.get('font_path'):
                self.font_select.addItem(name,letter.get('font_path')); i=self.font_select.count()-1
            if i>=0: self.font_select.setCurrentIndex(i)
            if letter.get('detail'): self.font_size.setValue(int(letter['detail']))
            self.natural_hand.setChecked(bool(letter.get('natural',False)))
            self.font_size.setEnabled(self.font_select.currentText()!='Built-in single-line pen')
            self.natural_hand.setEnabled(self.font_size.isEnabled())
        finally:
            for widget in widgets: widget.blockSignals(False)
        import text_style_panel                        # exp.16: its own style, effects and Out
        text_style_panel.set_state(self,letter.get('layout'),letter.get('effects'))
        self.sync_text_out()

    def apply_letter_style(self,drawing=None):
        drawing=drawing or self.drawing
        if not drawing or getattr(drawing,'source_kind',None) not in ('font','lettering'):
            return
        drawing.lettering_background=self.letter_bg_color
        if drawing.source_kind=='font':
            drawing.font_color=self.letter_ink_color
            if hasattr(self,'text_fx'):                # exp.16: outline, shadow, glow, ...
                import text_style_panel
                drawing.text_effects=text_style_panel.effects_state(self)
                self.__dict__.pop('_memo',None)
        else:
            for stroke in drawing.strokes:
                stroke.color=self.letter_ink_color

    def update_ink_swatch(self):
        """Ink colour field: a swatch of the colour and its hex code."""
        from PySide6.QtGui import QPixmap,QIcon
        color=str(getattr(self,'letter_ink_color','#25364A') or '#25364A')
        swatch=QPixmap(18,18);swatch.fill(QColor(color))
        self.font_color_button.setIcon(QIcon(swatch))
        self.font_color_button.setText(color.upper())

    def choose_letter_color(self):
        color=QColorDialog.getColor(QColor(self.letter_ink_color),self,'Letter ink color')
        if not color.isValid():return
        self.letter_ink_color=color.name()
        self.update_ink_swatch()
        self.apply_letter_style()
        self.refresh()

    def select_letter_background(self,index):
        if index==0:
            color=None
        elif index==1:
            color='#ffffff'
        elif index==2:
            color='#000000'
        else:
            selected=QColorDialog.getColor(
                QColor(self.letter_bg_color or '#f5f0e4'),self,'Lettering background')
            if not selected.isValid():
                self.font_bg_mode.blockSignals(True)
                self.font_bg_mode.setCurrentIndex(self.last_letter_bg_index)
                self.font_bg_mode.blockSignals(False)
                return
            color=selected.name()
        self.letter_bg_color=color
        self.last_letter_bg_index=index
        self.apply_letter_style()
        self.refresh()

    def install_selected_font(self):
        name=self.font_select.currentText().strip()
        if name.startswith('Local: ') or name=='Built-in single-line pen' or not name:
            notify(self,'Select or type a Google Fonts family first.')
            return
        self.start_font_install((name,))

    def install_starter_fonts(self):
        self.start_font_install(STARTER_FONTS)

    def start_font_install(self,families):
        if self.font_worker and self.font_worker.isRunning(): return
        self.font_worker=FontInstaller(families)
        self.font_worker.update.connect(self.font_note.setText)
        self.font_worker.complete.connect(self.font_install_complete)
        self.font_worker.finished.connect(self.font_install_finished)
        self.download_font.setEnabled(False)
        self.download_starters.setEnabled(False)
        self.font_worker.start()

    def font_install_complete(self,result):
        installed,errors=result
        message=f'{len(installed)} handwriting font(s) ready to use.'
        if errors:
            message+=' Failed: '+', '.join(f'{name}: {why}' for name,why in errors[:2])
        self.font_note.setText(message)
        if errors: QMessageBox.warning(self,'Google Fonts download',message)

    def font_install_finished(self):
        self.download_font.setEnabled(True)
        self.download_starters.setEnabled(True)

    def browse_google_fonts(self):
        QDesktopServices.openUrl(QUrl('https://fonts.google.com/?category=Handwriting'))

    def import_local_font(self):
        filename,_=QFileDialog.getOpenFileName(
            self,'Import TTF/OTF font','','Font files (*.ttf *.otf)')
        if not filename: return
        try:
            path=import_font(filename)
            label='Local: '+path.stem
            self.font_select.addItem(label,str(path))
            self.font_select.setCurrentIndex(self.font_select.count()-1)
            self.font_note.setText(f'Imported {path.name}. You are responsible for its license.')
        except Exception as exc:
            QMessageBox.warning(self,'Font import',str(exc))
    def move(self,direction):
        """Move up / down: every selected line one place (several at once)."""
        if not self.drawing:return
        rows=self.selected_rows() or ([self.order.currentRow()] if self.order.currentRow()>=0 else [])
        strokes=list(self.drawing.strokes)
        chosen=set(rows)
        for i in (rows if direction<0 else reversed(rows)):
            j=i+direction
            if not 0<=j<len(strokes) or j in chosen: continue
            strokes[i],strokes[j]=strokes[j],strokes[i]
            chosen.discard(i);chosen.add(j)
        if not chosen: return
        self.change_lines(strokes,keep={id(strokes[k]) for k in chosen},current=min(chosen))

    def open_line_order(self):
        """The Line order window; its order is applied as one undo step."""
        if not self.drawing or not self.drawing.strokes:
            self.status.setText('Add a picture first: there are no lines to order yet.');return None
        from line_order_dialog import LineOrderDialog
        dialog=LineOrderDialog(self)
        drawing=self.drawing
        def done(result):
            if result and drawing is self.drawing:
                paint=dialog.painting_order()
                circles=dialog.painting_circles()
                paint_changed=(paint!=getattr(drawing,'paint_part_order',None) or
                               circles!=getattr(drawing,'paint_circles',None) or getattr(dialog,'saved_changed',False))
                if paint_changed:
                    if paint: drawing.paint_part_order=paint
                    elif hasattr(drawing,'paint_part_order'): del drawing.paint_part_order
                    if circles: drawing.paint_circles=circles
                    elif hasattr(drawing,'paint_circles'): del drawing.paint_circles
                # A painting order is painted by Painter: use it, so the order is never
                # set and then silently ignored (exp.100).
                switched=False
                if (paint or circles) and getattr(dialog,'parts_changed',False) and \
                        self.reveal_mode.currentText() not in (self.PAINTER_TEXT,self.HAND_DRAWING_TEXT):
                    i=self.reveal_mode.findText(self.PAINTER_TEXT)
                    if i>=0:
                        self.reveal_mode.setCurrentIndex(i); switched=True
                lines=dialog.strokes
                if [id(s) for s in lines]!=[id(s) for s in drawing.strokes]:
                    keep={id(lines[i]) for i in dialog.line_selection if i<len(lines)}
                    self.change_lines(lines,keep=keep,current=min(dialog.line_selection) if dialog.line_selection else None,
                                      status='Order changed. Undo (Ctrl+Z) puts the lines back.')
                elif paint_changed:
                    self.project_changes.mark_changed();self.note_change()
                    self.status.setText('Painting order changed.');self.refresh()
                if switched:
                    self.status.setText('Painting order changed. This element now paints with Painter, '
                                        'which follows your order. Undo (Ctrl+Z) puts it back.')
            if getattr(dialog,'saved_changed',False):
                self.project_changes.mark_changed()     # saved orders are kept even after Cancel
            self.line_order_dialog=None
            dialog.deleteLater()
        dialog.finished.connect(done)
        self.line_order_dialog=dialog
        dialog.open()
        return dialog
    def loadhand(self):
        name,_=QFileDialog.getOpenFileName(self,'Hand overlay','','PNG (*.png)')
        if name:
            image=QImage(name)
            if image.isNull(): QMessageBox.warning(self,'Hand','Could not read PNG.'); return
            kept=self.keep_in_library('hands',name,'Drawing')
            self.set_hand(image,Path(name).name,kept)
    def set_hand(self,image,label,path=None,tip=None):
        """Use a hand image; place its pen tip automatically unless one is saved."""
        import library
        self.hand=image; self.hand_builtin=False; self.hand_path=path
        lib_tip=library.Library().tip_for(path) if path else None
        tip=tip or lib_tip
        note='saved pen tip'
        if tip is None:
            from hand_tip import find_tip
            found=find_tip(image)
            if found:
                tip=found[:2]; note='pen tip found automatically'
                if path and lib_tip is None:
                    try:
                        lib=library.Library()
                        item=next((i for i in lib.items('hands') if str(i.path)==str(path)),None)
                        if item: lib.set_tip(item,tip)
                    except Exception:
                        pass
        if tip:
            for box,value in ((self.ax,tip[0]),(self.ay,tip[1])):
                box.blockSignals(True); box.setValue(round(value,3)); box.blockSignals(False)
        self.hand_name.setText(f'Hand: {label}' + (f'  •  {note} (adjust below if needed)' if tip else ''))
        self.schedule_hand_refresh()

    def find_pen_tip(self):
        if self.hand is None or self.hand.isNull(): return
        from hand_tip import find_tip
        found=find_tip(self.hand)
        if not found:
            notify(self,'The pen tip could not be found; click it instead.','warning'); return
        self.ax.setValue(round(found[0],3)); self.ay.setValue(round(found[1],3))
        self.remember_tip()

    def pick_pen_tip(self):
        if self.hand is None or self.hand.isNull(): return
        from library_dialog import PenTipDialog
        dialog=PenTipDialog(self,self.hand,(self.ax.value(),self.ay.value()))
        if dialog.exec():
            self.ax.setValue(round(dialog.tip[0],3)); self.ay.setValue(round(dialog.tip[1],3))
            self.remember_tip()

    def remember_tip(self):
        """Store the current pen tip with the hand in the library, if it is there."""
        path=getattr(self,'hand_path',None)
        if not path: return
        try:
            import library
            lib=library.Library()
            item=next((i for i in lib.items('hands') if str(i.path)==str(path)),None)
            if item: lib.set_tip(item,(self.ax.value(),self.ay.value()))
        except Exception:
            pass

    def open_library(self,category='images'):
        from library_dialog import LibraryDialog
        LibraryDialog(self,category,self.use_library_item).exec()

    def pick_library_hand(self,kind,use):
        """exp.72 (the user: "it has to be the same logic"): every hand row chooses from the
        same Hands library, opened on that row's kind; use(item) takes the chosen hand."""
        from library_dialog import LibraryDialog
        def chosen(category,item):
            if category=='hands': use(item)
        LibraryDialog(self,'hands',chosen,kind=kind).exec()

    def use_library_item(self,category,item,as_element=False,placement=None,same_spot=False):
        if category=='audio':
            self.set_audio(str(item.path)); return
        if category=='hands':
            image=QImage(str(item.path))
            if image.isNull():
                QMessageBox.warning(self,'Hand','Could not read this hand image.'); return
            self.set_hand(image,item.name,str(item.path),item.tip)
            return
        path=str(item.path)
        try:
            assets=getattr(item,'artwork',None)
        except Exception as exc:
            QMessageBox.warning(self,'Cannot import artwork','The Library artwork pairing could not be read: '+str(exc))
            return False
        return self.request_artwork(path,kind='svg' if path.lower().endswith('.svg') else 'image',
                                    placement='add' if as_element else placement,name=item.name,
                                    same_spot=same_spot,assets=assets,whole_preview=as_element)

    def use_builtin_tool(self,name):
        """Built-in hand, pencil or marker, with its tip and a fitting size."""
        import tools_kit
        if name=='hand':
            self.use_builtin_hand(refresh=False)
        else:
            image=tools_kit.builtin_image(name)
            if image.isNull(): return
            self.hand=image; self.hand_builtin=name; self.hand_path=None
            self.hand_name.setText('Hand: '+tools_kit.LABELS[name])
        if hasattr(self,'builtin_tool') and name in ('hand','pencil','marker'):
            self.builtin_tool.blockSignals(True)
            self.builtin_tool.setCurrentIndex(('hand','pencil','marker').index(name))
            self.builtin_tool.blockSignals(False)
        _,tip,size=tools_kit.BUILTIN[name]
        for widget,value in ((self.ax,tip[0]),(self.ay,tip[1]),(self.handsize,size)):
            widget.blockSignals(True); widget.setValue(value); widget.blockSignals(False)
        self.note_change()
        self.schedule_hand_refresh()

    def update_paint_hand_label(self):
        import tools_kit
        choice=self.paint_hand.currentText()
        library=choice==tools_kit.PAINT_LIBRARY
        if hasattr(self,'paint_hand_form'):
            # exp.72: Library… / My PNG… always show (choosing one switches to it)
            self.paint_hand_form.setRowVisible(self.paint_hand_name,library)
        # "Same as drawing hand" paints with the drawing hand at its own size,
        # so a separate size only exists for a different painting hand.
        self.paint_hand_size.setEnabled(True)
        if hasattr(self,'paint_hand_form'):
            self.paint_hand_form.setRowVisible(self.paint_hand_size_row,choice!=tools_kit.PAINT_SAME)
        if library:
            name=Path(self.paint_hand_path).stem if self.paint_hand_path else 'none chosen yet'
            missing=self.paint_hand_path and not Path(self.paint_hand_path).is_file()
            self.paint_hand_name.setText('Painting hand: '+name+(' (file missing: using the drawing hand)' if missing else ''))
        else:
            self.paint_hand_name.setText('')
        self.sync_hand_sides()

    def paint_hand_changed(self):
        import tools_kit
        if self.paint_hand.currentText()==tools_kit.PAINT_LIBRARY and not self.paint_hand_path:
            self.choose_paint_hand()
            if not self.paint_hand_path:
                self.paint_hand.setCurrentText(tools_kit.PAINT_BRUSH)
        self.update_paint_hand_label()
        self.refresh()

    def choose_paint_hand(self):
        """Pick the painting hand from the Hands library (the hands that hold a tool)."""
        self.pick_library_hand('Drawing',lambda item: self.set_paint_hand(str(item.path),item.tip))

    def load_paint_hand(self):
        """exp.72: your own PNG for the painting hand, kept in the Hands library."""
        name,_=QFileDialog.getOpenFileName(self,'Painting hand','','PNG (*.png)')
        if name: self.set_paint_hand(self.keep_in_library('hands',name,'Drawing'))

    def set_paint_hand(self,path,tip=None):
        import tools_kit
        image=QImage(str(path))
        if image.isNull():
            QMessageBox.warning(self,'Painting hand','Could not read this hand image.'); return
        self.paint_hand_path=str(path)
        self.paint_hand_tip=list(tools_kit.tip_for_image(image,tip))
        self.paint_hand.setCurrentText(tools_kit.PAINT_LIBRARY)
        self.update_paint_hand_label()
        self.note_change()
        self.refresh()

    # ------------------------------------------------------------ move-in hand
    def update_entrance_controls(self):
        """'Moves in' only matters when the element comes in with an effect."""
        self.update_applicable()

    def update_applicable(self):
        """Grey out what cannot apply to this element, so nothing looks clickable for nothing.

        * Comes in with an effect (Fade in, Slide in…): the hand does not draw, so Draw time
          becomes Move-in time and Pen movement does not apply; the painting settings apply
          only when "only the lines" move in and the colours are painted after.
        * No colours to paint: the painting settings do not apply.
        * Goes out Off: the out time and eraser settings do not apply; Fade/Pop/… out show
          no eraser, so only the out time applies."""
        if not hasattr(self,'entrance_part') or not hasattr(self,'timing_form'): return
        self.sync_entrance_switches()
        effect=self.entrance.currentIndex()!=0
        already=self.entrance.currentText()=='Already there'       # exp.206
        lines_only=self.entrance_part.currentIndex()==1 and not already
        image=self.is_image_artwork() if hasattr(self,'is_image_artwork') else False
        if image:
            colours=self.preserve_colors.isChecked() or self.image_animation.currentIndex()==1
            if self.image_animation.currentIndex()==2: colours=False          # Drawing only
        else:
            colours=self.use_color.isChecked() and self.use_color.isEnabled()
        painting=colours and (not effect or lines_only)
        def able(widget,on,why):
            if not hasattr(widget,'_tip'): widget._tip=widget.toolTip()
            widget.setEnabled(on)
            widget.setToolTip(widget._tip if on else f'Not used now: {why}')
        if not hasattr(self.duration,'_tip'): self.duration._tip='How long the hand takes to draw the lines.'
        paint_only=image and self.image_animation.currentIndex()==1
        able(self.duration,not effect and not paint_only,
             'Paint Only: no lines are drawn.' if paint_only and not effect else
             'Drawing is off: the element comes in with Move in (see Move-in time).')
        able(self.pen_ease,not effect,'Drawing is off: the element comes in with an effect, the hand does not draw it.')
        if hasattr(self,'move_time'):
            able(self.entrance,effect,'Drawing is on: the hand draws this element. Turn on Move in to choose an effect.')
            able(self.move_time,effect and not already,'Drawing is on: Draw time is used.' if not already else
                 'Already there: it does not come in; Pause after is how long the camera looks at it.')
        if hasattr(self,'move_in_with_hand'):
            slide=self.entrance.currentText().startswith('Slide in')
            able(self.move_in_with_hand,effect and slide,
                 'the hand carries a picture that slides in: choose a "Slide in from …" in Comes in.')
            self.move_in_with_hand.setChecked(self.move_hand.isChecked())
        able(self.entrance_part,effect and colours and not already,
             'turn on Move in (and have colours) to pick what moves in.')
        why='there are no colours to paint.' if not colours else \
            'the whole picture moves in with its colours (choose "Only the lines" in Moves in to paint them).'
        for widget in (self.reveal_mode,self.color_fade,self.image_duration,self.brush_width,
                       self.stroke_spacing,self.color_hold):
            able(widget,painting,why)
        if hasattr(self,'painter_parts_buttons'):
            able(self.painter_parts_buttons,painting,why)
        able(self.camera,not effect or painting,'nothing is drawn or painted for the camera to follow.')
        erase=self.erase_mode.currentText()
        if hasattr(self,'erase_on') and self.erase_on.isChecked()!=(erase!='Off'):
            self.erase_on.blockSignals(True); self.erase_on.setChecked(erase!='Off'); self.erase_on.blockSignals(False)
            if hasattr(self,'section_out') and self.section_out.switch is not None: self.section_out.switch.update()
            if hasattr(self,'section_out'): self.section_out.sync()   # exp.71: its settings come back too
        if erase!='Off': self._last_erase=erase
        rubbing=erase in ('Zigzag (follows the shapes)','Along the lines')
        able(self.erase_time,erase!='Off','"Goes out" is Off.')
        able(self.erase_size,rubbing,'only an eraser that rubs (Zigzag or Along the lines) has a size.')
        able(self.eraser,rubbing,'only an eraser that rubs (Zigzag or Along the lines) is shown.')

    def sync_entrance_switches(self):
        """The Drawing and Move in switches show the stored "Comes in" (after a project,
        undo or element switch too): Drawing on = drawn by the hand."""
        if not hasattr(self,'draw_on'): return
        drawn=self.entrance.currentIndex()==0
        if not drawn: self._last_entrance=self.entrance.currentText()
        if hasattr(self,'move_time') and abs(self.move_time.value()-self.duration.value())>1e-9:
            self.move_time.blockSignals(True); self.move_time.setValue(self.duration.value())
            self.move_time.blockSignals(False)
        for box,on in ((self.draw_on,drawn),(self.move_in_on,not drawn)):
            if box.isChecked()!=on:
                box.blockSignals(True); box.setChecked(on); box.blockSignals(False)
        for section in ('section_drawing','section_move_in'):
            sec=getattr(self,section,None)
            if sec is not None and sec.switch is not None: sec.switch.update()
            if sec is not None: sec.sync()                 # exp.20: greyed out or not, as it shows

    def sync_hand_sides(self):
        """The Right | Left switches after a project, undo or element switch, and the
        painting hand's switch following the drawing hand when it is the same hand."""
        import tools_kit
        if not hasattr(self,'paint_left_handed_toggle'): return
        same=self.paint_hand.currentText()==tools_kit.PAINT_SAME
        if same and self.paint_left_handed.isChecked()!=self.left_handed.isChecked():
            self.paint_left_handed.blockSignals(True)
            self.paint_left_handed.setChecked(self.left_handed.isChecked())
            self.paint_left_handed.blockSignals(False)
        self.paint_left_handed_toggle.setEnabled(not same)
        self.left_handed_toggle.sync();self.paint_left_handed_toggle.sync()

    def update_move_hand_label(self):
        if not hasattr(self,'move_hand_name'): return
        path=getattr(self,'move_hand_path',None)
        if not path:
            self.move_hand_name.setText('Hand: built-in (placeholder)')
        elif not Path(path).is_file():
            self.move_hand_name.setText(f'Hand: {Path(path).stem} (file missing; using the built-in hand)')
        else:
            self.move_hand_name.setText('Hand: '+Path(path).stem)
        if hasattr(self,'move_in_hand_name'):
            self.move_in_hand_name.setText(self.move_hand_name.text().replace('Hand: ','')
                                           .replace('built-in (placeholder)','Built-in hand'))
        self.move_hand_builtin.setEnabled(bool(path))
        self.update_entrance_controls()
        self.sync_hand_sides()

    def choose_move_hand(self):
        name,_=QFileDialog.getOpenFileName(self,'Choose the move-in hand','','Pictures (*.png *.webp)')
        if name: self.set_move_hand(self.keep_in_library('hands',name,'Move-in'))

    def set_move_hand(self,path):
        """The move-in hand (None: the built-in one). A new picture gets its grip found by itself."""
        import move_in
        if path:
            image=QImage(str(path))
            if image.isNull():
                QMessageBox.warning(self,'Move-in hand','Could not read this hand image.'); return
            import tools_kit
            gx,gy=tools_kit.tip_for_image(image)
        else:
            gx,gy=move_in.DEFAULT_GRIP
        self.move_hand_path=str(path) if path else None
        for box,value in ((self.move_hand_gx,gx),(self.move_hand_gy,gy)):
            box.blockSignals(True); box.setValue(float(value)); box.blockSignals(False)
        self.update_move_hand_label()
        self.note_change()
        self.show_hand_pictures()
        self.schedule_hand_refresh()

    # ------------------------------------------------------------ AI parts (Painter)
    PAINTER_TEXT='Painter — real parts, strokes follow the shape'
    HAND_DRAWING_TEXT='Hand drawing — real strokes and lines'   # exp.2: draws Painter's parts

    def update_painter_parts(self):
        """The Parts row shows only for Painter: which parts it paints, and the AI button."""
        if not hasattr(self,'painter_parts_buttons'): return
        # exp.184 (the user: preview it first, like the paint modes): Parts are chosen in the
        # Paint mode window, with a preview; the row here only says which ones are used.
        painter=self.reveal_mode.currentText()==self.PAINTER_TEXT
        if hasattr(self,'show_paint_layers'): self.show_paint_layers()
        self.paint_form.setRowVisible(self.painter_parts_note,False)
        self.paint_form.setRowVisible(self.painter_parts_buttons,False)
        found=getattr(self.drawing,'ai_parts_image',None) if self.drawing is not None else None
        count=getattr(self.drawing,'ai_parts_count',None) if found is not None else None
        self.painter_parts_note.setText(
            f'Parts: {count or "the"} real parts found by the AI' if found is not None
            else 'Parts: colour areas. "AI parts" lets the AI find the real objects instead.')
        self.colour_parts_button.setEnabled(found is not None)
        self.find_parts_button.setEnabled(self.drawing is not None and not getattr(self,'_finding_parts',False))

    def parts_picture(self):
        """The colour picture Painter paints (PIL RGBA), or None."""
        image=self.options().get('final_image')
        if image is None or image.isNull(): return None
        from adaptive_hand import pil_image
        return pil_image(image)

    def find_ai_parts(self,on_found=None,parent=None):
        """Segment Anything finds the picture's parts (downloads the model the first time).
        on_found(labels): exp.184, the Paint mode window previews them before they are used."""
        parent=parent or self
        import ai_engine, ai_parts, threading, time
        if self.drawing is None: return
        picture=self.parts_picture()
        if picture is None:
            QMessageBox.information(parent,'Find real parts','This element has no colours to paint, so there are no parts to find.')
            return
        kept=ai_parts.load_found(picture)         # exp.72: found before: loaded at once, no new search
        if kept is not None:
            (on_found or self.set_ai_parts)(kept)
            return
        paths=ai_engine.Paths()
        if not ai_parts.engine_ready(paths):
            QMessageBox.information(parent,'Find real parts',
                'The AI engine is not installed yet. Set it up once from the AI panel '
                '(Create image with AI), then come back here.')
            return
        need=not ai_parts.model_ready(paths)
        if need and QMessageBox.question(parent,'Find real parts',
                f'The first time, StrokeScribe downloads Segment Anything by Meta '
                f'({ai_parts.download_size_gb():.1f} GB, licence {ai_parts.LICENSE}). '
                'After that it finds the parts of a picture in a few seconds on your graphics card.\n\n'
                'Download it now?')!=QMessageBox.StandardButton.Yes:
            return
        from PySide6.QtWidgets import QProgressDialog
        dialog=QProgressDialog('Finding the parts…','Cancel',0,0,parent)
        dialog.setWindowTitle('Find real parts');dialog.setMinimumDuration(0)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        state=dict(done=False,error=None,labels=None,progress=None,text='Finding the parts…',cancel=False,since=time.monotonic())
        dialog.canceled.connect(lambda: state.__setitem__('cancel',True))
        drawing=self.drawing
        def work():
            try:
                if need:
                    def report(done,total,name):
                        state['progress']=(done,total);state['text']=f'Downloading Segment Anything… {done/1024**3:.2f} of {total/1024**3:.2f} GB'
                    ai_parts.download(paths,report,lambda: state['cancel'])
                state['progress']=None;state['text']='Finding the parts…';state['since']=time.monotonic()
                state['labels']=ai_parts.find_parts(paths,picture,cancelled=lambda: state['cancel'])
                ai_parts.keep_found(picture,state['labels'])
            except Exception as exc:
                state['error']=exc
            finally:
                state['done']=True
        self._finding_parts=True;self.update_painter_parts()
        threading.Thread(target=work,daemon=True).start()
        timer=QTimer(self);timer.setInterval(150)
        def poll():
            waited=int(time.monotonic()-state['since'])
            dialog.setLabelText(state['text'] if state['progress'] else
                                f"{state['text']} {waited} s\nThis usually takes 10 to 30 seconds.")
            if state['progress']:
                done,total=state['progress'];dialog.setMaximum(1000);dialog.setValue(round(done*1000/max(1,total)))
            else:
                dialog.setMaximum(0)
            if not state['done']: return
            timer.stop()
            dialog.canceled.disconnect()       # (closing it also says "canceled", which hid every error)
            dialog.reset();dialog.close();self._finding_parts=False
            if state['error'] is not None:
                if not isinstance(state['error'],(InterruptedError,ai_engine.Cancelled)) and not state['cancel']:
                    import applog;applog.error('Find real parts',state['error'])
                    QMessageBox.warning(parent,'Find real parts',str(state['error']))
                self.update_painter_parts();return
            labels=state['labels']
            if drawing is not self.drawing:          # the element changed meanwhile
                now=self.parts_picture()
                if now is None or now.size!=picture.size or now.tobytes()!=picture.tobytes():
                    self.update_painter_parts()
                    QMessageBox.information(parent,'Find real parts','The picture changed while the AI was looking at it. '
                                            'Choose AI parts again for the new picture.')
                    return
            if on_found is not None: on_found(labels)
            else: self.set_ai_parts(labels)
        timer.timeout.connect(poll);timer.start()
        self._parts_timer=timer

    def set_ai_parts(self,labels):
        """Keep the found parts on the element (saved with the project) and repaint."""
        import hashlib
        drawing=self.drawing
        if labels is None:
            old=getattr(drawing,'ai_parts_image',None)
            if old is not None:                   # exp.72: Colour areas again: the found parts are kept
                import ai_parts
                picture=self.parts_picture()
                if picture is not None: ai_parts.keep_found(picture,old)
            for name in ('ai_parts_image','ai_parts_digest','ai_parts_count'):
                if hasattr(drawing,name): delattr(drawing,name)
        else:
            drawing.ai_parts_image=labels
            drawing.ai_parts_digest=hashlib.sha1(labels.tobytes()).hexdigest()
            drawing.ai_parts_count=int(labels.info.get('parts') or 0) or None
        if hasattr(self,'project_changes'): self.project_changes.mark_changed()
        self.note_change()
        self.update_painter_parts()
        self.refresh()

    def forget_ai_parts(self):
        if self.drawing is not None: self.set_ai_parts(None)

    def open_paint_mode_picker(self):
        """Paint mode: the bigger picker with groups, descriptions and a preview."""
        from paint_mode_dialog import PaintModeDialog
        combo=self.reveal_mode
        model=combo.model()
        def allowed(text):
            i=combo.findText(text)
            item=model.item(i) if i>=0 and hasattr(model,'item') else None
            return i>=0 and (item is None or item.isEnabled())
        dialog=PaintModeDialog(self,combo.currentText(),allowed,self.paint_look.currentText(),
                               sketch=self.pencil_first.currentText(),finish=self.paint_finish.currentText())
        def done(result):
            if result and dialog.chosen and allowed(dialog.chosen):
                combo.setCurrentIndex(combo.findText(dialog.chosen))
                self.paint_look.setCurrentText(dialog.look)       # exp.181: chosen in the picker
                sketch,finish=dialog.extra_layers()
                self.pencil_first.setCurrentText(sketch)   # exp.72: the layers are chosen there too
                self.paint_finish.setCurrentText(finish)
                if dialog.uses_parts() and dialog.parts_changed():
                    self.set_ai_parts(dialog.ai_labels if dialog.parts=='ai' else None)   # exp.184
            self.paint_mode_dialog=None
            dialog.deleteLater()
        dialog.finished.connect(done)
        self.paint_mode_dialog=dialog
        dialog.open()                      # window-modal, without blocking the program
        return dialog

    def update_sound_buttons(self):
        for key,(button,text) in self.sound_file_buttons.items():
            path=self.sound_files.get(key)
            button.setText(Path(path).stem if path else 'Add sound…')      # the row label names it
            remove=getattr(self,'sound_remove_buttons',{}).get(key)
            if remove is not None:
                remove.setVisible(bool(path))
            button.setToolTip(f'{text} sound: {Path(path).name}. Click to choose another.' if path
                              else f'No {text.lower()} sound yet. Click to choose a recording (MP3, WAV, M4A…).')

    def choose_sound_file(self,key):
        import audio_track
        name,_=QFileDialog.getOpenFileName(self,'Choose a sound recording','',
            'Audio ('+' '.join('*'+t for t in audio_track.AUDIO_TYPES)+')')
        if name: self.set_sound_file(key,self.keep_in_library('audio',name))

    def set_sound_file(self,key,path):
        if path:
            from sound import load_recording
            if load_recording(path) is None:
                QMessageBox.warning(self,'Sound','This recording could not be read (or it is silent).'); return
            self.sound_on.setChecked(True)
        self.sound_files[key]=str(path) if path else None
        self.update_sound_buttons()
        self.note_change()
        if self.playing: self.sync_preview_sound()

    def use_builtin_hand(self,refresh=True):
        """Load the bundled StrokeScribe hand (calibrated pencil tip X 0.08, Y 0.13)."""
        image=QImage(str(DEFAULT_HAND)) if DEFAULT_HAND.is_file() else QImage()
        if image.isNull():
            self.hand_name.setText('Hand: none (built-in hand file missing)'); return
        self.hand=image; self.hand_builtin=True; self.hand_path=None
        self.hand_name.setText('Hand: StrokeScribe built-in hand')
        if refresh: self.refresh()
    def reload_color(self):
        """Re-clean retained normalized source pixels, for every supported image type."""
        if self.is_image_artwork():return False
        name=getattr(self,'color_path',None)
        if getattr(self.drawing,'svg_has_fill',False) and not name:
            from svg_appearance import render_appearance
            self.final_image=render_appearance(self.drawing)
            self.update_source_labels();self.refresh();return True
        original=getattr(self,'color_original',None)
        try:
            if original is None and name and name!='from-project':
                from image_reconstruct import load_raster
                from adaptive_hand import qimage
                original=qimage(load_raster(name));self.color_original=original
            if original is None:return False
            from color_reveal import clean_qimage
            self.final_image=clean_qimage(original) if self.clean_color.isChecked() else original
            self.update_source_labels();self.refresh();return True
        except Exception as exc:
            QMessageBox.warning(self,'Final artwork',str(exc));return False

    def load_color(self):
        name,_=QFileDialog.getOpenFileName(self,'Change original image' if self.is_image_artwork() else 'Change matching colors','',
                                        'Images (*.png *.jpg *.jpeg *.webp *.bmp)')
        return self.replace_paint_source(name) if name else False

    def effective_duration(self): return self.duration.value()/self.speed.value()
    def timeline_length(self):
        from frame_render import timeline_seconds
        if self.all_scenes():
            return self.timeline_layout().total
        return timeline_seconds(self.drawing,self.options())
    def change_image_animation(self,*args):
        # Direct painting has to retain its color source; never let the user
        # accidentally request an invisible, no-color animation.
        if self.image_animation.currentIndex()==1 and self.is_image_artwork():
            self.preserve_colors.setChecked(True)
        self.preserve_colors.setEnabled(self.image_animation.currentIndex()!=1)
        self.refresh()

    def schedule_brush_refresh(self,*args):
        # Debounce potentially expensive plan_for() rebuilds while controls
        # are changing. A single preview reflects the final requested value,
        # planned quietly in the background (no loading card).
        self.brush_preview_timer.start()

    def quiet_refresh(self):
        """Refresh after a brush width / spacing change: plan without the loading card."""
        self._quiet_plan=True
        self.refresh()
        self._quiet_plan=False

    def image_paint_method(self):
        mode=REVEAL_MODES[self.reveal_mode.currentIndex()]
        return mode if mode in ('adaptive','zigzag','rows','columns','short_zigzag','painter','strokes') else 'adaptive'

    # Kept for a new element: the video's own settings (one for the whole project), your
    # hands and tools, the project's sound, and how pictures are turned into drawings.
    KEEP_FOR_NEW_ELEMENT=('showhand','left_handed','paint_left_handed','show_paint_hand','handsize','ax','ay',
                          'paint_hand','paint_hand_size','move_hand','move_hand_size','move_hand_gx','move_hand_gy',
                          'eraser','export_layers','export_done_sound','sound_preview','audio_volume','audio_offset',
                          'image_detail','image_style','image_animation_style','clean_faint')

    def fresh_element_settings(self):
        """exp.112: a new element starts from the default settings, not a copy of the element
        before it (its animation, timing, look, transform, move in, exit...)."""
        from projects import set_widget_value
        from scenes import GLOBAL_SETTINGS
        keep=set(GLOBAL_SETTINGS)|set(self.KEEP_FOR_NEW_ELEMENT)
        held=getattr(self,'_hand_loading',False); self._hand_loading=True   # exp.72: not a user change
        for name,value in getattr(self,'_fresh_settings',{}).items():
            if name in keep: continue
            widget=getattr(self,name,None)
            if widget is None: continue
            widget.blockSignals(True)
            try: set_widget_value(widget,value)
            finally: widget.blockSignals(False)
        for name in ('sync_entrance_switches','update_applicable','camera_mode_changed'):
            try: getattr(self,name)()
            except Exception: pass
        self._hand_loading=held
        self.hand_own={}                          # exp.72: a new element follows the video's hands
        self.show_hand_values()

    # ---------------------------------------- exp.72: hands for the whole video / this element
    def hand_scope_general(self):
        """Preview: Whole video: the Hand panel sets the hands of the whole video."""
        return hasattr(self,'preview_scope') and self.preview_scope.currentIndex()==1

    def wire_hand_scope(self):
        import hand_scope
        from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QComboBox
        self.hand_general=None; self.hand_own={}; self._hand_loading=False
        for name in hand_scope.HAND_KEYS:
            widget=getattr(self,name)
            if isinstance(widget,QCheckBox): signal=widget.toggled
            elif isinstance(widget,QComboBox): signal=widget.currentIndexChanged
            elif isinstance(widget,QAbstractSpinBox): signal=widget.valueChanged
            else: continue
            signal.connect(lambda *a,name=name: self.hand_setting_changed(name))
        if hasattr(self,'hand_scope_reset'):
            self.hand_scope_reset.clicked.connect(lambda checked=False: self.hand_scope_use_video())

    def hand_value(self,name,k=None):
        """exp.72: hand setting `name` of element k (None: the one being edited): its own, else
        the whole video's (the panel may be showing the video's while the element has its own)."""
        from projects import widget_value
        general=getattr(self,'hand_general',None)
        if k is not None and k!=self.scene_index and 0<=k<len(self.scenes):
            state=self.scenes[k].get('state')
            settings=(state or {}).get('settings') or {}
            if name in settings: return settings[name]
            if general and name in general: return general[name]
            return widget_value(getattr(self,name))
        own=getattr(self,'hand_own',None) or {}
        if name in own: return own[name]
        if general and name in general: return general[name]
        return widget_value(getattr(self,name))

    def any_hand_rest(self):
        """exp.72: some element of the video has its hand waiting in a corner."""
        if not getattr(self,'hand_rest',None): return False
        return any(self.hand_value('hand_rest',k) for k in range(max(1,len(self.scenes))))

    def hand_scope_effective(self,state):
        """settings_state(): the hands this element uses (its own, else the whole video's)."""
        import hand_scope
        if getattr(self,'hand_general',None) is None:
            self.hand_general={k:state[k] for k in hand_scope.HAND_KEYS if k in state}
            self._hand_shown={k:state[k] for k in hand_scope.HAND_KEYS if k in state}
        self.hand_take_changes(state)
        own=getattr(self,'hand_own',None) or {}
        state.update(hand_scope.effective(self.hand_general,own,state))
        state['hand_own']=dict(own)

    def hand_setting_changed(self,name):
        """A hand control changed: the preview again (hand_take_changes keeps the setting)."""
        if getattr(self,'_hand_loading',False) or getattr(self,'_entering_scene',False): return
        from projects import widget_value
        import hand_scope
        if self.hand_take_changes({k:widget_value(getattr(self,k)) for k in hand_scope.HAND_KEYS}):
            self.schedule_refresh()

    def hand_take_changes(self,values):
        """exp.72: the hand controls that differ from what the panel last showed were changed by
        the user: in Whole video for every element without its own setting, in This element (or
        Board) for this element only. Done wherever the settings are read, so a redraw that runs
        before the change signal already sees it."""
        if getattr(self,'_hand_loading',False) or getattr(self,'_entering_scene',False): return False
        if getattr(self,'hand_general',None) is None: return False
        import hand_scope
        values={k:v for k,v in values.items() if k in hand_scope.HAND_KEYS}     # hand settings only
        shown=self.__dict__.setdefault('_hand_shown',{})
        changed=[k for k,v in values.items() if k in shown and shown[k]!=v]
        for k,v in values.items():
            shown.setdefault(k,v)
        for name in changed:
            self.hand_store(name,values[name]); shown[name]=values[name]
        return bool(changed)

    def hand_store(self,name,value):
        import hand_scope
        if self.hand_scope_general():
            self.hand_general[name]=value
            for k,scene in enumerate(self.scenes):
                state=scene.get('state')
                if k==self.scene_index or not state or not isinstance(state.get('settings'),dict): continue
                hand_scope.apply_to(state['settings'],self.hand_general)
                self._scene_cache.pop(id(state),None)
            self.__dict__.pop('_memo',None)
        else:
            hand_scope.set_own(self.hand_own,self.hand_general,name,value)
        self.project_changes.mark_changed()
        self.update_hand_scope_note()

    def show_hand_values(self):
        """The Hand panel shows the whole video's hands (Whole video) or this element's."""
        if not hasattr(self,'preview_scope') or getattr(self,'hand_general',None) is None:
            self.update_hand_scope_note(); return
        import hand_scope
        from projects import set_widget_value, widget_value
        current={k:widget_value(getattr(self,k)) for k in hand_scope.HAND_KEYS}
        values=(dict(current,**self.hand_general) if self.hand_scope_general()
                else hand_scope.effective(self.hand_general,self.hand_own,current))
        values={k:v for k,v in values.items() if k in hand_scope.HAND_KEYS}
        held=self._hand_loading; self._hand_loading=True
        changed=False
        try:
            for k,v in values.items():
                widget=getattr(self,k)
                if widget_value(widget)==v: continue
                # quietly, as a scene is loaded: a change signal here reached other controls
                # (it put the element before's Draw time on this one)
                widget.blockSignals(True)
                try: set_widget_value(widget,v)
                finally: widget.blockSignals(False)
                changed=True
        finally:
            self._hand_loading=held
        if changed: self.hand_panel_follow()
        self._hand_shown={k:widget_value(getattr(self,k)) for k in hand_scope.HAND_KEYS}
        self.update_hand_scope_note()

    def hand_panel_follow(self):
        """What the hand controls' signals would update: section switches, mirrors, labels."""
        import ui_sections
        try: ui_sections.sync_all(self)
        except Exception: pass
        if hasattr(self,'move_in_with_hand'):
            self.move_in_with_hand.blockSignals(True); self.move_in_with_hand.setChecked(self.move_hand.isChecked())
            self.move_in_with_hand.blockSignals(False)
        for name in ('sync_hand_sides','update_eraser_hand_name','update_paint_hand_label','update_move_hand_label'):
            try: getattr(self,name)()
            except Exception: pass

    def hand_scope_use_video(self):
        """This element: drop its own hand settings; it follows the whole video again."""
        if not getattr(self,'hand_own',None): return
        self.hand_own={}
        self.project_changes.mark_changed()
        self.show_hand_values()
        self.schedule_refresh()

    def update_hand_scope_note(self):
        if not hasattr(self,'hand_scope_note'): return
        import hand_scope
        own=hand_scope.own_names(getattr(self,'hand_own',None) or {})
        if self.hand_scope_general():
            text='Whole video: these hands are for every element.'
            if own: text+=f' This element keeps its own: {", ".join(own)}.'
        else:
            text=('This element: changes here are for this element only.'
                  +(f' Its own: {", ".join(own)}.' if own else ' It follows the whole video now.'))
        self.hand_scope_note.setText(text)
        if hasattr(self,'hand_scope_reset'):
            self.hand_scope_reset.setVisible(bool(own) and not self.hand_scope_general())

    def settings_state(self):
        from projects import widget_value
        state={name:widget_value(getattr(self,name)) for name in self.PROJECT_SETTINGS}
        self.hand_scope_effective(state)         # exp.72: the element's own hands, else the video's
        state['audio_path']=self.audio_path
        state['paint_hand_path']=self.paint_hand_path
        state['eraser_hand_path']=getattr(self,'eraser_hand_path',None)       # exp.192
        state.update(self.sound_files)
        state['paint_hand_tip']=self.paint_hand_tip
        state['move_hand_path']=getattr(self,'move_hand_path',None)
        state['background_color']=getattr(self,'background_color',None)
        if getattr(self,'background_pieces',None):
            import copy
            state['background_pieces']=copy.deepcopy(self.background_pieces)    # exp.207: Background row
        if getattr(self,'video_end',None) and len(self.scenes)>1:
            state['video_end']=float(self.video_end)          # exp.230
        return state

    # ------------------------------------------------- voiceover, timing
    def load_audio(self):
        import audio_track
        name,_=QFileDialog.getOpenFileName(self,'Load voiceover or music','',
            'Audio ('+' '.join('*'+t for t in audio_track.AUDIO_TYPES)+')')
        if name: self.set_audio(self.keep_in_library('audio',name))

    def remove_audio(self):
        self.set_audio(None)

    def audio_dropped(self,path):
        """An audio file was dropped on the timeline."""
        self.set_audio(self.keep_in_library('audio',path))
        self.status.setText(f'Audio track added: {Path(path).name}. Drag it on the timeline to choose when it starts.')

    def set_stage_seconds(self,key,seconds):
        """A clip edge was dragged on the timeline."""
        if key=='draw':
            if not self.duration.isEnabled(): return
            self.duration.setValue(seconds*self.speed.value())
        elif key=='paint':
            (self.image_duration if self.is_image_artwork() else self.color_fade).setValue(seconds)
        elif key=='hold':
            # The hold clip shows the colour hold plus the pause after the element (and, since
            # exp.176/181, the time the hand takes to go back, which is not a setting here).
            seconds=max(0.,seconds-getattr(self.stage_timeline,'hold_extra',0.))
            if self.options().get('final_image') is not None:
                self.color_hold.setValue(max(0.,seconds-self.pause_after.value()))
            else:
                self.pause_after.setValue(seconds)
        elif key=='erase':
            self.erase_time.setValue(seconds)

    def timeline_audio(self):
        """The voiceover/music clip for the timeline lane."""
        if not self.audio_path or not self.audio_seconds: return None
        import audio_track
        return dict(start=self.audio_offset.value(),seconds=self.audio_seconds,
                    name=Path(self.audio_path).stem,envelope=audio_track.envelope(self.audio_path))

    def set_audio(self,path,refresh=True):
        import audio_track
        self.audio_path=str(path) if path else None
        self.audio_seconds=audio_track.duration(path) if path else None
        if self.preview_sound is not None: self.preview_sound.stop()
        if path:
            length=f'{self.audio_seconds:.1f} s' if self.audio_seconds else 'length unknown'
            self.audio_note.setText(f'{Path(path).name}  •  {length}')
        else:
            self.audio_note.setText('No audio track')
        self.remove_audio_button.setEnabled(bool(path))
        self.fit_audio_button.setEnabled(bool(path and self.audio_seconds))
        self.note_change()
        if refresh: self.refresh()

    def timing_parts(self):
        """Current stage times (seconds actually played) of the stages that are on."""
        options=self.options()
        image=self.is_image_artwork()
        paint_only=image and self.image_animation.currentIndex()==1
        painting=options['final_image'] is not None
        return dict(draw=0. if paint_only else options['duration'],
                    paint=options['fade_duration'] if painting else 0.,
                    hold=options['hold_duration'] if painting else 0.,
                    erase=options['erase']['seconds'] if options.get('erase') else 0.)

    def apply_timing(self,times):
        image=self.is_image_artwork()
        widgets=[(self.duration,times['draw']*self.speed.value()),
                 (self.image_duration if image else self.color_fade,times['paint']),
                 (self.color_hold,times['hold']),(self.erase_time,times['erase'])]
        for widget,value in widgets:
            if value>0 or widget is self.color_hold:
                widget.blockSignals(True); widget.setValue(value); widget.blockSignals(False)
        self.refresh()

    def auto_timing(self):
        """Times from the drawing (or fitted to the voiceover when one is loaded)."""
        if not self.drawing: return
        import auto_timing
        current=self.timing_parts()
        image=self.is_image_artwork()
        times=auto_timing.suggest(self.drawing,paint=current['paint']>0,erase=current['erase']>0,
                                  image=image,paint_only=image and self.image_animation.currentIndex()==1)
        note='Auto timing: '
        if self.audio_path and self.audio_seconds:
            target=self.audio_seconds+self.audio_offset.value()
            times,reached=auto_timing.fit(times,target)
            note+=f'fitted to the audio ({target:.1f} s)' if reached else 'the audio is longer than the longest possible animation'
        else:
            note+='{:.1f} s in total'.format(sum(times.values()))
        self.apply_timing(times)
        self.status.setText(note)

    def fit_to_audio(self):
        if not self.drawing or not self.audio_seconds: return
        import auto_timing
        target=self.audio_seconds+self.audio_offset.value()
        times,reached=auto_timing.fit(self.timing_parts(),target)
        self.apply_timing(times)
        self.status.setText(f'Animation fitted to the audio: {target:.1f} s' if reached else
                            'The audio is longer than the longest possible animation; times set to their maximum.')

    def preview_camera(self,options):
        """Camera path for the preview, planned once per timing/drawing change."""
        zoom=options.get('camera_zoom',1.)
        if zoom<=1.0001: return None
        key=(id(self.drawing),len(self.drawing.strokes),zoom,
             repr({k:v for k,v in options.items() if isinstance(v,(int,float,str,tuple)) and k not in ('width','height')}),
             repr(options.get('erase') and {k:v for k,v in options['erase'].items() if k!='image'}),
             options.get('final_image') is not None)
        if key!=self._camera_key:
            from frame_render import camera_for
            self._camera_path=camera_for(self.drawing,options,zoom,rate=20.)
            self._camera_key=key
        return self._camera_path

    def options(self,overrides=None):
        from export_job import options_from_settings
        image_source=self.is_image_artwork()
        settings=self.settings_state()
        if overrides: settings.update(overrides)
        source=self.image_result.image if image_source and self.image_result else None
        if source is not None and getattr(self,'_look_fast',False) and not self.all_scenes():
            source=self._look_small(source,self.PREVIEW_WIDTH)       # exp.181: while a slider moves, a smaller copy
        options=options_from_settings(
            settings,self.drawing,
            color_image=None if image_source else self.final_image,hand=self.hand,
            image_source=source,
            image_mode=image_source)
        if not image_source and getattr(self.drawing,'svg_has_fill',False) and self.use_color.isChecked() and not self.color_path:
            from svg_appearance import render_appearance
            import picture_look
            options['final_image'],options['display_image']=picture_look.pictures(
                render_appearance(self.drawing,max(options['width'],options['height'])),settings)
        return options

    # ------------------------------------------------------------ preview
    PREVIEW_WIDTH=960
    PREVIEW_FPS=30                    # playback shows the frames the export will have
    FRAME_BUDGET=600*1024*1024        # memory for ready-made preview frames

    def _view_token(self):
        """Things that change the picture without a settings signal."""
        d=self.drawing
        return (id(d),id(getattr(d,'strokes',None)),len(getattr(d,'strokes',()) or ()),self.scene_index,
                self.all_scenes(),self.source_type.currentIndex(),id(self.final_image),
                self.hand.cacheKey() if self.hand is not None else None,len(self.scenes))

    def schedule_refresh(self,*args):
        """Redraw soon, at most every 40 ms (for controls that are dragged)."""
        if not hasattr(self,'_soon_timer'):
            self._soon_timer=QTimer(self); self._soon_timer.setSingleShot(True)
            self._soon_timer.setInterval(40); self._soon_timer.timeout.connect(self.refresh)
        if getattr(self,'_suspend_refresh',False): return
        if not self._soon_timer.isActive(): self._soon_timer.start()

    def schedule_hand_refresh(self,*args):
        """Coalesce rapid hand/grip/size edits before rebuilding the expensive preview."""
        if getattr(self,'_suspend_refresh',False): return
        if not hasattr(self,'_hand_preview_timer'):
            self._hand_preview_timer=QTimer(self)
            self._hand_preview_timer.setSingleShot(True)
            self._hand_preview_timer.setInterval(180)
            self._hand_preview_timer.timeout.connect(self.refresh)
        self._hand_preview_timer.start()  # restart: only the final edit is rendered

    def clear_frames(self):
        """Something changed: work out the view again. Ready-made frames stay in the
        segment cache; only segments whose fingerprint changed are drawn again."""
        self._memo={}               # whole-video lengths and the edited element's options
        self._prerender_next=0
        if hasattr(self,'prerender_timer'): self.prerender_timer.stop()

    # ------------------------------------------------- segment fingerprints
    def _token(self,obj):
        """A number for this exact object while it is kept (ids are reused, tokens not)."""
        if obj is None: return None
        entry=self._fp_tokens.get(id(obj))
        if entry is not None and entry[0] is obj: return entry[1]
        if len(self._fp_tokens)>400:
            alive={id(s['state']) for s in self.scenes if s.get('state') is not None}
            alive|={id(self.drawing),id(getattr(self,'image_result',None))}
            self._fp_tokens={k:v for k,v in self._fp_tokens.items() if k in alive}
        self._fp_counter+=1
        self._fp_tokens[id(obj)]=(obj,self._fp_counter)
        return self._fp_counter

    def edited_fingerprint(self):
        """Everything that changes how the element being edited looks."""
        memo=self.__dict__.setdefault('_memo',{})
        if 'edited_fp' in memo: return memo['edited_fp']
        d=self.drawing
        strokes=tuple((len(s.points),s.points[0] if s.points else None,s.points[-1] if s.points else None,
                       getattr(s,'pace',1.),getattr(s,'pause',0.),bool(getattr(s,'reversed',False)),
                       getattr(s,'color',None),getattr(s,'width',None))
                      for s in (getattr(d,'strokes',()) or ()))
        fp=('edit',self.edited_key(),self._token(d),hash(strokes),
            self.final_image.cacheKey() if getattr(self,'final_image',None) is not None else None,
            self._token(getattr(self,'image_result',None)),
            self.hand.cacheKey() if self.hand is not None else None,
            getattr(d,'pen_ease',None),
            # How the colours are painted: the painting order (Line order → Painting)
            # and the AI parts. Without them, playback reused frames painted the old way.
            tuple(getattr(d,'paint_part_order',None) or ()),getattr(d,'ai_parts_digest',None),
            repr(getattr(d,'paint_circles',None) or ()),
            # exp.16: a text's ink colour and effects (they change no stroke)
            getattr(d,'font_color',None),repr(getattr(d,'text_effects',None)))
        memo['edited_fp']=fp
        return fp

    # Ready frames are kept under a fingerprint of what they show. Since exp.103 an
    # element's part of it is its "revision": a random name saved with the project
    # that changes only when the element really changes. The same element therefore
    # has the same fingerprint while it is edited and while it is not, after switching
    # elements, after "This element" / "Whole video", and in the next session (so
    # "Keep the render after closing" works). Before, it used numbers that only lived
    # for one session and changed when an element was opened or left: the render
    # turned red again for no reason.
    @staticmethod
    def new_rev():
        import uuid
        return uuid.uuid4().hex[:16]

    def scene_rev(self,k):
        scene=self.scenes[k]
        if not scene.get('uid'): scene['uid']=self.new_rev()
        if not scene.get('rev'): scene['rev']=self.new_rev()
        return scene['uid'],scene['rev']

    def current_rev(self):
        """The edited element's revision: a new one whenever what it shows changes."""
        uid,rev=self.scene_rev(self.scene_index)
        if getattr(self,'_rev_hold',False):
            # HENRY II (the owner: "Keep the render" never worked): while an element is being
            # loaded (opening a project, switching elements) it is half there and looked changed,
            # so it got a new revision and none of its kept frames were found again. Its saved
            # revision holds; the loaded element is compared from when loading is done.
            return uid,rev
        fp=self.edited_fingerprint()
        seen=getattr(self,'_rev_fp',None)
        if seen is None:
            self._rev_fp=fp                   # just opened: the revision it was saved with
        elif seen!=fp:
            self._rev_fp=fp
            rev=self.scenes[self.scene_index]['rev']=self.new_rev()
        return uid,rev

    def hand_digest(self):
        """The drawing hand by its pixels (stays the same from session to session)."""
        hand=self.hand
        if hand is None or hand.isNull(): return None
        cached=getattr(self,'_hand_digest',None)
        if cached and cached[0]==hand.cacheKey(): return cached[1]
        import hashlib
        from PySide6.QtGui import QImage
        image=hand.convertToFormat(QImage.Format.Format_ARGB32)
        digest=hashlib.sha1(bytes(image.constBits())[:image.sizeInBytes()]).hexdigest()[:16]
        self._hand_digest=(hand.cacheKey(),digest)
        return digest

    def element_fingerprint(self,k):
        uid,rev=self.current_rev() if k==self.scene_index else self.scene_rev(k)
        return ('el',uid,rev,self.hand_digest(),self.preview_background.currentText(),
                repr(getattr(self,'background_color',None)),self.hand_rest_settings(k),
                # exp.205 (the user: every way of moving looked the same): the element's own glide
                # (how long, how it moves) is part of its frames; the old ones were shown.
                repr(self.scenes[k].get('glide')) if 0<=k<len(self.scenes) else None,
                repr(self.scenes[k].get('glide_path')) if 0<=k<len(self.scenes) else None,   # exp.217
                tuple(bool(s.get('hand_link')) for s in self.scenes),          # exp.210: linked hands
                tuple((s.get('hand_flow'),repr(s.get('hand_end')),repr(s.get('hand_start')),s.get('hand_begin'),s.get('_motion_cut')) for s in self.scenes),   # exp.218/38/40/44
                (bool(self.scenes[k].get('art_off')),bool(self.scenes[k].get('hand_off'))) if 0<=k<len(self.scenes) else None)

    def hand_rest_settings(self,k=None):
        """exp.143: the hand waiting in a corner (exp.72: element k's own, else the video's)."""
        if not hasattr(self,'hand_rest'): return {}
        return dict(hand_rest=bool(self.hand_value('hand_rest',k)),hand_rest_corner=self.hand_value('hand_rest_corner',k),
                    hand_rest_travel=float(self.hand_value('hand_rest_travel',k)),
                    hand_under=self.hand_under.isChecked() if hasattr(self,'hand_under') else False)

    def hand_video(self,k):
        """exp.147: render options for the Hand row: its clips (the hand slides out of the
        picture and back) and where element k starts in the whole video."""
        import camera_clips
        import stickers
        sig=camera_clips.hand_signature([c for c in getattr(self,'cameras',()) if not c.get('off')]+self.eraser_hand_clips()
                                        +stickers.park_clips(self.overlays),                 # exp.44
                                        self.hand_starts())                # exp.236
        if not sig: return {}
        start=0.
        if k is not None:
            try:
                start=self.timeline_layout().items[k].start if self.all_scenes() else (self.element_start() if len(self.scenes)>1 else 0.)
            except Exception:
                start=0.
        return dict(hand_away=sig,hand_video_start=start)

    def hand_starts(self):
        """exp.236: (start, way in seconds) of the elements' hands on the timeline (the way in: the
        element's own, or the Hand panel's)."""
        try:
            if len(self.scenes)<2 or not self.any_hand_rest():
                return ()
            hidden=self.hidden_elements()
            import scenes as _scenes
            out=list(_scenes.camera_changes(self.scenes,self.timeline_layout(),hidden))     # exp.64
            for it in self.timeline_layout().items:
                s=self.scenes[it.k]
                if it.k in hidden or s.get('hand_off') or s.get('art_off') or not self.hand_value('hand_rest',it.k): continue
                default=float(self.hand_value('hand_rest_travel',it.k))
                glide=s.get('glide') or ()
                lead=float(glide[0]) if glide and float(glide[0] or 0)>0 else default
                out.append((round(it.start,4),round(lead,4)))
            return tuple(out)
        except Exception:
            return ()

    def eraser_hand_clips(self):
        """exp.186: while an Eraser clip works on the page being shown, the waiting hand goes down."""
        import eraser_clips, timeline_render
        items=eraser_clips.clips(getattr(self,'overlays',()))
        if not items or not self.all_scenes(): return []
        try:
            lay=self.timeline_layout()
            return eraser_clips.hand_leaves(items,[dict(uid=s.get('uid')) for s in self.scenes],
                                            self.board_frames(),lambda sec: timeline_render.page_of(lay,sec))
        except Exception:
            return []

    def sticker_hand_marks(self):
        """exp.30 (the user: the same yellow line as the elements): each sticker drawn by the hand:
        (start of its way in, way in, drawing, way back, its id), whole-video seconds."""
        import stickers
        out=[]
        for o in self.visible_titles():
            if o.get('kind')!='sticker': continue
            span=stickers.busy(o)
            if span is None: continue
            lead,tail=stickers.ways(o)
            out.append((span[0],lead,max(.05,float(o.get('draw_seconds',.8))),tail,o['id']))
        return out

    def edit_sticker_hand(self,oid):
        """exp.31/32 (the user: the same logic and the same window as an element's hand): a
        sticker's hand ways, in the shared Hand window."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        import stickers
        item=self.find_overlay(oid)
        if item is None or item.get('kind')!='sticker': return
        if not stickers.hand_mode(item):
            self.status.setText('This sticker draws itself: set Appears to a Hand choice first.'); return
        lead,tail=stickers.ways(item)
        ui=self.hand_ways_dialog(f'Hand way in and back: {item.get("name","sticker")}',
                                 dict(go=lead,back=tail,how_in=item.get('hand_in_style'),how_out=item.get('hand_out_style'),
                                      bend_in=item.get('hand_in_bend'),bend_out=item.get('hand_out_bend'),
                                      paths={w:k for w,k in (('in',item.get('hand_in_path')),('out',item.get('hand_out_path'))) if k},
                                      start='below' if item.get('hand_way')=='Comes in and leaves' else item.get('hand_begin'),
                                      end='below' if item.get('hand_way')=='Comes in and leaves' else item.get('hand_flow'),
                                      # exp.65 (menu audit: the panel's "Comes in and leaves" was not in this window)
                                      starts=(('Where the hand is (from its last spot)',None),
                                              ('Free beginning: where you put it (Edit path: drag the green dot)','free'),
                                              ('Comes in from below the picture (and leaves below)','below')),
                                      ends=((BACK_TO_CORNER,None),
                                            ('Free ending: where you put it (Edit path: drag the red dot)','free'),
                                            ('Leaves below the picture (it came in from below)','below'))),   # exp.44
                                 lambda which,style,bend,keys: self.edit_sticker_path(item,which,style,bend,keys))
        dialog,form=ui['dialog'],ui['form']
        starts,ends=ui['starts'],ui['ends']
        def paired(source,other):
            # in from below goes out below: the two choices go together
            def follow(*_):
                below=source.currentData()=='below'
                if below and other.currentData()!='below': other.setCurrentIndex(other.findData('below'))
                elif not below and other.currentData()=='below': other.setCurrentIndex(0)
            return follow
        starts.currentIndexChanged.connect(paired(starts,ends)); ends.currentIndexChanged.connect(paired(ends,starts))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        self._ways_item=item.get('id')
        try:
            accepted=dialog.exec()==QDialog.DialogCode.Accepted
        finally:
            self._ways_item=None
        if not accepted: return
        self.record_structure('sticker hand')
        # exp.65: from below and out below (was the panel's "Comes in and leaves")
        item['hand_way']='Comes in and leaves' if ui['starts'].currentData()=='below' else 'Rests in its corner'
        # exp.44: Starts / Ends, and the dots dragged in Edit path
        if ui['starts'].currentData()=='free': item['hand_begin']='free'
        else: item.pop('hand_begin',None)
        if ui['ends'].currentData()=='free':
            item['hand_flow']='free'
            if self._free_end_pending is not None: item['hand_end']=list(self._free_end_pending)
        else:
            item.pop('hand_flow',None)
        moved,self._start_pending=self._start_pending,None
        self.apply_start_move(moved)
        item.update(hand_in=round(ui['go'].value(),2),hand_out=round(ui['back'].value(),2),
                    hand_in_style=ui['how_in'].currentText(),hand_out_style=ui['how_out'].currentText(),
                    hand_in_bend=ui['bend_in'].currentText(),hand_out_bend=ui['bend_out'].currentText(),
                    hand_in_path=ui['paths'].get('in'),hand_out_path=ui['paths'].get('out'))
        # exp.70 (the user: added seconds go to the right): the clip keeps its start and grows
        # when its hand needs longer than it lasts (the finished sticker is still seen)
        need=stickers.ways(item)[0]+max(.05,float(item.get('draw_seconds',.8)))+.5
        if item.get('clip_v2') and float(item.get('duration',3))<need: item['duration']=round(need,2)
        self.place_hand_sticker(item)            # longer ways: it still waits for the drawing hand
        self.project_changes.mark_changed(); self.refresh(); self.sync_camera_timeline()

    def sticker_view_at(self,item,t,W,H):
        """exp.36: (picture of the video at t without any sticker hand, to_screen) for a sticker's
        Edit path: its page as the camera shows it then, so the dots are where its line is."""
        import timeline_render
        from timeline_model import state_at
        to_screen=lambda x,y:(x,y)
        image=None
        if self.all_scenes() and len(self.scenes)>1:
            try:
                top,low=self.titles_split(t)
                def plain(o):
                    o=dict(o,drawing='Animated')          # no hand in the picture (the window shows its own)
                    if o.get('id')==item.get('id'):        # this sticker whole, so its line shows
                        d=max(.05,float(o.get('draw_seconds',.8)))
                        o.update(start=t-d-.01,duration=max(float(o.get('duration',3)),d+.5),effect_in='None')
                    return o
                # exp.70 (the user: the hand did not follow the path; the red dot was outside the
                # video): with elements on tracks every sticker is in the frame (exp.168), so the
                # frame gets them without hands too, and the sticker's page is its own
                image=self.timeline_frame(state_at(self.timeline_layout(),t),W,H,t,titles=[plain(o) for o in low])
                placed=self.text_view(t,W,H)
                shown=[plain(o) for o in top]
                if placed is not None:
                    frames,place,view=placed
                    image=timeline_render.paint_texts(image,shown,t,frames,place,view)
                    mine=next((o for o in list(top)+list(low) if o.get('id')==item.get('id')),None)
                    k=min(max(0,int((mine or item).get('_page',0) or 0)),len(frames)-1)
                    x,y,rw,rh=place(frames[k],view,W,H)
                    to_screen=lambda px,py,x=x,y=y,rw=rw,rh=rh:(x+px*rw/W,y+py*rh/H)
                else:
                    image=timeline_render.paint_texts(image,shown,t)
            except Exception as exc:
                import applog; applog.error('Sticker path picture',exc); image=None
        if image is None:
            frame=self.canvas.frame
            if frame is None or frame.isNull(): return None,to_screen
            image=frame.scaled(W,H)
        return image,to_screen

    def edit_sticker_path(self,item,which,style,bend,keys):
        """exp.31/36: Edit path for a sticker's way in / back, on the video at the moment its line
        starts / ends (the dots where its line really is, through the camera)."""
        from PySide6.QtWidgets import QDialog
        from glide_path_dialog import GlidePathDialog
        import stickers, frame_render
        W=960; H=round(W*self.board_aspect())
        start=stickers.draw_start(item); draw=max(.05,float(item.get('draw_seconds',.8)))   # exp.70
        image,to_screen=self.sticker_view_at(item,start if which=='in' else start+draw,W,H)
        if image is None:
            self.status.setText('Edit path: there is no picture in the preview.'); return False
        home,first,last=(to_screen(*p) for p in stickers.way_ends(item,W,H))
        if item.get('_home_screen'):                       # exp.43: where the hand really is
            home=(float(item['_home_screen'][0])*W,float(item['_home_screen'][1])*H)
        # exp.44: in the Hand window its Starts / Ends choices count before OK
        mine=getattr(self,'_ways_item',None)==item.get('id')
        free_begin=getattr(self,'_free_begin_chosen',False) if mine else item.get('hand_begin')=='free'
        free_end=getattr(self,'_free_ending_chosen',False) if mine else item.get('hand_flow')=='free'
        end=home
        if item.get('_back_screen'):                       # exp.64: back to the corner then
            end=(float(item['_back_screen'][0])*W,float(item['_back_screen'][1])*H)
        if free_end and item.get('hand_end') and item.get('hand_way')!='Comes in and leaves':
            end=to_screen(float(item['hand_end'][0])*W,float(item['hand_end'][1])*H)
        a,b=(home,first) if which=='in' else (last,end)
        preset=frame_render.preset_keyframes(a,b,style,(W/2.,H/2.),bend)
        dialog=GlidePathDialog(self,image,a,b,keys,preset,style,
                               f'Hand path: {item.get("name","sticker")}, '+('to the drawing' if which=='in' else 'back'))
        h=stickers._HAND
        if h: dialog.canvas.hand=(h['image'],h['anchor'],W*h['scale'])
        x0,y0=to_screen(0.,0.); x1,y1=to_screen(float(W),float(H))
        place=(x0,y0,x1-x0,y1-y0)                         # its page on the screen
        source=None
        if item.get('hand_way')=='Comes in and leaves':
            note=self.sticker_note(item)
        elif which=='in':
            span=stickers.busy(item)
            source=self.green_of(span[0]-1e-3,bool(item.get('_home_outside')),free_begin,('sticker_own',item.get('id')))
            dialog.canvas.movable_start=source[2]
            note=source[3]
        else:
            dialog.canvas.movable_end=item.get('hand_way')!='Comes in and leaves' or bool(mine)    # the owner
            note=('Free ending: drag the red dot to where the hand ends (it stays there; the next hand starts there).'
                  if free_end else 'The hand goes back to where it waits. Drag the red dot for your own spot (Ends '
                                   'becomes Free ending).')
        if note:
            label=QLabel(note); label.setWordWrap(True); label.setObjectName('muted')
            dialog.layout().insertWidget(1,label)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return False
        snap=dict(size=(W,H),place=place)
        if source is not None and source[2] and tuple(dialog.canvas.a)!=tuple(a):
            pending=self.start_move(snap,source[0],source[1],dialog.canvas.a)
            if mine: self._start_pending=pending
            else:
                self.record_structure('sticker hand start'); self.apply_start_move(pending)
        if which=='out' and (free_end or GlidePathDialog.last_moved[1]):
            bx,by=dialog.canvas.b
            spot=(round((bx-x0)/max(1.,x1-x0),4),round((by-y0)/max(1.,y1-y0),4))
            if mine: self._free_end_pending=spot
            else:
                self.record_structure('sticker hand end'); item.update(hand_flow='free',hand_end=list(spot))
        if not mine:
            self._memo={}; self.settle_hands(); self.refresh()
        return dialog.keyframes()

    @staticmethod
    def sticker_note(item):
        """exp.43: what the green dot of a sticker's hand is."""
        if item.get('hand_way')=='Comes in and leaves':
            return 'This sticker\'s hand comes in from below and leaves the same way.'
        if item.get('_home_outside'):
            return ('The hand is outside the picture here, so it comes in from below the middle. Drag the green '
                    'dot to choose where it comes from (it goes back there too).')
        if item.get('_home_screen'):
            return ('The green dot is where the hand is when this sticker starts. When done it goes back to '
                    'where the hand waits then (the corner of the camera at that moment).')
        return ''

    def hand_marks(self):
        """exp.147: for the Hand row: each element's (start, glide in, drawing, glide back)."""
        if not self.all_scenes() or not self.any_hand_rest():
            return []
        from frame_render import travel_plan
        marks=[]
        try:
            lay=self.timeline_layout(); hidden=self.hidden_elements()
            for it in lay.items:
                if it.k in hidden or self.scenes[it.k].get('camera_step'): continue   # exp.54: no hand there
                drawing,opts,_,_=self.preview_scene(it.k,960,540)
                plan=travel_plan(drawing,opts)
                if plan is not None:
                    marks.append((it.start,plan[0],plan[1]-plan[5],plan[2],it.k,bool(self.scenes[it.k].get('hand_link'))))
        except Exception:
            return []
        return marks

    def hand_ways_dialog(self,title,values,edit_path,wide=False):
        """exp.32 (the user: one design for the same thing): the Hand window's ways, shared by an
        element's hand and a sticker's: To the drawing / Back, How, Turn, Path. values: go, back,
        how_in, how_out, bend_in, bend_out, paths ({'in': keys, 'out': keys}); edit_path(which,
        style, bend, keys) -> keys / None / False. Returns the dialog, its form and the fields
        (the caller adds its own rows and the OK / Cancel buttons)."""
        from PySide6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QComboBox, QPushButton, QLabel, QCheckBox
        from frame_render import GLIDE_STYLES, GLIDE_BENDS
        dialog=QDialog(self); dialog.setWindowTitle(title)
        dialog.setMinimumWidth(760)              # the same size, whichever hand it is
        if wide:                                 # SPEC-001: the resting hand adds a second column
            from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout
            outer=QVBoxLayout(dialog); columns=QHBoxLayout(); outer.addLayout(columns,1)
            form=QFormLayout(); columns.addLayout(form,1)
        else:
            outer=columns=None
            form=QFormLayout(dialog)
        def number(value):
            box=QDoubleSpinBox(); box.setRange(.1,10.); box.setSingleStep(.1); box.setDecimals(1); box.setSuffix(' s')
            box.setValue(float(value)); return box
        def style(value):
            # exp.37 (the user: "a quick start with a curved way"): its shape and its speed, combined
            return WayStyleBox(value)
        # exp.214 (the user: "make the hand go round in a circle to the next one"): which way it bends
        def bending(value):
            box=QComboBox(); box.addItems(list(GLIDE_BENDS))
            box.setCurrentText(value if value in GLIDE_BENDS else 'Auto')
            box.setToolTip('Which way a Curve, Swoop or Circle bends: Auto chooses for you; Clockwise or '
                           'Anticlockwise always turns that way, whatever the direction of the way.')
            return box
        go=number(values['go']); back=number(values['back'])
        how_in=style(values.get('how_in')); how_out=style(values.get('how_out'))
        bend_in=bending(values.get('bend_in')); bend_out=bending(values.get('bend_out'))
        paths=dict(values.get('paths') or {})
        def sync_custom():
            # the owner: a way with its own path (Edit path) is Custom; Turn only bends the presets
            for which,how,bend in (('in',how_in,bend_in),('out',how_out,bend_out)):
                how.set_custom(which in paths)
                bend.setEnabled(how.isEnabled() and which not in paths)
        def preset_picked(which):
            def picked():
                paths.pop(which,None); sync_custom()
            return picked
        how_in.on_preset=preset_picked('in'); how_out.on_preset=preset_picked('out')
        tip=('How the hand moves on its way: its shape and its speed, in any combination. Shape: '
             'Straight; Curve: a gentle arc; Swoop: a big sweep through the picture; Circle: round in half '
             'a circle. Speed: Smooth eases out and gently into place; Steady: the same speed all the way; '
             'Quick start: darts off, then arrives slowly; Slow start: leaves slowly, then hurries; '
             'Overshoot: goes past the spot and comes back. Turn: which way Curve, Swoop and Circle bend.')
        form.addRow(help_label('To the drawing','How long the hand takes to go from its corner to the first line.'),go)
        form.addRow(help_label('How',tip),how_in)
        form.addRow(help_label('Turn',tip),bend_in)
        # exp.217 (the user: keyframes in the trajectory): shape the way by hand
        def path_button(which):
            button=QPushButton('Edit path'); button.setObjectName('subtle')      # exp.219: just its name
            def clicked():
                keys=edit_path(which,how_in.currentText() if which=='in' else how_out.currentText(),
                               bend_in.currentText() if which=='in' else bend_out.currentText(),paths.get(which))
                if keys is not False:
                    if keys: paths[which]=keys
                    else: paths.pop(which,None)
                    from glide_path_dialog import GlidePathDialog
                    if which=='out' and GlidePathDialog.last_moved[1] and ends.findData('free')>=0:
                        ends.setCurrentIndex(ends.findData('free'))     # the owner: the red dot was dragged
                    sync_custom()
            button.clicked.connect(clicked)
            button.setToolTip('Drag keyframes on the video to give this way its own path (the chosen way '
                              'gives the first keyframes and its speed).')
            return button
        in_path=path_button('in')
        form.addRow(help_label('Path','Your own path for this way, with keyframes.'),in_path)
        # exp.44 (the user: where it starts and where it ends are their own choices): Starts
        starts=QComboBox()
        for label,data in values.get('starts') or (('Where the hand is (from its last spot)',None),
                                                    ('Free beginning: where you put it (Edit path: drag the green dot)','free')):
            starts.addItem(label,data)
        starts.setCurrentIndex(max(0,starts.findData(values.get('start'))))
        starts.setToolTip('Where the hand is: it comes from its last spot (where it waits, where the way before '
                          'ended, where a Hand motion left it). Free beginning: you choose (Edit path: drag the '
                          'green dot); the hand waits there before, so it never jumps.')
        form.addRow(help_label('Starts','Where this way starts: where the hand is, or where you put it.'),starts)
        # exp.65 (menu audit: it said "its corner" whatever Ends said): where it goes is Ends
        # the owner: going out is a choice (click it or not), the same in every Hand window
        out_on=None
        if 'out' in values:
            out_on=QCheckBox('Back'); out_on.setChecked(values.get('out') is not False)
            out_on.setToolTip('Ticked: the hand goes back (or out) at the end. Not ticked: it stays where it is.')
            form.addRow(out_on,back)
        else:
            form.addRow(help_label('Back','How long the way back takes after drawing (where it ends: Ends, below).'),back)
        form.addRow(help_label('How ',tip),how_out)
        form.addRow(help_label('Turn ',tip),bend_out)
        out_path=path_button('out')
        form.addRow(help_label('Path ','Your own path for the way back, with keyframes.'),out_path)
        ends=QComboBox()                          # exp.44: Ends (was "At the corner")
        for label,data in values.get('ends') or ((BACK_TO_CORNER,None),
                                                  ('Free ending: where you put it (Edit path: drag the red dot)','free')):
            ends.addItem(label,data)
        ends.setCurrentIndex(max(0,ends.findData(values.get('end'))))
        ends.setToolTip('Back to its corner: after drawing it goes back to its corner (of the camera at that '
                        'moment) and waits there; if a Hand motion moved the waiting hand, back to where that left '
                        'it. Through / Near the corner (drawings): '
                        'only when the next hand starts the moment this one is back, the two ways become one '
                        'movement. Stays where it finished (drawings): no way back, the next drawing\'s hand starts '
                        'there. Free ending: the way back ends where you put it (Edit path of the way back: drag the '
                        'red dot); the hand stays there and the next hand starts there. Leaves below (stickers): out '
                        'of the picture, as it came in.')
        form.addRow(help_label('Ends','Where the way back ends.'),ends)
        if out_on is not None:
            def out_switched(*_):
                for w_ in (back,how_out,bend_out,out_path,ends): w_.setEnabled(out_on.isChecked())
                sync_custom()
            out_on.toggled.connect(out_switched); out_switched()
        # exp.69 (the user: add the little explanations): what the chosen Starts / Ends will do
        start_note=QLabel(); start_note.setWordWrap(True); start_note.setObjectName('panelHint')
        end_note=QLabel(); end_note.setWordWrap(True); end_note.setObjectName('panelHint')
        def explain(*_):
            start_note.setText(START_NOTES.get(starts.currentData(),''))
            if out_on is not None and not out_on.isChecked():
                end_note.setText(values.get('stay_note') or END_NOTES['link'])
            else:
                end_note.setText(END_NOTES.get(ends.currentData(),''))
        starts.currentIndexChanged.connect(explain); ends.currentIndexChanged.connect(explain); explain()
        if out_on is not None: out_on.toggled.connect(explain)
        row=form.getWidgetPosition(starts)[0]
        form.insertRow(row+1,'',start_note)
        form.addRow('',end_note)
        # Edit path needs to know (before OK) which dots may be dragged
        self._free_begin_chosen=starts.currentData()=='free'
        self._free_ending_chosen=ends.currentData()=='free'
        starts.currentIndexChanged.connect(lambda *_: setattr(self,'_free_begin_chosen',starts.currentData()=='free'))
        ends.currentIndexChanged.connect(lambda *_: setattr(self,'_free_ending_chosen',ends.currentData()=='free'))
        self._free_end_pending=None; self._start_pending=None
        sync_custom()
        return dict(sync_custom=sync_custom,dialog=dialog,form=form,go=go,back=back,how_in=how_in,how_out=how_out,
                    bend_in=bend_in,bend_out=bend_out,paths=paths,out_path=out_path,starts=starts,ends=ends,
                    start_note=start_note,end_note=end_note,outer=outer,columns=columns,out_on=out_on,in_path=in_path)

    def edit_hand_glide(self,k):
        """exp.163 (the user): click an element's bar on the Hand row: how long the hand takes to
        go from its corner to the drawing, and to go back."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QDoubleSpinBox
        if not 0<=k<len(self.scenes): return
        glide=tuple(self.scenes[k].get('glide') or (0.,0.))+('Smooth','Smooth')
        settings={'hand_glide_in':glide[0],'hand_glide_out':glide[1]}
        from frame_render import GLIDE_STYLES
        from PySide6.QtWidgets import QComboBox
        def style(value):
            # exp.37 (the user: "a quick start with a curved way"): its shape and its speed, combined
            return WayStyleBox(value)
        default=float(self.hand_value('hand_rest_travel',k))
        stored=tuple(self.scenes[k].get('glide') or ())
        paths=dict(self.scenes[k].get('glide_path') or {})
        ui=self.hand_ways_dialog(f'Hand way in and back: element {k+1}',
                                 dict(go=float(settings.get('hand_glide_in') or 0) or default,
                                      back=float(settings.get('hand_glide_out') or 0) or default,
                                      how_in=glide[2],how_out=glide[3],
                                      bend_in=stored[4] if len(stored)>4 else 'Auto',
                                      bend_out=stored[5] if len(stored)>5 else 'Auto',paths=paths,
                                      start=self.scenes[k].get('hand_begin'),
                                      end=self.scenes[k].get('hand_flow'),
                                      # the owner: going back is a tick box in every Hand window (not
                                      # ticked = it stays where it finished; was the Ends choice)
                                      out=not self.scenes[k].get('hand_link'),
                                      ends=((BACK_TO_CORNER,None),('Through the corner, without stopping','exact'),
                                            ('Near the corner, without stopping','near'),
                                            ('Free ending: where you put it (Edit path: drag the red dot)','free'))),
                                 lambda which,style,bend,keys: self.edit_glide_path(k,which,style,bend,keys))
        dialog,form=ui['dialog'],ui['form']
        go,back,how_in,how_out,bend_in,bend_out=(ui[x] for x in ('go','back','how_in','how_out','bend_in','bend_out'))
        paths,out_path=ui['paths'],ui['out_path']
        # exp.210 (the user): link this hand to the next one: no way back to the corner, the
        # next element's hand starts from where this one finished, in one movement.
        # exp.65 (menu audit): that is the Ends choice "Stays where it finished" (was a checkbox)
        flow=ui['ends']; starts=ui['starts']        # exp.44: Starts / Ends rows of the shared window
        out_on=ui['out_on']                         # not ticked: it stays where it finished (linked)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        accepted=dialog.exec()==QDialog.DialogCode.Accepted
        self._free_ending_chosen=False; self._free_begin_chosen=False
        if not accepted: return
        self.record_structure('hand glide')
        if starts.currentData()=='free': self.scenes[k]['hand_begin']='free'      # exp.44
        else: self.scenes[k].pop('hand_begin',None)
        if flow.currentData()=='free' and self._free_end_pending is not None:
            self.scenes[k]['hand_end']=list(self._free_end_pending)      # exp.38: where the hand ends
        moved,self._start_pending=getattr(self,'_start_pending',None),None
        self.apply_start_move(moved)                 # exp.39-41: the green dot was dragged
        self.scenes[k]['glide']=(round(go.value(),2),round(back.value(),2),how_in.currentText(),how_out.currentText(),
                                 bend_in.currentText(),bend_out.currentText())
        if paths: self.scenes[k]['glide_path']=paths
        else: self.scenes[k].pop('glide_path',None)
        linked_now=not out_on.isChecked()
        if flow.currentData() and not linked_now: self.scenes[k]['hand_flow']=flow.currentData()
        else: self.scenes[k].pop('hand_flow',None)
        if linked_now: self.scenes[k]['hand_link']=self.scenes[k].get('hand_link') or True
        else: self.scenes[k].pop('hand_link',None)
        self.project_changes.mark_changed()
        self.__dict__.pop('_memo',None); self._scene_cache={}
        # exp.22: the elements, hand motions, cameras and texts after it follow its new length in
        # follow_lengths (on the next refresh), like any other change of an element's time
        self.hand_rest_changed()
        self.sync_camera_timeline()

    def glide_snapshot(self,k,which,style=None,bend=None):
        """exp.217/220: the moment of element k's way in / back: dict(image (without the hand),
        a, b (its start and end on the screen), size, hand, style, bend, keys, times), or a
        reason (text) when there is none."""
        import frame_render
        from timeline_model import state_at
        marks=next((m for m in self.hand_marks() if len(m)>4 and m[4]==k),None)
        if marks is None: return 'this element has no hand way in the whole video.'
        start,lead,busy,tail=marks[:4]
        if which=='out' and tail<=0: return 'this hand has no way back (it is linked to the next one).'
        saved=self.scenes[k].get('glide')
        g=list(saved or (0.,0.,'Smooth','Smooth'))+['Smooth','Smooth','Auto','Auto']
        g=g[:6]
        style=style or g[2 if which=='in' else 3] or 'Smooth'; bend=bend or g[4 if which=='in' else 5] or 'Auto'
        g[2 if which=='in' else 3]=style; g[4 if which=='in' else 5]=bend
        t0,t1=(start,start+lead) if which=='in' else (start+lead+busy,start+lead+busy+tail)
        t=(t0+t1)/2.
        W=960; H=round(W*self.board_aspect())
        self.scenes[k]['glide']=tuple(g); self._scene_cache={}; self.__dict__.pop('_memo',None)
        try:
            frame_render._HAND.glide=None
            self.timeline_frame(state_at(self.timeline_layout(),t),W,H,t)
            info=getattr(frame_render._HAND,'glide',None)
            # exp.219: the picture under the path without the hand (the window shows its own)
            had=self.scenes[k].get('hand_off'); self.scenes[k]['hand_off']=True
            self._scene_cache={}; self.__dict__.pop('_memo',None)
            try:
                image=self.timeline_frame(state_at(self.timeline_layout(),t),W,H,t)
            finally:
                if had: self.scenes[k]['hand_off']=had
                else: self.scenes[k].pop('hand_off',None)
        finally:
            self.scenes[k]['glide']=saved; self._scene_cache={}; self.__dict__.pop('_memo',None)
        if info is None or image is None: return 'the hand could not be found at that moment.'
        hand=None
        try:
            _,opts,_,_=self.preview_scene(k,W,H)
            picture=opts.get('hand')
            if picture is not None and not picture.isNull():
                hand=(picture,tuple(opts.get('anchor',(.1,.1))),
                      W*float(opts.get('hand_scale',.18))*float(opts.get('artwork_scale',1.) or 1.))
        except Exception as exc:
            import applog; applog.error('Hand path: the hand',exc)
        keys=(self.scenes[k].get('glide_path') or {}).get(which)
        return dict(k=k,which=which,image=image,a=info['a'],b=info['b'],size=(W,H),hand=hand,style=style,
                    place=info.get('place'),outside=bool(info.get('outside')),     # exp.40
                    bend=bend,keys=[tuple(x) for x in keys] if keys else None,times=(t0,t1),
                    preset=frame_render.preset_keyframes(info['a'],info['b'],style,(W/2.,H/2.),bend))

    def element_hand_spans(self):
        """exp.44: [(k, from, to)] whole-video seconds while each element's hand works (comes in,
        draws, goes back)."""
        from frame_render import hand_window
        out=[]
        try:
            items=self.timeline_layout().items if len(self.scenes)>1 else None
        except Exception:
            items=None
        if items is None:
            if not self.drawing: return out
            w=hand_window(self.drawing,self.options())
            return [(0,0.,float(w[0]) if w else float(self.scene_seconds()))]
        hidden=self.hidden_elements()
        for it in items:
            if it.k in hidden or self.scenes[it.k].get('hand_off') or self.scenes[it.k].get('art_off'): continue
            d,o,_,_=self.preview_scene(it.k,960,540)
            w=hand_window(d,o)
            busy=float(w[0]) if w else min(float(it.length),float(o.get('duration',it.length) or it.length))
            out.append((it.k,float(it.start),float(it.start)+busy))
        return out

    def hand_source_at(self,t):
        """exp.39-44 (the user: the green dot is where the hand really is): what put the hand
        where it is at t: ('motion', clip) a Hand motion that left it there, ('sticker', item) a
        sticker's Free ending, ('end', j) element j's Free ending, ('link', j) where element j
        finished drawing, ('corner', j) element j went back to where the hand waits (j: None
        when no hand worked before)."""
        import camera_clips, stickers
        hands=self.hand_starts()
        entries=[('motion',c,c) for c in getattr(self,'cameras',[]) or [] if c.get('kind')==camera_clips.MOVE and not c.get('off')]
        for clip in stickers.park_clips(self.overlays):
            item=self.find_overlay(clip['sticker'])
            if item is not None: entries.append(('sticker',item,clip))
        parked=None
        for kind,ref,clip in sorted(entries,key=lambda e: float(e[2]['start'])):
            if float(clip['start'])+float(clip['duration'])>t+1e-3: break
            if clip.get('back',True) is not False:
                continue                                 # exp.49: back to where it started (as it was)
            until=camera_clips.parked_until(clip,hands)
            parked=(kind,ref) if until is None or until>t+1e-3 else None
        if parked is not None: return parked
        before=[(end,k) for k,a,end in self.element_hand_spans() if end<=t+1e-3]
        if not before: return 'corner',None
        j=max(before)[1]
        scene=self.scenes[j]
        if scene.get('hand_link') or scene.get('_motion_cut') is not None: return 'link',j   # exp.46: cut way back
        if scene.get('hand_flow')=='free' and scene.get('hand_end'): return 'end',j
        return 'corner',j

    def way_in_source(self,k,t0):
        """exp.39: what put the hand where element k's hand comes from (see hand_source_at)."""
        return self.hand_source_at(t0)

    def green_dot(self,k,snap,free_begin=None):
        """exp.39-44: element k's green dot (where its hand comes from): (kind, ref, movable, note).
        See green_of."""
        if free_begin is None: free_begin=self.scenes[k].get('hand_begin')=='free'
        return self.green_of(snap['times'][0],bool(snap.get('outside')),free_begin,('own',k))

    def green_of(self,t,outside,free_begin,own):
        """exp.44: the green dot of a way that starts at t: what dragging it moves, so the hand
        never jumps: the Hand motion / Free ending that left the hand there; with Free beginning
        ('prev') the way back before it, made a Free ending there; ('own') this way's own start
        when nothing came before or the hand is outside the picture. (kind, ref, movable, note)."""
        kind,ref=self.hand_source_at(t)
        if outside and kind not in ('motion','sticker','end'):
            kind,ref=own                        # exp.40: it comes from outside the picture
        elif free_begin and kind in ('corner','link'):
            kind,ref=('prev',ref) if ref is not None else own
        n=(ref if isinstance(ref,int) else 0)+1
        name=ref.get('name','sticker') if isinstance(ref,dict) else ''
        note={'motion':'The green dot is where a Hand motion left the hand. Drag it to move that spot '
                       '(the Hand motion\'s last point changes too).',
              'sticker':f'The green dot is where the hand ended after the sticker "{name}" (Free ending). Drag it '
                        'to move that spot (that way back ends there too).',
              'end':f'The green dot is where element {n}\'s hand ended (Free ending). Drag it to move that '
                    f'spot (element {n}\'s way back ends there too).',
              'prev':f'Free beginning: drag the green dot. The hand waits there before (element {n}\'s way back '
                     'ends there), so it never jumps.',
              'link':f'The hand comes from where element {n} finished drawing. To choose, set Starts to Free beginning.',
              'corner':'The hand comes from where it waits. To choose, set Starts to Free beginning.',
              'own':('The hand is outside the picture here. Drag the green dot to choose where it comes from.'
                     if outside else 'Free beginning: drag the green dot to where the hand starts.'),
              'sticker_own':('The hand is outside the picture here. Drag the green dot to choose where it comes from.'
                             if outside else 'Free beginning: drag the green dot to where the hand starts.'),
              'none':'The hand comes from where it waits (nothing before it to move).'}[kind]
        return kind,ref,kind in ('motion','sticker','end','prev','own','sticker_own'),note

    def start_move(self,snap,kind,ref,a):
        """exp.39-41: the green dot of a way in dragged to `a` (screen of the snapshot): what to
        change, (kind, ref, spot), for apply_start_move."""
        W,H=snap['size']; px,py,pw,ph=snap.get('place') or (0.,0.,float(W),float(H))
        if kind in ('own','sticker_own','sticker'):       # exp.51: a sticker's spot too (see apply_start_move)
            return kind,(ref['id'] if kind=='sticker' else ref),(round(a[0]/max(1.,W),4),round(a[1]/max(1.,H),4))
        spot=(round((a[0]-px)/max(1.,pw),4),round((a[1]-py)/max(1.,ph),4))       # shares of the page
        return kind,(ref['id'] if kind in ('motion','sticker') else ref),spot

    def apply_start_move(self,moved):
        """exp.39-41: move the spot a hand comes from (see start_move)."""
        if moved is None: return
        kind,ref,spot=moved
        if kind=='end' and 0<=ref<len(self.scenes):
            self.scenes[ref]['hand_end']=list(spot)
        elif kind=='prev' and 0<=ref<len(self.scenes):        # exp.44: the way back before ends there
            self.scenes[ref].update(hand_flow='free',hand_end=list(spot)); self.scenes[ref].pop('hand_link',None)
        elif kind=='own' and 0<=ref<len(self.scenes):
            self.scenes[ref]['hand_start']=list(spot)
        elif kind in ('sticker','sticker_own'):
            item=self.find_overlay(ref)
            if item is not None:
                if kind=='sticker':                     # exp.51: the screen spot, on its own page
                    import stickers
                    W=960; H=round(W*self.board_aspect())
                    span=stickers.busy(item)
                    _,back=self.sticker_screen_map(item,float(span[1])-.01 if span else 0.,W,H)
                    fx,fy=back(spot[0]*W,spot[1]*H)
                    item.update(hand_flow='free',hand_end=[round(fx/W,4),round(fy/H,4)])
                else: item['hand_start']=list(spot)
        elif kind=='motion':
            import camera_clips
            clip=self.find_camera(ref)
            if clip is not None:
                path=[list(q) for q in (clip.get('path') or camera_clips.MOVE_PATH)]
                path[-1]=list(spot); clip['path']=path

    def edit_glide_path(self,k,which,style,bend,keys):
        """exp.217: the Edit path window for element k's way in / back. Returns the keyframes
        (None: the preset's path) or False (cancelled / no frame to show)."""
        from PySide6.QtWidgets import QDialog
        from glide_path_dialog import GlidePathDialog
        snap=self.glide_snapshot(k,which,style,bend)
        if isinstance(snap,str):
            self.status.setText('Edit path: '+snap); return False
        dialog=GlidePathDialog(self,snap['image'],snap['a'],snap['b'],keys,snap['preset'],snap['style'],
                               f'Hand path: element {k+1}, '+('to the drawing' if which=='in' else 'back'))
        dialog.canvas.hand=snap['hand']            # exp.219: Play shows the hand itself
        free=which=='out' and getattr(self,'_free_ending_chosen',False)
        dialog.canvas.movable_end=which=='out'     # exp.38; the owner: always (dragging it makes Ends free)
        source=self.green_dot(k,snap,getattr(self,'_free_begin_chosen',False)) if which=='in' else None
        if source is not None:
            # exp.39/41: the green dot is where the hand is then; dragging it moves that spot
            dialog.canvas.movable_start=source[2]
            label=QLabel(source[3]); label.setWordWrap(True); label.setObjectName('muted')
            dialog.layout().insertWidget(1,label)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return False
        if source is not None and source[2] and tuple(dialog.canvas.a)!=tuple(snap['a']):
            self._start_pending=self.start_move(snap,source[0],source[1],dialog.canvas.a)
        if free or (which=='out' and GlidePathDialog.last_moved[1]):
            W,H=snap['size']; px,py,pw,ph=snap.get('place') or (0.,0.,float(W),float(H))
            bx,by=dialog.canvas.b
            self._free_end_pending=(round((bx-px)/max(1.,pw),4),round((by-py)/max(1.,ph),4))
        return dialog.keyframes()

    def hand_path_rows(self):
        """exp.41 (the user: every hand path in one place, in time order, every hand): the ways of
        the drawing hand (each element's way in and back), of the sticker hands and of the Hand
        motions, as Hand paths shows them (see glide_snapshot), sorted by when they start."""
        import camera_clips, stickers, frame_render
        rows=[]
        for m in sorted(self.hand_marks(),key=lambda m: m[0]):
            if len(m)<5: continue
            k=m[4]
            for which in ('in','out'):
                snap=self.glide_snapshot(k,which)
                if not isinstance(snap,dict): continue
                snap.update(kind='element',who='Writing hand',own=('element',k))
                if which=='in':
                    dot=self.green_dot(k,snap)
                    snap.update(source=dot,movable_start=dot[2],note=dot[3])
                elif self.scenes[k].get('hand_flow')=='free' and not self.scenes[k].get('hand_link'):
                    snap.update(movable_end=True,note='Free ending: drag the red dot to where the hand ends.')
                rows.append(snap)
        W=960; H=round(W*self.board_aspect())
        for span0,lead,draw,tail,oid in self.sticker_hand_marks():
            item=self.find_overlay(oid)
            if item is None: continue
            for which,length in (('in',lead),('out',tail)):
                if length<=0: continue
                at=span0+lead if which=='in' else span0+lead+draw
                try:
                    image,to_screen=self.sticker_view_at(item,at,W,H)
                    if image is None: continue
                    home,first,last=(to_screen(*q) for q in stickers.way_ends(item,W,H))
                    if item.get('_home_screen'):          # exp.43: where the hand really is
                        home=(float(item['_home_screen'][0])*W,float(item['_home_screen'][1])*H)
                    x0,y0=to_screen(0.,0.); x1,y1=to_screen(float(W),float(H))
                    place=(x0,y0,x1-x0,y1-y0)
                    end=home
                    if item.get('_back_screen'):                            # exp.64: the corner then
                        end=(float(item['_back_screen'][0])*W,float(item['_back_screen'][1])*H)
                    if stickers.free_end(item,W,H) is not None:             # exp.44: Free ending
                        end=to_screen(*stickers.free_end(item,W,H))
                except Exception as exc:
                    import applog; applog.error('Hand paths: a sticker',exc); continue
                a,b=(home,first) if which=='in' else (last,end)
                dot=None
                if which=='in' and item.get('hand_way')!='Comes in and leaves':
                    dot=self.green_of(span0-1e-3,bool(item.get('_home_outside')),item.get('hand_begin')=='free',
                                      ('sticker_own',oid))
                style=item.get(f'hand_{which}_style') or 'Smooth'
                bend=item.get(f'hand_{which}_bend') or 'Auto'
                keys=item.get(f'hand_{which}_path')
                h=stickers._HAND
                rows.append(dict(kind='sticker',who='Writing hand',oid=oid,which=which,name=item.get('name',''),
                                 own=('sticker',oid),image=image,a=a,b=b,size=(W,H),style=style,bend=bend,
                                 hand=(h['image'],h['anchor'],W*h['scale']) if h else None,
                                 keys=[tuple(x) for x in keys] if keys else None,
                                 preset=frame_render.preset_keyframes(a,b,style,(W/2.,H/2.),bend),
                                 times=(at-lead,at) if which=='in' else (at,at+tail),
                                 place=place,source=dot,movable_start=bool(dot and dot[2]),
                                 movable_end=which=='out' and item.get('hand_flow')=='free'
                                 and item.get('hand_way')!='Comes in and leaves',
                                 note=(dot[3] if dot else ('Free ending: drag the red dot to where the hand ends.'
                                                           if which=='out' and item.get('hand_flow')=='free'
                                                           else self.sticker_note(item)))))
        for clip in self.cameras:
            if clip.get('kind')!=camera_clips.MOVE or clip.get('off'): continue
            view=self.hand_motion_view(clip)
            if isinstance(view,str): continue
            pts=[view['to_frame'](q) for q in clip.get('path') or camera_clips.MOVE_PATH]
            a=view['begin'] or view['home']
            back=clip.get('back',True) is not False
            b=view['home'] if back else pts[-1]
            keys=[frame_render.to_keyframe(a,b,q) for q in (pts if back else pts[:-1])]
            if clip.get('ways'):                       # the owner: its way there (Goes there)
                b=pts[0]; keys=[tuple(q) for q in clip['ways'].get('path_in') or ()] or                     frame_render.preset_keyframes(a,b,clip['ways'].get('how_in') or 'Smooth',
                                                  (view['size'][0]/2.,view['size'][1]/2.),clip['ways'].get('bend_in') or 'Auto')
            start=float(clip['start'])
            rows.append(dict(kind='motion',who='Writing hand',cid=clip['id'],own=('motion',clip['id']),locked=True,
                             image=view['image'],a=a,b=b,size=view['size'],style=clip.get('how') or 'Smooth',
                             hand=(view['options']['hand'],view['anchor'],view['rect'].width()),
                             keys=keys,preset=keys,times=(start,start+(float(clip.get('in_s',1.2)) if clip.get('ways') else float(clip['duration']))),
                             note='A Hand motion: shape it in its own window (Edit this one…).'))
        picture=next((r['hand'] for r in rows if r['kind']=='element' and r.get('hand')),None)
        for r in rows:
            if r.get('hand') is None: r['hand']=picture       # the same hand, so Play shows it
        rows.sort(key=lambda r: (r['times'][0],r['times'][1]))
        return rows

    def open_hand_paths(self):
        """exp.220/41 (the user): Hand paths: every way of every hand in the video together, in
        time order, to see how they follow each other and to shape any of them."""
        from PySide6.QtWidgets import QDialog
        from glide_path_dialog import HandPathsDialog
        if not self.any_hand_rest():
            self.status.setText('Hand paths: the hand ways are there when the hand waits in its corner (Hand panel).'); return
        self.store_scene(thumbnail=False)
        self.show_busy_now('Hand paths','Finding every way of the hands…')
        try:
            rows=self.hand_path_rows()
        finally:
            self.clear_busy()
        if not rows:
            self.status.setText('Hand paths: no hand ways in this video.'); return
        dialog=HandPathsDialog(self,rows)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        changed=dialog.changed(); sticker=dialog.sticker_changes(); dots=dialog.dots_moved()
        if changed or sticker or dots:
            self.record_structure('hand paths')
            for (k,which),keys in changed.items():
                paths=dict(self.scenes[k].get('glide_path') or {})
                if keys: paths[which]=keys
                else: paths.pop(which,None)
                if paths: self.scenes[k]['glide_path']=paths
                else: self.scenes[k].pop('glide_path',None)
            for (oid,which),keys in sticker.items():
                item=self.find_overlay(oid)
                if item is not None: item[f'hand_{which}_path']=keys
            for mv,a,b in dots:                       # exp.41: the green / red dots moved
                if a is not None and mv.get('source'):
                    self.apply_start_move(self.start_move(mv,mv['source'][0],mv['source'][1],a))
                elif a is not None and mv.get('kind')=='sticker':           # exp.43
                    item=self.find_overlay(mv['oid'])
                    if item is not None:
                        W,H=mv['size']; item['hand_start']=[round(a[0]/W,4),round(a[1]/H,4)]
                if b is not None and mv.get('kind')=='sticker':             # exp.44: its Free ending
                    item=self.find_overlay(mv['oid'])
                    if item is not None:
                        x0,y0,pw,ph=mv['place']
                        item.update(hand_flow='free',hand_end=[round((b[0]-x0)/max(1.,pw),4),round((b[1]-y0)/max(1.,ph),4)])
                if b is not None and mv.get('kind')=='element':
                    W,H=mv['size']; px,py,pw,ph=mv.get('place') or (0.,0.,float(W),float(H))
                    self.scenes[mv['k']]['hand_end']=[round((b[0]-px)/max(1.,pw),4),round((b[1]-py)/max(1.,ph),4)]
            self.project_changes.mark_changed()
            self._scene_cache={}; self.__dict__.pop('_memo',None)
            self.clear_frames(); self.sync_camera_timeline(); self.refresh()
            self.status.setText(f'Hand paths: {len(changed)+len(sticker)+len(dots)} change(s) kept.')
        after=dialog.open_after
        if after:
            kind,ref=after
            if kind=='motion': self.edit_hand_motion(ref)
            elif kind=='element': self.edit_hand_glide(ref)
            elif kind=='sticker': self.edit_sticker_hand(ref)

    def shift_camera_move(self,k,shift):
        """exp.167 (the user): a move between pages dragged along the timeline: the element it
        goes to and everything after it (elements, cameras, texts) move by the same time."""
        lay=self.timeline_layout()
        target=next((it for it in lay.items if it.k==k+1),None)
        if target is None or abs(shift)<1e-3: return
        shift=max(-target.start,float(shift))
        if abs(shift)<1e-3: return
        self.record_structure('move camera')
        old=target.start
        if self.scenes[k+1].get('start') is None:
            self.scenes[k+1]['start']=round(old+shift,3)
        self.push_after(old,shift,skip=k+1 if self.scenes[k+1].get('start') is not None and
                        abs(float(self.scenes[k+1]['start'])-(old+shift))<1e-3 else None)
        self.project_changes.mark_changed()
        self.fill_scenes(); self.sync_camera_timeline(); self.refresh()

    def push_after(self,when,delta,skip=None):
        """exp.166 (the user): an element that takes longer (its hand going to the drawing or
        back) moves everything after it later by the same time: the elements placed after it,
        the cameras (and the moves between pages, which follow the elements) and the texts."""
        if abs(delta)<1e-4: return
        eps=1e-3
        moved=0
        # exp.168: an element that follows the one before it (no start of its own) moves too
        # when it starts after `when` and the one before it stays (it gets its own start).
        starts={}
        try:
            starts={it.k:it.start for it in self.timeline_layout().items}
        except Exception:
            pass
        for j,scene in enumerate(self.scenes):
            if j==skip or scene.get('start') is not None or j not in starts: continue
            before_stays=j==0 or starts.get(j-1,0.)<when-eps
            if starts[j]>=when-eps and before_stays:
                scene['start']=round(max(0.,starts[j]+delta),3); scene['_pushed']=True; moved+=1
        for j,scene in enumerate(self.scenes):
            if j==skip or scene.get('start') is None: continue
            if scene.pop('_pushed',False): continue
            if float(scene['start'])>=when-eps:
                scene['start']=round(max(0.,float(scene['start'])+delta),3); moved+=1
        for clip in getattr(self,'cameras',[]) or []:
            if float(clip.get('start',0))>=when-eps:
                clip['start']=round(max(0.,float(clip['start'])+delta),2); moved+=1
        for item in getattr(self,'overlays',[]) or []:
            if float(item.get('start',0) or 0)>=when-eps:
                item['start']=round(max(0.,float(item.get('start',0) or 0)+delta),2); moved+=1
        self.__dict__.pop('_memo',None)
        if moved:
            self.status.setText(f'Everything after it moved {"later" if delta>0 else "earlier"} by {abs(delta):.1f} s.')

    def follow_lengths(self):
        """exp.22 (the user: an element made longer overlapped the next one): when an element's
        own time changes (its drawing time, the stay, the colour hold, the hand's way in or back,
        an undo of one of these...), everything that starts after its end moves by the same
        time: the elements, the hand motions and cameras, the texts and the end of the video.
        Gaps between them stay as they were; where things are placed is still free.

        It compares each element's length with the last time it looked (the same element,
        nothing else moved); a new element list, another element chosen, or a start that
        changed (a drag, a project undo) only takes a new look."""
        if len(getattr(self,'scenes',[]) or [])<2 or not self.drawing: return
        try:
            lay=self.timeline_layout()
            joins=self.scene_timeline()[1]
        except Exception:
            return
        ids=tuple(id(s) for s in self.scenes)
        starts=tuple(s.get('start') for s in self.scenes)
        seen=getattr(self,'_lengths_seen',None)
        self._lengths_seen=dict(ids=ids,starts=starts,index=self.scene_index,
                                items=[(it.start,it.length) for it in lay.items])
        if not seen or seen['ids']!=ids or seen['starts']!=starts or seen['index']!=self.scene_index:
            return
        old=seen['items']
        if len(old)!=len(lay.items): return
        eps=1e-3
        # (element, its old end, how much longer it is now)
        # exp.24 (the user: still overlapping, then a gap between the two hands): every change
        # counts, however small. A dragged clip end changes the length 0.01 s at a time; changes
        # under 0.02 s were skipped but still remembered, so most of a slow drag was lost (and a
        # drag back and forth lost different amounts each way).
        changes=[(k,o_start+o_len,it.length-o_len) for k,((o_start,o_len),it) in enumerate(zip(old,lay.items))
                 if abs(it.length-o_len)>1e-6]
        if not changes: return

        def shift(t,own=None):
            """How far a thing that started at t moves: the changes of the elements that had
            ended by then (an element's own change does not move its start)."""
            return sum(d for k,end,d in changes if end<=t+eps and k!=own)
        moved=False
        new_start,new_len=[],[it.length for it in lay.items]
        for j,scene in enumerate(self.scenes):
            o_start=old[j][0]
            want=max(0.,o_start+shift(o_start,j))
            if scene.get('start') is not None:
                if abs(want-float(scene['start']))>eps:
                    scene['start']=round(want,3); moved=True
            else:
                auto=new_start[j-1]+new_len[j-1]+float(joins[j-1]) if j else 0.
                if abs(auto-want)>eps:              # it would not land where it belongs by itself
                    scene['start']=round(want,3); moved=True
            new_start.append(want)
        for clip in getattr(self,'cameras',[]) or []:
            d=shift(float(clip.get('start',0) or 0))
            if abs(d)>eps: clip['start']=round(max(0.,float(clip['start'])+d),2); moved=True
        for item in getattr(self,'overlays',[]) or []:
            d=shift(float(item.get('start',0) or 0))
            if abs(d)>eps: item['start']=round(max(0.,float(item.get('start',0) or 0)+d),2); moved=True
        end=getattr(self,'video_end',None)
        if end is not None:
            d=shift(float(end))
            if abs(d)>eps: self.video_end=round(max(0.,float(end)+d),3); moved=True
        if not moved: return
        self.__dict__.pop('_memo',None)
        self.project_changes.mark_changed()
        try:
            lay=self.timeline_layout()
            self._lengths_seen=dict(ids=ids,starts=tuple(s.get('start') for s in self.scenes),
                                    index=self.scene_index,items=[(it.start,it.length) for it in lay.items])
        except Exception:
            self._lengths_seen=None
        total=sum(d for _,_,d in changes)
        self.status.setText(f'Everything after it moved {"later" if total>0 else "earlier"} by {abs(total):.1f} s.')

    def add_hand_motion(self):
        """exp.224 (the user): a Hand motion at the playhead: the waiting hand goes where you
        want, no picture needed."""
        return self.add_camera_clip('Hand motion')

    def hand_motion_view(self,clip):
        """exp.41: what a Hand motion's window shows (also Hand paths): dict(image (that moment
        without any element's hand), home, begin (where it starts), place, options, rect, anchor,
        size, to_frame, to_page), or the reason there is none (text)."""
        import camera_clips, frame_render
        from timeline_model import state_at
        start,length=float(clip['start']),float(clip['duration'])
        t=start+length/2.
        W=960; H=round(W*self.board_aspect())
        info=self.rest_hand_info(W,H,t,busy_too=True)
        if info is None:
            return ('it moves the hand waiting in its corner. Turn on "The hand waits in a '
                    'corner" (Hand panel) and add a drawing with a hand first.')
        options,place=info
        quiet=dict((k,v) for k,v in options.items() if k not in ('hand_away','_rest_out','_hand_moves'))
        rect=frame_render.rest_rect(W,H,quiet,None,place)
        if rect is None:
            return 'this video has no hand picture.'
        ax,ay=quiet.get('anchor',(.1,.1))
        home=(rect.x()+float(ax)*rect.width(),rect.y()+float(ay)*rect.height())
        px,py,pw,ph=place if place is not None else (0.,0.,float(W),float(H))
        to_frame=lambda q: (px+float(q[0])*pw,py+float(q[1])*ph)
        to_page=lambda q: [round((q[0]-px)/max(1.,pw),4),round((q[1]-py)/max(1.,ph),4)]
        # the picture of that moment without any element's hand (the window shows the hand itself)
        hidden={j:self.scenes[j].get('hand_off') for j in range(len(self.scenes))}
        for j in hidden: self.scenes[j]['hand_off']=True
        self._scene_cache={}; self.__dict__.pop('_memo',None)
        try:
            image=self.timeline_frame(state_at(self.timeline_layout(),t),W,H,t)
        finally:
            for j,had in hidden.items():
                if had: self.scenes[j]['hand_off']=had
                else: self.scenes[j].pop('hand_off',None)
            self._scene_cache={}; self.__dict__.pop('_memo',None)
        if image is None:
            return 'that moment of the video could not be shown.'
        # exp.231: it starts where the hand is then (an earlier Hand motion may have left it elsewhere)
        import stickers
        earlier=tuple(m for m in camera_clips.hand_moves(list(self.cameras)+stickers.park_clips(self.overlays),
                                                          self.hand_starts()) if m['start']<start-1e-6)
        begin=frame_render.hand_motion_at(dict(_hand_moves=earlier),start-1e-4,home,place,(W,H)) if earlier else None
        return dict(image=image,home=home,begin=begin,place=place,options=options,rect=rect,
                    anchor=(float(ax),float(ay)),size=(W,H),to_frame=to_frame,to_page=to_page)

    def motion_ways(self,clip,view):
        """The owner (one design for the three Hand windows): a Hand motion as its ways: dict(in_s,
        out_s, out, how_in, how_out, bend_in, bend_out, path_in, path_out, end, dest, to (screen
        points of where it goes and of its free ending)). An older clip (through its points) is
        read as: it goes there through its points (and back in the second half if it went back)."""
        import camera_clips, frame_render
        to_frame=view['to_frame']
        a0=view['begin'] if view['begin'] is not None else view['home']
        pts=[to_frame(q) for q in clip.get('path') or camera_clips.MOVE_PATH]
        length=max(.4,float(clip['duration']))
        w=dict(clip.get('ways') or {})
        if w:
            out=w.get('out',True) is not False
            return dict(in_s=float(clip.get('in_s',1.2)),out_s=float(clip.get('out_s',1.2)),out=out,
                        how_in=w.get('how_in') or 'Smooth',how_out=w.get('how_out') or 'Smooth',
                        bend_in=w.get('bend_in') or 'Auto',bend_out=w.get('bend_out') or 'Auto',
                        path_in=w.get('path_in'),path_out=w.get('path_out'),end=w.get('end'),
                        dest=pts[0],to=pts[1] if len(pts)>1 else None)
        back=clip.get('back',True) is not False
        dest=pts[-1]
        keys=[list(frame_render.to_keyframe(a0,dest,q)) for q in pts[:-1]] or None
        return dict(in_s=round(length/2. if back else length,2),out_s=round(length/2. if back else .8,2),out=back,
                    how_in=clip.get('how') or 'Smooth',how_out=clip.get('how') or 'Smooth',bend_in='Auto',bend_out='Auto',
                    path_in=keys,path_out=None,end=None,dest=dest,to=None)

    def edit_hand_motion(self,cid):
        """exp.224: double-click a Hand motion. The owner (the three Hand windows the same): the
        Hand way in and back window: Starts at; Goes there (its time, way, Turn, Edit path: where
        it goes is the red dot, Starts); Stays; Goes back (a tick box; its time, way, Turn, Edit
        path, Ends: back where it started / free ending); When it ends."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QComboBox
        import camera_clips, frame_render
        from glide_path_dialog import GlidePathDialog, fit_to_screen
        clip=self.find_camera(cid)
        if clip is None: return
        start=float(clip['start'])
        view=self.hand_motion_view(clip)
        if isinstance(view,str):
            self.status.setText('Hand motion: '+view); return
        image,home,begin,options,rect=view['image'],view['home'],view['begin'],view['options'],view['rect']
        ax,ay=view['anchor']; to_frame,to_page=view['to_frame'],view['to_page']
        W,H=view['size']
        # exp.49 (the user: why is the green dot there?): what put the hand there, and Starts
        dots={free:self.green_of(start-1e-4,False,free,('none',None)) for free in (False,True)}
        a0=begin if begin is not None else home
        w=self.motion_ways(clip,view)
        spots=dict(a=a0,dest=w['dest'],to=w['to'])
        ui=None
        def edit_path(which,style,bend,keys):
            free_start=ui['starts'].currentData()=='free'
            free_end=ui['ends'].currentData()=='free'
            if which=='in':
                a,b=spots['a'],spots['dest']
            else:
                a,b=spots['dest'],(spots['to'] or spots['a']) if free_end else spots['a']
            dialog=GlidePathDialog(self,image,a,b,keys,frame_render.preset_keyframes(a,b,style,(W/2.,H/2.),bend),style,
                                   'Hand motion path: '+('goes there (drag the red dot to where it goes)' if which=='in'
                                                         else 'goes back'))
            dialog.canvas.hand=(options['hand'],(float(ax),float(ay)),rect.width())
            # the owner: the dots can always be dragged; a dragged dot makes Starts / Ends free
            dialog.canvas.movable_start=which=='in' and bool(dots[True][2])
            dialog.canvas.movable_end=True
            if dialog.exec()!=QDialog.DialogCode.Accepted: return False
            moved_a,moved_b=GlidePathDialog.last_moved
            if which=='in':
                spots['dest']=tuple(dialog.canvas.b)
                if moved_a or free_start: spots['a']=tuple(dialog.canvas.a)
                if moved_a: ui['starts'].setCurrentIndex(max(0,ui['starts'].findData('free')))
            elif free_end or moved_b:
                spots['to']=tuple(dialog.canvas.b)
            return dialog.keyframes()
        ui=self.hand_ways_dialog('Hand motion',dict(
            go=max(.1,w['in_s']),back=max(.1,w['out_s']),how_in=w['how_in'],how_out=w['how_out'],
            bend_in=w['bend_in'],bend_out=w['bend_out'],
            paths={k:v for k,v in (('in',w['path_in']),('out',w['path_out'])) if v},
            start=clip.get('hand_begin'),end=w['end'],out=w['out'],
            ends=(('Back to where it started (the green dot)',None),
                  ('Free ending: where you put it (Edit path of Goes back: drag the red dot)','free')),
            stay_note='It does not go back: it stays where it went (the next hand starts from there).'),edit_path)
        dialog,form=ui['dialog'],ui['form']
        form.labelForField(ui['go']).setText('Goes there')
        form.labelForField(ui['go']).setToolTip('How long the hand takes to go to where you send it (Edit path: the red dot).')
        form.labelForField(ui['out_path']).setToolTip('Your own path for the way back, with keyframes.')
        ui['out_on'].setText('Goes back')
        ui['out_on'].setToolTip('Ticked: it goes back at the end (Ends, below). Not ticked: it stays where it went.')
        form.labelForField(ui['in_path']).setToolTip('Where it goes (drag the red dot) and its path there, with keyframes.')
        for box,v in ((ui['go'],w['in_s']),(ui['back'],w['out_s'])):
            box.setMaximum(600.); box.setValue(max(.1,v))          # a Hand motion can be long
        starts_at=QDoubleSpinBox(); starts_at.setRange(0,3600); starts_at.setDecimals(1); starts_at.setSingleStep(.1)
        starts_at.setSuffix(' s'); starts_at.setValue(start)
        form.insertRow(0,help_label('Starts at','When the hand starts to go.'),starts_at)
        stays=QDoubleSpinBox(); stays.setRange(0,600); stays.setDecimals(1); stays.setSingleStep(.1); stays.setSuffix(' s')
        stays.setValue(max(0.,float(clip['duration'])-w['in_s']-(w['out_s'] if w['out'] else 0.)))
        row=form.getWidgetPosition(ui['start_note'])[0]
        form.insertRow(row+1,help_label('Stays','How long it stays there before it goes back (or to the end of the clip).'),stays)
        # SPEC-001 (the owner: automatic, but I can always change it by hand)
        ends_box=QComboBox()
        for key,label in camera_clips.ENDS: ends_box.addItem(label,key)
        ends_box.setCurrentIndex(max(0,ends_box.findData(clip.get('ends') or 'auto')))
        ends_box.setToolTip('Auto: ends off the page -> stays out of what the camera shows; ends on the page -> stays on '
                            'its spot of the page. Only when it does not go back to where it started.')
        form.addRow(help_label('When it ends','Where a hand that stays is kept when the camera moves.'),ends_box)
        def explain(*_):
            note=dots[ui['starts'].currentData()=='free'][3]
            if note: ui['start_note'].setText(note)
            if ui['out_on'].isChecked():
                ui['end_note'].setText({None:'It goes back to where it started (the green dot).',
                                        'free':'It goes back to where you put the red dot (Edit path of Goes back); '
                                               'the next hand starts there.'}.get(ui['ends'].currentData(),''))
            ends_box.setEnabled(not ui['out_on'].isChecked() or ui['ends'].currentData()=='free')
        ui['starts'].currentIndexChanged.connect(explain); ui['ends'].currentIndexChanged.connect(explain)
        ui['out_on'].toggled.connect(explain); explain()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        delete=buttons.addButton('Delete',QDialogButtonBox.ButtonRole.DestructiveRole)
        deleted={'yes':False}
        delete.clicked.connect(lambda: (deleted.__setitem__('yes',True),dialog.accept()))
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        QTimer.singleShot(0,lambda: fit_to_screen(dialog))      # fits the screen, can be resized
        try:
            accepted=dialog.exec()==QDialog.DialogCode.Accepted
        finally:
            self._free_ending_chosen=False; self._free_begin_chosen=False
        if not accepted: return
        if deleted['yes']:
            return self.camera_clip_action(cid,'delete')
        free=ui['starts'].currentData()=='free'
        dot=dots[free]
        moved=None
        if dot[2] and tuple(spots['a'])!=tuple(a0):
            moved=self.start_move(dict(size=view['size'],place=view['place']),dot[0],dot[1],spots['a'])
        self.record_structure('hand motion')
        out=ui['out_on'].isChecked(); end=ui['ends'].currentData()
        go,back=round(ui['go'].value(),2),round(ui['back'].value(),2)
        clip['start']=round(starts_at.value(),2)
        clip['in_s'],clip['out_s']=go,back
        clip['duration']=round(max(.4,go+stays.value()+(back if out else 0.)),2)
        clip['how']=ui['how_in'].currentText(); clip.pop('line',None)
        paths=ui['paths']
        clip['ways']={k:v for k,v in dict(out=out,how_in=ui['how_in'].currentText(),how_out=ui['how_out'].currentText(),
                                          bend_in=ui['bend_in'].currentText(),bend_out=ui['bend_out'].currentText(),
                                          path_in=paths.get('in'),path_out=paths.get('out'),end=end).items()
                      if v is not None}
        free_end=out and end=='free'
        clip['path']=[to_page(spots['dest'])]+([to_page(spots['to'] or spots['a'])] if free_end else [])
        clip['back']=out and not free_end                    # exp.231: back where it started
        if ends_box.currentData()=='auto': clip.pop('ends',None)     # SPEC-001
        else: clip['ends']=ends_box.currentData()
        if free: clip['hand_begin']='free'                   # exp.49
        else: clip.pop('hand_begin',None)
        self.apply_start_move(moved)
        self.project_changes.mark_changed()
        self.clear_frames()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def edit_hand_clip(self,cid):
        """exp.147: the hand leaves the picture: when, how fast, how long, which side."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QDoubleSpinBox
        import camera_clips
        clip=self.find_camera(cid)
        if clip is None: return
        hide=clip.get('kind')==camera_clips.HIDE        # exp.148: the hand fades away
        dialog=QDialog(self); dialog.setWindowTitle('Hide the hand' if hide else 'Hand leaves')
        form=QFormLayout(dialog)
        def number(value,low,high):
            box=QDoubleSpinBox(); box.setRange(low,high); box.setSingleStep(.1); box.setDecimals(1)
            box.setSuffix(' s'); box.setValue(float(value)); return box
        a,b=float(clip.get('in_s',1.2)),float(clip.get('out_s',1.2))
        start=number(clip['start'],0,3600)
        go=number(a,.1,30); away=number(max(0.,float(clip['duration'])-a-b),0,600); back=number(b,.1,30)
        side=QComboBox(); side.addItems(list(camera_clips.SIDES)); side.setCurrentText(clip.get('side') or 'Right')
        form.addRow(help_label('Starts','When it starts (seconds of the video).'),start)
        form.addRow(help_label('Fading out' if hide else 'Going out','How long it takes to go.'),go)
        form.addRow(help_label('Hidden' if hide else 'Away','How long it stays away.'),away)
        form.addRow(help_label('Fading in' if hide else 'Coming back','How long it takes to come back.'),back)
        if not hide:
            form.addRow(help_label('Side','Where it goes out.'),side)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        remove=buttons.addButton('Delete',QDialogButtonBox.ButtonRole.DestructiveRole)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        wants={'delete':False}
        remove.clicked.connect(lambda: (wants.update(delete=True),dialog.accept()))
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        if wants['delete']:
            return self.camera_clip_action(cid,'delete')
        self.record_structure('hand clip')
        clip['start']=round(start.value(),2)
        clip['in_s'],clip['out_s']=round(go.value(),2),round(back.value(),2)
        clip['duration']=round(go.value()+away.value()+back.value(),2)
        clip['side']=side.currentText()
        camera_clips.fit(clip)
        self.project_changes.mark_changed()
        self.fill_camera_panel(); self.sync_camera_timeline(); self.refresh()

    def hand_rest_changed(self,*args):
        self._scene_cache={}; self._base_cache=OrderedDict()
        if getattr(self,'_restoring',False) or getattr(self,'_entering_scene',False) or not self.drawing:
            return
        self.clear_frames(); self.refresh()

    def rest_hand_layer(self,width,height,seconds):
        """exp.143: the hand in its corner at `seconds` (None when an element's hand is
        drawing or travelling, or when the hand does not wait in a corner)."""
        info=self.rest_hand_info(width,height,seconds)
        if info is None: return None
        from frame_render import paint_rest_hand
        import stickers
        layer=QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied); layer.fill(0)
        options=dict(info[0],_sticker_busy=stickers.busy_spans(self.visible_titles()))     # exp.29
        return paint_rest_hand(layer,options,seconds,info[1])

    def hand_seen_at(self,width,height,seconds):
        """Whether the waiting hand is on the screen at `seconds` (the owner's camera-move rule)."""
        from frame_render import hand_seen
        self._at_move_start=True
        try: return hand_seen(self.rest_hand_layer(width,height,seconds))
        finally: self._at_move_start=False

    def rest_hand_info(self,width,height,seconds,busy_too=False):
        """(options, place) of the waiting hand at `seconds`, ready for paint_rest_hand, or
        None when it is not there (busy_too, exp.224: also while an element's hand draws)."""
        if not getattr(self,'hand_rest',None) or self.board_mode() or not self.drawing:
            return None
        if not (self.any_hand_rest() if self.all_scenes() else self.hand_value('hand_rest')):
            return None
        from frame_render import hand_window, rest_out
        out=0.
        if self.all_scenes():
            lay=self.timeline_layout(); hidden=self.hidden_elements()
            options=None; others=[]; source=None; source_k=None
            for it in lay.items:
                if it.k in hidden: continue
                drawing,opts,_,_=self.preview_scene(it.k,960,540)        # its timing (as the timeline)
                window=hand_window(drawing,opts)
                if window is None:
                    others.append((drawing,opts,it.start)); continue     # exp.153: slides out for it
                if options is None or it.start<=seconds:
                    options=opts; source=drawing; source_k=it.k
                    finished=seconds>=it.start+window[0]-1e-6    # exp.228: its hand has been and gone
                if it.start-1e-6<=seconds<it.start+window[0]-1e-6 and not busy_too:
                    return None                     # this element's own hand
            if options is None: return None
            out=rest_out(others,seconds)
            if out>=1. and not busy_too: return None
            # exp.228 (the user: before the first hand the waiting hand was not in its corner): where
            # a hand finished counts only once it has finished (it took the spot of a hand to come)
            if finished and self.scenes[source_k].get('hand_flow') and not options.get('hand_link_out'):
                options=self._flow_rest(options,source_k,width,height,seconds)      # exp.225
            if finished and (options.get('hand_link_out') or options.get('_free_end')
                             or options.get('_hand_cut') is not None) and source is not None:      # exp.46
                from frame_render import last_tip
                tip=(tuple(options['_free_end']) if options.get('_free_end') is not None    # exp.38: where it was put
                     else last_tip(source,options))                       # exp.210: waits where it finished
                if tip is not None:
                    options=dict(options,_wait_tip=tip)
                    try:                                                    # exp.216: on its page
                        import timeline_render
                        from timeline_model import state_at
                        zoom=self.zoomed_out()
                        els=[dict(drawing=d,options=o,camera=self.video_camera(j,c,s),transition=self.scenes[j]['transition'],
                                  move_seconds=self.scenes[j]['transition_seconds'])
                             for j,(d,o,s,c) in enumerate(self.preview_scene(j,width,height) for j in range(len(self.scenes)))]
                        options['_spot_place']=timeline_render.element_place(
                            self.preview_world(width,height),lay,state_at(lay,max(0.,float(seconds))),els,source_k,width,height,
                            self.preview_zoom_out if zoom else 1.,getattr(self,'preview_pan',(0.,0.)) if zoom else (0.,0.))
                    except Exception as exc:
                        import applog; applog.error('Linked hand spot',exc)
        else:
            drawing,options,_,_=self.preview_scene(self.scene_index,960,540)
            window=hand_window(drawing,options)
            if window is None: return None
            if self.position*window[1]<window[0]-1e-6 and not busy_too: return None
            box=self.element_view_box(self.scene_index)                    # exp.228
            if box: options=dict(options,_rest_place=(box[0]*width,box[1]*height,box[2]*width,box[3]*height))
        place=self.page_place_at(width,height,seconds) if self.all_scenes() else None     # exp.161: on the page
        if place is not None:
            import camera_clips
            for weight,start in camera_clips.fixed_hand_weight(self.live_clips(),seconds):   # exp.222
                place=camera_clips.blend_place(place,self.page_place_at(width,height,start),weight)
        if self.all_scenes() and seconds is not None and not getattr(self,'_at_move_start',False):
            # the owner: a hand not seen when a camera move begins is not seen during it
            move=next((m for m in self.timeline_layout(width,height).moves if m.start<float(seconds)<m.end),None)
            if move is not None:
                options=dict(options,_camera_move=(move.start,move.end,self.hand_seen_at(width,height,move.start)))
        moves=__import__('camera_clips').hand_moves(list(getattr(self,'cameras',()))
                                                    +__import__('stickers').park_clips(self.overlays),   # exp.44
                                                    self.hand_starts())    # exp.224/236
        if moves: options=dict(options,_hand_moves=moves)
        view=1./max(1.,float(getattr(self,'preview_zoom_out',1.))) if self.zoomed_out() else 1.   # exp.216
        if self.all_scenes(): view*=self.hand_zoom_at(width,height,seconds)      # exp.223: the camera's zoom
        else: view*=self.element_hand_view(self.scene_index)                      # exp.226
        return dict(options,layers='all',_rest_out=out,_hand_view=view,**self.hand_video(None)),place

    def _flow_rest(self,options,k,width,height,seconds):
        """exp.225: between a hand whose way back flows on and the next hand, the hand stays
        where that way back ended (it showed in its corner for a frame: a jump)."""
        try:
            import timeline_render
            from frame_render import flow_rest_spot
            from timeline_model import state_at
            els=self.timeline_elements(width,height)
            o=els[k]['options']
            if not o.get('_flow_next'): return options
            zoom=self.zoomed_out()
            args=(self.preview_world(width,height),self.timeline_layout(),state_at(self.timeline_layout(),max(0.,float(seconds))),els)
            more=(self.preview_zoom_out if zoom else 1.,getattr(self,'preview_pan',(0.,0.)) if zoom else (0.,0.))
            place=timeline_render.element_place(*args,k,width,height,*more)
            corner=timeline_render.page_place(*args,width,height,*more)
            view=(1./max(1.,float(more[0])))*self.hand_zoom_at(width,height,seconds)
            spot=flow_rest_spot(dict(o,_hand_view=view,**self.hand_video(None)),width,height,place,corner,seconds)
            if spot is None or corner is None: return options
            px,py,pw,ph=corner
            return dict(options,_wait_tip=((spot[0]-px)/max(1.,pw),(spot[1]-py)/max(1.,ph)),_spot_place=corner)
        except Exception as exc:
            import applog; applog.error('Flowing hand spot',exc)
            return options

    def element_view_box(self,k):
        """exp.228 (the user: inside the element it must have the same camera view as the whole
        video): the part of element k's page the video's camera shows (in the middle of its
        time), as (x, y, w, h) shares of the page, or None when it shows the whole page."""
        memo=self.__dict__.setdefault('_memo',{})
        key=('element_view_box',k,len(self.scenes))
        if key in memo: return memo[key]
        box=None
        try:
            if len(self.scenes)>1 and 0<=k<len(self.scenes):
                import timeline_render
                from timeline_model import state_at
                W=960; H=round(W*self.board_aspect())
                lay=self.timeline_layout()
                item=next((it for it in lay.items if it.k==k),None)
                if item is not None:
                    world=self.preview_world(W,H)
                    els=self.timeline_elements(W,H)
                    view=timeline_render.fixed_view(world,lay,state_at(lay,item.start+item.length/2.),els)
                    x,y,w,h=world.place(world.frames[k],view,W,H)
                    if w>1 and h>1:
                        box=(-x/w,-y/h,W/w,H/h)
                        if max(abs(box[0]),abs(box[1]),abs(box[2]-1),abs(box[3]-1))<1e-3: box=None
        except Exception as exc:
            import applog; applog.error('Camera view in This element',exc)
        memo[key]=box
        return box

    def element_hand_view(self,k):
        """exp.226/228: in This element the hand is drawn on the whole page, which the screen
        shows magnified (element_view_box): it is drawn that much smaller, so on the screen it
        is its size in the video."""
        box=self.element_view_box(k)
        return max(.05,min(20.,float(box[2]))) if box else 1.

    def hand_zoom_at(self,width,height,seconds):
        """exp.223: how much bigger the hand looks at `seconds` because of the camera's zooms."""
        try:
            import timeline_render
            from timeline_model import state_at
            lay=self.timeline_layout(width,height)
            world=self.preview_world(width,height)
            elements=[]
            for k in range(len(self.scenes)):
                drawing,options,secs,camera=self.preview_scene(k,width,height)
                elements.append(dict(drawing=drawing,options=options,camera=self.video_camera(k,camera,secs),
                                     transition=self.scenes[k]['transition'],move_seconds=self.scenes[k]['transition_seconds']))
            return timeline_render.hand_camera_zoom(world,lay,state_at(lay,max(0.,float(seconds))),elements,
                                                    [c for c in self.live_clips() if c.get('hand_fixed')],seconds)
        except Exception as exc:
            import applog; applog.error('The hand and the zoom',exc)
            return 1.

    def page_place_at(self,width,height,seconds):
        """exp.161: where the page is on the screen at `seconds` (camera zooms included)."""
        try:
            lay=self.timeline_layout(width,height)
            if lay.sequential and not self.zoomed_out(): return None
            import timeline_render
            from timeline_model import state_at
            world=self.preview_world(width,height)
            elements=[]
            for k in range(len(self.scenes)):
                drawing,options,secs,camera=self.preview_scene(k,width,height)
                elements.append(dict(drawing=drawing,options=options,camera=self.video_camera(k,camera,secs),
                                     transition=self.scenes[k]['transition'],
                                     move_seconds=self.scenes[k]['transition_seconds']))
            zoom=self.zoomed_out()
            return timeline_render.page_place(world,lay,state_at(lay,max(0.,float(seconds))),elements,width,height,
                                              self.preview_zoom_out if zoom else 1.,
                                              getattr(self,'preview_pan',(0.,0.)) if zoom else (0.,0.))
        except Exception as exc:
            import applog; applog.error('Where the page is (the waiting hand)',exc)
            return None

    def segment_fingerprint(self,where,k):
        """The fingerprint of one segment of the current view (see preview_cache)."""
        view=self._view
        size=(view.get('width'),view.get('height'))
        board=repr([s.get('board') for s in self.scenes])
        if not view['all']:
            # exp.246: the other elements are shown as in the whole video (all of them, their
            # times and tracks count)
            lay=self.timeline_layout()
            base=(tuple(self.element_fingerprint(i) for i in range(len(self.scenes)) if i!=self.scene_index),board,
                  tuple((it.k,round(it.start,3),round(it.length,3),it.track) for it in lay.items),
                  tuple(sorted(self.hidden_elements())))
            return ('one',self.element_fingerprint(self.scene_index),base,size)
        cams=self.cameras_signature(*self.segment_span(where,k))     # exp.119/125: the Camera track
        if where=='scene':
            base=None
            if self.drawn_over(k):
                base=(tuple(self.element_fingerprint(i) for i in range(k)),board)
            return ('scene',self.element_fingerprint(k),base,size,cams)
        s=self.scenes[k]
        return ('join',k,s['transition'],s['transition_seconds'],
                tuple(self.element_fingerprint(i) for i in range(min(k+2,len(self.scenes)))),board,size,cams)

    def segment_at(self,index):
        """(fingerprint, frame inside the segment, frames in the segment, where, k) for a
        frame number of the current view."""
        view=self._view
        count=max(1,round(view['length']*self.PREVIEW_FPS))
        if not view['all']:
            return self.segment_fingerprint('one',self.scene_index),index,count,'one',self.scene_index
        lay=self.timeline_layout()
        if not lay.sequential:
            # Elements on tracks: frames are kept per stretch of time in which nothing starts
            # or ends; the stretch's fingerprint says who is drawn there and since when.
            import math
            from timeline_model import interval_at, state_at, describe
            seconds=max(0,min(count,index))/count*view['length']
            a,b=interval_at(lay,seconds)
            first=math.ceil(a/view['length']*count-1e-9)
            last=max(first,math.ceil(b/view['length']*count-1e-9)-1) if b<view['length']-1e-9 else count
            state=state_at(lay,(first/count)*view['length'])
            involved=sorted({k for k,_ in state.active}|set(state.finished)|{state.current})
            import overlays as _ov
            low=self.titles_split((a+b)/2)[1]
            under=repr([_ov.light(o) for o in low if (_ov.from_time(o)<b or (o.get('kind')=='eraser' and float(o.get('start',0))-.8<b))
                        and (_ov.shown_until(o)>a or o.get('kind')=='eraser')])   # exp.186/197: an eraser stays done; its hand comes in before
            if 'eraser' in under: under+=repr(self.eraser_tool())          # exp.196: its hand
            fp=('tl',describe(lay,state,a),tuple(self.element_fingerprint(i) for i in involved),under,
                self.cameras_signature(a,b),
                tuple(sorted(self.hidden_elements())),
                tuple((s['transition'],s['transition_seconds']) for s in self.scenes),
                repr([s.get('board') for s in self.scenes]),(view.get('width'),view.get('height')))
            return fp,index-first,last-first+1,'tl',first
        import board
        seconds=max(0,min(count,index))/count*view['length']
        where,k,f=board.locate(view['lengths'],view['joins'],seconds)
        seconds_in=view['lengths'][k] if where=='scene' else view['joins'][k]
        frames=max(1,round(seconds_in*self.PREVIEW_FPS))
        local=max(0,min(frames,round(f*frames)))
        return self.segment_fingerprint(where,k),local,frames,where,k

    def render_segment(self,where,k,local,frames,width):
        """One frame of one segment, at its own time (local / frames)."""
        f=local/frames
        if where=='one':
            return self.render_view(f,width)
        if where=='tl':
            from timeline_model import state_at
            count=max(1,round(self._view['length']*self.PREVIEW_FPS))
            seconds=(k+local)/count*self._view['length']
            height=round(width*self._view['ratio'])
            return self.timeline_frame(state_at(self.timeline_layout(),seconds),width,height,seconds)
        height=round(width*self._view['ratio'])
        return self.whole_frame_at(where,k,f,width,height)

    def refresh(self,*args):
        """Show the frame at the playhead. Any change rebuilds the view; moving the
        playhead (scrub, play) only draws a frame, from the ready-made ones if it can."""
        playhead=getattr(self,'_playhead_only',False); self._playhead_only=False
        if self._preparing or getattr(self,'_suspend_refresh',False):
            return
        if not playhead and hasattr(self,'hand_general'):
            # exp.72: a hand control just changed: keep it (and reach the other elements) before
            # the timeline is worked out, whatever order the change signals come in
            from projects import widget_value
            import hand_scope
            self.hand_take_changes({k:widget_value(getattr(self,k)) for k in hand_scope.HAND_KEYS})
        if not playhead and not self._restoring:
            # exp.22/23: a longer / shorter element moves what comes after it. The lengths are
            # worked out fresh here: the remembered ones are from before the change (the view
            # is rebuilt just below anyway, which forgets them too).
            self._memo={}
            self.follow_lengths()
            self.sync_sticker_hand()                                           # exp.43: before the homes
            self.settle_hands()                                                # exp.43: one hand, one thing at a time
            if hasattr(self,'sync_sticker_panel'): self.sync_sticker_panel()   # exp.27: after an undo / delete
            if hasattr(self,'sync_effects_page'): self.sync_effects_page()      # exp.27: set without signals
            self.sync_sticker_hand()                                           # exp.29
        look=getattr(self,'_look_preview',False)
        # exp.5: the route is planned only when the animation is shown (Play, a scrub)
        self._animating=bool(playhead or self.playing or getattr(self,'_scrub_fast',False))
        if getattr(self,'_plan_deferred',False) and not look and self._animating:
            playhead=False                # Play / scrub after a change: plan the brushes now
        if self.drawing and self.board_mode():
            self._view=None; self.clear_frames()
            self.show_board(); return
        view=getattr(self,'_view',None)
        if not playhead or view is None or view['token']!=self._view_token() or not self.drawing:
            try:
                if not self.build_view(): return
            finally:
                self._look_preview=False
            view=self._view
            if getattr(self,'_plan_deferred',False) and look:
                self.position=self.finished_position(view)
        self._look_preview=False
        import frame_render as _fr                 # exp.18: layers kept while only Opacity / Blend change
        _fr.set_layer_token(self.layer_token() if self.drawing and not self.playing else None)
        try:
            if getattr(self,'_plan_waiting',False) and self.canvas.frame is not None and not self.playing:
                frame=self.canvas.frame         # exp.5: the last picture until the route is planned
            else:
                frame=self.preview_frame(self.position,playing=self.playing or getattr(self,'_scrub_fast',False))
        except Exception as exc:
            # An invalid/expensive brush configuration must not throw out of
            # the Qt signal handler and terminate the application.
            import applog; applog.error('Preview could not be updated',exc)
            self.status.setText('Preview could not be updated: '+str(exc)[:220])
            return
        self.canvas.frame=frame
        self.canvas.view_box=None if view['all'] else view.get('box')     # exp.228
        self.apply_background_at(self.shown_seconds())       # exp.207: the Background row
        self.sync_background_row()
        self.sync_titles_timeline()
        self.sync_camera_timeline()
        try:
            self.canvas.titles_frame=self.titles_layer(frame.width(),frame.height(),self.shown_seconds())
        except Exception as exc:
            import applog; applog.error('Texts on top',exc); self.canvas.titles_frame=None
        try:
            self.canvas.rest_frame=self.rest_hand_layer(frame.width(),frame.height(),self.shown_seconds())
        except Exception as exc:
            import applog; applog.error('Hand in its corner',exc); self.canvas.rest_frame=None
        try:
            self.canvas.resting_under,self.canvas.resting_over=self.rest_hand_layers(frame.width(),frame.height(),
                                                                                      self.shown_seconds())
        except Exception as exc:
            import applog; applog.error('Resting hand',exc); self.canvas.resting_under=self.canvas.resting_over=None
        self.canvas.art_frame=None; self.canvas.hand_frame=None
        self.canvas.blend_mode='Normal'
        self.canvas.artwork_opacity=100
        if not view['all'] and not view.get('page') and not self.playing:
            # Paused: the blend mode shown exactly (two extra layers). While playing, the
            # ready-made frame alone (exp.101: drawing both layers on every tick made Play
            # slow even after Pre-render).
            opts=view['options']
            mode=opts.get('blend_mode','Normal')
            opacity=opts.get('artwork_opacity',100)
            if mode!='Normal' or opacity!=100 or self.canvas.resting_over is not None:   # exp.68: between them
                from frame_render import compose_frame
                preview_opts=dict(opts,width=frame.width(),height=frame.height())
                camera=self.preview_camera(preview_opts)
                self.canvas.art_frame=compose_frame(self.drawing,self.position,
                            dict(preview_opts,layers='art',ghost=0),camera)
                self.canvas.hand_frame=compose_frame(self.drawing,self.position,
                            dict(preview_opts,layers='hand',ghost=0,background=False),camera)
                self.canvas.blend_mode=mode
                self.canvas.artwork_opacity=opacity
        if view['all']: self.canvas.highlight=[]
        self.canvas.update()
        self.stage_timeline.progress=max(0.,min(1.,self.position)); self.stage_timeline.update()
        if not view['all'] and self.order.selectedItems(): self.update_highlight()
        length=view['length']
        self.clock.setText(timecode(self.position*length))
        self.clock_total.setText(timecode(length))
        if not self.playing and not getattr(self,'_plan_deferred',False) and not getattr(self,'_plan_waiting',False):
            self.start_prerender()

    def finished_position(self,view):
        """Where the playhead shows the finished element (painted, before it goes out)."""
        parts=dict(self.stage_parts(view.get('options') or self.options()))
        whole=sum(parts.values())
        if whole<=0: return 1.
        done=parts.get('move',parts.get('draw',0))+parts.get('paint',0)
        at=done+parts.get('hold',0)*.5
        return max(0.,min(1.,at/whole, (whole-parts.get('erase',0))/whole))

    def look_changed(self,slider=False):
        """Ink on the page / Colour / Light changed: the finished picture, no brush planning."""
        self._look_preview=True
        if slider:
            # exp.181 (the user: very laggy while changing colours): while the slider moves the
            # look is worked out on a smaller copy of the picture (the preview is small anyway);
            # when it stops, once more at full size.
            self._look_fast=True
            self.schedule_refresh()
            if not hasattr(self,'_look_settle'):
                self._look_settle=QTimer(self); self._look_settle.setSingleShot(True)
                self._look_settle.timeout.connect(self._look_settled)
            self._look_settle.start(450)
        else:
            self._look_fast=False
            self.refresh()

    def _look_settled(self):
        self._look_fast=False
        self._look_preview=True
        self.refresh()

    def _look_small(self,image,limit=1280):
        """A copy of the picture at most `limit` pixels across (kept while it is the same)."""
        if max(image.width(),image.height())<=limit: return image
        key=image.cacheKey()
        cached=getattr(self,'_look_small_cache',None)
        if cached and cached[0]==key: return cached[1]
        small=image.scaled(limit,limit,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        self._look_small_cache=(key,small)
        return small

    def build_view(self):
        """Options and timeline for the current state (after any change)."""
        self._last_change=time.perf_counter()    # exp.181: pre-render waits while you edit
        self.clear_frames(); self._view=None
        self.sync_workspace()
        if not self.drawing:
            self.canvas.frame=None;self.canvas.view_box=None;self.canvas.highlight=[];self.canvas.titles_frame=None;self.canvas.rest_frame=None
            self.canvas.update()
            # exp.198 (the user: New Project left the old project on the timeline): an empty
            # project shows an empty timeline (no elements, cameras, texts or hand bars).
            tl=self.stage_timeline
            tl.set_scenes(None,current=0)
            tl.set_overlays([],None); tl.cam_clips=[]; tl.cam_holds={}; tl.cam_marks=[]; tl.hand_marks=[]; tl.sticker_hand_marks=[]
            tl.set_audio(self.timeline_audio()); tl.lead=0.
            self.stage_timeline.update_state(0,0,0,0)
            self.clock.setText(timecode(0)); self.clock_total.setText(timecode(0))
            return False
        options=self.options()
        if not (self.builder and self.builder.isRunning()):
            if self.ensure_brush_plan(options) is False:
                return False              # the new brush route is being planned
        ratio=options['height']/options['width']
        if self.all_scenes():
            width,height=self.PREVIEW_WIDTH,round(self.PREVIEW_WIDTH*ratio)
            try:
                segments,lengths,joins=self.whole_segments(width,height)
            except Exception as exc:
                import applog; applog.error('Preview could not be updated',exc)
                self.status.setText('Preview could not be updated: '+str(exc)[:220]); return False
            self.show_whole_timeline(segments,lengths,joins,options)
            self.show_hand_pictures(options)                # the Hand tab pictures, also here
            total=self.timeline_layout(width,height).total
            self.schedule_render_bar()
            self._view=dict(all=True,length=total,ratio=ratio,token=self._view_token(),
                            lengths=list(lengths),joins=list(joins),width=width,height=height)
            return True
        self.stage_timeline.set_scenes(None,current=self.scene_index)
        self.sync_titles_timeline(force=True)
        self.stage_timeline.set_audio(self.timeline_audio())
        paint_only=self.is_image_artwork() and self.image_animation.currentIndex()==1
        self.stage_timeline.editable={'paint','hold','erase'} if paint_only \
            else {'draw','paint','hold','erase'}
        # exp.181 (the user: in This element the glasses changed in "Hold"): the parts at their
        # real times, with the hand's glide in first (it was left out, so Paint looked over
        # while the hand was still painting).
        parts=dict(self.real_parts(self.scene_index,self.timeline_length(),last_stroke=False))
        self.stage_timeline.lead=parts.pop('glide',0.)
        self.stage_timeline.hold_extra=max(0.,parts.get('hold',0.)-dict(self.stage_parts(options)).get('hold',0.))
        moving='move' in parts
        self.stage_timeline.update_state(parts['move' if moving else 'draw'],parts['paint'],parts['hold'],
            self.position,parts['erase'],first='Move in' if moving else 'Draw')
        options.pop('fps')
        # The artwork is scaled after rasterization. Compensating the hand
        # before that transform keeps its FINAL size independent of Artwork
        # Size, while its pen-tip coordinates move with the artwork.
        options['hand_scale']/=options['artwork_scale']
        options['ghost']=.22            # Hand only: still show faintly what is being written
        # exp.226 (the user: inside the element the picture changed size next to the hand): the
        # hand is as big next to the picture as in the whole video
        options['_hand_view']=self.element_hand_view(self.scene_index)
        # Pictures of earlier scenes in this frame stay on the board under it.
        # exp.189 showed the element alone; exp.243 (the user: "if the element is drawn over
        # something, it should also show it") shows again the earlier pictures it is drawn
        # over (finished, as in the video). Texts of the video stay out.
        page=self.drawn_over(self.scene_index) and options.get('layers')!='hand'
        if page: options['background']=False
        self.schedule_render_bar()
        self._view=dict(all=False,options=options,page=page,ratio=ratio,length=self.timeline_length(),
                        box=self.element_view_box(self.scene_index),
                        token=self._view_token(),width=self.PREVIEW_WIDTH,
                        height=round(self.PREVIEW_WIDTH*ratio))
        self.show_hand_pictures(options)
        return True

    def show_hand_pictures(self,options=None):
        """Hand tab: small pictures of the hand that draws and the one that paints."""
        pictures=getattr(self,'hand_pictures',None)
        if not pictures: return
        try:
            options=options or self.options()
            draw=options.get('hand') if self.showhand.isChecked() else None
            paint=options.get('painting_hand') if self.show_paint_hand.isChecked() else None
            if paint is None and self.show_paint_hand.isChecked() and self.paint_hand.currentIndex()==0:
                paint=draw
            # The chosen move-in hand, also while its switch is off (exp.101: an uploaded
            # hand did not show here).
            import move_in
            move=move_in.move_hand({'move_hand':True,'move_hand_path':getattr(self,'move_hand_path',None),
                                    'move_hand_gx':self.move_hand_gx.value(),'move_hand_gy':self.move_hand_gy.value(),
                                    'left_handed':self.left_handed.isChecked(),
                                    'ax':self.ax.value() if hasattr(self,'ax') else .08,
                                    'ay':self.ay.value() if hasattr(self,'ay') else .13},self.hand)[0] \
                if hasattr(self,'move_hand_gx') else options.get('move_hand')
            erase=None
            if hasattr(self,'eraser_hand'):
                import eraser_clips
                tool=eraser_clips.erase_options(dict(options,eraser_tool=dict(kind=self.hand_value('eraser_hand'),
                    path=getattr(self,'eraser_hand_path',None),size=.45,left=self.left_handed.isChecked())),
                    {'effect':'Eraser'})['erase']
                erase=tool.get('image')
            for key,image in (('draw',draw),('paint',paint),('move',move),('erase',erase)):
                label=pictures.get(key)
                if label is None: continue
                stamp=image.cacheKey() if image is not None and not image.isNull() else None
                if getattr(label,'_stamp','x')==stamp: continue
                label._stamp=stamp
                if stamp is None:
                    label.clear(); label.setText('hidden'); continue
                label.setPixmap(QPixmap.fromImage(image).scaled(label.width()-8,label.height()-8,
                    Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        except Exception as exc:
            import applog; applog.error('Hand pictures',exc)

    def render_view(self,fraction,width):
        """One preview frame of the current view at this width."""
        view=self._view
        height=round(width*view['ratio'])
        if view['all']:
            return self.all_scenes_frame(width,height,fraction)[0]
        from frame_render import compose_frame
        box=view.get('box')
        if box and box[2]<1:
            # exp.228: the screen shows a part of the page: the page drawn bigger stays sharp
            width=min(4096,round(width/box[2])); height=round(width*view['ratio'])
        options=dict(view['options'],width=width,height=height)
        if box:      # exp.228: its corner is a corner of what the camera shows, as in the video
            options['_rest_place']=(box[0]*width,box[1]*height,box[2]*width,box[3]*height)
        camera=self.preview_camera(options)
        from scenes import stack
        hands=[]
        below,above=self.others_layers(self.scene_index,width,height,fraction,camera,hands)
        own_hand=hands.pop(0) if hands and isinstance(hands[0],bool) else True
        if not (view['page'] or below is not None or above is not None or hands):
            return compose_frame(self.drawing,fraction,options,camera)
        # exp.246: the other elements as in the whole video; every hand over all the pictures
        mine=dict(options,layers='art') if (above is not None or hands or not own_hand) else options
        under=below if below is not None else (self.scene_base(self.scene_index,width,height,fraction,camera)
                                               if view['page'] else None)
        if options.get('blend_mode','Normal')!='Normal' or options.get('artwork_opacity',100)!=100:
            from artwork_compositor import composite_element
            out=composite_element(under,self.drawing,fraction,mine,camera)
        else:
            out=stack(under,compose_frame(self.drawing,fraction,mine,camera))
        if mine is not options and own_hand and float(options.get('ghost',0) or 0)>0:
            # the faint guide of the picture (under the pictures of higher tracks)
            out=stack(out,compose_frame(self.drawing,fraction,dict(options,layers='hand'),camera))
        out=stack(out,above)
        for hand in hands:
            out=stack(out,hand)
        if mine is not options and own_hand:
            out=stack(out,compose_frame(self.drawing,fraction,dict(options,layers='hand',ghost=0),camera))
        return out

    def others_layers(self,k,width,height,fraction,camera=None,hands=None):
        """exp.246 (the user: This element and the whole video are not in sync: element 4's
        preview did not show element 5 sliding in, element 5's did not show element 4 being
        drawn): (below, above) — the other elements as they are in the whole video at this
        moment of element k, on k's page; below: lower tracks (and earlier on the same track),
        above: higher ones. (None, None) when no other element is there then."""
        try:
            import board, timeline_render
            from dataclasses import replace
            from timeline_model import state_at
            lay=self.timeline_layout(width,height)
            item=next((it for it in lay.items if it.k==k),None)
            if item is None or len(lay.items)<2: return None,None
            seconds=item.start+max(0.,min(1.,float(fraction)))*item.length
            st=state_at(lay,seconds)
            hidden=set(self.hidden_elements())|{k}
            order={it.k:(it.track,it.k) for it in lay.items}
            mine=order[k]
            world=self.preview_world(width,height)
            view=world.frames[k]
            if camera is not None:
                view=board.sub_view(view,*camera.at(fraction),world.aspect)
            def seen(j):
                x,y,w,h=world.place(world.frames[j],view,width,height)
                return w>=2 and x<width and y<height and x+w>0 and y+h>0
            elements=self.timeline_elements(width,height)
            # one hand, as in the whole video: the element whose hand is busy now
            tracks={it.k:it.track for it in lay.items}
            shown=[(j,f) for j,f in st.active if j not in hidden or j==k]
            hk=timeline_render._hand_element(replace(st,active=shown,top=shown[-1][0] if shown else -1),
                                             elements,tracks) if shown else -1
            if hands is not None: hands.append(hk==k or hk<0)     # first item: element k draws its own hand
            out=[]
            for side in (lambda o:o<mine, lambda o:o>mine):
                active=[(j,f) for j,f in st.active if j not in hidden and side(order[j]) and seen(j)]
                finished=[j for j in st.finished if j not in hidden and side(order[j]) and seen(j)]
                if not active and not finished:
                    out.append(None); continue
                part=replace(st,kind='page',active=active,finished=sorted(finished),
                             top=active[-1][0] if active else -1)
                layer=[]
                page=timeline_render._page(world,lay,part,elements,view,width,height,hand_out=layer)
                if hands is not None and any(j==hk for j,_ in active):
                    hands.extend(layer)       # the busy hand of another element: over every picture
                out.append(page)
            return out[0],out[1]
        except Exception as exc:
            import applog; applog.error('Other elements in This element',exc)
            return None,None

    def shown_seconds(self):
        """exp.126: the time of the frame on the screen. Playing (or scrubbing fast), that is
        the nearest video frame, not the exact playhead: the texts on top must be drawn at
        the same moment as the picture under them, or they shake against it in a zoom."""
        exact=self.video_seconds()
        view=getattr(self,'_view',None)
        if not (self.playing or getattr(self,'_scrub_fast',False)) or not view or self.zoomed_out():
            return exact
        try:
            index,count=self.frame_index(self.position)
            return exact+(index/count-self.position)*view['length']
        except Exception:
            return exact

    def frame_index(self,fraction):
        count=max(1,round(self._view['length']*self.PREVIEW_FPS))
        return max(0,min(count,round(fraction*count))),count

    def preview_frame(self,fraction,playing=False):
        """Paused: the exact frame. Playing: the nearest video frame, ready-made when possible,
        else drawn smaller if the computer cannot keep up."""
        if self.zoomed_out():                     # exp.121: not the video's frames
            return self.render_view(fraction,self.PREVIEW_WIDTH if not playing else 640)
        if not playing:
            return self.render_view(fraction,self.PREVIEW_WIDTH)
        index,count=self.frame_index(fraction)
        segment,local,frames,where,k=self.segment_at(index)
        cached=self.segment_cache.get(segment,local,self.PREVIEW_WIDTH)
        stats=getattr(self,'_play_stats',None)
        if stats is not None: stats['ready' if cached is not None else 'drawn']+=1
        if cached is not None:
            return cached
        # exp.126: always the full size. Smaller frames when the computer could not keep up
        # made the picture and the texts change sharpness from one frame to the next (the
        # first title 'palpitated', zoom-ins wobbled); now a slow frame is simply late.
        frame=self.render_segment(where,k,local,frames,self.PREVIEW_WIDTH)
        self.segment_cache.put(segment,local,self.PREVIEW_WIDTH,frame)
        self.schedule_render_bar()
        return frame

    def keep_frame(self,index,frame):
        segment,local,_,_,_=self.segment_at(index)
        self.segment_cache.put(segment,local,self.PREVIEW_WIDTH,frame,disk=self._prerender_all)

    def start_prerender(self):
        """When the preview is idle, make the next frames ready so Play is smooth."""
        if not hasattr(self,'prerender_timer'):
            self.prerender_timer=QTimer(self); self.prerender_timer.setSingleShot(True)
            self.prerender_timer.timeout.connect(self._prerender_tick)
        if not self._prerender_all:
            self._prerender_next=0          # idle: start again from the playhead
        self.prerender_timer.start(1 if self._prerender_all else 450)

    def _prerender_tick(self):
        """exp.181 (the user: very laggy while changing the picture's colours): the frames made
        in the background are drawn on the same thread as the window, so while you are still
        changing things they wait."""
        if not self._prerender_all and time.perf_counter()-getattr(self,'_last_change',0.)<1.2:
            self.prerender_timer.start(400); return
        # exp.204 (the user: lagging, getting stuck): it also waits while you use the mouse,
        # the keyboard or the wheel anywhere in StrokeScribe, so a click is never queued
        # behind a frame being made.
        if not self._prerender_all and time.perf_counter()-_input_watch().last<.8:
            self.prerender_timer.start(300); return
        # exp.74 (the owner: "this warning is very lagging"): and while another window is open over
        # this one. You are looking at that one, and every frame made here stopped it for 0.1-0.3 s.
        if not self._prerender_all and QApplication.activeModalWidget() is not None:
            self.prerender_timer.start(400); return
        started=time.perf_counter()
        self.prerender_step()
        spent=time.perf_counter()-started
        if spent>.12 and not self._prerender_all and self.prerender_timer.isActive():
            # a slow frame: leave the window as much time as the frame took
            self.prerender_timer.start(int(min(spent,.6)*1000))

    def prerender_step(self):
        view=getattr(self,'_view',None)
        if (view is None or not self.isVisible() or self.playing or self.busy or self._preparing or not self.drawing
                or getattr(self,'_plan_deferred',False) or getattr(self,'_plan_waiting',False)
                or (self.builder and self.builder.isRunning()) or (self.worker and self.worker.isRunning())
                or view['token']!=self._view_token()):
            return
        if QApplication.mouseButtons()!=Qt.MouseButton.NoButton:
            # The user is dragging something: wait. A button "held" for more than 5 s
            # without any change is a stale state (it happens after a double-click that
            # opens a window), so pre-render goes on instead of waiting forever.
            self._held_checks=getattr(self,'_held_checks',0)+1
            if self._held_checks<25:
                self.prerender_timer.start(200); return
        else:
            self._held_checks=0
        # exp.181 (the user: very laggy while changing the picture's colours): the frames made
        # in the background are drawn on the same thread as the window, so while you are still
        # changing things it waits, and between frames it leaves the window time to answer.
        index,count=self.frame_index(self.position)
        if not self._prerender_all and self.segment_cache.memory_full(
                self.PREVIEW_WIDTH*round(self.PREVIEW_WIDTH*view['ratio'])*4):
            return                                       # idle pre-render stays in memory
        # From the playhead to the end, then from the start (Pre-render: from the start).
        total=count+1
        target=None
        while self._prerender_next<total:
            step=self._prerender_next
            i=step if self._prerender_all else (index+step)%total
            segment,local,frames,where,k=self.segment_at(i)
            if not self.segment_cache.has(segment,local,self.PREVIEW_WIDTH):
                target=(i,segment,local,frames,where,k); break
            self._prerender_next+=1
        if target is None:
            if self._prerender_all:
                self.segment_cache.flush()          # HENRY II: every frame on disk before "finished"
                self._prerender_all=False
                self.update_prerender_button(done=True)
            return
        i,segment,local,frames,where,k=target
        try:
            self._layout_frame={}           # HENRY II: one timeline layout for the whole frame
            try:
                frame=self.render_segment(where,k,local,frames,self.PREVIEW_WIDTH)
            finally:
                self._layout_frame=None
        except Exception as exc:
            # exp.101: an error here used to stop pre-render silently ("Rendering frame 1"
            # for ever). Say what happened, skip the frame and go on.
            import applog
            failures=getattr(self,'_prerender_failures',0)+1
            self._prerender_failures=failures
            if failures<=3: applog.error(f'Pre-render: frame {i+1} could not be made',exc)
            label=f'element {k+1}' if where=='scene' else (f'the move after element {k+1}' if where=='join' else 'this element')
            self.status.setText(f'Pre-render skipped a frame of {label}: {str(exc)[:160]}')
            dialog=getattr(self,'prerender_dialog',None)
            if dialog is not None and hasattr(dialog,'show_problem'):
                dialog.show_problem(f'Some frames of {label} could not be made: {str(exc)[:200]}')
            self._prerender_next+=1
            if self._prerender_all and failures>200:
                self._prerender_all=False
                self.update_prerender_button()
                self.status.setText(f'Pre-render stopped: frames of {label} cannot be made ({str(exc)[:160]}).')
                return
            self.prerender_timer.start(1)
            return
        from prerender_dialog import keep_render
        # Kept on disk too when the render is to be kept after closing (exp.103), not only
        # with the Pre-render button.
        self.segment_cache.put(segment,local,self.PREVIEW_WIDTH,frame,disk=self._prerender_all or keep_render(),
                               later=self._prerender_all)      # HENRY II: written by a thread of its own
        if self._prerender_all:
            self.update_prerender_button()
        else:
            self.schedule_render_bar()
        self.prerender_timer.start(1 if self._prerender_all else 40)

    def ready_frames(self):
        """(frames ready, frames in the video) of the preview (for tests and the status)."""
        if getattr(self,'_view',None) is None: return 0,0
        count=self.frame_index(1.)[1]
        ready=0
        for i in range(count+1):
            segment,local,_,_,_=self.segment_at(i)
            if self.segment_cache.has(segment,local,self.PREVIEW_WIDTH): ready+=1
        return ready,count+1

    def prerender_whole(self):
        """Pre-render: make every frame of the current preview ready (kept on disk too).
        Click again to stop. Only segments that changed are drawn again later."""
        if self._prerender_all:
            self._prerender_all=False
            self.update_prerender_button()
            return
        if not self.drawing or self.board_mode(): return
        self.playing=False
        if getattr(self,'_plan_deferred',False):
            self._look_preview=False; self._plan_now=True; self.refresh()   # plan the brushes first (with its card)
            if getattr(self,'_plan_deferred',False): return
        if getattr(self,'_view',None) is None and not self.build_view(): return
        self._prerender_all=True; self._prerender_next=0; self._prerender_failures=0
        from prerender_dialog import PrerenderDialog
        dialog=PrerenderDialog(self)
        def closed(result):
            if self._prerender_all:                  # Cancel (or closed): stop where it is
                self._prerender_all=False
                self.update_prerender_button()
                self.status.setText('Pre-render stopped. The frames made so far stay ready (green on the timeline).')
            self.prerender_dialog=None
            dialog.deleteLater()
        dialog.finished.connect(closed)
        self.prerender_dialog=dialog
        dialog.open()
        self.update_prerender_button()
        self.start_prerender()

    def update_prerender_button(self,done=False):
        self.schedule_render_bar()
        dialog=getattr(self,'prerender_dialog',None)
        button=getattr(self,'prerender_button',None)
        if button is None: return
        if self._prerender_all:
            total=self.frame_index(1.)[1]+1 if getattr(self,'_view',None) else 1
            percent=min(99,round(100*self._prerender_next/max(1,total)))
            button.setText(f'Stop pre-render ({percent}%)')
            if dialog is not None: dialog.show_progress(self._prerender_next,total)
        else:
            button.setText('Pre-render')
            if done:
                self.status.setText('Pre-render finished: the preview plays from ready-made frames.')
                if dialog is not None: dialog.accept()

    # ------------------------------------------------ render bar over the timeline
    def schedule_render_bar(self):
        """Red where preview frames are not ready, green where they are (like Filmora)."""
        if not hasattr(self,'render_bar_timer'):
            self.render_bar_timer=QTimer(self);self.render_bar_timer.setSingleShot(True)
            self.render_bar_timer.setInterval(250)
            self.render_bar_timer.timeout.connect(self.update_render_bar)
        if not self.render_bar_timer.isActive(): self.render_bar_timer.start()

    def render_runs(self):
        """[(first frame, last frame, ready)] of the current preview, and the frame count."""
        if getattr(self,'_view',None) is None: return [],0
        count=self.frame_index(1.)[1]+1
        runs=[]
        i=0
        while i<count:
            # exp.120: one fingerprint per segment, not per frame (the bar was slow to draw).
            segment,local,frames,_,_=self.segment_at(i)
            n=max(1,min(count-i,frames-local))
            for j in range(n):
                ready=self.segment_cache.has(segment,local+j,self.PREVIEW_WIDTH)
                if runs and runs[-1][2]==ready: runs[-1][1]=i+j
                else: runs.append([i+j,i+j,ready])
            i+=n
        return [tuple(r) for r in runs],count

    def update_render_bar(self):
        timeline=getattr(self,'stage_timeline',None)
        if timeline is None or not hasattr(timeline,'set_render_state'): return
        try:
            runs,count=self.render_runs()
        except Exception:
            runs,count=[],0
        timeline.set_render_state(runs,count,self.PREVIEW_FPS)

    def scrub(self,value):
        self.position=value/1000
        if self.playing and self.preview_sound is not None:
            self.sync_preview_sound()     # user moved the playhead while playing
        # exp.120: while the playhead is dragged, ready-made frames are shown (like Play);
        # the exact frame is drawn when the mouse stops.
        tl=getattr(self,'stage_timeline',None)
        dragging=self.slider.isSliderDown() or (tl is not None and getattr(tl,'_drag',None)==('seek',))
        if dragging and not self.playing:
            self._scrub_fast=True
            if not hasattr(self,'_scrub_settle'):
                self._scrub_settle=QTimer(self); self._scrub_settle.setSingleShot(True)
                self._scrub_settle.timeout.connect(self._scrub_done)
            self._scrub_settle.start(160)
        self._playhead_only=True
        self.refresh()

    def _scrub_done(self):
        if not getattr(self,'_scrub_fast',False): return
        self._scrub_fast=False
        if not self.playing and not getattr(self,'_closed',False):
            self._playhead_only=True; self.refresh()
    def toggle(self):
        if not self.drawing or self.busy: return
        # exp.193: Play on the Board plays the whole video on the Board (seen from above)
        if self.position>=1: self.slider.setValue(0)
        self.playing=not self.playing; self.last=time.perf_counter(); self.sync_workspace()
        if self.playing: self.start_play_stats()
        else: self.log_play_stats()
        self.keep_split('Play pressed')
        self.sync_preview_sound()

    # Play statistics in the log (exp.103): how many frames came ready-made and how long
    # each step took, so a lagging playback can be explained from the user's log.
    def start_play_stats(self):
        self._play_stats=dict(ticks=0,ready=0,drawn=0,ms=0.,worst=0.,late=0,last=time.perf_counter(),
                              start=self.position)

    def log_play_stats(self):
        stats=getattr(self,'_play_stats',None)
        self._play_stats=None
        if not stats or stats['ticks']<10: return
        import applog
        view=getattr(self,'_view',None) or {}
        applog.info('Play (%s): %d steps, frames ready-made %d, drawn while playing %d; '
                    'per step %.1f ms on average, slowest %.0f ms; %d steps came late (over 50 ms apart); '
                    'memory for frames %.0f MB'
                    % ('whole video' if view.get('all') else 'this element',stats['ticks'],stats['ready'],
                       stats['drawn'],stats['ms']/stats['ticks'],stats['worst'],stats['late'],
                       self.segment_cache.memory_budget/1024**2))

    def sync_preview_sound(self):
        """Start the soundtrack at the playhead when playing; stop it otherwise."""
        wants=self.sound_on.isChecked() or self.audio_path
        if not self.playing or not wants or not self.sound_preview.isChecked() or self.all_scenes():
            if self.preview_sound is not None: self.preview_sound.stop()
            return
        try:
            if self.preview_sound is None: self.preview_sound=PreviewSound()
            options=self.options(); options.pop('fps',None)
            ratio=options['height']/options['width']
            options['width']=960; options['height']=round(960*ratio)
            effects=self.sound_volume.value()/100 if self.sound_on.isChecked() else None
            self.preview_sound.play(self.drawing,options,effects,self.position*self.timeline_length())
            self.last=time.perf_counter()     # sound preparation must not skip frames
        except Exception as exc:
            self.status.setText('Preview sound unavailable: '+str(exc)[:160])
    def restart(self):
        if not self.drawing or self.busy: return
        if self.board_mode(): self.preview_scope.setCurrentIndex(1)
        self.slider.setValue(0); self.playing=True; self.last=time.perf_counter(); self.sync_workspace()
        self.sync_preview_sound()
    def remember_split(self):
        """exp.175: the preview / timeline split the user dragged to."""
        self._user_split=list(self.vertical_splitter.sizes())

    def keep_split(self,why=''):
        """exp.175 (the user: the preview shrank every time Play was pressed): put the split
        back where the user left it when something else moved it, and say in the log what
        moved it, so the cause can be found."""
        want=getattr(self,'_user_split',None)
        split=getattr(self,'vertical_splitter',None)
        if not want or split is None: return
        now=list(split.sizes())
        if now==want or sum(now)!=sum(want): return
        try:
            import applog
            top,bottom=split.widget(0),split.widget(1)
            applog.info('Preview size changed by itself (%s): %s -> %s; smallest the preview area '
                        'allows %d, smallest the timeline area allows %d (timeline %d..%d)' % (
                            why,want,now,top.minimumSizeHint().height(),bottom.minimumSizeHint().height(),
                            self.stage_timeline.minimumHeight(),self.stage_timeline.maximumHeight()))
        except Exception:
            pass
        split.setSizes(want)
        if list(split.sizes())!=want and not getattr(self,'_split_logged',False):
            self._split_logged=True
            try:
                import applog; applog.info('Preview size: could not put it back, now %s' % list(split.sizes()))
            except Exception:
                pass

    @property
    def playing(self):
        return getattr(self,'_playing',False)

    @playing.setter
    def playing(self,value):
        # exp.10: the 30-a-second play timer runs only while playing (it used to wake the
        # app all the time, also when idle)
        self._playing=bool(value)
        timer=getattr(self,'timer',None)
        if timer is not None:
            if self._playing:
                if not timer.isActive(): timer.start(33)
            else:
                timer.stop()

    def tick(self):
        if not self.playing or not self.drawing or self.busy: return
        view=getattr(self,'_view',None)
        length=view['length'] if view is not None and view['token']==self._view_token() else self.timeline_length()
        if self.board_mode(): length=self.timeline_layout().total      # exp.193: the whole video on the Board
        now=time.perf_counter(); self.position=min(1,self.position+(now-self.last)/max(1e-3,length)); self.last=now
        self.slider.blockSignals(True); self.slider.setValue(round(self.position*1000)); self.slider.blockSignals(False)
        stats=getattr(self,'_play_stats',None)
        began=time.perf_counter()
        self._playhead_only=True; self.refresh()
        self.keep_split('playing')
        if stats is not None:
            spent=(time.perf_counter()-began)*1000
            stats['ticks']+=1; stats['ms']+=spent; stats['worst']=max(stats['worst'],spent)
            if (began-stats['last'])*1000>50: stats['late']+=1
            stats['last']=began
        if self.position>=1:
            self.playing=False; self.sync_workspace()
            self.log_play_stats()
            if self.preview_sound is not None: self.preview_sound.stop()
    def save(self,span=None,only=None,parts=None):
        """Export. exp.25 (like Filmora's right-click Export Selected Clips / Export Selected
        Range): `span` (start, end) exports only that part of the whole video; `only` (an
        element) shows just that element, as it is in the video (its camera, its Hand motion)."""
        # parts (SPEC-002): Export separately, one video per part (separate_export.py)
        # exp.72: a button's click (True/False) is never a range or an element
        if not isinstance(span,(tuple,list)): span=None
        if isinstance(only,bool): only=None
        if not self.drawing or (self.builder and self.builder.isRunning()) or (self.worker and self.worker.isRunning()): return
        title=('Export separately: choose where; a new folder with the videos will be created' if parts else
               'Export element: choose where; a new sequence folder will be created' if only is not None else
               'Export range: choose where; a new sequence folder will be created' if span is not None else
               'Choose destination; a new sequence folder will be created')
        parent=QFileDialog.getExistingDirectory(self,title)
        if not parent: return
        import renders; renders.remember(parent)           # listed on Home > Renders folder
        import copy
        folder=Path(parent)/datetime.now().strftime('StrokeScribe_%Y%m%d_%H%M%S_%f')
        options=self.options()
        options['overlays']=self.titles_for_element()      # this element alone: its time (exp.116)
        if getattr(self,'cameras',None) and len(self.scenes)<2:      # exp.119: the Camera track
            import camera_clips
            options['video_camera']=(0.,camera_clips.signature([c for c in self.cameras if not c.get('off')]),tuple(self.camera_moves()))
        if parts or len(self.scenes)>1 and (self.export_all_scenes.isChecked() or span is not None):
            self._leave_scene()
            scene_list=[dict(state=copy.deepcopy(s['state']),transition=s['transition'],
                             transition_seconds=s['transition_seconds'],board=s.get('board'),
                             start=s.get('start'),track=s.get('track') or 0,
                             hidden=bool(self.track_flag(s,'hidden')),muted=bool(self.track_flag(s,'muted')),
                             art_off=bool(s.get('art_off')),hand_off=bool(s.get('hand_off')),
                             hand_link=bool(s.get('hand_link')),glide_path=s.get('glide_path'),hand_flow=s.get('hand_flow'),
                             hand_end=s.get('hand_end'),hand_start=s.get('hand_start'),hand_begin=s.get('hand_begin'),
                             _motion_cut=s.get('_motion_cut'),_motion_cut_at=s.get('_motion_cut_at'),   # exp.38/40/44/46
                             glide=s.get('glide'))
                        for s in self.scenes]
            self.scenes[self.scene_index]['state']=None       # still edited here
            titles=copy.deepcopy(self.visible_titles())
            if only is not None:            # just this element: the others (and the texts) not shown
                for j,item in enumerate(scene_list):
                    if j!=only: item['hidden']=True
                titles=[]
            self.worker=SceneExporter(scene_list,folder,self.settings_state(),self.hand,titles,
                                      copy.deepcopy([c for c in getattr(self,'cameras',[]) if not c.get('off')]),
                                      span=span,parts=parts)
        else:
            self.worker=None
        if self.worker is None: self.worker=Exporter(copy.deepcopy(self.drawing),folder,options,
                             self.mov.isChecked(),self.webm.isChecked(),
                             self.webm_quality.value(),self.keep_png.isChecked(),
                             mp4=self.mp4.isChecked(),
                             **self.export_backgrounds(),
                             sound_volume=self.sound_volume.value()/100 if self.sound_on.isChecked() else None)
        self.worker.progress.connect(self.export_progress); self.worker.done.connect(lambda p:self.export_done('Saved: '+p)); self.worker.done.connect(lambda _p: self.export_done_sound.isChecked() and play_finished_sound()); self.worker.failed.connect(lambda e:self.export_done('Export stopped: '+e)); self.worker.finished.connect(self.export_finished)
        self.export.setEnabled(False); self.quick_export.setEnabled(False); self.cancel.setEnabled(True); self.status.setText('Exporting locally…')
        # Export timer: elapsed time, frame count and an estimate of time left.
        self.export_started=time.perf_counter(); self.export_step=(0,0); self.export_encoding=False
        if not hasattr(self,'export_clock'):
            self.export_clock=QTimer(self); self.export_clock.setInterval(250)
            self.export_clock.timeout.connect(self.update_export_status)
        self.export_clock.start(); self.worker.start()
    def export_clip(self,k):
        """exp.25 (Filmora's Export Selected Clips): element k alone, as it is in the video
        (its own time, its camera and Hand motion), from its start to its end."""
        item=next((it for it in self.timeline_layout().items if it.k==k),None) if len(self.scenes)>1 else None
        if item is None:
            self.save(); return
        self.save(span=(item.start,item.start+item.length),only=k)

    def export_range(self,start,end):
        """exp.25 (Filmora's Export Selected Range): the whole video between start and end."""
        if end-start<=1e-3 or not self._can_export(): return
        import separate_export
        if separate_export.ask(self,(start,end)): self.save(span=(start,end))

    def _can_export(self):
        return bool(self.drawing) and not (self.builder and self.builder.isRunning()) \
            and not (self.worker and self.worker.isRunning())

    def export_separately(self,span=None,only=None):
        """SPEC-002 (the user, for Filmora): each element, the texts and the whole hand as videos
        of their own: the range `span`, the element `only`, or the whole video."""
        if not self._can_export(): return
        import separate_export
        if only is not None:
            item=next((it for it in self.timeline_layout().items if it.k==only),None)
            if item is None: return
            span=(item.start,item.end)
        parts=separate_export.parts_of(self,span,only)
        if not parts:
            notify(self,'There is nothing to see in this part of the video.','warning'); return
        parts=separate_export.ask(self,span,parts)
        if parts: self.save(span=span,only=only,parts=parts)

    def export_elapsed(self):
        return format_seconds(time.perf_counter()-getattr(self,'export_started',time.perf_counter()))
    def update_export_status(self):
        i,n=self.export_step
        spent=time.perf_counter()-self.export_started
        if n:
            left=f'  •  about {format_seconds(spent/i*(n-i))} left' if i>=5 else ''
            self.status.setText(f'Exporting frame {i} / {n}  •  {format_seconds(spent)} elapsed{left}')
        elif self.export_encoding:
            self.status.setText(f'Encoding video…  •  {format_seconds(spent)} elapsed')
    def export_progress(self,i,n):
        # (0, 0) is the worker's signal that frame rendering is done and a
        # video encoder (FFmpeg) is running.
        self.progress.setRange(0,n); self.progress.setValue(i); self.export_step=(i,n)
        self.export_encoding=(n==0)
        self.update_export_status()
    def export_done(self,message):
        import applog; applog.info('Export finished: %s (took %s)',message,self.export_elapsed())
        if hasattr(self,'export_clock'): self.export_clock.stop()
        self.status.setText(f'{message}  •  took {self.export_elapsed()}'); self.status.setWordWrap(True)
        notify(self,f'{message}  •  took {self.export_elapsed()}','warning' if message.startswith('Export stopped') else 'done',6)
    def export_finished(self):
        if hasattr(self,'export_clock'): self.export_clock.stop()
        self.cancel.setEnabled(False); self.progress.setRange(0,100); self.progress.setValue(100); self.sync_workspace()
    def cancel_export(self):
        if self.worker:
            self.worker.requestInterruption()
            self.status.setText('Cancelling after current frame. FFmpeg encoding, if started, must finish.')
    # ------------------------------------------------------------ updates
    def update_found(self,version):
        """A new version is ready: show the update banner."""
        self.latest_version=version
        short=version.replace('0.5.3-','').replace('experimental','exp')
        self.update_button.setText(f'⬆ Update to {short}')
        self.update_banner_text.setText(f'✨  A new version of StrokeScribe is ready: {version}')
        self.banner_update.setText('Update now'); self.banner_update.setEnabled(True)
        self.banner_news.show(); self.banner_later.show()
        self._banner_state='ready'
        self.update_banner.show()

    def banner_update_clicked(self):
        """Update now → download and install; Restart now → start the new version."""
        state=getattr(self,'_banner_state','ready')
        if state=='updated':
            self.restart_after_update(); return
        if state=='failed':
            self.open_updates(); return
        if not self.confirm_before_app_update():
            return
        import updater
        from update_dialog import UpdateWorker
        settings=updater.load_settings()
        self.banner_update.setEnabled(False); self.banner_later.hide(); self.banner_news.hide()
        self.update_banner_text.setText('Downloading and installing the new version…')
        self.banner_worker=UpdateWorker('update',token=settings.get('token') or None,branch=settings['branch'])
        self.banner_worker.progress.connect(lambda p,text: self.update_banner_text.setText(text))
        self.banner_worker.done.connect(self.banner_update_done)
        self.banner_worker.failed.connect(self.banner_update_failed)
        self.banner_worker.start()

    def banner_update_done(self,result):
        _,info=result
        self._banner_state='updated'
        self.update_banner_text.setText(f'✅  Updated to {info["version"]}. Restart StrokeScribe to use it.')
        self.banner_update.setText('Restart now'); self.banner_update.setEnabled(True)
        self.banner_later.setText('Later'); self.banner_later.show()

    def banner_update_failed(self,message):
        self._banner_state='failed'
        self.update_banner_text.setText('The update did not finish: '+message.splitlines()[0][:160])
        self.banner_update.setText('Details…'); self.banner_update.setEnabled(True)
        self.banner_later.show()

    def check_local_update(self):
        """A new version was installed into this folder: offer to restart (never automatic)."""
        import local_update
        self._local_update_stamp,note=local_update.newer_note(self._local_update_stamp)
        if note is None:
            return False
        name=note['version'] or 'a new version'
        text=f'✅  {name} was installed on this PC.'
        if note['changes']:
            text+=f'  {note["changes"]}'
        text+='  Restart StrokeScribe to use it.'
        self._banner_state='updated'
        self.update_banner_text.setText(text)
        self.banner_update.setText('Restart now'); self.banner_update.setEnabled(True)
        self.banner_news.hide()
        self.banner_later.setText('Later'); self.banner_later.show()
        self.update_banner.show()
        if self.home_visible():
            # The banner sits under Home; ask there instead (Restart / Later).
            box=QMessageBox(self)
            box.setWindowTitle('New version installed')
            box.setIcon(QMessageBox.Icon.Information)
            box.setText(text.replace('✅  ',''))
            restart=box.addButton('Restart now',QMessageBox.ButtonRole.AcceptRole)
            box.addButton('Later',QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is restart:
                self.restart_after_update()
        return True

    def show_whats_new(self):
        import updater
        version=self.latest_version
        try:
            settings=updater.load_settings()
            text=updater.whats_new(settings.get('token'),version,settings['branch'])
        except Exception as exc:
            text=''
        QMessageBox.information(self,f"What's new in {version}",text or 'No notes for this version.')

    def open_updates(self):
        from update_dialog import UpdateDialog
        UpdateDialog(self,self.latest_version).exec()

    def restart_after_update(self):
        """Confirm and spawn the replacement before closing this working app.

        A failed restart never leaves the user without an application window.
        """
        if ((self.font_worker and self.font_worker.isRunning())
                or (self.builder and self.builder.isRunning())
                or (self.worker and self.worker.isRunning())):
            QMessageBox.information(self, 'Restart',
                'Wait for downloads, analysis, or export to finish before restarting.')
            return False
        if not self.confirm_leave_project('restart StrokeScribe'):
            return False
        import updater
        # HENRY II 2026-12-04: the new window opens the same project again.
        reopen = None if self.home_visible() else getattr(self, 'project_path', None)
        try:
            new_process = updater.restart(reopen=reopen)
        except Exception as exc:
            QMessageBox.warning(self, 'Restart',
                'Could not launch the new StrokeScribe. This window will stay open.\n\n' + str(exc))
            return False
        # We just confirmed a save/discard decision; do not ask twice.
        self._restart_preconfirmed = True
        try:
            self.close()
        finally:
            self._restart_preconfirmed = False
        if self.isVisible():
            # A late export or another close veto must not leave two copies
            # running; stop the newly launched child where possible.
            if new_process is not None and hasattr(new_process, 'terminate'):
                try:
                    new_process.terminate()
                except Exception:
                    pass
            return False
        QApplication.instance().quit()
        return True

    def closeEvent(self,event):
        if self.preview_sound is not None: self.preview_sound.stop()
        if self.font_worker and self.font_worker.isRunning():
            QMessageBox.information(self,'Font downloads',
                'Please wait for the current font download to finish.')
            event.ignore()
            return
        if self.builder and self.builder.isRunning():
            QMessageBox.information(self,'Image analysis','Please wait for image analysis to finish.'); event.ignore(); return
        if self.worker and self.worker.isRunning():
            self.cancel_export(); QMessageBox.information(self,'Export running','Please wait for the current export to stop before closing.'); event.ignore()
        else:
            if (getattr(self,'close_to_home',False) and not getattr(self,'_quitting',False)
                    and not getattr(self,'_restart_preconfirmed',False) and not self.home_visible()):
                # exp.109: X in a project goes back to Home (the project stays open behind it);
                # X on Home, or File > Exit, closes StrokeScribe.
                event.ignore()
                self.show_home()
                return
            if not getattr(self, '_restart_preconfirmed', False) and not self.confirm_leave_project('close StrokeScribe'):
                event.ignore()
                return
            if self.ai_engine is not None:
                self.ai_engine.stop()        # never leave the AI engine running
            # Only a successful close stops autosaving; a rejected close must
            # leave the recovery timer active for the still-open project.
            self._closed=True
            self.autosave_timer.stop()
            try:
                from prerender_dialog import keep_render
                if not keep_render(): self.segment_cache.clear_disk()   # no render left on disk
                else: self.segment_cache.flush()     # HENRY II: kept frames all written before closing
            except Exception:
                pass
            if not getattr(self,'_keep_autosave',False):
                import autosave; autosave.clear()
            event.accept()

if __name__=='__main__':
    app=QApplication(sys.argv); app.setStyle('Fusion'); window=Window()
    if len(sys.argv)>1:
        try: window.set_drawing(import_svg(sys.argv[1]))
        except Exception as e: QMessageBox.warning(window,'Cannot import',str(e))
    window.showMaximized(); sys.exit(app.exec())
