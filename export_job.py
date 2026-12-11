"""Shared export steps (single export and batch export) and settings → options.

`options_from_settings` turns the Studio settings (the values of the inspector
controls, as saved in projects) into render options, so the window, project
files and batch export always produce the same animation.
"""
from __future__ import annotations

from pathlib import Path

REVEAL_BY_TEXT = {'Brush painting': 'brush', 'Adaptive Hand Painting': 'adaptive',
                  'Zigzag sweep': 'zigzag', 'Top to bottom (rows)': 'rows',
                  'Left to right (columns)': 'columns',
                  'Adaptive — Short up/down strokes': 'short_zigzag',
                  'Painter — real parts, strokes follow the shape': 'painter',
                  'Hand drawing — real strokes and lines': 'strokes'}
MP4_BACKGROUNDS = ('white', 'dark', 'black')
CAMERA_BY_TEXT = {'Off': 'off', 'Gentle zoom': 'gentle', 'Close-up zoom': 'close'}


def pencil_mode(text, reveal):
    """The pencil pass's paint mode code ('' for none) from its setting text."""
    text = text or 'Off'
    if text == 'Off':
        return ''
    if text in ('Same as Paint mode', 'On'):         # 'On': for a few hours in exp.72
        return reveal
    return REVEAL_BY_TEXT.get(text, '')


def options_from_settings(s, drawing, color_image=None, hand=None, image_source=None, image_mode=None):
    """Render options for export_frames.

    s: settings dict (see Window.PROJECT_SETTINGS). color_image: colour PNG for
    SVG sources. image_source: QImage of an image source (then its colours are
    painted and the Image source rules apply).
    """
    width, height = [int(x.strip()) for x in str(s.get('res', '1920 × 1080')).split('×')]
    if color_image is None and getattr(drawing,'svg_has_fill',False) and s.get('use_color',False):
        from svg_appearance import render_appearance
        color_image=render_appearance(drawing,max(width,height))
    if s.get('left_handed'):
        # Left-handed: the hand (and brush, eraser) mirrored; its pen tip moves to the other side.
        from tools_kit import mirrored
        hand = mirrored(hand)
        s = dict(s, ax=1 - float(s.get('ax', .08)))
    reveal = REVEAL_BY_TEXT.get(s.get('reveal_mode'), 'adaptive')
    options = dict(
        duration=float(s.get('duration', 4)) / max(.01, float(s.get('speed', 1))),
        fps=int(s.get('fps', 30)), width=width, height=height,
        thickness=float(s.get('thickness', 1)),
        hand=hand if s.get('showhand', True) else None,
        hand_scale=float(s.get('handsize', .75)), anchor=(float(s.get('ax', .08)), float(s.get('ay', .13))),
        final_image=color_image if s.get('use_color', False) else None,
        fade_duration=float(s.get('color_fade', .4)), hold_duration=float(s.get('color_hold', .6)),
        reveal_mode=reveal, blend_mode=s.get('blend_mode','Normal'),
        artwork_opacity=float(s.get('artwork_opacity',100)),
        paper_cleanup=bool(s.get('paper_cleanup',False)),
        paper_tolerance=float(s.get('paper_tolerance',22)),
        paper_softness=float(s.get('paper_softness',8)),
        brush_width=float(s.get('brush_width', .14)),
        stroke_spacing=float(s.get('stroke_spacing', .55)),
        paint_look=__import__('adaptive_hand').PAINT_LOOKS.get(s.get('paint_look') or 'Classic', 'classic'),
        # exp.2: the pencil pass's own mode (exp.72: or "Same as Paint mode")
        pencil_first=pencil_mode(s.get('pencil_first'), reveal) + (
            '+' + REVEAL_BY_TEXT.get(s.get('paint_finish'), '') if (s.get('paint_finish') or 'Off') != 'Off' else ''),
        artwork_scale=float(s.get('artwork_size', 100)) / 100.,
        offset=(float(s.get('picture_x', 0)) / 100., float(s.get('picture_y', 0)) / 100.),
        painting_hand=None)
    from tools_kit import painting_hand
    options['painting_hand'] = painting_hand(s, hand)
    options['erase'] = erase_from_settings(s, hand)
    # exp.192: the Eraser hand (Hand panel) for the Eraser clips of this element
    options['eraser_tool'] = dict(kind=s.get('eraser_hand') or 'Built-in eraser', path=s.get('eraser_hand_path'),
                                  size=float(s.get('eraser_hand_size', 45)) / 100., left=bool(s.get('left_handed')),
                                  on=s.get('eraser_hand_on', True) is not False)
    options['overlays'] = []                     # pictures / titles on top: added from the scene (overlays.py)
    from frame_render import ENTRANCES
    options['entrance'] = ENTRANCES.get(s.get('entrance') or '', 'draw')
    options['pause'] = max(0., float(s.get('pause_after', 0) or 0))
    from frame_render import LOOPS
    options['loop'] = LOOPS.get(s.get('loop_style') or 'None')      # exp.16: Loop animation
    import move_in
    options['entrance_part'] = move_in.PARTS.get(s.get('entrance_part') or '', move_in.PART_ALL)
    options['move_hand'], options['move_hand_grip'] = move_in.move_hand(s, hand)
    options['move_hand_size'] = float(s.get('move_hand_size', 35) or 35) / 100.
    options['workers'] = 0 if s.get('fast_export', True) else 1
    # exp.143: the hand waits in a corner between drawings (its way there and back is added).
    options['hand_travel'] = (float(s.get('hand_rest_travel', .8) or 0)
                              if s.get('hand_rest') and options['hand'] is not None else 0.)
    if options['hand_travel']:
        # exp.163 (the user): each element can have its own way to the drawing and back
        # (click its bar on the Hand row); 0 = the Glide of the Hand panel.
        options['hand_travel'] = float(s.get('hand_glide_in', 0) or 0) or options['hand_travel']
        options['hand_travel_out'] = float(s.get('hand_glide_out', 0) or 0) or options['hand_travel']
    options['hand_rest_corner'] = s.get('hand_rest_corner') or 'Bottom right'
    options['hand_under'] = bool(s.get('hand_under'))          # exp.155: Hand row under the cameras
    from frame_render import LAYERS
    options['layers'] = LAYERS.get(s.get('export_layers') or '', 'all')
    # Recorded pencil / brush / eraser sounds (paths, '' = built-in sound).
    options['sound_files'] = tuple(str(s.get(k) or '') for k in ('sound_pencil_file', 'sound_brush_file',
                                                                    'sound_eraser_file'))
    if drawing is not None:
        # Timing control (stroke_timing): pauses are in seconds of drawing time.
        drawing.draw_seconds = options['duration']
        drawing.pen_ease = 'natural' if str(s.get('pen_ease') or '').startswith('Natural') else 'off'
    audio_path = s.get('audio_path')
    options['audio'] = (dict(path=audio_path, volume=float(s.get('audio_volume', 100)) / 100.,
                             offset=float(s.get('audio_offset', 0)))
                        if audio_path else None)
    from camera import ZOOMS, ZOOM_MODE
    if s.get('camera') == ZOOM_MODE:
        # exp.115: the element's own camera, from a start framing to an end framing.
        plan = tuple(float(s.get(k, d)) for k, d in (
            ('cam_start_zoom', 100.), ('cam_start_x', 50.), ('cam_start_y', 50.),
            ('cam_end_zoom', 160.), ('cam_end_x', 50.), ('cam_end_y', 50.),
            ('cam_begin', 0.), ('cam_time', 1.2)))
        options['cam_plan'] = plan
        options['camera_zoom'] = max(plan[0], plan[3]) / 100.
    else:
        options['camera_zoom'] = ZOOMS[CAMERA_BY_TEXT.get(s.get('camera') or 'Off', 'off')]
    if image_mode is None:
        image_mode = image_source is not None
    if image_mode:
        paint_only = s.get('image_animation') == 'Paint Only'
        drawing_only = s.get('image_animation') == 'Drawing only'
        if drawing is not None:
            drawing.image_animation = 'paint_only' if paint_only else 'draw_paint'
            drawing.drawing_visibility = 'progressive'
        options.update(final_image=image_source if not drawing_only and image_source is not None
                       and (s.get('preserve_colors', True) or paint_only) else None,
                       fade_duration=float(s.get('image_duration', 8)),
                       reveal_mode=reveal if reveal in ('adaptive', 'zigzag', 'rows', 'columns', 'short_zigzag', 'painter', 'strokes') else 'adaptive',
                       duration=0. if paint_only else options['duration'])
    # Colour / Light / Ink on the page (picture_look): the painted picture, everywhere.
    import picture_look
    if options.get('final_image') is not None:
        options['final_image'], options['display_image'] = picture_look.pictures(options['final_image'], s)
    if s.get('ink_on'):
        # exp.4: graphite darkens the page (multiply) instead of covering it; the fold
        if s.get('ink_colour') == picture_look.GRAPHITE and (options.get('blend_mode') or 'Normal') == 'Normal':
            options['blend_mode'] = 'Multiply'
        options['follow_fold'] = bool(s.get('ink_fold'))
    return options


_ERASER_IMAGE = None


def builtin_eraser():
    global _ERASER_IMAGE
    if _ERASER_IMAGE is None:
        from PySide6.QtGui import QImage
        from eraser import DEFAULT_ERASER
        _ERASER_IMAGE = QImage(str(DEFAULT_ERASER))
    return _ERASER_IMAGE


def erase_from_settings(s, hand=None):
    """Erase-stage settings for the renderer, or None when erasing is off."""
    from eraser import ERASER_TIP, MODES
    mode = MODES.get(s.get('erase_mode') or 'Off')
    if not mode:
        return None
    size = float(s.get('erase_size', 8)) / 100.
    use_hand = s.get('eraser') == 'Pen hand' and hand is not None and not hand.isNull()
    left = bool(s.get('left_handed'))
    if left and not use_hand:
        from tools_kit import mirrored
    return dict(mode=mode, seconds=float(s.get('erase_time', 3)), size=size,
                image=hand if use_hand else (mirrored(builtin_eraser()) if left else builtin_eraser()),
                anchor=(float(s.get('ax', .08)), float(s.get('ay', .13))) if use_hand
                else ((1 - ERASER_TIP[0], ERASER_TIP[1]) if left else ERASER_TIP),
                width=float(s.get('handsize', .75)) if use_hand else max(.1, size * 2.2))


def backgrounds_from_settings(s):
    """The one Background (top of the preview) for every export. Old projects: their MP4 background."""
    from backgrounds import spec
    choice = s.get('preview_background')
    value = spec(choice, s.get('background_color')) if choice is not None else 'transparent'
    out = (dict(mp4_background=(s.get('mp4_background') or 'White').lower(), background=None)
           if value == 'transparent' else dict(mp4_background=value, background=value))
    if s.get('background_pieces'):                        # exp.207: the Background row
        out['background_pieces'] = s['background_pieces']
    return out


def formats_from_settings(s):
    return dict(mov=bool(s.get('mov')), webm=bool(s.get('webm')),
                webm_quality=int(s.get('webm_quality', 28)), keep_png=bool(s.get('keep_png')),
                mp4=bool(s.get('mp4')),
                **backgrounds_from_settings(s),
                sound_volume=(int(s.get('sound_volume', 80)) / 100) if s.get('sound_on', True) else None)


def run_export(drawing, folder, options, mov=False, webm=False, webm_quality=28, keep_png=True,
               mp4=False, mp4_background='white', sound_volume=None, progress=lambda i, n: None,
               interrupted=lambda: False, background=None, background_pieces=None):
    """Frames, optional soundtrack, then the chosen videos. Returns a summary."""
    from engine import export_frames
    folder = Path(folder)
    options = dict(options)
    voice = options.pop('audio', None)

    def tick(i, n):
        progress(i, n)
        return not interrupted()
    export_frames(drawing, folder, callback=tick, **options)
    audio = None
    if voice and not Path(voice['path']).is_file():
        raise FileNotFoundError('The voiceover/music file was not found: ' + str(voice['path']))
    if sound_volume is not None:
        progress(0, 0)
        from sound import soundtrack
        audio = soundtrack(drawing, options, folder / ('pencil_sounds.wav' if voice else 'soundtrack.wav'),
                           sound_volume)
    if voice:
        progress(0, 0)
        from audio_track import mix
        from frame_render import timeline_seconds
        audio = mix(audio, voice['path'], voice['volume'], voice['offset'],
                    timeline_seconds(drawing, options), folder / 'soundtrack.wav')
    return encode_outputs(folder, options['fps'], mov, webm, webm_quality, keep_png, mp4, mp4_background,
                          audio=audio, progress=progress, interrupted=interrupted, background=background,
                          background_pieces=background_pieces)


def encode_outputs(folder, fps, mov=False, webm=False, webm_quality=28, keep_png=True, mp4=False,
                   mp4_background='white', sound_volume=None, audio=None, progress=lambda i, n: None,
                   interrupted=lambda: False, background=None, background_pieces=None, made=()):
    """Encode the PNG frames in `folder` into the chosen videos. Returns a summary. `made`:
    videos already made while the frames were drawn (exp.26: the WebM stream)."""
    from engine import encode_mov, encode_mp4, encode_webm
    folder = Path(folder)
    videos = [Path(v) for v in made]
    source = folder
    if background_pieces and (webm or mov or mp4):
        # exp.207: the background changes along the video (Background row): every frame is put
        # on the background of its moment first; hidden pieces stay transparent (MP4: white).
        import background_track
        progress(0, 0)
        source = background_track.bake(folder, fps, background_pieces, background or 'transparent')
        background, mp4_background = None, 'white'
    try:
        for wanted, make in ((webm, lambda: encode_webm(source, fps, webm_quality, audio, background)),
                             (mov, lambda: encode_mov(source, fps, audio, background)),
                             (mp4, lambda: encode_mp4(source, fps, mp4_background, audio))):
            if not wanted:
                continue
            if interrupted():
                raise InterruptedError('Export cancelled; completed files were retained.')
            progress(0, 0)
            made = Path(make())
            if source != folder:
                import shutil
                name = 'animation_backgrounds.mp4' if made.suffix == '.mp4' else made.name
                target = folder / name
                shutil.move(str(made), str(target))
                made = target
            videos.append(made)
    finally:
        if source != folder:
            import shutil
            shutil.rmtree(source, ignore_errors=True)
    if videos and not keep_png:
        # Only remove intermediate frames once every selected format encoded
        # successfully. Never remove user-supplied artwork.
        for frame in folder.glob('frame_*.png'):
            frame.unlink()
    if videos:
        details = ', '.join(f'{v.name} ({v.stat().st_size / 1048576:.1f} MB)' for v in videos)
        return f'Saved: {details} in {folder}'
    return f'Saved PNG sequence: {folder}'
