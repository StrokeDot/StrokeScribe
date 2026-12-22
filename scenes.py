"""Scenes: several drawings in one video, joined by camera moves.

A scene is a complete project state (drawing, colours, hand and every
setting, as Window.scene_state() makes it) plus the transition that leads to
the next scene. Each scene is rendered with the normal exporter (so all
features work per scene), then the scenes are joined: transition frames are
made from the last frame of one scene and the first frame of the next.

The output settings (resolution, frame rate, formats, background, sound
on/volume, CPU cores) are the same for every scene: those of the scene being
edited when you export.
"""
from __future__ import annotations

import json
import math
import shutil
import wave
from pathlib import Path

import numpy as np

# 'Same page': the next scene is another picture drawn on the same page; the
# pictures before it stay on the page (several pictures in one place).
SAME_PAGE = 'Same page'
SHOW_ALL = 'Show everything'      # after the last scene: zoom out to the whole board
TRANSITIONS = ('Camera move', 'Pan left', 'Pan right', 'Pan up', 'Pan down', 'Zoom in', 'Fade', 'Cut', SAME_PAGE,
               SHOW_ALL)
DEFAULT_TRANSITION = 'Camera move'
DEFAULT_TRANSITION_SECONDS = 1.2
# Output settings shared by all scenes (taken from the scene being edited).
GLOBAL_SETTINGS = ('res', 'fps', 'webm', 'webm_quality', 'mov', 'mp4', 'mp4_background', 'keep_png',
                   'sound_on', 'sound_volume', 'fast_export', 'preview_background', 'background_color',
                   'sound_pencil_file', 'sound_brush_file', 'sound_eraser_file',
                   'hand_under',                                   # exp.155
                   # exp.72 (the user): the resting and eraser hands are the element's own
                   # (hand_scope.py); the eraser's picture stays one for the whole video
                   'eraser_hand_path')


def transition_seconds(kind, seconds, last=False):
    """Length of the move after a scene (after the last one: only for Show everything)."""
    import board
    return board.transition_seconds(kind, seconds, last)


def _ease(t):
    t = max(0., min(1., t))
    return t * t * (3 - 2 * t)


def transition_frame(a, b, kind, t):
    """Frame at t (0..1) of a transition from image a (end of a scene) to b (start of the next)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    w, h = a.width(), a.height()
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(0)
    e = _ease(t)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    def put(image, x, y, scale=1., opacity=1.):
        if opacity <= 0:
            return
        p.setOpacity(min(1., opacity))
        p.drawImage(QRectF(x + w * (1 - scale) / 2, y + h * (1 - scale) / 2, w * scale, h * scale), image)

    if kind == 'Pan left':                  # the camera moves left: pictures move right
        put(a, e * w, 0); put(b, -(1 - e) * w, 0)
    elif kind == 'Pan right':
        put(a, -e * w, 0); put(b, (1 - e) * w, 0)
    elif kind == 'Pan up':
        put(a, 0, e * h); put(b, 0, -(1 - e) * h)
    elif kind == 'Pan down':
        put(a, 0, -e * h); put(b, 0, (1 - e) * h)
    elif kind == 'Zoom in':                 # rush into the old picture, the new one opens up
        put(a, 0, 0, 1 + 1.6 * e, 1 - min(1., e * 1.4))
        put(b, 0, 0, .7 + .3 * e, max(0., (e - .35) / .65))
    elif kind == 'Fade':
        put(a, 0, 0, 1, 1 - min(1., 2 * e))
        put(b, 0, 0, 1, max(0., 2 * e - 1))
    else:                                   # Camera move: zoom out, travel along the board, zoom in
        zoom = 1 - .42 * math.sin(math.pi * t)
        distance = w * 1.12
        camera = e * distance
        for image, world in ((a, 0.), (b, distance)):
            put(image, (world - camera) * zoom, 0, zoom)
    p.end()
    return out


# ------------------------------------------------------------ pictures on one page

def on_page(scenes, k):
    """True when scene k is a picture added to the page of scene k-1."""
    return k > 0 and scenes[k - 1].get('transition') == SAME_PAGE


def finished_art(drawing, options, background=True):
    """The finished picture (no hand) at the options' size, as it stays on the page."""
    from frame_render import compose_frame
    opts = {k: v for k, v in options.items() if k not in ('fps', 'audio', 'workers')}
    opts.update(layers='art', ghost=0, background=background)
    return compose_frame(drawing, 1., opts)


def stack(base, top, blend_mode='Normal', opacity=100):
    """Composite one artwork over an existing scene without changing inputs."""
    if top is None:
        return base
    from PySide6.QtGui import QImage, QPainter
    from artwork_compositor import bounded_opacity
    from blend_modes import composition_mode
    if base is None:
        base = QImage(top.size(), QImage.Format.Format_ARGB32_Premultiplied)
        base.fill(0)
    out = base.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied).copy()
    p = QPainter(out)
    p.setCompositionMode(composition_mode(blend_mode))
    p.setOpacity(bounded_opacity(opacity))
    p.drawImage(0, 0, top)
    p.end()
    return out


def for_page(options):
    """Options of a picture added to a page: no own background, no camera follow."""
    out = dict(options)
    out['background'] = False
    out['camera_zoom'] = 1.
    out.pop('cam_plan', None)
    return out


# ------------------------------------------------------------ one scene

def job_from_state(data, hand=None, overrides=None):
    """(drawing, options, settings) for a saved scene/project state."""
    from export_job import options_from_settings
    from projects import drawing_from_dict, qimage_from_b64
    from tools_kit import hand_from_project, restore_paint_hand
    s = dict(data.get('settings', {}))
    if overrides:
        s.update(overrides)
    drawing = drawing_from_dict(data['drawing'])
    scene_hand = hand
    if data.get('hand'):
        scene_hand = hand_from_project(data['hand'])[0] or hand
    if data.get('paint_hand_png'):
        s['paint_hand_path'] = restore_paint_hand(s.get('paint_hand_path'), data['paint_hand_png'])
    if data.get('audio') and not s.get('audio_path'):
        s['audio_path'] = data['audio']
    if s.get('audio_path') and not Path(s['audio_path']).is_file():
        s['audio_path'] = None                     # moved voiceover: export without it
    if data.get('source') == 'image' and data.get('image'):
        from adaptive_hand import pil_image
        from image_regions import segment_regions
        image = qimage_from_b64(data['image']['png'])
        detail = data['image'].get('detail', 'medium')
        drawing.image_regions = segment_regions(pil_image(image), 'high' if detail == 'max' else detail)
        options = options_from_settings(s, drawing, hand=scene_hand, image_source=image, image_mode=True)
    else:
        from color_reveal import project_color
        options = options_from_settings(s, drawing, color_image=project_color(data)[1], hand=scene_hand)
    options['overlays'] = list(data.get('overlays') or [])
    return drawing, options, s


def seconds_of(drawing, options):
    from frame_render import timeline_seconds
    return timeline_seconds(drawing, options)


def frame_count(seconds, fps):
    return max(2, round(seconds * fps))          # same rule as engine.export_frames


def thumbnail(drawing, options, width=192):
    """Small picture of the finished scene (before any erase)."""
    from frame_render import compose_frame
    opts = {k: v for k, v in options.items() if k not in ('fps', 'audio', 'workers')}
    ratio = opts['height'] / opts['width']
    opts.update(width=width, height=max(2, round(width * ratio)), erase=None, layers='all')
    opts['hand_scale'] = opts.get('hand_scale', .75) / max(.01, opts.get('artwork_scale', 1.))
    return compose_frame(drawing, 1., opts)


# ------------------------------------------------------------ whole video

def apply_glide(options, scene):
    """exp.163 (the user): an element's own time for the hand to go from its corner to the
    drawing and back (its bar on the Hand row); none: the Glide of the Hand panel."""
    glide = scene.get('glide') if scene else None
    if glide and options.get('hand_travel'):
        a, b = (float(v or 0) for v in glide[:2])
        base = options['hand_travel']
        options['hand_travel'] = a or base
        options['hand_travel_out'] = b or base
        if len(glide) > 3:                          # exp.164: how it moves
            options['hand_glide_style_in'] = glide[2] or 'Smooth'
            options['hand_glide_style_out'] = glide[3] or 'Smooth'
        if len(glide) > 5:                          # exp.214: which way it turns
            options['hand_glide_bend_in'] = glide[4] or 'Auto'
            options['hand_glide_bend_out'] = glide[5] or 'Auto'
    path = scene.get('glide_path') if scene else None
    if path and options.get('hand_travel'):           # exp.217: keyframes of its own path
        if path.get('in'): options['hand_glide_path_in'] = tuple(tuple(k) for k in path['in'])
        if path.get('out'): options['hand_glide_path_out'] = tuple(tuple(k) for k in path['out'])
    cut = scene.get('_motion_cut') if scene and options.get('hand_travel') and not scene.get('hand_link') else None
    if scene and scene.get('hand_flow') in ('exact', 'near') and options.get('hand_travel') and cut is None:
        options['hand_flow'] = scene['hand_flow']     # exp.218: back by the corner without stopping
    if scene and scene.get('hand_link') and options.get('hand_travel'):
        options['hand_link_out'] = True             # exp.210: on to the next hand, no way back
    elif cut is not None:
        # exp.46 (the user: a Hand motion overrules what is under it): a Hand motion starts during
        # the way back: the hand stays where the drawing finished and the motion takes it from
        # there (element seconds / whole-video seconds); it wins over a Free ending
        options['_hand_cut'] = float(cut)
        options['_hand_cut_at'] = float(scene.get('_motion_cut_at') or 0.)
    elif scene and scene.get('hand_flow') == 'free' and scene.get('hand_end') and options.get('hand_travel'):
        # exp.38 (the user): Free ending: the way back ends where it was put; it waits there and
        # the next hand starts there
        options['_free_end'] = (float(scene['hand_end'][0]), float(scene['hand_end'][1]))
    if scene and scene.get('hand_start') and options.get('hand_travel'):
        # exp.40 (the user): where a hand coming from outside the picture starts (shares of the screen)
        options['_free_start'] = (float(scene['hand_start'][0]), float(scene['hand_start'][1]))
        if scene.get('hand_begin') == 'free':
            options['_free_begin'] = True       # exp.44: Free beginning: its own start, inside the picture too
    return options


def hand_links(items, elements, frames, hidden=()):
    """exp.210 (the user): {j: k}: element j's hand comes from where element k's linked hand
    finished: the next element (in time) whose hand travels, on the same page.
    items: the layout's items; elements: [{'drawing', 'options'}]."""
    from frame_render import hand_window
    moving = [it for it in sorted(items, key=lambda it: (it.start, it.k))
              if it.k not in hidden and elements[it.k]['options'].get('hand_travel')
              and hand_window(elements[it.k]['drawing'], elements[it.k]['options']) is not None]
    out = {}
    for i, it in enumerate(moving):
        o = elements[it.k]['options']
        if not (o.get('hand_link_out') or o.get('_free_end') or o.get('_hand_cut') is not None):  # exp.38/46
            continue
        nxt = next((o for o in moving[i + 1:] if o.start >= it.start), None)
        if nxt is not None and tuple(frames[nxt.k]) == tuple(frames[it.k]):
            out[nxt.k] = it.k
    return out


def hand_handover(items, elements, hidden=()):
    """exp.212: each element's hand comes in from the hand that was waiting before it (the
    element before it in time with a travelling hand): its size (_prev_artwork_scale)."""
    from frame_render import hand_window
    moving = [it for it in sorted(items, key=lambda it: (it.start, it.k))
              if it.k not in hidden and elements[it.k]['options'].get('hand_travel')
              and hand_window(elements[it.k]['drawing'], elements[it.k]['options']) is not None]
    for before, it in zip(moving, moving[1:]):
        o = elements[before.k]['options']
        # exp.214: the waiting hand as it is drawn (its size is hand_scale x artwork_scale;
        # exp.212 compared only the second and the hand came in too big)
        elements[it.k]['options']['_prev_rest'] = dict(
            hand_scale=float(o.get('hand_scale', .18)), artwork_scale=float(o.get('artwork_scale', 1.) or 1.),
            anchor=tuple(o.get('anchor', (.1, .1))))


def export_hand_starts(scenes, lay, settings):
    """exp.236: (start, way in seconds) of the elements' hands (as app.hand_starts)."""
    def own(k, key, fallback):
        # exp.72: each element's own resting hand (its stored settings), else the video's
        state = scenes[k].get('state') or {}
        return (state.get('settings') or {}).get(key, (settings or {}).get(key, fallback))
    if not any(own(it.k, 'hand_rest', False) for it in lay.items):
        return ()
    out = list(camera_changes(scenes, lay))                     # exp.64
    for it in lay.items:
        s = scenes[it.k]
        if s.get('hand_off') or s.get('art_off') or s.get('hidden') or not own(it.k, 'hand_rest', False):
            continue
        default = float(own(it.k, 'hand_rest_travel', 1.5) or 1.5)
        glide = s.get('glide') or ()
        lead = float(glide[0]) if glide and float(glide[0] or 0) > 0 else default
        out.append((round(it.start, 4), round(lead, 4)))
    return tuple(out)


def camera_changes(scenes, lay, hidden=()):
    """exp.64 (the user: a new camera position has its own corner): (start, seconds, 'camera')
    for each element with no hand of its own (a camera step, or its hand off) that the camera
    moves to: a hand parked by a Hand motion glides back to its corner during that move."""
    moves = {m.k + 1: m for m in getattr(lay, 'moves', ()) or ()}
    out = []
    for it in lay.items:
        s = scenes[it.k]
        if it.k in hidden or s.get('hidden') or not (s.get('camera_step') or s.get('hand_off') or s.get('art_off')):
            continue
        m = moves.get(it.k)
        if m is not None and m.length > .05:
            out.append((round(m.start, 4), round(m.length, 4), 'camera'))
        elif s.get('camera_step'):
            out.append((round(it.start, 4), .6, 'camera'))     # no move: a short glide as it starts
    return out


def flow_hands(items, elements, frames, hidden=()):
    """exp.218 (the user): an element whose hand goes back to its corner 'without stopping'
    (hand_flow 'exact' / 'near'): when the next hand starts the moment it is back in its
    corner (on the same page), the two ways are one movement by the corner. Otherwise
    nothing changes (it goes back and waits as always)."""
    from frame_render import first_tip, hand_window, last_tip, travel_plan
    moving = [it for it in sorted(items, key=lambda it: (it.start, it.k))
              if it.k not in hidden and elements[it.k]['options'].get('hand_travel')
              and hand_window(elements[it.k]['drawing'], elements[it.k]['options']) is not None]
    for it, nxt in zip(moving, moving[1:]):
        o = elements[it.k]['options']
        mode = o.get('hand_flow')
        if mode not in ('exact', 'near') or o.get('hand_link_out') or o.get('_free_end') \
                or tuple(frames[nxt.k]) != tuple(frames[it.k]):
            continue
        back = hand_window(elements[it.k]['drawing'], o)[0]
        if abs(nxt.start - (it.start + back)) > .05:
            continue                                  # a gap (or overlap): as always
        plan_a = travel_plan(elements[it.k]['drawing'], o)
        n = elements[nxt.k]['options']
        plan_b = travel_plan(elements[nxt.k]['drawing'], n)
        from frame_render import phase_tip
        # exp.221: the points where the pen leaves / reaches, as the video draws them
        a_tip = phase_tip(elements[it.k]['drawing'], o, 'out')
        b_tip = phase_tip(elements[nxt.k]['drawing'], n, 'in')
        if plan_a is None or plan_b is None or a_tip is None or b_tip is None or plan_a[2] <= 0:
            continue
        tail, lead = float(plan_a[2]), float(plan_b[0])
        shared = dict(a=a_tip, b=b_tip, tail=tail, lead=lead, mode=mode, hand_scale=float(o.get('hand_scale', .18)))
        o['_flow_next'] = dict(shared,
                               way=(n.get('hand_glide_style_in') or 'Smooth', n.get('hand_glide_bend_in') or 'Auto',
                                    n.get('hand_glide_path_in') or None))
        n['_flow_prev'] = dict(shared,
                               way=(o.get('hand_glide_style_out') or 'Smooth', o.get('hand_glide_bend_out') or 'Auto',
                                    o.get('hand_glide_path_out') or None))


def link_hands(items, elements, frames, hidden=()):
    """Put on each linked element's options where its hand comes from (_from_tip)."""
    from frame_render import last_tip
    for j, k in hand_links(items, elements, frames, hidden).items():
        free = elements[k]['options'].get('_free_end')               # exp.38: where it was put
        tip = tuple(free) if free is not None else last_tip(elements[k]['drawing'], elements[k]['options'])
        if tip is not None:
            elements[j]['options']['_from_tip'] = tip


def plan(scenes, hand=None, overrides=None):
    """Prepared scenes: [{drawing, options, seconds, transition, transition_seconds, move_seconds, frame}].

    Every scene gets its frame on the board (board.py). A scene whose frame shows
    pictures drawn before it is drawn over them, without its own background."""
    import board
    out = []
    for i, scene in enumerate(scenes):
        drawing, options, settings = job_from_state(scene['state'], hand, overrides)
        apply_glide(options, scene)                # exp.163: its own way to the drawing and back
        last = i == len(scenes) - 1
        kind = scene.get('transition', DEFAULT_TRANSITION)
        move = float(scene.get('transition_seconds', DEFAULT_TRANSITION_SECONDS))
        out.append(dict(drawing=drawing, options=options, settings=settings,
                        seconds=seconds_of(drawing, options), transition=kind, move_seconds=move,
                        transition_seconds=transition_seconds(kind, move, last)))
    aspect = out[0]['options']['height'] / out[0]['options']['width'] if out else 9 / 16
    for p, frame in zip(out, board.frames(scenes, aspect)):
        p['frame'] = frame
    all_frames = [p['frame'] for p in out]
    for k, p in enumerate(out):
        if board.has_base(all_frames, k, aspect):
            p['options'] = dict(p['options'], background=False)
    return out


def _read_wav(path):
    with wave.open(str(path)) as f:
        data = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
    return data


def _fit(audio, samples):
    if len(audio) >= samples:
        return audio[:samples]
    return np.vstack([audio, np.zeros((samples - len(audio), audio.shape[1]), np.int16)])


def on_tracks(scenes):
    """True when an element has its own start or a track above Track 1 (timeline_model), or
    its own camera view (exp.200)."""
    import board
    if board.has_views(scenes):
        return True
    return any(s.get('start') is not None or (s.get('track') or 0) or s.get('hidden') or s.get('muted')
               or s.get('art_off') or s.get('hand_off') for s in scenes)


def with_holds(titles, move_starts, total, page_at=None):
    """exp.123: texts with no way out stay to the end of the video, on their page (like the
    drawings): page_at(seconds) gives the page the camera shows when the text starts."""
    import overlays
    out = []
    for o in titles or ():
        end = overlays.end_of(o)
        extra = {'_until': max(end, total)}
        if page_at is not None:
            extra['_page'] = page_at(float(o.get('start', 0)))
        out.append(dict(o, **extra))
    return out


def paint_titles(folder, fps, titles, world=None, views=None):
    """exp.116: the video's texts / pictures on top, drawn over the finished PNG frames
    (in seconds of the whole video). exp.123: on their page, where the camera's view of the
    frame (views[i]) has it."""
    if not titles:
        return
    import overlays
    import timeline_render
    from PySide6.QtGui import QImage
    from frame_writer import FrameWriter
    writer = FrameWriter()
    try:
        _paint_titles(folder, fps, titles, world, views, writer)
    finally:
        writer.close()


def _paint_titles(folder, fps, titles, world, views, writer):
    import overlays
    import timeline_render
    from PySide6.QtGui import QImage
    for path in sorted(Path(folder).glob('frame_*.png')):
        i = int(path.stem.split('_')[-1])
        t = i / float(fps)
        if not any(overlays.on_screen(o, t) for o in titles):          # exp.29: a sticker's hand too
            continue
        image = QImage(str(path)).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        view = views[i] if views is not None and i < len(views) else None
        if world is not None and view is not None:
            image = timeline_render.paint_texts(image, titles, t, world.frames, world.place, view)
        else:
            overlays.paint(image, titles, t)
        writer.write(image, path)


def _resting_options(lay, elements, seconds, hidden=()):
    """exp.143: the options to draw the waiting hand with at `seconds` of a video on tracks
    (None while an element's own hand draws or travels, or when it does not wait)."""
    from frame_render import hand_window, rest_out
    chosen = None
    chosen_drawing = None
    chosen_k = None
    others = []
    for it in lay.items:
        if it.k in hidden:
            continue
        e = elements[it.k]
        window = hand_window(e['drawing'], e['options']) if e['options'].get('hand_travel') else None
        if window is None:
            # exp.153: another hand (carrying a picture in): the waiting hand slides out of
            # the picture and back (exp.152 made it vanish and pop back).
            others.append((e['drawing'], e['options'], it.start))
            continue
        if chosen is None or it.start <= seconds:
            chosen = e['options']
            chosen_drawing = e['drawing']
            chosen_k = it.k
            finished = seconds >= it.start + window[0] - 1e-6   # exp.228: its hand has been and gone
        if it.start - 1e-6 <= seconds < it.start + window[0] - 1e-6:
            return None
    if chosen is not None:
        out = rest_out(others, seconds)
        if out >= 1.:
            return None
        if out > 0:
            chosen = dict(chosen, _rest_out=out)
        if not finished:
            # exp.228: before its hand came, it waits in its corner (not where that hand will finish)
            chosen = {k: v for k, v in chosen.items() if k not in ('_flow_next',)}
        elif chosen.get('_flow_next'):
            chosen = dict(chosen, _rest_k=chosen_k)             # exp.225: whose page its way is on
        if finished and (chosen.get('hand_link_out') or chosen.get('_free_end') or chosen.get('_hand_cut') is not None) \
                and chosen_drawing is not None:                                             # exp.46
            from frame_render import last_tip
            tip = (tuple(chosen['_free_end']) if chosen.get('_free_end') is not None     # exp.38: where it was put
                   else last_tip(chosen_drawing, chosen))       # exp.210: waits where it finished
            if tip is not None:
                chosen = dict(chosen, _wait_tip=tip, _wait_k=chosen_k)
    return chosen


def _timeline_frames(scenes, settings, hand=None, titles=None, cameras=None, span=None, piece=None, canvas=1.):
    """HENRY II (export on several cores): everything export_timeline needs to draw frame n,
    worked out from the project alone, so a worker process can make the same frames.
    Returns an object with draw(n) (the picture of frame n of the export) and the numbers."""
    import board
    import timeline_render
    from export_job import encode_outputs, formats_from_settings
    from frame_render import camera_for
    from sound import RATE, soundtrack, write_wav
    from timeline_model import layout, state_at
    overrides = {k: settings[k] for k in GLOBAL_SETTINGS if k in settings}
    prepared = plan(scenes, hand, overrides)
    fps = int(prepared[0]['options']['fps'])
    width, height = prepared[0]['options']['width'], prepared[0]['options']['height']
    aspect = height / width
    views = board.views(scenes, [p['frame'] for p in prepared])            # exp.200: Set camera
    world = board.World([dict(drawing=p['drawing'], options=p['options'], frame=p['frame'], key=('scene', k),
                              view=views[k]) for k, p in enumerate(prepared)], aspect)
    lay = layout([p['seconds'] for p in prepared], [p['transition_seconds'] for p in prepared],
                 [s.get('start') for s in scenes], [s.get('track') or 0 for s in scenes],
                 video_end=(settings or {}).get('video_end'))          # exp.230
    elements = []
    for p in prepared:
        options = {k: v for k, v in p['options'].items() if k not in ('audio', 'fps', 'workers')}
        if piece is not None:
            options.update(layers='all', _canvas=canvas)
        # compose_frame takes the hand size relative to the scaled artwork (like the preview).
        options['hand_scale'] = float(options.get('hand_scale', .18)) / max(.25, float(options.get('artwork_scale', 1.)))
        zoom = float(options.get('camera_zoom', 1.) or 1.)
        camera = camera_for(p['drawing'], options, zoom) if zoom > 1.0001 or options.get('cam_plan') else None
        if cameras:                                     # exp.119: the Camera track
            import camera_clips
            item = lay.items[len(elements)]
            camera = camera_clips.wrap(camera, item.start, cameras, [(m.start, m.end) for m in lay.moves],
                                       item.length)
        import camera_clips, eraser_clips, timeline_render
        uids = [s.get('uid') for s in scenes]
        import stickers as _stickers
        away = list(cameras or ()) + _stickers.park_clips(titles) + eraser_clips.hand_leaves(    # exp.44
            titles, [dict(uid=u) for u in uids], [q['frame'] for q in prepared],
            lambda sec: timeline_render.page_of(lay, sec))          # exp.186: the hand makes way
        hand_sig = camera_clips.hand_signature(away, export_hand_starts(scenes, lay, settings))   # exp.147/236
        if hand_sig:
            options.update(hand_away=hand_sig, hand_video_start=lay.items[len(elements)].start)
        own = scenes[len(elements)]
        if own.get('art_off'): options['art_off'] = True        # exp.208/209: E (picture off, hand on)
        if cameras and any(c.get('hand_fixed') for c in cameras):
            options['_fixed_hand_clips'] = tuple(dict(c) for c in cameras if c.get('hand_fixed'))   # exp.222
        if own.get('hand_off'): options['hand_off'] = True      # E on its Hand bar
        elements.append(dict(drawing=p['drawing'], options=options, camera=camera, uid=uids[len(elements)],
                             transition=p['transition'], move_seconds=p['move_seconds']))
    link_hands(lay.items, elements, [p['frame'] for p in prepared],
               {k for k, s in enumerate(scenes) if s.get('hidden')})       # exp.210: linked hands
    hand_handover(lay.items, elements, {k for k, s in enumerate(scenes) if s.get('hidden')})   # exp.212
    flow_hands(lay.items, elements, [p['frame'] for p in prepared],
               {k for k, s in enumerate(scenes) if s.get('hidden')})       # exp.218
    first, last = 0, max(1, round(lay.total * fps))
    if span is not None:
        first = max(0, min(last - 1, round(float(span[0]) * fps)))
        last = max(first + 1, min(last, round(float(span[1]) * fps)))
    total = last - first
    titles = with_holds(titles, [m.start for m in lay.moves], lay.total,
                        page_at=lambda sec: timeline_render.page_of(lay, sec))
    hidden = {k for k, s in enumerate(scenes) if s.get('hidden')}       # their track is hidden
    from dataclasses import replace
    def state_of(sec):
        state = state_at(lay, sec)
        if hidden:
            active = [(k, f) for k, f in state.active if k not in hidden]
            state = replace(state, active=active, finished=[k for k in state.finished if k not in hidden],
                            top=active[-1][0] if active else -1)
        return state

    def resting(sec, state, scale=1.):
        """(options, place) of the hand waiting in its corner at `sec` (exp.143), or None."""
        rest = _resting_options(lay, elements, sec, hidden)
        if rest is None:
            return None
        place = timeline_render.page_place(world, lay, state, elements, width, height, scale)   # exp.161: on the page
        if rest.get('_flow_next') and not rest.get('hand_link_out'):
            # exp.225: between two hands that flow into each other: where the way back ended
            from frame_render import flow_rest_spot
            spot = flow_rest_spot(dict(rest, _hand_view=timeline_render.hand_camera_zoom(
                world, lay, state, elements, [c for c in cameras or () if c.get('hand_fixed')], sec) / scale),
                width, height, timeline_render.element_place(world, lay, state, elements,
                                                             rest.get('_rest_k', 0), width, height, scale),
                place, sec)
            if spot is not None and place is not None:
                rest = dict(rest, _wait_tip=((spot[0] - place[0]) / max(1., place[2]),
                                             (spot[1] - place[1]) / max(1., place[3])), _spot_place=place)
        parks = __import__('stickers').park_clips(titles)                          # exp.44
        if parks or any(c.get('kind') == camera_clips.MOVE for c in cameras or ()):
            rest = dict(rest, _hand_moves=camera_clips.hand_moves(
                list(cameras or ()) + parks, export_hand_starts(scenes, lay, settings)))   # exp.224/236
        rest = dict(rest, _hand_view=timeline_render.hand_camera_zoom(               # exp.223
            world, lay, state, elements, [c for c in cameras or () if c.get('hand_fixed')], sec) / scale)
        for weight, start in camera_clips.fixed_hand_weight(cameras or (), sec):     # exp.222
            place = camera_clips.blend_place(place, timeline_render.page_place(
                world, lay, state_at(lay, start), elements, width, height, scale), weight)
        if rest.get('_wait_k') is not None:      # exp.216: a linked hand waits on its page
            rest = dict(rest, _spot_place=timeline_render.element_place(
                world, lay, state, elements, rest['_wait_k'], width, height, scale))
        import stickers
        rest = dict(rest, _sticker_busy=stickers.busy_spans(titles))          # exp.29
        return rest, place

    seen_at = {}

    def seen_when(sec):
        """The owner: whether the waiting hand is on the screen when a camera move begins."""
        if sec not in seen_at:
            from PySide6.QtGui import QImage
            from frame_render import paint_rest_hand, hand_seen
            found = resting(sec, state_of(sec))
            blank = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            blank.fill(0)
            seen_at[sec] = found is not None and hand_seen(paint_rest_hand(blank, found[0], sec, found[1]))
        return seen_at[sec]

    still = [None, None]                    # SPEC-002: a finished picture the camera rests on: drawn once

    def draw(n):
        i = first + n                       # the moment of the video (frames are numbered from 0)
        state = state_of(i / fps)
        if piece is None:
            image = timeline_render.compose(world, lay, state, elements, width, height, titles=titles, seconds=i / fps)
        else:
            key = timeline_render.still_key(world, lay, state, elements, piece, titles, i / fps)
            if key is None or key != still[1]:
                still[0] = timeline_render.compose_piece(world, lay, state, elements, width, height, canvas, piece,
                                                         titles=titles, seconds=i / fps)
            image, still[1] = still[0], key
        found = resting(i / fps, state, scale=canvas) if piece in (None, 'hand') else None
        if found is not None:                     # exp.143: the hand waiting in its corner
            from frame_render import paint_rest_hand
            rest, place = found
            move = next((m for m in lay.moves if m.start < i / fps < m.end), None)
            if move is not None:          # the owner: not seen when a camera move begins: not seen during it
                rest = dict(rest, _camera_move=(move.start, move.end, seen_when(move.start)))
            image = paint_rest_hand(image, rest, i / fps, place)
        return image

    from types import SimpleNamespace
    return SimpleNamespace(draw=draw, total=total, first=first, fps=fps, width=width, height=height,
                           prepared=prepared, lay=lay, hidden=hidden)


def export_timeline(scenes, folder, settings, hand=None, progress=lambda i, n: None, interrupted=lambda: False,
                    titles=None, cameras=None, span=None, piece=None, canvas=1., sound=True):
    """The whole video when elements are on tracks: every frame is one moment of the
    timeline (timeline_render.compose), at the export size. The sounds of each element
    start with it; voiceovers too. `span` (start, end) in seconds: only that part of the
    video (exp.25: Export selected clip / range, like Filmora); it starts at its frame 0.
    piece, canvas (SPEC-002, separate_export.py): only this part (timeline_render._page), on a
    picture of the video's size that shows `canvas` times more than the video; sound: with the sounds."""
    import parallel_export
    from export_job import encode_outputs, formats_from_settings
    from sound import RATE, soundtrack, write_wav
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    tl = _timeline_frames(scenes, settings, hand, titles, cameras, span, piece, canvas)
    total, first, fps, width, height = tl.total, tl.first, tl.fps, tl.width, tl.height
    prepared, lay, hidden = tl.prepared, tl.lay, tl.hidden
    from frame_writer import FrameWriter
    import applog
    import time as _time
    began = _time.perf_counter()
    formats = formats_from_settings(settings)
    import stream_encode
    stream = stream_encode.WebmStream.start(folder, fps, width, height, formats['webm_quality']) \
        if stream_encode.wanted(formats) else None          # exp.26: the WebM made meanwhile
    pngs = stream is None or formats['keep_png'] or formats['mov'] or formats['mp4']
    writer = FrameWriter(stream=stream, png=pngs)  # exp.125: PNGs saved on other threads
    try:
        # HENRY II (the owner: faster export, the same video): frames drawn by worker processes
        # (as many as the free memory allows) and written here in order; one core otherwise.
        done = parallel_export.timeline_parallel(
            dict(scenes=scenes, settings=settings, hand=hand, titles=titles, cameras=cameras, span=span,
                 piece=piece, canvas=canvas), total, width, height,
            lambda n, data: writer.write_rgba(data, width, height, folder / f'frame_{n:06d}.png'),
            progress, interrupted)
        for n in range(done, total):
            writer.write(tl.draw(n), folder / f'frame_{n:06d}.png')
            progress(n + 1, total)
            if interrupted():
                raise InterruptedError('Export cancelled; partial frames remain in the export folder.')
    except BaseException:
        if stream is not None:
            stream.cancel()
        raise
    finally:
        writer.close()
    applog.info('Export: %d frames (%d x %d, %d fps) drawn and saved in %.1f s%s', total, width, height, fps,
                _time.perf_counter() - began, ' (WebM encoded meanwhile)' if stream is not None else '')
    seconds = total / fps
    begin = first / fps
    (folder / 'sequence.json').write_text(json.dumps(dict(
        width=width, height=height, fps=fps, frames=total, duration=seconds,
        **(dict(from_seconds=round(begin, 3)) if first else {}),
        scenes=[dict(first_frame=round(it.start * fps) - first, frames=round(it.length * fps), track=it.track,
                     board_frame=dict(zip(('cx', 'cy', 'w'), prepared[it.k]['frame'])))
                for it in lay.items]), indent=2))
    effects = formats['sound_volume']
    audio = None
    if sound and (effects is not None or any(p['options'].get('audio') for p in prepared)):
        progress(0, 0)
        track = np.zeros((round(seconds * RATE) + 1, 2), np.int32)
        if effects is not None:
            for it in lay.items:
                if scenes[it.k].get('muted') or it.k in hidden:
                    continue                           # its track is muted (or hidden)
                opts = dict(prepared[it.k]['options']); opts.pop('audio', None)
                path = soundtrack(prepared[it.k]['drawing'], opts, folder / f'_sound_{it.k}.wav', effects)
                part = _read_wav(path).astype(np.int32); path.unlink()
                at = round((it.start - begin) * RATE)
                if at < 0:                             # it began before the exported part
                    part, at = part[-at:], 0
                part = part[:max(0, len(track) - at)]
                track[at:at + len(part)] += part
        audio = write_wav(folder / 'soundtrack.wav', np.clip(track, -32768, 32767).astype(np.int16))
        voices = [(it, prepared[it.k]['options']['audio']) for it in lay.items if prepared[it.k]['options'].get('audio')]
        if voices:
            from audio_track import mix
            for n, (it, voice) in enumerate(voices):
                target = folder / (f'_mix_{n}.wav' if n < len(voices) - 1 else 'soundtrack_mixed.wav')
                mixed = mix(audio, voice['path'], voice['volume'], it.start + voice['offset'] - begin, seconds, target)
                if audio.name.startswith('_mix_'):
                    audio.unlink()
                audio = mixed
    made = ()
    if stream is not None:                     # exp.26: only the sound is left to add
        progress(0, 0)
        made = (stream.finish(audio),)
        formats = dict(formats, webm=False)
    return encode_outputs(folder, fps, audio=audio, progress=progress, interrupted=interrupted, made=made,
                          **formats)


def export_scenes(scenes, folder, settings, hand=None, progress=lambda i, n: None, interrupted=lambda: False,
                  titles=None, cameras=None, span=None):
    """Render all scenes into one PNG sequence + videos. `settings`: the editor's settings
    (its output settings are used for every scene). Returns a summary text."""
    import rest_hands
    if span is not None or on_tracks(scenes) or (settings or {}).get('video_end') or \
            any(rest_hands.is_rest_hand(o) for o in titles or ()):   # exp.230: a longer video too; exp.68: in its layer
        return export_timeline(scenes, folder, settings, hand, progress, interrupted, titles, cameras, span)
    from engine import export_frames
    from export_job import encode_outputs, formats_from_settings
    from sound import RATE, soundtrack, write_wav
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    overrides = {k: settings[k] for k in GLOBAL_SETTINGS if k in settings}
    prepared = plan(scenes, hand, overrides)
    import board
    from PySide6.QtGui import QImage
    from frame_render import camera_for
    fps = int(prepared[0]['options']['fps'])
    width, height = prepared[0]['options']['width'], prepared[0]['options']['height']
    aspect = height / width
    all_frames = [p['frame'] for p in prepared]
    layers = prepared[0]['options'].get('layers', 'all')
    world = board.World([dict(drawing=p['drawing'], options=p['options'], frame=p['frame'], key=('scene', k))
                         for k, p in enumerate(prepared)], aspect)
    counts = [frame_count(p['seconds'], fps) for p in prepared]
    joins = [round(p['transition_seconds'] * fps) for p in prepared]
    if cameras:
        # exp.119: the Camera track: every element's frames (and the moves) with the clips.
        import camera_clips
        starts, moves, at = [], [], 0
        for c, j in zip(counts, joins):
            starts.append(at / fps); at += c
            moves.append((at / fps, (at + j) / fps)); at += j
        sig = camera_clips.signature(cameras)
        hand_sig = camera_clips.hand_signature(cameras)          # exp.147: the Hand row
        for k, p in enumerate(prepared):
            p['options'] = dict(p['options'], video_camera=(starts[k], sig, tuple(moves)))
            if hand_sig:
                p['options'].update(hand_away=hand_sig, hand_video_start=starts[k])
    total = sum(counts) + sum(joins)
    done = 0
    index = 0
    ranges = []
    finished_at = {}                     # exp.16: when each element's drawing finished (seconds)
    work = folder / '_scenes'
    work.mkdir()

    cameras = {}
    views, pages = [], []                # exp.123: per frame: the camera's view, the page shown

    def scene_camera(j):
        """Element j's own camera (exp.115: the moves start and land on it)."""
        if not 0 <= j < len(prepared):
            return None
        if j not in cameras:
            o = prepared[j]['options']
            cameras[j] = camera_for(prepared[j]['drawing'], o, float(o.get('camera_zoom', 1.)))
        return cameras[j]

    from frame_writer import FrameWriter
    writer = FrameWriter()                       # exp.125: PNGs saved on other threads

    def write(image):
        nonlocal index, done
        writer.write(image, folder / f'frame_{index:06d}.png')
        index += 1; done += 1
        progress(done, total)
    try:
        for k, scene in enumerate(prepared):
            options = dict(scene['options'])
            options.pop('audio', None)
            base = done

            def tick(i, n, base=base):
                progress(base + i, total)
                return not interrupted()
            part = work / f'scene_{k + 1}'
            first = index                        # exp.16: its first frame (Loop clocks)
            looping = any(p['options'].get('loop') for p in prepared[:k + 1])
            export_frames(scene['drawing'], part, callback=tick, **options)
            frames = sorted(part.glob('frame_*.png'))
            done = base + len(frames)
            if layers != 'hand' and board.has_base(all_frames, k, aspect):
                # Pictures drawn before this scene can be seen in its frame: draw over them
                # (following this scene's camera, if it follows the hand).
                camera = camera_for(scene['drawing'], options, float(options.get('camera_zoom', 1.)))
                still = None
                for i, frame in enumerate(frames):
                    clock = ((first + i) / fps, finished_at) if looping else None
                    if camera is None:
                        if still is None or clock is not None:
                            still = world.view(all_frames[k], width, height, upto=k, clock=clock)
                        under = still
                    else:
                        view = board.sub_view(all_frames[k], *camera.at(i / max(1, len(frames) - 1)), aspect)
                        under = world.view(view, width, height, upto=k, clock=clock)
                    # Export uses the exact same separation as whole-video
                    # preview: artwork gets this scene's blend and opacity,
                    # the moving hand remains opaque and normally colored.
                    from artwork_compositor import composite_element
                    if layers=='all' and (
                            options.get('blend_mode','Normal')!='Normal' or
                            options.get('artwork_opacity',100)!=100):
                        display_opts=dict(options)
                        display_opts['hand_scale']=float(display_opts.get('hand_scale',.75)) / max(
                            .25,float(display_opts.get('artwork_scale',1)))
                        display_opts['width'],display_opts['height']=width,height
                        output=composite_element(under,scene['drawing'],
                            i/max(1,len(frames)-1),display_opts,camera)
                        from frame_render import resting, paint_rest_hand
                        if display_opts.get('hand_travel') and resting(scene['drawing'],display_opts,i/max(1,len(frames)-1)):
                            output=paint_rest_hand(output,display_opts)      # exp.143
                    else:
                        output=stack(under,QImage(str(frame)),
                            options.get('blend_mode','Normal'),
                            options.get('artwork_opacity',100))
                    writer.write(output, frame)
            writer.flush()                       # the files are renamed next
            start = index
            camera = scene_camera(k)
            for i, frame in enumerate(frames):
                frame.replace(folder / f'frame_{index:06d}.png')
                index += 1
                # exp.123: what the camera shows in this frame (texts are drawn on their page).
                views.append(board.sub_view(all_frames[k], *camera.at(i / max(1, len(frames) - 1)), aspect)
                             if camera is not None else all_frames[k])
                pages.append(k)
            ranges.append((start, index))
            finished_at[k] = index / fps                 # exp.16: its drawing is done (Loop)
            # The move after this scene: the camera flies over the board to the next frame
            # (or, after the last scene, out to the whole board).
            n = joins[k]
            kind = scene['transition']
            last = k == len(prepared) - 1
            screens = None
            for j in range(n):
                t = (j + 1) / n if last else (j + 1) / (n + 1)
                view = None
                clock = (index / fps, finished_at) if looping else None
                if layers == 'hand':
                    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied); image.fill(0)
                elif kind in board.SCREEN_KINDS and not last:
                    if screens is None or clock is not None:
                        screens = (world.view(all_frames[k], width, height, upto=k + 1, clock=clock),
                                   world.view(all_frames[k + 1], width, height, upto=k + 1, clock=clock))
                    image = transition_frame(screens[0], screens[1], kind, t)
                else:
                    view = board.join_view(all_frames, k, kind, t, aspect, scene['move_seconds'],
                                           leaving=scene_camera(k), arriving=scene_camera(k + 1))
                    image = world.view(view, width, height, upto=k + 1, clock=clock)
                if options.get('hand_travel') and layers != 'art':
                    # exp.143: the hand waits in its corner while the camera moves.
                    from frame_render import paint_rest_hand
                    image = paint_rest_hand(image, dict(options, width=width, height=height,
                        hand_scale=float(options.get('hand_scale', .75)) / max(.25, float(options.get('artwork_scale', 1.)))),
                        index / fps)
                if kind in board.SCREEN_KINDS and not last:
                    views.append(None)
                else:
                    views.append(view)
                pages.append(min(k + 1, len(prepared) - 1))
                write(image)
            if interrupted():
                raise InterruptedError('Export cancelled; partial frames remain in the export folder.')
    finally:
        try:
            writer.close()
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if titles:
        starts, at = [], 0
        for c, j in zip(counts, joins):
            at += c
            if j: starts.append(at / fps)
            at += j
        titles = with_holds(titles, starts, index / fps,
                            page_at=lambda sec: pages[min(len(pages) - 1, max(0, round(sec * fps)))] if pages else 0)
    paint_titles(folder, fps, titles, world, views)
    seconds = index / fps
    (folder / 'sequence.json').write_text(json.dumps(dict(
        width=prepared[0]['options']['width'], height=prepared[0]['options']['height'], fps=fps,
        frames=index, duration=seconds,
        scenes=[dict(first_frame=a, frames=b - a,
                     transition_after=p['transition'] if k < len(prepared) - 1 or joins[k] else None,
                     board_frame=dict(zip(('cx', 'cy', 'w'), p['frame'])))
                for k, ((a, b), p) in enumerate(zip(ranges, prepared))]), indent=2))
    # Sound: every scene's pencil/brush/eraser sounds in place, silence during
    # transitions; each scene's voiceover starts with its scene.
    formats = formats_from_settings(settings)
    effects = formats['sound_volume']             # None: pencil sounds off
    audio = None
    if effects is not None or any(p['options'].get('audio') for p in prepared):
        progress(0, 0)
        parts = []
        for k, scene in enumerate(prepared):
            frames = ranges[k][1] - ranges[k][0]
            gap = joins[k - 1] if k else 0
            if gap:
                parts.append(np.zeros((round(gap / fps * RATE), 2), np.int16))
            samples = round(frames / fps * RATE)
            if effects is not None:
                opts = dict(scene['options']); opts.pop('audio', None)
                path = soundtrack(scene['drawing'], opts, folder / f'_sound_{k}.wav', effects)
                parts.append(_fit(_read_wav(path), samples))
                path.unlink()
            else:
                parts.append(np.zeros((samples, 2), np.int16))
        if joins[-1]:                              # the zoom out to the whole board at the end
            parts.append(np.zeros((round(joins[-1] / fps * RATE), 2), np.int16))
        track = np.vstack(parts)
        voices = [(k, p['options']['audio']) for k, p in enumerate(prepared) if p['options'].get('audio')]
        audio = write_wav(folder / ('pencil_sounds.wav' if voices else 'soundtrack.wav'), track)
        if voices:
            from audio_track import mix
            for n, (k, voice) in enumerate(voices):
                start = ranges[k][0] / fps
                target = folder / ('soundtrack.wav' if n == len(voices) - 1 else f'_mix_{n}.wav')
                mixed = mix(audio, voice['path'], voice['volume'], start + voice['offset'], seconds, target)
                if audio.name.startswith('_mix_'):
                    audio.unlink()
                audio = mixed
    return encode_outputs(folder, fps, audio=audio, progress=progress, interrupted=interrupted, **formats)


# ------------------------------------------------------------ preview timing

def locate(lengths, joins, seconds):
    """Where `seconds` falls: ('scene', k, fraction) or ('join', k, t) between k and k+1."""
    t = 0.
    for k, length in enumerate(lengths):
        if seconds <= t + length or k == len(lengths) - 1:
            return 'scene', k, max(0., min(1., (seconds - t) / max(1e-9, length)))
        t += length
        gap = joins[k]
        if gap > 0 and seconds < t + gap:
            return 'join', k, (seconds - t) / gap
        t += gap
    return 'scene', len(lengths) - 1, 1.


# ------------------------------------------------------------ project files

def scenes_from_project(data):
    """[{state, transition, transition_seconds}] from a project file's data.

    The project's main body is the scene that was being edited; the 'scenes'
    list holds the others, with state None at the edited scene's place."""
    listed = data.get('scenes')
    main = {k: v for k, v in data.items() if k not in ('scenes', 'scene_index')}
    if not listed:
        return [dict(state=main, transition=DEFAULT_TRANSITION, transition_seconds=DEFAULT_TRANSITION_SECONDS,
                     uid=data.get('scene_uid'), rev=data.get('scene_rev'), thumb_png=data.get('thumb_png'))]
    out = []
    for item in listed:
        state = item.get('state') or main
        out.append(dict(state=state, transition=item.get('transition', DEFAULT_TRANSITION),
                        transition_seconds=float(item.get('transition_seconds', DEFAULT_TRANSITION_SECONDS)),
                        name=item.get('name'), board=item.get('board'),
                        uid=item.get('uid'), rev=item.get('rev'),
                        start=item.get('start'), track=item.get('track') or 0,
                        hidden=bool(item.get('hidden')), muted=bool(item.get('muted')),
                        art_off=bool(item.get('art_off')), hand_off=bool(item.get('hand_off')),
                        hand_link=bool(item.get('hand_link')), hand_flow=item.get('hand_flow'),
                        hand_end=item.get('hand_end'), hand_start=item.get('hand_start'), hand_begin=item.get('hand_begin'), _motion_cut=item.get('_motion_cut'), _motion_cut_at=item.get('_motion_cut_at'),   # exp.38/40/44/46
                        thumb_png=item.get('thumb_png'),
                        camera_step=is_camera_step(item, state),   # exp.62/63
                        glide=tuple(item['glide']) if item.get('glide') else None,
                        glide_path=item.get('glide_path') or None))
        if out[-1]['camera_step']:
            out[-1].update(art_off=True, hand_off=True)   # exp.63: a camera has no picture, no hand
    return out


def placeholder_drawing(state):
    """exp.63: the camera step's invisible drawing (app.CAMERA_SVG): one line of 1 pixel in the
    middle of a 1600 × 900 page. Nothing else is made of exactly that."""
    try:
        drawing = state.get('drawing') if isinstance(state, dict) else None
        strokes = drawing.get('strokes') if isinstance(drawing, dict) else None
        if not isinstance(strokes, list) or len(strokes) != 1 or not isinstance(strokes[0], dict):
            return False
        pts = strokes[0].get('points') or []
        return bool(pts) and float(strokes[0].get('width', 1) or 1) <= 1.01 and all(
            abs(float(x) - 800.5) <= 1. and abs(float(y) - 450.) <= .5 for x, y in pts)
    except (TypeError, ValueError):
        return False


def is_camera_step(item, state=None):
    """exp.62/63 (the user: the camera element lost its camera icon): a camera step, also in a
    project saved before its mark was saved (exp.54-61), where its picture may have been
    switched on again: its drawing is the camera's invisible placeholder (or, without the
    drawing at hand: named 'Camera', picture and hand off)."""
    if item.get('camera_step'):
        return True
    if state is not None and placeholder_drawing(state):
        return True
    return bool(item.get('art_off') and item.get('hand_off') and (item.get('name') or '') == 'Camera')


def scenes_to_project(main_state, scene_list, index):
    """Project data: the edited scene as the main body plus every scene in order."""
    data = dict(main_state)
    if len(scene_list) > 1:
        data['scenes'] = [dict(state=None if k == index else s['state'], transition=s['transition'],
                               transition_seconds=s['transition_seconds'], name=s.get('name'),
                               board=s.get('board'), uid=s.get('uid'), rev=s.get('rev'),
                               start=s.get('start'), track=s.get('track') or 0,
                               hidden=bool(s.get('hidden')), muted=bool(s.get('muted')),
                               art_off=bool(s.get('art_off')), hand_off=bool(s.get('hand_off')),
                               camera_step=bool(s.get('camera_step')),     # exp.62: it was lost on save
                               hand_link=bool(s.get('hand_link')), hand_flow=s.get('hand_flow'),
                               hand_end=s.get('hand_end'), hand_start=s.get('hand_start'), hand_begin=s.get('hand_begin'), _motion_cut=s.get('_motion_cut'), _motion_cut_at=s.get('_motion_cut_at'),   # exp.38/40/44/46
                               glide=list(s['glide']) if s.get('glide') else None,
                               glide_path=s.get('glide_path') or None)
                          for k, s in enumerate(scene_list)]
        data['scene_index'] = index
    elif scene_list:
        # One element: its revision (ready frames found again next session).
        data['scene_uid'], data['scene_rev'] = scene_list[0].get('uid'), scene_list[0].get('rev')
    return data
