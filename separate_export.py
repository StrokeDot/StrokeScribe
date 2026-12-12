"""Export separately (SPEC-002): each element, the hand and the texts as videos of their own.

The user lays the parts out again in Filmora. Made at the size of the video, the hand's sleeve is cut
where the video ends, and that cut shows as soon as the clip is made smaller. Here every part is on
the same bigger picture (4K at most) with the video in its middle: the parts line up by themselves,
and the hand goes on past the video's edge.
"""
from __future__ import annotations

import shutil
from pathlib import Path

MAX_W, MAX_H = 3840, 2160
HAND, TEXTS = 'hand', 'texts'


def canvas_size(width, height):
    """(width, height) of the bigger picture: the largest one of the video's own shape, in even
    pixels, that fits in 4K (never smaller than the video)."""
    best = (int(width), int(height))
    for h in range(int(height) + 2 - int(height) % 2, MAX_H + 1, 2):
        w, rest = divmod(h * int(width), int(height))
        if not rest and w % 2 == 0 and w <= MAX_W:
            best = (w, h)
    return best


def file_name(text):
    return ' '.join(''.join(c if c.isalnum() or c in ' -_' else ' ' for c in str(text)).split())[:60] or 'Part'


def parts_of(w, span=None, only=None):
    """[(part, name)] in the exported stretch of the video: the elements seen in it (not only
    passing by during a camera move), the texts and stickers, the hand."""
    import eraser_clips
    import rest_hands
    import timeline_render
    from timeline_model import state_at
    W, H = 960, round(960 * w.board_aspect())
    lay, world, elements = w.timeline_layout(W, H), w.preview_world(W, H), w.timeline_elements(W, H)
    a, b = span if span is not None else (0., lay.total)
    hidden = w.hidden_elements()
    titles = [] if only is not None else list(w.visible_titles())
    seen, passing = set(), set()
    steps = max(8, min(400, round((b - a) / .1)))
    for i in range(steps):
        sec = a + (b - a) * (i + .5) / steps
        state = state_at(lay, sec)
        view = timeline_render.view_of(world, lay, state, elements)
        gone = {k for k, (p, _) in eraser_clips.at(titles, elements, sec).items() if p >= 1.}
        for k in set(state.finished) | set(dict(state.active)):
            x, y, pw, ph = world.place(world.frames[k], view, W, H)
            if k not in gone and x < W - 1 and y < H - 1 and x + pw > 1 and y + ph > 1:
                (passing if state.kind == 'move' else seen).add(k)
    shown = [k for k in sorted(seen or passing)
             if k not in hidden and (only is None or k == only) and not elements[k]['options'].get('art_off')]
    out = [(k, f'{k + 1} - {file_name(w.scene_label(k))}') for k in shown]
    inside = [o for o in titles if float(o.get('start', 0)) < b and
              float(o.get('_until') or float(o.get('start', 0)) + float(o.get('duration', 0))) > a]
    if any(o.get('kind') != 'eraser' and not rest_hands.is_rest_hand(o) for o in inside):
        out.append((TEXTS, 'Texts and stickers'))
    busy = {it.k for it in lay.items if it.start < b and it.end > a and it.k not in hidden and (only is None or it.k == only)}
    if any(rest_hands.is_rest_hand(o) for o in inside) or any(
            not elements[k]['options'].get('hand_off') and any(
                elements[k]['options'].get(key) is not None for key in ('hand', 'paint_hand', 'move_hand')) for k in busy):
        out.append((HAND, 'Hand'))
    return out


def on_canvas(titles, scale):
    """The spots of the stickers' hands that are kept as shares of the video's picture, as shares
    of the bigger one."""
    out = []
    for item in titles or ():
        item = dict(item)
        for key in ('_home_screen', '_back_screen'):
            if item.get(key):
                item[key] = [(1. - 1. / scale) / 2. + float(v) / scale for v in item[key]]
        out.append(item)
    return out


def export(scenes, folder, settings, hand, parts, progress=lambda i, n: None, interrupted=lambda: False,
           titles=None, cameras=None, span=None):
    """One video per part in `folder`, named after it. Returns a summary."""
    from scenes import export_timeline
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    # see-through videos: no background and no MP4 (it cannot be see-through)
    settings = dict(settings, preview_background='Transparent', mp4=False)
    settings.pop('background_pieces', None)
    width, height = (int(v) for v in settings['res'].replace('x', '×').split('×'))
    scale = canvas_size(width, height)[0] / width
    titles = on_canvas(titles, scale)
    sound = HAND if any(piece == HAND for piece, _ in parts) else parts[0][0]
    videos = 0
    for n, (piece, name) in enumerate(parts):
        def step(i, total, n=n):
            progress(n * total + i, len(parts) * total) if total else progress(0, 0)
        work = folder / name
        export_timeline(scenes, work, settings, hand, step, interrupted, titles, cameras, span,
                        piece=piece, canvas=scale, sound=piece == sound)
        made = [v for v in work.glob('animation_*') if v.suffix in ('.webm', '.mov')]
        for video in made:
            video.replace(folder / (name + video.suffix)); videos += 1
        if made and not settings.get('keep_png'):
            shutil.rmtree(work, ignore_errors=True)         # made here: only its sound and notes are left
    return f'{videos} videos in {folder}' if videos else f'{len(parts)} PNG sequences in {folder}'


def ask(w, span=None, parts=None):
    """The small window before an export: its settings (the Export panel's own: a change here is a
    change there) and, for Export separately, the list of videos. Returns the chosen parts (True
    without a list), or None when cancelled."""
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                                   QSpinBox)
    dialog = QDialog(w)
    dialog.setWindowTitle('Export separately' if parts is not None else 'Export range')
    form = QFormLayout(dialog)
    a, b = span if span is not None else (0., w.video_length())
    form.addRow('Part of the video', QLabel(f'{a:.1f} – {b:.1f} s  ({b - a:.1f} s)'))
    res = QComboBox(); res.addItems([w.res.itemText(i) for i in range(w.res.count())])
    res.setCurrentText(w.res.currentText())
    form.addRow('Resolution', res)
    fps = QSpinBox(); fps.setRange(w.fps.minimum(), w.fps.maximum()); fps.setValue(w.fps.value())
    form.addRow('Frame rate', fps)
    formats = []
    for source in (w.webm, w.mov) + (() if parts is not None else (w.mp4,)):
        box = QCheckBox(source.text()); box.setChecked(source.isChecked()); box.setToolTip(source.toolTip())
        form.addRow('' if formats else 'Format', box); formats.append((box, source))
    note = QLabel(); note.setWordWrap(True); note.setObjectName('caption')
    form.addRow(note)
    ticks = []
    for piece, name in parts or ():
        label = name
        blend = 'Normal'
        if isinstance(piece, int):
            blend = w.preview_scene(piece, 960, 540)[1].get('blend_mode') or 'Normal'
            if blend != 'Normal': label += f'   (set it to {blend} in Filmora)'
        box = QCheckBox(label); box.setChecked(True)
        box.setToolTip({HAND: 'The hand alone, whole, also past the edge of the video. The sounds go with it.',
                        TEXTS: 'The texts, pictures on top and stickers, without the hand.'}.get(
                            piece, 'This element alone, as it is drawn in the video, without the hand.'))
        form.addRow('' if ticks else 'Videos', box); ticks.append((box, piece, name))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    ok = buttons.button(QDialogButtonBox.StandardButton.Ok); ok.setText('Choose folder…')
    buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)

    def changed(*_):
        lines = []
        if parts is not None:
            width, height = (int(v) for v in res.currentText().split('×'))
            cw, ch = canvas_size(width, height)
            lines.append(f'Every video is {cw} × {ch}: your {width} × {height} picture in the middle, with room around it '
                         f'for the whole hand. In Filmora, {cw / width * 100:.0f}% is the normal size.')
        if not any(box.isChecked() for box, _ in formats):
            lines.append('No format ticked: PNG frames.')
        note.setText('\n'.join(lines)); note.setVisible(bool(lines))
        ok.setEnabled(not ticks or any(box.isChecked() for box, _, _ in ticks))
    res.currentIndexChanged.connect(changed)
    for box in [f[0] for f in formats] + [t[0] for t in ticks]: box.toggled.connect(changed)
    changed()
    ok.setFocus()                                # the mouse wheel changes a box only once it is clicked
    dialog.setMinimumWidth(460)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    if res.currentText() != w.res.currentText(): w.res.setCurrentText(res.currentText())
    if fps.value() != w.fps.value(): w.fps.setValue(fps.value())
    for box, source in formats:
        if box.isChecked() != source.isChecked(): source.setChecked(box.isChecked())
    return [(piece, name) for box, piece, name in ticks if box.isChecked()] if parts is not None else True
