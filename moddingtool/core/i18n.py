"""Texts of the tool, in the chosen language. The languages are plain JSON (languages/lang_<code>.json) inside the
program; a "languages" folder next to the exe can add more, or replace one with the same code:

{
  "name": "English", "version": "1.0", "author": "...",
  "language": {"code": "en", "name": "English", "flag": "lang_en.svg"},
  "texts": {"English text of the tool": "the same text in this language", ...}
}

Keys are the English texts; %s in a text is filled in by the tool (keep every %s, in order). A text that is missing or
empty is shown in English; the flag is a picture (SVG or PNG) next to the JSON file. Nothing in a language runs code:
the interface shows every text as plain characters.
"""
import base64
import json
import os
import sys

HERE = os.path.join(getattr(sys, '_MEIPASS', None) or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'),
                    'languages')
FLAGS = {'.svg': 'image/svg+xml', '.png': 'image/png'}
_texts = {}
_code = None


def N(text):
    """Marks a text that is translated where it is shown, with tr(variable) (so tools/i18n_texts.py finds it)."""
    return text


def tr(text, *args):
    """The text in the current language; with args, %s is filled in."""
    r = _texts.get(text) or text
    if args:
        try:
            return r % args
        except (TypeError, ValueError):
            return text % args
    return r


def _flag(folder, name):
    p = os.path.join(folder, os.path.basename(str(name)))
    mime = FLAGS.get(os.path.splitext(p)[1].lower())
    if not mime or not os.path.isfile(p) or os.path.getsize(p) > 1 << 20:
        return None
    with open(p, 'rb') as f:
        return 'data:%s;base64,%s' % (mime, base64.b64encode(f.read()).decode())


def languages():
    """[{code, name, flag (data URL or None), texts}], sorted by code. A file that cannot be read is left out."""
    out = {}
    folders = [HERE]
    if getattr(sys, 'frozen', False):
        folders.append(os.path.join(os.path.dirname(sys.executable), 'languages'))
    for d in folders:
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else ():
            if not fn.lower().endswith('.json'):
                continue
            try:
                with open(os.path.join(d, fn), encoding='utf-8-sig') as f:
                    a = json.load(f)
                lang, code = a['language'], str(a['language']['code'])
                out[code] = {'code': code, 'name': str(lang.get('name') or code), 'flag': _flag(d, lang.get('flag') or ''),
                             'texts': {str(k): str(v) for k, v in a['texts'].items() if v}}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
    return [out[c] for c in sorted(out)]


def use(code, langs):
    """Switch to a language (by code); falls back to English, then to the first one."""
    global _texts, _code
    by = {x['code']: x for x in langs}
    pick = by.get(code) or by.get('en') or (langs[0] if langs else None)
    _texts, _code = (pick['texts'], pick['code']) if pick else ({}, None)


def current():
    return _code


def texts():
    return dict(_texts)


def public(langs):
    """What the interface needs to draw the language buttons."""
    return [{'code': x['code'], 'name': x['name'], 'flag': x['flag']} for x in langs]
