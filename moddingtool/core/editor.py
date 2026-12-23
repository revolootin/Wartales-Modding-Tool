"""Would the Character Editor open the game with this mod in it?

The answer comes from the editor's own code (../chareditor/core), not from a copy of its rules: its modules read the files
of the mod over the game's original res.pak and fill every list the player would see. Nothing is written and no save is
opened. The editor has modules with the same names as ours (api, i18n), so its own are kept apart."""
import contextlib
import importlib
import importlib.util
import os
import re
import sys
import xml.etree.ElementTree as ET

from i18n import tr

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(getattr(sys, '_MEIPASS', None) or '', 'editor') if getattr(sys, 'frozen', False) \
    else os.path.normpath(os.path.join(HERE, '..', '..', 'chareditor', 'core'))
LISTS = {'items': 'item', 'skills': 'skill', 'statuses': 'status', 'traits': 'trait', 'classes': 'unitClass', 'titles': 'counter'}
_kept = {}


class _Finder:
    """Finds the editor's modules, and only them, in its own folder."""

    def find_spec(self, name, path=None, target=None):
        p = os.path.join(FOLDER, name + '.py')
        return importlib.util.spec_from_file_location(name, p) if '.' not in name and os.path.isfile(p) else None


@contextlib.contextmanager
def _inside():
    names = {f[:-3] for f in os.listdir(FOLDER) if f.endswith('.py')}
    ours = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.modules.update(_kept)
    find = _Finder()
    sys.meta_path.insert(0, find)
    try:
        yield
    finally:
        sys.meta_path.remove(find)
        _kept.update({n: sys.modules.pop(n) for n in names if n in sys.modules})
        sys.modules.update(ours)


class _Paks:
    """The game's own files with the ones of the mod over them, as the editor's Paks has them."""

    def __init__(self, original, own):
        self.own, self.used = own, [original.path, 'res1.pak']
        self.files = {k: (original.path, v[0], v[1]) for k, v in original.files.items()}
        self.files.update({k: ('res1.pak', 0, 0) for k in own})

    def read(self, name):
        if name in self.own:
            b = self.own[name]
            return b if isinstance(b, bytes) else b[0].read(b[1])
        p, off, size = self.files[name]
        with open(p, 'rb') as f:
            f.seek(off)
            return f.read(size)

    def has(self, name):
        return name in self.files


def there():
    return os.path.isfile(os.path.join(FOLDER, 'api.py'))


def check(game, original, files, new):
    """files: {path: bytes, or (Pak, path)}; new: {table: rows that the mod adds}.
    {ok, why, shown: {table: rows that the editor lists}, not_shown: the same, for the ones it leaves out}"""
    with _inside():
        gamedata, api = importlib.import_module('gamedata'), importlib.import_module('api')
        try:
            gd = gamedata.GameData.__new__(gamedata.GameData)
            gd.game_dir, gd.paks = game, _Paks(original, files)
            gd._load('en')
        except Exception as e:
            return dict(ok=False, why='data.cdb, export_en.xml: %s: %s' % (type(e).__name__, e), shown={}, not_shown={})
        for p in files:                                      # the player may have any language on
            if (m := re.fullmatch(r'lang/export_(.+)\.xml', p)) and m[1] != 'en':
                try:
                    ET.fromstring(gd.paks.read(p))
                except ET.ParseError as e:
                    return dict(ok=False, why='%s: %s' % (p, e), shown={}, not_shown={})
        a = api.Api(game)
        a._data = gd
        shown, out = {}, {}
        for what, s in LISTS.items():
            r = a.catalog(what)
            if not r['ok']:
                return dict(ok=False, why='%s: %s' % (what, r['error']), shown={}, not_shown={})
            have = {x['id'] for x in r['rows']}
            shown[s] = [k for k in new.get(s, ()) if k in have]
            out[s] = [k for k in new.get(s, ()) if k not in have]
        for k in shown['item']:                              # what its info card asks for
            r = a.item_info(k)
            if not r['ok']:
                return dict(ok=False, why='%s: %s' % (k, r['error']), shown={}, not_shown={})
        return dict(ok=True, why='', shown={s: L for s, L in shown.items() if L}, not_shown={s: L for s, L in out.items() if L})


def words(r, name):
    """The result as the window shows it: {ok, title, text, notes}."""
    if not r['ok']:
        return dict(ok=False, title=tr('The Character Editor would not open with this mod'),
                    text=tr('It stops here: %s', r['why']), notes=[tr('The game itself is less strict, so the mod may still work in it.')])
    n = sum(map(len, r['shown'].values()))
    names = lambda d: ', '.join(name(s, k) for s, L in list(d.items()) for k in L[:12])
    notes = []
    if n:
        notes.append(tr('New things that it can give: %s.', names(r['shown'])))
    if r['not_shown']:
        notes.append(tr('New things that it does not offer: %s. It leaves out what has no name, no icon or no use for a companion.', names(r['not_shown'])))
    return dict(ok=True, title=tr('Works with the Character Editor'), text='', notes=notes)
