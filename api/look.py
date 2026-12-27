"""The look of the website that staff may change without code: a few colours, fonts, and per block how much space it has and how large its
headline is. It is one CMS block called `site-look`, so drafts, publishing, history and undo are those of every other block.

What may be changed is written in the frontend (`src/lib/look.json`); the backend reads a copy of that file (settings.SITE_LOOK). Every value is
a hex colour or one word from a list, so nothing here can carry CSS or script into a page. Mirrored by frontend-kit/src/lib/look.js."""
import json
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings

NAME = 'site-look'
HEX = re.compile(r'#[0-9A-Fa-f]{6}')
BLOCK = re.compile(r'[-\w]{1,255}')
SCREENS = {'phone': 'phones', 'wide': 'tablets and computers'}
SPACE, HEADLINE = ('tight', 'normal', 'roomy'), ('smaller', 'normal', 'larger', 'largest')
CHOICES = {'space': SPACE, 'headline': HEADLINE}


@lru_cache(maxsize=4)
def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def spec():
    """{'colours': {key: {label, css, default, used_for, readable_on: [[key, least contrast]]}}, 'fonts': {key: {label, css, default, choices}}}, or None."""
    path = getattr(settings, 'SITE_LOOK', '')
    return _read(str(path)) if path else None


def defaults():
    s = spec()
    return {'colours': {k: v['default'] for k, v in s['colours'].items()}, 'fonts': {k: v['default'] for k, v in s['fonts'].items()}, 'blocks': {}} if s else {}


def _light(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, other):
    """How well one colour reads on the other: 1 (not at all) to 21. Text needs 4.5 (WCAG AA)."""
    a, b = sorted((_light(one), _light(other)), reverse=True)
    return round((a + 0.05) / (b + 0.05), 2)


def readable(colours):
    """[(text colour, ground, contrast, least)] for every pair the design uses for text."""
    return [(key, other, contrast(colours[key], colours[other]), least) for key, c in spec()['colours'].items() for other, least in c.get('readable_on', [])]


def errors(data, before=None):
    """{field: what is wrong}. A pair may stay as weak as it is now, but no change may make text harder to read than allowed."""
    s = spec()
    if s is None:
        return {'site-look': 'This website has no list of what may be changed (SITE_LOOK).'}
    out = {key: 'Unknown. Allowed: colours, fonts, blocks.' for key in set(data) - {'colours', 'fonts', 'blocks'}}
    colours, fonts, blocks = (data.get(k, {}) for k in ('colours', 'fonts', 'blocks'))
    for key, value in (('colours', colours), ('fonts', fonts), ('blocks', blocks)):
        if not isinstance(value, dict):
            return {**out, key: 'Must be a group of fields.'}
    for key, value in colours.items():
        if key not in s['colours']:
            out[f'colours.{key}'] = f'Unknown. Allowed: {", ".join(s["colours"])}.'
        elif not s['colours'][key]['css']:
            if value != s['colours'][key]['default']:
                out[f'colours.{key}'] = 'This colour is fixed in the design.'
        elif not isinstance(value, str) or not HEX.fullmatch(value):
            out[f'colours.{key}'] = 'Write a colour like #1A2B3C.'
    for key, value in fonts.items():
        if key not in s['fonts']:
            out[f'fonts.{key}'] = f'Unknown. Allowed: {", ".join(s["fonts"])}.'
        elif value not in s['fonts'][key]['choices']:
            out[f'fonts.{key}'] = f'Allowed: {", ".join(s["fonts"][key]["choices"])}.'
    for name, screens in blocks.items():
        if not BLOCK.fullmatch(name) or not isinstance(screens, dict) or set(screens) - set(SCREENS):
            out[f'blocks.{name}'[:80]] = 'Give settings for phone and wide.'
            continue
        for screen, chosen in screens.items():
            if not isinstance(chosen, dict) or set(chosen) - set(CHOICES) or any(v not in CHOICES[k] for k, v in chosen.items()):
                out[f'blocks.{name}.{screen}'] = f'space is one of {", ".join(SPACE)}; headline is one of {", ".join(HEADLINE)}.'
    if not out:
        now = {**defaults()['colours'], **((before or {}).get('colours') or {})}
        was = {(a, b): c for a, b, c, _ in readable(now)}
        for a, b, c, least in readable({**now, **colours}):
            if c < least and c < was[a, b]:
                out[f'colours.{a if a in colours else b}'] = f'{s["colours"][a]["label"]} on {s["colours"][b]["label"]} would be too hard to read: contrast {c}, at least {least} is needed.'
    return out
