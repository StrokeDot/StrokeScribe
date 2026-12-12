"""One frame of the final video, exactly as preview and export show it.

Order: render the artwork (larger when the camera is zoomed in), apply Artwork
size, put the hand on its own layer, crop the camera view, then the optional
lettering background.
"""
from __future__ import annotations
from collections import OrderedDict


RENDER_KEYS = {'width', 'height', 'duration', 'fade_duration', 'hold_duration', 'final_image', 'thickness',
               'hand', 'hand_scale', 'anchor', 'reveal_mode', 'brush_width', 'painting_hand',
               'stroke_spacing', 'artwork_scale', 'paper_cleanup','paper_tolerance','paper_softness',
               'paint_look', 'pencil_first', 'display_image'}


# What a frame shows (Export tab -> Export): everything, only the moving hand
# (to put over your own text or picture in a video editor), or only the
# artwork without any hand.
LAYERS = {'Drawing and hand': 'all', 'Hand only (no drawing)': 'hand', 'Drawing only (no hand)': 'art'}


def _blank(like):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    out = QImage(like.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    return out


def offset_of(opts):
    """(dx, dy) of the picture's position on the page, as fractions of the frame."""
    dx, dy = opts.get('offset') or (0., 0.)
    return float(dx), float(dy)


def shift(frame, dx, dy):
    """The frame moved by (dx, dy) fractions of its size (Position on the page)."""
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return frame
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter
    out = _blank(frame)
    p = QPainter(out)
    p.drawImage(QPointF(round(dx * frame.width()), round(dy * frame.height())), frame)
    p.end()
    return out


def _ghosted(art, top, opacity):
    """`top` over a faint copy of `art` (preview of Hand only: you still see what is written)."""
    from PySide6.QtGui import QPainter
    out = _blank(top)
    p = QPainter(out)
    p.setOpacity(opacity); p.drawImage(0, 0, art)
    p.setOpacity(1.); p.drawImage(0, 0, top)
    p.end()
    return out


def _core(drawing, fraction, opts, camera_path=None, camera_fraction=None):
    """Artwork without the erase stage or lettering background. exp.149 (the user): the hand
    is not drawn into the picture any more: where it is goes to `last_hand_spec()` and the
    caller draws it on the screen, at the same size whatever the camera does (it grew with
    the zooms, and it hid under other pictures). The hand travelling to / from its corner
    (opts['_travel']) and hiding (Hand row) are in the spec too."""
    travel = opts.get('_travel')
    got = {}
    frame = _core_body(drawing, fraction, opts, camera_path, camera_fraction, got)
    if travel is not None and travel[0] == 'in':
        # Nothing drawn yet: the picture at 0 (the pen's first point came from a tiny step in).
        frame = _core_body(drawing, 0., opts, camera_path, camera_fraction, {})
    elif travel is not None and not got.get('hands') and len(travel) > 3 and travel[3] is not None:
        # exp.148: no hand where it stopped painting: it goes back from the last point of the lines.
        last = {}
        _core_body(drawing, travel[3], opts, camera_path, camera_fraction, last)
        if last.get('hands'):
            got = last
    _set_spec(None if opts.get('_hand_gone') else _spec_from(got, opts, frame, travel))
    return frame


def _core_body(drawing, fraction, opts, camera_path=None, camera_fraction=None, moving=None):
    from camera import crop, render_size
    from engine import render, scale_animation_frame
    from hand_layer import capture
    layers = opts.get('layers', 'all')
    ghost = float(opts.get('ghost', 0) or 0)
    dx, dy = offset_of(opts)
    items = opts.get('overlays') if layers != 'hand' else None
    seconds = opts.get('_seconds')
    opts = {k: v for k, v in opts.items() if k in RENDER_KEYS}
    scale = opts.pop('artwork_scale', 1.0)
    width, height = opts['width'], opts['height']
    if camera_path is not None and camera_fraction is not None and getattr(camera_path, 'clips', None):
        # exp.126: the camera clips run on the video's clock. `fraction` here is the drawing's
        # own (faster when the element has a pause or a way out), so a zoom ran ahead of the
        # pictures under it and jumped back at the end: the picture moved during a zoom-in.
        fraction_for_camera = camera_fraction
    else:
        fraction_for_camera = fraction
    zoom, cx, cy = camera_path.at(fraction_for_camera) if camera_path is not None else (1., .5, .5)
    big_w, big_h = render_size(width, height, zoom)
    opts['width'], opts['height'] = big_w, big_h
    with capture() as hands:
        if opts.get('final_image') is not None and not opts['final_image'].isNull():
            from color_reveal import render_color_timeline
            frame = render_color_timeline(drawing, fraction, **opts)
        else:
            frame = render(drawing, fraction, big_w, big_h, opts.get('thickness', 1.),
                           opts.get('hand'), opts.get('hand_scale', .18), opts.get('anchor', (.1, .1)))
    if moving is not None:          # exp.143: the hand is drawn later, on its way
        moving.update(hands=list(hands), big=(big_w, big_h), scale=float(scale or 1.), offset=(dx, dy),
                      zoom=zoom, centre=(cx, cy))
        hands.clear()
    from hand_layer import draw_captured
    # The hand goes on after the picture is scaled AND moved to its place on the page
    # (exp.102): moved with the picture, it was cut where the moved frame ended (a
    # straight edge through the arm when Position X / Y was not 0).
    if layers == 'hand':
        hand_only = _blank(frame)
        if ghost > 0:
            hand_only = _ghosted(shift(scale_animation_frame(frame, scale, None), dx, dy), hand_only, ghost)
        frame = draw_captured(hand_only, hands, scale, (dx, dy))
        return crop(frame, width, height, zoom, cx, cy)
    elif items and seconds is not None:
        # Overlays go over the drawing and under the hand.
        import overlays
        from hand_layer import draw_captured
        from PySide6.QtCore import QRectF
        frame = shift(scale_animation_frame(frame, scale, None), dx, dy)
        if frame is not None:
            frame = frame.copy()
        overlays.paint(frame, items, seconds, hands=False)     # exp.30: a sticker's hand after the crop
        if layers != 'art' and hands:
            f = float(scale) or 1.
            moved = [(QRectF(r.x() + dx * big_w / f, r.y() + dy * big_h / f, r.width(), r.height()), h)
                     for r, h in hands]
            frame = draw_captured(frame, moved, scale)
        big = (frame.width(), frame.height())
        out = crop(frame, width, height, zoom, cx, cy)
        if layers != 'art' and overlays.hand_items(items, seconds, *big):
            # the camera zoomed the picture (rendered bigger, then cut): the hand keeps its size
            left = max(0, min(big[0] - width, int(round(cx * big[0] - width / 2)))) if zoom > 1.0001 else 0
            top = max(0, min(big[1] - height, int(round(cy * big[1] - height / 2)))) if zoom > 1.0001 else 0
            if out is frame:
                out = out.copy()
            overlays.paint_hands(out, items, seconds, big, lambda px, py: (px - left, py - top))
        return out
    elif layers == 'art':
        frame = shift(scale_animation_frame(frame, scale, None), dx, dy)
    else:
        frame = shift(scale_animation_frame(frame, scale, None), dx, dy)
        frame = draw_captured(frame, hands, scale, (dx, dy))
    return crop(frame, width, height, zoom, cx, cy)


def split_erase(drawing, fraction, options):
    """(base options, erase settings or None, base fraction or None, erase progress or None)."""
    opts = dict(options)
    erase = opts.pop('erase', None)
    if not erase or not erase.get('mode'):
        return opts, None, fraction, None
    base = timeline_seconds(drawing, opts)
    total = base + max(.1, float(erase.get('seconds', 3)))
    t = max(0., min(1., float(fraction))) * total
    if t <= base:
        return opts, erase, t / base if base > 0 else 1., None
    return opts, erase, None, (t - base) / (total - base)


_ERASE_CACHE = {}
_PER_FRAME = {'_video_t', '_travel', '_seconds'}


def _erase_key(drawing, opts, erase):
    def simple(v):
        if hasattr(v, 'cacheKey'):
            return ('img', v.cacheKey())
        if isinstance(v, (int, float, str, bool)) or v is None:
            return v
        # Lists and dicts made again for every frame must give the same key (by value,
        # not by id), or the finished picture is drawn again each frame: playback lags.
        if isinstance(v, (tuple, list)):
            return tuple(simple(x) for x in v)
        if isinstance(v, dict):
            return tuple(sorted((str(k), simple(x)) for k, x in v.items()))
        return id(v)
    return (id(drawing), tuple(id(s) for s in drawing.strokes),
            # exp.16: how a text looks (ink colour, effects) without new strokes; the finished
            # picture kept the old look after a colour or effect change
            getattr(drawing, 'font_color', None), repr(getattr(drawing, 'text_effects', None)),
            # exp.185 (the user: erasing is so laggy): the moment in the video changes every frame;
            # in the key it made the eraser's route be planned again for every frame (1.4 s each).
            tuple(sorted((k, simple(v)) for k, v in opts.items() if k not in _PER_FRAME)),
            erase.get('mode'), round(float(erase.get('size', .08)), 4))


def erase_setup(drawing, opts, erase):
    """(finished frame, ErasePlan) for these options, cached."""
    import eraser
    import motion
    opts = dict(opts, offset=(0., 0.))      # planned in place; compose_frame moves the result
    if erase.get('mode') in EXITS:
        return finished_picture(drawing, opts), None        # an effect, no eraser route
    key = _erase_key(drawing, opts, erase)
    if key in _ERASE_CACHE:
        return _ERASE_CACHE[key]
    hold = _core(drawing, 1., dict(opts, layers='all', ghost=0))     # the real picture
    size = float(erase.get('size', .08))
    if erase.get('mode') == 'lines':
        strokes = motion.strokes_on_canvas(drawing, opts['width'], opts['height'],
                                           float(opts.get('artwork_scale', 1.)))
        plan = eraser.plan_lines(hold, strokes, size)
    else:
        plan = eraser.plan_zigzag(hold, size)
    if len(_ERASE_CACHE) > 6:
        _ERASE_CACHE.clear()
    _ERASE_CACHE[key] = (hold, plan)
    return hold, plan


# How an element comes in (instead of being drawn by the hand) and goes out (instead of
# being erased): the same effects as the overlays (overlays._effect).
ENTRANCES = {'Draw with the hand': 'draw', 'Fade in': 'Fade', 'Pop in': 'Pop', 'Zoom in': 'Zoom',
             'Spin in': 'Spin', 'Slide in from the left': 'Slide from left',
             'Slide in from the right': 'Slide from right', 'Slide in from the top': 'Slide from top',
             'Slide in from the bottom': 'Slide from bottom', 'Ink appearance': 'Ink',
             'Already there': 'Already'}
# exp.206 (the user, like VideoScribe): an element that is already on its page, finished, from
# the start of the video: no hand, no effect. When the camera comes to it, it is waiting there.
# Its clip is only the time the camera looks at it (Pause after; ALREADY_LOOK when none).
ALREADY = 'Already'
ALREADY_LOOK = 1.0


def is_already(options):
    return (options or {}).get('entrance') == ALREADY
EXITS = {'fade': 'Fade', 'pop': 'Pop', 'zoom': 'Zoom', 'spin': 'Spin', 'out-left': 'Slide from left',
         'out-right': 'Slide from right', 'out-top': 'Slide from top', 'out-bottom': 'Slide from bottom',
         'blur': 'Blur', 'wipe': 'Wipe'}          # exp.16: Blur out, Wipe out (Filmora-like)
# exp.16 (the user, like Filmora's Loop animations): while a finished element is on screen it can
# move gently, round and round. Its own time starts when its drawing is done.
LOOPS = {'None': None, 'Float': 'float', 'Pulse': 'pulse', 'Sway': 'sway', 'Breathe': 'breathe'}
LOOP_EASE_IN = .6          # seconds: the movement grows from nothing, no jump when it starts


def loop_state(kind, t):
    """(opacity, dy as a share of the height, scale, rotation) of a loop, t seconds in."""
    import math
    if not kind or t <= 0:
        return 1., 0., 1., 0.
    grow = min(1., t / LOOP_EASE_IN)
    if kind == 'float':
        return 1., -.012 * grow * math.sin(2 * math.pi * t / 2.6), 1., 0.
    if kind == 'pulse':
        return 1., 0., 1. + .025 * grow * math.sin(2 * math.pi * t / 1.6), 0.
    if kind == 'sway':
        return 1., 0., 1., 2.2 * grow * math.sin(2 * math.pi * t / 3.)
    if kind == 'breathe':
        return 1. - .16 * grow * (.5 - .5 * math.cos(2 * math.pi * t / 2.4)), 0., 1., 0.
    return 1., 0., 1., 0.


def loop_frame(image, kind, t):
    """`image` (an element's finished frame) moved by its loop at t seconds."""
    opacity, dy, scale, rotation = loop_state(kind, t)
    if image is None or (opacity == 1. and dy == 0. and scale == 1. and rotation == 0.):
        return image
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QPainter
    out = _blank(image)
    w, h = image.width(), image.height()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setOpacity(opacity)
    painter.translate(QPointF(w / 2, h / 2 + dy * h))
    if rotation:
        painter.rotate(rotation)
    painter.scale(scale, scale)
    painter.drawImage(QRectF(-w / 2, -h / 2, w, h), image)
    painter.end()
    return out

_FINISHED = {}


def finished_picture(drawing, opts, lines_only=False):
    """The finished element (no hand, no overlays, in place), cached.

    lines_only: the lines drawn but no colours yet (Comes in: only the lines)."""
    clean = {k: v for k, v in opts.items() if k not in ('overlays', '_seconds', 'erase', 'move_hand',
                                                        'move_hand_grip', 'move_hand_size', 'entrance_part')}
    clean.update(offset=(0., 0.), ghost=0, pause=0, entrance='draw')
    layers = clean.get('layers', 'all')
    clean['layers'] = 'hand' if layers == 'hand' else 'art'
    key = _erase_key(drawing, clean, {'mode': 'lines' if lines_only else 'finished', 'size': 0})
    if key in _FINISHED:
        _FINISHED[key] = _FINISHED.pop(key)          # most recently used last
        return _FINISHED[key]
    while len(_FINISHED) >= 24:                       # several elements at several sizes
        _FINISHED.pop(next(iter(_FINISHED)))
    fraction = 1.
    if lines_only:
        plain = timeline_seconds(drawing, clean)
        fraction = min(1., max(.001, float(clean.get('duration', 4))) / max(.001, plain))
    _FINISHED[key] = _core(drawing, fraction, clean)
    return _FINISHED[key]


def effect_frame(image, kind, p):
    """`image` (a whole frame) with an entrance effect at progress p (0..1); p=1: unchanged."""
    import overlays
    if p >= 1:
        return image.copy()
    if kind == 'Ink':                 # exp.178: soaks into the paper like ink (ink_appearance.py)
        import ink_appearance
        return ink_appearance.frame(image, p)
    if kind in ('Blur', 'Wipe'):      # exp.16: Blur out, Wipe out
        return _blur_or_wipe(image, kind, p)
    opacity, dx, dy, scale, rotation = overlays._effect(kind, p)
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QPainter
    out = _blank(image)
    if opacity <= 0 or scale <= 0:
        return out
    w, h = image.width(), image.height()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(min(1., opacity))
    painter.translate(QPointF(w / 2 + dx * w, h / 2 + dy * h))
    if rotation:
        painter.rotate(rotation)
    painter.scale(scale, scale)
    painter.drawImage(QRectF(-w / 2, -h / 2, w, h), image)
    painter.end()
    return out


def _blur_or_wipe(image, kind, p):
    """Blur: soft and fading (p=0 gone). Wipe: gone from the left, a soft edge passing right."""
    import numpy as np
    import cv2
    from PySide6.QtGui import QImage
    p = max(0., min(1., float(p)))
    if p <= 0:
        return _blank(image)
    src = image.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = src.width(), src.height()
    a = np.frombuffer(bytes(src.constBits())[:src.sizeInBytes()], np.uint8).reshape(h, src.bytesPerLine() // 4, 4)[:, :w].copy()
    if kind == 'Blur':
        radius = (1 - p) * max(w, h) * .02
        if radius > .3:
            pre = a.astype(np.float32)
            pre[..., :3] *= pre[..., 3:4] / 255.                  # blur premultiplied: no dark fringes
            pre = cv2.GaussianBlur(pre, (0, 0), radius)
            alpha = np.maximum(pre[..., 3:4], 1e-6)
            pre[..., :3] = np.where(alpha > 1e-3, pre[..., :3] * 255. / alpha, 0)
            a = np.clip(pre, 0, 255).astype(np.uint8)
        a[..., 3] = (a[..., 3].astype(np.float32) * p).astype(np.uint8)
    else:
        cols = np.nonzero(a[..., 3].max(axis=0) > 8)[0]     # across the picture itself, not the frame
        x0, x1 = (float(cols[0]), float(cols[-1] + 1)) if len(cols) else (0., float(w))
        soft = max(2., (x1 - x0) * .08)
        edge = x0 - soft + (1 - p) * (x1 - x0 + soft)  # left of the edge: already wiped away
        xs = np.arange(w, dtype=np.float32)
        keep = np.clip((xs - edge) / soft, 0., 1.)
        a[..., 3] = (a[..., 3].astype(np.float32) * keep[None, :]).astype(np.uint8)
    out = QImage(a.tobytes(), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return out.convertToFormat(image.format())


def _entering(drawing, fraction, opts, kind, lines_only=False):
    """The element comes in with an effect during its animation time, then stays.

    On the Slide effects a move-in hand can carry it in (move_in.py)."""
    import move_in
    plain = timeline_seconds(drawing, dict(opts, pause=0))
    length = move_seconds(opts)
    p = min(1., fraction * plain / max(.05, length))
    layers = opts.get('layers', 'all')
    # The picture moves the same way in every layer (exp.102: the "art" layer of the whole
    # video moved it without the hand's timing, so picture and hand were out of step).
    side = move_in.carried(dict(opts, layers='all'), kind)
    pp = move_in.picture_progress(p, side)
    if layers == 'art':
        side = None                                  # the hand itself is not drawn here
    art = finished_picture(drawing, dict(opts, layers='art'), lines_only)
    frame = effect_frame(art, kind, pp)
    if layers == 'hand':            # Hand only: nothing of the picture (a faint copy in the preview)
        ghost = float(opts.get('ghost', 0) or 0)
        frame = _ghosted(frame, _blank(frame), ghost) if ghost > 0 else _blank(frame)
    dx, dy = offset_of(opts)
    frame = shift(frame, dx, dy)
    items = opts.get('overlays') if layers != 'hand' else None
    if items and opts.get('_seconds') is not None:
        import overlays
        overlays.paint(frame, items, opts['_seconds'])
    if side is not None and p < 1:
        import overlays
        _, ex, ey, _, _ = overlays._effect(kind, pp)
        point = move_in.hand_position(move_in.alpha_box(art), side, p, (ex + dx, ey + dy))
        if frame is art:
            frame = art.copy()
        # exp.152: the move-in hand is a screen hand too (the camera zoomed it with the
        # picture): recorded here, painted on the screen at its own size.
        _set_spec(dict(frame=(frame.width(), frame.height()), kind='move',
                       tip=(point[0] * frame.width(), point[1] * frame.height()),
                       tip_plain=(point[0] * frame.width(), point[1] * frame.height()),
                       image=opts['move_hand'], anchor=tuple(opts.get('move_hand_grip') or move_in.DEFAULT_GRIP),
                       share=float(opts.get('move_hand_size', .35)), side=side, phase=None, p=0.,
                       seconds=opts.get('_video_t')))
    return frame


def _lines_part(opts):
    import move_in
    return move_in.part_of(opts) == move_in.PART_LINES


# exp.18 (the user: changing Opacity was very slow): the paused preview rendered the element four
# times per redraw (picture and hand, twice) although Opacity and Blend only mix the finished
# layers. The window sets a token for what the element looks like WITHOUT those two
# (Window.layer_token); while it is the same, the layers are kept and only mixed again.
_LAYERS = {'token': None, 'items': OrderedDict()}
_LAYER_FREE = ('artwork_opacity', 'blend_mode')


def set_layer_token(token):
    if token != _LAYERS['token']:
        _LAYERS['items'].clear()
    _LAYERS['token'] = token


def _simple(v):
    """A value as a key, by value (pictures by their cache key)."""
    if hasattr(v, 'cacheKey'):
        return ('img', v.cacheKey())
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    if isinstance(v, (tuple, list)):
        return tuple(_simple(x) for x in v)
    if isinstance(v, dict):
        return tuple(sorted((str(k), _simple(x)) for k, x in v.items()))
    return ('id', id(v))


def _layer_key(drawing, fraction, options, camera_path):
    """exp.19 (the user: the hand froze on its way back): EVERY option is in the key, the
    per-frame ones too (the hand's travel moment, the video time); only Opacity and Blend are
    left out. exp.18 kept a few and reused one frame for the whole way back."""
    import threading
    if _LAYERS['token'] is None or threading.current_thread() is not threading.main_thread():
        return None
    if options.get('layers', 'all') not in ('art', 'hand'):
        return None
    view = camera_path.at(fraction) if camera_path is not None and hasattr(camera_path, 'at') else None
    return (_LAYERS['token'], id(drawing), round(float(fraction), 9), _simple(view),
            _simple(getattr(camera_path, 'clips', None)),
            tuple(sorted((k, _simple(v)) for k, v in options.items() if k not in _LAYER_FREE)))


def layer_frame(drawing, fraction, options, camera_path=None):
    """One layer (art or hand) of the element, kept while only Opacity / Blend change."""
    key = _layer_key(drawing, fraction, options, camera_path)
    if key is not None:
        kept = _LAYERS['items'].get(key)
        if kept is not None:
            _LAYERS['items'].move_to_end(key)
            _set_spec(kept[1])
            return kept[0]
        frame = _compose_raw_frame(drawing, fraction, options, camera_path)
        _LAYERS['items'][key] = (frame, last_hand_spec())
        while len(_LAYERS['items']) > 6:
            _LAYERS['items'].popitem(last=False)
        return frame
    return _compose_raw_frame(drawing, fraction, options, camera_path)


def _compose_raw_frame(drawing, fraction, options, camera_path=None):
    """Raw animation frames; does not apply element opacity to the moving hand."""
    from engine import apply_lettering_background
    plan = travel_plan(drawing, options) if options.get('hand_travel') else None
    if plan is not None:
        # exp.143: the hand comes from its corner before drawing and goes back after it.
        lead, hand_end, tail, inner_total, inner, hand_start = plan
        t = max(0., min(1., float(fraction))) * travel_total(plan, options)
        inner_t, phase, p = travel_phase(t, lead, hand_end, tail, hand_start)
        if phase == 'in':
            # the pen on the first point it really paints (exp.151)
            inner_t = hand_start + (hand_end - hand_start) * TRAVEL_EPS
        elif inner_t < hand_start + (hand_end - hand_start) * TRAVEL_EPS:
            # exp.205 (the user: the hand disappeared for a moment when it reached the drawing):
            # the frame right after the glide was the drawing's very first instant, before the
            # pen is anywhere; it stays on the first point it paints, like at the glide's end.
            inner_t = hand_start + (hand_end - hand_start) * TRAVEL_EPS
        elif phase == 'out':
            # exp.182 (the user: the hand vanished, then the last lines went when it reached
            # its corner): the moment of the last stroke itself. A hair before it the pen was
            # often still on a lift to its last spot, and the painting was not finished.
            inner_t = hand_end
        video_t = float(options.get('hand_video_start', 0) or 0) + t
        inner['_video_t'] = video_t
        if phase is None and t >= lead + (hand_end - hand_start) + tail - 1e-6:
            # exp.211 (the user: two hands, one on the picture and one in the corner, right
            # after the way back): its hand's time is over (back in its corner, or linked on to
            # the next): it is not drawn on the picture again; the waiting hand is the one seen.
            inner['_hand_gone'] = True
        if phase:
            lines_end = max(.001, float(options.get('duration', 4) or 4)) * (1 - TRAVEL_EPS)
            inner['_travel'] = (phase, p, video_t,
                                min(1., lines_end / max(1e-9, inner_total)) if phase == 'out' else None)
        camera = _FixedCamera(camera_path, fraction) if camera_path is not None else None
        return _compose_raw_frame(drawing, inner_t / max(1e-9, inner_total), inner, camera)
    if options.get('hand_away') and '_video_t' not in options:
        # exp.148: the moment in the video (the Hand row can hide the hand while it draws).
        options = dict(options, _video_t=float(options.get('hand_video_start', 0) or 0)
                       + max(0., min(1., float(fraction))) * timeline_seconds(drawing, options))
    opts, erase, base_fraction, progress = split_erase(drawing, fraction, options)
    items = opts.get('overlays') if opts.get('layers', 'all') != 'hand' else None
    if items:
        opts['_seconds'] = max(0., min(1., float(fraction))) * timeline_seconds(drawing, options)
    if progress is None:
        pause = float(opts.get('pause', 0) or 0)
        held = 0.                                  # seconds since it was finished (its pause)
        if pause > 0:                              # the pause after the element: stays finished
            whole = timeline_seconds(drawing, opts)
            plain = whole - pause
            held = base_fraction * whole - plain
            base_fraction = min(1., base_fraction * whole / plain) if plain > 0 else 1.
        entrance = opts.get('entrance') or 'draw'
        lines_only = entrance not in ('draw', ALREADY) and _lines_part(opts)
        if lines_only and base_fraction * timeline_seconds(drawing, dict(opts, pause=0)) >= \
                float(opts.get('duration', 4) or 0):
            frame = _core(drawing, base_fraction, opts, camera_path, fraction)    # the colours are painted
        elif entrance != 'draw':
            _set_spec(None)
            frame = _entering(drawing, base_fraction, opts, entrance, lines_only)
            if camera_path is not None and getattr(camera_path, 'clips', None):
                # exp.126: an element that moves in follows the camera clips too (it stayed
                # unzoomed while everything around it zoomed in).
                view = camera_path.at(fraction)
                frame = _camera_view(frame, *view)
                _set_spec(_crop_spec(last_hand_spec(), frame, *view))
        else:
            frame = _core(drawing, base_fraction, opts, camera_path, fraction)
        if opts.get('loop') and held > 0 and opts.get('layers', 'all') != 'hand':
            frame = loop_frame(frame, opts['loop'], held)           # exp.16: its Loop, while it waits
    elif erase.get('mode') in EXITS:
        # Goes out with an effect (fade, pop, zoom, spin, move out) instead of an eraser.
        hold = finished_picture(drawing, opts)
        frame = effect_frame(hold, EXITS[erase['mode']], 1. - progress)
        frame = shift(frame, *offset_of(opts))
        if items:
            import overlays
            overlays.paint(frame, items, opts['_seconds'])
        if camera_path is not None:
            frame = _camera_view(frame, *camera_path.at(fraction))
    else:
        import eraser
        hold, plan = erase_setup(drawing, {k: v for k, v in opts.items() if k not in ('overlays', '_seconds')}, erase)
        frame = eraser.erase_frame(hold, plan, progress)
        point, _ = plan.state(progress)
        if frame is hold:
            frame = hold.copy()
        layers = opts.get('layers', 'all')
        if layers == 'hand':
            ghost = float(opts.get('ghost', 0) or 0)
            frame = _ghosted(frame, _blank(frame), ghost) if ghost > 0 else _blank(frame)
        if layers != 'art':
            frame = eraser.draw_eraser(frame, point, erase.get('image'), erase.get('anchor', eraser.ERASER_TIP),
                                       float(erase.get('width', .18)))
        frame = shift(frame, *offset_of(opts))
        if items:
            import overlays
            if frame is hold:
                frame = hold.copy()
            overlays.paint(frame, items, opts['_seconds'])     # overlays keep their own timing
        if camera_path is not None:
            frame = _camera_view(frame, *camera_path.at(fraction))
    if opts.get('layers', 'all') == 'hand' or opts.get('background') is False:
        return frame                  # stays transparent (hand only, or a picture added to a page)
    return apply_lettering_background(frame, drawing)


def compose_frame(drawing, fraction, options, camera_path=None):
    """Apply artwork opacity before the independent hand for all render callers."""
    _set_spec(None)
    if (options.get('layers','all')=='all' and
            options.get('artwork_opacity',100)!=100):
        from artwork_compositor import composite_element
        frame = composite_element(None,drawing,fraction,options,camera_path)   # with its hand
    else:
        frame = layer_frame(drawing,fraction,options,camera_path)     # exp.18/19: kept layers
        if not options.get('_hand_later'):         # exp.149: the hand on top, its own size
            frame = paint_hand_spec(frame, last_hand_spec(), options)
    if options.get('hand_rest_here') and options.get('hand_travel') and resting(drawing, options, fraction):
        window = hand_window(drawing, options)
        seconds = float(options.get('hand_video_start', 0) or 0) + float(fraction) * (window[1] if window else 0.)
        frame = paint_rest_hand(frame, options, seconds)     # exp.143: waiting in its corner
    return frame


def _camera_view(frame, zoom, cx, cy):
    """Camera view of an already composed frame (used while erasing)."""
    if zoom <= 1.0001:
        return frame
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    w, h = frame.width(), frame.height()
    vw, vh = w / zoom, h / zoom
    left = min(max(0., cx * w - vw / 2), w - vw)
    top = min(max(0., cy * h - vh / 2), h - vh)
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(0, 0, w, h), frame, QRectF(left, top, vw, vh))
    p.end()
    return out


def camera_for(drawing, options, zoom, rate=30.):
    """Plan the camera path for these options (None when the camera is off).

    exp.119: options['video_camera'] (whole video): the camera clips of the Camera track
    on top of the element's own camera (camera_clips.py)."""
    base = _own_camera(drawing, options, zoom, rate)
    if options.get('video_camera') and drawing is not None:
        import camera_clips
        return camera_clips.from_options(base, options, timeline_seconds(drawing, options))
    return base


def _own_camera(drawing, options, zoom, rate=30.):
    import camera
    import motion
    if options.get('cam_plan') and drawing is not None:      # exp.115: start → end framing
        from camera import zoom_path
        return zoom_path(options['cam_plan'], timeline_seconds(drawing, options))
    if zoom <= 1.0001 or drawing is None:
        return None
    total = timeline_seconds(drawing, options)
    w, h = options.get('width', 1920), options.get('height', 1080)
    samples = motion.track(drawing, dict(options, width=w, height=h), total, rate)
    path = camera.plan(samples, total, w, h, zoom)
    dx, dy = offset_of(options)
    if path is not None and (dx or dy):
        path = camera.ShiftedPath(path, dx, dy)     # follow the picture where it was moved to
    return path


def move_seconds(options):
    """Length of a move-in effect: the element's animation time."""
    if is_already(options):
        return 0.
    return float(options.get('duration', 4) or 0) or float(options.get('fade_duration', .4) or .4)


def timeline_seconds(drawing, options):
    """Length of the animation in seconds for these options (erase stage included)."""
    from color_reveal import timeline_duration
    if options.get('hand_travel'):
        plan = travel_plan(drawing, options)
        if plan is not None:                 # exp.143: + the hand's way there and back
            return travel_total(plan, options)
        options = {k: v for k, v in options.items() if k not in ('hand_travel', 'hand_travel_out')}
    erase = options.get('erase')
    if erase and erase.get('mode'):
        base = {k: v for k, v in options.items() if k != 'erase'}
        return timeline_seconds(drawing, base) + max(.1, float(erase.get('seconds', 3)))
    pause = max(0., float(options.get('pause', 0) or 0))      # the element stays, finished
    if is_already(options):
        return pause if pause > 0 else ALREADY_LOOK
    if (options.get('entrance') or 'draw') != 'draw':
        import move_in
        if move_in.part_of(options) == move_in.PART_ALL:
            # The whole picture moves in: only the move (no drawing, painting or colour hold).
            return move_seconds(options) + pause
    image = options.get('final_image')
    if image is None or image.isNull():
        return max(.001, float(options.get('duration', 4))) + pause
    if getattr(drawing, 'source_kind', None) == 'image' and getattr(drawing, 'image_animation', None) == 'paint_only':
        return (max(.001, float(options.get('fade_duration', .4))) + max(0., float(options.get('hold_duration', .6)))
                + pause)
    return timeline_duration(options.get('duration', 4), image, options.get('fade_duration', .4),
                             options.get('hold_duration', .6)) + pause


# ------------------------------------------------------------ the hand's corner (exp.143)
# The user: the hand waits in a corner of the video when it is not drawing, comes from
# there smoothly to the first line, and goes back after the drawing. The way there and
# back is added to the element's time (the drawing keeps its speed).

REST_CORNERS = {'Bottom right': (.74, .80), 'Right': (.86, .55), 'Bottom': (.55, .88),
                'Bottom left': (.26, .86)}   # exp.149: more of the hand in the picture
TRAVEL_EPS = 1e-3


def hand_seconds(drawing, options):
    """When the hand stops (seconds of the element without the travel): the end of the
    painting when a hand paints the colours, else the end of the lines."""
    base = {k: v for k, v in options.items() if k not in ('erase', 'hand_travel', 'hand_travel_out')}
    base['pause'] = 0
    image = options.get('final_image')
    paints = (image is not None and not image.isNull() and options.get('painting_hand') is not None
              and options.get('reveal_mode') not in (None, 'fade'))
    if paints:
        return max(.001, timeline_seconds(drawing, base) - max(0., float(options.get('hold_duration', .6))))
    if getattr(drawing, 'source_kind', None) == 'image' and getattr(drawing, 'image_animation', None) == 'paint_only':
        return max(.001, float(options.get('fade_duration', .4)))
    return max(.001, float(options.get('duration', 4) or 4))


def travel_total(plan, options):
    """exp.235 (the user: the Hold makes no sense; it should be the hand going back): seconds of
    an element with a travelling hand: its way in, its drawing up to its last stroke, and its
    way back; it ends when the hand is in its corner (it waited a further Hold after that). A
    Pause or an eraser stage the user put after the drawing still runs in full."""
    lead, hand_end, tail, inner_total, inner, hand_start = plan
    old = inner_total - hand_start + lead + tail
    erase = (options or {}).get('erase')
    if float((options or {}).get('pause', 0) or 0) > 0 or (erase and erase.get('mode')):
        return old
    return min(old, lead + max(.05, hand_end - hand_start) + tail)


def travel_plan(drawing, options):
    """(lead, hand_end, tail, element seconds without the travel, options without it), or
    None when this element has no travelling hand."""
    travel = float(options.get('hand_travel', 0) or 0)
    hand = options.get('hand')
    if travel <= 0 or hand is None or (options.get('entrance') or 'draw') != 'draw':
        return None
    inner = {k: v for k, v in options.items() if k not in ('hand_travel', 'hand_travel_out', 'hand_rest_here')}
    inner_total = timeline_seconds(drawing, inner)
    hand_end = min(hand_seconds(drawing, inner), inner_total)
    hand_start = 0.
    window = _paint_window(drawing, inner)
    if window is not None:
        # exp.151 (the user: the hand moved before anything appeared): a painting starts
        # where the brush first really paints (its first move to the picture is the glide),
        # and ends where it last paints.
        first, last = window
        if getattr(drawing, 'image_animation', None) == 'paint_only' and getattr(drawing, 'source_kind', None) == 'image':
            hand_start = max(0., min(first, hand_end * .9))
        hand_end = max(hand_start + .05, min(hand_end, last))
    back = float(options.get('hand_travel_out', 0) or 0) or travel     # exp.163: its own way back
    if options.get('hand_link_out'):
        back = 0.                     # exp.210: linked: no way back, the next hand comes from here
    return travel, hand_end, back, inner_total, inner, hand_start


_WINDOW = {}


_LINES_DIGEST = {}        # exp.233: stroke identities -> the lines' digest (kept with the strokes)


def _plan_digest(drawing, options):
    """exp.229 (the user: I moved the last stroke near the head and the hand still ended where
    the old last stroke was): everything that decides where and when the hand paints and draws
    (the brush plan with its spacing, part order, circles, regions, and the lines in their order
    with their pace), so a remembered start / end point is never one of an older plan.
    exp.233 (audit C2): computed once per drawing state, not 11 times per frame."""
    strokes = getattr(drawing, 'strokes', ()) or ()
    ids = (id(drawing), tuple(id(s) for s in strokes))
    found = _LINES_DIGEST.get(ids)
    if found is None:
        try:
            lines = hash(tuple((len(s.points), tuple(s.points[0]) if s.points else None,
                                tuple(s.points[-1]) if s.points else None,
                                getattr(s, 'pace', 1.), getattr(s, 'pause', 0.), getattr(s, 'reversed', False))
                               for s in strokes))
        except Exception:
            lines = None
        found = (lines, (drawing, list(strokes)))   # keeps them alive: their ids stay theirs
        if len(_LINES_DIGEST) > 32:
            _LINES_DIGEST.clear()
        _LINES_DIGEST[ids] = found
    lines = found[0]
    plan = None
    image = options.get('final_image')
    mode = options.get('reveal_mode')
    if image is not None and not image.isNull() and mode in ('adaptive', 'zigzag', 'rows', 'columns', 'short_zigzag', 'painter', 'strokes'):
        try:
            from adaptive_hand import plan_digest
            had = getattr(drawing, 'paint_method', None)
            drawing.paint_method = mode
            plan = plan_digest(drawing, image, float(options.get('brush_width', .14)),
                               float(options.get('stroke_spacing', .55)))
            if had is not None:
                drawing.paint_method = had
        except Exception:
            plan = None
    return (lines, plan, options.get('stroke_spacing'), options.get('duration'), options.get('fade_duration'),
            options.get('hold_duration'), getattr(drawing, 'image_animation', None))


def _shown_key(options):
    """exp.5: the shown picture's identity (its look can differ from the route's picture)."""
    shown = options.get('display_image')
    return shown.cacheKey() if shown is not None and not shown.isNull() else None


def _paint_window(drawing, options):
    """(first, last): seconds of the element (without the travel) when the painting hand
    first and last really paints, for the planned paintings (adaptive, painter, rows...)."""
    image = options.get('final_image')
    mode = options.get('reveal_mode')
    if image is None or image.isNull() or mode not in ('adaptive', 'zigzag', 'rows', 'columns', 'short_zigzag', 'painter', 'strokes'):
        return None
    if options.get('painting_hand') is None:
        return None
    key = (id(drawing), image.cacheKey(), mode, options.get('brush_width'), options.get('stroke_spacing'),
           options.get('duration'), options.get('fade_duration'), _plan_digest(drawing, options))
    if key in _WINDOW:
        return _WINDOW[key]
    try:
        from adaptive_hand import plan_for
        drawing.paint_method = mode
        bw, sp = float(options.get('brush_width', .14)), float(options.get('stroke_spacing', .55))
        plan = plan_for(drawing, image, bw, sp)     # made once (the painting needs it anyway)
        painting = [s for s in plan.segments if s.painting]
        if not painting or plan.total <= 0:
            return None
        paint_only = getattr(drawing, 'image_animation', None) == 'paint_only' and \
            getattr(drawing, 'source_kind', None) == 'image'
        base = 0. if paint_only else max(.001, float(options.get('duration', 4) or 4))
        fade = max(.001, float(options.get('fade_duration', .4)))
        first = base + painting[0].start / plan.total * .98 * fade
        last = base + painting[-1].end / plan.total * .98 * fade
    except Exception:
        return None
    if len(_WINDOW) > 64:
        _WINDOW.clear()
    _WINDOW[key] = (first, last)
    return first, last


def travel_phase(t, lead, hand_end, tail, hand_start=0.):
    """(element time without the travel, 'in' / 'out' / None, 0..1 through the travel).
    hand_start: the element's own time where the hand starts (exp.151: before it, a
    painting's first glide to the picture, skipped: the travel is the glide)."""
    if t < lead:
        return hand_start, 'in', t / max(1e-9, lead)
    t = t - lead + hand_start
    if t < hand_end:
        return t, None, 0.
    if t < hand_end + tail:
        return hand_end, 'out', (t - hand_end) / max(1e-9, tail)
    return t - tail, None, 0.


_LAST_TIP = {}


def last_tip(drawing, options):
    """exp.210: where the pen is at the end of the element's drawing, as (x, y) shares of its
    own frame (camera left out), or None."""
    exact = phase_tip(drawing, options, 'out')       # exp.221: as the video draws it
    if exact is not None:
        return exact
    plan = travel_plan(drawing, options)
    if plan is None:
        return None
    lead, hand_end, tail, inner_total, inner, hand_start = plan
    total = travel_total(plan, options)
    picture = options.get('final_image')
    key = (id(drawing), round(lead, 4), round(hand_end, 4), round(hand_start, 4), round(total, 4),
           options.get('width'), options.get('height'), repr(options.get('offset')), options.get('artwork_scale'),
           options.get('reveal_mode'), options.get('brush_width'), options.get('hand_scale'),
           picture.cacheKey() if picture is not None and not picture.isNull() else None,
           _shown_key(options), _plan_digest(drawing, options))
    if key in _LAST_TIP:
        return _LAST_TIP[key]
    found = None
    for back in (1e-3, .02, .06, .15):
        t = max(0., lead + hand_end - hand_start - back)
        _set_spec(None)
        try:
            # exp.214: on the element itself (a copy planned its brush strokes again, differently,
            # so the hand waited at the wrong spot)
            _compose_raw_frame(drawing, min(1., t / max(1e-9, total)), dict(options, layers='hand'))
        except Exception:
            break
        spec = last_hand_spec()
        if spec is not None and (spec.get('tip_plain') or spec.get('tip')) is not None and spec.get('phase') is None:
            x, y = spec.get('tip_plain') or spec['tip']
            fw, fh = spec['frame']
            found = (x / max(1, fw), y / max(1, fh))
            break
    if len(_LAST_TIP) > 64:
        _LAST_TIP.clear()
    _LAST_TIP[key] = found
    return found


_PHASE_TIP = {}


def phase_tip(drawing, options, phase):
    """exp.221 (the user: fix the cause, not the case): where the pen is when the hand
    leaves the drawing ('out') or reaches it ('in'), in shares of the element's frame, found
    from the very frames the video draws (the travel frames themselves). Anything that joins
    two hands (a link, going on by the corner, waiting where it finished) takes its points
    from here, so the two hands meet exactly where the hand really is."""
    opts = {k: v for k, v in options.items() if k not in ('_flow_next', '_flow_prev', '_from_tip', '_wait_tip')}
    if phase == 'out':
        opts['hand_link_out'] = False             # a linked hand too: where its way back would start
    plan = travel_plan(drawing, opts)
    if plan is None:
        return None
    lead, hand_end, tail, inner_total, inner, hand_start = plan
    total = travel_total(plan, options)
    picture = opts.get('final_image')
    key = (phase, id(drawing), round(lead, 4), round(hand_end, 4), round(tail, 4), round(total, 4),
           opts.get('width'), opts.get('height'), repr(opts.get('offset')), opts.get('artwork_scale'),
           opts.get('reveal_mode'), opts.get('brush_width'), opts.get('hand_scale'), repr(opts.get('anchor')),
           picture.cacheKey() if picture is not None and not picture.isNull() else None,
           _shown_key(opts),
           _plan_digest(drawing, opts), repr(opts.get('hand_glide_path_in')), repr(opts.get('hand_glide_path_out')),
           opts.get('hand_glide_style_in'), opts.get('hand_glide_style_out'))
    if key in _PHASE_TIP:
        return _PHASE_TIP[key]
    found = None
    if (lead if phase == 'in' else tail) > 0:
        t = lead * .5 if phase == 'in' else lead + (hand_end - hand_start) + tail * .5
        _set_spec(None)
        try:
            _compose_raw_frame(drawing, min(1., t / max(1e-9, total)), dict(opts, layers='hand'))
            spec = last_hand_spec()
        except Exception:
            spec = None
        if spec is not None and spec.get('phase') == phase and spec.get('tip') is not None:
            fw, fh = spec['frame']
            target = spec.get('tip')
            found = (target[0] / max(1, fw), target[1] / max(1, fh))
    if len(_PHASE_TIP) > 128:
        _PHASE_TIP.clear()
    _PHASE_TIP[key] = found
    return found


_FIRST_TIP = {}


def first_tip(drawing, options):
    """exp.218: where the pen first touches the drawing (shares of its frame), or None."""
    exact = phase_tip(drawing, options, 'in')        # exp.221: as the video draws it
    if exact is not None:
        return exact
    plan = travel_plan(drawing, options)
    if plan is None:
        return None
    lead, hand_end, tail, inner_total, inner, hand_start = plan
    total = travel_total(plan, options)
    key = (id(drawing), round(lead, 4), round(total, 4), options.get('width'), options.get('height'),
           repr(options.get('offset')), options.get('artwork_scale'), options.get('reveal_mode'),
           options.get('brush_width'), _plan_digest(drawing, options))
    if key in _FIRST_TIP:
        return _FIRST_TIP[key]
    found = None
    for ahead in (1e-3, .02, .06):
        _set_spec(None)
        try:
            _compose_raw_frame(drawing, min(1., (lead + ahead) / max(1e-9, total)), dict(options, layers='hand'))
        except Exception:
            break
        spec = last_hand_spec()
        if spec is not None and (spec.get('tip_plain') or spec.get('tip')) is not None and spec.get('phase') is None:
            x, y = spec.get('tip_plain') or spec['tip']
            fw, fh = spec['frame']
            found = (x / max(1, fw), y / max(1, fh))
            break
    if len(_FIRST_TIP) > 64:
        _FIRST_TIP.clear()
    _FIRST_TIP[key] = found
    return found


def flow_point(A, C, B, u, out_way, in_way, mode, centre):
    """exp.218 (the user: the hand goes back to its corner and on to the next drawing without
    stopping): where the hand is at u (0..1) of the one movement from A (the last line) by the
    corner C to B (the next first line). out_way / in_way: (style, bend, keyframes) of the way
    back and of the next way in (they shape the two halves); mode 'exact': it sweeps through
    the corner point itself, 'near': it swings close by. One even movement, gentle only at the
    very start and the very end."""
    import math

    def half(a, b, way, n=40):
        style, bend, keys = way
        if keys:
            return path_polyline(a, b, keys)
        return [glide_point(a, b, _inverse_ease(i / float(n), style), style, centre, bend) for i in range(n + 1)]

    first, second = half(A, C, out_way), half(C, B, in_way)
    line = first[:-1] + second
    lengths = [0.]
    for p, q in zip(line, line[1:]):
        lengths.append(lengths[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    total = lengths[-1] or 1.
    at = lengths[len(first) - 1]                    # the corner, along the line
    r = min(.35 * at, .35 * (total - at), .12 * 2. * centre[0])
    if r > 1:
        p0 = _along_polyline(line, (at - r) / total); p2 = _along_polyline(line, (at + r) / total)
        if mode == 'exact':
            q = (2 * C[0] - .5 * (p0[0] + p2[0]), 2 * C[1] - .5 * (p0[1] + p2[1]))   # through C itself
        else:
            q = C
        bend = [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * q[0] + t * t * p2[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * q[1] + t * t * p2[1]) for t in (i / 16. for i in range(17))]
        keep_a = [p for p, l in zip(line, lengths) if l < at - r]
        keep_b = [p for p, l in zip(line, lengths) if l > at + r]
        line = keep_a + bend + keep_b
    # gentle at the start and the end, never stopping at the corner
    u = max(0., min(1., u))
    e = .35 * u * u * (3 - 2 * u) + .65 * u
    return _along_polyline(line, e)


def flow_rest_spot(options, width, height, place, corner_place, seconds=None):
    """exp.225 (the user: a one-frame jump between two hands that flow into each other):
    where the hand is when its way back ends, on a screen of width x height, when that way
    flows on into the next hand (_flow_next): the same point the way back's last frame drew
    (place: the element's page on the screen, corner_place: where its corner belongs). A
    moment between the two hands then shows the hand there, not in its corner. None when
    its way back does not flow on."""
    flow = options.get('_flow_next')
    if not flow or place is None or flow.get('a') is None or flow.get('b') is None:
        return None
    corner = rest_rect(width, height, dict(options, _rest_place=corner_place, _wait_tip=None, _rest_out=0.),
                       seconds)
    if corner is None:
        return None
    ax, ay = options.get('anchor', (.1, .1))
    home = (corner.x() + float(ax) * corner.width(), corner.y() + float(ay) * corner.height())
    px, py, pw, ph = place
    A = (px + float(flow['a'][0]) * pw, py + float(flow['a'][1]) * ph)
    B = (px + float(flow['b'][0]) * pw, py + float(flow['b'][1]) * ph)
    whole = max(1e-6, float(flow['tail']) + float(flow['lead']))
    mine = (options.get('hand_glide_style_out') or 'Smooth', options.get('hand_glide_bend_out') or 'Auto',
            options.get('hand_glide_path_out') or None)
    return flow_point(A, home, B, float(flow['tail']) / whole, mine, tuple(flow['way']),
                      flow.get('mode', 'near'), (width / 2., height / 2.))


def hand_window(drawing, options):
    """(seconds from the element's start to when the hand is back in its corner, element
    seconds), or None."""
    plan = travel_plan(drawing, options)
    if plan is None:
        return None
    lead, hand_end, tail, inner_total, _, hand_start = plan
    done = lead + hand_end - hand_start + tail
    if options.get('_hand_cut') is not None:
        # exp.46 (the user: a Hand motion overrules what is under it): a Hand motion starts during
        # the way back: the hand is done then (the motion takes it from where the drawing finished)
        done = max(lead + hand_end - hand_start, min(done, float(options['_hand_cut'])))
    return done, travel_total(plan, options)


def hand_busy(drawing, options, fraction):
    """exp.146: True while this element's hand draws, paints, travels or carries the
    picture in. exp.152: an element that slides/fades in without a hand is NOT busy (it
    used to count as busy for its whole time, so a sliding book on a higher track took the
    hand away from the nun being drawn under it: the nun's lines appeared with no hand)."""
    if options.get('hand') is None and options.get('move_hand') is None:
        return False
    try:
        entrance = options.get('entrance') or 'draw'
        if entrance != 'draw':
            import move_in
            plain = timeline_seconds(drawing, dict(options, pause=0))
            t = float(fraction) * timeline_seconds(drawing, options)
            length = move_seconds(options)
            if t < length:
                return 0. < t and move_in.carried(dict(options, layers='all'), ENTRANCES.get(entrance, entrance)
                                                  if entrance in ENTRANCES else entrance) is not None
            if move_in.part_of(options) == move_in.PART_LINES and options.get('hand') is not None:
                return t < min(plain, hand_seconds(drawing, options))
            return False
        if options.get('hand') is None:
            return False
        if options.get('hand_travel'):
            window = hand_window(drawing, options)
            if window is not None:
                return float(fraction) * window[1] < window[0] - 1e-9
        total = timeline_seconds(drawing, options)
        return 0. < float(fraction) * total < hand_seconds(drawing, options)
    except Exception:
        return False


def hand_busy_at(drawing, options, local_seconds):
    """hand_busy at `local_seconds` from the element's start."""
    total = timeline_seconds(drawing, options)
    if total <= 0 or local_seconds < 0 or local_seconds > total:
        return False
    return hand_busy(drawing, options, local_seconds / total)


def resting(drawing, options, fraction):
    """True when, in this element, the hand is back in its corner."""
    window = hand_window(drawing, options)
    if window is None:
        return False
    back, total = window
    return float(fraction) * total >= back - 1e-9


class _FixedCamera:
    """The element's camera at the element's real moment (the travel freezes the drawing,
    not the camera)."""

    def __init__(self, camera, fraction):
        self.camera, self.fraction = camera, float(fraction)

    def at(self, _fraction):
        return self.camera.at(self.fraction)

    def at_seconds(self, _seconds):
        return self.camera.at(self.fraction)

    def __getattr__(self, name):
        if name == 'camera':
            raise AttributeError(name)
        return getattr(self.camera, name)


def rest_rect(width, height, options, seconds=None, place=None, spot=None):
    """Where the waiting hand is on a frame of this size (exp.147: at `seconds` of the
    video it may be sliding out of the picture, Hand row)."""
    from PySide6.QtCore import QRectF
    hand = options.get('hand')
    if hand is None or hand.isNull():
        return None
    hw = width * float(options.get('hand_scale', .18)) * float(options.get('artwork_scale', 1.) or 1.) \
        * float(options.get('_hand_view', 1.) or 1.)
    hh = hw * hand.height() / max(1, hand.width())
    ax, ay = options.get('anchor', (.1, .1))
    fx, fy = REST_CORNERS.get(options.get('hand_rest_corner') or 'Bottom right', REST_CORNERS['Bottom right'])
    spot = spot if spot is not None else options.get('_wait_tip')
    if spot is not None:
        # exp.210 (the user: link one hand to the next): it waits where the linked hand
        # finished (a spot of the page, like the corner), not in the corner.
        fx, fy = float(spot[0]), float(spot[1])
        # exp.216: that spot is on the element's page, not on what the camera shows
        if options.get('_spot_place') is not None:
            place = options['_spot_place']
    # exp.161 (the user): the corner belongs to the page, not to the screen: when the camera
    # zooms, the waiting hand stays at its spot of the page (it can leave the picture), at its
    # own size. place = (x, y, w, h) of the page on the screen (None: the whole screen).
    place = place if place is not None else options.get('_rest_place')
    px, py, pw, ph = place if place is not None else (0., 0., float(width), float(height))
    rect = QRectF(px + fx * pw - float(ax) * hw, py + fy * ph - float(ay) * hh, hw, hh)
    if seconds is not None and (options.get('_hand_moves') or options.get('hand_away')):
        # exp.231: the Hand motion clips move the waiting hand (and where every hand way starts
        # and ends: the hands come from where it is and go back there)
        home = (rect.x() + float(ax) * hw, rect.y() + float(ay) * hh)
        moved, out_by = _motion_state(options, seconds, home, (px, py, pw, ph), (width, height))
        if moved is not None:
            rect.translate(moved[0] - home[0], moved[1] - home[1])
        if out_by:
            # SPEC-001: parked out of the picture, it stays just outside what the camera shows,
            # whatever the camera does (pushed only when it would be seen: no jump)
            gap = 4.
            if out_by == 'Right':
                rect.translate(max(0., width + gap - rect.x()), 0.)
            elif out_by == 'Left':
                rect.translate(min(0., -gap - rect.right()), 0.)
            elif out_by == 'Bottom':
                rect.translate(0., max(0., height + gap - rect.y()))
            else:
                rect.translate(0., min(0., -gap - rect.bottom()))
    e, side = 0., 'Bottom'
    if options.get('hand_away') and seconds is not None:
        import camera_clips
        e, side = camera_clips.away_at(camera_clips.from_hand_signature(options['hand_away']), seconds)
    out = float(options.get('_rest_out', 0) or 0)      # exp.153: making way for another hand
    if out > e:
        e, side = out, 'Bottom'
    if e > 0:
        dx = dy = 0.
        if side == 'Bottom':
            dy = (height - rect.y() + 4) * e
        elif side == 'Left':
            dx = -(rect.right() + 4) * e
        else:
            dx = (width - rect.x() + 4) * e
        rect.translate(dx, dy)
    return rect


REST_SLIDE = .45     # seconds the waiting hand takes to slide out of the picture and back


def rest_out(items, seconds):
    """exp.153 (the user: the hand vanished and popped back, it should move out of the
    picture and back in): 0..1, how far the waiting hand has slid out of the picture to make
    way for another hand (a hand carrying a picture in) at `seconds` of the video.

    items: (drawing, options, start seconds) of the elements whose hand does not travel
    from the corner (those use the waiting hand itself)."""
    best = 0.
    steps = 9
    for drawing, opts, start in items:
        local = seconds - start
        total = timeline_seconds(drawing, opts)
        if local < -REST_SLIDE or local > total + REST_SLIDE:
            continue
        if hand_busy_at(drawing, opts, local):
            return 1.
        for i in range(1, steps + 1):
            d = REST_SLIDE * i / steps
            if hand_busy_at(drawing, opts, local + d) or hand_busy_at(drawing, opts, local - d):
                e = 1. - d / REST_SLIDE
                best = max(best, e * e * (3 - 2 * e))
                break
    return best


_ARM = {}


def draw_hand_picture(painter, rect, image):
    """exp.222 (the user: the hand is there beyond the frame too; zoomed out, more of it
    shows, never a cut): draw the hand picture in `rect`, its arm going on past the edges
    where the picture cuts it (an edge with the arm on it is carried on straight, far), so
    the end of the picture never shows when the hand comes further into the view."""
    from PySide6.QtCore import QRectF
    ext, (pl, pt, w, h) = _with_arm(image)
    sx, sy = rect.width() / max(1, w), rect.height() / max(1, h)
    painter.drawImage(QRectF(rect.x() - pl * sx, rect.y() - pt * sy, ext.width() * sx, ext.height() * sy), ext)


_ARM_DIGEST = {}          # exp.233: QImage.cacheKey() -> what the picture holds
ARM_BUDGET = 96 * 1024 * 1024     # exp.233: bytes of extended hand pictures kept


def _picture_digest(image):
    """exp.233 (audit B1): what a picture holds, so the same hand loaded again (a new QImage,
    a new cacheKey) finds the work done for it instead of keeping another 27 MB copy."""
    ck = image.cacheKey()
    found = _ARM_DIGEST.get(ck)
    if found is None:
        import hashlib
        from PySide6.QtGui import QImage
        img = image if image.format() == QImage.Format.Format_ARGB32 else image.convertToFormat(QImage.Format.Format_ARGB32)
        found = hashlib.blake2b(bytes(img.constBits()), digest_size=16).hexdigest()
        if len(_ARM_DIGEST) > 64:
            _ARM_DIGEST.clear()
        _ARM_DIGEST[ck] = found
    return found


def _keep_arm(key, found):
    """exp.233: keep an extended hand, the least recently used ones going first past
    ARM_BUDGET bytes (it counted entries: 16 of 27 MB each could pile up)."""
    _ARM.pop(key, None)
    _ARM[key] = found
    total = sum(v[0].sizeInBytes() for v in _ARM.values())
    while len(_ARM) > 1 and total > ARM_BUDGET:
        old = next(iter(_ARM))
        total -= _ARM.pop(old)[0].sizeInBytes()


def _with_arm(image):
    key = (_picture_digest(image), image.width(), image.height())
    found = _ARM.get(key)
    if found is not None:
        _ARM[key] = _ARM.pop(key)                    # most recently used last
        return found
    from PySide6.QtCore import QRect, QRectF
    from PySide6.QtGui import QImage, QPainter
    w, h = image.width(), image.height()
    img = image.convertToFormat(QImage.Format.Format_ARGB32)

    def cut(edge):
        n = w if edge in ('top', 'bottom') else h
        hits = 0
        for i in range(0, n, max(1, n // 120)):
            x, y = {'top': (i, 0), 'bottom': (i, h - 1), 'left': (0, i), 'right': (w - 1, i)}[edge]
            if (img.pixel(x, y) >> 24) & 255 > 128:
                hits += 1
        return hits >= 3
    cuts = [e for e in ('top', 'bottom', 'left', 'right') if cut(e)]
    if not cuts:
        found = (image, (0, 0, w, h))
    else:
        import math
        # exp.226 (the user: a band showed where the arm went on): the arm goes on in its own
        # direction (it went straight out of each cut edge: a sleeve leaving by the corner
        # became a flat band along the bottom). Its direction: from the arm a little inside
        # the picture to where it is cut.
        step = max(1, min(w, h) // 160)
        near = max(2, int(.03 * min(w, h)))           # the strip on the cut that is carried on
        r = max(near * 2, int(.15 * min(w, h)))

        def edge_distance(x, y):
            return min([{'top': y, 'bottom': h - 1 - y, 'left': x, 'right': w - 1 - x}[e] for e in cuts])
        ex = ey = en = ix = iy = inn = 0
        for y in range(0, h, step):
            for x in range(0, w, step):
                if (img.pixel(x, y) >> 24) & 255 <= 128:
                    continue
                d = edge_distance(x, y)
                if d < near:
                    ex += x; ey += y; en += 1
                elif r <= d < 2 * r:
                    ix += x; iy += y; inn += 1
        dx = dy = 0.
        if en and inn:
            ex, ey, ix, iy = ex / en, ey / en, ix / inn, iy / inn
            # only the arm next to the cut counts as inside (not the whole hand)
            dx, dy = ex - ix, ey - iy
        if math.hypot(dx, dy) < 1e-6:
            dx = sum({'left': -1, 'right': 1}.get(e, 0) for e in cuts)
            dy = sum({'top': -1, 'bottom': 1}.get(e, 0) for e in cuts)
        length = math.hypot(dx, dy)
        if length < 1e-6:
            # cut all round (or on two opposite sides): no arm to carry on (a plain picture)
            found = (image, (0, 0, w, h))
            _keep_arm(key, found)
            return found
        dx, dy = dx / length, dy / length
        far = 1.5 * max(w, h)
        L = int(far * max(0., -dx)) + 2; R = int(far * max(0., dx)) + 2
        T = int(far * max(0., -dy)) + 2; B = int(far * max(0., dy)) + 2
        strip = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied); strip.fill(0)
        q = QPainter(strip)
        for e in cuts:
            box = {'top': QRect(0, 0, w, near), 'bottom': QRect(0, h - near, w, near),
                   'left': QRect(0, 0, near, h), 'right': QRect(w - near, 0, near, h)}[e]
            q.drawImage(box, img, box)
        q.end()
        ext = QImage(w + L + R, h + T + B, QImage.Format.Format_ARGB32_Premultiplied); ext.fill(0)
        p = QPainter(ext)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        gap = max(1., near / 2.)
        n = int(far / gap) + 1
        for i in range(n, 0, -1):                      # the strip carried on, far to near
            p.drawImage(QRectF(L + dx * gap * i, T + dy * gap * i, w, h), strip)
        p.drawImage(L, T, img)
        p.end()
        found = (ext, (L, T, w, h))
    _keep_arm(key, found)
    return found


def _moves_of(options):
    """exp.231: the Hand motion clips in these render options (given as _hand_moves, or found
    in the Hand row's clips, hand_away, which every element's options carry)."""
    if '_hand_moves' in options:                  # exp.236: given (even none) wins over the Hand row's
        return options.get('_hand_moves') or ()
    import camera_clips
    found = []
    for r in options.get('hand_away') or ():
        if len(r) > 8 and r[6] == camera_clips.MOVE and not (len(r) > 10 and r[10]):
            found.append(dict(start=float(r[1]), duration=float(r[2]), how=r[7] or 'Smooth', path=tuple(r[8]),
                              back=bool(r[9]) if len(r) > 9 else True, until=r[11] if len(r) > 11 else None,
                              line=r[12] if len(r) > 12 else None,                      # exp.46
                              screen=r[13] if len(r) > 13 else None,                    # exp.51
                              glide=r[14] if len(r) > 14 else None,                     # exp.64
                              out=r[15] if len(r) > 15 else None,                       # SPEC-001
                              ways=dict(r[16]) if len(r) > 16 and r[16] else None))     # the owner
    return tuple(found)


def hand_motion_at(options, seconds, home, place, size):
    return _motion_state(options, seconds, home, place, size)[0]


def video_box(options, width, height):
    """SPEC-002: (x, y, w, h) of the video's picture on this frame: all of it, except in Export
    separately, whose hand frames show `_canvas` times more, with the video in the middle."""
    z = float(options.get('_canvas') or 1.)
    w, h = float(width) / z, float(height) / z
    return (float(width) - w) / 2., (float(height) - h) / 2., w, h


def _motion_state(options, seconds, home, place, size):
    """exp.224/231 (the user: put the hand wherever I want): where the waiting hand's pen is at
    `seconds` because of the Hand motion clips: during a clip it goes from where it was through
    the clip's points (shares of the page); a clip that goes back ends in its corner, one that
    stays leaves the hand at its last point (the next clip, or the next drawing's hand, starts
    there). None when the hand is in its corner.
    _motion_state: (that, the side of the screen it is parked out by (SPEC-001) or None)."""
    moves = _moves_of(options)
    if not moves or seconds is None:
        return None, None
    t = float(seconds)
    px, py, pw, ph = place if place is not None else (0., 0., float(size[0]), float(size[1]))
    pos = None                                   # None: in its corner
    until = None                                 # exp.236: a parked hand stays until the next hand came
    glide = None                                 # exp.64: or glides back while the camera moves on
    out = None                                   # SPEC-001: parked out of the picture by this side
    for m in sorted(moves, key=lambda m: float(m['start'])):
        start, length = float(m['start']), max(.2, float(m['duration']))
        if until is not None and start >= until:
            pos = until = glide = out = None     # the next drawing's hand took it back to its corner
        if t < start:
            break
        if m.get('screen'):
            # exp.51: a sticker's Free ending is kept in shares of the screen (its own page is not
            # the element's page; the user: the hand jumped to the middle after the sticker)
            vx, vy, vw, vh = video_box(options, *size)
            pts = [(vx + float(x) * vw, vy + float(y) * vh) for x, y in m['path']]
        else:
            pts = [(px + float(x) * pw, py + float(y) * ph) for x, y in m['path']]
        back = m.get('back', True) is not False
        origin = pos if pos is not None else home
        w = m.get('ways')
        if w:
            # the owner (the same as the other Hand windows): it goes there (its own time, way and
            # path), stays, and goes back (where it started, or a free ending) or does not go back
            dest = pts[0] if pts else origin
            out_on = w.get('out', True) is not False
            tin = max(0., min(float(w.get('in_s') or 0), length))
            tout = max(0., min(float(w.get('out_s') or 0), length - tin)) if out_on else 0.
            free = out_on and w.get('end') == 'free' and len(pts) > 1
            target = pts[1] if free else origin
            centre = (float(size[0]) / 2., float(size[1]) / 2.)
            if t < start + length:
                if tin > 0 and t < start + tin:
                    return glide_point(origin, dest, (t - start) / tin, w.get('how_in') or 'Smooth', centre,
                                       w.get('bend_in') or 'Auto', w.get('path_in')), None
                if tout > 0 and t > start + length - tout:
                    return glide_point(dest, target, (t - (start + length - tout)) / tout, w.get('how_out') or 'Smooth',
                                       centre, w.get('bend_out') or 'Auto', w.get('path_out')), None
                return dest, None
            if out_on and not free:
                continue                         # back where it started (still parked there, or its corner)
            pos = target if out_on else dest
            until, glide, out = m.get('until'), m.get('glide'), m.get('out')
            continue
        if t < start + length:
            # exp.49 (the user: "goes back to its corner" made no sense): back is back to where it
            # started (its green dot), not to the corner
            line = [origin] + pts + ([origin] if back else [])
            # exp.46 (the user: shape and speed for a Hand motion too): a curve through the points,
            # or straight from point to point
            way = line if m.get('line') == 'straight' else spline(line)
            return _along_polyline(way, _glide_ease((t - start) / length, m.get('how') or 'Smooth')), None
        if not back and pts:                     # it stays at its last point
            pos = pts[-1]
            until = m.get('until')
            glide = m.get('glide')
            out = m.get('out')
        # back: where it started (still parked there, or in its corner, as before it)
    if pos is not None and until is not None and t >= float(until):
        return None, None
    if pos is not None and glide and float(glide[0]) <= t:
        # exp.64 (the user: a new camera position has its own corner): back to its corner while
        # the camera moves to it
        g0, g1 = float(glide[0]), float(glide[1])
        e = _glide_ease(max(0., min(1., (t - g0) / max(1e-6, g1 - g0))), 'Smooth')
        return (pos[0] + (home[0] - pos[0]) * e, pos[1] + (home[1] - pos[1]) * e), None
    return pos, (out if pos is not None else None)


def hidden_by_camera_move(width, height, options, seconds):
    """The owner (2026-12-05: the hand popped in from the edge while the camera moved): during a
    camera move (_camera_move = (begins, ends, seen: whether the waiting hand was on the screen
    when it began)), a hand that was not seen is not seen until the move ends. One that was seen
    stays at its spot of the page, as before."""
    move = options.get('_camera_move')
    if not move or seconds is None:
        return False
    begins, ends, seen = move
    return float(begins) < float(seconds) < float(ends) and not seen


def hand_seen(image):
    """True when some of the hand itself is on this (otherwise see-through) layer: its picture's
    see-through margin does not count (the owner's hand was just past the edge, only that inside)."""
    if image is None:
        return False
    import numpy as np
    a = np.frombuffer(bytes(image.constBits())[:image.sizeInBytes()], np.uint8)
    return bool(a.reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :image.width(), 3].any())


def paint_rest_hand(frame, options, seconds=None, place=None):
    """The hand waiting in its corner, painted on (a copy of) the frame (place: the page on
    the screen, exp.161)."""
    if frame is None or options.get('layers', 'all') == 'art':
        return frame
    if seconds is not None:
        # exp.29: a sticker drawn by the hand from its corner: the hand left the corner to draw it
        spans = options.get('_sticker_busy')
        if spans is None and options.get('overlays'):
            import stickers
            spans = stickers.busy_spans(options['overlays'])
        if spans and any(a <= float(seconds) <= b for a, b in spans):
            return frame
    if hidden_by_camera_move(frame.width(), frame.height(), options, seconds):
        return frame
    rect = rest_rect(frame.width(), frame.height(), options, seconds, place)
    shown = 1. - _hidden(options, seconds)
    if rect is None or shown <= 0:
        return frame
    from PySide6.QtGui import QPainter
    out = frame.copy()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setOpacity(shown)
    draw_hand_picture(p, rect, options['hand'])      # exp.222: its arm goes on past the picture
    p.end()
    return out


import threading as _threading
_HAND = _threading.local()


def _set_spec(spec):
    _HAND.spec = spec


def last_hand_spec():
    """exp.149: where the hand was in the last frame drawn on this thread (None: no hand)."""
    return getattr(_HAND, 'spec', None)


def _spec_from(got, opts, frame, travel):
    """The hand of this frame, in the frame's own pixels: its pen tip, its picture, how big
    it is next to a plain hand, and its way to / from the corner."""
    if frame is None:
        return None
    w, h = frame.width(), frame.height()
    spec = dict(frame=(w, h), tip=None, image=None, anchor=None, ratio=1.,
                phase=travel[0] if travel else None, p=travel[1] if travel else 0.,
                seconds=(travel[2] if travel and len(travel) > 2 else opts.get('_video_t')))
    if got.get('hands'):
        r, image = got['hands'][-1]
        bw, bh = got['big']
        f = got['scale']
        ox, oy = got['offset']
        x = bw / 2 + (r.x() - bw / 2) * f + round(ox * bw)
        y = bh / 2 + (r.y() - bh / 2) * f + round(oy * bh)
        own0 = getattr(image, 'own_tip', None)
        ax0, ay0 = own0 if own0 is not None else opts.get('anchor', (.1, .1))
        # exp.155: the pen as if there were no camera (the hand over the cameras: their
        # zooms never move it), in this frame's pixels.
        spec['tip_plain'] = ((x + float(ax0) * r.width() * f) * w / max(1, bw),
                             (y + float(ay0) * r.height() * f) * h / max(1, bh))
        if got['zoom'] > 1.0001:                     # the camera's crop (camera.crop)
            cx, cy = got['centre']
            x -= max(0, min(bw - w, int(round(cx * bw - w / 2))))
            y -= max(0, min(bh - h, int(round(cy * bh - h / 2))))
        mw, mh = r.width() * f, r.height() * f
        own = getattr(image, 'own_tip', None)
        ax, ay = own if own is not None else opts.get('anchor', (.1, .1))
        nominal = bw * float(opts.get('hand_scale', .18)) * f
        spec.update(tip=(x + float(ax) * mw, y + float(ay) * mh), image=image, anchor=(float(ax), float(ay)),
                    ratio=(mw / nominal) if nominal > 0 else 1.)
    elif not travel:
        return None
    return spec


def _crop_spec(spec, frame, zoom, cx, cy):
    """The spec's pen tip after _camera_view(frame, zoom, cx, cy)."""
    if spec is None or spec.get('tip') is None or zoom <= 1.0001:
        return spec
    w, h = frame.width(), frame.height()
    vw, vh = w / zoom, h / zoom
    left = min(max(0., cx * w - vw / 2), w - vw)
    top = min(max(0., cy * h - vh / 2), h - vh)
    x, y = spec['tip']
    return dict(spec, tip=((x - left) * zoom, (y - top) * zoom))


def _paint_move_hand(frame, spec, tip, shown, options):
    """The move-in hand at `tip` (screen pixels), its own size (Hand tab) on the screen: the
    camera does not zoom it. (exp.152 made it as big as the drawing hand: far too big.)"""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QPainter
    import move_in
    image = spec['image']
    hw = max(1., float(spec.get('share', .35)) * frame.width() / float(options.get('_canvas') or 1.))
    hh = hw * image.height() / max(1, image.width())
    out = frame.copy()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(shown)
    painter.translate(QPointF(tip[0], tip[1]))
    painter.rotate(move_in.ANGLES[spec['side']])
    gx, gy = spec.get('anchor') or move_in.DEFAULT_GRIP
    painter.drawImage(QRectF(-gx * hw, -gy * hh, hw, hh), image)
    painter.end()
    return out


# exp.164 (the user): different ways for the hand to go to the drawing and back.
GLIDE_STYLES = ('Smooth', 'Steady', 'Quick start', 'Slow start', 'Overshoot', 'Curve', 'Swoop', 'Circle')
GLIDE_BENDS = ('Auto', 'Clockwise', 'Anticlockwise')   # exp.214
# exp.37 (the user: "a quick start with a curved way"): a way has a shape and a speed, which
# combine; stored as one text: 'Quick start' (straight), 'Curve' (its own speed) or
# 'Curve + Quick start'. The older single choices mean the same as before.
GLIDE_SHAPES = ('Straight', 'Curve', 'Swoop', 'Circle')
GLIDE_SPEEDS = ('Smooth', 'Steady', 'Quick start', 'Slow start', 'Overshoot')


def split_style(style):
    """(shape, speed) of a way's style; speed None: the shape's own speed."""
    style = style or 'Smooth'
    if ' + ' in style:
        shape, speed = style.split(' + ', 1)
        return (shape if shape in GLIDE_SHAPES else 'Straight'), (speed if speed in GLIDE_SPEEDS else 'Smooth')
    if style in GLIDE_SHAPES[1:]:
        return style, None
    return 'Straight', (style if style in GLIDE_SPEEDS else 'Smooth')


def join_style(shape, speed):
    """The one text for a shape and a speed (Smooth with a shape: the shape's own speed)."""
    shape = shape if shape in GLIDE_SHAPES else 'Straight'
    speed = speed if speed in GLIDE_SPEEDS else 'Smooth'
    if shape == 'Straight':
        return speed
    return shape if speed == 'Smooth' else f'{shape} + {speed}'


def _glide_ease(p, style):
    """exp.205 (the user: "I don't see any difference between all of them"): each way of
    moving is now clearly its own (they were close cousins, and over a short way looked alike)."""
    p = max(0., min(1., float(p)))
    shape, speed = split_style(style)                     # exp.37: the speed part
    if speed is None:
        style = 'Swoop' if shape in ('Swoop', 'Circle') else 'Smooth'
    else:
        style = speed
    if style == 'Steady':                    # the same speed all the way, stops at once
        return p
    if style == 'Quick start':               # darts off, then a long gentle arrival
        return 1 - (1 - p) ** 5
    if style in ('Swoop', 'Circle'):
        # exp.216: a loop goes round at an even pace, gently in and out
        return p * p * (3 - 2 * p)
    if style == 'Slow start':                # takes its time to leave, then hurries
        return p ** 4
    if style == 'Overshoot':                 # goes clearly past, then settles back
        c1 = 2.8; c3 = c1 + 1
        return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2
    return p * p * p * (p * (6 * p - 15) + 10)   # Smooth: gentle start and end


# exp.205: how far an arc bulges (share of the way), + up, - down.
_ARC = {'Curve': .35, 'Swoop': -.45}


def _path_points(a, b, waypoints):
    """exp.217: the screen points of the hand's own path: a, the keyframes, b. A keyframe is
    kept as (along, side): along the way from a to b, and to its side (both in shares of
    the way), so the path keeps its shape wherever the drawing and the corner are."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    pts = [tuple(a)]
    for along, side in waypoints:
        pts.append((a[0] + along * dx - side * dy, a[1] + along * dy + side * dx))
    pts.append(tuple(b))
    return pts


def to_keyframe(a, b, point):
    """(along, side) of a screen point for the way from a to b (see _path_points)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dy * dy or 1.
    px, py = point[0] - a[0], point[1] - a[1]
    return ((px * dx + py * dy) / n2, (-px * dy + py * dx) / n2)


def path_polyline(a, b, waypoints, steps=24):
    """A smooth curve through a, the keyframes and b (centripetal Catmull-Rom), as points."""
    return spline(_path_points(a, b, waypoints), steps)


def spline(pts, steps=24):
    """exp.224: a smooth curve through these screen points (centripetal Catmull-Rom)."""
    import math
    pts = [tuple(p) for p in pts]
    if len(pts) <= 2:
        return pts
    ext = [(2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1])] + pts + \
          [(2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1])]
    out = [pts[0]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        def tj(ti, pa, pb):
            return ti + max(1e-6, math.hypot(pb[0] - pa[0], pb[1] - pa[1])) ** .5
        t0 = 0.; t1 = tj(t0, p0, p1); t2 = tj(t1, p1, p2); t3 = tj(t2, p2, p3)
        for s in range(1, steps + 1):
            t = t1 + (t2 - t1) * s / steps
            def lerp(pa, pb, ta, tb):
                w = (t - ta) / (tb - ta) if tb != ta else 0.
                return (pa[0] + (pb[0] - pa[0]) * w, pa[1] + (pb[1] - pa[1]) * w)
            a1 = lerp(p0, p1, t0, t1); a2 = lerp(p1, p2, t1, t2); a3 = lerp(p2, p3, t2, t3)
            b1 = lerp(a1, a2, t0, t2); b2 = lerp(a2, a3, t1, t3)
            out.append(lerp(b1, b2, t1, t2))
    return out


def _along_polyline(line, e):
    import math
    lengths = [0.]
    for p, q in zip(line, line[1:]):
        lengths.append(lengths[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    total = lengths[-1]
    if total <= 1e-9:
        return line[-1]
    want = max(0., min(1., e)) * total
    import bisect
    i = max(1, min(len(line) - 1, bisect.bisect_left(lengths, want)))
    seg = lengths[i] - lengths[i - 1] or 1.
    w = (want - lengths[i - 1]) / seg
    return (line[i - 1][0] + (line[i][0] - line[i - 1][0]) * w, line[i - 1][1] + (line[i][1] - line[i - 1][1]) * w)


def preset_keyframes(a, b, style, centre, bend='Auto', count=None):
    """exp.217: keyframes that make the preset's path (the starting point of Edit path)."""
    count = count or (3 if split_style(style)[0] in ('Swoop', 'Circle') else 2)
    keys = []
    for i in range(1, count + 1):
        q = i / (count + 1.)
        # the point the preset reaches half-way in distance: use its own shape, not its speed
        keys.append(to_keyframe(a, b, _shape_point(a, b, q, style, centre, bend)))
    return keys


def _shape_point(a, b, q, style, centre, bend):
    """The preset's shape at q (0..1) along its curve, without its speed."""
    line = [glide_point(a, b, _inverse_ease(i / 60., style), style, centre, bend) for i in range(61)]
    return _along_polyline(line, q)


def _inverse_ease(x, style):
    lo, hi = 0., 1.
    for _ in range(30):
        mid = (lo + hi) / 2.
        if _glide_ease(mid, style) < x: lo = mid
        else: hi = mid
    return (lo + hi) / 2.


def glide_point(a, b, p, style='Smooth', centre=None, bend='Auto', waypoints=None):
    """Where the hand is at p (0..1) of its way from a to b, in this style. Curve goes along
    an arc bulging up; Swoop dips down under the straight way, like a bird swooping."""
    e = _glide_ease(p, style)
    style = split_style(style)[0]           # exp.37: from here on, its shape
    if waypoints:
        # exp.217 (the user: keyframes on the path): the hand's own path, at the preset's speed
        return _along_polyline(path_polyline(a, b, waypoints), e)
    if bend in ('Clockwise', 'Anticlockwise') and style in ('Curve', 'Circle'):
        # exp.214 (the user: "the hand should go round in a circle to the next one"): the way
        # bends to the side chosen, clockwise or anticlockwise, whatever its direction: a wide
        # arc (Swoop), half a circle (Circle) or a gentle one (Curve).
        import math
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.
        # on the screen (y down) a clockwise turn bulges to the left of the way
        nx, ny = (dy / n, -dx / n) if bend == 'Clockwise' else (-dy / n, dx / n)
        u = 1. - e
        if style == 'Circle':
            r = .5 * n * 1.33                     # half a circle over the way (two curves)
            c1 = (a[0] + nx * r, a[1] + ny * r); c2 = (b[0] + nx * r, b[1] + ny * r)
            return (u ** 3 * a[0] + 3 * u * u * e * c1[0] + 3 * u * e * e * c2[0] + e ** 3 * b[0],
                    u ** 3 * a[1] + 3 * u * u * e * c1[1] + 3 * u * e * e * c2[1] + e ** 3 * b[1])
        amount = (.3 if style == 'Curve' else .55) * n
        cx, cy = (a[0] + b[0]) / 2. + nx * amount * 2., (a[1] + b[1]) / 2. + ny * amount * 2.
        return (u * u * a[0] + 2 * u * e * cx + e * e * b[0], u * u * a[1] + 2 * u * e * cy + e * e * b[1])
    if style == 'Circle':
        style = 'Swoop'                           # Circle with Auto: like a swoop
    if style == 'Swoop' and centre is not None:
        # exp.216 (the user drew it twice: corner -> left -> round to the right into the
        # drawing; end of a drawing -> out to the right, down round under the picture and
        # up into the next): a swoop is a big round loop that always turns clockwise. It
        # swings wide (outside the picture if it must) and comes into the point from the
        # other side. Turn: Anticlockwise loops the other way.
        import math
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.
        nx, ny = (dy / n, -dx / n) if bend != 'Anticlockwise' else (-dy / n, dx / n)
        k = max(1.0 * n, .35 * 2. * centre[0])
        c1 = (a[0] + nx * k, a[1] + ny * k); c2 = (b[0] + nx * k, b[1] + ny * k)
        u = 1. - e
        return (u ** 3 * a[0] + 3 * u * u * e * c1[0] + 3 * u * e * e * c2[0] + e ** 3 * b[0],
                u ** 3 * a[1] + 3 * u * u * e * c1[1] + 3 * u * e * e * c2[1] + e ** 3 * b[1])
    x = a[0] + (b[0] - a[0]) * e
    y = a[1] + (b[1] - a[1]) * e
    arc = _ARC.get(style)
    if arc:
        import math
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length > 1e-6:
            bulge = abs(arc) * length * math.sin(math.pi * max(0., min(1., e)))
            nx, ny = -dy / length, dx / length          # perpendicular
            if (ny > 0) == (arc > 0):                   # Curve: upwards, Swoop: downwards
                nx, ny = -nx, -ny
            if style == 'Swoop' and centre is not None:
                # exp.211: a swoop from a corner at the bottom dipped off the screen: it dips
                # towards the middle of the picture instead, so the hand is always seen.
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                if nx * (centre[0] - mx) + ny * (centre[1] - my) < 0:
                    nx, ny = -nx, -ny
            x += nx * bulge; y += ny * bulge
    return (x, y)


def glide_tilt(a, b, p, style='Smooth', hand_width=100., centre=None, bend='Auto', waypoints=None):
    """exp.205: degrees the hand leans while it travels (a wrist leading the move), from its
    sideways speed; nothing when it is still, so it is upright on the drawing."""
    if style == 'Steady':                   # (a straight Steady way: no lean, as before)
        return 0.
    d = .02
    x0, _ = glide_point(a, b, max(0., p - d), style, centre, bend, waypoints)
    x1, _ = glide_point(a, b, min(1., p + d), style, centre, bend, waypoints)
    speed = (x1 - x0) / (2 * d) / max(1., 4 * hand_width)      # hand widths per glide
    import math
    shape, pace = split_style(style)           # exp.37: a combination leans like its parts
    lean = 14. if shape == 'Swoop' or pace in ('Quick start', 'Overshoot') else 9.
    # exp.212: the lean comes and goes gently (it snapped on at the start of a fast glide)
    return max(-lean, min(lean, -speed * lean)) * math.sin(math.pi * max(0., min(1., p)))


def paint_hand_spec(frame, spec, options, place=None):
    """exp.149: draw the hand on the screen picture `frame`: at the pen tip (mapped through
    `place` = (x, y, w, h) of the element's picture on the screen, None: the whole frame),
    always the same size (the hand size of the settings, not the camera's zoom); gliding
    between its corner and the pen; faded by the Hand row."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter
    if frame is None or spec is None or options.get('layers', 'all') == 'art':
        return frame
    W, H = frame.width(), frame.height()
    shown = 1. - _hidden(options, spec.get('seconds'))
    if shown <= 0:
        return frame
    tip = spec.get('tip')
    if tip is not None:
        fw, fh = spec['frame']
        if place is not None:
            px, py, pw, ph = place
            tip = (px + tip[0] * pw / max(1, fw), py + tip[1] * ph / max(1, fh))
        elif (fw, fh) != (W, H):
            tip = (tip[0] * W / max(1, fw), tip[1] * H / max(1, fh))
    if spec.get('kind') == 'move':
        if tip is None or spec.get('image') is None or spec['image'].isNull():
            return frame
        return _paint_move_hand(frame, spec, tip, shown, options)
    image, anchor, ratio = spec.get('image'), spec.get('anchor'), float(spec.get('ratio') or 1.)
    phase = spec.get('phase')
    if phase == 'out' and options.get('_hand_cut_at') is not None and spec.get('seconds') is not None \
            and float(spec['seconds']) >= float(options['_hand_cut_at']) - 1e-6:
        return frame             # exp.46: a Hand motion took the hand over (the waiting hand shows it)
    tilt = 0.
    if phase in ('in', 'out'):
        # exp.210: a hand linked from the element before comes from where that one finished.
        # exp.214: coming in, it starts as the waiting hand was drawn (the element before's
        # size and grip), so nothing jumps when it takes over.
        before = options.get('_prev_rest') if phase == 'in' else None
        merged = dict(options, **before) if before else dict(options)
        if phase == 'in' and options.get('_from_tip') is not None and place is not None:
            merged['_spot_place'] = place          # exp.216: the linked spot is on the page
        corner = rest_rect(W, H, merged, spec.get('seconds'),
                           spot=options.get('_from_tip') if phase == 'in' else None)
        hand = options.get('hand')
        if corner is None or hand is None or hand.isNull():
            return frame
        own = tuple(options.get('anchor', (.1, .1)))
        ax, ay = (before or {}).get('anchor', own)
        home = (corner.x() + float(ax) * corner.width(), corner.y() + float(ay) * corner.height())
        target = spec.get('screen_target') or (tip if tip is not None else home)
        free = options.get('_free_end') if phase == 'out' else None
        outside = not (0. <= home[0] <= W and 0. <= home[1] <= H)
        start = options.get('_free_start') if phase == 'in' and (outside or options.get('_free_begin')) else None
        if start is not None:
            # exp.40 (the user): a hand coming from outside the picture starts where it was put
            vx, vy, vw, vh = video_box(options, W, H)
            home = (vx + float(start[0]) * vw, vy + float(start[1]) * vh)
        elif outside and free is None:
            # exp.40 (the user: it came from too far away, too fast): a hand whose spot is outside
            # the picture (a corner the camera's zoom left behind, a Hand motion that left the
            # picture) comes in from just below the middle of the bottom edge, and goes back there
            hw = W * float(options.get('hand_scale', .18)) * float(options.get('artwork_scale', 1.) or 1.)
            hh = hw * hand.height() / max(1, hand.width())
            home = (W / 2., H + float(own[1]) * hh + 2.)
        if free is not None:
            # exp.38 (the user: Free ending): the way back ends where it was put (shares of the
            # element's picture), and the hand stays there
            px, py, pw, ph = place if place is not None else (0., 0., float(W), float(H))
            home = (px + float(free[0]) * pw, py + float(free[1]) * ph)
        if phase == 'out' and options.get('_hand_cut') is not None:
            home = target            # exp.46: a Hand motion takes it from here: no way back, it waits
        p = max(0., min(1., float(spec.get('p') or 0.)))
        style = options.get('hand_glide_style_in' if phase == 'in' else 'hand_glide_style_out') or 'Smooth'
        bend = options.get('hand_glide_bend_in' if phase == 'in' else 'hand_glide_bend_out') or 'Auto'
        a, b = (home, target) if phase == 'in' else (target, home)
        keys = options.get('hand_glide_path_in' if phase == 'in' else 'hand_glide_path_out') or None
        tip = glide_point(a, b, p, style, (W / 2., H / 2.), bend, keys)
        _HAND.glide = dict(a=a, b=b, size=(W, H), style=style, bend=bend, phase=phase, keys=keys,   # exp.217
                           place=place,                 # exp.38: the element's picture on the screen
                           outside=outside)             # exp.40: its own spot is outside the picture
        image, anchor, ratio = hand, (float(own[0]), float(own[1])), 1.
        tilt = glide_tilt(a, b, p, style, W / float(options.get('_canvas') or 1.) * float(options.get('hand_scale', .18)), (W / 2., H / 2.), bend, keys)
        if before:
            # exp.214: from the waiting hand (its size and grip) to its own, along the way
            near = max(0., min(1., _glide_ease(p, style)))
            mine = float(options.get('hand_scale', .18)) * float(options.get('artwork_scale', 1.) or 1.)
            theirs = float(before['hand_scale']) * float(before['artwork_scale'])
            ratio = (theirs / max(1e-6, mine)) * (1. - near) + near
            anchor = (float(ax) + (own[0] - float(ax)) * near, float(ay) + (own[1] - float(ay)) * near)
        flow = options.get('_flow_next') if phase == 'out' else options.get('_flow_prev')
        if free is not None:
            flow = None                             # exp.38: it does not go by its corner
        if flow and place is not None and flow.get('a') is not None and flow.get('b') is not None:
            # exp.218: the way back and the next way in are one movement by the corner
            px, py, pw, ph = place
            # exp.221: both hands build the one movement from the same two points (where the
            # pen leaves the first drawing and reaches the next, as the video draws them)
            def screen(spot):
                return (px + float(spot[0]) * pw, py + float(spot[1]) * ph)
            A, B = screen(flow['a']), screen(flow['b'])
            whole = max(1e-6, float(flow['tail']) + float(flow['lead']))
            mine_way = (style, bend, keys)
            if phase == 'out':
                u = p * float(flow['tail']) / whole
                ways = (mine_way, tuple(flow['way']))
            else:
                u = (float(flow['tail']) + p * float(flow['lead'])) / whole
                ways = (tuple(flow['way']), mine_way)
            centre = (W / 2., H / 2.)
            tip = flow_point(A, home, B, u, ways[0], ways[1], flow.get('mode', 'near'), centre)
            x0, _ = flow_point(A, home, B, max(0., u - .01), ways[0], ways[1], flow.get('mode', 'near'), centre)
            x1, _ = flow_point(A, home, B, min(1., u + .01), ways[0], ways[1], flow.get('mode', 'near'), centre)
            import math as _m
            speed = (x1 - x0) / .02 / max(1., 4 * W * float(flow.get('hand_scale', options.get('hand_scale', .18))) * whole)
            tilt = max(-12., min(12., -speed * 12.)) * _m.sin(_m.pi * u)
    if tip is None or image is None or image.isNull():
        return frame
    hw = W * float(options.get('hand_scale', .18)) * float(options.get('artwork_scale', 1.) or 1.) * ratio \
        * float(options.get('_hand_view', 1.) or 1.)
    hh = hw * image.height() / max(1, image.width())
    out = frame.copy()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(shown)
    if abs(tilt) > .05:
        painter.translate(tip[0], tip[1]); painter.rotate(tilt); painter.translate(-tip[0], -tip[1])
    draw_hand_picture(painter, QRectF(tip[0] - anchor[0] * hw, tip[1] - anchor[1] * hh, hw, hh), image)   # exp.222
    painter.end()
    return out


def _hidden(options, seconds):
    """exp.148: 0..1, how hidden the hand is at `seconds` of the video (Hand row)."""
    if seconds is None or not options.get('hand_away'):
        return 0.
    import camera_clips
    return camera_clips.hidden_at(camera_clips.from_hand_signature(options['hand_away']), seconds)
