"""exp.68 (the user: a resting hand, the left hand of a right-handed artist: on top of the page,
or holding the book from below; the writing hand is always on top of everything).

A resting hand is a clip on the timeline, like a picture on top (kind 'rest_hand'): your own
photo of the hand, its white background taken out, mirrored by default (photos of a right hand
become the left hand). Its layer:
  'under' - under every element and sticker (over the background);
  'over'  - over every element and sticker, still under the writing hand.
The photo is kept inside the project (nothing is added to the program).
"""
from __future__ import annotations

import base64
import uuid

KIND = 'rest_hand'
# SPEC-001: 'element' = under one chosen element ('under' = its uid, 'under_k' = its number)
LAYERS = (('On top (palm down): over the pictures, under the writing hand', 'over'),
          ('Under the pictures', 'under'),
          ('Under one element (for example opening a book)', 'element'))
SPEEDS = ('Smooth', 'Steady', 'Quick start', 'Slow start', 'Overshoot')
POSES = ('On top of the page', 'Holding from below')


def is_rest_hand(item):
    return bool(item) and item.get('kind') == KIND


def cut_out(image):
    """The photo with its white background taken out (the white that touches the photo's
    edges; whites inside the hand stay), the edge softened, trimmed to the hand. QImage in,
    QImage (ARGB32) out."""
    import cv2
    import numpy as np
    from PySide6.QtGui import QImage
    img = image.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    a = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w].copy()
    rgb = a[..., :3].astype(np.int16)
    lo, hi = rgb.min(axis=2), rgb.max(axis=2)
    whiteish = ((lo > 222) & (hi - lo < 28)).astype(np.uint8)
    count, labels = cv2.connectedComponents(whiteish, connectivity=4)
    edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])).tolist())
    edge.discard(0)
    background = np.isin(labels, list(edge)) if edge else np.zeros((h, w), bool)
    alpha = np.where(background, 0, a[..., 3]).astype(np.float32)
    # a soft edge: the pixels next to the background fade by how white they are
    keep = (~background).astype(np.uint8)
    dist = cv2.distanceTransform(keep, cv2.DIST_L2, 3)
    near = (dist > 0) & (dist < 2.5)
    soft = np.clip((250. - lo.astype(np.float32)) / 45., 0., 1.)
    alpha[near] = alpha[near] * soft[near]
    # take the white out of the soft edge (no light halo on a dark background)
    k = np.clip(alpha / 255., 1e-3, 1.)[..., None]
    col = a[..., :3].astype(np.float32)
    fixed = np.clip((col - (1 - k) * 255.) / k, 0, 255)
    col = np.where(near[..., None], fixed, col)
    out = np.dstack([col, alpha]).astype(np.uint8)
    ys, xs = np.nonzero(alpha > 8)
    if len(xs):
        pad = 2
        out = out[max(0, ys.min() - pad):ys.max() + pad + 1, max(0, xs.min() - pad):xs.max() + pad + 1]
    out = np.ascontiguousarray(out)
    result = QImage(out.data, out.shape[1], out.shape[0], out.shape[1] * 4, QImage.Format.Format_RGBA8888).copy()
    return result.convertToFormat(QImage.Format.Format_ARGB32)


def png_data(image):
    """QImage → base64 PNG text (how pictures on top keep their image in the project)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    raw = QByteArray(); buf = QBuffer(raw); buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, 'PNG'); buf.close()
    return base64.b64encode(bytes(raw)).decode('ascii')


def load_photo(path):
    """(base64 PNG, name) of a hand photo, cut out; raises ValueError when it cannot be read."""
    from pathlib import Path
    from PySide6.QtGui import QImage
    image = QImage(str(path))
    if image.isNull():
        raise ValueError('That file is not a picture StrokeScribe can read.')
    longest = max(image.width(), image.height())
    if longest > 1600:                                  # plenty for a hand; keeps the project small
        from PySide6.QtCore import Qt
        image = image.scaled(int(image.width() * 1600 / longest), int(image.height() * 1600 / longest),
                             Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return png_data(cut_out(image)), Path(path).stem


def new(data, name, start=0., duration=4., pose=POSES[0], layer='over'):
    """A resting hand clip. On top of the page: the back of the hand from the lower left;
    holding from below: the palm, lower down. Mirrored (flip) by default."""
    below = pose == POSES[1]
    return dict(id=uuid.uuid4().hex[:10], kind=KIND, name='Resting hand', photo_name=name, data=data,
                format='png', pose=pose, layer=layer, flip=True,
                x=.2 if not below else .22, y=.78 if not below else .9, size=.34 if not below else .3,
                start=float(start), duration=float(duration),
                effect_in='None', effect_out='None', track=0,
                glide=dict(in_s=.8, out_s=.8, how_in='Smooth', how_out='Smooth'))   # its own way in and out


def layer_key(item):
    """Where a picture on top goes among the elements (exp.68): a resting hand under every
    element, or over every element (still under the writing hand); others by their track.
    SPEC-001: under one element: sorted with the hands under every element (goes_under
    decides when it is drawn)."""
    if is_rest_hand(item):
        return 10 ** 6 if item.get('layer', 'under') == 'over' else -10 ** 6
    return int(item.get('track', 0) or 0)


def under_element(item, elements):
    """SPEC-001: the number of the element a resting hand goes under, or None."""
    if not is_rest_hand(item) or item.get('layer') != 'element':
        return None
    import eraser_clips
    return eraser_clips.target_of(dict(target=item.get('under'), target_k=item.get('under_k')), elements)


def goes_under(item, k, order, elements, tracks):
    """Is `item` drawn before element k (under it)? order: {element: its place in the drawing
    order}. A resting hand under one element: under that element and every one drawn after it;
    when that element is not on the page, under every element."""
    if is_rest_hand(item) and item.get('layer') == 'element':
        target = under_element(item, elements)
        if target is None or target not in order:
            return True
        return order.get(k, (0, k)) >= order[target]
    return layer_key(item) < tracks.get(k, 0)


# ------------------------------------------------------------ SPEC-001: moving and turning

# The owner (like the hand's way in and back): it comes in (its own time, way and path), stays
# (its keyframes move it), and goes out (its own time, way and path) or does not go out.
# 'glide': in_s, how_in, bend_in, path_in, start (None: from below / 'free': from 'from'),
# out_s, how_out, bend_out, path_out, end (None: leaves below / 'free': to 'to' / 'stay').
# 'stay' (does not go out) is the Goes out tick box in the window, not a choice of Ends
ENDS_WAYS = (('Leaves below the page', None), ('Free ending: where you put it (Edit path: drag the red dot)', 'free'))
STARTS_WAYS = (('From below the page', None), ('Free beginning: where you put it (Edit path: drag the green dot)', 'free'))


def glide_of(item):
    """Its way in and out (old clips: from their Comes in / Goes out effects)."""
    g = dict(item.get('glide') or {})
    if not item.get('glide'):
        g['in_s'] = float(item.get('in_seconds', .6)) if item.get('effect_in', 'None') != 'None' else 0.
        g['out_s'] = float(item.get('out_seconds', .6)) if item.get('effect_out', 'None') != 'None' else .8
        if item.get('effect_out', 'None') == 'None':
            g['end'] = 'stay'
    for k, v in (('in_s', .8), ('out_s', .8), ('how_in', 'Smooth'), ('how_out', 'Smooth'),
                 ('bend_in', 'Auto'), ('bend_out', 'Auto')):
        g.setdefault(k, v)
    return g


def _times(item):
    """(start, length, way in seconds, way out seconds) of a clip with its own ways."""
    g = item['glide']
    start, length = float(item.get('start', 0)), max(.05, float(item.get('duration', 3)))
    tin = max(0., min(float(g.get('in_s', 0) or 0), length))
    tout = 0. if g.get('end') == 'stay' else max(0., min(float(g.get('out_s', 0) or 0), length - tin))
    return start, length, tin, tout


def outside_spot(item, x, W, H):
    """Below the page under x (pixels): where it comes from / leaves to by default."""
    import overlays
    try:
        tall = float(item.get('size', .34)) * W * overlays.natural_aspect(item)
    except Exception:
        tall = .5 * H
    return x, H + .6 * tall + 4


def way_ends(item, which, W, H, at):
    """The other end (pixels) of its way in (which='in', at = its spot) or out (at = where it is
    when it leaves)."""
    g = item['glide']
    if which == 'in' and g.get('start') == 'free' and g.get('from'):
        return float(g['from'][0]) * W, float(g['from'][1]) * H
    if which == 'out' and g.get('end') == 'free' and g.get('to'):
        return float(g['to'][0]) * W, float(g['to'][1]) * H
    return outside_spot(item, at[0], W, H)


def window(item):
    """(from, to) seconds of its move and turn: between its way in and its way out (old clips:
    between their Comes in and Goes out effects, the times overlays.state_at uses)."""
    if item.get('glide'):
        start, length, tin, tout = _times(item)
        a, b = start + tin, start + length - tout
        return a, max(a + .05, b)
    start, length = float(item.get('start', 0)), max(.05, float(item.get('duration', 3)))
    tin = min(float(item.get('in_seconds', .5)), length / 2) if item.get('effect_in', 'None') != 'None' else 0.
    tout = min(float(item.get('out_seconds', .4)), length / 2) if item.get('effect_out', 'None') != 'None' else 0.
    a, b = start + tin, start + length - tout
    return a, max(a + .05, b)


def moves(item):
    """Does it move, turn or change size during its clip?"""
    return bool(item.get('glide')) or bool(item.get('path')) or bool(float(item.get('turn', 0) or 0))


def _line(item, W, H):
    """Its way in screen pixels: from its spot through its keyframes (shares of the page; also
    outside it)."""
    return _way(item, W, H)[0]


def _way(item, W, H):
    """(the way in screen pixels, where each keyframe is along it: 0 = its spot .. 1 = the last)."""
    import math
    from frame_render import spline
    pts = [(float(item.get('x', .5)) * W, float(item.get('y', .5)) * H)]
    pts += [(float(q[0]) * W, float(q[1]) * H) for q in item.get('path') or ()]
    straight = item.get('line') == 'straight' or len(pts) <= 2
    line = pts if straight else spline(pts)
    per = 1 if straight else (len(line) - 1) // max(1, len(pts) - 1)    # spline: the same steps per piece
    lengths = [0.]
    for p, q in zip(line, line[1:]):
        lengths.append(lengths[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    total = lengths[-1] or 1.
    at = [min(1., lengths[min(len(lengths) - 1, k * per)] / total) for k in range(len(pts))]
    if lengths[-1] <= 1e-9:              # all on one spot: spread evenly (a turn or size on the spot)
        at = [k / max(1, len(pts) - 1) for k in range(len(pts))]
    return line, at


def keyframes(item):
    """SPEC-001 (the owner: keyframes remember place, turn and size): [(rotation, size)] for its
    spot and each keyframe. A keyframe is [x, y] or [x, y, rotation, size factor]; one without
    its own values gets them from the keyframes around it (old clips: from the spot's rotation to
    rotation + Turn, the clip's size), so old clips move as they did."""
    rot0 = float(item.get('rotation', 0) or 0)
    keys = [(rot0, 1.)] + [((float(q[2]), float(q[3])) if len(q) >= 4 else None) for q in item.get('path') or ()]
    if len(keys) > 1 and keys[-1] is None:
        keys[-1] = (rot0 + float(item.get('turn', 0) or 0), 1.)
    return keys


def pose_at(item, t, W, H):
    """(dx, dy pixels from its spot, turn in degrees from its spot's (+ clockwise), size factor) at
    t: on its way in, while it stays (its keyframes), on its way out."""
    if not moves(item) or t is None:
        return 0., 0., 0., 1.
    if item.get('glide'):
        from frame_render import glide_point
        g = item['glide']
        start, length, tin, tout = _times(item)
        t = float(t)
        spot = (float(item.get('x', .5)) * W, float(item.get('y', .5)) * H)
        if tin > 0 and t < start + tin:
            a = way_ends(item, 'in', W, H, spot)
            p = glide_point(a, spot, max(0., (t - start) / tin), g.get('how_in') or 'Smooth', (W / 2., H / 2.),
                            g.get('bend_in') or 'Auto', g.get('path_in'))
            return p[0] - spot[0], p[1] - spot[1], 0., 1.
        if tout > 0 and t > start + length - tout:
            dx, dy, turn, size = _stay_pose(item, start + length - tout, W, H)
            at = (spot[0] + dx, spot[1] + dy)
            b = way_ends(item, 'out', W, H, at)
            p = glide_point(at, b, min(1., (t - (start + length - tout)) / tout), g.get('how_out') or 'Smooth',
                            (W / 2., H / 2.), g.get('bend_out') or 'Auto', g.get('path_out'))
            return p[0] - spot[0], p[1] - spot[1], turn, size
    return _stay_pose(item, t, W, H)


def _stay_pose(item, t, W, H):
    """pose_at while it stays: along its keyframes (or still)."""
    if not (item.get('path') or float(item.get('turn', 0) or 0)):
        return 0., 0., 0., 1.
    from frame_render import _glide_ease, _along_polyline
    a, b = window(item)
    e = max(0., min(1., _glide_ease(max(0., min(1., (float(t) - a) / (b - a))), item.get('how') or 'Smooth')))
    line, at = _way(item, W, H)
    if item.get('path'):
        px, py = _along_polyline(line, e)
        dx, dy = px - line[0][0], py - line[0][1]
    else:
        dx = dy = 0.
        at = [0., 1.]
    keys = keyframes(item) if item.get('path') else [(float(item.get('rotation', 0) or 0), 1.),
                                                     (float(item.get('rotation', 0) or 0) + float(item.get('turn', 0) or 0), 1.)]
    known = [(f, k) for f, k in zip(at, keys) if k is not None]
    lo = max((fk for fk in known if fk[0] <= e + 1e-9), key=lambda fk: fk[0], default=known[0])
    hi = min((fk for fk in known if fk[0] >= e - 1e-9), key=lambda fk: fk[0], default=known[-1])
    w = 0. if hi[0] - lo[0] <= 1e-9 else (e - lo[0]) / (hi[0] - lo[0])
    rot = lo[1][0] + (hi[1][0] - lo[1][0]) * w
    size = lo[1][1] + (hi[1][1] - lo[1][1]) * w
    return dx, dy, rot - keys[0][0], size


def motion(item, t, W, H):
    """(dx, dy pixels from its spot, turn in degrees: + clockwise) at t (pose_at without the size)."""
    return pose_at(item, t, W, H)[:3]


def key_time(item, k):
    """Seconds when it is at keyframe k (0 = its spot) during its move."""
    from frame_render import _glide_ease
    a, b = window(item)
    if not item.get('path'):
        return a
    at = _way(item, 1000., 1000. * .5625)[1]
    want = at[min(k, len(at) - 1)]
    lo, hi = 0., 1.
    for _ in range(40):                  # the speed curve backwards (it only goes up)
        mid = (lo + hi) / 2
        if _glide_ease(mid, item.get('how') or 'Smooth') < want: lo = mid
        else: hi = mid
    return a + (b - a) * hi


def out_after(item):
    """SPEC-001 (When it ends): after its move the hand is out of the picture (not drawn):
    'out' always; 'auto' when its last point is off the page; 'page' never."""
    path = item.get('path')
    ends = item.get('ends') or 'auto'
    if not path or ends == 'page':
        return False
    if ends == 'out':
        return True
    x, y = float(path[-1][0]), float(path[-1][1])
    return x < 0 or x > 1 or y < 0 or y > 1


def gone(item, t):
    """Not drawn at t: it went out of the picture (out_after) and its move is over."""
    return t is not None and out_after(item) and float(t) >= window(item)[1]


def carried(item, t, W, H):
    """SPEC-001 (carry): (dx, dy pixels, turn) of an element carried by resting hands
    ('_carried': copies of those hand clips, put there by the window). It moves and turns with
    each hand during that hand's move, around the hand, and stays where it was left."""
    import math
    hands = item.get('_carried')
    if not hands or t is None:
        return 0., 0., 0.
    x0, y0 = float(item.get('x', .5)) * W, float(item.get('y', .5)) * H
    cx, cy, total = x0, y0, 0.
    for hand in sorted(hands, key=lambda h: window(h)[0]):
        if float(t) < window(hand)[0]:
            break
        dx, dy, turn = motion(hand, t, W, H)
        hx, hy = float(hand.get('x', .5)) * W, float(hand.get('y', .5)) * H
        r = math.radians(turn)
        vx, vy = cx - hx, cy - hy
        cx = hx + dx + vx * math.cos(r) - vy * math.sin(r)
        cy = hy + dy + vx * math.sin(r) + vy * math.cos(r)
        total += turn
    return cx - x0, cy - y0, total


def mark_carried(items):
    """SPEC-001: put on each carried element ('_carried') the resting hand clips that carry it
    (the hand's 'carry' = the element's id). Done again whenever the clips are read."""
    hands = {}
    for o in items:
        if is_rest_hand(o) and o.get('carry') and not o.get('off'):
            hands.setdefault(o['carry'], []).append({k: o.get(k) for k in (
                'start', 'duration', 'effect_in', 'effect_out', 'in_seconds', 'out_seconds',
                'x', 'y', 'path', 'line', 'how', 'turn') if o.get(k) is not None})
    for o in items:
        if o.get('id') in hands and not is_rest_hand(o):
            o['_carried'] = hands[o['id']]
        else:
            o.pop('_carried', None)


def end_spot(item):
    """(x, y, rotation) where its clip leaves the hand."""
    path = item.get('path')
    x, y = (float(path[-1][0]), float(path[-1][1])) if path else (float(item.get('x', .5)), float(item.get('y', .5)))
    return x, y, float(item.get('rotation', 0) or 0) + float(item.get('turn', 0) or 0)


def previous(items, item, near=.5):
    """SPEC-001: the resting hand clip that ends right before `item` starts (within `near`
    seconds, before or after), or None."""
    start = float(item.get('start', 0))
    best = None
    for o in items:
        if o is item or not is_rest_hand(o):
            continue
        end = float(o.get('start', 0)) + float(o.get('duration', 3))
        if float(o.get('start', 0)) < start and abs(end - start) <= near:
            if best is None or end > float(best.get('start', 0)) + float(best.get('duration', 3)):
                best = o
    return best


def follow(before):
    """SPEC-001: the fields of a clip that carries on from `before`: it starts when that one
    ends, where it left the hand (spot and turn), with the same picture, size and layer, and
    no Comes in effect (the hand is already there)."""
    x, y, rotation = end_spot(before)
    out = {k: before[k] for k in ('data', 'photo_name', 'pose', 'flip', 'size', 'layer', 'under', 'under_k')
           if k in before}
    out.update(x=round(x, 4), y=round(y, 4), start=round(float(before.get('start', 0)) + float(before.get('duration', 3)), 2),
               effect_in='None', effect_out='None', glide=dict(glide_of(before), in_s=0., end=None, start=None))
    if rotation:
        out['rotation'] = round(rotation, 1)
    return out


def stays_from(before):
    """The clip before a clip that carries on from it does not go out (no gap)."""
    before['glide'] = dict(glide_of(before), end='stay')     # old clips: their effects become its ways
    before['effect_in'] = before['effect_out'] = 'None'
