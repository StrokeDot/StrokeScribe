"""exp.72 (the user): two levels for the hands. In Whole video the Hand panel sets the hands of
the whole video; in This element it sets an exception for that element only. An element's own
setting wins; the elements without one follow the whole video's setting.

Drawing, painting, move-in, eraser and resting hands (the eraser's own picture and the Hand
row's place under the cameras stay one for the whole video)."""

HAND_KEYS = ('showhand', 'handsize', 'ax', 'ay', 'left_handed',
             'show_paint_hand', 'paint_hand', 'paint_hand_size', 'paint_left_handed',
             'move_hand', 'move_hand_size', 'move_hand_gx', 'move_hand_gy',
             'eraser_hand_on', 'eraser_hand', 'eraser_hand_size',
             'hand_rest', 'hand_rest_corner', 'hand_rest_travel')

NAMES = {'showhand': 'Drawing hand', 'handsize': 'Drawing hand', 'ax': 'Drawing hand', 'ay': 'Drawing hand',
         'left_handed': 'Drawing hand', 'show_paint_hand': 'Painting hand', 'paint_hand': 'Painting hand',
         'paint_hand_size': 'Painting hand', 'paint_left_handed': 'Painting hand', 'move_hand': 'Move-in hand',
         'move_hand_size': 'Move-in hand', 'move_hand_gx': 'Move-in hand', 'move_hand_gy': 'Move-in hand',
         'eraser_hand_on': 'Eraser hand', 'eraser_hand': 'Eraser hand', 'eraser_hand_size': 'Eraser hand',
         'hand_rest': 'Resting hand', 'hand_rest_corner': 'Resting hand', 'hand_rest_travel': 'Resting hand'}

# Before exp.72 these were one for the whole video: an older element's copy of them may be stale.
WERE_GLOBAL = ('eraser_hand_on', 'eraser_hand', 'eraser_hand_size',
               'hand_rest', 'hand_rest_corner', 'hand_rest_travel')


def migrate_project(scene_settings, video_settings):
    """An older project: every element gets the video's resting / eraser hand (in place)."""
    legacy = {k: video_settings[k] for k in WERE_GLOBAL if k in (video_settings or {})}
    for settings in scene_settings:
        if isinstance(settings, dict) and 'hand_own' not in settings:
            settings.update(legacy)


def own_from(settings, general):
    """The element's own hand settings. A project from before this has none written down:
    what differs from the whole video's setting is the element's own."""
    settings = settings or {}
    if isinstance(settings.get('hand_own'), dict):
        return {k: v for k, v in settings['hand_own'].items() if k in HAND_KEYS}
    return {k: settings[k] for k in HAND_KEYS
            if k in settings and k in (general or {}) and settings[k] != general[k]}


def effective(general, own, fallback):
    """What the element uses: its own setting, else the whole video's, else `fallback`."""
    general = general or {}
    return {k: own[k] if k in own else general.get(k, fallback.get(k)) for k in HAND_KEYS if
            k in own or k in general or k in fallback}


def apply_to(settings, general):
    """A stored element's settings after the whole video's hands changed (in place)."""
    own = own_from(settings, general)
    settings['hand_own'] = own
    settings.update(effective(general, own, settings))
    return settings


def set_own(own, general, key, value):
    """This element: `key` set to `value`. The same as the whole video: no exception any more."""
    if key in (general or {}) and general[key] == value:
        own.pop(key, None)
    else:
        own[key] = value
    return own


def own_names(own):
    """Plain names of the hands with an own setting, in panel order."""
    seen = []
    for k in HAND_KEYS:
        if k in own and NAMES[k] not in seen:
            seen.append(NAMES[k])
    return seen
